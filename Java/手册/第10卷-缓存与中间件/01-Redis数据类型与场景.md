# 第 1 章 · Redis 数据类型与场景

> **一句话结论**：**Redis 的 5 种基础类型不是「5 个 API 分组」，而是 5 种「数据建模方式」**——选错类型，代码能跑，但内存翻 3 倍、命令复杂度从 O(1) 变 O(N)。
> **核心矛盾**：**「一个 key 存一个 JSON」最省事，但最贵**。每次改一个字段要反序列化整个对象、每次都要传全量、并发改字段会互相覆盖。**类型选型的本质是「把读写粒度切到合适的粒度」。**
> **学完的标准**：看到一个业务需求（计数器 / 去重 / 排行榜 / 签到 / 附近的人 / 消息流），能立刻说出「用哪个类型 + 底层编码 + 内存量级 + 会不会变 bigkey」。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 哈希表 / 跳表 / 链表 的时间复杂度 | 第 3 卷第 3、6 章 |
| 2. 为什么「数组随机访问是 O(1)」 | 第 1 卷第 5 章 |
| 3. 位运算（`&` / `\|` / `<<`） | 第 1 卷第 3 章 |
| 4. 什么是序列化，JSON 和二进制的大小差异 | 第 2 卷 / 第 9 卷第 11 章 |
| 5. `HashMap` 的扩容与负载因子 | 第 3 卷第 3 章 |

**特别提醒**：**第 1 题是本章的地基**。Redis 的每一种类型都是「两种编码 + 一个阈值」，不懂底层结构，就只会背「ZSet 用跳表」这种半句话。

---

## 1. 它解决什么问题

### 1.1 没有 Redis 之前

一个商品详情页，QPS 3000，每次请求查 5 张表：

```sql
SELECT * FROM product WHERE id = 1001;              -- 主表
SELECT * FROM product_sku WHERE product_id = 1001;  -- 3 条 SKU
SELECT * FROM product_stock WHERE product_id = 1001;
SELECT * FROM category WHERE id = ...;
SELECT COUNT(*) FROM product_comment WHERE product_id = 1001;
```

**问题**：

| 问题 | 说明 |
|---|---|
| **DB CPU 打满** | 3000 QPS × 5 次查询 = 15000 QPS，单机 MySQL 到 3000~5000 就吃力 |
| **响应慢** | 5 次网络往返 + 索引回表，P99 200ms+ |
| **热点行锁竞争** | 库存行被频繁读，`SELECT` 虽不加锁，但 buffer pool 命中率被打散 |
| **无法做非 DB 擅长的事** | 排行榜、UV 统计、签到、附近的人——用 SQL 做都是灾难 |

**你真正需要的是一个「内存里的、支持多种数据结构的、能被多个进程共享的」存储。**

### 1.2 Redis 的定位

```
                 ┌──────────────────────────────────────┐
   应用进程 A ──→│                                      │
   应用进程 B ──→│   Redis：单进程、内存、单线程执行命令  │──→ 持久化（RDB/AOF）
   应用进程 C ──→│                                      │
                 └──────────────────────────────────────┘
                        ↑
                  和本地缓存（Caffeine）的区别：
                  本地缓存 = 每进程一份，快但会不一致
                  Redis   = 全局一份，慢 1ms 但一致
```

**Redis 的三个「不是」**：

| 不是 | 原因 |
|---|---|
| **不是数据库** | 内存容量有限、持久化有丢失窗口、没有 SQL / 事务隔离级别 |
| **不是消息队列**（严格意义） | Stream 可用，但无分区、无堆积治理、无消费组再平衡 |
| **不是缓存本身** | 它只是「存的地方」，「怎么用」才是缓存设计（第 4、5 章） |

### 1.3 本章要解决的问题

| # | 问题 |
|---|---|
| 1 | 一个用户对象，用 `String` 存 JSON 还是用 `Hash` 存字段？ |
| 2 | 为什么我存了 100 万个 key，内存用了 800MB，别人只用 200MB？ |
| 3 | `ZSet` 为什么能 O(log N) 拿到排名？`List` 为什么不行？ |
| 4 | 签到、UV、附近的人，分别用什么结构？ |
| 5 | 什么是 bigkey？多大算 big？怎么发现？怎么删？ |
| 6 | 什么是 hotkey？和 bigkey 什么关系？ |

---

## 2. 核心原理

### 2.1 全局视角：一切都是 `redisObject`

Redis 里每个 value 都被包成一个 `redisObject`（16 字节，64 位系统）：

```c
typedef struct redisObject {
    unsigned type:4;        // 4 bit：类型（String/List/Set/ZSet/Hash/Stream）
    unsigned encoding:4;    // 4 bit：编码（int/embstr/raw/listpack/...）
    unsigned lru:24;        // 24 bit：LRU 时间 或 LFU 计数（第 3 章）
    int refcount;           // 引用计数（共享整数对象用）
    void *ptr;              // 指向真正的数据结构
} robj;
```

**两个关键字段**：

- **`type`**：你 `TYPE key` 看到的东西（`string` / `list` / `set` / `zset` / `hash` / `stream`）
- **`encoding`**：你 `OBJECT ENCODING key` 看到的东西（`int` / `embstr` / `raw` / `listpack` / `quicklist` / `intset` / `hashtable` / `skiplist`）

**`type` 决定语义，`encoding` 决定性能与内存。**

```
同一个 ZSet：
  3 个元素  → encoding = listpack   （连续内存，省指针开销）
  300 个元素 → encoding = skiplist  （O(log N) 范围查询）
```

**这就是「为什么我内存比别人多 4 倍」的答案：编码选错了。**

### 2.2 String：三种编码

| 编码 | 触发条件 | 内存布局 |
|---|---|---|
| **`int`** | 值是整数且在 `long` 范围内（-2^63 ~ 2^63-1） | `ptr` 直接存整数值，**不额外分配** |
| **`embstr`** | 字符串长度 ≤ 44 字节 | `redisObject` + `sdshdr` **一次 malloc 连续分配** |
| **`raw`** | 字符串长度 > 44 字节 | `redisObject` 和 `sdshdr` **两次 malloc** |

**为什么是 44？**

```
jemalloc 的最小分配单元是 64 字节
redisObject 占 16 字节
sdshdr8 头占 3 字节 + '\0' 1 字节 = 4 字节
64 - 16 - 4 = 44
```

**超过 44 字节，就要多一次内存分配 + 多一次指针跳转**，且 `embstr` 是只读的（`APPEND` 会先转成 `raw`）。

```bash
127.0.0.1:6379> SET n 12345
127.0.0.1:6379> OBJECT ENCODING n
"int"

127.0.0.1:6379> SET s "hello"
127.0.0.1:6379> OBJECT ENCODING s
"embstr"

127.0.0.1:6379> SET s "hello-world-this-is-a-long-string-over-44-bytes"
127.0.0.1:6379> OBJECT ENCODING s
"raw"

127.0.0.1:6379> APPEND s "!"
127.0.0.1:6379> OBJECT ENCODING s
"raw"        # embstr 被 APPEND 后变 raw（embstr 只读）
```

**String 的典型用途**：

