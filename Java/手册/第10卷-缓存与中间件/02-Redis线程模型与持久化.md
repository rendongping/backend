# 第 2 章 · Redis 线程模型与持久化

> **一句话结论**：**Redis 快，不是因为它「单线程」，而是因为「纯内存 + 无锁 + IO 多路复用 + 简单协议」；单线程只是这四者的自然结果。**
> **核心矛盾**：**「快」和「不丢」是矛盾的**。RDB 快恢复但会丢数据，AOF 少丢但慢且大，混合持久化是折中。**持久化永远在「丢多少」和「多慢」之间做选择，没有「既不丢也不慢」。**
> **学完的标准**：能说清 `fork` 为什么会卡、`everysec` 到底丢多少、主从切换为什么会丢锁、Cluster 的 `MOVED` 和 `ASK` 有什么区别。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. `epoll` 的 `LT` 和 `ET` 模式 | 第 9 卷第 2 章（Tomcat 的 NIO） |
| 2. 进程 `fork` 与「写时复制 COW」 | 操作系统 / 第 6 卷第 2 章 |
| 3. `fsync` 与页缓存（page cache） | 第 7 卷第 10 章（`redo log` 的刷盘） |
| 4. 主从复制的全量 / 增量 | 第 7 卷第 12 章 |
| 5. 什么是「脑裂」 | 第 10 卷第 11 章 |

**特别提醒**：**第 2 题和第 3 题是本章的地基**。不懂 COW，就无法理解「`fork` 为什么会卡」；不懂 `fsync`，就无法理解 `appendfsync` 三档的真实差异。

---

## 1. 它解决什么问题

### 1.1 两个必答题

**Q1：为什么单线程还能 10 万 QPS？**

很多人答「因为单线程没有锁竞争」。**这只是第四名**。真正的原因按贡献排序：

| # | 原因 | 贡献 |
|---|---|---|
| 1 | **纯内存操作** | 一次 `GET` 只是一次哈希查找，**纳秒级**，不碰磁盘 |
| 2 | **IO 多路复用** | 一个线程用 `epoll` 同时监听上万个连接，**不用为每个连接开线程** |
| 3 | **协议简单 + 零拷贝式解析** | RESP 协议是「`*3\r\n$3\r\nSET\r\n...`」，解析只需指针扫描，无正则无反射 |
| 4 | **无锁无上下文切换** | 单线程执行命令，**不需要任何锁**，也不会有线程切换开销 |

**关键反例**：如果 `GET` 变成一次磁盘 IO（假设 0.1ms），单线程最多 1 万 QPS。**快是因为内存，不是因为单线程。**

**Q2：单线程的瓶颈在哪？**

| 瓶颈 | 表现 | 解法 |
|---|---|---|
| **单核 CPU** | `INFO stats` 的 `instantaneous_ops_per_sec` 到 10 万后上不去 | Cluster 分片（多核） |
| **网络带宽** | `instantaneous_input_kbps` 打满网卡 | 多网卡 / 拆分 / Pipeline |
| **大 key 操作** | 一次 `HGETALL` 卡 200ms，期间所有请求排队 | 拆 key / `HSCAN`（第 1 章） |
| **`fork` 阻塞** | RDB / AOF 重写时主线程卡几十~几百 ms | 调大 `repl-backlog`、控制实例内存 ≤ 10GB |

**这就是 6.0 引入「IO 多线程」的原因**：单线程的瓶颈已经**从 CPU 转到了网络 IO**（`read`/`write` 系统调用 + 协议解析），而**命令执行仍然是单线程**。

### 1.2 持久化要解决什么

```
Redis 进程（内存）
   ↓ 崩溃 / 重启 / 断电
内存全丢 ← 这是「不持久化」的代价
```

**三种选择，没有第四种**：

| 方案 | 丢多少 | 恢复速度 | 文件大小 | 对主线程影响 |
|---|---|---|---|---|
| **不持久化** | 全部 | — | — | 无 |
| **RDB** | 上次快照后**全部** | **快**（直接加载） | **小**（二进制压缩） | `fork` 卡 + COW 内存翻倍 |
| **AOF** | `everysec` 丢 **≤1 秒** | **慢**（重放命令） | **大**（可重写压缩） | `fsync` 卡 + 重写 `fork` |
| **混合（推荐）** | ≤1 秒 | **较快**（RDB 头 + AOF 尾） | 中 | 同 AOF |

**核心矛盾**：**「丢得少」要求「写得勤」，写得勤就「慢」**。`everysec` 是官方给的折中点。

### 1.3 本章要解决的问题

| # | 问题 |
|---|---|
| 1 | Redis 6.0 的「IO 多线程」到底多线程了什么？为什么命令执行还是单线程？ |
| 2 | `fork` 时 Redis 为什么会卡？内存 20GB 的实例 `fork` 要多久？ |
| 3 | COW 会导致「内存翻倍」吗？什么时候真的会翻倍？ |
| 4 | `appendfsync everysec` 为什么可能丢 2 秒？ |
| 5 | AOF 重写期间的新写入怎么处理？ |
| 6 | 主从切换时分布式锁为什么会丢？`min-replicas-to-write` 解决什么？ |
| 7 | Cluster 的 `MOVED` 和 `ASK` 有什么区别？ |

---

## 2. 核心原理

### 2.1 单线程模型：一个 `while` 循环

Redis 的主循环（简化）：

```c
void aeMain(aeEventLoop *eventLoop) {
    while (!eventLoop->stop) {
        // ① 处理到期的时间事件（serverCron 等）
        // ② epoll_wait 等待网络事件，超时时间 = 最近的定时任务时间
        // ③ 处理就绪的读/写事件 → 解析命令 → 执行命令 → 写回响应
        aeProcessEvents(eventLoop, AE_ALL_EVENTS);
    }
}
```

**四个阶段全在一个线程里**：

```
┌─────────────────────────────────────────────────────────┐
│ 单线程（main thread）                                    │
│                                                          │
│  epoll_wait ──→ 读 socket ──→ 解析 RESP ──→ 执行命令     │
│       ↑                                        │         │
│       └──────── 写 socket ←── 编码 RESP ←──────┘         │
└─────────────────────────────────────────────────────────┘
```

**关键点**：**「执行命令」这一步永远不会并发**，所以：

- `INCR` 天然原子（不需要 CAS）
- Lua 脚本天然原子（脚本执行期间不处理其他命令）
- `MULTI/EXEC` 天然「隔离」（但**没有回滚**）

**代价**：**任何一步慢，全部请求排队**。这就是「一个 `KEYS *` 打死整个 Redis」的根源。

### 2.2 Redis 6.0 的 IO 多线程

**多线程了什么**：

```
┌────────────────────────────────────────────────────────────┐
│ main thread                                                 │
│                                                             │
│  ① epoll_wait 收事件（单线程）                              │
│         ↓                                                   │
│  ② 分发给 IO 线程：读 socket + 解析 RESP  ← 【多线程】       │
│         ↓                                                   │
│  ③ 执行命令（单线程！）                     ← 【单线程】     │
│         ↓                                                   │
│  ④ 分发给 IO 线程：编码 RESP + 写 socket    ← 【多线程】     │
└────────────────────────────────────────────────────────────┘
```

