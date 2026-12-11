# 第 6 章 · EXPLAIN 与执行计划

> **一句话结论**：`EXPLAIN` 是 SQL 性能诊断的**第一把手术刀**。
> 只需盯住 5 个字段：**`type`（访问方式）、`key`（用了哪个索引）、`rows`（预估扫描行数）、`filtered`（过滤后剩余比例）、`Extra`（是否回表/是否临时表/是否排序）**。
> **判断标准只有一条：`rows` 是否接近实际返回行数**。差得越多，说明索引越烂。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 聚簇索引与二级索引的区别 | 本卷第 4 章 |
| 2. 什么是回表 | 本卷第 4 章 |
| 3. 最左前缀原则 | 本卷第 5 章 |

---

## 1. 它解决什么问题

**「这条 SQL 为什么慢？」** 猜是没用的。`EXPLAIN` 告诉你优化器**实际打算怎么执行**：

- 走哪个索引（还是全表扫描）
- 预估扫多少行
- 是否需要回表
- 是否需要临时表 / 文件排序

```sql
EXPLAIN SELECT * FROM t_order WHERE user_id = 100 AND status = 1;
```

---

## 2. 核心原理

### 2.1 `EXPLAIN` 的 12 个字段

| 字段 | 含义 | 关注度 |
|---|---|---|
| `id` | 查询序号（越大越先执行） | ★★ |
| `select_type` | 查询类型（`SIMPLE`/`PRIMARY`/`SUBQUERY`/`DERIVED`/`UNION`） | ★★ |
| **`table`** | 表名 | ★ |
| **`partitions`** | 命中分区 | ★ |
| **`type`** | **访问类型（最重要）** | ★★★★★ |
| `possible_keys` | 可能用的索引 | ★★ |
| **`key`** | **实际用的索引** | ★★★★★ |
| `key_len` | 索引使用的字节数 | ★★★★ |
| `ref` | 索引比较的对象（常量/列） | ★★ |
| **`rows`** | **预估扫描行数** | ★★★★★ |
| **`filtered`** | 按条件过滤后剩余的百分比 | ★★★★ |
| **`Extra`** | **额外信息（最重要）** | ★★★★★ |

### 2.2 `type`：访问类型（性能从好到坏）

| `type` | 含义 | 评价 |
|---|---|---|
| `system` | 表只有 1 行 | 最好 |
| `const` | 主键/唯一索引等值查询 | 极好 |
| **`eq_ref`** | 联表时用主键/唯一索引 | 极好 |
| **`ref`** | 普通索引等值查询 | **好（目标）** |
| `fulltext` | 全文索引 | 一般 |
| **`ref_or_null`** | `ref` + `IS NULL` | 一般 |
| `index_merge` | 索引合并 | 一般（常是索引设计不好） |
| **`range`** | 索引范围扫描（`>`,`<`,`BETWEEN`,`IN`,`LIKE 'x%'`） | **可接受** |
| **`index`** | 全索引扫描（扫整棵二级索引树） | 差 |
| **`ALL`** | **全表扫描** | **最差（必须优化）** |

**经验阈值**：

- 单表查询：**至少要 `range`，最好 `ref`/`const`**
- 出现 `ALL` 且表 > 10 万行 → **必须处理**
- `index` 不一定比 `ALL` 好：如果二级索引比主键索引大，`index` 反而更慢

**为什么不建议 `index_merge`**：说明单个索引不够用，通常是**联合索引没建对**。而且 `index_merge` 需要对结果做交集/并集，代价高。

### 2.3 `key_len`：判断联合索引用了几列

`key_len` 是**实际使用的索引字节数**。用它反推「联合索引用到了第几列」。

**计算规则**（以 `utf8mb4` 为例）：

| 类型 | 字节数 |
|---|---|
| `TINYINT` | 1 |
| `SMALLINT` | 2 |
| `INT` | 4 |
| `BIGINT` | 8 |
| `DATE` | 3 |
| `DATETIME` | 5（5.6+）/ 8（5.5） |
| `TIMESTAMP` | 4 |
| `CHAR(n)` | `n × 4` |
| `VARCHAR(n)` | `n × 4 + 2`（变长长度字节） |
| 允许 `NULL` | **+1**（NULL 标志位） |

**示例**：

```sql
CREATE TABLE t (
  id BIGINT NOT NULL,
  a INT NOT NULL,
  b VARCHAR(20) NOT NULL,
  c INT NULL,
  KEY idx_abc (a, b, c)
);

EXPLAIN SELECT * FROM t WHERE a = 1 AND b = 'x';
```

