# 第 1 章 · MySQL 体系结构与 InnoDB 存储引擎

> **一句话结论**：MySQL 是**「连接层 + Server 层 + 存储引擎层」**的三层结构。
> 一条 SQL 的旅程是：**连接 → 解析 → 优化 → 执行 → 存储引擎读写 → 返回**。
> 理解这条链路，你才能知道**索引为什么在这层失效、锁为什么在那层生效**。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. `SELECT` 的执行顺序（`FROM` → `WHERE` → `GROUP BY` → `HAVING` → `ORDER BY` → `LIMIT`） | SQL 基础 |
| 2. 什么是存储引擎 | 本章 2.4 |
| 3. 什么是事务 | 第 7 章 |

---

## 1. 它解决什么问题

**为什么要学体系结构？** 因为它决定了三件事：

1. **性能瓶颈在哪一层**（连接数爆了？优化器选错索引？磁盘 IO 慢？）
2. **功能边界在哪一层**（为什么 `MyISAM` 不支持事务？为什么 `MEMORY` 引擎重启丢数据？）
3. **日志和锁在哪一层生效**（`binlog` 在 Server 层，`redo log` 在引擎层）

**不懂结构 = 只会背结论**。

---

## 2. 核心原理

### 2.1 三层架构总览

```
┌──────────────────────────────────────────────────┐
│  客户端（JDBC / mysql CLI / 连接池）               │
└───────────────────┬──────────────────────────────┘
                    │ TCP / Unix Socket
┌───────────────────▼──────────────────────────────┐
│  ① 连接层（Connection Layer）                     │
│     - 连接管理、认证、权限校验                     │
│     - 线程池（每连接一线程）                       │
│     - SSL                                          │
├──────────────────────────────────────────────────┤
│  ② Server 层（SQL Layer）                         │
│     - 查询缓存（8.0 已移除）                       │
│     - 解析器（Parser）→ 语法树                     │
│     - 预处理器 → 语义检查                          │
│     - 优化器（Optimizer）→ 执行计划                │
│     - 执行器（Executor）                           │
│     - 内置函数、视图、触发器                       │
│     - binlog（归档日志）                           │
├──────────────────────────────────────────────────┤
│  ③ 存储引擎层（Storage Engine Layer）              │
│     - InnoDB（默认，支持事务/行锁/MVCC）           │
│     - MyISAM（不支持事务，表锁）                   │
│     - Memory / CSV / Archive / Blackhole          │
│     - redo log / undo log（InnoDB 特有）           │
└───────────────────┬──────────────────────────────┘
                    │
┌───────────────────▼──────────────────────────────┐
│  ④ 文件系统 / 磁盘                                 │
│     - .ibd（表空间）、.ibdata1（系统表空间）        │
│     - #ib_redo*（redo log）                        │
│     - binlog.000001（binlog）                      │
└──────────────────────────────────────────────────┘
```

### 2.2 一条 SQL 的完整旅程

以 `SELECT * FROM t_user WHERE id = 100;` 为例：

```
1. 客户端发起连接
   → 连接层认证（用户名/密码/host）
   → 分配一个线程

2. 解析（Parser）
   → 词法分析：SELECT / * / FROM / t_user / WHERE / id / = / 100
   → 语法分析：生成语法树（AST）
   → 语法错误在这里报（ERROR 1064）

3. 预处理（Preprocessor）
   → 检查表/列是否存在
   → 检查权限
   → 展开 * 为具体列
   → 语义错误在这里报（ERROR 1054 Unknown column）

4. 优化器（Optimizer）
   → 决定用哪个索引
   → 决定 JOIN 顺序
   → 决定是否用覆盖索引
   → 生成执行计划（可通过 EXPLAIN 查看）

5. 执行器（Executor）
   → 按执行计划调用存储引擎接口
   → 逐行取数据（server 层过滤 WHERE）

6. 存储引擎（InnoDB）
   → 检查 Buffer Pool（内存）
   → 命中 → 直接返回
   → 未命中 → 从 .ibd 读取页（16KB）→ 放入 Buffer Pool → 返回

7. 返回结果
   → 结果集发送给客户端（边取边发，不是全部取完再发）
```

**关键认知**：