| 阶段 | 线程 | 说明 |
|---|---|---|
| `epoll_wait` | 主线程 | 收事件必须单线程（`epoll` 本身线程安全，但分发逻辑复杂） |
| **读 socket + 解析命令** | **IO 线程池** | 这是最耗 CPU 的部分（系统调用 + 协议解析） |
| **执行命令** | **主线程** | 保持原子性，**不能多线程** |
| **写 socket** | **IO 线程池** | 大响应（如 `HGETALL`）的编码和写回 |

**配置**：

```conf
# 默认关闭！
io-threads 4                    # IO 线程数，建议 = CPU 核数，最多 8
io-threads-do-reads yes         # 让 IO 线程也负责读（默认只负责写）
```

**为什么默认关闭？**

- 大多数场景（`< 10 万 QPS`）单线程够用，多线程反而增加复杂度
- **`io-threads` 超过 8 收益递减**（主线程成为瓶颈）
- 开启后**延迟分布会变差**（线程调度 + 同步开销）

**一句话**：**IO 多线程解决的是「网络 IO 打满单核」，不是「命令执行慢」。** 如果你的瓶颈是 `KEYS *` 或大 key，开 100 个 IO 线程也没用。

### 2.3 `bio` 后台线程

除了 IO 线程，Redis 还有几个**后台线程**（`bio` = background IO）：

| 线程 | 作用 | 相关配置 |
|---|---|---|
| `bio_close_file` | 异步关闭文件（AOF / RDB） | — |
| `bio_aof_fsync` | **异步 `fsync` AOF** | `appendfsync everysec` |
| `bio_lazy_free` | **异步释放大对象内存** | `lazyfree-lazy-*` |

**这就是「Redis 是单线程的」这句话不准确的地方**：

```
"Redis 是单线程的"
  ↓ 更准确的说法
"Redis 的命令执行是单线程的，但后台有 3 类线程：IO 线程（6.0+）、bio 线程、以及 fork 出的子进程"
```

**`lazyfree` 相关配置**：

```conf
lazyfree-lazy-eviction no        # 淘汰时异步释放（建议 yes，防淘汰卡顿）
lazyfree-lazy-expire no          # 过期时异步释放（建议 yes，防大 key 过期卡顿）
lazyfree-lazy-server-del no      # 内部删除（如 RENAME 覆盖）异步
lazyfree-lazy-user-del no        # 用户 DEL 也异步（7.0+，等价于 UNLINK）
lazyfree-lazy-user-flush no      # FLUSHALL / FLUSHDB 异步
```

**生产建议**：**`lazyfree-lazy-expire` 和 `lazyfree-lazy-eviction` 一定开 `yes`**。否则一个大 Hash 到期，主线程要几百毫秒释放内存，期间全部请求超时。

### 2.4 RDB：`fork` + COW

#### 2.4.1 两种触发

| 命令 | 阻塞 | 说明 |
|---|---|---|
| `SAVE` | **阻塞主线程** | 生产禁用 |
| `BGSAVE` | 只阻塞 `fork` 那一下 | 后台子进程写文件 |
| 自动触发 | 同 `BGSAVE` | 按 `save <秒> <变更数>` 配置 |

```conf
# 默认配置（Redis 7.x）
save 3600 1        # 1 小时内有 1 次变更
save 300 100       # 5 分钟内有 100 次变更
save 60 10000      # 1 分钟内有 10000 次变更
```

#### 2.4.2 `fork` + COW 全过程

```
① 主进程调用 fork()
   ┌──────────────┐         ┌──────────────┐
   │  主进程       │  fork   │  子进程       │
   │  (内存页表)   │ ──────→ │  (共享同一份  │
   │              │         │   物理内存)   │
   └──────────────┘         └──────────────┘
         ↓ 继续处理请求              ↓ 遍历内存，写 RDB 文件

② 主进程收到写命令（如 SET k v）
   → 触发 COW：复制那一页（4KB）到新物理页
   → 主进程写新页，子进程仍看旧页

③ 子进程写完 RDB，退出；主进程用新 RDB 替换旧文件
```

**`fork` 的耗时**：**与内存大小成正比**，主要是**复制页表**。

| 实例内存 | `fork` 耗时（经验值） |
|---|---|
| 1 GB | ~10 ms |
| 10 GB | ~100 ms |
| 30 GB | ~300~500 ms |
| 50 GB+ | 1 秒以上 |

**`fork` 期间主线程完全阻塞**，所有请求排队。**这就是「单实例内存不要超过 10GB」的由来**。

**查看 `fork` 耗时**：

```bash
redis-cli INFO stats | grep latest_fork_usec
# latest_fork_usec:8721   ← 8.7 ms
```

#### 2.4.3 COW 什么时候真的「内存翻倍」

**很多人误解**：「`fork` 后内存翻倍」。**不对**。COW 只在**写**的时候复制页。

```
最坏情况：RDB 生成期间，主进程把所有 key 都改了一遍
  → 每一页都被复制 → 内存 ≈ 2 倍

最好情况：RDB 生成期间，主进程只读
  → 没有页被复制 → 内存 ≈ 1 倍
```

**关键**：

| 场景 | 内存增长 |
|---|---|
| 读多写少（缓存场景） | **10%~30%** |
| 写密集（计数器、队列） | **可能接近 100%** |
| `maxmemory` 接近物理内存 | **触发 OOM Killer** |

**生产建议**：

- **`maxmemory` ≤ 物理内存的 50%~60%**（给 COW 留空间）
- 或用 `vm.overcommit_memory = 1`（允许超额分配，但 `fork` 失败风险仍在）
- **监控 `used_memory_rss` 与 `used_memory` 的差值**

#### 2.4.4 RDB 文件格式

```
"REDIS0011"        ← 魔数 + 版本
[aux fields]       ← redis-ver / redis-bits / ctime / used-mem
[db 0]             ← SELECTDB 0
  [key1][value1]
  [key2][value2]
...
[EOF]
[8 字节 CRC64]     ← 校验和
```

**特点**：

- **二进制 + LZF 压缩**（对 String 有效，对已压缩数据无效）
- **紧凑**：比 AOF 小得多（同一数据集，AOF 可能是 RDB 的 3~5 倍）
- **加载快**：直接构造对象，不用重放命令
- **不可读**：无法人工检查内容

#### 2.4.5 RDB 的优缺点

| 优点 | 缺点 |
|---|---|
| 文件小、**恢复快** | **丢数据多**（丢最后一次快照后的全部） |
| 适合**备份 / 全量同步** | `fork` 阻塞 + COW 内存风险 |
| 子进程写，主进程影响小 | 数据量大时 `fork` 卡顿明显 |

### 2.5 AOF：追加写日志

#### 2.5.1 三阶段

