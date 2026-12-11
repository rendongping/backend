# 第 3 章 · PreparedStatement 与 SQL 注入

> **一句话结论**：SQL 注入的**唯一根源**是「把用户输入当 SQL 语法解析」。
> `PreparedStatement` 能防注入，**不是因为「转义了特殊字符」，而是因为参数走的是独立的协议通道，永远不参与 SQL 解析**。
> MyBatis 的 `#{}` = `PreparedStatement` 占位符；`${}` = **字符串拼接**，**能注入**。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. `Statement` 和 `PreparedStatement` 的区别 | 第 1 章 2.6 |
| 2. SQL 的词法/语法解析 | 第 7 卷第 1 章 |

---

## 1. 它解决什么问题

### 1.1 SQL 注入的经典案例

**登录接口**：

```java
String sql = "SELECT * FROM t_user WHERE username = '" + username
           + "' AND password = '" + password + "'";
Statement st = conn.createStatement();
ResultSet rs = st.executeQuery(sql);
```

**攻击 1：万能密码**

```
username = admin
password = ' OR '1'='1
```

拼出来的 SQL：

```sql
SELECT * FROM t_user WHERE username = 'admin' AND password = '' OR '1'='1'
--                                                          ↑ 恒真
-- 结果：返回所有用户，取第一条 → 登录成功
```

**攻击 2：注释掉后续条件**

```
username = admin'--
password = 任意
```

```sql
SELECT * FROM t_user WHERE username = 'admin'--' AND password = 'xxx'
--                                          ↑ 注释掉后面所有
```

**攻击 3：UNION 拖库**

```
username = ' UNION SELECT id, username, password FROM t_admin--
```

```sql
SELECT * FROM t_user WHERE username = '' UNION SELECT id, username, password FROM t_admin--' AND ...
-- 结果：把管理员表数据带到前台
```

**攻击 4：堆叠查询（需要驱动支持）**

```
username = '; DROP TABLE t_user;--
```

```sql
SELECT * FROM t_user WHERE username = ''; DROP TABLE t_user;--
```

**注意**：**MySQL 驱动默认不支持多语句**（`allowMultiQueries=false`），所以堆叠查询在 MySQL JDBC 中默认不生效。但 **`allowMultiQueries=true` 时会生效**。

### 1.2 注入的危害等级

| 等级 | 攻击 | 后果 |
|---|---|---|
| 1 | 绕过登录 | 越权访问 |
| 2 | UNION 拖库 | 数据泄露 |
| 3 | 盲注（布尔/时间） | 逐字猜解数据 |
| 4 | 写文件（`INTO OUTFILE`） | 写 Webshell |
| 5 | 堆叠查询 | 删库、提权 |

**OWASP Top 10** 中，注入类问题（`A03:2021 - Injection`）长期在榜。

---

## 2. 核心原理

### 2.1 为什么拼接会被注入

**关键：SQL 是一条「字符串」被整体解析的**。

```
输入：username = "admin' OR '1'='1"
SQL ：SELECT * FROM t_user WHERE username = 'admin' OR '1'='1'
                                              ↑ 解析器看到的是「语法」
```

**解析器无法区分**「哪些字符是数据、哪些是语法」——因为**拼接后它们混在一起了**。

### 2.2 `PreparedStatement` 的协议层原理

**MySQL 协议**：

```
① COM_STMT_PREPARE
   客户端 → 服务端：SELECT * FROM t_user WHERE username = ?
   服务端：解析 SQL，生成执行计划，返回 statement_id + 参数元信息

② COM_STMT_EXECUTE
   客户端 → 服务端：statement_id + 参数值（二进制，带类型）
   服务端：把参数值「填」进执行计划，执行
```

**关键**：**SQL 在 `PREPARE` 阶段就已经解析完成**，`EXECUTE` 阶段只传**值**。

```
PREPARE 阶段：
  SQL 模板："SELECT * FROM t_user WHERE username = ?"
  解析结果：语法树（已固定）
  ↑ 此时 SQL 结构已经确定，参数还没来

EXECUTE 阶段：
  参数：username = "admin' OR '1'='1"
  ↑ 这个值被当作「字符串字面量」塞进语法树的「值节点」
  ↑ 无论内容是什么，都不会改变语法树结构
```

