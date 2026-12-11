# 第 8 章 · MVCC 原理

> **一句话结论**：MVCC（Multi-Version Concurrency Control，多版本并发控制）让**读不加锁、读写不阻塞**。
> 三个组成部分：**隐藏字段（`trx_id`、`roll_pointer`）** + **undo log 版本链** + **ReadView**。
> `SELECT` 时沿版本链找到「对当前 ReadView 可见」的那个版本。
> **RC 和 RR 的唯一区别就是 ReadView 的生成时机**：RC 每次 `SELECT` 都生成，RR 只在第一次 `SELECT` 生成。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 事务隔离级别 | 本卷第 7 章 |
| 2. 快照读 vs 当前读 | 本卷第 7 章 |
| 3. undo log 是什么 | 本章 2.2 会讲 |

---

## 1. 它解决什么问题

**没有 MVCC 时的读写冲突**：

```
事务 A：SELECT * FROM t WHERE id = 1;   -- 想读
事务 B：UPDATE t SET x = 2 WHERE id = 1; -- 想写
```

**只有锁的方案**：读加共享锁、写加排他锁 → **读阻塞写，写阻塞读**，并发极差。

**MVCC 的方案**：写操作产生**新版本**，读操作读**旧版本**，两者互不阻塞。

```sql
-- 会话 A（RR）
BEGIN;
SELECT * FROM t_order WHERE id = 1;   -- 读到 amount = 100

-- 会话 B
BEGIN;
UPDATE t_order SET amount = 200 WHERE id = 1;
COMMIT;

-- 会话 A（还在同一事务里）
SELECT * FROM t_order WHERE id = 1;   -- 仍然读到 100！(MVCC 生效)
COMMIT;
```

---

## 2. 核心原理

### 2.1 InnoDB 的三个隐藏字段

每行数据除了业务字段，还有 3 个隐藏字段：

| 隐藏字段 | 长度 | 含义 |
|---|---|---|
| `DB_TRX_ID` | 6 字节 | **最后修改这行的事务 ID** |
| `DB_ROLL_PTR` | 7 字节 | **回滚指针**，指向 undo log 中的上一个版本 |
| `DB_ROW_ID` | 6 字节 | 隐藏主键（**只有没有主键时才生成**） |

**事务 ID（`trx_id`）**：

- 全局递增，每开启一个**写事务**就分配一个
- **只读事务不分配 `trx_id`**（这是只读事务的优化）
- 存储在 `information_schema.INNODB_TRX` 中

**注意**：`trx_id` 是**事务 ID**，不是线程 ID，也不是连接 ID。

### 2.2 undo log 版本链

每次 `UPDATE` 都会：

1. 把**旧版本**写入 undo log
2. 修改当前行，`DB_TRX_ID` = 当前事务 ID
3. `DB_ROLL_PTR` 指向 undo log 中的旧版本

**示例**：

```sql
-- 初始：id=1, amount=100，由 trx_id=10 插入
-- 事务 20：UPDATE amount = 200
-- 事务 30：UPDATE amount = 300
```

**版本链**：

```
当前行（最新版本）
┌────────────────────────────────┐
│ id=1, amount=300               │
│ DB_TRX_ID = 30                 │
│ DB_ROLL_PTR ──────────┐        │
└───────────────────────┼────────┘
                        ↓
              undo log（版本 2）
              ┌────────────────────────┐
              │ id=1, amount=200       │
              │ DB_TRX_ID = 20         │
              │ DB_ROLL_PTR ──────┐    │
              └───────────────────┼────┘
                                  ↓
                        undo log（版本 1）
                        ┌────────────────────────┐
                        │ id=1, amount=100       │
                        │ DB_TRX_ID = 10         │
                        │ DB_ROLL_PTR = null     │
                        └────────────────────────┘
```

**关键**：`DB_ROLL_PTR` 形成一条**单向链表**，从新到旧。

### 2.3 ReadView 的四个关键字段

`ReadView` 是事务在某个时刻的「**快照**」，记录「哪些事务我还看不见」。

```cpp
class ReadView {
    trx_id_t    m_low_limit_id;    // ① 高水位：>= 这个值的事务都不可见
    trx_id_t    m_up_limit_id;     // ② 低水位：< 这个值的事务都可见
    trx_id_t    m_creator_trx_id;  // ③ 创建这个 ReadView 的事务 ID
    ids_t       m_ids;             // ④ 生成 ReadView 时"活跃"的事务 ID 列表
};
```