```
① 命令追加（append）
   执行完写命令 → 以 RESP 格式追加到 aof_buf（内存缓冲）

② 文件写入（write）
   事件循环末尾 → write() 到 AOF 文件（进 page cache）

③ 文件同步（fsync）
   按 appendfsync 策略 → fsync() 刷到磁盘
```

**关键**：**`write()` 只是写到 page cache，不是磁盘**。真正的持久化靠 `fsync()`。

#### 2.5.2 `appendfsync` 三档

| 策略 | 行为 | 丢多少 | 性能 |
|---|---|---|---|
| **`always`** | 每条命令都 `fsync` | **最多丢 1 条** | **极差**（~几百 TPS） |
| **`everysec`**（默认） | 每秒 `fsync` 一次（`bio` 线程） | **≤ 1 秒**（理论上可能 2 秒） | 好 |
| **`no`** | 交给 OS（30 秒刷一次） | **≤ 30 秒** | 最好 |

**为什么 `everysec` 可能丢 2 秒？**

```
t=0.0  fsync 开始（bio 线程）→ 磁盘 IO 繁忙，卡了 1.5 秒
t=1.0  主线程把新命令写入 aof_buf（这些数据在 page cache，未 fsync）
       但 bio 线程还在 fsync 上一批 → 主线程被阻塞（如果 aof_buf 满）
t=1.5  上次 fsync 完成
t=2.0  下一次 fsync 开始
       → t=1.0~2.0 之间写入的数据，如果此刻宕机，全丢
       → 最坏丢 2 秒
```

**Redis 的保护**：如果 `fsync` 超过 2 秒，主线程会**阻塞等待**（`aof_delayed_fsync` 计数 +1），**宁可慢也不丢更多**。

```bash
redis-cli INFO persistence | grep aof_delayed_fsync
```

**这个值 > 0 说明磁盘跟不上**，要么换 SSD，要么降级到 `no`。

#### 2.5.3 AOF 重写

**问题**：`INCR counter` 执行 100 万次，AOF 里有 100 万条命令，但实际只需要 `SET counter 1000000` 一条。

**重写（Rewrite）**：**读当前内存数据，生成「最小命令集」**。

```
重写前 AOF（100 万条 INCR）  →  重写后 AOF（1 条 SET）
重写前 AOF（1000 次 LPUSH）  →  重写后 AOF（1 条 RPUSH k v1 v2 ... v1000）
```

**触发**：

```conf
auto-aof-rewrite-percentage 100    # 比上次重写后大 100%（即翻倍）
auto-aof-rewrite-min-size 64mb     # 且至少 64MB
```

**重写期间的新写入怎么办？**

```
① 主进程 fork 出子进程
② 子进程遍历内存，写「新 AOF 文件」（RDB 格式或命令格式）
③ 同时，主进程把新命令**双写**到：
   - 旧 AOF 文件（保证不丢）
   - aof_rewrite_buf（重写缓冲区）
④ 子进程写完 → 主进程把 aof_rewrite_buf 追加到新文件末尾
⑤ 用新文件替换旧文件
```

**关键点**：**「重写缓冲区」是纯内存**。如果重写时间长 + 写入量大，`aof_rewrite_buf` 会暴涨（**内存风险**）。

**监视**：

```bash
redis-cli INFO persistence
# aof_rewrite_in_progress:0
# aof_rewrite_scheduled:0
# aof_last_bgrewrite_status:ok
# aof_last_write_status:ok
# aof_rewrite_buffer_length  ← 重写缓冲区大小
```

#### 2.5.4 AOF 的优缺点

| 优点 | 缺点 |
|---|---|
| **丢得少**（`everysec` ≤1 秒） | **文件大**（3~5 倍 RDB） |
| **可读**（RESP 文本） | **恢复慢**（重放全部命令） |
| 误删可抢救（改 AOF 删掉 `FLUSHALL`） | 重写有 `fork` 开销 |

### 2.6 混合持久化（4.0+，生产推荐）

```conf
aof-use-rdb-preamble yes    # 默认 yes
```

**结构**：

```
新 AOF 文件 =
┌────────────────────────────┐
│  RDB 格式的全量快照          │  ← 重写时生成，加载快
├────────────────────────────┤
│  AOF 格式的增量命令          │  ← 重写后的新写入，RESP 文本
└────────────────────────────┘
```

**加载流程**：

```
① 看到开头是 "REDIS" → 按 RDB 格式加载全量
② 遇到 AOF 标记 → 切换到 RESP 解析，重放增量
```

**收益**：

| 指标 | RDB | AOF | **混合** |
|---|---|---|---|
| 文件大小 | 小 | 大 | **中** |
| 恢复速度 | 快 | 慢 | **快** |
| 丢数据 | 多 | ≤1 秒 | **≤1 秒** |

**注意**：**混合持久化下，AOF 文件不再是纯文本**，`aof-load-truncated` 的行为也变了（尾部截断仍可修复）。

### 2.7 主从复制

#### 2.7.1 全量同步（`psync` 第一次）

```
从节点                          主节点
  │                              │
  │── PSYNC ? -1 ───────────────→│   ① 从节点不知道主节点 runid
  │                              │
  │←── +FULLRESYNC <runid> <off>─│   ② 主节点回复「要全量」
  │                              │
  │                              │   ③ 主节点 fork → 生成 RDB
  │←── RDB 文件（socket 传输）────│
  │                              │   ④ 传输期间的写命令 → repl_buffer
  │←── repl_buffer 中的命令 ──────│
  │                              │
  │  加载 RDB，重放命令            │
```

**三个关键点**：

| 点 | 说明 |
|---|---|
| **`fork` + RDB** | 全量同步会触发主节点 `fork`，**大实例会卡** |
| **`repl_buffer`** | 传输期间的写命令缓存在内存，**从节点慢 → 主节点内存涨** |
| **`repl-backlog`**（环形缓冲） | 默认 1MB，**太小会导致「增量同步失败 → 又全量」** |

#### 2.7.2 增量同步（断线重连）

```
从节点                          主节点
  │── PSYNC <runid> <offset> ───→│
  │                              │  ① runid 匹配 且 offset 在 backlog 内
  │←── +CONTINUE ────────────────│  ② 只发 offset 之后的命令
```

**如果 `offset` 不在 `repl-backlog` 里** → **退化成全量同步**。

```conf
repl-backlog-size 1mb     # 默认 1MB，生产建议 64mb~256mb
```

**估算**：`backlog` 要能装下「从节点断开期间主节点的写入量」。

```
写入速率 5 MB/s，允许断开 60 秒 → backlog ≥ 300 MB
```

#### 2.7.3 复制积压缓冲区（`repl_backlog`）

```
┌──────────────────────────────────────────┐
│  repl_backlog（环形缓冲，固定大小）        │
│  ┌────┬────┬────┬────┬────┬────┬────┐    │
│  │ 命令│ 命令│ 命令│ 命令│ 命令│ 空  │    │
│  └────┴────┴────┴────┴────┴────┴────┘    │
│         ↑ master_repl_offset              │
│  ↑ repl_backlog_off（最老的数据）          │
└──────────────────────────────────────────┘
```