- 只用 `a`：`key_len = 4`
- 用 `a + b`：`key_len = 4 + (20×4+2) = 86`
- 用 `a + b + c`：`key_len = 4 + 82 + 4 + 1 = 91`

**用途**：看到 `key_len = 4`，就知道**联合索引只用到了第一列**，后面的列白建了。

### 2.4 `rows` 与 `filtered`：估算真实代价

```
预估扫描行数 = rows
预估返回行数 = rows × filtered / 100
```

**例**：

```
rows = 100000, filtered = 1.00   → 扫 10 万行，返回 1000 行  ← 差
rows = 100,    filtered = 100.00 → 扫 100 行，返回 100 行     ← 好
```

`rows` 是**统计信息估算值**，来自 `innodb_index_stats`，由**采样**得出，不精确。

**更新统计信息**：

```sql
ANALYZE TABLE t_order;   -- 手动更新

-- 查看统计信息
SELECT * FROM mysql.innodb_index_stats WHERE table_name = 't_order';
```

**何时需要手动 `ANALYZE`**：大批量导入/删除后、索引刚建好、`rows` 明显离谱时。

**控制采样页数**（MySQL 8.0）：

```sql
SET GLOBAL innodb_stats_persistent_sample_pages = 20;   -- 默认 20
```

### 2.5 `Extra`：最重要的诊断信息

| `Extra` 值 | 含义 | 评价 |
|---|---|---|
| **`Using index`** | **覆盖索引（不回表）** | **最好** |
| `Using where` | 需要 Server 层再过滤 | 一般（正常） |
| **`Using index condition`** | **索引条件下推（ICP）** | 好 |
| **`Using temporary`** | **用了临时表** | **差（必须优化）** |
| **`Using filesort`** | **额外排序（无法用索引顺序）** | **差（必须优化）** |
| `Using join buffer` | 联表用了 join buffer | 差（关联字段没索引） |
| `Using MRR` | 多范围读 | 好 |
| `Using index for group-by` | 索引完成分组 | 好 |
| `Using index for skip scan` | 索引跳跃扫描（8.0.13+） | 好 |
| `Impossible WHERE` | 条件永远为假 | 检查 SQL |
| `Select tables optimized away` | 优化器直接从索引算出结果 | 极好 |
| `Distinct` | 找到第一个匹配就停 | 好 |

**`Using temporary` + `Using filesort` 同时出现**是最坏情况：先建临时表，再排序，内存/磁盘双爆。

### 2.6 `select_type` 与 `id`

| `select_type` | 含义 |
|---|---|
| `SIMPLE` | 简单查询（无子查询/UNION） |
| `PRIMARY` | 最外层查询 |
| `SUBQUERY` | 子查询（不在 `FROM` 中） |
| `DERIVED` | `FROM` 中的子查询（派生表） |
| `UNION` | `UNION` 的第二个及以后 |
| `UNION RESULT` | `UNION` 的结果集 |
| `DEPENDENT SUBQUERY` | 相关子查询（**性能杀手**） |
| `MATERIALIZED` | 物化子查询（8.0 优化） |

**`id` 规则**：

- `id` 相同 → 从上往下执行
- `id` 不同 → **`id` 越大越先执行**

### 2.7 `EXPLAIN ANALYZE`（8.0.18+）

`EXPLAIN` 是**估算**，`EXPLAIN ANALYZE` 是**真实执行**并给出实际耗时。

```sql
EXPLAIN ANALYZE
SELECT * FROM t_order WHERE user_id = 100 AND status = 1;
```

输出（树形）：

```
-> Index lookup on t_order using idx_user_status (user_id=100, status=1)
   (cost=12.5 rows=8) (actual time=0.045..0.062 rows=6 loops=1)
```

**关键对比**：

| | `EXPLAIN` | `EXPLAIN ANALYZE` |
|---|---|---|
| 是否执行 SQL | ❌ 不执行 | ✅ **真的执行** |
| 数据 | 估算 | 实测 |
| 耗时 | 快 | 慢（等于跑一遍） |
| 危险 | 安全 | **`UPDATE`/`DELETE` 也会执行！** |

**只对 `SELECT` 用 `EXPLAIN ANALYZE`**。

### 2.8 `EXPLAIN FORMAT=JSON` / `TREE`

```sql
-- JSON 格式：包含 cost 明细
EXPLAIN FORMAT=JSON SELECT ...;

-- TREE 格式（8.0.16+）：更易读
EXPLAIN FORMAT=TREE SELECT ...;
```