| 字段 | 含义 |
|---|---|
| `m_ids` | 生成 ReadView 时，**还没提交**的所有事务 ID（升序数组） |
| `m_up_limit_id` | `m_ids` 中的**最小值**（低水位） |
| `m_low_limit_id` | 生成 ReadView 时**下一个要分配的事务 ID**（高水位） |
| `m_creator_trx_id` | 创建该 ReadView 的事务 ID |

**示例**：

```
当前活跃事务：[20, 30, 40]
下一个要分配的事务 ID：50
创建者事务 ID：35

m_ids        = [20, 30, 40]
m_up_limit_id  = 20
m_low_limit_id = 50
m_creator_trx_id = 35
```

### 2.4 可见性判断算法

**遍历版本链，对每个版本的 `trx_id` 做判断**：

```
对于版本链上某个版本的 trx_id：

① trx_id == m_creator_trx_id
   → 【可见】（自己改的，当然能看到）

② trx_id < m_up_limit_id
   → 【可见】（这个事务在我生成 ReadView 之前就提交了）

③ trx_id >= m_low_limit_id
   → 【不可见】（这个事务在我生成 ReadView 之后才开启）

④ m_up_limit_id <= trx_id < m_low_limit_id
   → 查 m_ids：
      ├─ trx_id 在 m_ids 中 → 【不可见】（生成 ReadView 时它还活着）
      └─ trx_id 不在 m_ids 中 → 【可见】（生成 ReadView 前已提交）
```

**如果不可见，就顺着 `DB_ROLL_PTR` 找下一个版本，直到找到可见的或链表结束**。

**完整流程图**：

```
读取行记录
    ↓
取该行 DB_TRX_ID
    ↓
┌─────────────────────────────┐
│ trx_id == creator_trx_id ?  │──是──→ 返回该版本
└─────────────────────────────┘
    │否
┌─────────────────────────────┐
│ trx_id < up_limit_id ?      │──是──→ 返回该版本
└─────────────────────────────┘
    │否
┌─────────────────────────────┐
│ trx_id >= low_limit_id ?    │──是──→ 不可见，找下一版本
└─────────────────────────────┘
    │否
┌─────────────────────────────┐
│ trx_id 在 m_ids 中 ?        │──是──→ 不可见，找下一版本
└─────────────────────────────┘
    │否
    ↓
  返回该版本
```

### 2.5 RC 与 RR 的唯一区别

| | RC（读已提交） | RR（可重复读） |
|---|---|---|
| ReadView 生成时机 | **每次 `SELECT` 都生成新的** | **只在事务第一次 `SELECT` 时生成** |
| 效果 | 每次都能看到最新已提交 | 整个事务看到同一份快照 |
| 不可重复读 | 会 | 不会 |

**RC 的行为**：

```sql
-- 会话 A（RC）
BEGIN;
SELECT amount FROM t_order WHERE id = 1;   -- ReadView #1，读到 100

-- 会话 B
UPDATE t_order SET amount = 200 WHERE id = 1;
COMMIT;

-- 会话 A
SELECT amount FROM t_order WHERE id = 1;   -- ReadView #2，读到 200 ✓
```

**RR 的行为**：

```sql
-- 会话 A（RR）
BEGIN;
SELECT amount FROM t_order WHERE id = 1;   -- ReadView 生成，读到 100

-- 会话 B
UPDATE t_order SET amount = 200 WHERE id = 1;
COMMIT;

-- 会话 A
SELECT amount FROM t_order WHERE id = 1;   -- 复用 ReadView，仍读到 100 ✓
```

**这就是全部区别**。MVCC 的其他机制（隐藏字段、版本链、可见性算法）完全相同。

### 2.6 快照读的「快照」到底是什么

**误区**：「快照是事务开始时把所有数据复制一份」。

**真相**：**没有任何数据被复制**。ReadView 只是 4 个数字/数组。数据仍然是**实时从磁盘/内存读的**，只是读出来后按 ReadView 判断「这个版本能不能给我看」，不能看就顺着版本链往回找。

**所以**：

- RR 事务开始时不会变慢（不复制数据）
- 但**长事务会导致 undo log 无法清理**（因为老版本可能还有人要读）

### 2.7 undo log 何时可以清理

