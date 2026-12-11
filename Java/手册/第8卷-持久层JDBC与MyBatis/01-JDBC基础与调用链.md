# 第 1 章 · JDBC 基础与调用链

> **一句话结论**：JDBC 是 Java 访问数据库的**唯一标准接口**，所有框架（MyBatis、Hibernate、JPA）**最终都落到 JDBC**。
> 一次查询的真实开销分布：**建连接 90% > 执行 SQL 8% > 结果映射 2%**——这就是连接池存在的原因。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. `Connection` / `Statement` / `ResultSet` 的关系 | 本章 2.1 |
| 2. 什么是 SPI | 本章 2.2 |

---

## 1. 它解决什么问题

### 1.1 没有 JDBC 的世界

```java
// 每个数据库厂商的 API 都不一样
// MySQL: com.mysql.jdbc.Connection
// Oracle: oracle.jdbc.OracleConnection
// PostgreSQL: org.postgresql.core.QueryExecutor
```

**后果**：

- 换数据库要重写所有数据访问代码
- 无法统一管理连接、事务

### 1.2 JDBC 的定位

```
应用代码
   ↓ 只依赖 java.sql.*
JDBC 接口（java.sql.Driver / Connection / Statement / ResultSet）
   ↓ 由驱动实现
MySQL Driver / Oracle Driver / PostgreSQL Driver
   ↓
数据库
```

**核心价值**：**面向接口编程 + SPI 自动加载驱动**。

---

## 2. 核心原理

### 2.1 五个核心接口

| 接口 | 作用 | 生命周期 |
|---|---|---|
| **`Driver`** | 建立连接 | 全局单例 |
| **`Connection`** | 一个数据库连接 + 事务边界 | **短**（用完必须关） |
| **`Statement`** | 执行静态 SQL | 短 |
| **`PreparedStatement`** | 执行预编译 SQL（带参数） | 短 |
| **`ResultSet`** | 结果集游标 | 短 |

**关系**：

```
Driver ──创建──→ Connection ──创建──→ Statement ──执行──→ ResultSet
                     │
                     └─ 事务边界：setAutoCommit(false) / commit() / rollback()
```

### 2.2 SPI 驱动的加载机制

**JDK 9 之前**：

```java
// 手动加载（已废弃）
Class.forName("com.mysql.jdbc.Driver");
```

**JDK 6+ / JDBC 4.0 之后**：**SPI 自动加载**。

```
mysql-connector-java.jar
└─ META-INF/services/java.sql.Driver
   内容：com.mysql.cj.jdbc.Driver
```

```java
// DriverManager 初始化时扫描所有 jar 的 META-INF/services/java.sql.Driver
// 自动 ServiceLoader.load(Driver.class)
Connection conn = DriverManager.getConnection(url, user, pwd);
```

**注意**：**JDK 9 模块化之后**，`java.sql` 模块需要 `requires java.sql`，SPI 仍然有效。

**坑**：某些环境（如 OSGi、自定义 ClassLoader、Spring Boot fat jar 的早期版本）SPI 会失效，需要手动 `Class.forName`。**Spring Boot 2.x+ 已解决**。

### 2.3 一个完整的手写 JDBC

```java
public User findById(long id) throws SQLException {
    String sql = "SELECT id, name, email FROM t_user WHERE id = ?";
    Connection conn = null;
    PreparedStatement ps = null;
    ResultSet rs = null;
    try {
        conn = DriverManager.getConnection(URL, USER, PWD);
        ps = conn.prepareStatement(sql);
        ps.setLong(1, id);
        rs = ps.executeQuery();
        if (rs.next()) {
            User u = new User();
            u.setId(rs.getLong("id"));
            u.setName(rs.getString("name"));
            u.setEmail(rs.getString("email"));
            return u;
        }
        return null;
    } finally {
        // 关闭顺序：ResultSet → Statement → Connection（逆序）
        if (rs != null) try { rs.close(); } catch (SQLException ignored) {}
        if (ps != null) try { ps.close(); } catch (SQLException ignored) {}
        if (conn != null) try { conn.close(); } catch (SQLException ignored) {}
    }
}
```