JSON 格式能看到 `cost_info`：

```json
"cost_info": {
  "query_cost": "1234.56",
  "read_cost": "1200.00",
  "eval_cost": "34.56"
}
```

### 2.9 优化器为什么「有索引不用」

**核心：成本估算**。优化器会比较：

```
走索引的成本 = 扫描索引页 + 回表随机 IO
全表扫描成本 = 顺序扫描所有页
```

**当「回表行数」占表比例过高（一般 > 20%~30%），全表扫描反而更快**——因为顺序 IO 比随机 IO 快得多。

```sql
-- 假设 status 只有 2 个值，'1' 占 80% 的行
-- 走 idx_status 要回表 80 万次（随机 IO）
-- 全表扫描 100 万行（顺序 IO）反而更快
SELECT * FROM t_order WHERE status = 1;
```

**结论**：**区分度低的列不要单独建索引**。要建**联合索引**或**覆盖索引**。

---

## 3. 正确用法

### 3.1 标准诊断流程

```
① 拿到慢 SQL（慢查询日志 / APM / 用户反馈）
        ↓
② EXPLAIN 看 type / key / rows / Extra
        ↓
③ 判断问题类型：
   ├─ type = ALL            → 没索引，或索引失效（看第 5 章）
   ├─ key = NULL 但有索引   → 优化器放弃（成本问题）
   ├─ rows 远大于实际返回   → 索引区分度低
   ├─ Extra = Using filesort → 排序没走索引
   ├─ Extra = Using temporary → GROUP BY / DISTINCT / UNION 需要临时表
   └─ 没有 Using index      → 回表了，考虑覆盖索引
        ↓
④ 优化：加/改索引 → 重写 SQL → 分页优化
        ↓
⑤ 再 EXPLAIN 验证 + EXPLAIN ANALYZE 看实测
```

### 3.2 案例一：`ALL` → `ref`

```sql
-- 慢：type = ALL，rows = 1000000
EXPLAIN SELECT * FROM t_order WHERE user_id = 100 AND status = 1;

-- 优化：建联合索引（区分度高的列在前）
ALTER TABLE t_order ADD INDEX idx_user_status (user_id, status);

-- 优化后：type = ref，key = idx_user_status，rows = 8
```

### 3.3 案例二：消除 `Using filesort`

```sql
-- 慢：Extra = Using where; Using filesort
EXPLAIN SELECT * FROM t_order
WHERE user_id = 100
ORDER BY created_at DESC
LIMIT 10;

-- 优化：把排序列加入联合索引
ALTER TABLE t_order ADD INDEX idx_user_created (user_id, created_at);

-- 优化后：Extra = Using where（无 filesort）
```

**注意**：联合索引中，`ORDER BY` 的列必须紧跟在 `WHERE` 等值列之后，且**排序方向一致**。

```sql
-- 索引 (user_id, created_at)
WHERE user_id = 100 ORDER BY created_at DESC   -- ✅ 可用
WHERE user_id > 100  ORDER BY created_at DESC  -- ❌ 范围查询后无法用索引排序
WHERE user_id = 100 ORDER BY created_at ASC, id DESC  -- ❌ 混合方向（除非建降序索引）
```

### 3.4 案例三：消除 `Using temporary`

```sql
-- 慢：GROUP BY 的列没有索引 → 临时表
EXPLAIN SELECT status, COUNT(*) FROM t_order
WHERE user_id = 100 GROUP BY status;

-- 优化：索引 (user_id, status) 让 GROUP BY 直接用索引顺序
ALTER TABLE t_order ADD INDEX idx_user_status (user_id, status);
```

**`GROUP BY` 消除临时表的条件**：`GROUP BY` 的列是某个索引的**最左前缀**，且 `WHERE` 条件也是该索引的前缀。

### 3.5 案例四：覆盖索引消除回表

```sql
-- 慢：需要回表（Extra 无 Using index）
EXPLAIN SELECT id, user_id, amount FROM t_order WHERE user_id = 100;

-- 优化：建覆盖索引
ALTER TABLE t_order ADD INDEX idx_user_amount (user_id, amount);

-- 优化后：Extra = Using index（不回表）
```

**注意**：`SELECT *` 几乎不可能走覆盖索引。**明确列出需要的列**。

### 3.6 案例五：索引条件下推（ICP）

```sql
-- 索引 (name, age)
SELECT * FROM t_user WHERE name LIKE 'zhang%' AND age = 25;
```

**无 ICP**（5.6 之前）：

```
① 在索引上匹配 name LIKE 'zhang%'，拿到一批主键
② 逐个回表，取整行
③ Server 层过滤 age = 25
```