- **`WHERE` 过滤可能发生在 Server 层**（`Using where`）或**引擎层**（`Using index condition`）
- **索引选择在优化器**，`EXPLAIN` 看到的是**优化器的决策**
- **`LIMIT` 在 Server 层**，所以深分页会取很多行再丢弃

### 2.3 连接层细节

#### 连接方式

```bash
# TCP（默认 3306）
mysql -h 127.0.0.1 -P 3306 -u root -p

# Unix Socket（本机，更快）
mysql -S /var/run/mysqld/mysqld.sock -u root -p
```

#### 连接数与线程模型

```sql
SHOW VARIABLES LIKE 'max_connections';       -- 默认 151
SHOW VARIABLES LIKE 'thread_cache_size';     -- 线程缓存
SHOW STATUS LIKE 'Threads_connected';        -- 当前连接数
SHOW STATUS LIKE 'Threads_running';          -- 正在执行的连接数
SHOW STATUS LIKE 'Max_used_connections';     -- 历史峰值
```

**模型**：**一连接一线程**（`one-thread-per-connection`）。

- 连接建立 → 从线程池取一个线程（没有则新建）
- 连接断开 → 线程归还（`thread_cache_size` 决定缓存多少）

**问题**：**1000 连接 = 1000 线程**，上下文切换开销巨大。

**解决**：

- 应用侧用**连接池**（HikariCP），控制连接数
- MySQL 8.0 支持 `thread_pool` 插件（企业版/Percona）

#### 连接超时

```sql
SHOW VARIABLES LIKE 'wait_timeout';        -- 非交互连接空闲超时（默认 28800s = 8h）
SHOW VARIABLES LIKE 'interactive_timeout'; -- 交互连接空闲超时
```

**坑**：应用连接池的 `maxLifetime` 必须**小于** `wait_timeout`，否则会拿到已被服务端关闭的连接。

**HikariCP 推荐**：

```properties
maximumPoolSize=10
minimumIdle=10
maxLifetime=1800000        # 30 分钟 < wait_timeout
idleTimeout=600000         # 10 分钟
connectionTimeout=3000     # 3 秒
validationTimeout=1000
keepaliveTime=300000       # 5 分钟
```

#### 连接数怎么定

**公式**（PostgreSQL 社区的经典公式，MySQL 也适用）：

```
连接数 = ((核心数 × 2) + 有效磁盘数)
```

**4 核 + SSD** → `4×2 + 1 = 9`，取 **10** 左右。

**为什么不是越大越好**：

- 每个连接一个线程 → 上下文切换
- 并发执行 → 锁竞争加剧
- **超过 CPU 核数的并发，吞吐量反而下降**

### 2.4 存储引擎

#### 查看支持的引擎

```sql
SHOW ENGINES;
```

#### InnoDB vs MyISAM

| 维度 | InnoDB | MyISAM |
|---|---|---|
| **事务** | ✅ | ❌ |
| **行锁** | ✅ | ❌（表锁） |
| **外键** | ✅ | ❌ |
| **MVCC** | ✅ | ❌ |
| **崩溃恢复** | ✅（redo log） | ❌ |
| **聚簇索引** | ✅（主键即数据） | ❌（索引和数据分离） |
| **全文索引** | ✅（5.6+） | ✅ |
| **`COUNT(*)`** | 需扫描（有优化） | 有计数器，O(1) |
| **适用场景** | **99% 的业务表** | 只读/日志/临时表 |

**结论**：**默认用 InnoDB，不要用 MyISAM**。

**为什么 MyISAM 的 `COUNT(*)` 快**：它维护了一个行数计数器。但**带 `WHERE` 时一样慢**。

#### 其他引擎

| 引擎 | 特点 | 用途 |
|---|---|---|
| `MEMORY` | 数据在内存，重启丢失，表锁 | 临时表 |
| `CSV` | 数据存 CSV 文件 | 数据交换 |
| `ARCHIVE` | 高压缩，只支持 `INSERT`/`SELECT` | 归档日志 |
| `BLACKHOLE` | 写入即丢弃 | 复制中继 |
| `MERGE` | 多个 MyISAM 表合并 | 历史遗留 |

#### 指定引擎

```sql
-- 建表时
CREATE TABLE t (id INT) ENGINE=InnoDB;

-- 修改
ALTER TABLE t ENGINE=InnoDB;

-- 默认引擎
SET default_storage_engine = InnoDB;
```