**这段代码暴露了 JDBC 的所有痛点**：

| 痛点 | 说明 |
|---|---|
| **样板代码多** | 每个查询都要写 20 行 |
| **资源管理繁琐** | 三层 `try-finally` |
| **结果映射手写** | `rs.getLong` / `rs.getString` |
| **连接创建昂贵** | 每次 `getConnection` 都要 TCP + 握手 + 认证 |
| **无连接复用** | 请求量大时连接数爆炸 |

**这正是 MyBatis 和连接池要解决的问题**。

### 2.4 JDBC 4.2 的 `try-with-resources`

```java
public User findById(long id) throws SQLException {
    String sql = "SELECT id, name, email FROM t_user WHERE id = ?";
    try (Connection conn = dataSource.getConnection();
         PreparedStatement ps = conn.prepareStatement(sql)) {
        ps.setLong(1, id);
        try (ResultSet rs = ps.executeQuery()) {
            if (rs.next()) {
                return mapUser(rs);
            }
            return null;
        }
    }
}
```

**`try-with-resources` 的关闭顺序是「逆序」**（后声明的先关），且**异常抑制**（`addSuppressed`）不会吞掉原始异常。

### 2.5 事务的手写控制

```java
Connection conn = dataSource.getConnection();
try {
    conn.setAutoCommit(false);   // 开启事务
    try (PreparedStatement ps1 = conn.prepareStatement("UPDATE t_account SET balance = balance - ? WHERE id = ?")) {
        ps1.setBigDecimal(1, amount);
        ps1.setLong(2, fromId);
        int rows = ps1.executeUpdate();
        if (rows != 1) throw new BizException("扣款失败");
    }
    try (PreparedStatement ps2 = conn.prepareStatement("UPDATE t_account SET balance = balance + ? WHERE id = ?")) {
        ps2.setBigDecimal(1, amount);
        ps2.setLong(2, toId);
        int rows = ps2.executeUpdate();
        if (rows != 1) throw new BizException("入账失败");
    }
    conn.commit();
} catch (Exception e) {
    conn.rollback();
    throw e;
} finally {
    conn.setAutoCommit(true);   // 恢复默认（连接池复用必须！）
    conn.close();               // 还回池，不是真关
}
```

**关键点**：

1. **`setAutoCommit(false)` 是开启事务的唯一方式**（JDBC 层面）
2. **`commit` / `rollback` 之后连接状态要恢复**，否则连接池复用时状态污染
3. **`close()` 在连接池中是「归还」**，不是真关闭

**坑**：`setAutoCommit(true)` 会**隐式提交**当前事务。如果 `rollback` 后忘记恢复，下次复用时可能出问题。

### 2.6 `Statement` vs `PreparedStatement`

```java
// Statement：字符串拼接，危险
Statement st = conn.createStatement();
st.executeQuery("SELECT * FROM t_user WHERE name = '" + name + "'");
// name = "1' OR '1'='1" → SELECT * FROM t_user WHERE name = '1' OR '1'='1'  → 全表泄露

// PreparedStatement：参数占位符，安全
PreparedStatement ps = conn.prepareStatement("SELECT * FROM t_user WHERE name = ?");
ps.setString(1, name);   // 无论 name 是什么，都只是「值」
ps.executeQuery();
```

**性能差异**：

| | `Statement` | `PreparedStatement` |
|---|---|---|
| SQL 解析 | 每次都要解析 | **预编译一次，可复用** |
| 参数安全 | ❌ 注入风险 | ✅ 安全 |
| 批量执行 | ❌ | ✅ `addBatch` |
| 数据库缓存执行计划 | ❌ | ✅ |

**结论**：**永远用 `PreparedStatement`**。

