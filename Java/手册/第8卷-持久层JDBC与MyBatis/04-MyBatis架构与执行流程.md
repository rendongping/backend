# 第 4 章 · MyBatis 架构与执行流程

> **一句话结论**：MyBatis 的分层是 **`SqlSession` → `Executor` → `StatementHandler` → `ParameterHandler` / `ResultSetHandler`**。
> 面试必问的执行链：**`MapperProxy`（JDK 动态代理）→ `SqlSession.selectOne` → `Executor.query` → `StatementHandler.prepare/parameterize` → JDBC**。
> 四大组件都是**可插拔的**（`Interceptor` 拦截），这是 MyBatis 分页插件、SQL 日志、多租户的实现基础。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. JDK 动态代理 | 第 9 卷（可先跳过，本章 2.2 有简版） |
| 2. `PreparedStatement` | 第 1、3 章 |

---

## 1. 它解决什么问题

### 1.1 原生 JDBC 的四大痛点

```java
// ① 样板代码：20 行只为查一个对象
Connection conn = null; PreparedStatement ps = null; ResultSet rs = null;
try { ... } finally { ... }

// ② 参数设置繁琐
ps.setLong(1, id); ps.setString(2, name); ...

// ③ 结果映射手写
User u = new User(); u.setId(rs.getLong("id")); ...

// ④ SQL 散落在 Java 代码里，难维护
String sql = "SELECT ...";
```

### 1.2 MyBatis 的定位

**半自动 ORM**：

| | 全自动（JPA/Hibernate） | **半自动（MyBatis）** |
|---|---|---|
| SQL | 框架生成 | **手写** |
| 映射 | 注解/约定 | **XML/注解显式配置** |
| 优化空间 | 小（难以干预） | **大（SQL 完全可控）** |
| 学习成本 | 高（JPA 规范复杂） | 中 |
| 适合 | 领域模型复杂、CRUD 多 | **复杂查询、遗留库、需要 SQL 调优** |

**核心价值**：**把 SQL 从 Java 代码里抽出来，同时保留对 SQL 的完全控制**。

---

## 2. 核心原理

### 2.1 整体架构分层

```
┌─────────────────────────────────────────────────┐
│  接口层                                          │
│  Mapper 接口（UserMapper）                       │
│    ↑ JDK 动态代理                                │
│  MapperProxy                                    │
└────────────────────┬────────────────────────────┘
                     ↓
┌─────────────────────────────────────────────────┐
│  API 层                                          │
│  SqlSession（DefaultSqlSession）                 │
│    - selectOne / selectList / insert / update    │
└────────────────────┬────────────────────────────┘
                     ↓
┌─────────────────────────────────────────────────┐
│  核心处理层                                       │
│  Executor（SimpleExecutor / ReuseExecutor /      │
│            BatchExecutor）                       │
│    ↑ 被 CachingExecutor 装饰（二级缓存）           │
│    ↓                                             │
│  StatementHandler（PreparedStatementHandler）    │
│    ├─ ParameterHandler（设置参数）                │
│    └─ ResultSetHandler（映射结果）                │
└────────────────────┬────────────────────────────┘
                     ↓
┌─────────────────────────────────────────────────┐
│  基础支撑层                                       │
│  TypeHandler（类型转换）                          │
│  DataSource / Transaction                        │
│  Configuration / MappedStatement（配置）          │
└─────────────────────────────────────────────────┘
```

### 2.2 `MapperProxy`：接口为什么能直接调用

```java
public interface UserMapper {
    User selectById(Long id);
}

// 没有实现类，为什么能调用？
UserMapper mapper = sqlSession.getMapper(UserMapper.class);
User user = mapper.selectById(1L);
```

**答案：JDK 动态代理**。

```java
// 简化版 MapperProxy
public class MapperProxy<T> implements InvocationHandler {
    private final SqlSession sqlSession;
    private final Class<T> mapperInterface;

    @Override
    public Object invoke(Object proxy, Method method, Object[] args) throws Throwable {
        // ① Object 的方法直接调用
        if (Object.class.equals(method.getDeclaringClass())) {
            return method.invoke(this, args);
        }
        // ② default 方法走 MethodHandle
        if (method.isDefault()) {
            return invokeDefaultMethod(proxy, method, args);
        }
        // ③ 其他 → 执行 SQL
        MapperMethod mapperMethod = cachedMapperMethod(method);
        return mapperMethod.execute(sqlSession, args);
    }
}
```

**`MapperMethod.execute`**：