**监控**：

```bash
redis-cli INFO replication
# master_repl_offset:123456789
# repl_backlog_active:1
# repl_backlog_size:1048576
# repl_backlog_first_byte_offset:122456789
# repl_backlog_histlen:1000000
```

`master_repl_offset - repl_backlog_first_byte_offset` 就是**从节点最多能落后多少字节**。

#### 2.7.4 主从延迟与「读到旧数据」

**复制是异步的**：

```
主节点执行 SET k v  →  立即返回客户端  →  异步发给从节点
                                          ↑ 这里可能有几十 ms 延迟
```

**后果**：

| 场景 | 问题 |
|---|---|
| 写主读从 | **刚写完马上读，可能读不到**（读写分离的经典坑） |
| 分布式锁 | 主节点加锁 → 未同步 → 主节点挂了 → 从节点升主 → **锁丢了**（第 6 章） |
| 缓存更新 | 「更新 DB + 删缓存」，如果删缓存走从节点，可能删不掉 |

**监控延迟**：

```bash
# 主节点
redis-cli INFO replication | grep slave
# slave0:ip=...,state=online,offset=123456,lag=0    ← lag 单位秒

# 从节点
redis-cli INFO replication | grep master_last_io_seconds_ago
```

### 2.8 脑裂与 `min-replicas-to-write`

**脑裂**：网络分区导致**两个主节点同时接受写入**。

```
        ┌── 网络分区 ──┐
  主节点 A            从节点 B
  （仍在接受写）      （被 Sentinel 提升为主）
        │                  │
        └─── 分区恢复 ─────┘
             ↓
        B 成为新主，A 降为从
        A 在分区期间写入的数据 → 被清空（全量同步覆盖）
```

**损失**：分区期间写到 A 的数据**全部丢失**。

**防护**：

```conf
min-replicas-to-write 1        # 至少 1 个从节点
min-replicas-max-lag 10        # 且延迟 ≤ 10 秒
```

**含义**：如果「健康从节点数 < 1」或「延迟 > 10 秒」，**主节点拒绝写入**（返回 `NOREPLICAS` 错误）。

**代价**：**牺牲可用性换一致性**。从节点全挂时，主节点也写不了（CAP 里的 C）。

### 2.9 哨兵（Sentinel）

**职责**：**监控 + 通知 + 自动故障转移 + 配置中心**。

```
┌──────────┐  ┌──────────┐  ┌──────────┐
│Sentinel 1│  │Sentinel 2│  │Sentinel 3│   ← 奇数个，至少 3 个
└────┬─────┘  └────┬─────┘  └────┬─────┘
     │             │             │
     └──────┬──────┴──────┬──────┘
            ↓             ↓
        ┌────────┐   ┌────────┐
        │ Master │──→│ Slave  │
        └────────┘   └────────┘
```

**故障判定（两个条件）**：

| 阶段 | 条件 | 含义 |
|---|---|---|
| **主观下线（SDOWN）** | 单个 Sentinel 在 `down-after-milliseconds` 内 `PING` 无响应 | 我觉得它挂了 |
| **客观下线（ODOWN）** | **`quorum` 个** Sentinel 都认为它 SDOWN | 大家觉得它挂了 |

```conf
sentinel monitor mymaster 127.0.0.1 6379 2    # quorum = 2
sentinel down-after-milliseconds mymaster 30000
sentinel failover-timeout mymaster 180000
sentinel parallel-syncs mymaster 1            # 故障转移后同时同步的从节点数
```

**选主规则**（按优先级）：

1. 排除「下线 / 断线超时」的从节点
2. 选 `replica-priority` 最小的（0 表示永不选为主）
3. 优先级相同 → 选**复制 offset 最大**的（数据最新）
4. 再相同 → 选 `runid` 最小的

**`parallel-syncs` 的坑**：故障转移后，所有从节点都要从新主做全量同步。如果 `parallel-syncs = 10`，10 个从节点同时拉 RDB，**新主会被打挂**。**建议 1~2**。

**客户端的坑**：**Sentinel 不会把新主地址推给客户端**，客户端必须**订阅 Sentinel 的 `+switch-master` 事件**或**每次重连都问 Sentinel**。

```java
// Lettuce 的 Sentinel 配置
RedisURI sentinelUri = RedisURI.builder()
        .withSentinel("sentinel1", 26379)
        .withSentinel("sentinel2", 26379)
        .withSentinelMasterId("mymaster")
        .build();
```

### 2.10 Cluster

#### 2.10.1 槽位与路由

```
16384 个槽（slot）= CRC16(key) % 16384
```

| 节点 | 负责槽位 |
|---|---|
| Node A | 0 ~ 5460 |
| Node B | 5461 ~ 10922 |
| Node C | 10923 ~ 16383 |

**客户端访问错误的节点**：

```
客户端 → Node A: GET user:9999
         ↓
Node A 算 CRC16("user:9999") % 16384 = 12000 → 不属于我
         ↓
Node A 返回 MOVED 12000 192.168.1.3:6379
         ↓
客户端重定向到 Node C，并**更新本地槽位缓存**
```

#### 2.10.2 `MOVED` vs `ASK`

| 错误 | 何时返回 | 客户端行为 | 是否更新缓存 |
|---|---|---|---|
| **`MOVED`** | 槽位**永久**迁移完成 | 重定向到新节点 | **✅ 更新** |
| **`ASK`** | 槽位**正在**迁移中（部分 key 已迁，部分还在） | 先向新节点发 `ASKING`，再发命令 | **❌ 不更新** |

**`ASK` 的场景**：

```
迁移中：槽 12000 从 A 迁到 C
  - key1 已迁到 C
  - key2 还在 A

客户端请求 key2 → A 说「我这儿还有，给你」（正常返回）
客户端请求 key1 → A 说「ASK 12000 → C」（临时重定向）
```

**为什么 `ASK` 不更新缓存？** 因为槽**还没迁完**，下一个 key 可能还在 A。**等迁完，A 会返回 `MOVED`，那时才更新。**

#### 2.10.3 Cluster 的限制

| 限制 | 说明 |
|---|---|
| **多 key 操作必须同槽** | `MGET k1 k2` 若不同槽 → `CROSSSLOT` 错误 |
| **只有 db 0** | 不支持 `SELECT 1` |
| **Lua 脚本的 key 必须同槽** | 否则报错 |
| **事务的 key 必须同槽** | 同上 |
| **`KEYS` 只扫当前节点** | 要全集群扫，得逐节点执行 |

**Hash Tag 解决跨槽**：

```bash
# 用 {} 强制同槽：只对 {} 内的内容算 CRC16
SET {user:1001}:name 张三
SET {user:1001}:age 18
MGET {user:1001}:name {user:1001}:age    # ✅ 同槽，可用
```