| 用途 | 命令 | 注意 |
|---|---|---|
| 缓存对象 | `SET key json EX 300` | 大对象序列化成本高 |
| 计数器 | `INCR key` / `INCRBY` | **原子**，且 `int` 编码省内存 |
| 分布式锁 | `SET key uuid NX PX 30000` | 第 6 章 |
| 限流（固定窗口） | `INCR` + `EXPIRE` | 第 14 章（第 9 卷） |
| 位图 | `SETBIT` / `BITCOUNT` | 底层还是 String |
| 共享会话 | `SET session:xxx json EX 1800` | 第 9 卷第 13 章 |

**`INCR` 的原子性从哪来？** 不是 CAS，是「**单线程执行命令**」——命令排队，天然串行。这是 Redis 一切原子性的根源。

### 2.3 Hash：`listpack` ↔ `hashtable`

Hash 是「field → value」的映射。

```bash
HSET user:1001 name 张三 age 18 city 北京
HGET user:1001 name
HGETALL user:1001
HINCRBY user:1001 age 1
```

**两种编码**：

| 编码 | 触发条件（默认） | 结构 |
|---|---|---|
| **`listpack`**（7.0 前是 `ziplist`） | field 数 ≤ 128 **且** 每个 field/value 长度 ≤ 64 字节 | 连续内存，顺序存储 `[len][field][len][value]...` |
| **`hashtable`** | 超过任一阈值 | 真正的哈希表（`dict`） |

**配置项**：

```conf
hash-max-listpack-entries 128     # 7.0 前叫 hash-max-ziplist-entries
hash-max-listpack-value 64        # 7.0 前叫 hash-max-ziplist-value
```

**`listpack` 的代价**：查找是 **O(N) 顺序扫描**。128 个 field 时还能接受（都在一起，CPU cache 友好），上千个就崩了。

**`hashtable` 的代价**：每个 field 都要一个 `dictEntry`（24 字节）+ `sds` 头，**内存是 listpack 的 3~5 倍**。

**这就是「小 Hash 省内存、大 Hash 费内存」的原因。**

**Hash vs String 存对象**：

```java
// 方案 A：String 存整个 JSON
redis.set("user:1001", JSON.toJSONString(user), 300);
// 改年龄：读全量 → 反序列化 → 改 → 序列化 → 写全量
// 并发改 name 和 age 会互相覆盖（丢失更新）

// 方案 B：Hash 存字段
redis.hset("user:1001", "age", "19");
// 改年龄：只发一个字段
// 并发改不同字段互不影响
// 但无法给单个 field 设 TTL（7.4 才有 HEXPIRE）
```

| 维度 | String + JSON | Hash |
|---|---|---|
| 改单个字段 | 全量读写 | 只读改写字段 |
| 内存（小对象） | 一次分配，紧凑 | listpack 时更省（无重复 key） |
| 内存（大对象） | 一次性大块 | hashtable 后**更费** |
| 部分字段读取 | 要反序列化全量 | `HMGET` 精确取 |
| 原子性 | 整体覆盖 | 单字段原子 |
| 单字段 TTL | 整体 TTL | **不支持**（7.4 `HEXPIRE`） |

**结论**：**字段少、整体读写 → String + JSON；字段多、常改单字段 → Hash**。但**字段数超过 128 就不要再拆 Hash 了**，反而更费内存。

### 2.4 List：`quicklist` 是「链表的链表」

```bash
LPUSH queue task1        # 左边入
RPOP queue               # 右边出 → 队列（FIFO）
RPUSH stack a; RPOP stack # 栈（LIFO）
LRANGE list 0 -1         # 取全部（O(N)，慎用）
```

**编码演进**：

| 版本 | 编码 | 说明 |
|---|---|---|
| 3.0 之前 | `ziplist` / `linkedlist` | 小用 ziplist，大用双向链表（每个节点 2 个指针 + 单独 malloc，**内存碎片严重**） |
| **3.2 ~ 6.2** | **`quicklist`** | 双向链表，但**每个节点是一个 `ziplist`**（默认 8KB）——兼顾「省指针」和「快速插入」 |
| **7.0+** | **`quicklist`（节点内是 `listpack`）** | 把 ziplist 换成 listpack，解决 ziplist 的**连锁更新**问题 |

```
quicklist
  ↓
[node1: listpack(元素 1..100)] ↔ [node2: listpack(元素 101..200)] ↔ ...
        ↑ 每块 8KB，连续内存
```

**为什么不是纯链表？** 纯链表每个元素要 2 个指针（16 字节）+ 一次 malloc（16 字节头），**存 1 个字节的数据要花 32+ 字节**。

**为什么不是纯数组？** 中间插入要移动元素，`LPUSH` 到百万级 List 会 O(N)。

**`quicklist` 是折中：块内数组（快、省），块间链表（插入只影响一块）。**

**List 的致命问题**：

| 问题 | 说明 |
|---|---|
| **`LRANGE 0 -1` 是 O(N)** | 100 万元素会**阻塞 Redis 数百毫秒**（单线程！） |
| **`LINDEX` 是 O(N)** | 不能随机访问 |
| **中间删除是 O(N)** | `LREM` 要遍历 |
| **不能按值查找** | 没有 `LSEARCH` |

**List 只适合「两端进出」**：队列、栈、最新 N 条。**不适合**「分页查询列表」。

### 2.5 Set：`intset` / `listpack` / `hashtable`

```bash
SADD tags java redis mysql
SISMEMBER tags java        # O(1)
SINTER tag:a tag:b         # 交集（共同关注）
SUNION / SDIFF             # 并集 / 差集
SRANDMEMBER tags 3         # 随机取（抽奖，不去重）
SPOP tags 3                # 随机删（抽奖，去重）
```

**三种编码**：

| 编码 | 触发条件 | 说明 |
|---|---|---|
| **`intset`** | 全是整数 **且** 元素数 ≤ `set-max-intset-entries`（默认 512） | **有序数组**，二分查找 O(log N)，**极其省内存** |
| **`listpack`** | 7.2+ 新增：元素数 ≤ `set-max-listpack-entries`（默认 128）且长度 ≤ 64 | 非整数的小集合 |
| **`hashtable`** | 超过阈值 | 标准哈希表 |

**`intset` 的坑**：**一旦插入一个非整数，整个 Set 立刻转 `hashtable`**，内存可能涨 10 倍，且**不可逆**（删掉那个元素也不会转回来）。

```bash
SADD ids 1 2 3
OBJECT ENCODING ids   # intset
SADD ids "abc"
OBJECT ENCODING ids   # hashtable ← 回不去了
```

**Set 的典型用途**：

| 用途 | 命令 | 复杂度 |
|---|---|---|
| 去重（文章点赞用户） | `SADD` / `SISMEMBER` | O(1) |
| 共同好友 | `SINTER` | O(N*M)，**大集合慎用** |
| 标签 | `SADD` + `SMEMBERS` | `SMEMBERS` 是 O(N) |
| 抽奖 | `SRANDMEMBER` / `SPOP` | O(1)~O(N) |

**`SINTER` 的复杂度是 O(N*M)**，两个 100 万元的 Set 求交集会**阻塞 Redis 数秒**。大集合求交要用 `SINTERSTORE` 到临时 key（依然慢），或改用 Bitmap。

### 2.6 ZSet：`listpack` ↔ `skiplist` + `dict`

```bash
ZADD rank 100 user:1 200 user:2
ZREVRANGE rank 0 9 WITHSCORES    # Top 10
ZRANK rank user:1                # 正序排名 O(log N)
ZSCORE rank user:1               # 分数 O(1)
ZINCRBY rank 10 user:1           # 加分
ZRANGEBYSCORE rank 100 200       # 按分数区间
```