**结果**：

```sql
-- 实际执行等价于
SELECT * FROM t_user WHERE username = 'admin\' OR \'1\'=\'1'
-- 或者（二进制协议）直接传字节，无需转义
-- 总之：整个字符串被当作一个「值」，不是语法
```

### 2.3 常见误解澄清

**误解 1：「`PreparedStatement` 会转义特殊字符」**

❌ **错**。`PreparedStatement` **不做字符串转义**。

- **服务端预编译**（`useServerPrepStmts=true`）：参数以**二进制**传输，根本不经过字符串拼接
- **客户端预编译**（MySQL 默认）：驱动在本地做**参数替换**，但**替换时按类型处理**（字符串会加引号并转义，数字直接放）

**真相**：**参数永远不参与 SQL 语法解析**，这是安全的根本原因。

**误解 2：「用了 `PreparedStatement` 就绝对安全」**

❌ **错**。以下情况仍会注入：

```java
// 表名/列名/ORDER BY 无法用占位符
String sql = "SELECT * FROM " + tableName + " WHERE id = ?";
// tableName 来自用户 → 注入
```

**原因**：**占位符只能代替「值」，不能代替「标识符」（表名、列名、关键字）**。

**正确做法**：**白名单校验**。

```java
private static final Set<String> ALLOWED_SORT = Set.of("id", "created_at", "amount");

public List<Order> list(String sortBy) {
    if (!ALLOWED_SORT.contains(sortBy)) {
        throw new IllegalArgumentException("非法排序字段");
    }
    String sql = "SELECT * FROM t_order ORDER BY " + sortBy;   // 白名单后才拼接
    // ...
}
```

**误解 3：「`${}` 只要加了单引号就安全」**

```xml
<!-- 错误：加引号也挡不住注入 -->
<select id="findByName">
    SELECT * FROM t_user WHERE name = '${name}'
</select>
```

**输入** `name = a' OR '1'='1`：

```sql
SELECT * FROM t_user WHERE name = 'a' OR '1'='1'
```

**引号被闭合了**。**加引号完全无效**。

### 2.4 MySQL 驱动的两种预编译模式

#### 客户端预编译（默认）

```
useServerPrepStmts = false（默认）
```

**流程**：

```
① 驱动在本地把 ? 替换成转义后的值
② 生成完整 SQL 字符串
③ 用 COM_QUERY 发给服务端
④ 服务端每次重新解析
```

**优点**：兼容性好（不需要服务端支持）
**缺点**：**没有真正预编译**，每次都要解析（但**安全性仍然有保证**，因为驱动做了正确的转义/引号处理）

**驱动的转义实现**（`com.mysql.cj.ClientPreparedStatement`）：

```java
// 简化逻辑
private String escapeString(String x) {
    // 处理 \0 \n \r \\ ' " \Z
    // 关键：' → \'
}
```

**注意**：转义依赖**字符集**。如果 `characterEncoding` 配置错误（如 `GBK`），可能出现**宽字节注入**。

#### 服务端预编译

```
useServerPrepStmts = true
cachePrepStmts = true
prepStmtCacheSize = 250
prepStmtCacheSqlLimit = 2048
```

**流程**：

```
① COM_STMT_PREPARE → 服务端解析，返回 statement_id
② COM_STMT_EXECUTE → 传 statement_id + 二进制参数
```

**优点**：

- **真正的预编译**，SQL 只解析一次（性能提升）
- **参数二进制传输**，无转义问题
- **无宽字节注入风险**

**缺点**：

- 需要服务端支持（MySQL 4.1+ 都支持）
- 连接池复用时 `statement_id` 失效（需 `cachePrepStmts`）

**推荐配置**：

```
jdbc:mysql://host/db?useServerPrepStmts=true&cachePrepStmts=true&prepStmtCacheSize=250&prepStmtCacheSqlLimit=2048
```