### 2.7 三个执行方法

| 方法 | 用途 | 返回值 |
|---|---|---|
| **`executeQuery`** | `SELECT` | `ResultSet` |
| **`executeUpdate`** | `INSERT` / `UPDATE` / `DELETE` / DDL | `int`（影响行数） |
| **`execute`** | 未知类型 | `boolean`（`true` = 有 `ResultSet`） |

**坑**：`executeUpdate` 对 DDL 返回 0，**不代表失败**。

### 2.8 `ResultSet` 的类型

```java
// 默认：只能向前、只读
Statement st = conn.createStatement();

// 可滚动、可更新
Statement st = conn.createStatement(
    ResultSet.TYPE_SCROLL_INSENSITIVE,   // 可滚动，不感知他人修改
    ResultSet.CONCUR_READ_ONLY           // 只读
);
rs.absolute(5);    // 跳到第 5 行
rs.previous();     // 上一行
```

**生产建议**：**用默认的只向前**（性能最好，内存占用最小）。可滚动结果集在 MySQL 驱动中会**把整个结果集加载到内存**。

### 2.9 `fetchSize` 与流式查询

**默认行为**：MySQL 驱动会把**所有结果**加载到内存，再返回给应用。

```java
// 10 万行 → 内存爆炸
ps = conn.prepareStatement("SELECT * FROM t_order");
ps.executeQuery();   // 一次性拉 10 万行到 JVM
```

**流式查询**：

```java
// MySQL 专属写法：fetchSize = Integer.MIN_VALUE
ps = conn.prepareStatement("SELECT * FROM t_order");
ps.setFetchSize(Integer.MIN_VALUE);   // 逐行流式读取
ResultSet rs = ps.executeQuery();
while (rs.next()) {
    // 处理一行，内存只占一行
}
```

**原理**：`Integer.MIN_VALUE` 会让 MySQL 驱动**关闭 `BufferedInputStream`**，改为逐行读取 socket。

**注意**：

- **流式期间不能执行其他 SQL**（同一连接被占用）
- **必须读完或关闭 `ResultSet`**，否则连接无法归还
- **`setFetchSize(1000)` 在 MySQL 中无效**（MySQL 驱动不支持分批拉取，要么全量要么流式）

**其他数据库**：

```java
// PostgreSQL：需要关闭 autoCommit
conn.setAutoCommit(false);
ps.setFetchSize(1000);   // 有效

// Oracle：默认就支持
ps.setFetchSize(1000);
```

### 2.10 JDBC 的批处理

```java
String sql = "INSERT INTO t_order (id, amount) VALUES (?, ?)";
try (PreparedStatement ps = conn.prepareStatement(sql)) {
    for (Order o : orders) {
        ps.setLong(1, o.getId());
        ps.setBigDecimal(2, o.getAmount());
        ps.addBatch();

        if (++count % 500 == 0) {
            ps.executeBatch();
            ps.clearBatch();
        }
    }
    ps.executeBatch();   // 剩余
}
```

**批处理的性能提升来源**：

- 减少网络往返（`rewriteBatchedStatements=true` 时合并成一条 `INSERT ... VALUES (...), (...)`）
- 减少 SQL 解析次数

**MySQL 必开参数**：

```
jdbc:mysql://host/db?rewriteBatchedStatements=true
```

**没有这个参数时**，`addBatch` 只是**逐条发送**，性能提升有限（约 20%）。开启后**提升 5~10 倍**。

### 2.11 JDBC 常用 URL 参数

```
jdbc:mysql://localhost:3306/db?useUnicode=true&characterEncoding=utf8mb4
  &useSSL=false&serverTimezone=Asia/Shanghai
  &rewriteBatchedStatements=true
  &allowPublicKeyRetrieval=true
  &zeroDateTimeBehavior=convertToNull
  &connectTimeout=3000&socketTimeout=60000
```