**两种编码**：

| 编码 | 触发条件（默认） | 结构 |
|---|---|---|
| **`listpack`** | 元素数 ≤ 128 **且** 成员长度 ≤ 64 | 按 score 有序的连续数组 |
| **`skiplist`** | 超过任一阈值 | **跳表 + 哈希表**（双结构） |

**配置**：

```conf
zset-max-listpack-entries 128
zset-max-listpack-value 64
```

**为什么 ZSet 需要「跳表 + 哈希表」两个结构？**

```
dict:  member → score        提供 O(1) 的 ZSCORE
skiplist: score 有序链表      提供 O(log N) 的范围查询 + 排名
```

- 只要 `ZSCORE`（O(1)）→ 哈希表够
- 只要范围（O(log N)）→ 跳表够
- 但 `ZADD` 要**同时更新两者**，`ZREM` 也是

**为什么用跳表不用红黑树？**

| 维度 | 跳表 | 红黑树 |
|---|---|---|
| 范围查询 `ZRANGEBYSCORE` | **找到起点后顺着链表走**，天然有序 | 要找后继节点，中序遍历 |
| 实现复杂度 | 简单（~200 行） | 复杂（旋转、变色） |
| 并发/无锁 | 易于实现 | 难 |
| 内存 | 平均 1.33 个指针/节点 | 每节点 2 指针 + 颜色位 |
| 排名 `ZRANK` | **节点存 `span`，O(log N)** | 需额外维护子树大小 |

**关键**：跳表节点里存了 **`span`（跨越的节点数）**，所以 `ZRANK` 是 O(log N)。红黑树要算排名必须遍历。

**ZSet 的典型用途**：

| 用途 | 说明 |
|---|---|
| 排行榜 | `ZREVRANGE` + `ZINCRBY`，**天然支持 Top N 和实时排名** |
| 延时队列 | score = 执行时间戳，`ZRANGEBYSCORE 0 now` 取到期任务 |
| 滑动窗口限流 | score = 时间戳，`ZREMRANGEBYSCORE` 清理旧记录 |
| 带权重的消息队列 | score = 优先级 |

### 2.7 编码转换阈值总表

| 类型 | 小编码 | 大编码 | 阈值配置（7.x 默认） |
|---|---|---|---|
| String | `int` / `embstr` | `raw` | 整数 / ≤44 字节 / >44 字节 |
| Hash | `listpack` | `hashtable` | `hash-max-listpack-entries 128`、`hash-max-listpack-value 64` |
| List | `listpack`（7.0+，单节点） | `quicklist` | `list-max-listpack-size -2`（8KB/节点） |
| Set | `intset` / `listpack` | `hashtable` | `set-max-intset-entries 512`、`set-max-listpack-entries 128` |
| ZSet | `listpack` | `skiplist` | `zset-max-listpack-entries 128`、`zset-max-listpack-value 64` |

**三条铁律**：

1. **转换是单向的**——一旦变大，删元素也回不去（除非 `DEBUG` 或重建 key）
2. **转换瞬间有性能抖动**——`listpack → hashtable` 要重新分配 + 逐个 rehash，一个 10 万元素的 Hash 转换可能卡 10ms+
3. **阈值可以调，但要想清楚**——调大省内存但变慢（O(N) 扫描），调小快但费内存

### 2.8 四种高级结构

#### 2.8.1 Bitmap：用 String 存位

```bash
SETBIT sign:2024:1001 15 1     # 用户 1001 在 1 月 16 日签到（offset 从 0 开始）
GETBIT sign:2024:1001 15
BITCOUNT sign:2024:1001        # 本月签到天数
BITOP AND dest a b             # 位运算（连续签到）
```

**内存**：1 亿用户的日活标记 = 1 亿 bit = **12.5 MB**。用 Set 存要 **几个 GB**。

**坑**：`SETBIT key 100000000 1` 会**立刻分配 12.5MB**（因为 offset 决定了 String 长度），**稀疏数据用 Bitmap 是灾难**。

#### 2.8.2 HyperLogLog：用 12KB 估算基数

```bash
PFADD uv:20240101 user1 user2 user3
PFCOUNT uv:20240101            # 估算值，标准误差 0.81%
PFMERGE uv:week uv:day1 uv:day2
```

**原理**：用**概率**估算——每个元素哈希后，看「二进制末尾连续 0 的最大长度」，长度 k 的概率是 1/2^k，所以 n 个元素的最大 k ≈ log2(n)。用 **16384 个寄存器（每个 6 bit = 12KB）** 分桶，取调和平均。

| 维度 | HyperLogLog | Set |
|---|---|---|
| 内存（1000 万 UV） | **12 KB** | ~500 MB |
| 精度 | 0.81% 误差 | 精确 |
| 能否取元素 | **不能**（只出不进） | 能 |
| 能否删除单个 | **不能** | 能 |

**只能用于「只要数量，不要明细」的场景**（UV、搜索词去重数）。

#### 2.8.3 GEO：ZSet 的封装

```bash
GEOADD shops 116.404 39.915 "shop1"
GEOSEARCH shops FROMLONLAT 116.40 39.91 BYRADIUS 5 km ASC COUNT 10
GEODIST shops shop1 shop2 km
```

**底层**：经纬度用 **GeoHash 编码成一个 52 位整数**，作为 ZSet 的 score。所以 GEO 就是「score 是位置编码的 ZSet」，**支持 ZREM / ZRANGE**，也**继承了 ZSet 的所有限制**（无二级索引、范围查询靠 score 区间）。

**精度**：52 位 → 约 **0.6 米**。距离计算用 Haversine 公式，但**只对候选集算**（先按 GeoHash 前缀筛）。

#### 2.8.4 Stream：轻量消息队列

```bash
XADD orders * orderId 1001 amount 99        # * = 自动生成 ID（时间戳-序号）
XREADGROUP GROUP g1 c1 COUNT 10 BLOCK 2000 STREAMS orders >
XACK orders g1 1526919030474-0              # 确认
XPENDING orders g1                          # 查看未确认
XADD orders MAXLEN ~ 10000 * ...            # 近似裁剪
```

| 特性 | Stream | List（`LPUSH`/`BRPOP`） |
|---|---|---|
| 消费组 | ✅ 多组独立消费 | ❌ |
| ACK 机制 | ✅ `XACK` + `XPENDING` | ❌ 弹出即丢 |
| 消息回溯 | ✅ 按 ID 范围读 | ❌ |
| 阻塞读 | ✅ `XREAD BLOCK` | ✅ `BRPOP` |
| 堆积上限 | 需 `MAXLEN` 手动控制 | 无 |
| 分区 | ❌ 单 key | ❌ |

**Stream 能替代 Kafka 吗？** 不能。**没有分区、没有副本、没有堆积磁盘管理**。它适合「**量不大、要 ACK、要消费组**」的内部场景（如异步任务）。

### 2.9 key 设计规范

```
❌ user_1001
❌ 1001
❌ a
✅ app:user:1001:profile
✅ order:202401:stat:1001
```