### 2.5 InnoDB 的架构

```
┌───────────────────────────────────────────────────────┐
│                    InnoDB 内存结构                      │
│                                                        │
│  ┌─────────────────────────────────────────────────┐  │
│  │  Buffer Pool（缓冲池，默认 128M，生产建议 60~75%  │  │
│  │  物理内存）                                       │  │
│  │  ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐           │  │
│  │  │ 数据页│ │ 索引页│ │undo页│ │ 插入缓冲│        │  │
│  │  └──────┘ └──────┘ └──────┘ └──────┘           │  │
│  │  LRU 链表（young / old 分区，解决全表扫描污染）   │  │
│  │  Change Buffer（二级索引写缓冲）                  │  │
│  │  Adaptive Hash Index（自适应哈希）                │  │
│  │  Log Buffer（redo log 缓冲，默认 16M）            │  │
│  └─────────────────────────────────────────────────┘  │
└───────────────────────┬───────────────────────────────┘
                        │
┌───────────────────────▼───────────────────────────────┐
│                    InnoDB 磁盘结构                      │
│                                                        │
│  表空间：                                               │
│   - 系统表空间 ibdata1（undo、change buffer、双写）      │
│   - 独立表空间 t.ibd（数据 + 索引，innodb_file_per_table）│
│   - 通用表空间、临时表空间、undo 表空间                  │
│                                                        │
│  日志：                                                 │
│   - redo log（#ib_redo*，循环写，崩溃恢复）             │
│   - undo log（回滚 + MVCC）                             │
│   - binlog（Server 层，归档 + 复制）                     │
│                                                        │
│  其他：                                                 │
│   - 双写缓冲（Doublewrite Buffer，防页断裂）            │
│   - 插入缓冲（Insert Buffer / Change Buffer）           │
└────────────────────────────────────────────────────────┘
```

#### Buffer Pool（最重要的组件）

**作用**：缓存**数据页和索引页**（单位 16KB），减少磁盘 IO。

```sql
SHOW VARIABLES LIKE 'innodb_buffer_pool_size';    -- 默认 128M
SHOW VARIABLES LIKE 'innodb_buffer_pool_instances'; -- 默认 8（每个 1G 以内 1 个）
SHOW STATUS LIKE 'Innodb_buffer_pool_read_requests';  -- 逻辑读
SHOW STATUS LIKE 'Innodb_buffer_pool_reads';          -- 物理读
```

**命中率计算**：

```
命中率 = 1 - Innodb_buffer_pool_reads / Innodb_buffer_pool_read_requests
```

**健康值**：**> 99%**。

**大小设置**：

```
innodb_buffer_pool_size = 物理内存 × 60~75%
```

**为什么不是 100%**：还要留给 OS 页缓存、连接线程、其他进程。

**为什么 8.0 默认才 128M**：为了兼容小内存机器。**生产必须改**。

#### LRU 的改进（young/old 分区）

**问题**：全表扫描会把 Buffer Pool 里的热数据全部挤出去（**缓冲池污染**）。

**解决**：LRU 链表分为 **young（热，5/8）** 和 **old（冷，3/8）** 两部分。

**规则**：

1. 新页插入 **old 区头部**（不是 young 区头部）
2. 页在 old 区停留超过 `innodb_old_blocks_time`（默认 1000ms）后再次被访问，才移到 young 区头部
3. young 区内的页被访问，**不立即移到头部**（避免频繁链表操作），只有超过 1/4 时才移动

**效果**：全表扫描的页只在 old 区，**不会污染 young 区**。

```sql
SHOW VARIABLES LIKE 'innodb_old_blocks_time';   -- 默认 1000（ms）
SHOW VARIABLES LIKE 'innodb_old_blocks_pct';    -- 默认 37（%）
```

#### Change Buffer（写缓冲）

**作用**：**二级索引**的写操作（`INSERT`/`UPDATE`/`DELETE`）如果目标页不在 Buffer Pool，先记在 Change Buffer，**等页被读入时再合并**。

**为什么只对二级索引**：

- 二级索引通常**不唯一**，插入顺序随机，容易造成随机 IO
- 聚簇索引（主键）通常是顺序插入，不需要缓冲

**为什么唯一索引不能用**：必须**立即读页判断唯一性**，无法延迟。