```java
public Object execute(SqlSession sqlSession, Object[] args) {
    Object result;
    switch (command.getType()) {
        case INSERT: {
            Object param = method.convertArgsToSqlCommandParam(args);
            result = rowCountResult(sqlSession.insert(command.getName(), param));
            break;
        }
        case UPDATE: { /* 类似 */ }
        case DELETE: { /* 类似 */ }
        case SELECT:
            if (method.returnsVoid() && method.hasResultHandler()) {
                executeWithResultHandler(sqlSession, args);
                result = null;
            } else if (method.returnsMany()) {
                result = executeForMany(sqlSession, args);
            } else if (method.returnsMap()) {
                result = executeForMap(sqlSession, args);
            } else if (method.returnsCursor()) {
                result = executeForCursor(sqlSession, args);
            } else {
                Object param = method.convertArgsToSqlCommandParam(args);
                result = sqlSession.selectOne(command.getName(), param);
                // ... Optional 处理
            }
            break;
    }
    return result;
}
```

**关键**：**`command.getName()` 是「全限定方法名」**（`com.example.UserMapper.selectById`），用它去 `Configuration` 里找 `MappedStatement`。

### 2.3 `MappedStatement`：一条 SQL 的全部信息

```java
public final class MappedStatement {
    private String id;                    // 全限定名 com.example.UserMapper.selectById
    private SqlCommandType sqlCommandType; // SELECT / INSERT / UPDATE / DELETE
    private SqlSource sqlSource;          // SQL 来源（动态 SQL 解析结果）
    private ResultMap resultMap;          // 结果映射
    private List<ResultMap> resultMaps;
    private Integer fetchSize;            // 流式查询
    private Integer timeout;              // 超时
    private StatementType statementType;  // STATEMENT / PREPARED / CALLABLE
    private ResultSetType resultSetType;  // FORWARD_ONLY / SCROLL_INSENSITIVE
    private Cache cache;                  // 二级缓存
    private boolean useCache = true;
    private boolean flushCache;
    // ...
}
```

**`MappedStatement` 是 MyBatis 的「元数据中心」**——XML/注解在启动时被解析成 `MappedStatement`，**运行时只读**。

### 2.4 `SqlSource`：动态 SQL 的解析结果

```java
public interface SqlSource {
    BoundSql getBoundSql(Object parameterObject);
}
```

**实现类**：

| 实现 | 说明 |
|---|---|
| `DynamicSqlSource` | 含 `${}`、`<if>`、`<foreach>` 等动态标签 |
| `RawSqlSource` | 静态 SQL（无动态标签），启动时已解析完 |
| `StaticSqlSource` | 最终 SQL（`?` 占位符已确定） |

**`BoundSql`**：

```java
public class BoundSql {
    private final String sql;                          // "SELECT * FROM t_user WHERE id = ?"
    private final List<ParameterMapping> parameterMappings;  // 参数映射
    private final Object parameterObject;              // 参数对象
    private final Map<String, Object> additionalParameters;  // <foreach> 的 _parameter 等
}
```

**`DynamicSqlSource.getBoundSql` 的流程**：

```java
public BoundSql getBoundSql(Object parameterObject) {
    // ① 用 OGNL 求值，把 <if>/<foreach> 展开
    DynamicContext context = new DynamicContext(configuration, parameterObject);
    rootSqlNode.apply(context);   // 遍历 SqlNode 树，拼接 SQL

    // ② 解析 #{} 占位符
    SqlSourceBuilder sqlSourceParser = new SqlSourceBuilder(configuration);
    SqlSource sqlSource = sqlSourceParser.parse(context.getSql(), parameterType, context.getBindings());

    // ③ 生成 BoundSql
    BoundSql boundSql = sqlSource.getBoundSql(parameterObject);
    context.getBindings().forEach(boundSql::setAdditionalParameter);
    return boundSql;
}
```

**关键**：**动态 SQL 在每次执行时都要重新解析**（性能开销）。**静态 SQL 在启动时解析一次**。

**优化**：**能用静态 SQL 就别用动态标签**（或者用 `<where>`/`<if>` 但参数少）。

### 2.5 `Executor` 的三种实现

| 实现 | 说明 | 复用 `Statement` |
|---|---|---|
| **`SimpleExecutor`**（默认） | 每次执行都新建 `Statement`，用完关闭 | ❌ |
| **`ReuseExecutor`** | 缓存 `Statement`（按 SQL 字符串为 key） | ✅ |
| **`BatchExecutor`** | 批量执行 `addBatch`/`executeBatch` | ✅（批量） |

**设置方式**：

```java
SqlSession session = sqlSessionFactory.openSession(ExecutorType.BATCH);
```

```yaml
mybatis:
  executor-type: batch
```

**三种执行器对比**：