| 规范 | 原因 |
|---|---|
| **用 `:` 分层** | 便于 `SCAN` 前缀匹配、便于按业务清理 |
| **带业务前缀** | 多业务共用一个 Redis 时防冲突 |
| **控制长度** | key 本身也占内存（`dictEntry` + `sds`），10 万 key × 50 字节 = 5MB |
| **不要用中文** | 编码后字节数翻倍，且日志/命令行易乱码 |
| **不要用递增 ID 做唯一 key** | 无法分片；且 `KEYS user:*` 时会扫全库 |

**关于 `KEYS`**：**生产环境禁用**。`KEYS *` 在 100 万 key 的库上会阻塞 Redis **数秒**。用 `SCAN` 游标遍历：

```bash
SCAN 0 MATCH app:user:* COUNT 100
```

`SCAN` 的保证：**从开始到结束一直存在的元素一定会被返回**；中途新增的可能返回也可能不返回；**可能重复返回**（要在客户端去重）。

### 2.10 bigkey 与 hotkey

#### bigkey

| 类型 | 判定标准（经验值） |
|---|---|
| String | value > **10 KB** |
| Hash / List / Set / ZSet | 元素数 > **5000**，或总大小 > **1 MB** |

**危害**：

| 危害 | 说明 |
|---|---|
| **阻塞主线程** | `DEL` 一个 100 万元素的 Hash 要几百毫秒（单线程！） |
| **网络拥塞** | 一次 `HGETALL` 拉 100MB，打满网卡，**其他请求全超时** |
| **内存不均** | Cluster 下 bigkey 导致某个分片内存倾斜 |
| **删除引发雪崩** | 过期删除也是主线程做，bigkey 过期 = 一次卡顿 |
| **迁移失败** | 扩容时迁移 bigkey 超时 |

**发现**：

```bash
redis-cli --bigkeys                    # 采样扫描，各类型最大的 key
redis-cli --memkeys                    # 按内存排序
MEMORY USAGE app:user:1001             # 单个 key 的字节数
redis-cli --scan --pattern 'x*' | xargs -L 1 redis-cli MEMORY USAGE
```

**删除**（**必须用 `UNLINK` 或分批**）：

```bash
# ❌ 阻塞主线程
DEL bigkey

# ✅ 异步删除（4.0+，后台线程释放内存）
UNLINK bigkey

# ✅ 大 Hash 分批删（HSCAN + HDEL）
HSCAN bigkey 0 COUNT 100  →  HDEL bigkey f1 f2 ...

# ✅ 7.4+ 可按字节数限制单次回收
# lazyfree-lazy-user-del yes  让 DEL 也走异步
```

**预防**：

- **拆分**：`user:1001:profile` / `user:1001:orders`，按维度拆 key
- **截断**：List 用 `LTRIM` 只留最近 N 条
- **压缩**：大 JSON 用 `gzip` 后存（但 CPU 换内存）
- **不要用 List 存全量日志**（用 Stream + `MAXLEN`）

#### hotkey

**定义**：**QPS 极高**的单个 key（如秒杀商品、热搜第一）。

**和 bigkey 的区别**：bigkey 是**大**，hotkey 是**热**。可以又大又热（最坏）。

**危害**：单 key 的流量集中在一个 Redis 节点（Cluster 也救不了，因为 key 只能在一个 slot），**打满单核 CPU 或单网卡**。

**发现**：

```bash
redis-cli --hotkeys                    # 需要 maxmemory-policy 是 lfu
OBJECT FREQ key                        # LFU 计数
# 生产用 MONITOR（慎用，本身有开销）或代理层统计（如 Codis、Twemproxy）
```

**解决**：

| 方案 | 说明 |
|---|---|
| **本地缓存** | 应用进程内 Caffeine 挡一层，Redis 只兜底（第 4 章多级缓存） |
| **key 拆分** | `hot:item:1001:{0..9}`，读时随机选一个（写时要写 10 份） |
| **读写分离** | 从节点分摊读（但主从延迟） |
| **限流** | 第 9 卷第 14 章 |

---

## 3. 正确用法

### 3.1 缓存对象：完整对比

```java
// ── 方案 A：String + JSON（字段少、整体读写）
public void saveProduct(Product p) {
    redis.opsForValue().set("product:" + p.getId(),
            JSON.toJSONString(p), Duration.ofMinutes(30));
}

// ── 方案 B：Hash（字段多、常改单字段）
public void updateStock(Long id, int stock) {
    redis.opsForHash().put("product:" + id, "stock", String.valueOf(stock));
}

// ── 方案 C：Hash + 阈值保护（防 bigkey）
private static final int MAX_FIELDS = 100;

public void addField(String key, String field, String value) {
    Long size = redis.opsForHash().size(key);
    if (size != null && size >= MAX_FIELDS) {
        // 超过阈值，拆成新 key 或改用 String
        throw new IllegalStateException("hash too large: " + key);
    }
    redis.opsForHash().put(key, field, value);
}
```

**选型判断**：

```
对象字段数 ≤ 10 且整体读写 → String + JSON
对象字段数 10~128 且常改单字段 → Hash（listpack，省内存）
对象字段数 > 128 → 拆 key，或 String + JSON（Hash 的 hashtable 更费）
```

### 3.2 计数器：`INCR` 的三种玩法

```java
// ① 简单计数
redis.opsForValue().increment("stat:pv:20240101");

// ② 带过期（当天有效）
redis.opsForValue().increment("stat:pv:20240101");
redis.expire("stat:pv:20240101", Duration.ofDays(2));

// ③ 固定窗口限流（第 9 卷第 14 章）
public boolean allow(String userId, int limit) {
    String key = "rate:" + userId + ":" + (System.currentTimeMillis() / 1000);
    Long count = redis.opsForValue().increment(key);
    if (count != null && count == 1) {
        redis.expire(key, Duration.ofSeconds(2));
    }
    return count != null && count <= limit;
}
```

**⚠️ `INCR` + `EXPIRE` 不是原子的**：如果 `INCR` 后进程崩溃，key 就**永不过期**（内存泄漏）。解法：用 Lua 合并，或接受「首次设置」的写法（如上，只在 `count == 1` 时设过期）。

### 3.3 排行榜：ZSet 的正确姿势

```java
public class LeaderboardService {

    private static final String KEY = "rank:202401:score";

    /** 加分（实时更新排名） */
    public void addScore(Long userId, double delta) {
        redis.opsForZSet().incrementScore(KEY, String.valueOf(userId), delta);
    }

    /** Top N（含分数） */
    public List<RankItem> topN(int n) {
        Set<ZSetOperations.TypedTuple<String>> tuples =
                redis.opsForZSet().reverseRangeWithScores(KEY, 0, n - 1);
        List<RankItem> result = new ArrayList<>();
        long rank = 1;
        for (ZSetOperations.TypedTuple<String> t : tuples) {
            result.add(new RankItem(rank++, Long.valueOf(t.getValue()), t.getScore()));
        }
        return result;
    }

    /** 我的排名（0-based，要 +1 展示） */
    public Long myRank(Long userId) {
        Long rank = redis.opsForZSet().reverseRank(KEY, String.valueOf(userId));
        return rank == null ? null : rank + 1;
    }

    /** 分数相同怎么排？score 相同时按 member 字典序（Redis 内部分数相同按 member 比较） */
    // 若要「同分先到先得」，把时间戳放进 score：
    // score = 分数 * 10^10 + (MAX_TS - 时间戳)
}
```