**这就是「为什么推荐用普通索引而不是唯一索引」的原因之一**（写性能）。

```sql
SHOW VARIABLES LIKE 'innodb_change_buffer_max_size';  -- 默认 25（% of buffer pool）
SHOW STATUS LIKE 'Innodb_buffer_pool_pages_%';
```

#### Adaptive Hash Index（AHI）

**作用**：对**频繁访问的等值查询**，自动建立哈希索引，加速查找。

```sql
SHOW VARIABLES LIKE 'innodb_adaptive_hash_index';  -- 默认 ON
```

**坑**：高并发下 AHI 的 `btr_search_latch` 会成为**热点锁**，导致性能下降。

**建议**：**高并发 OLTP 场景可考虑关闭**。

### 2.6 表空间与文件

```sql
SHOW VARIABLES LIKE 'innodb_file_per_table';   -- 默认 ON（8.0）
SHOW VARIABLES LIKE 'datadir';
```

| 文件 | 作用 |
|---|---|
| `ibdata1` | 系统表空间（undo、change buffer、双写缓冲） |
| `t.ibd` | 独立表空间（表 `t` 的数据 + 索引） |
| `#ib_redo*` | redo log |
| `binlog.000001` | binlog |
| `mysql.ibd` | 数据字典（8.0） |
| `undo_001` | undo 表空间（8.0 独立） |

**`innodb_file_per_table=ON` 的好处**：

- 单表可以 `DROP` 后**真正释放磁盘**
- 单表可以**单独备份/迁移**
- 表空间碎片可以**单独整理**（`OPTIMIZE TABLE`）

### 2.7 双写缓冲（Doublewrite Buffer）

**问题**：InnoDB 页大小 16KB，文件系统页 4KB。**写一个 16KB 页 = 4 次 4KB 写**。如果写到一半断电 → **页断裂（partial page write）** → 无法用 redo log 恢复（redo 是基于完整页的）。

**解决**：

```
1. 先把页写到双写缓冲（连续空间，顺序写，快）
2. fsync 双写缓冲
3. 再把页写到真实位置
4. 如果中途崩溃 → 从双写缓冲恢复完整页
```

**代价**：**双倍写**（性能损失约 5~10%）。

```sql
SHOW VARIABLES LIKE 'innodb_doublewrite';   -- 默认 ON
```

**建议**：**生产保持 ON**（除非用支持原子写的存储，如某些 SSD/PMEM）。

### 2.8 查询缓存（8.0 已移除）

**5.7 及之前**：

```sql
SHOW VARIABLES LIKE 'query_cache_type';   -- OFF / ON / DEMAND
SHOW VARIABLES LIKE 'query_cache_size';
```

**为什么移除**：

- **失效太频繁**：表有任何写操作，该表所有缓存失效
- **全局锁**：`query_cache` 的 mutex 是全局的，高并发下成为瓶颈
- **命中率低**：稍微不同的 SQL（空格、大小写）就不命中

**8.0 替代**：用 **应用层缓存**（Redis）或 **`performance_schema`** 分析。

### 2.9 一条 UPDATE 的完整流程（重要）

以 `UPDATE t_user SET age = 20 WHERE id = 1;` 为例：

```
1. 连接层认证
2. 解析 → 优化器选择主键索引
3. 执行器调用 InnoDB 接口「取 id=1 的行」
4. InnoDB 在 Buffer Pool 查找
   - 命中 → 返回
   - 未命中 → 从 .ibd 读页 → 放入 Buffer Pool → 返回
5. 执行器判断 age 是否需要更新（如果相同则跳过）
6. InnoDB 更新 Buffer Pool 中的页（内存中改）
7. 记录 undo log（旧值，用于回滚和 MVCC）
8. 记录 redo log（新值，写入 Log Buffer）
9. 事务提交时：
   a. redo log 写入磁盘（prepare 状态）
   b. binlog 写入磁盘
   c. redo log 标记 commit（两阶段提交）
10. 脏页由后台线程异步刷盘（checkpoint）
```

**关键点**：

- **改的是内存（Buffer Pool）**，不是磁盘
- **redo log 是顺序写**（快），**数据页是随机写**（慢）→ 用 redo 把随机写变顺序写
- **两阶段提交**保证 redo 和 binlog 一致（第 10 章详解）

### 2.10 后台线程