**性能提升**：高并发下 **10%~20%**（减少解析开销）。

### 2.5 宽字节注入

**背景**：GBK 编码中，某些汉字的第二个字节是 `0x5C`（反斜杠 `\`）。

```
汉字「運」的 GBK 编码 = 0xD5 0x5C
                            ↑    ↑
                            第一字节 第二字节（正好是 \）
```

**攻击**：

```
输入：%df' OR '1'='1
经过 addslashes 转义：%df\' OR \'1\'=\'1
GBK 解码：%df\ → 0xDF 0x5C = 「運」+ 被吞掉的 \
实际 SQL：運' OR '1'='1   ← 引号又闭合了！
```

**防御**：

1. **用 `utf8mb4`**（UTF-8 中不存在这种「第二字节是 `0x5C`」的字符）
2. **用 `PreparedStatement`**（服务端预编译时参数是二进制，无编码问题）
3. **设置 `character_set_client = utf8mb4`**（`SET NAMES utf8mb4`）

**结论**：**字符集统一 `utf8mb4` + `PreparedStatement` = 双重保险**。

### 2.6 MyBatis 的 `#{}` 和 `${}`

| | `#{}` | `${}` |
|---|---|---|
| 底层 | `PreparedStatement` 占位符 `?` | **字符串拼接** |
| 注入安全 | ✅ | ❌ |
| 类型处理 | 自动（`setLong`/`setString`） | 无（原样拼） |
| 预编译 | ✅ | ❌ |
| 适用 | **参数值** | 表名、列名、`ORDER BY` |

**源码对比**：

```java
// #{} → ParameterMappingTokenHandler
// 生成 ParameterMapping，最终在 PreparedStatement 中 setXxx

// ${} → TextSqlNode
// 直接用 Ognl 求值后字符串替换
public String handleToken(String content) {
    Object value = OgnlCache.getValue(content, bindings);
    return String.valueOf(value);   // 直接拼进 SQL
}
```

**`${}` 的合法用途**：

```xml
<!-- ① 动态表名（分表） -->
<select id="selectByTable">
    SELECT * FROM ${tableName} WHERE id = #{id}
</select>
<!-- 但 tableName 必须白名单校验 -->

<!-- ② 动态列名（排序） -->
<select id="list">
    SELECT * FROM t_order ORDER BY ${sortField} ${sortOrder}
</select>
<!-- sortField / sortOrder 必须白名单 -->

<!-- ③ 批量 IN（不推荐，用 foreach 更好） -->
<select id="findByIds">
    SELECT * FROM t_user WHERE id IN (${ids})
</select>
<!-- ❌ 危险！ids = "1) OR (1=1" → 注入 -->
```

**`IN` 的正确写法**：

```xml
<select id="findByIds" resultType="User">
    SELECT * FROM t_user WHERE id IN
    <foreach collection="ids" item="id" open="(" separator="," close=")">
        #{id}
    </foreach>
</select>
```

### 2.7 MyBatis 中 `${}` 的安全封装

```java
public class SqlSafeUtils {
    private static final Pattern IDENTIFIER = Pattern.compile("^[a-zA-Z_][a-zA-Z0-9_]{0,63}$");

    /** 校验标识符（表名、列名），防止注入 */
    public static String checkIdentifier(String name) {
        if (name == null || !IDENTIFIER.matcher(name).matches()) {
            throw new IllegalArgumentException("非法标识符: " + name);
        }
        return name;
    }

    /** 校验排序方向 */
    public static String checkSortOrder(String order) {
        return "DESC".equalsIgnoreCase(order) ? "DESC" : "ASC";
    }
}
```

```xml
<select id="list">
    SELECT * FROM t_order
    ORDER BY ${@com.example.SqlSafeUtils@checkIdentifier(sortField)}
             ${@com.example.SqlSafeUtils@checkSortOrder(sortOrder)}
</select>
```

**MyBatis 支持 `@Class@method(args)` 的 OGNL 静态方法调用**——这是安全的 `${}` 用法。

### 2.8 `ORDER BY` 注入