**坑**：**`ZREVRANGE key 0 -1` 是 O(log N + M)**，M 是返回元素数。取 Top 10 很快，取全部 100 万会阻塞。

**分页的坑**：`ZRANGE key 10000 10020` 也是 O(log N + M)，M 是 offset+count，**深分页会慢**（和第 7 卷第 11 章 MySQL 深分页同源）。

### 3.4 签到：Bitmap

```java
public class SignService {

    /** 签到：offset = 本月第几天 - 1 */
    public void sign(Long userId, LocalDate date) {
        String key = "sign:" + userId + ":" + date.format(DateTimeFormatter.ofPattern("yyyyMM"));
        int offset = date.getDayOfMonth() - 1;
        redis.opsForValue().setBit(key, offset, true);
        redis.expire(key, Duration.ofDays(40));
    }

    /** 本月签到天数 */
    public long countThisMonth(Long userId, String yyyyMM) {
        Long n = redis.execute((RedisCallback<Long>) conn ->
                conn.stringCommands().bitCount(("sign:" + userId + ":" + yyyyMM).getBytes()));
        return n == null ? 0 : n;
    }

    /** 是否签到 */
    public boolean hasSigned(Long userId, LocalDate date) {
        String key = "sign:" + userId + ":" + date.format(DateTimeFormatter.ofPattern("yyyyMM"));
        return Boolean.TRUE.equals(redis.opsForValue().getBit(key, date.getDayOfMonth() - 1));
    }
}
```

**内存**：一个用户一个月 = 31 bit ≈ **4 字节**。100 万用户 = **4 MB**。

**⚠️ 坑**：`SETBIT` 的 offset 越大，String 越长。**如果 offset 是用户 ID（如 1000 万），单个 key 就是 1.25 MB**。**offset 必须是「稠密的序号」，不能是稀疏的业务 ID。**

### 3.5 UV 统计：HyperLogLog

```java
public class UvService {

    public void visit(String page, Long userId) {
        String key = "uv:" + page + ":" + LocalDate.now();
        redis.opsForHyperLogLog().add(key, String.valueOf(userId));
        redis.expire(key, Duration.ofDays(31));
    }

    public long todayUv(String page) {
        Long n = redis.opsForHyperLogLog().size("uv:" + page + ":" + LocalDate.now());
        return n == null ? 0 : n;
    }

    /** 一周 UV（去重合并） */
    public long weekUv(String page) {
        String[] keys = new String[7];
        for (int i = 0; i < 7; i++) {
            keys[i] = "uv:" + page + ":" + LocalDate.now().minusDays(i);
        }
        Long n = redis.opsForHyperLogLog().union("uv:tmp:" + page, keys);
        redis.delete("uv:tmp:" + page);
        return n == null ? 0 : n;
    }
}
```

**误差 0.81%**，对 UV 统计完全够用（老板不关心是 100 万还是 100.8 万）。

**⚠️ 坑**：`PFADD` 的**元素不能删**。如果用户注销要扣减 UV，HyperLogLog 做不到，只能用 Set 或 Bitmap。

### 3.6 附近的人：GEO

```java
public class GeoService {

    private static final String KEY = "geo:shop";

    public void add(Long shopId, double lng, double lat) {
        redis.opsForGeo().add(KEY, new Point(lng, lat), String.valueOf(shopId));
    }

    /** 5km 内的店，按距离升序 */
    public List<NearbyShop> nearby(double lng, double lat, double km) {
        Circle circle = new Circle(new Point(lng, lat), new Distance(km, Metrics.KILOMETERS));
        GeoResults<RedisGeoCommands.GeoLocation<String>> results =
                redis.opsForGeo().radius(KEY, circle,
                        RedisGeoCommands.GeoRadiusCommandArgs.newGeoRadiusArgs()
                                .includeDistance().sortAscending().limit(20));
        // ...
    }
}
```

**底层是 ZSet**，score 是 GeoHash 编码的 52 位整数。所以：

- **不能按「店铺名」查**（没有二级索引）
- **不能按「营业时间」过滤**（要应用层过滤，或用 `GEOSEARCH` 拿候选集再查 DB）
- **精度 0.6 米**，够用

### 3.7 简单消息流：Stream

```java
public class StreamProducer {
    public String send(OrderEvent event) {
        Map<String, String> body = Map.of(
                "orderId", event.getOrderId().toString(),
                "type", event.getType());
        // MAXLEN ~ 10000：近似裁剪，防无限增长
        return redis.opsForStream().add(
                StreamRecords.mapBacked(body).withStreamKey("stream:order"));
    }
}

public class StreamConsumer implements StreamListener<String, MapRecord<String, String, String>> {

    @Override
    public void onMessage(MapRecord<String, String, String> record) {
        try {
            handle(record.getValue());
            redis.opsForStream().acknowledge("stream:order", "g1", record.getId());
        } catch (Exception e) {
            // 不 ack，留在 pending 列表，由兜底任务重试
            log.error("consume failed: {}", record.getId(), e);
        }
    }
}
```

**⚠️ 坑**：**不 ack 的消息会永远留在 PEL（Pending Entries List）**，内存不释放。必须有「**兜底扫描 `XPENDING` + 超时重投**」的任务。

### 3.8 批量操作：Pipeline

**一个请求里调 20 次 Redis = 20 次网络往返 ≈ 20ms**（导读里的「1ms」）。用 Pipeline 合并：

```java
List<Object> results = redis.executePipelined((RedisCallback<Object>) conn -> {
    for (Long id : ids) {
        conn.stringCommands().get(("user:" + id).getBytes());
    }
    return null;
});
```

| 方式 | 往返次数 | 原子性 | 说明 |
|---|---|---|---|
| 循环单条 | N | 每条独立 | **最慢** |
| **Pipeline** | 1 | ❌（中间可插入其他命令） | 批量读写的标准做法 |
| **Lua** | 1 | ✅（整体原子） | 需要「读+判断+写」时用 |
| `MGET` / `MSET` | 1 | ✅（单命令） | 只支持 String |
| `MULTI/EXEC` 事务 | 1 | 部分（不能回滚） | 不推荐，用 Lua 代替 |

**Pipeline 的坑**：一次塞 10 万条，服务端要缓冲全部响应，**内存暴涨**。**每批 500~1000 条**。

---

## 4. 版本对照

| 版本 | 关键变化 |
|---|---|
| **2.6** | Lua 脚本、`SET ... EX/PX/NX`、过期精度提升 |
| **3.0** | Cluster、`quicklist` 替代 `ziplist`/`linkedlist`（List） |
| **3.2** | `GEO` 命令、`OBJECT` 子命令 |
| **4.0** | `UNLINK`（异步删除）、`lazyfree` 系列、`MEMORY USAGE`、模块化 |
| **5.0** | `Stream`（真正的 MQ 雏形）、`ZPOPMIN/MAX` |
| **6.0** | **IO 多线程**（只处理 socket 读写）、`ACL`、`RESP3` |
| **6.2** | `GETDEL` / `GETEX`、`COPY`、`ZRANGESTORE` |
| **7.0** | **`listpack` 全面替代 `ziplist`**（Hash/ZSet）、`list-max-listpack-size`、`FUNCTION`、`Sharded Pub/Sub` |
| **7.2** | `Set` 新增 `listpack` 编码 |
| **7.4** | **`HEXPIRE` / `HPEXPIRE`（Hash field 级 TTL）**、`HGETDEL`、`lazyfree` 按字节限制 |

