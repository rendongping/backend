# 第 1 章 · SQL 基础与查询训练

> **一句话结论**：SQL 的核心是围绕集合描述“从哪些表、按什么条件、怎样分组、返回什么结果”；先掌握 JOIN、NULL、聚合和执行顺序，再学习索引与优化，才能读懂执行计划。

## 0. 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 表、行、列分别是什么 | 本章第 1 节 |
| 主键和唯一约束有什么关系 | 本章第 2 节 |
| `=` 能否判断 NULL | 本章第 2.4 节 |

## 1. 它解决什么问题

关系数据库用表保存结构化数据。SQL 按用途常分为：

| 类别 | 常见语句 | 用途 |
|---|---|---|
| DDL | `CREATE`、`ALTER`、`DROP` | 定义表、约束和索引 |
| DML | `INSERT`、`UPDATE`、`DELETE` | 修改数据 |
| DQL | `SELECT` | 查询数据 |
| DCL | `GRANT`、`REVOKE` | 管理权限 |
| TCL | `BEGIN`、`COMMIT`、`ROLLBACK` | 控制事务 |

DQL/DML 是分类习惯，不同资料边界略有差异；重点是语句行为，不是背分类。

## 2. 核心原理

### 2.1 查询的逻辑处理顺序

可以把常见查询理解为：

```text
FROM / JOIN → ON → WHERE → GROUP BY → 聚合 → HAVING
→ SELECT → DISTINCT → ORDER BY → LIMIT
```

这解释了：

- WHERE 通常不能引用 SELECT 中刚定义的别名。
- WHERE 在分组前过滤行，HAVING 在分组后过滤组。
- ORDER BY 通常可以使用 SELECT 别名。
- 数据库优化器可能改变物理执行顺序，但必须保持逻辑结果一致。

### 2.2 JOIN

- `INNER JOIN`：只保留两边匹配的行。
- `LEFT JOIN`：保留左表全部行，右表无匹配时补 NULL。
- `RIGHT JOIN`：保留右表全部行，可改写为交换顺序的 LEFT JOIN。
- 自连接：同一张表起两个别名后连接，例如员工与上级。

LEFT JOIN 中，对右表列的过滤位置很关键：

```sql
-- 保留所有用户，只匹配已支付订单
SELECT u.id, o.id
FROM users u
LEFT JOIN orders o ON o.user_id = u.id AND o.status = 'PAID';

-- 若把 o.status 放到 WHERE，无订单用户会因 NULL 被过滤，效果接近 INNER JOIN
```

### 2.3 聚合与分组

`COUNT(*)` 统计行数，`COUNT(column)` 统计该列非 NULL 的行数。SELECT 中非聚合列应与 GROUP BY 的分组语义一致，不要依赖关闭严格模式后的不确定结果。

### 2.4 NULL 的三值逻辑

NULL 表示未知或缺失，不等于空字符串，也不等于自身：

```sql
SELECT * FROM users WHERE deleted_at IS NULL;
SELECT * FROM users WHERE deleted_at IS NOT NULL;
```

`NOT IN` 子查询只要返回一个 NULL，就可能使整组条件变成 UNKNOWN 而没有匹配行。反查“不存在”优先考虑 `NOT EXISTS` 并明确关联条件。

### 2.5 子查询、CTE 与窗口函数

- 子查询：嵌在 WHERE、FROM 或 SELECT 中。
- CTE：用 `WITH` 给临时结果命名，提高复杂查询可读性。
- 窗口函数：在保留明细行的同时，按分区和排序计算排名、累计值等；它不会像 GROUP BY 那样把每组压成一行。

`ROW_NUMBER()` 为每行分配唯一序号，`RANK()` 对并列值给同名次并跳过后续名次，`DENSE_RANK()` 并列但不跳名次。

## 3. 正确用法

### 3.1 实验表与数据

以下 MySQL 8 脚本可在空库中完整执行：

```sql
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(50) NOT NULL,
  city VARCHAR(50) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE = InnoDB;

CREATE TABLE orders (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  user_id BIGINT NOT NULL,
  amount DECIMAL(10, 2) NOT NULL,
  status VARCHAR(20) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_orders_user FOREIGN KEY (user_id) REFERENCES users(id),
  CONSTRAINT uk_orders_id_user UNIQUE KEY (id, user_id)
) ENGINE = InnoDB;

INSERT INTO users(name, city) VALUES
  ('Ada', '杭州'), ('Grace', NULL), ('Linus', '上海');

INSERT INTO orders(user_id, amount, status) VALUES
  (1, 100.00, 'PAID'),
  (1, 50.00, 'CREATED'),
  (3, 200.00, 'PAID');
```

唯一键和订单状态仅用于学习，真实业务还需要金额符号、状态流转和时间策略等约束。

### 3.2 基础查询与修改