**⚠️ 坑**：**Hash Tag 用过头会导致数据倾斜**。如果所有 key 都用 `{all}`，全部落在一个节点。

#### 2.10.4 集群规模

| 项 | 建议 |
|---|---|
| **节点数** | **最少 3 主 3 从**（6 个实例） |
| **单节点内存** | ≤ 10 GB（`fork` + COW 考虑） |
| **槽位分布** | 尽量均匀；迁移用 `redis-cli --cluster reshard` |
| **跨机房** | Cluster **不支持跨机房**（网络延迟导致频繁故障转移），用「单元化 + 上层路由」 |

---

## 3. 正确用法

### 3.1 生产配置模板（单机 / 主从）

```conf
# ── 网络
bind 0.0.0.0
port 6379
protected-mode yes
tcp-backlog 511
timeout 0                    # 不主动断开空闲连接
tcp-keepalive 300

# ── 通用
daemonize no                 # 容器里必须是 no
loglevel notice
databases 16

# ── 持久化：混合持久化
appendonly yes
appendfsync everysec
aof-use-rdb-preamble yes
auto-aof-rewrite-percentage 100
auto-aof-rewrite-min-size 64mb
no-appendfsync-on-rewrite no # 重写期间仍 fsync（安全优先）

# RDB 作为备份（可选）
save 3600 1
save 300 100
save 60 10000
rdbcompression yes
rdbchecksum yes
stop-writes-on-bgsave-error yes    # RDB 失败则停止写入（防「以为在持久化」）

# ── 内存
maxmemory 8gb
maxmemory-policy allkeys-lru
maxmemory-samples 5

# ── lazyfree（关键）
lazyfree-lazy-eviction yes
lazyfree-lazy-expire yes
lazyfree-lazy-server-del yes
lazyfree-lazy-user-flush yes

# ── 慢查询
slowlog-log-slower-than 10000      # 10ms
slowlog-max-len 512

# ── 客户端
maxclients 10000

# ── 主从（从节点配）
replica-read-only yes
repl-backlog-size 64mb
repl-diskless-sync yes             # 无盘复制（不落盘，直接走 socket）
repl-diskless-sync-delay 5

# ── 脑裂防护
min-replicas-to-write 1
min-replicas-max-lag 10

# ── 6.0+ IO 多线程（按需）
# io-threads 4
# io-threads-do-reads yes
```

**几个「为什么」**：

| 配置 | 为什么 |
|---|---|
| `daemonize no` | 容器里 `yes` 会导致容器立刻退出（PID 1 问题） |
| `stop-writes-on-bgsave-error yes` | 防止「磁盘满了但 Redis 还在接写入」导致内存爆 |
| `no-appendfsync-on-rewrite no` | `yes` 会在重写期间暂停 `fsync`，**丢数据风险变大**（但性能好） |
| `repl-diskless-sync yes` | 省一次磁盘写，从节点多时明显（但主节点 `fork` 后要等 `delay` 秒才开始） |

### 3.2 系统层调优

```bash
# ① 关闭 THP（透明大页）—— fork 时复制 2MB 页而非 4KB 页，卡顿放大
echo never > /sys/kernel/mm/transparent_hugepage/enabled

# ② 允许内存超额分配 —— 否则 fork 可能失败
echo 1 > /proc/sys/vm/overcommit_memory

# ③ 文件描述符
ulimit -n 65535
# /etc/security/limits.conf
# * soft nofile 65535
# * hard nofile 65535

# ④ TCP backlog（要 ≤ somaxconn）
sysctl -w net.core.somaxconn=1024
```

**`THP` 是最容易被忽略的一条**：开启 THP 时，COW 复制单位从 4KB 变成 2MB，**`fork` 后的延迟抖动会放大 10 倍以上**。

### 3.3 监控指标清单

```bash
redis-cli INFO
```

| 指标 | 关注点 | 告警阈值 |
|---|---|---|
| `used_memory` / `maxmemory` | 内存使用率 | > 80% |
| `mem_fragmentation_ratio` | 碎片率 | > 1.5 |
| `evicted_keys` | 是否在淘汰 | 持续增长 = 内存不足 |
| `keyspace_hits` / `keyspace_misses` | 命中率 | < 90% |
| `connected_clients` | 连接数 | > `maxclients` 的 80% |
| `blocked_clients` | 阻塞命令（`BLPOP`） | 异常增长 |
| `instantaneous_ops_per_sec` | QPS | 接近单核上限 |
| `latest_fork_usec` | 最近一次 `fork` 耗时 | > 200ms |
| `rdb_last_bgsave_status` | RDB 状态 | `err` |
| `aof_last_write_status` | AOF 写状态 | `err` |
| `aof_delayed_fsync` | `fsync` 延迟次数 | > 0 持续增长 |
| `master_link_status`（从） | 复制链路 | `down` |
| `master_link_down_since_seconds` | 断开时长 | > 60s |
| `master_repl_offset` 差值 | 复制延迟字节数 | 持续增大 |
| `slowlog` | 慢命令 | 有 `> 10ms` 的命令 |
| `total_net_input_bytes` | 网络流量 | 接近带宽 |

**一句话**：**`used_memory`、`evicted_keys`、`latest_fork_usec`、`master_link_status` 这四个是必看项。**

### 3.4 常见运维操作

```bash
# ── 手动触发 RDB
BGSAVE

# ── 手动触发 AOF 重写
BGREWRITEAOF

# ── 检查 AOF 文件
redis-check-aof --fix appendonly.aof

# ── 检查 RDB 文件
redis-check-rdb dump.rdb

# ── 在线修改配置（不用重启）
CONFIG SET maxmemory 12gb
CONFIG SET appendfsync everysec
CONFIG REWRITE            # 写回配置文件

# ── 查看慢查询
SLOWLOG GET 10
SLOWLOG RESET

# ── 查看客户端
CLIENT LIST
CLIENT KILL ID 12345

# ── 查看复制
INFO replication

# ── 集群操作
redis-cli --cluster check 127.0.0.1:7000
redis-cli --cluster reshard 127.0.0.1:7000
redis-cli --cluster add-node ...
```

---

## 4. 版本对照

| 版本 | 关键变化 |
|---|---|
| **2.8** | `PSYNC`（增量复制）、Sentinel 稳定版 |
| **3.0** | **Cluster**、`WAIT` 命令 |
| **4.0** | **`UNLINK` / `lazyfree`**、**混合持久化**、`SWAPDB`、模块化 |
| **5.0** | **`Stream`**、`CLIENT UNBLOCK`、`CLIENT ID` |
| **6.0** | **IO 多线程**、**ACL**、**`RESP3`**、`repl-diskless-sync` 改进、`STRALGO` |
| **6.2** | `CLIENT KILL` 增强、`COPY`、`GETDEL`/`GETEX`、`WAITAOF`（7.0） |
| **7.0** | **`listpack` 全面替代 `ziplist`**、**`FUNCTION`**、**`Sharded Pub/Sub`**、**`WAITAOF`**、**AOF 多文件（`appenddirname`）** |
| **7.2** | `Set` 的 `listpack` 编码、`CLIENT NO-EVICT` |
| **7.4** | **Hash field 级 TTL**、`lazyfree` 按字节限制 |