**purge 线程**会清理「不再需要」的 undo log。

**判断标准**：**没有任何 ReadView 需要这个版本**。

```sql
-- 查看 purge 进度
SHOW ENGINE INNODB STATUS\G
-- 看 "History list length"

-- 查看当前最老的事务
SELECT * FROM information_schema.INNODB_TRX
ORDER BY trx_started LIMIT 1;
```

**长事务的危害就用这里解释**：

```
事务 A（RR）在 10:00 开始，一直不提交
→ 事务 A 的 ReadView 一直存在
→ 10:00 之后所有被修改的行，旧版本都不能 purge
→ undo log 不断膨胀
→ 磁盘涨、查询变慢（版本链太长）
```

### 2.8 当前读为什么不用 MVCC

`SELECT ... FOR UPDATE`、`UPDATE`、`DELETE` 必须看到**最新数据**（否则会基于旧数据更新，导致更新丢失）。

```sql
-- 假设 MVCC 也作用于当前读
-- 会话 A（RR）
BEGIN;
UPDATE t_order SET amount = amount - 100 WHERE id = 1;  -- 若基于旧版本 100 → 变成 0

-- 会话 B 已经把它改成 200
-- 若 A 基于旧版本算，结果 0，丢失了 B 的修改
```

**所以当前读**：

1. 读**最新已提交版本**
2. 加锁（`FOR UPDATE` 加排他锁，`FOR SHARE` 加共享锁）
3. 保证「读到的一定不会被别人改」

### 2.9 MVCC 与幻读的关系

**快照读下的幻读**：

```sql
-- 会话 A（RR）
BEGIN;
SELECT * FROM t_user WHERE age > 20;   -- ReadView 生成，5 行

-- 会话 B
INSERT INTO t_user (name, age) VALUES ('new', 25);
COMMIT;

-- 会话 A
SELECT * FROM t_user WHERE age > 20;   -- 仍 5 行（新行的 trx_id 在 m_ids 之后，不可见）
```

**新插入的行对 A 不可见**，因为它的 `trx_id >= m_low_limit_id`。**MVCC 天然解决了快照读的幻读**。

**当前读下的幻读**靠**间隙锁**解决（见第 9 章）。

### 2.10 MVCC 的局限

| 局限 | 说明 |
|---|---|
| **只对快照读有效** | 当前读必须加锁 |
| **只对 InnoDB 有效** | MyISAM 没有 MVCC |
| **不解决写-写冲突** | 两个事务改同一行，仍然要锁 |
| **长事务代价大** | undo log 膨胀 |
| **只保证「读已提交」及以上** | RU 级别下 MVCC 不生效 |

---

## 3. 正确用法

### 3.1 理解「同一事务看到的是同一份数据」

```java
@Transactional
public void process(long orderId) {
    Order o1 = orderMapper.selectById(orderId);   // 100 元
    // ... 中间可能有其他事务改了这行 ...
    Order o2 = orderMapper.selectById(orderId);   // 仍是 100 元（RR）
    // 业务逻辑基于 o1 和 o2 一致，是安全的
}
```

**这是 RR 的价值**：事务内多次读结果一致，业务逻辑不会「中途变脸」。

### 3.2 需要最新数据时用当前读

```java
// 错误：用快照读做「检查再更新」
@Transactional
public void deduct(long skuId, int qty) {
    Stock s = stockMapper.selectById(skuId);       // 快照读，可能是旧值
    if (s.getQty() >= qty) {
        stockMapper.updateQty(skuId, s.getQty() - qty);   // 覆盖式更新，丢更新！
    }
}
```

**问题**：两个并发请求都读到 `qty = 10`，都判断通过，都写 `qty = 9`，实际只扣了 1。

**正确写法一：当前读**

```java
@Transactional
public void deduct(long skuId, int qty) {
    Stock s = stockMapper.selectForUpdate(skuId);   // SELECT ... FOR UPDATE
    if (s.getQty() < qty) throw new BizException("库存不足");
    stockMapper.updateQty(skuId, s.getQty() - qty);
}
```

**正确写法二：原子更新（推荐）**

```sql
UPDATE t_stock SET qty = qty - #{qty}
WHERE sku_id = #{skuId} AND qty >= #{qty};
-- 影响行数 = 0 → 库存不足
```

```java
int affected = stockMapper.deduct(skuId, qty);
if (affected == 0) throw new BizException("库存不足");
```