| 参数 | 作用 | 建议 |
|---|---|---|
| `characterEncoding` | 字符集 | `utf8mb4`（MySQL 8 可省） |
| `useSSL` | 是否用 SSL | 内网 `false`，公网 `true` |
| `serverTimezone` | 时区 | **必须显式设置**，否则时间错乱 |
| **`rewriteBatchedStatements`** | **批量插入合并** | **必须 `true`** |
| `allowPublicKeyRetrieval` | MySQL 8 认证 | 内网 `true` |
| `zeroDateTimeBehavior` | `0000-00-00` 处理 | `convertToNull` |
| `connectTimeout` | 建连接超时 | 3000ms |
| `socketTimeout` | 读超时 | 与业务 SLA 匹配 |
| `useCursorFetch` | 游标 | 配合 `setFetchSize` |

**`serverTimezone` 的坑**：

```java
// 不设置 serverTimezone
// JDBC 驱动按 JVM 默认时区解释
// 如果 DB 是 UTC、JVM 是 Asia/Shanghai → 时间差 8 小时
```

**规范**：**DB 存 UTC 或统一时区 + JDBC 显式指定 `serverTimezone`**。

### 2.12 JDBC 的时区处理

```java
// 三种时间类型
java.sql.Date        // 只有日期（年月日）
java.sql.Time        // 只有时间（时分秒）
java.sql.Timestamp   // 日期 + 时间 + 纳秒

// JDK 8+ 推荐用 java.time
ps.setObject(1, LocalDateTime.now());   // 不带时区
ps.setObject(2, Instant.now());         // 带时区（推荐）
```

**`LocalDateTime` vs `Instant`**：

| 类型 | 时区 | 建议 |
|---|---|---|
| `LocalDateTime` | 无 | 适合「本地业务时间」 |
| `Instant` | UTC | **推荐**，跨时区无歧义 |
| `OffsetDateTime` | 带偏移 | 适合跨时区展示 |

**MySQL 字段对应**：

- `DATETIME` → `LocalDateTime`
- `TIMESTAMP`（存 UTC）→ `Instant`

### 2.13 JDBC 元数据

```java
DatabaseMetaData meta = conn.getMetaData();
meta.getDatabaseProductName();    // "MySQL"
meta.getDatabaseProductVersion(); // "8.0.33"

ResultSetMetaData rsMeta = rs.getMetaData();
int count = rsMeta.getColumnCount();
for (int i = 1; i <= count; i++) {
    String name = rsMeta.getColumnLabel(i);
    String type = rsMeta.getColumnTypeName(i);
}
```

**MyBatis 的 `ResultMap` 自动映射就依赖 `ResultSetMetaData`**。

---

## 3. 正确用法

### 3.1 封装一个极简的 JDBC 工具

```java
public class JdbcTemplate {
    private final DataSource dataSource;

    public JdbcTemplate(DataSource dataSource) {
        this.dataSource = dataSource;
    }

    public <T> List<T> query(String sql, RowMapper<T> mapper, Object... args) {
        try (Connection conn = dataSource.getConnection();
             PreparedStatement ps = conn.prepareStatement(sql)) {
            for (int i = 0; i < args.length; i++) {
                ps.setObject(i + 1, args[i]);
            }
            try (ResultSet rs = ps.executeQuery()) {
                List<T> list = new ArrayList<>();
                int rowNum = 0;
                while (rs.next()) {
                    list.add(mapper.mapRow(rs, rowNum++));
                }
                return list;
            }
        } catch (SQLException e) {
            throw new DataAccessException("查询失败: " + sql, e);
        }
    }

    public int update(String sql, Object... args) {
        try (Connection conn = dataSource.getConnection();
             PreparedStatement ps = conn.prepareStatement(sql)) {
            for (int i = 0; i < args.length; i++) {
                ps.setObject(i + 1, args[i]);
            }
            return ps.executeUpdate();
        } catch (SQLException e) {
            throw new DataAccessException("更新失败: " + sql, e);
        }
    }
}

@FunctionalInterface
public interface RowMapper<T> {
    T mapRow(ResultSet rs, int rowNum) throws SQLException;
}
```