**配置项改名（7.0 起）**：

| 旧名 | 新名 |
|---|---|
| `hash-max-ziplist-entries` | `hash-max-listpack-entries` |
| `hash-max-ziplist-value` | `hash-max-listpack-value` |
| `zset-max-ziplist-entries` | `zset-max-listpack-entries` |
| `zset-max-ziplist-value` | `zset-max-listpack-value` |
| `list-max-ziplist-size` | `list-max-listpack-size` |

**旧名仍兼容**（作为 alias），但新配置**建议用新名**。

**Spring Data Redis 对照**：

| Spring Boot | 客户端 | 配置前缀 |
|---|---|---|
| 2.x | Lettuce（默认）/ Jedis | `spring.redis.*` |
| **3.x** | Lettuce | **`spring.data.redis.*`** |

```yaml
# Spring Boot 3.x
spring:
  data:
    redis:
      host: localhost
      port: 6379
      timeout: 2s
      lettuce:
        pool:
          max-active: 16
          max-idle: 8
          min-idle: 2
          max-wait: 1s
```

---

## 5. 对比与选型

### 5.1 选型决策树

```
要存什么？
│
├─ 单个值 / 对象整体
│   ├─ 是数字且要做原子加减 ────────────→ String（int 编码）+ INCR
│   ├─ 是字符串/JSON，≤44 字节 ─────────→ String（embstr）
│   └─ 是 JSON，>44 字节 ──────────────→ String（raw），考虑拆分
│
├─ 对象的多个字段
│   ├─ 字段 ≤128 且常改单字段 ─────────→ Hash（listpack）
│   └─ 字段 >128 ────────────────────→ 拆 key 或 String+JSON
│
├─ 有序列表 / 队列 / 栈
│   ├─ 只两端进出 ────────────────────→ List（quicklist）
│   └─ 要消费组 + ACK ────────────────→ Stream
│
├─ 去重集合
│   ├─ 全是整数且 ≤512 ────────────────→ Set（intset）
│   ├─ 只要数量不要明细 ────────────────→ HyperLogLog（12KB）
│   ├─ 是「ID → 布尔」的稠密映射 ────────→ Bitmap
│   └─ 其他 ──────────────────────────→ Set（hashtable）
│
├─ 要排序 / 排名 / 按分数范围查
│   ├─ 排行榜 / 延时队列 ──────────────→ ZSet（skiplist）
│   └─ 按地理位置查 ──────────────────→ GEO（底层 ZSet）
│
└─ 要范围查询 + 多条件过滤 ─────────────→ ❌ Redis 不擅长，用 DB / ES
```

### 5.2 五种类型横向对比

| 类型 | 底层小编码 | 底层大编码 | 单元素内存量级 | 查找 | 插入 | 典型场景 |
|---|---|---|---|---|---|---|
| **String** | `int`/`embstr` | `raw` | 16~64 B | O(1) | O(1) | 缓存、计数、锁 |
| **Hash** | `listpack` | `hashtable` | 30~80 B | O(1) / O(N) | O(1) | 对象字段 |
| **List** | `listpack` | `quicklist` | 8~40 B | O(N) | O(1) 两端 | 队列、最新 N |
| **Set** | `intset`/`listpack` | `hashtable` | 8~60 B | O(1) / O(log N) | O(1) | 去重、交并差 |
| **ZSet** | `listpack` | `skiplist`+`dict` | 40~100 B | O(log N) | O(log N) | 排行榜、延时队列 |

**ZSet 最费内存**（双结构 + 跳表指针），**Set(intset) 最省**（纯数组）。

### 5.3 Redis vs 本地缓存 vs DB

| 维度 | Caffeine（本地） | Redis | MySQL |
|---|---|---|---|
| 延迟 | **~100 ns** | ~1 ms | ~1~10 ms |
| 容量 | 受 JVM 堆限制（GB 级） | 受内存限制（几十 GB） | 磁盘（TB 级） |
| 多进程一致 | ❌ 各存一份 | ✅ 全局一份 | ✅ |
| 数据安全 | 进程重启即丢 | 持久化有窗口 | ✅ |
| 复杂查询 | ❌ | ❌ | ✅ |
| 成本 | 最低 | 中 | 高（运维） |

**结论**：**热点数据三级缓存（Caffeine → Redis → DB），冷数据直接查 DB**（第 4 章）。

---

## 6. 常见坑

### 6.1 坑一：用 `KEYS *` 做模糊查询

```bash
# ❌ 100 万 key 时阻塞 Redis 数秒，期间所有请求超时
KEYS user:*

# ✅ 游标遍历，不阻塞
SCAN 0 MATCH user:* COUNT 100
```

**为什么 `KEYS` 会阻塞**：它要**遍历整个 `dict`**，且**一次性返回全部结果**（网络 + 内存双爆）。`SCAN` 是**分批 + 游标**，每次只扫 `COUNT` 个桶。

### 6.2 坑二：`HGETALL` 大 Hash

```java
// ❌ 10 万个 field → 一次拉 50MB → 网卡打满
Map<Object, Object> all = redis.opsForHash().entries("big:hash");

// ✅ 用 HSCAN 分批
ScanOptions options = ScanOptions.scanOptions().count(100).build();
try (Cursor<Map.Entry<Object, Object>> cursor =
             redis.opsForHash().scan("big:hash", options)) {
    while (cursor.hasNext()) {
        Map.Entry<Object, Object> e = cursor.next();
        // 处理
    }
}
```

**`HGETALL` 的复杂度是 O(N)**，且**响应体大小无上限**。

### 6.3 坑三：`DEL` 大 key

```bash
# ❌ 100 万元素的 Hash，DEL 阻塞主线程数百毫秒
DEL big:hash

# ✅ 4.0+ 异步删除
UNLINK big:hash

# ✅ 或分批
HSCAN big:hash 0 COUNT 100  →  逐批 HDEL
```

**注意**：`UNLINK` 只是**把释放内存的动作放到后台线程**，`dict` 摘除还是主线程做（O(1)），所以很快。但**后台释放仍占 CPU**，大量 `UNLINK` 要观察 `lazyfree_pending_objects`。

### 6.4 坑四：`SETBIT` 用了稀疏的大 offset

```java
// ❌ 用户 ID 是 800 万 → 立刻分配 1MB
redis.opsForValue().setBit("sign:" + date, userId, true);

// ✅ offset 用「当月第几天」这种稠密序号
int offset = date.getDayOfMonth() - 1;
redis.opsForValue().setBit("sign:" + userId + ":" + yyyyMM, offset, true);
```

**`SETBIT` 会按 offset 扩展 String 长度**，中间的位全部补 0。**稀疏数据 = 大量无效内存**。

### 6.5 坑五：`intset` 被一个脏数据打回 `hashtable`

```bash
SADD ids 1 2 3 4 5
OBJECT ENCODING ids    # intset，内存 ~50 字节
SADD ids "unknown"
OBJECT ENCODING ids    # hashtable，内存 ~500 字节（10 倍）
SREM ids "unknown"
OBJECT ENCODING ids    # hashtable ← 回不去了
```

**预防**：写入前校验类型；**不要用 Set 存「ID + 特殊标记」**（如 `-1` 表示全部，`"all"` 表示全部）。

### 6.6 坑六：把 List 当分页列表用