```java
// SimpleExecutor：每次 prepare 新 Statement
public int doUpdate(MappedStatement ms, Object parameter) {
    Statement stmt = null;
    try {
        Configuration configuration = ms.getConfiguration();
        StatementHandler handler = configuration.newStatementHandler(this, ms, parameter, RowBounds.DEFAULT, null, null);
        stmt = prepareStatement(handler, ms.getStatementLog());
        return handler.update(stmt);
    } finally {
        closeStatement(stmt);
    }
}

// ReuseExecutor：缓存 Statement
public int doUpdate(MappedStatement ms, Object parameter) {
    Configuration configuration = ms.getConfiguration();
    StatementHandler handler = configuration.newStatementHandler(this, ms, parameter, RowBounds.DEFAULT, null, null);
    Statement stmt = prepareStatement(handler, ms.getStatementLog());
    return handler.update(stmt);
    // 不关闭，存在 statementMap 中
}

// BatchExecutor：累积 batch
public int doUpdate(MappedStatement ms, Object parameter) {
    // ...
    statementHandler.getBoundSql().getSql();   // 检查 SQL 是否变化
    statementHandler.parameterize(stmt);
    batchResult.addBatch(stmt.addBatch());
    return BATCH_UPDATE_RETURN_VALUE;   // 返回 SENTINEL（-2147482646）
}
```

**`BatchExecutor` 的坑**：

```java
// 批量插入时返回值是 -2147482646（BATCH_UPDATE_RETURN_VALUE）
int rows = mapper.insertBatch(list);
// rows == -2147482646，不是真实影响行数！

// 真实行数在 flushStatements 后
List<BatchResult> results = sqlSession.flushStatements();
```

### 2.6 `CachingExecutor`：二级缓存的装饰器

```java
public class CachingExecutor implements Executor {
    private final Executor delegate;      // 被装饰的 Executor
    private final TransactionalCacheManager tcm;

    @Override
    public <E> List<E> query(MappedStatement ms, Object parameterObject, RowBounds rowBounds, ResultHandler resultHandler) {
        BoundSql boundSql = ms.getBoundSql(parameterObject);
        CacheKey key = createCacheKey(ms, parameterObject, rowBounds, boundSql);

        // ① 查二级缓存
        Cache cache = ms.getCache();
        if (cache != null) {
            flushCacheIfRequired(ms);
            if (ms.isUseCache() && resultHandler == null) {
                List<E> list = (List<E>) tcm.getObject(cache, key);
                if (list == null) {
                    // ② 缓存未命中 → 查数据库
                    list = delegate.query(ms, parameterObject, rowBounds, resultHandler);
                    // ③ 写入缓存
                    tcm.putObject(cache, key, list);
                }
                return list;
            }
        }
        return delegate.query(ms, parameterObject, rowBounds, resultHandler);
    }
}
```

**装饰器链**：

```
CachingExecutor(二级缓存)
  └─ BaseExecutor（一级缓存 + 事务管理）
       └─ SimpleExecutor / ReuseExecutor / BatchExecutor
```

### 2.7 `StatementHandler`

```java
public interface StatementHandler {
    Statement prepare(Connection connection, Integer transactionTimeout);
    void parameterize(Statement statement);
    void batch(Statement statement);
    int update(Statement statement);
    <E> List<E> query(Statement statement, ResultHandler resultHandler);
    <E> Cursor<E> queryCursor(Statement statement);
    BoundSql getBoundSql();
    ParameterHandler getParameterHandler();
}
```

**`PreparedStatementHandler` 的核心**：

```java
public class PreparedStatementHandler extends BaseStatementHandler {
    @Override
    public Statement prepare(Connection connection, Integer transactionTimeout) {
        // ① 创建 PreparedStatement
        Statement statement = instantiateStatement(connection);
        // ② 设置超时、fetchSize
        setStatementTimeout(statement, transactionTimeout);
        setFetchSize(statement);
        return statement;
    }

    protected Statement instantiateStatement(Connection connection) throws SQLException {
        String sql = boundSql.getSql();
        if (mappedStatement.getKeyGenerator() instanceof Jdbc3KeyGenerator) {
            // 需要返回主键
            String[] keyColumnNames = mappedStatement.getKeyColumns();
            if (keyColumnNames == null) {
                return connection.prepareStatement(sql, PreparedStatement.RETURN_GENERATED_KEYS);
            } else {
                return connection.prepareStatement(sql, keyColumnNames);
            }
        } else if (mappedStatement.getResultSetType() == ResultSetType.DEFAULT) {
            return connection.prepareStatement(sql);
        } else {
            return connection.prepareStatement(sql, mappedStatement.getResultSetType().getValue(),
                    ResultSet.CONCUR_READ_ONLY);
        }
    }
}
```

**`StatementType` 的三种值**：

| 值 | Handler | 用途 |
|---|---|---|
| `STATEMENT` | `SimpleStatementHandler` | 静态 SQL（危险） |
| **`PREPARED`**（默认） | **`PreparedStatementHandler`** | **预编译** |
| `CALLABLE` | `CallableStatementHandler` | 存储过程 |

### 2.8 `ParameterHandler`