**这就是 Spring `JdbcTemplate` 的雏形**。

### 3.2 处理 `SQLException`

```java
try {
    ps.executeUpdate();
} catch (SQLIntegrityConstraintViolationException e) {
    // 唯一键冲突（MySQL error code 1062）
    throw new BizException("数据已存在");
} catch (SQLTransactionRollbackException e) {
    // 死锁（MySQL error code 1213）
    // 可重试
} catch (SQLTimeoutException e) {
    // 超时
} catch (SQLException e) {
    // 其他
    log.error("SQL 执行失败, sql={}", sql, e);
    throw new DataAccessException(e);
}
```

**MySQL 常见错误码**：

| Code | 含义 |
|---|---|
| 1062 | 唯一键冲突 |
| 1213 | 死锁 |
| 1205 | 锁等待超时 |
| 1040 | 连接数满 |
| 2006 / 2013 | 连接断开 |

### 3.3 类型映射表

| Java 类型 | `setXxx` | MySQL 类型 |
|---|---|---|
| `String` | `setString` | `VARCHAR` / `CHAR` / `TEXT` |
| `long` | `setLong` | `BIGINT` |
| `int` | `setInt` | `INT` |
| `BigDecimal` | `setBigDecimal` | `DECIMAL` |
| `boolean` | `setBoolean` | `TINYINT(1)` |
| `LocalDateTime` | `setObject` | `DATETIME` |
| `Instant` | `setObject` | `TIMESTAMP` |
| `byte[]` | `setBytes` | `BLOB` |

**`NULL` 的处理**：

```java
// 错误：setLong(null) 会 NPE（基本类型不能为 null）
ps.setLong(1, null);   // 编译错误（long 不能为 null）

// 错误：setObject 能传 null，但类型推断可能出错
ps.setObject(1, null);   // MySQL 可能报 "Unknown column type"

// 正确：显式指定类型
ps.setNull(1, Types.BIGINT);
```

**`BigDecimal` 的坑**：

```java
// 错误：double 精度丢失
ps.setDouble(1, 0.1 + 0.2);   // 0.30000000000000004

// 正确：用 BigDecimal
ps.setBigDecimal(1, new BigDecimal("0.30"));
```

### 3.4 分页查询

```sql
-- MySQL 分页
SELECT * FROM t_order ORDER BY id LIMIT ?, ?;
-- 参数 1: offset, 参数 2: size
```

```java
ps.setInt(1, (page - 1) * size);
ps.setInt(2, size);
```

**参数校验**（防 `LIMIT -1`）：

```java
if (page < 1) page = 1;
if (size < 1 || size > 1000) size = 20;   // 限制最大页大小
```

### 3.5 事务的正确写法（模板方法）

```java
public <T> T inTransaction(Supplier<T> action) {
    Connection conn = null;
    try {
        conn = dataSource.getConnection();
        boolean oldAutoCommit = conn.getAutoCommit();
        conn.setAutoCommit(false);
        try {
            T result = action.get();
            conn.commit();
            return result;
        } catch (RuntimeException e) {
            conn.rollback();
            throw e;
        } finally {
            conn.setAutoCommit(oldAutoCommit);   // 恢复
        }
    } catch (SQLException e) {
        throw new DataAccessException(e);
    } finally {
        if (conn != null) try { conn.close(); } catch (SQLException ignored) {}
    }
}
```