```sql
SELECT id, name FROM users WHERE city = '杭州' ORDER BY id LIMIT 10;

UPDATE orders SET status = 'CANCELLED' WHERE id = 2 AND status = 'CREATED';

DELETE FROM orders WHERE id = 2 AND status = 'CANCELLED';
```

UPDATE/DELETE 先用相同条件 SELECT 确认范围，并关注影响行数。实验脚本若执行 DELETE，可重新插入第 2 单继续后续练习。

### 3.3 JOIN 与聚合

查询每个用户的已支付金额，并保留没有已支付订单的用户：

```sql
SELECT u.id, u.name, COALESCE(SUM(o.amount), 0) AS paid_amount
FROM users u
LEFT JOIN orders o
  ON o.user_id = u.id AND o.status = 'PAID'
GROUP BY u.id, u.name
ORDER BY u.id;
```

只保留累计支付大于 150 的用户时，将聚合条件放在 HAVING：

```sql
SELECT u.id, SUM(o.amount) AS paid_amount
FROM users u
JOIN orders o ON o.user_id = u.id
WHERE o.status = 'PAID'
GROUP BY u.id
HAVING SUM(o.amount) > 150;
```

### 3.4 `NOT EXISTS` 反查

查询没有订单的用户：

```sql
SELECT u.id, u.name
FROM users u
WHERE NOT EXISTS (
  SELECT 1 FROM orders o WHERE o.user_id = u.id
);
```

### 3.5 CTE 与窗口排名

```sql
WITH paid AS (
  SELECT id, user_id, amount, created_at
  FROM orders
  WHERE status = 'PAID'
), ranked AS (
  SELECT user_id, amount, created_at,
         ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY created_at DESC, id DESC) AS rn
  FROM paid
)
SELECT user_id, amount, created_at
FROM ranked
WHERE rn = 1;
```

该查询返回每个用户最新一笔已支付订单；相同创建时间时用 `id` 保证排序结果确定。

## 4. 版本对照

| 功能 | MySQL 5.7 | MySQL 8.0 |
|---|---|---|
| 窗口函数 | 不支持 | 支持 |
| CTE | 不支持 | 支持 |
| 降序索引 | 定义常被忽略 | 真正支持 |
| `EXPLAIN ANALYZE` | 不支持 | 8.0.18+ 支持 |
| 默认字符集 | 常见为 latin1 | utf8mb4 |

## 5. 对比与选型

| 需求 | 优先考虑 |
|---|---|
| 需要保留左表无匹配行 | LEFT JOIN |
| 判断“不存在” | NOT EXISTS，并注意关联键和 NULL |
| 每组一个汇总行 | GROUP BY |
| 每组第一条但仍保留所有明细 | 窗口函数后过滤 |
| 合并结果并保留重复 | UNION ALL |
| 合并结果并去重 | UNION，接受额外去重成本 |

## 6. 常见坑

1. **LEFT JOIN 后在 WHERE 过滤右表**：可能把 NULL 行过滤掉。
2. **用 `= NULL`**：应使用 `IS NULL`。
3. **COUNT(column) 当成 COUNT(*)**：前者忽略 NULL。
4. **UNION 与 UNION ALL 混淆**：是否需要去重决定语义和成本。
5. **窗口函数当成 GROUP BY**：窗口函数保留明细行。
6. **无 WHERE 的 UPDATE/DELETE**：会修改全表，先 SELECT 并确认影响范围。

## 7. 自测

1. WHERE 和 HAVING 分别在哪一阶段过滤？
2. LEFT JOIN 中右表条件放 ON 和 WHERE 有何差异？
3. `COUNT(*)` 与 `COUNT(city)` 在实验数据上有何不同？
4. 为什么反查不存在通常优先考虑 `NOT EXISTS`？
5. `ROW_NUMBER`、`RANK`、`DENSE_RANK` 如何处理并列？

**参考答案**：

1. WHERE 在分组前过滤行，HAVING 在分组和聚合后过滤组。
2. ON 决定匹配但保留左表；WHERE 可能把右表补出的 NULL 行过滤掉。
3. 前者统计全部三行用户，后者忽略 Grace 的 NULL 城市。
4. 它直接表达存在性，并避免 `NOT IN` 子查询中 NULL 导致的 UNKNOWN 问题。
5. ROW_NUMBER 始终唯一递增；RANK 并列后跳名次；DENSE_RANK 并列后不跳名次。

## 8. 延伸阅读

- [MySQL 8.0 SELECT 文档](https://dev.mysql.com/doc/refman/8.0/en/select.html)
- [MySQL 8.0 窗口函数](https://dev.mysql.com/doc/refman/8.0/en/window-functions.html)
- [第 7 卷数据库导读](../第7卷-数据库/00-本卷导读.md)
- [下一章：计算机网络与一次请求链路](02-计算机网络.md)

**下一章** → [计算机网络与一次请求链路](02-计算机网络.md)