```java
// ❌ LRANGE 0 -1 是 O(N)，100 万元素阻塞数百毫秒
List<String> all = redis.opsForList().range("feed:" + userId, 0, -1);

// ❌ 深分页也慢（O(offset + count)）
redis.opsForList().range("feed:" + userId, 100000, 100020);
```

**List 只适合「两端进出」**。要分页，用 **ZSet（score = 时间戳）+ `ZREVRANGE`**，或者直接把列表存 DB。

### 6.7 坑七：ZSet 里存超大对象

```java
// ❌ member 存整个 JSON（1KB）→ 跳表节点 + dict 都存一份 → 内存翻倍
redis.opsForZSet().add("rank", JSON.toJSONString(user), score);

// ✅ member 只存 ID，详情另存 Hash / String
redis.opsForZSet().add("rank", String.valueOf(userId), score);
```

**ZSet 的 member 会被存两份**（`dict` 的 key + `skiplist` 的节点），**大 member 内存翻倍**。

### 6.8 坑八：给所有 key 设同一个 TTL

```java
// ❌ 整点集体过期 → 缓存雪崩（第 4 章）
redis.opsForValue().set(key, value, Duration.ofMinutes(30));

// ✅ 加随机抖动
long ttl = 1800 + ThreadLocalRandom.current().nextLong(300);
redis.opsForValue().set(key, value, Duration.ofSeconds(ttl));
```

### 6.9 坑九：`INCR` 后 `EXPIRE` 不是原子的

```java
// ❌ 如果 JVM 在这两行之间崩溃，key 永不过期
Long v = redis.opsForValue().increment(key);
redis.expire(key, Duration.ofSeconds(60));

// ✅ 方案 1：只在首次设置（count == 1）
Long v = redis.opsForValue().increment(key);
if (v != null && v == 1) {
    redis.expire(key, Duration.ofSeconds(60));
}

// ✅ 方案 2：Lua 合并（绝对原子）
-- local c = redis.call('INCR', KEYS[1])
-- if c == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
-- return c
```

**`INCR` 和 `EXPIRE` 是两条命令**，中间可能被其他命令插入，也可能进程崩溃。

### 6.10 坑十：用 `SINTER` 求两个大集合的交集

```bash
# ❌ 两个 100 万元的 Set，O(N*M)，阻塞数秒
SINTER users:20240101 users:20240102

# ✅ 改用 Bitmap 做位运算（前提：ID 稠密）
BITOP AND dest users:bit:20240101 users:bit:20240102
BITCOUNT dest
```

**`SINTER` 的复杂度是 O(N*M)**，Redis 文档写的是「O(N*M) worst case」。

### 6.11 坑十一：Hash field 设 TTL（7.4 之前不支持）

```java
// ❌ 7.4 之前：Hash 整体只有一个 TTL，无法给单 field 设过期
redis.opsForHash().put("user:1001", "verifyCode", code);
// 想让 verifyCode 5 分钟后失效？做不到

// ✅ 拆成独立 key
redis.opsForValue().set("verify:1001", code, Duration.ofMinutes(5));

// ✅ 7.4+ 可以
// HEXPIRE user:1001 300 FIELDS 1 verifyCode
```

**这是「Hash 存对象」最大的限制**，很多「验证码 / 临时字段」需求因此要拆 key。

### 6.12 坑十二：以为 `PFCOUNT` 是精确值

```java
// HyperLogLog 误差 0.81%
Long uv = redis.opsForHyperLogLog().size("uv:today");
// 实际 100000，可能返回 99850 或 100213
```

**不要用它做「需要精确对账」的统计**（如订单数、库存），只用于 UV / 去重数这类「量级正确即可」的场景。

### 6.13 坑十三：Stream 不设 `MAXLEN`

```java
// ❌ 无限增长，一天 1000 万条 → 内存爆
redis.opsForStream().add(StreamRecords.mapBacked(body).withStreamKey("stream:order"));

// ✅ 近似裁剪（~ 表示按整节点裁剪，性能好）
XADD stream:order MAXLEN ~ 10000 * orderId 1001
```

**Stream 不会自动删除已 ack 的消息**，必须显式 `XTRIM` 或 `MAXLEN`。

### 6.14 坑十四：Stream 消费失败不 ack，PEL 无限增长

```java
// ❌ 失败就不管 → 消息永远在 PEL → 内存泄漏 + 无法重投
try {
    handle(record);
    redis.opsForStream().acknowledge(...);
} catch (Exception e) {
    log.error("failed", e);
}

// ✅ 兜底任务：定期扫 PEL，超时重投，超过 N 次进死信
// XPENDING stream:order g1 - + 10
// XCLAIM stream:order g1 consumer2 60000 <id>
```

### 6.15 坑十五：用 Redis 做「唯一性校验」但没设 TTL

```java
// ❌ 幂等键永不过期 → 内存持续增长
Boolean ok = redis.opsForValue().setIfAbsent("idem:" + key, "1");

// ✅ 必须带 TTL（第 9 卷第 14 章）
Boolean ok = redis.opsForValue()
        .setIfAbsent("idem:" + key, "1", Duration.ofHours(24));
```

### 6.16 坑十六：Pipeline 一次塞太多

```java
// ❌ 10 万条 → 服务端缓冲 10 万个响应 → 内存暴涨 + 网络阻塞
redis.executePipelined(callback -> { for (int i = 0; i < 100000; i++) ... });

// ✅ 分批，每批 500~1000
for (List<Long> batch : Lists.partition(ids, 500)) {
    redis.executePipelined(callback -> { for (Long id : batch) ... });
}
```

### 6.17 坑十七：key 名太长 / 太多小 key

| 反模式 | 内存放大 |
|---|---|
| key 名 100 字节 | 每个 key 额外 100+ 字节 `sds` + 24 字节 `dictEntry` |
| 100 万个 `user:1:name`、`user:1:age` | 每个 key 都有 `dictEntry` 开销（~50 字节），**小 key 反而比 Hash 费** |

**经验**：**单个对象拆成多个小 key，总内存通常比一个 Hash 大 2~3 倍**（因为 `dictEntry` + `sds` 头 + 对齐填充）。

### 6.18 坑十八：Cluster 下用多 key 命令

```bash
# ❌ CROSSSLOT 错误：key 落在不同槽
MGET user:1 user:2

# ✅ 用 hash tag 强制同槽
MGET {user}:1 {user}:2
```

**Cluster 有 16384 个槽，只有同一个槽的 key 才能 `MGET` / `SINTER` / Lua 操作**。`{...}` 内的内容相同即同槽。

### 6.19 坑十九：`OBJECT ENCODING` 在生产频繁调用

```bash
# ⚠️ 本身是 O(1)，但大量调用会占带宽 + 命令队列
# 排查时用，不要放进业务代码
OBJECT ENCODING key
```

### 6.20 坑二十：把 Redis 当「可靠的唯一数据源」

```java
// ❌ Redis 挂了 = 数据丢了
redis.opsForValue().set("order:1001", json);
// 没有写 DB

// ✅ Redis 是缓存，DB 才是真相
orderMapper.insert(order);
redis.opsForValue().set("order:1001", json, Duration.ofMinutes(30));
```

**Redis 的持久化（RDB/AOF）都有丢失窗口**（第 2 章），**不能当唯一存储**。

---

## 7. 自测

### 概念问