**这就是 Spring `TransactionTemplate` 的核心逻辑**。

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| JDBC 4.0（JDK 6） | SPI 自动加载驱动 |
| JDBC 4.1（JDK 7） | `try-with-resources` 支持 `Connection`/`Statement`/`ResultSet` |
| JDBC 4.2（JDK 8） | `setObject` 支持 `java.time`；`SQLType` 增强 |
| JDBC 4.3（JDK 9） | 模块化 `java.sql` |
| MySQL Connector/J 5.x | `com.mysql.jdbc.Driver` |
| **MySQL Connector/J 8.x** | **`com.mysql.cj.jdbc.Driver`**（包名变了！） |
| Connector/J 8.0.23+ | 支持 `localDateTime` / `instant` 直接映射 |

**升级坑**：从 `mysql-connector-java:5.1.x` 升到 `8.x`：

- 包名 `com.mysql.jdbc` → `com.mysql.cj.jdbc`
- 必须指定 `serverTimezone`
- `useSSL` 默认 `true`，内网要显式 `false`
- `zeroDateTimeBehavior` 默认 `EXCEPTION`

---

## 5. 对比与选型

### 5.1 JDBC 封装方案对比

| 方案 | 抽象层次 | 学习成本 | 灵活性 |
|---|---|---|---|
| 原生 JDBC | 最低 | 低 | 最高 |
| **Spring `JdbcTemplate`** | 中 | 低 | 高 |
| **MyBatis** | 中高 | 中 | 高（手写 SQL） |
| JPA / Hibernate | 最高 | 高 | 中（自动生成 SQL） |
| JOOQ | 中高 | 中 | 高（类型安全） |

**选型建议**：

- **复杂查询多、需要精细控制 SQL** → **MyBatis**
- **CRUD 为主、领域模型复杂** → **JPA**
- **简单脚本、报表** → **JdbcTemplate**
- **追求类型安全** → **JOOQ**

### 5.2 三种查询方式对比

| | `Statement` | `PreparedStatement` | `CallableStatement` |
|---|---|---|---|
| 用途 | 静态 SQL | 带参数 SQL | 存储过程 |
| 注入安全 | ❌ | ✅ | ✅ |
| 预编译 | ❌ | ✅ | ✅ |
| 批量 | ❌ | ✅ | ✅ |

---

## 6. 常见坑

### 6.1 坑一：忘记关闭资源

```java
// 错误：异常时连接泄漏
Connection conn = dataSource.getConnection();
PreparedStatement ps = conn.prepareStatement(sql);
ResultSet rs = ps.executeQuery();
// 没有 finally → 异常时连接永不归还
```

**后果**：连接池耗尽，应用挂死。

**修复**：`try-with-resources`。

### 6.2 坑二：关闭顺序错误

```java
// 错误：先关 Connection
conn.close();
rs.close();   // 抛异常或无效
```

**正确顺序**：`ResultSet` → `Statement` → `Connection`（`try-with-resources` 自动保证）。

### 6.3 坑三：连接池里 `close()` 后继续用

```java
try (Connection conn = dataSource.getConnection()) {
    // ...
}
conn.createStatement();   // 连接已归还，可能被其他线程复用 → 数据错乱
```

### 6.4 坑四：`setAutoCommit(false)` 后忘记恢复

```java
conn.setAutoCommit(false);
// ... 业务
conn.close();   // 还回池，但 autoCommit 仍是 false
// 下一个使用者拿到这个连接 → 他的 SQL 不会自动提交 → 数据丢失
```

**修复**：`finally` 中 `conn.setAutoCommit(true)`，或**用连接池的 `resetOnReturn` 机制**（HikariCP 默认会重置）。

### 6.5 坑五：`rewriteBatchedStatements` 没开

```java
// 以为批量插入很快，实际逐条发送
ps.addBatch();   // 没有 rewriteBatchedStatements → 逐条
```

**修复**：URL 加 `rewriteBatchedStatements=true`。

### 6.6 坑六：`serverTimezone` 没设

**现象**：存进去 `2024-01-15 10:00:00`，查出来 `2024-01-15 18:00:00`（差 8 小时）。

**修复**：URL 加 `serverTimezone=Asia/Shanghai`（或 `UTC` + 全链路统一）。