```sql
SHOW ENGINE INNODB STATUS\G
```

| 线程 | 作用 |
|---|---|
| `master thread` | 主线程（刷脏页、合并 change buffer） |
| `io_thread` | 异步 IO（默认 4 读 4 写） |
| `purge thread` | 清理 undo log（默认 4 个） |
| `page cleaner thread` | 刷脏页（默认 4 个） |

```sql
SHOW VARIABLES LIKE 'innodb_io_capacity';        -- 默认 200（SSD 建议 2000+）
SHOW VARIABLES LIKE 'innodb_io_capacity_max';    -- 默认 2000
SHOW VARIABLES LIKE 'innodb_purge_threads';      -- 默认 4
SHOW VARIABLES LIKE 'innodb_page_cleaners';      -- 默认 4
```

---

## 3. 正确用法

### 3.1 生产配置模板（8C16G，SSD）

```ini
[mysqld]
# 内存
innodb_buffer_pool_size = 10G          # 60~75% 物理内存
innodb_buffer_pool_instances = 8        # 每实例 1G 以上
innodb_log_buffer_size = 64M

# 日志
innodb_log_file_size = 1G               # 越大写性能越好，但恢复慢
innodb_log_files_in_group = 2
innodb_flush_log_at_trx_commit = 1      # 1=最安全，2=性能好但可能丢 1s
sync_binlog = 1                         # 1=最安全

# IO
innodb_io_capacity = 2000               # SSD
innodb_io_capacity_max = 4000
innodb_flush_neighbors = 0              # SSD 关闭邻页刷新
innodb_read_io_threads = 8
innodb_write_io_threads = 8

# 并发
innodb_thread_concurrency = 0           # 0=不限制
innodb_purge_threads = 4
innodb_page_cleaners = 4

# 连接
max_connections = 500
wait_timeout = 600
interactive_timeout = 600

# 字符集
character_set_server = utf8mb4
collation_server = utf8mb4_0900_ai_ci

# 慢查询
slow_query_log = 1
long_query_time = 1
log_queries_not_using_indexes = 0       # 生产建议关（日志太多）
```

### 3.2 关键参数速查

| 参数 | 默认 | 建议 | 说明 |
|---|---|---|---|
| `innodb_buffer_pool_size` | 128M | 物理内存 60~75% | **最重要** |
| `innodb_log_file_size` | 48M | 1~2G | 越大写越快，恢复越慢 |
| `innodb_flush_log_at_trx_commit` | 1 | 1（金融）/2（一般） | 1=每次提交 fsync |
| `sync_binlog` | 1 | 1 | 1=每次提交 fsync binlog |
| `innodb_io_capacity` | 200 | SSD 2000+ | 刷脏页速率 |
| `innodb_flush_neighbors` | 0（8.0） | 0 | SSD 关，HDD 开 |
| `innodb_doublewrite` | ON | ON | 防页断裂 |
| `max_connections` | 151 | 按需 | 配合连接池 |
| `innodb_lock_wait_timeout` | 50 | 5~10 | 锁等待超时（秒） |

### 3.3 常用诊断命令

```sql
-- 当前连接
SHOW PROCESSLIST;
SELECT * FROM information_schema.PROCESSLIST WHERE COMMAND != 'Sleep';

-- 正在执行的慢 SQL
SELECT * FROM information_schema.PROCESSLIST 
WHERE TIME > 5 AND COMMAND != 'Sleep' ORDER BY TIME DESC;

-- InnoDB 状态（锁、事务、IO）
SHOW ENGINE INNODB STATUS\G

-- 状态变量
SHOW GLOBAL STATUS LIKE 'Innodb_buffer_pool%';
SHOW GLOBAL STATUS LIKE 'Threads%';
SHOW GLOBAL STATUS LIKE 'Com_%';

-- 表信息
SHOW TABLE STATUS LIKE 't_user'\G
SELECT * FROM information_schema.TABLES WHERE TABLE_NAME='t_user'\G

-- 索引
SHOW INDEX FROM t_user;
```

### 3.4 `SHOW ENGINE INNODB STATUS` 重点看什么