**7.0 的 AOF 多文件**（重要）：

```
appendonlydir/
  ├── appendonly.aof.1.base.rdb      ← 基础（RDB 或 AOF）
  ├── appendonly.aof.1.incr.aof      ← 增量
  └── appendonly.aof.manifest        ← 清单
```

**好处**：重写时**不需要「双写 + 重写缓冲区」**，直接切新文件，**消除了重写期间的内存暴涨风险**。

**7.0 的 `WAITAOF`**：等待 AOF 被 `fsync` 到磁盘（`always` / `everysec` 语义），**类似 MySQL 的 `sync_binlog`**。

**Spring Boot 3.x 配置**：

```yaml
spring:
  data:
    redis:
      host: localhost
      port: 6379
      timeout: 2s
      # ── 哨兵
      sentinel:
        master: mymaster
        nodes: sentinel1:26379,sentinel2:26379,sentinel3:26379
      # ── 集群（二选一）
      # cluster:
      #   nodes: node1:6379,node2:6379,node3:6379
      #   max-redirects: 3
      lettuce:
        pool:
          max-active: 16
          max-idle: 8
          min-idle: 2
          max-wait: 1s
        shutdown-timeout: 200ms
```

---

## 5. 对比与选型

### 5.1 持久化方案对比

| 维度 | 不持久化 | RDB | AOF(`everysec`) | **混合（推荐）** |
|---|---|---|---|---|
| 丢数据 | 全部 | 最后一次快照后 | ≤1 秒 | ≤1 秒 |
| 恢复速度 | — | **最快** | 慢（重放） | 快 |
| 文件大小 | — | **最小** | 最大 | 中 |
| `fork` 阻塞 | 无 | 有 | 有（重写时） | 有（重写时） |
| 主线程影响 | 无 | 中 | 中 | 中 |
| CPU 开销 | 最低 | 中（压缩） | 高（`fsync`） | 高 |
| 适用 | **纯缓存**（可回源） | 备份 / 全量同步 | 数据重要 | **生产默认** |

**决策**：

```
纯缓存，丢了能回源重建 → 不开持久化（性能最好，但重启后缓存雪崩，第 4 章）
数据重要，能接受丢 1 秒 → 混合持久化
数据极其重要，1 条都不能丢 → appendfsync always（性能掉一个数量级）+ 主从
```

**⚠️ 注意**：**「不开持久化」不是「没有风险」**。重启后缓存全空 → 所有请求打 DB → **DB 被打挂**（缓存雪崩）。**至少开 RDB 用于重启预热。**

### 5.2 部署形态对比

| 形态 | 容量 | 可用性 | 运维复杂度 | 适用 |
|---|---|---|---|---|
| **单机** | 单机内存 | ❌（挂了就没了） | 低 | 开发 / 非核心 |
| **主从** | 单机内存（读扩展） | 中（需手动切主） | 低 | 读多写少 |
| **哨兵** | 单机内存 | ✅（自动故障转移） | 中 | **中小规模首选** |
| **Cluster** | 多机内存之和 | ✅（自动分片 + 转移） | 高 | 大数据量 / 高 QPS |
| **云托管** | 弹性 | ✅ | 最低 | **团队无人运维时首选** |

**选型建议**：

| 场景 | 建议 |
|---|---|
| 数据 < 10GB，QPS < 5 万 | **哨兵 3 节点**（简单够用） |
| 数据 10~100GB | **Cluster 3 主 3 从** |
| 数据 > 100GB | 先问「真的都要放 Redis 吗」，再考虑 Cluster + 冷热分离 |
| 团队 < 5 人 | **用云 Redis**，别自建 |

### 5.3 复制方式对比

| 方式 | 说明 | 优点 | 缺点 |
|---|---|---|---|
| **全量（`FULLRESYNC`）** | 传整个 RDB | 一定能成功 | `fork` + 传输慢 + 内存涨 |
| **增量（`+CONTINUE`）** | 从 `backlog` 补命令 | 快 | `backlog` 太小会退化 |
| **无盘复制（`repl-diskless-sync`）** | RDB 不落盘，直接 socket 传 | 省磁盘 IO | 主节点要等 `delay` 秒才开始 |

---

## 6. 常见坑

### 6.1 坑一：以为「单线程 = 不用担心并发」

```java
// ❌ 以为 Redis 单线程所以「读-改-写」是原子的
Integer stock = (Integer) redis.opsForValue().get("stock:1001");
if (stock > 0) {
    redis.opsForValue().decrement("stock:1001");
    createOrder();
}
// 两个线程同时读到 stock=1 → 都判断 >0 → 都减 → stock=-1
```

**单线程只保证「单条命令」原子，不保证「多条命令的组合」原子。** 要用 Lua 或 `DECR` 返回值判断：

```java
// ✅ 用 DECR 的返回值（原子）
Long after = redis.opsForValue().decrement("stock:1001");
if (after == null || after < 0) {
    redis.opsForValue().increment("stock:1001");   // 回补
    throw new BizException("库存不足");
}
```

### 6.2 坑二：`maxmemory` 设成物理内存的 90%

```
物理内存 16GB
maxmemory 14GB
RDB fork 时 COW 增长 30% → 14 * 1.3 = 18.2GB > 16GB
→ OOM Killer 杀进程
```

**建议**：`maxmemory` ≤ 物理内存的 **50%~60%**。

### 6.3 坑三：`fork` 时 THP 导致卡顿放大

```bash
# ❌ 默认 often/madvise
cat /sys/kernel/mm/transparent_hugepage/enabled
# [always] madvise never

# ✅ 必须关
echo never > /sys/kernel/mm/transparent_hugepage/enabled
```

**THP 开启时，COW 复制单位是 2MB**（而不是 4KB）。`fork` 后写入密集时，**延迟抖动会放大 10 倍以上**。

### 6.4 坑四：`repl-backlog` 太小导致反复全量同步

```bash
redis-cli INFO replication
# sync_full:156        ← 156 次全量同步！
# sync_partial_ok:3
# sync_partial_err:153 ← 153 次增量失败
```

**`sync_full` 持续增长 = `backlog` 不够大**。

```conf
repl-backlog-size 64mb     # 默认 1mb，太小
```

### 6.5 坑五：从节点 `replica-read-only no`

```conf
replica-read-only no    # ❌ 允许从节点写入
```

**后果**：

- 从节点写入的数据**不与主节点同步**
- 主从切换后**数据丢失**
- 从节点升主后，**数据与旧主冲突**

**生产必须 `yes`**。

### 6.6 坑六：以为「主从切换不丢数据」

```
主节点 A 执行 SET k v → 返回客户端成功
                        ↓ 异步复制（还没到从节点 B）
                    A 宕机
                        ↓
                    B 升为主
                        ↓
                    GET k → nil    ← 数据丢了
```