```java
public class DefaultParameterHandler implements ParameterHandler {
    @Override
    public void setParameters(PreparedStatement ps) {
        List<ParameterMapping> parameterMappings = boundSql.getParameterMappings();
        for (int i = 0; i < parameterMappings.size(); i++) {
            ParameterMapping pm = parameterMappings.get(i);
            String propertyName = pm.getProperty();
            Object value;

            if (boundSql.hasAdditionalParameter(propertyName)) {
                // <foreach> 产生的 _parameter_0 等
                value = boundSql.getAdditionalParameter(propertyName);
            } else if (parameterObject == null) {
                value = null;
            } else if (typeHandlerRegistry.hasTypeHandler(parameterObject.getClass())) {
                // 简单类型（Long、String）
                value = parameterObject;
            } else {
                // 复杂对象，用 MetaObject 取值
                MetaObject metaObject = configuration.newMetaObject(parameterObject);
                value = metaObject.getValue(propertyName);
            }

            // ① 用 TypeHandler 设置参数
            TypeHandler typeHandler = pm.getTypeHandler();
            JdbcType jdbcType = pm.getJdbcType();
            if (value == null && jdbcType == null) {
                jdbcType = configuration.getJdbcTypeForNull();
            }
            typeHandler.setParameter(ps, i + 1, value, jdbcType);
        }
    }
}
```

**`TypeHandler` 是 MyBatis 的类型转换核心**：

```java
public interface TypeHandler<T> {
    void setParameter(PreparedStatement ps, int i, T parameter, JdbcType jdbcType) throws SQLException;
    T getResult(ResultSet rs, String columnName) throws SQLException;
    T getResult(ResultSet rs, int columnIndex) throws SQLException;
    T getResult(CallableStatement cs, int columnIndex) throws SQLException;
}
```

**内置 `TypeHandler`**（约 40 个）：

| Java 类型 | TypeHandler |
|---|---|
| `String` | `StringTypeHandler` |
| `Long` | `LongTypeHandler` |
| `BigDecimal` | `BigDecimalTypeHandler` |
| `LocalDateTime` | `LocalDateTimeTypeHandler` |
| `Instant` | `InstantTypeHandler` |
| `Enum` | `EnumTypeHandler` / `EnumOrdinalTypeHandler` |

**自定义 `TypeHandler`**：

```java
@MappedTypes(OrderStatus.class)
@MappedJdbcTypes(JdbcType.TINYINT)
public class OrderStatusTypeHandler extends BaseTypeHandler<OrderStatus> {
    @Override
    public void setNonNullParameter(PreparedStatement ps, int i, OrderStatus parameter, JdbcType jdbcType) throws SQLException {
        ps.setInt(i, parameter.getCode());
    }

    @Override
    public OrderStatus getNullableResult(ResultSet rs, String columnName) throws SQLException {
        int code = rs.getInt(columnName);
        return rs.wasNull() ? null : OrderStatus.of(code);
    }
    // ... 其他两个方法
}
```

**注册**：

```yaml
mybatis:
  type-handlers-package: com.example.handler
```

### 2.9 `ResultSetHandler`

```java
public class DefaultResultSetHandler implements ResultSetHandler {
    @Override
    public List<Object> handleResultSets(Statement stmt) throws SQLException {
        final List<Object> multipleResults = new ArrayList<>();
        int resultSetCount = 0;
        ResultSetWrapper rsw = getFirstResultSet(stmt);

        List<ResultMap> resultMaps = mappedStatement.getResultMaps();
        while (rsw != null && resultSetCount < resultMaps.size()) {
            ResultMap resultMap = resultMaps.get(resultSetCount);
            // ① 处理单个结果集
            handleResultSet(rsw, resultMap, multipleResults, null);
            rsw = getNextResultSet(stmt);
            resultSetCount++;
        }
        return collapseSingleResultList(multipleResults);
    }
}
```

**映射流程**：

```
① 创建结果对象（Constructor / ObjectFactory）
② 自动映射（列名 → 属性名）
③ 手动映射（ResultMap 中的 <result>）
④ 嵌套映射（<association> / <collection>）
⑤ 延迟加载（ProxyFactory 生成代理）
```

**自动映射的规则**：

```sql
SELECT id, user_name, created_at FROM t_user
```

```java
public class User {
    private Long id;
    private String userName;      // 下划线 → 驼峰
    private LocalDateTime createdAt;
}
```

**开启驼峰映射**：

```yaml
mybatis:
  configuration:
    map-underscore-to-camel-case: true   # 默认 false！
```

**这是最高频的配置错误**——不开启时 `user_name` 映射不到 `userName`。

### 2.10 `SqlSessionFactoryBuilder` → `SqlSessionFactory` → `SqlSession`

```java
// ① 构建（一次性，全局单例）
String resource = "mybatis-config.xml";
InputStream inputStream = Resources.getResourceAsStream(resource);
SqlSessionFactory factory = new SqlSessionFactoryBuilder().build(inputStream);

// ② 打开 Session（每次请求一个，线程不安全）
try (SqlSession session = factory.openSession()) {
    UserMapper mapper = session.getMapper(UserMapper.class);
    User user = mapper.selectById(1L);
    session.commit();   // 或 rollback
}
```