```xml
<!-- 危险 -->
ORDER BY ${sortField} ${sortOrder}
```

**注入 payload**：

```
sortField = (CASE WHEN (SELECT SUBSTRING(password,1,1) FROM t_admin LIMIT 1)='a' THEN id ELSE name END)
```

**这是「盲注」**——通过排序结果推断数据。

**防御**：

```java
// 枚举白名单（最安全）
public enum OrderSort {
    ID("id"), CREATED_AT("created_at"), AMOUNT("amount");

    private final String column;
    public static String of(String name) {
        return Arrays.stream(values())
                .filter(e -> e.name().equalsIgnoreCase(name))
                .findFirst()
                .orElseThrow(() -> new IllegalArgumentException("非法排序"))
                .column;
    }
}
```

### 2.9 `LIKE` 的注入与转义

```xml
<!-- 危险：${} 拼接 -->
SELECT * FROM t_user WHERE name LIKE '%${keyword}%'
```

**修复 1：用 `#{}` + `CONCAT`**

```xml
<select id="search">
    SELECT * FROM t_user WHERE name LIKE CONCAT('%', #{keyword}, '%')
</select>
```

**修复 2：应用层拼接通配符**

```java
String pattern = "%" + escapeLike(keyword) + "%";
mapper.search(pattern);

// 转义 LIKE 的特殊字符
private String escapeLike(String s) {
    return s.replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_");
}
```

**注意**：`%` 和 `_` 在 `LIKE` 中是通配符。用户输入 `%` 会匹配所有——**不是注入，但是逻辑漏洞**（性能问题）。

### 2.10 二次注入

**场景**：

```
① 攻击者注册用户名：admin'--
② 数据存入 DB（转义正确，存的是原文 admin'--）
③ 后台管理页面从 DB 读出用户名，拼接进 SQL：
   "UPDATE t_user SET status = 1 WHERE username = '" + name + "'"
④ 注入触发
```

**关键**：**第一次写入是安全的，第二次从 DB 读出再拼接时不安全**。

**防御**：**所有拼接点都要用 `PreparedStatement`**，不要因为「数据来自 DB」就信任。

### 2.11 防御纵深

```
第 1 层：PreparedStatement（根本）
第 2 层：输入校验（白名单、长度、格式）
第 3 层：ORM 框架（MyBatis #{}）
第 4 层：数据库权限最小化（应用账号只有 DML 权限，无 DROP/FILE）
第 5 层：WAF（Web 应用防火墙）
第 6 层：SQL 审计（Druid WallFilter）
```

**任何一层都不能单独依赖**——纵深防御才是正确姿势。

---

## 3. 正确用法

### 3.1 MyBatis 安全编码规范

```xml
<!-- ✅ 参数值：必须用 #{} -->
<select id="findById" resultType="User">
    SELECT id, name, email FROM t_user WHERE id = #{id}
</select>

<!-- ✅ 动态条件：用 <if> + #{} -->
<select id="search" resultType="User">
    SELECT * FROM t_user
    <where>
        <if test="name != null and name != ''">
            AND name LIKE CONCAT('%', #{name}, '%')
        </if>
        <if test="status != null">
            AND status = #{status}
        </if>
    </where>
</select>

<!-- ✅ IN 查询：用 <foreach> -->
<select id="findByIds" resultType="User">
    SELECT * FROM t_user WHERE id IN
    <foreach collection="ids" item="id" open="(" separator="," close=")">
        #{id}
    </foreach>
</select>

<!-- ⚠️ 排序：${} 必须白名单 -->
<select id="list" resultType="Order">
    SELECT * FROM t_order
    ORDER BY ${@com.example.SqlSafeUtils@checkIdentifier(sortField)} DESC
</select>

<!-- ⚠️ 动态表名：${} 必须白名单 -->
<select id="selectFromTable">
    SELECT * FROM ${@com.example.SqlSafeUtils@checkTableName(tableName)}
    WHERE id = #{id}
</select>
```

### 3.2 MyBatis-Plus 的安全性

**MyBatis-Plus 的 `QueryWrapper` 默认是安全的**：