```
----------------------
TRANSACTIONS
----------------------
Trx id counter 12345
Purge done for trx's n:o < 12340 undo n:o < 0 state: running
History list length 100          ← 长事务堆积（undo 未清理）

---TRANSACTION 12344, ACTIVE 120 sec    ← 活跃 120 秒（长事务！）
...

----------------------
FILE I/O
----------------------
Pending normal aio reads: 0, aio writes: 0
...

----------------------
BUFFER POOL AND MEMORY
----------------------
Buffer pool hit rate 1000 / 1000, young-making rate 0 / 1000    ← 命中率

----------------------
ROW OPERATIONS
----------------------
...
```

**关键指标**：

- **`History list length`**：> 10000 → 有长事务或大量未 purge 的 undo
- **`ACTIVE xxx sec`**：事务持续时间，> 60 秒要警惕
- **`Buffer pool hit rate`**：应接近 1000/1000

---

## 4. 版本对照

| 特性 | 5.6 | 5.7 | 8.0 |
|---|---|---|---|
| 默认引擎 | InnoDB | InnoDB | InnoDB |
| 查询缓存 | ✅ | ✅ | **移除** |
| 默认字符集 | latin1 | latin1 | **utf8mb4** |
| 数据字典 | `.frm` | `.frm` | **事务性数据字典** |
| 独立 undo 表空间 | ❌ | ✅ | ✅（默认） |
| `innodb_file_per_table` | 默认 OFF | 默认 ON | 默认 ON |
| 在线 DDL | 部分 | 改进 | 更完善 |
| 窗口函数/CTE | ❌ | ❌ | ✅ |
| 降序索引 | ❌ | ❌ | ✅ |
| 隐藏索引 | ❌ | ❌ | ✅ |
| Hash Join | ❌ | ❌ | ✅（8.0.18） |
| `EXPLAIN ANALYZE` | ❌ | ❌ | ✅（8.0.18） |
| 原子 DDL | ❌ | ❌ | ✅ |

**8.0 移除查询缓存的迁移建议**：

- 应用层加 Redis
- 或接受「每次都查」
- **不要**依赖 `SQL_CACHE` 提示（已废弃）

---

## 5. 对比与选型

### 5.1 MySQL vs PostgreSQL（了解）

| 维度 | MySQL | PostgreSQL |
|---|---|---|
| 默认引擎 | InnoDB | Heap（MVCC） |
| 索引 | B+ 树聚簇 | B 树非聚簇（堆表） |
| 复制 | 主从（binlog） | 流复制 / 逻辑复制 |
| JSON | ✅（8.0 改进） | ✅（更强） |
| 扩展性 | 一般 | 强（插件、自定义类型） |
| 生态 | 互联网公司主流 | 金融/地理信息 |

**结论**：**国内互联网以 MySQL 为主**，PostgreSQL 适合复杂查询和强一致性场景。

### 5.2 InnoDB 与其他引擎选型

| 场景 | 引擎 |
|---|---|
| 业务表（99%） | **InnoDB** |
| 只读配置表 | InnoDB（也能用） |
| 临时中间结果 | `MEMORY`（会话级临时表） |
| 归档日志 | `ARCHIVE` |
| 数据导入导出 | `CSV` |

---

## 6. 常见坑

### 6.1 坑一：`innodb_buffer_pool_size` 用默认 128M

**后果**：所有查询都走磁盘，QPS 极低。

**修复**：调到物理内存 60~75%。

### 6.2 坑二：连接池 `maxLifetime` 大于 `wait_timeout`

**后果**：拿到服务端已关闭的连接 → `Communications link failure`。

**修复**：`maxLifetime` < `wait_timeout`（一般 `wait_timeout=600`，`maxLifetime=540000`）。

### 6.3 坑三：`max_connections` 调很大

**后果**：线程爆炸，上下文切换开销 > 实际工作。

**修复**：连接数 ≈ `CPU 核数 × 2 + 磁盘数`，靠**连接池限流**而不是靠数据库扛。

### 6.4 坑四：用 MyISAM 存业务数据

**后果**：无事务、无行锁、崩溃后表损坏（需 `REPAIR TABLE`）。

**修复**：全部改 InnoDB。

### 6.5 坑五：`innodb_flush_log_at_trx_commit=0`

**后果**：MySQL 崩溃/断电**丢失最近 1 秒的事务**（甚至更多）。

**修复**：金融场景必须 `=1`；一般业务可 `=2`（丢 1 秒，但不会丢事务）。