**这就是「Redis 主从是异步复制」的代价**。要减少丢失：

```conf
min-replicas-to-write 1
min-replicas-max-lag 10
# 或客户端用 WAIT 命令
WAIT 1 100    # 等 1 个从节点确认，超时 100ms
```

**⚠️ `WAIT` 只是「等到确认」，不保证「故障后不丢」**（从节点可能还没持久化就挂了）。

### 6.7 坑七：Cluster 下用 `KEYS` 扫全库

```bash
# ❌ 只扫当前节点
KEYS user:*

# ✅ 逐节点扫（或用 --cluster call）
redis-cli --cluster call 127.0.0.1:7000 KEYS 'user:*'
```

### 6.8 坑八：Cluster 下多 key 跨槽

```bash
# ❌ CROSSSLOT
MGET user:1 user:2

# ✅ 同槽
MGET {user}:1 {user}:2
```

**批量操作在 Cluster 下的正确做法**：**客户端按槽分组，逐组发 `MGET`**。

### 6.9 坑九：`stop-writes-on-bgsave-error no`

```conf
stop-writes-on-bgsave-error no    # ❌ 磁盘满了还在写
```

**后果**：RDB 一直失败（磁盘满），但 Redis **继续接受写入**，内存涨到 `maxmemory` 后开始淘汰，**淘汰完又继续写**，最终 OOM。

**生产必须 `yes`**（让 Redis 在持久化失败时拒写，暴露问题）。

### 6.10 坑十：`appendfsync always` 用在生产

```conf
appendfsync always    # 每条命令都 fsync
```

**性能**：从 10 万 QPS 掉到 **几百~几千 QPS**（取决于磁盘 `fsync` 延迟）。

**只有「绝对不能丢 1 条」的场景才用**，且要配 SSD + 主从。

### 6.11 坑十一：`no-appendfsync-on-rewrite yes` 以为更安全

```conf
no-appendfsync-on-rewrite yes    # 重写期间不 fsync
```

**实际是「更不安全」**：重写期间（可能几十秒）**完全不 `fsync`**，如果这期间宕机，**AOF 尾部全部丢失**。

**`yes` 的唯一好处是「重写期间不卡」**。**安全优先用 `no`。**

### 6.12 坑十二：Sentinel 只部署 2 个

```
Sentinel 1 ─┐
Sentinel 2 ─┴─→ 网络分区 → 1 个认为主挂了，1 个认为没挂
                → quorum 无法达成（或误判）
```

**必须奇数个，至少 3 个**，且**分布在不同机器/可用区**。

### 6.13 坑十三：`parallel-syncs` 设太大

```conf
sentinel parallel-syncs mymaster 10    # ❌ 10 个从节点同时全量同步
```

**后果**：故障转移后，新主被 10 个 `fork` + RDB 传输打挂，**引发二次故障**。

**建议 1~2**。

### 6.14 坑十四：客户端不处理 `MOVED` / `ASK`

```java
// ❌ 用普通 Jedis 连 Cluster
Jedis jedis = new Jedis("node1", 6379);
jedis.get("user:9999");   // 抛 MOVED 异常
```

**必须用 `JedisCluster` / `Lettuce` 的集群模式**，它们内置重定向处理 + 槽位缓存。

### 6.15 坑十五：`maxclients` 打满后新连接被拒

```bash
redis-cli INFO clients
# connected_clients:10000
# maxclients:10000
# rejected_connections:12345   ← 被拒的连接数
```

**原因**：

- 客户端连接池配置过大（每个实例 16 × 100 个实例 = 1600）
- **连接泄漏**（没 `close()`）
- 每个请求新建连接（**最常见**）

**排查**：

```bash
CLIENT LIST | awk '{print $2}' | sort | uniq -c | sort -rn | head
# 看哪个 IP 连接最多
```

### 6.16 坑十六：`timeout 0` + 客户端不设超时

```conf
timeout 0    # 服务端永不主动断开空闲连接
```

**后果**：客户端崩溃后连接不释放（TCP 半开），**连接数只增不减**。

**建议**：

- 服务端 `timeout 300`（5 分钟）
- 客户端 `tcp-keepalive` + 连接池 `max-idle` / `min-evictable-idle-time`

### 6.17 坑十七：用 `SAVE` 做备份

```bash
SAVE    # ❌ 阻塞主线程，直到 RDB 写完
```

**10GB 实例 `SAVE` 会阻塞几秒到几十秒**，期间全部请求超时。**用 `BGSAVE`**。

### 6.18 坑十八：AOF 文件损坏直接删

```bash
# ❌ 直接删 aof → 数据全丢
rm appendonly.aof

# ✅ 先尝试修复
redis-check-aof --fix appendonly.aof
# 会截断最后一个不完整命令
```

### 6.19 坑十九：主从版本不一致

**从节点的版本必须 ≥ 主节点**。低版本从节点可能**无法解析高版本命令**（如 7.0 的 `FUNCTION`），导致复制中断。

```bash
redis-cli INFO server | grep redis_version
```

### 6.20 坑二十：以为 Cluster 能跨机房

```
机房 A: Node 1, 2, 3
机房 B: Node 4, 5, 6
```

**问题**：

- 跨机房延迟（1~5ms）让 `gossip` 心跳超时 → **误判节点下线**
- 槽位迁移跨机房 → **超时/失败**
- 故障转移跨机房 → **脑裂**

**正确做法**：**每个机房独立 Cluster（单元化），上层做数据路由/同步**。

---

## 7. 自测

### 概念问

1. Redis 单线程为什么快？按贡献排序说 4 个原因。
2. Redis 6.0 的 IO 多线程多线程了哪一步？为什么命令执行不能多线程？
3. `bio` 线程有哪几类？`lazyfree` 解决什么问题？
4. `fork` 的耗时与什么成正比？为什么单实例内存建议 ≤ 10GB？
5. COW 什么时候会导致内存接近翻倍？
6. `appendfsync everysec` 为什么最坏丢 2 秒？
7. AOF 重写期间的新写入怎么处理？7.0 之后有什么变化？
8. `MOVED` 和 `ASK` 的区别？为什么 `ASK` 不更新客户端缓存？
9. 主观下线（SDOWN）和客观下线（ODOWN）的区别？
10. `min-replicas-to-write` 解决什么问题？代价是什么？

### 对比问

11. RDB / AOF / 混合持久化，各自丢多少、恢复多快、文件多大？
12. 主从 / 哨兵 / Cluster，怎么选？
13. `repl-diskless-sync` 的优缺点？
14. `no-appendfsync-on-rewrite yes` 和 `no` 怎么选？
15. 全量同步 vs 增量同步，什么时候退化？

### 场景问

16. 「Redis 内存 20GB，每次 `BGSAVE` 业务就抖动」——怎么排查和优化？
17. 「从节点 `master_link_status:down`，日志报 `MASTER_TIMEOUT`」——可能原因？
18. 「Cluster 迁移槽位时，客户端大量报 `ASK` 和 `MOVED`」——正常吗？要注意什么？
19. 「Sentinel 故障转移后，新主上的数据比旧主少」——为什么？怎么减少？
20. 「AOF 文件 50GB，重启恢复要 20 分钟」——怎么优化？