```java
// ✅ 安全：eq 用占位符
new QueryWrapper<User>().eq("name", userInput);
// SQL: WHERE name = ?

// ❌ 危险：apply / last 直接拼字符串
new QueryWrapper<User>().apply("name = '" + userInput + "'");
// SQL: WHERE name = 'xxx'  ← 注入

// ✅ 安全：apply 用 {0} 占位
new QueryWrapper<User>().apply("name = {0}", userInput);

// ❌ 危险：last 追加任意 SQL
new QueryWrapper<User>().last("ORDER BY " + sortField);

// ❌ 危险：orderByAsc 的列名不校验
new QueryWrapper<User>().orderByAsc(userInput);
// SQL: ORDER BY <userInput>  ← 注入
```

**MyBatis-Plus 3.5.3.2+ 修复了 `orderBy` 的注入**（加了列名正则校验），但**老版本仍有风险**。

**规范**：

```java
// 列名必须白名单
private static final Set<String> SORTABLE = Set.of("id", "created_at", "amount");

public List<Order> list(String sortField) {
    if (!SORTABLE.contains(sortField)) {
        throw new IllegalArgumentException("非法排序字段");
    }
    return orderMapper.selectList(
            new QueryWrapper<Order>().orderByDesc(sortField));
}
```

### 3.3 输入校验的实践

```java
public record CreateUserCmd(
        @NotBlank
        @Pattern(regexp = "^[a-zA-Z0-9_]{3,20}$", message = "用户名只能包含字母数字下划线，3~20 位")
        String username,

        @NotBlank
        @Size(min = 8, max = 64)
        String password,

        @Email
        String email
) {}
```

```java
@RestController
public class UserController {
    @PostMapping("/users")
    public Result create(@Valid @RequestBody CreateUserCmd cmd) {
        // 校验通过才会进来
        return Result.ok(userService.create(cmd));
    }
}
```

**注意**：**输入校验是「第二道防线」，不是「第一道」**。第一道永远是 `PreparedStatement`。

### 3.4 数据库权限最小化

```sql
-- ✅ 应用账号只有业务表的 DML 权限
CREATE USER 'app'@'%' IDENTIFIED BY 'xxx';
GRANT SELECT, INSERT, UPDATE, DELETE ON biz_db.* TO 'app'@'%';

-- ❌ 不要给这些
-- GRANT ALL ON *.* TO 'app'@'%';
-- GRANT FILE ON *.* TO 'app'@'%';        -- 允许 INTO OUTFILE
-- GRANT DROP ON *.* TO 'app'@'%';
```

**价值**：即使被注入，攻击者**也无法 `DROP TABLE` 或读写文件**。

**`secure_file_priv`**：

```ini
[mysqld]
secure_file_priv = /var/lib/mysql-files   # 限制 INTO OUTFILE 的路径
# 或 secure_file_priv = NULL              # 完全禁用
```

### 3.5 Druid WallFilter 配置

```yaml
spring:
  datasource:
    druid:
      filters: wall,stat
      filter:
        wall:
          enabled: true
          config:
            multi-statement-allow: false      # 禁止多语句
            delete-allow: true
            drop-table-allow: false           # 禁止 DROP TABLE
            select-all-column-allow: true
            select-where-always-true-allow: false   # 禁止 1=1
```

**注意**：`WallFilter` 是**语法级检测**，有**误报风险**（如合法的 `1=1`）。**生产环境建议先 `log` 模式观察，再切 `block`**。

### 3.6 代码审计的关键点

**搜索这些模式**：

```bash
# ① 字符串拼接 SQL
rg '"(SELECT|INSERT|UPDATE|DELETE).*\+' --type java

# ② 用 Statement 而非 PreparedStatement
rg 'createStatement\(\)' --type java

# ③ MyBatis 的 ${
rg '\$\{' --type xml

# ④ MyBatis-Plus 的危险 API
rg '\.(apply|last|orderBy|having)\(' --type java
```

**CI 集成**：