| 值 | 行为 | 丢数据风险 |
|---|---|---|
| 0 | 每秒刷一次 | 丢 1 秒 |
| 1 | 每次提交 fsync | **不丢** |
| 2 | 每次提交写 OS 缓存，每秒 fsync | MySQL 崩溃不丢，**OS/断电丢 1 秒** |

### 6.6 坑六：`innodb_log_file_size` 太小

**后果**：redo log 频繁 checkpoint → **刷脏页跟不上** → 写性能骤降（`innodb_log_waits` 增长）。

**修复**：调到 1~2G（8.0 支持在线修改）。

### 6.7 坑七：忽略 `History list length`

**后果**：长事务导致 undo 无法 purge → **表空间膨胀** → 查询变慢。

**修复**：监控 `History list length`，排查长事务（`information_schema.innodb_trx`）。

```sql
SELECT trx_id, trx_state, trx_started, 
       TIMESTAMPDIFF(SECOND, trx_started, NOW()) AS duration_sec,
       trx_mysql_thread_id, trx_query
FROM information_schema.innodb_trx
ORDER BY trx_started;
```

### 6.8 坑八：`innodb_doublewrite` 关闭

**后果**：断电时页断裂 → **数据损坏**，无法恢复。

**修复**：保持 ON（除非存储保证原子写）。

### 6.9 坑九：AHI 高并发下成为瓶颈

**症状**：`SHOW ENGINE INNODB STATUS` 里 `btr_search_latch` 等待多。

**修复**：`innodb_adaptive_hash_index=OFF`。

### 6.10 坑十：以为改了参数立即生效

**动态参数**（`SET GLOBAL` 立即生效，重启失效）
**静态参数**（需改 `my.cnf` + 重启）

```sql
-- 看是否动态
SHOW VARIABLES LIKE 'innodb_buffer_pool_size';   -- 动态（8.0 支持在线调整）
SHOW VARIABLES LIKE 'innodb_log_file_size';      -- 8.0.30+ 动态
```

**永久生效**：改 `my.cnf` 或 `SET PERSIST`（8.0）。

```sql
SET PERSIST innodb_buffer_pool_size = 10737418240;   -- 写入 mysqld-auto.cnf
```

---

## 7. 自测

### 概念问

1. MySQL 分哪三层？各层负责什么？
2. `binlog` 和 `redo log` 分别在哪一层？
3. 为什么 MyISAM 的 `COUNT(*)` 快？带 `WHERE` 还快吗？

### 原理问

4. Buffer Pool 的 LRU 为什么要分 young/old 区？
5. Change Buffer 为什么只对二级索引有效、且唯一索引不行？
6. 双写缓冲解决什么问题？

### 场景问

7. 应用报 `Communications link failure`，怎么排查？
8. `SHOW ENGINE INNODB STATUS` 里 `History list length` 很大，说明什么？

### 参考答案要点

1. 连接层（认证/线程）、Server 层（解析/优化/执行/binlog）、存储引擎层（InnoDB 读写/redo/undo）。
2. `binlog` 在 **Server 层**，`redo log` 在 **InnoDB 引擎层**。
3. MyISAM 维护行数计数器；**带 `WHERE` 仍需扫描，一样慢**。
4. 防止全表扫描把热数据挤出（缓冲池污染）；新页先进 old 区，停留超过 `innodb_old_blocks_time` 且再次访问才进 young 区。
5. 二级索引插入随机、易产生随机 IO，可延迟合并；**唯一索引必须立即读页判断唯一性**，无法延迟。
6. 页断裂（partial page write）：16KB 页写到一半断电，redo 无法恢复；双写缓冲先写完整副本再写真实位置。
7. 检查连接池 `maxLifetime` 是否大于 `wait_timeout`；检查 `max_connections` 是否打满；检查网络/防火墙空闲断开。
8. 有**长事务**或大量未 purge 的 undo，会导致 undo 表空间膨胀、查询变慢。

---

## 8. 延伸阅读

- 下一章：数据类型与字符集选型
- 第 4 章：B+ 树索引原理
- 第 10 章：三大日志与两阶段提交
- 《MySQL 技术内幕：InnoDB 存储引擎》第 2 章
- MySQL 官方文档：InnoDB Architecture

---

**下一章** → [第 2 章 · 数据类型与字符集选型](02-数据类型与字符集选型.md)