### 参考答案要点

1. ① **纯内存**（纳秒级，不碰磁盘）；② **IO 多路复用**（`epoll` 一个线程管上万连接）；③ **协议简单**（RESP 指针扫描，无反射/正则）；④ **无锁 + 无上下文切换**（单线程执行命令）。
2. 多线程了「**读 socket + 解析 RESP**」和「**编码 RESP + 写 socket**」；**命令执行仍单线程**，因为要保持原子性（`INCR`、Lua、`MULTI` 都依赖「命令串行执行」）。瓶颈从 CPU 转到网络 IO 时才需要开。
3. `bio_close_file`（异步关文件）、`bio_aof_fsync`（异步 `fsync`）、`bio_lazy_free`（异步释放内存）。`lazyfree` 解决「大 key 删除/过期时阻塞主线程」——`UNLINK` 就是它。
4. 与**内存大小**成正比（主要是复制页表）。1GB≈10ms，10GB≈100ms，30GB≈300~500ms。`fork` 期间主线程**完全阻塞**，所以单实例 ≤10GB 是为了把 `fork` 卡顿控制在 100ms 内。
5. RDB/AOF 重写期间，主进程**修改了大量内存页** → 每页都触发 COW 复制。**写密集场景 + `maxmemory` 接近物理内存**时最危险，可能 OOM。
6. `fsync` 可能因为磁盘繁忙卡住 >1 秒；这期间新命令写进 `aof_buf` 但未 `fsync`；下一次 `fsync` 才覆盖 → 最坏丢 2 秒。Redis 用「`fsync` 超过 2 秒就阻塞主线程」来兜底（`aof_delayed_fsync` 计数）。
7. 主进程**双写**：旧 AOF（保证不丢）+ `aof_rewrite_buf`（内存）；子进程写完后把 `aof_rewrite_buf` 追加到新文件。**7.0 改成多文件**（`base` + `incr` + `manifest`），重写时直接切新文件，**消除了重写缓冲区内存暴涨**。
8. `MOVED` = 槽位**已永久迁移**，客户端**要更新槽位缓存**；`ASK` = 槽位**正在迁移**，只是「这个 key 临时在那边」，**不能更新缓存**（因为其他 key 可能还在旧节点）。`ASK` 要先发 `ASKING` 命令。
9. **SDOWN**：单个 Sentinel 在 `down-after-milliseconds` 内 `PING` 无响应（「我觉得它挂了」）；**ODOWN**：**`quorum` 个** Sentinel 都认为 SDOWN（「大家觉得它挂了」），才触发故障转移。
10. 解决**脑裂**：分区期间旧主仍在写，但「健康从节点数 < N」或「延迟 > M 秒」时**拒绝写入**（返回 `NOREPLICAS`）。代价是**牺牲可用性**（从节点全挂时主也写不了）。
11. RDB：丢「上次快照后全部」，恢复最快，文件最小；AOF(`everysec`)：丢 ≤1 秒，恢复慢（重放），文件最大；混合：丢 ≤1 秒，恢复快（RDB 头直接加载），文件中。
12. <10GB 且 QPS<5 万 → **哨兵 3 节点**；10~100GB → **Cluster 3 主 3 从**；团队无人运维 → **云 Redis**；纯开发 → 单机。
13. 优点：RDB **不落盘**，省磁盘 IO，从节点多时快；缺点：主节点 `fork` 后要等 `repl-diskless-sync-delay`（默认 5 秒）才开始传，**故障转移变慢**；且主节点要**在内存里保留 RDB**（或用 socket 直传）。
14. `yes`：重写期间不 `fsync`，**不卡但可能丢几十秒数据**；`no`：**安全优先**（重写期间仍 `fsync`），但可能因磁盘 IO 竞争变慢。**生产默认 `no`**。
15. 从节点重连时 `PSYNC <runid> <offset>`，如果 **`runid` 不匹配**（主节点重启/切换）或 **`offset` 不在 `repl-backlog` 范围内**（落后太多）→ 退化为全量同步。
16. ① 看 `latest_fork_usec`（>200ms 就是问题）；② **关 THP**（最大收益，常能降 10 倍）；③ 控制实例内存 ≤10GB，**拆成多个实例**；④ 检查是否写密集（COW 复制多）；⑤ 考虑「主从分离」：让从节点做 RDB 备份（`主不落盘，从落盘`）；⑥ 7.0+ 用 AOF 多文件减少重写开销。
17. ① 网络不通/防火墙；② 主节点 `maxclients` 满；③ 主节点 `fork` 卡太久，`repl-timeout`（默认 60s）超时；④ `repl-backlog` 被覆盖导致重同步；⑤ 主节点负载太高，`PING` 响应慢；⑥ 从节点自己卡住（`fork`、大 key 操作）。
18. **正常**。迁移期间部分 key 返回 `ASK`（临时重定向），迁完后返回 `MOVED`（永久）。注意：① 客户端要正确处理 `ASKING`；② 迁移期间**延迟会升高**（`MIGRATE` 是同步阻塞的）；③ **一次迁少量槽**（如 100 个），避免长时间抖动；④ 迁移大 key 会卡（先用 `--bigkeys` 找出来提前处理）。
19. 因为**复制是异步的**：旧主在故障前写入但未同步到从节点的数据，切换后**永久丢失**。减少方法：① `min-replicas-to-write 1` + `min-replicas-max-lag 10`（牺牲可用性）；② 客户端写后 `WAIT 1 100`；③ 业务层「写后读主」+ 对账补偿。
20. ① **开混合持久化**（`aof-use-rdb-preamble yes`），RDB 头加载快得多；② **定期 `BGREWRITEAOF`** 控制文件大小；③ 7.0+ 多文件 AOF；④ 恢复慢的根因是「重放命令」，如果必须很快恢复，考虑「定期 RDB 备份 + 只保留短窗口 AOF」；⑤ 更大内存的机器 + SSD。

---

## 8. 延伸阅读

- 上一章：Redis 数据类型与场景
- 下一章：过期删除与内存淘汰
- 第 9 卷第 2 章：Tomcat 架构与请求处理（`epoll` 的 `LT`/`ET`）
- 第 7 卷第 10 章：三大日志与两阶段提交（`fsync` / `redo log` 对比）
- 第 7 卷第 12 章：主从复制、分库分表
- 第 6 卷第 4 章：垃圾回收算法（COW 与「引用计数」的对比）
- Redis 官方文档：`Persistence`、`Replication`、`Sentinel`、`Cluster specification`
- 《Redis 设计与实现》：RDB / AOF / 复制章节
- Redis 源码：`server.c`（`serverCron`）、`rdb.c`、`aof.c`、`replication.c`

---

**下一章** → [第 3 章 · 过期删除与内存淘汰](03-过期删除与内存淘汰.md)