**生命周期**：

| 对象 | 生命周期 | 线程安全 |
|---|---|---|
| `SqlSessionFactoryBuilder` | 方法级（用完即弃） | — |
| **`SqlSessionFactory`** | **应用级（单例）** | ✅ |
| **`SqlSession`** | **请求级（方法级）** | ❌ **非线程安全** |
| `Mapper` 实例 | 绑定到 `SqlSession` | ❌ |

**`SqlSession` 非线程安全的根源**：它内部持有 `Executor`，`Executor` 持有一级缓存（`PerpetualCache`，内部是 `HashMap`）。

### 2.11 Spring 整合后的对象关系

```
SqlSessionFactoryBean
  ↓ 构建
SqlSessionFactory（单例）
  ↓
SqlSessionTemplate（单例，线程安全）
  ↓ 内部用 ThreadLocal 绑定 SqlSession
SqlSessionInterceptor（动态代理）
  ↓
SqlSession（每线程一个，绑定到 Spring 事务）
  ↓
Executor
```

**`SqlSessionTemplate` 的关键代码**：

```java
public class SqlSessionTemplate implements SqlSession {
    private final SqlSessionFactory sqlSessionFactory;
    private final ExecutorType executorType;
    private final SqlSessionInterceptor sqlSessionInterceptor;

    @Override
    public <T> T selectOne(String statement, Object parameter) {
        return sqlSessionInterceptor.invoke(...);   // 代理
    }

    private class SqlSessionInterceptor implements InvocationHandler {
        @Override
        public Object invoke(Object proxy, Method method, Object[] args) throws Throwable {
            // ① 从 Spring 事务中获取或新建 SqlSession
            SqlSession sqlSession = getSqlSession(
                    SqlSessionTemplate.this.sqlSessionFactory,
                    SqlSessionTemplate.this.executorType,
                    SqlSessionTemplate.this.exceptionTranslator);
            try {
                Object result = method.invoke(sqlSession, args);
                // ② 如果没有 Spring 事务，立即提交
                if (!isSqlSessionTransactional(sqlSession, SqlSessionTemplate.this.sqlSessionFactory)) {
                    sqlSession.commit(true);
                }
                return result;
            } catch (Throwable t) {
                // ③ 异常时回滚
                if (!isSqlSessionTransactional(sqlSession, SqlSessionTemplate.this.sqlSessionFactory)) {
                    sqlSession.rollback(true);
                }
                throw ...
            }
        }
    }
}
```

**关键点**：**`SqlSession` 的生命周期由 Spring 事务管理**。

- 有 `@Transactional`：整个事务共用一个 `SqlSession`（同一连接，一级缓存生效）
- 无 `@Transactional`：每次 mapper 调用一个 `SqlSession`（用完即关，一级缓存无效）

---

## 3. 正确用法

### 3.1 最小可运行配置

**`application.yml`**：

```yaml
mybatis:
  mapper-locations: classpath:mapper/*.xml
  type-aliases-package: com.example.entity
  configuration:
    map-underscore-to-camel-case: true
    default-fetch-size: 100
    default-statement-timeout: 30
    log-impl: org.apache.ibatis.logging.stdout.StdOutImpl   # 开发环境打印 SQL
```

**Mapper 接口**：

```java
@Mapper
public interface UserMapper {
    User selectById(@Param("id") Long id);
    List<User> selectByStatus(@Param("status") Integer status);
    int insert(User user);
}
```

**XML**：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE mapper PUBLIC "-//mybatis.org//DTD Mapper 3.0//EN"
        "http://mybatis.org/dtd/mybatis-3-mapper.dtd">