1. `redisObject` 里 `type` 和 `encoding` 分别是什么？各占几位？
2. `embstr` 为什么是 44 字节而不是 64 字节？
3. `quicklist` 为什么是「链表的链表」？解决了什么问题？
4. ZSet 为什么同时需要 `dict` 和 `skiplist`？为什么不用红黑树？
5. `intset` 的查找复杂度是多少？为什么能 O(log N)？
6. `listpack` 相比 `ziplist` 解决了什么问题？

### 对比问

7. `String + JSON` 和 `Hash` 存对象，各自的内存与并发特性？
8. `Bitmap` / `HyperLogLog` / `Set` 做去重统计，怎么选？
9. `Stream` 和 `List` 做队列，差在哪？
10. `Pipeline` / `Lua` / `MULTI` 三者的原子性差异？
11. `bigkey` 和 `hotkey` 的区别？各自的解法？

### 场景问

12. 「签到功能，100 万用户，查本月签到天数」——用什么结构？内存多少？
13. 「排行榜，1000 万用户，要实时 Top 100 和我的排名」——用什么？深分页怎么处理？
14. 「商品详情页，商品有 200 个字段，只改库存」——String 还是 Hash？为什么？
15. 「Redis 内存突然涨了 3 倍，但 key 数量没变」——可能是什么原因？
16. 「一个 Hash 有 50 万个 field，怎么安全删除？」

### 参考答案要点

1. `type` 4 bit（String/List/Set/ZSet/Hash/Stream），`encoding` 4 bit（int/embstr/raw/listpack/quicklist/intset/hashtable/skiplist）；另有 `lru` 24 bit（LRU 时间或 LFU 计数）、`refcount`、`ptr`，共 16 字节。
2. `jemalloc` 最小分配 64 字节；`redisObject` 16 字节 + `sdshdr8` 头 3 字节 + `\0` 1 字节 = 20 字节，`64 - 20 = 44`。这样 `redisObject` 和 `sds` 能一次 `malloc` 连续分配，只需一次内存访问。
3. 纯链表每个元素要 2 个指针（16B）+ 独立 `malloc` 头（16B），存 1 字节数据花 32+ 字节；纯数组中间插入 O(N)。`quicklist` = 双向链表 + 每节点一个 `listpack`（默认 8KB），块内连续（省内存、cache 友好），块间链表（插入只影响一块）。
4. `dict` 提供 O(1) 的 `ZSCORE`；`skiplist` 提供 O(log N) 的范围查询，且节点存 `span` 使 `ZRANK` 也 O(log N)。不用红黑树：跳表范围查询只需顺着链表走，实现简单（~200 行 vs 旋转变色），且 `span` 天然支持排名。
5. `intset` 是**有序数组**（元素按升序存），所以二分查找 O(log N)。插入时要移动元素（O(N)），但 512 个以内可接受。
6. `ziplist` 每个 entry 存「前一个 entry 的长度」，且长度字段是**变长的**（1/5 字节）。修改一个 entry 导致长度从 1 字节变 5 字节时，**后续 entry 的 `prevlen` 全部要改**，引发**连锁更新（cascade update）**，最坏 O(N²)。`listpack` 改成「只存自己的长度」，不依赖前一个，**没有连锁更新**。
7. String：一次读写整体，改单字段要全量反序列化，**并发改不同字段会互相覆盖**；小对象更紧凑（一次分配）。Hash：可单字段读写，**并发改不同字段互不影响**；`listpack` 时省内存（无重复 key），但超过 128 field 变 `hashtable` **更费**；**7.4 前不能给单 field 设 TTL**。
8. 只要数量：**HyperLogLog**（12KB，0.81% 误差，不可删元素）；ID 稠密且要精确：**Bitmap**（`SETBIT` offset 必须稠密，否则按最大 offset 分配）；要精确 + 要明细 + 要删：**Set**（`intset` 最省，一旦混入非整数就变 `hashtable`）。
9. Stream 有**消费组**（多组独立消费）、**ACK + PEL**（失败可重投）、**按 ID 回溯**、**`MAXLEN` 裁剪**；List 的 `BRPOP` **弹出即丢**，没有确认机制，无法多消费者分摊。
10. `MULTI/EXEC`：命令排队后整体执行，**中间不插入其他客户端命令**，但**不支持回滚**（某条失败其他照样执行）。`Pipeline`：只是**批量发送**，服务端仍可能插入其他命令，**不保证原子**。`Lua`：脚本在服务端**作为一个整体执行**，期间不处理其他命令，**真正原子**。
11. `bigkey` = 单个 key 的**数据量大**（String >10KB，集合 >5000 元素）；`hotkey` = 单个 key 的**访问量大**。bigkey 危害是**阻塞主线程 + 网络拥塞**，解法是拆分 / `UNLINK` / `HSCAN` 分批删；hotkey 危害是**单节点 CPU/网卡打满**，解法是本地缓存 / key 拆分 / 读写分离。
12. **Bitmap**，key = `sign:{userId}:{yyyyMM}`，offset = 当月第几天 - 1。一个月 31 bit ≈ **4 字节/人**，100 万人 = **4 MB**。查天数用 `BITCOUNT`。
13. **ZSet**，member = userId，score = 分数。Top 100 用 `ZREVRANGE 0 99`；我的排名用 `ZREVRANK`。深分页（offset 很大）依然 O(log N + M)，**不要翻到第 10000 页**，改用「游标 + score 区间」（`ZREVRANGEBYSCORE`）。
14. **Hash**。200 个字段超过 `hash-max-listpack-entries=128`，会变 `hashtable`，内存是 `listpack` 的 3~5 倍。**更好的方案**：拆成 `product:1001:base`（Hash，基础字段）和 `product:1001:stock`（String，库存），或者整体用 String + JSON 但只改库存时用 `HSET` 单独存一个 `product:1001:stock` key。
15. 三种可能：① **编码从 `listpack` 转成了 `hashtable`**（某个 field 超长或数量超阈值）；② **`intset` 混入非整数** 转 `hashtable`；③ **内存碎片率上升**（`mem_fragmentation_ratio` > 1.5，大量 `DEL`/`UNLINK` 后 jemalloc 不归还 OS）。用 `OBJECT ENCODING` 抽查 + `INFO memory` 看 `used_memory_rss` vs `used_memory`。
16. ① 先 `MEMORY USAGE` 确认大小；② **绝不能 `DEL`**（阻塞）；③ 用 `UNLINK`（异步释放）；④ 若要控制释放速度，用 `HSCAN` + `HDEL` 分批（每批 100~500，批间 sleep）；⑤ 7.4+ 可配 `lazyfree-lazy-user-del yes` 让 `DEL` 也走异步。

---

## 8. 延伸阅读

- 上一章：本卷导读
- 下一章：Redis 线程模型与持久化
- 第 3 卷第 3 章：`HashMap` 完全解析（对比 `dict` 的 rehash）
- 第 3 卷第 6 章：`TreeMap` 与 `Comparator`（对比跳表的有序结构）
- Redis 官方文档：`OBJECT ENCODING`、`MEMORY USAGE`、`SCAN`
- 《Redis 设计与实现》（黄健宏）：数据结构与对象章节
- Redis 源码：`t_zset.c`（跳表）、`listpack.c`、`quicklist.c`

---

**下一章** → [第 2 章 · Redis 线程模型与持久化](02-Redis线程模型与持久化.md)