**有 ICP**（5.6+，默认开启）：

```
① 在索引上匹配 name LIKE 'zhang%'
② 在索引上直接过滤 age = 25（索引里有 age 列！）
③ 只有通过的行才回表
```

**`Extra` 显示 `Using index condition`**。

```sql
-- 关闭 ICP 对比
SET optimizer_switch = 'index_condition_pushdown=off';
```

**ICP 生效条件**：

- 必须是二级索引（主键索引不需要回表，无意义）
- `WHERE` 条件中的列在索引中
- 不支持子查询、存储函数

### 3.7 案例六：`IN` 与 `EXISTS` 的选择

```sql
-- 子查询（可能产生 DEPENDENT SUBQUERY）
SELECT * FROM t_order o
WHERE EXISTS (SELECT 1 FROM t_user u WHERE u.id = o.user_id);

-- JOIN（通常更快）
SELECT o.* FROM t_order o
INNER JOIN t_user u ON u.id = o.user_id;
```

**MySQL 8.0 的优化**：`IN` 子查询会被**半连接（semi-join）**优化，多数情况下性能已接近 `JOIN`。但**相关子查询（`DEPENDENT SUBQUERY`）仍要避免**。

```sql
-- 相关子查询：外层每行都执行一次内层
SELECT * FROM t_order o
WHERE o.amount > (SELECT AVG(amount) FROM t_order WHERE user_id = o.user_id);

-- 优化：用窗口函数（8.0+）
SELECT * FROM (
  SELECT *, AVG(amount) OVER (PARTITION BY user_id) AS avg_amount
  FROM t_order
) t WHERE amount > avg_amount;
```

### 3.8 用 `optimizer_trace` 看优化器决策

```sql
SET optimizer_trace = 'enabled=on';
SELECT * FROM t_order WHERE user_id = 100;
SELECT * FROM information_schema.OPTIMIZER_TRACE\G
SET optimizer_trace = 'enabled=off';
```

能看到**每个候选索引的成本估算**，以及为什么被放弃。

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| MySQL 5.5 | `EXPLAIN` 基础字段 |
| MySQL 5.6 | `EXPLAIN` 支持 `UPDATE`/`DELETE`；ICP；`EXPLAIN FORMAT=JSON` |
| MySQL 5.7 | `EXPLAIN` 支持 `FORMAT=JSON` 的 `cost_info` |
| MySQL 8.0.16 | **`EXPLAIN FORMAT=TREE`** |
| MySQL 8.0.18 | **`EXPLAIN ANALYZE`**（真实执行） |
| MySQL 8.0.13 | 索引跳跃扫描（`Using index for skip scan`） |

---

## 5. 对比与选型

### 5.1 `EXPLAIN` 三种格式对比

| 格式 | 优点 | 缺点 | 场景 |
|---|---|---|---|
| 表格（默认） | 快、易读 | 信息少 | 日常 |
| `FORMAT=JSON` | 有 cost 明细 | 冗长 | 分析优化器决策 |
| `FORMAT=TREE` | 层次清晰 | 8.0.16+ | 复杂查询 |
| `ANALYZE` | 实测数据 | 真执行 | 验证优化效果 |

### 5.2 常见 `Extra` 组合的含义

| 组合 | 含义 | 处理 |
|---|---|---|
| `Using index` | 覆盖索引 | ✅ 理想 |
| `Using where` | Server 层过滤 | 正常 |
| `Using index condition` | ICP | ✅ 好 |
| `Using where; Using filesort` | 回表 + 排序 | 加排序列到索引 |
| `Using where; Using temporary; Using filesort` | 回表 + 临时表 + 排序 | **重构 SQL** |
| `Using join buffer (hash join)` | 关联字段无索引 | 给关联字段加索引 |

### 5.3 `rows` 与实际不符怎么办

| 现象 | 原因 | 处理 |
|---|---|---|
| `rows` 远大于实际 | 统计信息过期 | `ANALYZE TABLE` |
| `rows` 远小于实际 | 数据分布倾斜（如 `status` 有热点值） | 用直方图（8.0 `ANALYZE TABLE ... UPDATE HISTOGRAM`） |
| 估算偏差导致选错索引 | 优化器代价模型局限 | `FORCE INDEX`（最后手段） |

**直方图**（MySQL 8.0）：

```sql
ANALYZE TABLE t_order UPDATE HISTOGRAM ON status WITH 32 BUCKETS;
```

---

## 6. 常见坑