### 6.7 坑七：`BigDecimal` 用 `double` 构造

```java
new BigDecimal(0.1);          // 0.1000000000000000055511151231257827...
new BigDecimal("0.1");        // 0.1  ✅
new BigDecimal.valueOf(0.1);  // 0.1  ✅（内部用 Double.toString）
```

### 6.8 坑八：`getInt` 对 `NULL` 返回 0

```java
int age = rs.getInt("age");   // NULL → 0，无法区分「0 岁」和「未填」
```

**修复**：

```java
int age = rs.getInt("age");
if (rs.wasNull()) {
    // 是 NULL
}
```

### 6.9 坑九：流式查询不关闭

```java
ps.setFetchSize(Integer.MIN_VALUE);
rs = ps.executeQuery();
while (rs.next()) { ... }
// 没有 close → 连接无法归还
```

### 6.10 坑十：在流式查询期间执行其他 SQL

```java
rs = ps.executeQuery();   // 流式
while (rs.next()) {
    // 错误：同一连接不能并发执行
    otherPs.executeUpdate();
}
```

**修复**：用两个连接，或先读完再处理。

### 6.11 坑十一：`LIMIT` 参数用字符串拼接

```java
// 错误：注入风险 + 语法错误
String sql = "SELECT * FROM t LIMIT " + offset + ", " + size;

// 正确：用占位符
String sql = "SELECT * FROM t LIMIT ?, ?";
ps.setInt(1, offset);
ps.setInt(2, size);
```

**注意**：部分驱动（如旧版 Oracle）不支持 `LIMIT` 占位符，MySQL 支持。

### 6.12 坑十二：`executeQuery` 执行 `UPDATE`

```java
// 错误：抛 SQLException "Can not issue data manipulation statements with executeQuery()"
ps.executeQuery("UPDATE t SET ...");

// 正确
ps.executeUpdate("UPDATE t SET ...");
```

---

## 7. 自测

### 概念问

1. JDBC 的五个核心接口是什么？生命周期各是什么？
2. JDBC 4.0 之后驱动是怎么自动加载的？

### 对比问

3. `Statement` 和 `PreparedStatement` 的四个区别？
4. `executeQuery` / `executeUpdate` / `execute` 分别什么时候用？

### 场景问

5. 「导出 100 万行数据到 CSV」——怎么避免 OOM？
6. 「批量插入 10 万条」——怎么写最快？

### 参考答案要点

1. `Driver`（全局单例）、`Connection`（短，事务边界）、`Statement`/`PreparedStatement`（短）、`ResultSet`（短）。
2. SPI：jar 包内 `META-INF/services/java.sql.Driver` 声明实现类，`DriverManager` 初始化时用 `ServiceLoader` 扫描加载。
3. ① SQL 解析次数（`PreparedStatement` 预编译可复用）；② 注入安全（`PreparedStatement` 安全）；③ 批量执行（`PreparedStatement` 支持）；④ 执行计划缓存（`PreparedStatement` 可被 DB 缓存）。
4. `executeQuery` → `SELECT`；`executeUpdate` → `INSERT`/`UPDATE`/`DELETE`/DDL；`execute` → 类型未知时。
5. `setFetchSize(Integer.MIN_VALUE)` 流式读取，逐行写 CSV，全程只占一行内存；或用游标分页 `WHERE id > lastId LIMIT 1000`。
6. `PreparedStatement.addBatch()` + `executeBatch()`，每 500~1000 条提交一次，**URL 必须加 `rewriteBatchedStatements=true`**。

---

## 8. 延伸阅读

- 下一章：连接池原理与调优
- 第 3 章：`PreparedStatement` 与 SQL 注入（深入协议层）
- 第 7 卷：数据库索引与慢查询
- 《JDBC 4.2 Specification》
- MySQL Connector/J 官方文档「Configuration Properties」

---

**下一章** → [第 2 章 · 连接池原理与调优](02-连接池原理与调优.md)