<mapper namespace="com.example.mapper.UserMapper">

    <resultMap id="BaseResultMap" type="com.example.entity.User">
        <id column="id" property="id"/>
        <result column="user_name" property="userName"/>
        <result column="created_at" property="createdAt"/>
    </resultMap>

    <sql id="Base_Column_List">
        id, user_name, created_at
    </sql>

    <select id="selectById" resultMap="BaseResultMap">
        SELECT <include refid="Base_Column_List"/>
        FROM t_user WHERE id = #{id}
    </select>

    <select id="selectByStatus" resultMap="BaseResultMap">
        SELECT <include refid="Base_Column_List"/>
        FROM t_user WHERE status = #{status}
    </select>

    <insert id="insert" useGeneratedKeys="true" keyProperty="id">
        INSERT INTO t_user (user_name, created_at)
        VALUES (#{userName}, #{createdAt})
    </insert>
</mapper>
```

### 3.2 打印 SQL 日志

**方案 1：MyBatis 内置（简单）**

```yaml
mybatis:
  configuration:
    log-impl: org.apache.ibatis.logging.stdout.StdOutImpl
```

**缺点**：不经过日志框架，无法格式化、无法输出到文件。

**方案 2：SLF4J（推荐）**

```yaml
mybatis:
  configuration:
    log-impl: org.apache.ibatis.logging.slf4j.Slf4jImpl
```

```yaml
logging:
  level:
    com.example.mapper: debug
```

**方案 3：`p6spy`（最完整，能看到真实 SQL 和耗时）**

```xml
<dependency>
    <groupId>p6spy</groupId>
    <artifactId>p6spy</artifactId>
    <version>3.9.1</version>
</dependency>
```

```yaml
spring:
  datasource:
    driver-class-name: com.p6spy.engine.spy.P6SpyDriver
    url: jdbc:p6spy:mysql://localhost:3306/db
```

**输出**：

```
2024-01-15 10:00:00 | took 12ms | statement | connection 3|
SELECT * FROM t_user WHERE id = 1
```

**价值**：**能看到「实际执行的 SQL」和「真实耗时」**，MyBatis 的日志只有 SQL 模板和参数。

### 3.3 `useGeneratedKeys` 获取自增主键

```xml
<insert id="insert" useGeneratedKeys="true" keyProperty="id" keyColumn="id">
    INSERT INTO t_user (user_name) VALUES (#{userName})
</insert>
```

```java
User user = new User();
user.setUserName("张三");
userMapper.insert(user);
System.out.println(user.getId());   // 已回填
```

**批量插入时的坑**：

```xml
<insert id="batchInsert" useGeneratedKeys="true" keyProperty="id">
    INSERT INTO t_user (user_name) VALUES
    <foreach collection="list" item="u" separator=",">
        (#{u.userName})
    </foreach>
</insert>
```

**MySQL 支持批量回填**（`keyProperty="id"` 会回填到每个元素），**Oracle 不支持**。

### 3.4 分页的两种方式

**方式 1：逻辑分页（`RowBounds`，不推荐）**

```java
List<User> users = mapper.selectAll(new RowBounds(0, 10));
// 底层：查出所有数据，再在内存中截取 → 数据量大时 OOM
```

**方式 2：物理分页（推荐）**

```java
// 手写 LIMIT
@Select("SELECT * FROM t_user LIMIT #{offset}, #{size}")
List<User> page(@Param("offset") int offset, @Param("size") int size);

// 或用 PageHelper
PageHelper.startPage(1, 10);
List<User> users = mapper.selectAll();
PageInfo<User> info = new PageInfo<>(users);
```

**`RowBounds` 的坑**：**它是内存分页**，`SELECT` 会查出全表。**永远不要用**。

### 3.5 `@Mapper` vs `@MapperScan`

```java
// 方式 1：每个接口加 @Mapper
@Mapper
public interface UserMapper { }

// 方式 2：启动类统一扫描（推荐）
@SpringBootApplication
@MapperScan("com.example.mapper")
public class Application { }
```

**`@MapperScan` 的坑**：**路径写错时启动不报错，运行时才报 `NoSuchBeanDefinitionException`**。

### 3.6 多参数的处理

```java
// 方式 1：@Param（推荐）
User selectByNameAndStatus(@Param("name") String name, @Param("status") Integer status);

// XML
// WHERE user_name = #{name} AND status = #{status}

// 方式 2：不写 @Param（用 arg0/param1）
User select(String name, Integer status);
// XML: WHERE user_name = #{arg0} AND status = #{arg1}
//      或 #{param1} / #{param2}
```

**注意**：**JDK 8+ 编译时加 `-parameters` 可以用参数名**（Spring Boot 默认开启），但**建议显式 `@Param`**（清晰、不依赖编译参数）。

### 3.7 返回类型

```java
// ① 单个对象（无结果返回 null）
User selectById(Long id);

// ② 列表（无结果返回空列表，不是 null）
List<User> selectAll();

// ③ Map（key 是列名）
Map<String, Object> selectAsMap(Long id);

// ④ Map 列表
List<Map<String, Object>> selectAsMapList();

// ⑤ 单个值
Long countAll();
String selectNameById(Long id);

// ⑥ Optional（需要 MyBatis 3.5+）
Optional<User> selectOptional(Long id);

// ⑦ Cursor（流式）
Cursor<User> selectCursor();
```

**注意**：`selectOne` 返回多条会抛 `TooManyResultsException`。

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| MyBatis 3.0 | 注解支持 |
| MyBatis 3.2 | `@SelectProvider` 等 Provider |
| MyBatis 3.4 | `Optional` 支持；`Cursor` 改进 |
| **MyBatis 3.5** | **`@Mapper` 简化**；`MapperMethod` 优化；`LocalDateTime` 支持 |
| MyBatis 3.5.6 | `useActualParamName` 默认 `true` |
| MyBatis 3.5.10 | 性能优化 |
| MyBatis-Spring 2.x | Spring 5+ |
| **MyBatis-Spring 3.x** | **Spring 6 / Boot 3 / JDK 17** |

**升级坑**：`mybatis-spring` 2.x → 3.x 需要 **Spring 6 + JDK 17**，包名未变但**依赖版本要求高**。

---

## 5. 对比与选型

### 5.1 三种 `Executor` 对比

| | `SimpleExecutor` | `ReuseExecutor` | `BatchExecutor` |
|---|---|---|---|
| `Statement` 复用 | ❌ | ✅（同 SQL） | ✅ |
| 批量 | ❌ | ❌ | ✅ |
| 返回影响行数 | ✅ | ✅ | ❌（返回 `-2147482646`） |
| 适用 | **默认、通用** | 同 SQL 高频执行 | **批量写** |

**注意**：`ReuseExecutor` 在**连接池 + 分库分表**场景下**可能有问题**（`Statement` 绑定到特定连接，跨连接复用会出错）。**生产慎用**。

### 5.2 MyBatis vs JPA

| | MyBatis | JPA/Hibernate |
|---|---|---|
| SQL 控制 | **完全** | 框架生成 |
| 学习曲线 | 中（要会 SQL） | 高（要懂 JPA 规范和 Hibernate 机制） |
| 复杂查询 | **强** | 弱（要写原生 SQL） |
| 数据库移植 | 差（SQL 方言） | **好**（方言自动适配） |
| 缓存 | 简单（一/二级） | **强大**（一/二级/查询缓存） |
| 动态 SQL | **强**（XML 标签） | 中（Criteria API） |
| 国内使用 | **主流** | 少（部分互联网公司） |

### 5.3 `StatementType` 对比

| | `STATEMENT` | `PREPARED` | `CALLABLE` |
|---|---|---|---|
| SQL 注入 | ❌ 危险 | ✅ 安全 | ✅ 安全 |
| 性能 | 差（每次解析） | 好 | 好 |
| 用途 | 极少 | **默认** | 存储过程 |

---

## 6. 常见坑

### 6.1 坑一：`map-underscore-to-camel-case` 没开

```java
// 数据库列：user_name
// Java 属性：userName
// 不开驼峰映射 → userName 为 null
```

**修复**：

```yaml
mybatis:
  configuration:
    map-underscore-to-camel-case: true
```

**注意**：**MyBatis-Plus 默认开启**，**原生 MyBatis 默认关闭**。

### 6.2 坑二：`SqlSession` 手动开启忘记关闭

```java
// 错误：连接泄漏
SqlSession session = sqlSessionFactory.openSession();
User user = session.selectOne("selectById", 1L);
// 没有 close
```

**修复**：`try-with-resources`，或**用 Spring 管理**（`SqlSessionTemplate`）。

### 6.3 坑三：`SqlSession` 跨线程使用

```java
// 错误：SqlSession 非线程安全
private SqlSession session;

@Async
public void doAsync() {
    session.selectOne(...);   // 并发问题
}
```

### 6.4 坑四：`RowBounds` 当物理分页

```java
// 错误：内存分页，全表扫描
mapper.selectAll(new RowBounds(10000, 10));
```

**修复**：`LIMIT` 或 PageHelper。

### 6.5 坑五：`BatchExecutor` 的返回值

```java
// 错误：以为返回真实行数
int rows = mapper.batchInsert(list);
// rows == -2147482646

// 正确：flushStatements 后取
List<BatchResult> results = sqlSession.flushStatements();
int total = results.stream().mapToInt(r -> Arrays.stream(r.getUpdateCounts()).sum()).sum();
```

### 6.6 坑六：`#{}` 里写表达式

```xml
<!-- 错误：不支持运算 -->
WHERE id = #{id + 1}

<!-- 正确：在 Java 层算好 -->
WHERE id = #{nextId}
```

**注意**：`#{}` 里**只能写属性名**，不能写 OGNL 表达式（`${}` 可以）。

### 6.7 坑七：`resultType` 和 `resultMap` 混用

```xml
<!-- 错误：同时写，resultMap 优先，resultType 被忽略 -->
<select id="selectById" resultType="User" resultMap="BaseResultMap">
```

### 6.8 坑八：`namespace` 写错

```xml
<!-- 错误：namespace 与接口全限定名不一致 -->
<mapper namespace="com.example.UserMapper">   <!-- 少了 .mapper -->
```

**报错**：`Invalid bound statement (not found)`。

**排查**：

1. `namespace` 是否与接口全限定名一致
2. `id` 是否与接口方法名一致
3. XML 是否在 `mapper-locations` 路径下
4. jar 包里的 XML 是否被过滤（Maven `resources` 配置）

### 6.9 坑九：Maven 打包时 XML 丢失

```xml
<!-- pom.xml 必须配置 -->
<build>
    <resources>
        <resource>
            <directory>src/main/java</directory>
            <includes>
                <include>**/*.xml</include>
            </includes>
        </resource>
        <resource>
            <directory>src/main/resources</directory>
            <includes>
                <include>**/*</include>
            </includes>
        </resource>
    </resources>
</build>
```

**现象**：本地能跑，打成 jar 后报 `Invalid bound statement`。

### 6.10 坑十：`<if>` 判断空字符串

```xml
<!-- 错误：传 "" 时判断不生效 -->
<if test="name != null">
    AND user_name = #{name}
</if>

<!-- 正确 -->
<if test="name != null and name != ''">
    AND user_name = #{name}
</if>
```

**注意**：`test="name != null"` 中 `name` 是 `String` 时，`''` 不等于 `null`。

### 6.11 坑十一：`<if test="status == 1">` 类型问题

```xml
<!-- 错误：status 是 Integer 时，OGNL 把 1 当 char -->
<if test="status == 1">

<!-- 正确 -->
<if test="status != null and status == 1">   <!-- 或用 '1'.toString() -->
```

**OGNL 的坑**：`status == 1` 中，如果 `status` 是 `Integer`，OGNL 可能把 `1` 解析成 `Character`。**推荐用 `status == 1` 前先判 `null`**，或用 `<if test='status == "1"'>` 转字符串比较。

### 6.12 坑十二：`<foreach>` 的 `collection` 名字

```java
// 单参数 List
List<User> findByIds(List<Long> ids);
```

```xml
<!-- 错误：collection="ids" 找不到 -->
<foreach collection="ids" item="id">#{id}</foreach>

<!-- 正确：单参数 List 默认叫 list / collection -->
<foreach collection="list" item="id">#{id}</foreach>
```

**修复**：加 `@Param("ids")` 后就能用 `collection="ids"`。

### 6.13 坑十三：`selectOne` 返回多条

```java
// 错误：数据库有多条匹配 → TooManyResultsException
User user = mapper.selectByName("张");
```

**修复**：用 `selectList` 或加 `LIMIT 1`。

### 6.14 坑十四：`LocalDateTime` 映射失败

**MyBatis 3.4.5+ 才内置 `LocalDateTimeTypeHandler`**。老版本需要自己写或升级。

### 6.15 坑十五：`@MapperScan` 扫描到非 Mapper 接口

```java
@MapperScan("com.example")   // 扫描了所有接口
```

**后果**：非 Mapper 接口也被代理，运行时出错。

**修复**：精确到 mapper 包。

---

## 7. 自测

### 概念问

1. MyBatis 的四大核心组件是什么？各自的职责？
2. `Mapper` 接口没有实现类，为什么能调用？

### 对比问

3. `SimpleExecutor`、`ReuseExecutor`、`BatchExecutor` 的区别？
4. `DynamicSqlSource` 和 `RawSqlSource` 的区别？

### 场景问

5. 「报 `Invalid bound statement (not found)`」——怎么排查？
6. 「批量插入 1 万条，怎么最快？」

### 参考答案要点

1. `Executor`（执行器，调度）、`StatementHandler`（创建/执行 Statement）、`ParameterHandler`（设置参数）、`ResultSetHandler`（映射结果）。
2. JDK 动态代理。`MapperProxy` 实现 `InvocationHandler`，`invoke` 时根据方法名拼出 `MappedStatement` 的 id，调 `SqlSession.selectOne`。
3. `SimpleExecutor` 每次新建 Statement；`ReuseExecutor` 按 SQL 缓存 Statement；`BatchExecutor` 累积 `addBatch`，`flushStatements` 时批量提交（返回值是 `-2147482646`）。
4. `DynamicSqlSource` 含动态标签（`<if>`/`<foreach>`/`${}`），每次执行都要重新解析；`RawSqlSource` 是静态 SQL，启动时解析一次。
5. ① `namespace` 与接口全限定名是否一致；② 方法名与 `id` 是否一致；③ XML 是否在 `mapper-locations` 下；④ Maven 打包是否包含 XML；⑤ `@MapperScan` 路径是否正确。
6. `ExecutorType.BATCH` + `rewriteBatchedStatements=true` + 每 500~1000 条 `flushStatements()`。或用 `<foreach>` 拼多值 `INSERT`（注意 `max_allowed_packet`）。

---

## 8. 延伸阅读

- 上一章：`PreparedStatement` 与 SQL 注入
- 下一章：一级缓存与二级缓存
- MyBatis 官方文档「Configuration」「Mapper XML Files」
- 《MyBatis 从入门到精通》（刘增辉）
- MyBatis 源码：`org.apache.ibatis.session.defaults.DefaultSqlSession`

---

**下一章** → [第 5 章 · 一级缓存与二级缓存](05-一级缓存与二级缓存.md)