**原子更新不需要先查后改**，一条 SQL 搞定，且天然防超卖。

### 3.3 避免「快照读 + 当前读」混用

```java
// 危险：混用会观察到幻读现象
@Transactional
public void process() {
    List<User> users = userMapper.selectByAge(20);   // 快照读
    userMapper.updateAllName(20);                    // 当前读，影响更多行
    List<User> again = userMapper.selectByAge(20);   // 快照读，行数变了！
}
```

**修复**：全用当前读，或全用快照读。

### 3.4 长事务监控

```sql
-- 找出运行超过 60 秒的事务
SELECT trx_id, trx_state, trx_started,
       TIMESTAMPDIFF(SECOND, trx_started, NOW()) AS sec,
       trx_mysql_thread_id, trx_query
FROM information_schema.INNODB_TRX
WHERE TIMESTAMPDIFF(SECOND, trx_started, NOW()) > 60;

-- 找出空闲事务（sleep 但事务未提交）
SELECT t.trx_id, t.trx_mysql_thread_id, p.time, p.state, p.info
FROM information_schema.INNODB_TRX t
JOIN information_schema.PROCESSLIST p ON p.id = t.trx_mysql_thread_id
WHERE p.command = 'Sleep' AND p.time > 60;

-- 杀掉
KILL <thread_id>;
```

**监控指标**：

```sql
SHOW ENGINE INNODB STATUS\G
-- 关注 "History list length"：超过 10 万说明 purge 跟不上
```

### 3.5 只读事务优化

```java
@Transactional(readOnly = true)
public List<OrderVO> list(long userId) { ... }
```

**好处**：

1. **不分配 `trx_id`**（只读事务的优化）
2. 减少事务 ID 消耗
3. 某些场景下可以复用 ReadView

### 3.6 用 `START TRANSACTION WITH CONSISTENT SNAPSHOT`

```sql
-- 立刻生成 ReadView（不等第一条 SELECT）
START TRANSACTION WITH CONSISTENT SNAPSHOT;
SELECT ...;
SELECT ...;
COMMIT;
```

**用途**：备份、导出数据时保证所有表的快照一致。

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| MySQL 5.1 | MVCC 引入（InnoDB Plugin） |
| MySQL 5.5 | InnoDB 默认引擎，MVCC 普及 |
| MySQL 5.6 | 支持只读事务优化（不分配 `trx_id`） |
| MySQL 5.7 | `INNODB_TRX` 增强 |
| MySQL 8.0 | undo 表空间可独立配置（`innodb_undo_tablespaces`） |

---

## 5. 对比与选型

### 5.1 MVCC vs 锁

| | MVCC | 锁 |
|---|---|---|
| 读写阻塞 | 不阻塞 | 阻塞 |
| 实现 | undo log + ReadView | 行锁/表锁 |
| 适用 | 读多写少 | 写冲突多 |
| 代价 | undo log 存储 | 锁等待、死锁 |
| 解决的问题 | 读写冲突 | 写写冲突 |

**两者配合**：**读用 MVCC，写用锁**。

### 5.2 RC vs RR 的 MVCC 对比

| | RC | RR |
|---|---|---|
| ReadView 生成 | 每次 `SELECT` | 第一次 `SELECT` |
| undo 保留时长 | 语句级 | 事务级 |
| 长事务影响 | 较小 | **严重** |
| 幻读 | 快照读会 | 快照读不会 |

### 5.3 快照读、当前读、MVCC 的关系

```
SELECT（普通）  → 快照读 → MVCC（ReadView + undo 版本链）→ 不加锁
SELECT FOR UPDATE → 当前读 → 读最新 + 排他锁
SELECT FOR SHARE  → 当前读 → 读最新 + 共享锁
UPDATE / DELETE   → 当前读 → 读最新 + 排他锁
INSERT            → 当前读 → 检查唯一性 + 插入意向锁
```

---

## 6. 常见坑

### 6.1 坑一：以为 MVCC 能解决所有并发问题

MVCC **只解决读写冲突**。**写写冲突仍然靠锁**。

### 6.2 坑二：以为 RR 下永远读到最新数据

RR 下普通 `SELECT` 读到的是**事务开始时的快照**，不是最新数据。