### 6.1 坑一：只看 `type` 不看 `rows`

```sql
-- type = ref 看起来很美好
-- 但 rows = 500000 → 依然慢
```

**`type` 好 ≠ 快**。必须结合 `rows` 看。

### 6.2 坑二：以为 `index` 比 `ALL` 快

`type = index` 是**全索引扫描**。如果二级索引比主键索引大（比如索引包含长 `VARCHAR`），`index` 比 `ALL` 更慢。

### 6.3 坑三：`EXPLAIN` 结果和线上不一致

`EXPLAIN` 用的是**当前统计信息**。线上数据分布不同，索引选择可能不同。

**排查线上问题要用生产数据的采样库**。

### 6.4 坑四：对 `UPDATE`/`DELETE` 用 `EXPLAIN ANALYZE`

**会真的执行！** 生产环境禁止。

```sql
-- 危险！
EXPLAIN ANALYZE DELETE FROM t_order WHERE id = 1;   -- 真的删了
```

### 6.5 坑五：`key_len` 算错

忘了 `+1`（允许 `NULL`）或 `+2`（`VARCHAR` 长度字节），导致误判用了第几列。

### 6.6 坑六：`filtered` 是 100 就以为没问题

`filtered = 100` 表示**索引过滤后没有进一步过滤**，说明**索引已经把所有条件都用上了**（好），但也可能意味着**索引根本没过滤掉什么**（差）。要结合 `rows` 看。

### 6.7 坑七：忽略 `partitions`

分区表如果 `WHERE` 条件没命中分区键，会**扫描所有分区**（`partitions` 列出全部）。

### 6.8 坑八：`Using temporary` 一定是磁盘临时表

不一定。小结果集用**内存临时表**（`tmp_table_size` 内），大结果集才落盘（`Created_tmp_disk_tables` 增加）。

```sql
SHOW STATUS LIKE 'Created_tmp%';
```

### 6.9 坑九：用 `FORCE INDEX` 掩盖问题

```sql
-- 治标不治本
SELECT * FROM t_order FORCE INDEX (idx_user) WHERE user_id = 100;
```

**优先修索引设计或更新统计信息**。`FORCE INDEX` 会在数据分布变化后变得更糟。

### 6.10 坑十：忘记 `EXPLAIN` 联表顺序

多表 JOIN 时，`EXPLAIN` 的**行顺序就是执行顺序**（`id` 相同时从上到下）。**小表驱动大表**是原则。

```sql
-- 差：大表驱动小表
SELECT * FROM t_order o JOIN t_user u ON u.id = o.user_id WHERE u.city = '北京';

-- 好：MySQL 优化器通常会重排，但确认一下 EXPLAIN 的顺序
```

---

## 7. 自测

### 概念问

1. `type` 从好到坏的顺序是什么？生产环境最低要求是什么？
2. `key_len` 怎么用来判断联合索引用了几列？

### 对比问

3. `Using index` 和 `Using index condition` 有什么区别？
4. `EXPLAIN` 和 `EXPLAIN ANALYZE` 有什么区别？什么时候不能用后者？

### 场景问

5. 「`type = ref`、`rows = 500000`、`Extra = Using where`」——这条 SQL 有问题吗？怎么优化？
6. 「`Extra = Using temporary; Using filesort`」——怎么消除？

### 参考答案要点

1. `system > const > eq_ref > ref > range > index > ALL`。生产最低要求 `range`，最好 `ref`。
2. 按各列类型算出字节数累加（`VARCHAR` 要 `+2`，允许 `NULL` 要 `+1`），与 `key_len` 对比，看匹配到第几列。
3. `Using index` 是**覆盖索引，不回表**；`Using index condition` 是**索引条件下推**，在索引上过滤后仍需回表。
4. `EXPLAIN` 只估算不执行；`ANALYZE` 真执行并给实测耗时。**`UPDATE`/`DELETE` 不能用 `ANALYZE`**。
5. 有问题：`rows` 太大说明索引区分度低或条件没全用上索引。优化：建更精确的联合索引、加覆盖索引、检查是否索引失效。
6. 建联合索引让 `GROUP BY`/`ORDER BY` 的列成为索引前缀，且 `WHERE` 等值条件排在最前。

---

## 8. 延伸阅读

- 上一章：索引失效与最左前缀
- 下一章：事务与隔离级别
- 第 11 章：慢查询优化与分页优化（本章的实战延伸）
- MySQL 官方文档：`EXPLAIN Output Format`

---

**下一章** → [第 7 章 · 事务与隔离级别](07-事务与隔离级别.md)