```xml
<!-- SpotBugs + FindSecBugs -->
<plugin>
    <groupId>com.github.spotbugs</groupId>
    <artifactId>spotbugs-maven-plugin</artifactId>
    <configuration>
        <plugins>
            <plugin>
                <groupId>com.h3xstream.findsecbugs</groupId>
                <artifactId>findsecbugs-plugin</artifactId>
                <version>1.12.0</version>
            </plugin>
        </plugins>
    </configuration>
</plugin>
```

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| MySQL 4.1 | 支持 `COM_STMT_PREPARE` 协议 |
| Connector/J 5.0.5+ | `useServerPrepStmts` 可用 |
| Connector/J 8.x | 默认 `useServerPrepStmts=false`（未变） |
| MyBatis 3.x | `#{}` / `${}` 语义稳定 |
| **MyBatis-Plus 3.5.3.2** | **修复 `orderBy` 列名注入** |

---

## 5. 对比与选型

### 5.1 三种参数绑定方式

| 方式 | 安全 | 性能 | 适用 |
|---|---|---|---|
| `Statement` 拼接 | ❌ | 差（每次解析） | **禁用** |
| `PreparedStatement` | ✅ | 好 | **默认** |
| `CallableStatement` | ✅ | 好 | 存储过程 |

### 5.2 客户端 vs 服务端预编译

| | 客户端预编译 | 服务端预编译 |
|---|---|---|
| 配置 | 默认 | `useServerPrepStmts=true` |
| SQL 解析 | 每次 | 一次 |
| 参数传输 | 字符串（转义后） | 二进制 |
| 宽字节注入 | ⚠️ 有风险 | ✅ 无 |
| 性能 | 中 | **高 10~20%** |
| 兼容性 | 好 | 需服务端支持 |
| 推荐 | 兼容性优先 | **性能优先** |

### 5.3 防御手段对比

| 手段 | 防注入 | 防越权 | 成本 |
|---|---|---|---|
| `PreparedStatement` | **★★★★★** | ❌ | 低 |
| 输入校验 | ★★★ | ★★ | 低 |
| 白名单 | ★★★★ | ★★★ | 低 |
| 权限最小化 | ★★ | ★★★★ | 低 |
| WAF | ★★★ | ★ | 中 |
| SQL 审计 | ★★（事后） | ★★ | 中 |

---

## 6. 常见坑

### 6.1 坑一：`${}` 用于参数值

```xml
<!-- 错误 -->
<select id="findByName">
    SELECT * FROM t_user WHERE name = '${name}'
</select>

<!-- 正确 -->
<select id="findByName">
    SELECT * FROM t_user WHERE name = #{name}
</select>
```

### 6.2 坑二：`ORDER BY ${}` 不校验

```xml
<!-- 错误：可注入 -->
ORDER BY ${sortField}

<!-- 正确：白名单 -->
ORDER BY ${@com.example.SqlSafeUtils@checkIdentifier(sortField)}
```

### 6.3 坑三：`IN (${ids})`

```xml
<!-- 错误 -->
WHERE id IN (${ids})

<!-- 正确 -->
WHERE id IN
<foreach collection="ids" item="id" open="(" separator="," close=")">#{id}</foreach>
```

### 6.4 坑四：`LIKE '%${keyword}%'`

**双重问题**：注入 + `%` 通配符导致全表扫。

**修复**：`CONCAT('%', #{keyword}, '%')` + 应用层转义 `%`/`_`。

### 6.5 坑五：以为 `MyBatis-Plus` 绝对安全

```java
// 危险 API
wrapper.apply("name = '" + name + "'");
wrapper.last("ORDER BY " + sort);
wrapper.orderByAsc(userInput);   // 老版本
```

### 6.6 坑六：`allowMultiQueries=true`

```
jdbc:mysql://...?allowMultiQueries=true
```

**风险**：一旦有注入点，攻击者可以**堆叠任意 SQL**（`; DROP TABLE ...`）。

**建议**：**除非明确需要（如批量 DDL 脚本），否则不要开**。

### 6.7 坑七：字符集不一致导致宽字节注入

```
DB: GBK
JDBC: characterEncoding=gbk
```

**修复**：全链路 `utf8mb4`。