```sql
-- 会话 A（RR）
BEGIN;
SELECT amount FROM t_order WHERE id = 1;   -- 100

-- 会话 B 改成 200 并提交

-- 会话 A 想读最新？
SELECT amount FROM t_order WHERE id = 1 FOR UPDATE;   -- 200（当前读）
```

### 6.3 坑三：长事务导致 undo 膨胀

**症状**：磁盘暴涨、`History list length` 持续增长、查询变慢。

**排查**：

```sql
SELECT trx_id, trx_started, TIMESTAMPDIFF(SECOND, trx_started, NOW())
FROM information_schema.INNODB_TRX
ORDER BY trx_started LIMIT 5;
```

**修复**：`KILL` 长事务、加事务超时、拆分大事务。

### 6.4 坑四：`@Transactional` 包了整个方法包括 RPC

```java
@Transactional
public void process() {
    Order o = orderMapper.selectById(1);   // 快照读，事务开始
    httpClient.call(...);                  // 耗时 3 秒
    orderMapper.update(o);                 // 事务持续 3 秒+
}
```

**危害**：事务持有 3 秒，undo 无法清理，锁持有 3 秒。

### 6.5 坑五：以为 `SELECT ... FOR UPDATE` 是快照读

**它是当前读**，读到最新数据并加锁。

### 6.6 坑六：RR 下先查后改导致丢更新

见 3.2——必须用原子更新或 `FOR UPDATE`。

### 6.7 坑七：以为 `trx_id` 是线程 ID

`trx_id` 是**事务 ID**，全局递增。同一连接的不同事务有不同 `trx_id`。

### 6.8 坑八：只读事务里读到的数据「不一致」

**只读事务也需要 `BEGIN` 才生成 ReadView**。如果 `autocommit = 1`，每条 `SELECT` 都是独立事务，各生成一个 ReadView，自然不一致。

```sql
-- 错误：autocommit=1 下两条 SELECT 是不同事务
SELECT * FROM t1;
SELECT * FROM t2;   -- 可能看到 t1 查询之后的变化

-- 正确
START TRANSACTION WITH CONSISTENT SNAPSHOT;
SELECT * FROM t1;
SELECT * FROM t2;
COMMIT;
```

### 6.9 坑九：以为 `m_ids` 是「所有历史事务」

`m_ids` 只是**生成 ReadView 那一刻**活跃的事务 ID。已提交的事务不在里面。

### 6.10 坑十：RC 下依赖事务内读一致

RC 下每次 `SELECT` 都是新快照，**事务内读不一致是正常的**。如果业务依赖「事务内读一致」，必须用 RR。

---

## 7. 自测

### 概念问

1. MVCC 的三个组成部分是什么？
2. InnoDB 的三个隐藏字段是什么？分别有什么用？

### 对比问

3. RC 和 RR 在 MVCC 上的唯一区别是什么？
4. 快照读和当前读分别怎么实现？

### 场景问

5. 「RR 事务开始时会不会复制全库数据？」——解释。
6. 「线上磁盘暴涨，`History list length` 持续增长」——怎么排查和解决？

### 参考答案要点

1. 隐藏字段（`DB_TRX_ID`、`DB_ROLL_PTR`）+ undo log 版本链 + ReadView。
2. `DB_TRX_ID`（6 字节，最后修改的事务 ID）、`DB_ROLL_PTR`（7 字节，指向 undo log 上一版本）、`DB_ROW_ID`（6 字节，无主键时的隐藏主键）。
3. ReadView 的生成时机：RC 每次 `SELECT` 都生成，RR 只在第一次 `SELECT` 生成。
4. 快照读用 MVCC（ReadView + undo 版本链），不加锁；当前读读最新已提交版本 + 加锁。
5. 不会。ReadView 只是 4 个数字/数组，数据仍实时读取，读出来按 ReadView 判断可见性，不可见就沿版本链回溯。
6. 查 `INNODB_TRX` 找最老的事务，`KILL` 掉；加事务超时；拆分大事务；检查是否有 `Sleep` 状态的长事务连接。

---

## 8. 延伸阅读

- 上一章：事务与隔离级别
- 下一章：锁与死锁
- 第 10 章：三大日志（undo log 的完整生命周期）
- MySQL 官方文档：`InnoDB Multi-Versioning`
- 《MySQL 技术内幕：InnoDB 存储引擎》第 6 章「事务」

---

**下一章** → [第 9 章 · 锁与死锁](09-锁与死锁.md)