### 6.8 坑八：动态表名不校验

```java
// 分表场景
String table = "t_order_" + (userId % 10);
// 如果 userId 来自用户输入且未校验类型 → 注入
```

**修复**：**userId 必须是数值类型**（`long`），取模后拼表名安全。或用白名单枚举。

### 6.9 坑九：二次注入

**从 DB 读出的数据也要当「不可信」处理**。所有拼接点都要 `#{}`。

### 6.10 坑十：日志打印 SQL 时拼接

```java
// 错误：日志里拼接用户输入
log.info("执行 SQL: SELECT * FROM t_user WHERE name = '" + name + "'");
```

**风险**：**日志注入**（CRLF 注入，伪造日志行）。虽然不直接导致 SQL 注入，但会污染日志、误导排查。

**修复**：

```java
log.info("执行 SQL: SELECT * FROM t_user WHERE name = ?", name);
```

### 6.11 坑十一：`PreparedStatement` 只 prepare 一次却重复 set

```java
// 正确：可以复用 PreparedStatement
PreparedStatement ps = conn.prepareStatement("INSERT INTO t VALUES (?, ?)");
for (Order o : orders) {
    ps.setLong(1, o.getId());
    ps.setString(2, o.getName());
    ps.executeUpdate();
}
```

**注意**：`ResultSet` 用完要关（或 `ps.clearParameters()`），否则参数残留。

### 6.12 坑十二：`PreparedStatement` 的参数个数不匹配

```java
String sql = "SELECT * FROM t WHERE a = ? AND b = ?";
ps.setLong(1, a);
// 忘记 setLong(2, b) → 抛 SQLException "No value specified for parameter 2"
```

**某些驱动**会把未设置的参数当 `NULL`——**静默错误，查不到数据**。

---

## 7. 自测

### 概念问

1. `PreparedStatement` 为什么能防 SQL 注入？（说清协议层原理）
2. 客户端预编译和服务端预编译的区别？

### 对比问

3. `#{}` 和 `${}` 的底层实现有什么区别？
4. `PreparedStatement` 能防所有注入吗？哪些场景防不住？

### 场景问

5. 「有个排序功能 `ORDER BY ${sortField}`，怎么改安全？」
6. 「分表场景 `SELECT * FROM t_order_${n}`，怎么保证安全？」

### 参考答案要点

1. SQL 在 `COM_STMT_PREPARE` 阶段就解析完成（语法树固定），`COM_STMT_EXECUTE` 只传参数**值**（二进制），参数不参与语法解析。所以无论参数内容是什么，都不会改变 SQL 结构。
2. 客户端预编译在驱动本地做参数替换（转义后拼成完整 SQL 发 `COM_QUERY`）；服务端预编译用 `COM_STMT_PREPARE` + `COM_STMT_EXECUTE`，参数二进制传输，SQL 只解析一次。
3. `#{}` → 生成 `ParameterMapping`，最终 `PreparedStatement.setXxx()`；`${}` → `TextSqlNode` 用 OGNL 求值后**字符串替换**。
4. 防不住**标识符拼接**（表名、列名、`ORDER BY`、`GROUP BY`）和**关键字拼接**。这些必须用**白名单校验**。
5. 枚举白名单：`OrderSort.of(sortField)` 返回固定列名，非法值抛异常。或用 OGNL 静态方法 `${@SqlSafeUtils@checkIdentifier(sortField)}`。
6. 分表序号必须是**数值**（从 `long userId % 10` 算出），不能是用户输入的字符串。如果必须拼接，用白名单：`Set.of("t_order_0", ..., "t_order_9").contains(table)`。

---

## 8. 延伸阅读

- 上一章：连接池原理与调优
- 下一章：MyBatis 架构与执行流程
- 《MySQL 协议文档》· `COM_STMT_PREPARE`
- OWASP「SQL Injection Prevention Cheat Sheet」
- MyBatis 官方文档「XML Mapper · Parameters」

---

**下一章** → [第 4 章 · MyBatis 架构与执行流程](04-MyBatis架构与执行流程.md)