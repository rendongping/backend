# 第 7 章 · MyBatis-Plus 实战

> **一句话结论**：MyBatis-Plus（MP）不是「另一个 ORM」，而是**在 MyBatis 之上加了三样东西**：
> ① **通用 CRUD**（`BaseMapper`，免写 SQL）；② **条件构造器**（`Wrapper`，类型安全的动态 SQL）；③ **插件体系**（分页、乐观锁、逻辑删除、防全表更新）。
> **它不改变 MyBatis 的执行模型**——所有 SQL 最终仍然是 MyBatis 的 `MappedStatement`。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. MyBatis 的 `MappedStatement` 与 `SqlSession` | 第 4 章 |
| 2. 动态 SQL 的 `SqlNode` 树 | 第 6 章 2.1 |

---

## 1. 它解决什么问题

### 1.1 原生 MyBatis 的重复劳动

```xml
<!-- 每个实体都要写这 8 个方法 -->
<select id="selectById">...</select>
<select id="selectList">...</select>
<select id="selectCount">...</select>
<insert id="insert">...</insert>
<update id="updateById">...</update>
<delete id="deleteById">...</delete>
<!-- ... -->
```

**100 张表 → 800 个 XML 片段**，其中 90% 是机械重复。

### 1.2 MP 的三层能力

```
┌─────────────────────────────────────────┐
│ ③ 插件层                                 │
│   分页 / 乐观锁 / 逻辑删除 / 防全表更新    │
├─────────────────────────────────────────┤
│ ② 条件构造器 Wrapper                      │
│   LambdaQueryWrapper（类型安全）           │
├─────────────────────────────────────────┤
│ ① 通用 CRUD BaseMapper                    │
│   insert / selectById / updateById ...   │
└─────────────────────────────────────────┘
         ↓ 全部落到
      MyBatis（MappedStatement）
```

### 1.3 MP 不适合什么

| 场景 | 是否适合 MP |
|---|---|
| 单表 CRUD | ✅ **最适合** |
| 简单多表 JOIN | ⚠️ 需手写 SQL |
| 复杂报表、多表聚合 | ❌ **用原生 XML** |
| 分库分表 | ⚠️ 需配 `ShardingSphere` |
| 需要极致 SQL 控制 | ❌ 用原生 |

**结论**：**MP 是「80% 的简单场景自动化 + 20% 的复杂场景仍用 XML」**。

---

## 2. 核心原理

### 2.1 `BaseMapper` 的方法注入机制

```java
public interface UserMapper extends BaseMapper<User> {
    // 空接口，但可以直接调用 insert/selectById/...
}
```

**原理**：**启动时扫描所有 `BaseMapper` 子接口，动态注入 `MappedStatement`**。

```java
// MybatisMapperAnnotationBuilder.parse()
public void parse() {
    // ① 解析 @Select/@Insert 等注解方法
    // ② 如果是 BaseMapper 子接口 → 注入通用方法
    if (hasBaseMapperInterface()) {
        for (Method method : BaseMapper.class.getMethods()) {
            // 为每个方法生成 MappedStatement
            // id = "com.example.UserMapper.selectById"
            // sqlSource = 动态生成的 SQL
        }
    }
}
```

**注入的 SQL 模板**（`SelectById`）：

```java
// com.baomidou.mybatisplus.core.injector.methods.SelectById
public class SelectById extends AbstractMethod {
    @Override
    public MappedStatement injectMappedStatement(Class<?> mapperClass, Class<?> modelClass,
                                                  TableInfo tableInfo) {
        String sql = String.format(
            "SELECT %s FROM %s WHERE %s=#{%s} %s",
            sqlSelectColumns(tableInfo, false),
            tableInfo.getTableName(),
            tableInfo.getKeyColumn(),
            tableInfo.getKeyProperty(),
            tableInfo.getLogicDeleteSql(true, true)   // 逻辑删除条件
        );
        return addSelectMappedStatementForTable(mapperClass, "selectById", sql, tableInfo);
    }
}
```

**关键**：**SQL 在启动时就生成好了**，运行时直接复用。**没有任何反射开销**。

### 2.2 `TableInfo` —— 元数据缓存

```java
public class TableInfo {
    private String tableName;            // t_user
    private String keyProperty;          // id
    private String keyColumn;            // id
    private IdType idType;               // AUTO / ASSIGN_ID / INPUT
    private List<TableFieldInfo> fieldList;   // 普通字段
    private String logicDeleteField;     // deleted
    private String logicDeleteValue;     // "1"
    private String logicNotDeleteValue;  // "0"
    private String versionField;         // version
}
```

**构建时机**：**首次使用时**（懒加载），之后缓存在 `TableInfoHelper.TABLE_INFO_CACHE`。

**扫描实体注解**：

| 注解 | 作用 |
|---|---|
| `@TableName("t_user")` | 表名 |
| `@TableId(type = IdType.AUTO)` | 主键策略 |
| `@TableField("user_name")` | 列名 |
| `@TableField(exist = false)` | 非表字段 |
| `@TableField(fill = FieldFill.INSERT)` | 自动填充 |
| `@TableLogic` | 逻辑删除 |
| `@Version` | 乐观锁 |

### 2.3 `Wrapper` 的 SQL 生成原理

```java
LambdaQueryWrapper<User> w = Wrappers.<User>lambdaQuery()
        .eq(User::getName, "张三")
        .ge(User::getAge, 18)
        .orderByDesc(User::getCreatedAt);

userMapper.selectList(w);
// → SELECT id,name,age,created_at FROM t_user WHERE (name = ? AND age >= ?) ORDER BY created_at DESC
```

**内部结构**：

```java
// AbstractWrapper 维护一个 MergeSegments
public abstract class AbstractWrapper<T, R, Children> {
    protected MergeSegments expression = new MergeSegments();
}

// MergeSegments 由三部分组成
public class MergeSegments {
    private NormalSegmentList normal;      // 普通条件（AND 连接）
    private GroupBySegmentList groupBy;
    private OrderBySegmentList orderBy;
    private HavingSegmentList having;
}
```

**每个 `eq()` 调用做的事**：

```java
public Children eq(R column, Object val) {
    return addCondition(column, SqlKeyword.EQ, val);
}

private Children addCondition(R column, SqlKeyword sqlKeyword, Object val) {
    // ① 解析列名（Lambda → 属性名 → 列名，走 TableInfo 缓存）
    String columnName = columnToString(column);
    // ② 生成 SQL 片段 "name = {0}"
    // ③ 参数放进 paramNameValuePairs（Map<String, Object>），key 是 "MPGENVAL1"
    return maybeDo(condition, () -> appendSqlSegments(columnToSqlSegment(column),
            sqlKeyword, () -> formatParam(null, val)));
}
```

**参数占位**：

```java
// formatParam 生成 #{ew.paramNameValuePairs.MPGENVAL1}
// 最终 SQL: WHERE (name = #{ew.paramNameValuePairs.MPGENVAL1})
// paramNameValuePairs 作为参数对象传给 MyBatis
```

**为什么用 `MPGENVAL`**：**避免参数名冲突**。所有 Wrapper 参数都塞进一个 `Map`，用递增 key 区分。

### 2.4 `LambdaQueryWrapper` 的类型安全原理

```java
// 传统 QueryWrapper：字符串列名，容易写错
new QueryWrapper<User>().eq("nmae", "张三");   // 拼错也不报错，运行时报 SQL 错误

// LambdaQueryWrapper：方法引用
Wrappers.<User>lambdaQuery().eq(User::getName, "张三");   // 编译期检查
```

**原理**：**`SerializedLambda` 反射解析方法引用**。

```java
// LambdaUtils.resolve
public static <T> LambdaMeta extract(SFunction<T, ?> func) {
    Method writeReplace = func.getClass().getDeclaredMethod("writeReplace");
    writeReplace.setAccessible(true);
    SerializedLambda lambda = (SerializedLambda) writeReplace.invoke(func);
    String implMethodName = lambda.getImplMethodName();   // "getName"
    String fieldName = PropertyNamer.methodToProperty(implMethodName);   // "name"
    return new LambdaMeta(fieldName, lambda.getInstantiatedClass());
}
```

**性能优化**：MP 3.4.3+ 用 **`LambdaMeta` 缓存**（`ConcurrentHashMap<Class, Map<String, LambdaMeta>>`），避免重复反射。

**注意**：**首次调用有反射开销（~0.1ms）**，之后走缓存。

### 2.5 分页插件原理

```java
@Bean
public MybatisPlusInterceptor mybatisPlusInterceptor() {
    MybatisPlusInterceptor interceptor = new MybatisPlusInterceptor();
    interceptor.addInnerInterceptor(new PaginationInnerInterceptor(DbType.MYSQL));
    return interceptor;
}
```

**执行流程**：

```
① 拦截 Executor.query
② 判断参数中是否有 IPage
③ 有 → 生成 COUNT SQL，执行
④ 改写原 SQL 加 LIMIT，执行
⑤ 结果填入 IPage
```

**COUNT SQL 的优化**（`PaginationInnerInterceptor`）：

```java
// 原 SQL
SELECT u.id, u.name, o.amount FROM t_user u LEFT JOIN t_order o ON o.user_id = u.id WHERE u.age > 18

// 自动生成的 COUNT SQL（优化后）
SELECT COUNT(*) FROM t_user u LEFT JOIN t_order o ON o.user_id = u.id WHERE u.age > 18
// 注意：LEFT JOIN 且 SELECT 中没有右表字段时，会优化掉 JOIN
```

**关闭 COUNT 优化**：

```java
new PaginationInnerInterceptor(DbType.MYSQL).setOptimizeJoin(false);
```

**坑**：复杂 SQL（含 `GROUP BY`、`DISTINCT`）的 COUNT 可能不准或很慢。**用 `setOptimizeJoin` 或手写 COUNT**。

### 2.6 逻辑删除原理

```java
@TableLogic(value = "0", delval = "1")
private Integer deleted;
```

**自动改写**：

```sql
-- 原 SQL
DELETE FROM t_user WHERE id = 1
-- 实际执行
UPDATE t_user SET deleted = 1 WHERE id = 1 AND deleted = 0

-- 原 SQL
SELECT * FROM t_user
-- 实际执行
SELECT * FROM t_user WHERE deleted = 0
```

**实现**：`TableInfo.getLogicDeleteSql()` 拼进所有 SQL。

**注意**：

- **`selectById` 也加 `deleted = 0`** → 查不到已删除的数据（正确）
- **`updateById` 也加 `deleted = 0`** → 不能更新已删除数据（正确）
- **`deleteById` 变成 `UPDATE`** → 返回影响行数
- **手写 SQL 不生效**（必须自己加 `deleted = 0`）

**坑**：**唯一索引 + 逻辑删除冲突**。

```sql
-- 表：UNIQUE KEY uk_name (name)
-- 删除「张三」（deleted=1），再插入「张三」→ 唯一键冲突！
```

**修复**：**唯一索引带上 `deleted`**，且 `deleted` 用**时间戳/ID**而非 0/1：

```sql
UNIQUE KEY uk_name_deleted (name, deleted)
-- deleted = 0 表示未删除，删除时设 deleted = id（唯一）
```

```java
@TableLogic(value = "0", delval = "id")   // MP 3.5.0+ 支持 delval 用函数
```

### 2.7 乐观锁原理

```java
@Version
private Integer version;
```

```java
// 更新流程
// ① 查询时带出 version
User u = userMapper.selectById(1L);   // version = 5

// ② 更新时 WHERE version = 5，SET version = 6
u.setName("李四");
userMapper.updateById(u);
// → UPDATE t_user SET name = ?, version = 6 WHERE id = ? AND version = 5

// ③ 影响行数 = 0 → 说明被其他线程改过 → 抛异常或重试
```

**注意**：

- **`updateById` 才生效**，`update(wrapper)` 需要手动带 version
- **`@Version` 字段必须在实体里**，且查询时要查出来
- **必须判断影响行数**：

```java
int rows = userMapper.updateById(u);
if (rows == 0) {
    throw new OptimisticLockException("数据已被修改，请重试");
}
```

### 2.8 自动填充原理

```java
@Component
public class MyMetaObjectHandler implements MetaObjectHandler {
    @Override
    public void insertFill(MetaObject metaObject) {
        this.strictInsertFill(metaObject, "createdAt", LocalDateTime.class, LocalDateTime.now());
        this.strictInsertFill(metaObject, "createdBy", Long.class, CurrentUser.getId());
    }

    @Override
    public void updateFill(MetaObject metaObject) {
        this.strictUpdateFill(metaObject, "updatedAt", LocalDateTime.class, LocalDateTime.now());
    }
}
```

```java
@TableField(fill = FieldFill.INSERT)
private LocalDateTime createdAt;

@TableField(fill = FieldFill.INSERT_UPDATE)
private LocalDateTime updatedAt;
```

**原理**：`MybatisParameterHandler` 在 `insert`/`update` 前调用 `MetaObjectHandler`。

**坑**：**`update(wrapper)` 不会触发自动填充**（没有实体对象）。**必须用 `update(entity, wrapper)`**。

### 2.9 防全表更新/删除插件

```java
interceptor.addInnerInterceptor(new BlockAttackInnerInterceptor());
```

**拦截**：

```java
// ❌ 抛异常：Prohibition of table update operation
userMapper.update(null, new UpdateWrapper<>());   // 没有 WHERE
userMapper.remove(new QueryWrapper<>());          // 没有 WHERE
```

**价值**：**防止 `WHERE` 条件丢失导致全表更新**（P0 事故常见原因）。

### 2.10 多租户插件

```java
interceptor.addInnerInterceptor(new TenantLineInnerInterceptor(new TenantLineHandler() {
    @Override
    public Expression getTenantId() {
        return new LongValue(TenantContext.getTenantId());
    }

    @Override
    public String getTenantIdColumn() {
        return "tenant_id";
    }

    @Override
    public boolean ignoreTable(String tableName) {
        return "t_dict".equals(tableName);   // 字典表不隔离
    }
}));
```

**自动改写**：

```sql
SELECT * FROM t_order WHERE id = 1
-- →
SELECT * FROM t_order WHERE id = 1 AND tenant_id = 1001
```

**注意**：**多租户插件要放在分页插件之前**（否则 COUNT SQL 不带租户条件）。

### 2.11 插件的执行顺序

```java
MybatisPlusInterceptor interceptor = new MybatisPlusInterceptor();
// ① 多租户（最先，改写 SQL 加租户条件）
interceptor.addInnerInterceptor(new TenantLineInnerInterceptor(handler));
// ② 动态表名
interceptor.addInnerInterceptor(new DynamicTableNameInnerInterceptor());
// ③ 分页（在租户之后，COUNT 才带租户条件）
interceptor.addInnerInterceptor(new PaginationInnerInterceptor(DbType.MYSQL));
// ④ 防全表更新
interceptor.addInnerInterceptor(new BlockAttackInnerInterceptor());
```

**顺序错误会导致**：COUNT SQL 不带租户条件 → 查出其他租户的数据量。

### 2.12 `IService` 批量方法

```java
public interface IUserService extends IService<User> {}

// saveBatch 底层
public boolean saveBatch(Collection<T> list, int batchSize) {
    String sqlStatement = getSqlStatement(SqlMethod.INSERT_ONE);
    return executeBatch(list, batchSize, (sqlSession, entity) -> {
        sqlSession.insert(sqlStatement, entity);
    });
}

// executeBatch 内部
SqlSession sqlSession = sqlSessionBatch();   // ExecutorType.BATCH
for (int i = 0; i < list.size(); i++) {
    consumer.accept(sqlSession, list.get(i));
    if ((i + 1) % batchSize == 0) {
        sqlSession.flushStatements();
    }
}
sqlSession.flushStatements();
```

**注意**：`saveBatch` **不是一条 SQL**，是 `ExecutorType.BATCH` 的封装。**必须配 `rewriteBatchedStatements=true`**。

### 2.13 主键策略

```java
@TableId(type = IdType.AUTO)          // 数据库自增
@TableId(type = IdType.ASSIGN_ID)     // 雪花算法（默认）
@TableId(type = IdType.ASSIGN_UUID)   // UUID
@TableId(type = IdType.INPUT)         // 用户输入
@TableId(type = IdType.NONE)          // 跟随全局
```

| 策略 | ID 形态 | 优点 | 缺点 |
|---|---|---|---|
| `AUTO` | `1, 2, 3` | 简单、有序 | 分库分表困难、ID 可被枚举 |
| **`ASSIGN_ID`** | `1723456789012345678` | **趋势递增、分布式安全** | 长度大 |
| `ASSIGN_UUID` | `550e8400-e29b-...` | 全局唯一 | 无序（B+ 树插入随机）、占空间 |
| `INPUT` | 自定义 | 灵活 | 需自己保证唯一 |

**推荐**：**`ASSIGN_ID`（雪花算法）**。

**雪花算法的坑**：**时钟回拨**。

```java
// 服务器时间被 NTP 校准回拨 → 生成重复 ID
// MP 的处理：抛异常（默认）或等待
```

**生产建议**：

- **NTP 用 `-x` 参数**（渐进调整，不回拨）
- 或用 **`百度 UidGenerator` / `美团 Leaf`**

### 2.14 `IdType.AUTO` 与 `ASSIGN_ID` 的混合

```java
// 全局默认 ASSIGN_ID，个别表用 AUTO
@TableId(type = IdType.AUTO)
private Long id;
```

**坑**：**`ASSIGN_ID` 生成的 ID 是 19 位 `Long`，前端 JS 的 `Number` 精度只有 53 位** → 精度丢失！

```json
{"id": 1723456789012345678}
// JS 解析后：1723456789012345600  ← 后两位变了
```

**修复**：**序列化成字符串**。

```java
@JsonSerialize(using = ToStringSerializer.class)
private Long id;
```

或全局：

```java
@Bean
public Jackson2ObjectMapperBuilderCustomizer longToString() {
    return builder -> {
        builder.serializerByType(Long.class, ToStringSerializer.instance);
        builder.serializerByType(Long.TYPE, ToStringSerializer.instance);
    };
}
```

**这是国内项目最常见的线上 bug 之一**。

### 2.15 MP 的 `QueryWrapper` vs `LambdaQueryWrapper`

```java
// QueryWrapper：字符串列名（易错）
new QueryWrapper<User>().eq("name", "张三").orderByDesc("created_at");

// LambdaQueryWrapper：方法引用（类型安全）
Wrappers.<User>lambdaQuery().eq(User::getName, "张三").orderByDesc(User::getCreatedAt);

// LambdaQueryChainWrapper：链式 + 直接执行
userService.lambdaQuery().eq(User::getName, "张三").list();
```

**推荐**：**一律用 `LambdaQueryWrapper` 或 `lambdaQuery()`**。

### 2.16 复杂查询怎么用 MP

```java
// ❌ 强行用 Wrapper 拼复杂 SQL（可读性极差）
Wrappers.<Order>lambdaQuery()
        .inSql(Order::getUserId, "SELECT id FROM t_user WHERE vip = 1")
        .apply("amount > (SELECT AVG(amount) FROM t_order)")
        ...

// ✅ 复杂查询写 XML
@Select("""
    SELECT o.*, u.name AS user_name
    FROM t_order o
    JOIN t_user u ON u.id = o.user_id
    WHERE o.amount > #{minAmount}
    """)
List<OrderVO> selectComplex(@Param("minAmount") BigDecimal minAmount);
```

**规范**：

- **单表 + 简单条件** → `Wrapper`
- **多表 JOIN / 子查询 / 聚合** → **XML 或 `@Select`**
- **报表** → **XML**

---

## 3. 正确用法

### 3.1 完整工程配置

```xml
<dependency>
    <groupId>com.baomidou</groupId>
    <artifactId>mybatis-plus-spring-boot3-starter</artifactId>
    <version>3.5.7</version>
</dependency>
```

```yaml
mybatis-plus:
  mapper-locations: classpath*:/mapper/**/*.xml
  type-aliases-package: com.example.entity
  configuration:
    map-underscore-to-camel-case: true
    log-impl: org.apache.ibatis.logging.slf4j.Slf4jImpl
  global-config:
    banner: false
    db-config:
      id-type: assign_id
      logic-delete-field: deleted
      logic-delete-value: 1
      logic-not-delete-value: 0
      table-underline: true
```

```java
@Configuration
@MapperScan("com.example.mapper")
public class MybatisPlusConfig {

    @Bean
    public MybatisPlusInterceptor mybatisPlusInterceptor() {
        MybatisPlusInterceptor interceptor = new MybatisPlusInterceptor();
        interceptor.addInnerInterceptor(new PaginationInnerInterceptor(DbType.MYSQL) {{
            setMaxLimit(500L);      // 单页最大 500，防恶意大分页
            setOverflow(false);     // 页码超出不回到首页
            setOptimizeJoin(true);
        }});
        interceptor.addInnerInterceptor(new BlockAttackInnerInterceptor());
        return interceptor;
    }

    @Bean
    public OptimisticLockerInnerInterceptor optimisticLockerInnerInterceptor() {
        return new OptimisticLockerInnerInterceptor();
    }
}
```

**注意**：`PaginationInnerInterceptor` 和 `OptimisticLockerInnerInterceptor` 可以都加进 `MybatisPlusInterceptor`，**也可以分开**（`OptimisticLockerInnerInterceptor` 是独立的 `InnerInterceptor`）。

**正确写法（统一放进 `MybatisPlusInterceptor`）**：

```java
interceptor.addInnerInterceptor(new PaginationInnerInterceptor(DbType.MYSQL));
interceptor.addInnerInterceptor(new OptimisticLockerInnerInterceptor());
interceptor.addInnerInterceptor(new BlockAttackInnerInterceptor());
```

### 3.2 实体模板

```java
@Data
@TableName("t_order")
public class Order {

    @TableId(type = IdType.ASSIGN_ID)
    @JsonSerialize(using = ToStringSerializer.class)
    private Long id;

    @TableField("order_no")
    private String orderNo;

    private Long userId;

    private BigDecimal totalAmount;

    private Integer status;

    @Version
    private Integer version;

    @TableLogic
    private Integer deleted;

    @TableField(fill = FieldFill.INSERT)
    private LocalDateTime createdAt;

    @TableField(fill = FieldFill.INSERT_UPDATE)
    private LocalDateTime updatedAt;

    @TableField(exist = false)
    private List<OrderItem> items;
}
```

### 3.3 Service 模板

```java
public interface OrderService extends IService<Order> {
    Page<Order> search(OrderQuery q);
}

@Service
public class OrderServiceImpl extends ServiceImpl<OrderMapper, Order> implements OrderService {

    @Override
    public Page<Order> search(OrderQuery q) {
        LambdaQueryWrapper<Order> w = Wrappers.<Order>lambdaQuery()
                .eq(q.getUserId() != null, Order::getUserId, q.getUserId())
                .eq(q.getStatus() != null, Order::getStatus, q.getStatus())
                .ge(q.getMinAmount() != null, Order::getTotalAmount, q.getMinAmount())
                .le(q.getMaxAmount() != null, Order::getTotalAmount, q.getMaxAmount())
                .like(StringUtils.hasText(q.getKeyword()), Order::getOrderNo, q.getKeyword())
                .ge(q.getStartTime() != null, Order::getCreatedAt, q.getStartTime())
                .lt(q.getEndTime() != null, Order::getCreatedAt, q.getEndTime())
                .orderByDesc(Order::getCreatedAt);

        return page(new Page<>(q.getPage(), q.getSize()), w);
    }
}
```

**注意**：`eq(condition, column, value)` 的**第一个参数是布尔条件**——**条件为 `false` 时不拼这段 SQL**。这是 MP 最实用的特性。

### 3.4 分页的正确用法

```java
// ① 构造 Page
Page<Order> page = new Page<>(pageNo, pageSize);
page.setSearchCount(true);   // 是否查总数（默认 true）

// ② 查询
Page<Order> result = orderService.page(page, wrapper);

// ③ 结果
result.getRecords();   // 当前页数据
result.getTotal();     // 总记录数
result.getPages();     // 总页数
result.hasNext();      // 是否有下一页
```

**不查总数的场景**（如 App 下拉加载）：

```java
Page<Order> page = new Page<>(pageNo, pageSize, false);   // searchCount = false
```

**性能**：**省掉一次 COUNT 查询**，大表上能省 100ms+。

### 3.5 逻辑删除的完整配置

```yaml
mybatis-plus:
  global-config:
    db-config:
      logic-delete-field: deleted
      logic-delete-value: 1
      logic-not-delete-value: 0
```

```java
@TableLogic
private Integer deleted;
```

**唯一索引的处理**：

```sql
-- ❌ 冲突
UNIQUE KEY uk_order_no (order_no)

-- ✅ 用 deleted 参与唯一索引
UNIQUE KEY uk_order_no (order_no, deleted)
```

**删除时把 `deleted` 设为唯一值**：

```java
@TableLogic(value = "0", delval = "UNIX_TIMESTAMP()")
private Long deleted;
```

**注意**：`delval` 支持 SQL 函数（MP 3.5.0+），但**不同记录删除时间相同会冲突**。**用 `id` 更安全**：

```java
@TableLogic(value = "0", delval = "id")
private Long deleted;
```

**但这要求 `deleted` 字段类型与 `id` 一致（`BIGINT`）**。

### 3.6 乐观锁的完整用法

```java
// ① 查询
Order order = orderService.getById(id);

// ② 修改
order.setStatus(2);
boolean ok = orderService.updateById(order);
if (!ok) {
    throw new BizException("订单已被其他操作修改，请刷新重试");
}
```

**注意**：**`updateById` 返回 `false` 表示 `version` 不匹配**。

**批量更新的乐观锁**：

```java
// update(entity, wrapper) 也支持
Order update = new Order();
update.setStatus(2);
update.setVersion(oldVersion);   // 必须显式设置
orderService.update(update, Wrappers.<Order>lambdaUpdate().eq(Order::getId, id));
```

### 3.7 自动填充的完整实现

```java
@Component
public class MyMetaObjectHandler implements MetaObjectHandler {

    @Override
    public void insertFill(MetaObject metaObject) {
        LocalDateTime now = LocalDateTime.now();
        this.strictInsertFill(metaObject, "createdAt", LocalDateTime.class, now);
        this.strictInsertFill(metaObject, "updatedAt", LocalDateTime.class, now);

        Long userId = SecurityUtils.getCurrentUserId();
        if (userId != null) {
            this.strictInsertFill(metaObject, "createdBy", Long.class, userId);
            this.strictInsertFill(metaObject, "updatedBy", Long.class, userId);
        }
    }

    @Override
    public void updateFill(MetaObject metaObject) {
        this.strictUpdateFill(metaObject, "updatedAt", LocalDateTime.class, LocalDateTime.now());

        Long userId = SecurityUtils.getCurrentUserId();
        if (userId != null) {
            this.strictUpdateFill(metaObject, "updatedBy", Long.class, userId);
        }
    }
}
```

**`strictInsertFill` vs `fillStrategy`**：

- `strictInsertFill`：**只有字段为 `null` 时才填充**（推荐）
- `fillStrategy`：**总是覆盖**

**坑**：**`update(wrapper)` 不触发填充**。**必须用 `update(entity, wrapper)`**。

### 3.8 自定义 SQL + MP 分页

```java
public interface OrderMapper extends BaseMapper<Order> {

    @Select("""
        SELECT o.*, u.name AS user_name
        FROM t_order o
        JOIN t_user u ON u.id = o.user_id
        WHERE o.status = #{status}
        """)
    Page<OrderVO> selectByStatus(Page<OrderVO> page, @Param("status") Integer status);
}
```

**关键**：**第一个参数必须是 `Page`**，MP 会自动分页。

**XML 版本**：

```xml
<select id="selectByStatus" resultType="com.example.vo.OrderVO">
    SELECT o.*, u.name AS user_name
    FROM t_order o
    JOIN t_user u ON u.id = o.user_id
    WHERE o.status = #{status}
</select>
```

**注意**：**不要自己写 `LIMIT`**，插件会自动加。

### 3.9 批量操作的最佳实践

```java
// ① 批量插入（推荐：<foreach> 单条 SQL）
orderMapper.insertBatch(orders);   // 需自己写 XML

// ② saveBatch（ExecutorType.BATCH）
orderService.saveBatch(orders, 500);

// ③ 批量更新
orderService.updateBatchById(orders, 500);

// ④ 批量删除（逻辑删除）
orderService.removeByIds(ids);   // 生成 UPDATE ... WHERE id IN (...)
```

**性能对比（1 万条）**：

| 方法 | 耗时 | 说明 |
|---|---|---|
| 逐条 `save` | 42s | 1 万次网络往返 |
| `saveBatch(list, 500)` | 2.1s | BATCH + rewrite |
| `<foreach>` 单条 SQL | **1.1s** | 最快 |
| `LOAD DATA INFILE` | 0.3s | 需文件权限 |

### 3.10 条件构造器的高级用法

```java
// ① 嵌套条件（AND (...)）
Wrappers.<Order>lambdaQuery()
        .eq(Order::getUserId, 1L)
        .and(w -> w.eq(Order::getStatus, 1).or().eq(Order::getStatus, 2));
// WHERE user_id = ? AND (status = ? OR status = ?)

// ② OR 连接
Wrappers.<Order>lambdaQuery()
        .eq(Order::getUserId, 1L)
        .or()
        .eq(Order::getStatus, 1);
// WHERE user_id = ? OR status = ?

// ③ 子查询
Wrappers.<Order>lambdaQuery()
        .inSql(Order::getUserId, "SELECT id FROM t_user WHERE vip = 1");

// ④ 存在性
Wrappers.<Order>lambdaQuery()
        .exists("SELECT 1 FROM t_order_item i WHERE i.order_id = t_order.id");

// ⑤ 只查部分字段
Wrappers.<Order>lambdaQuery()
        .select(Order::getId, Order::getOrderNo);

// ⑥ 忽略逻辑删除（查已删除数据）
Wrappers.<Order>lambdaQuery()
        .eq(Order::getId, 1L);
// 需要绕过：用 @InterceptorIgnore 或直接写 SQL
```

**绕过逻辑删除**：

```java
@InterceptorIgnore(tenantLine = "true")
@Select("SELECT * FROM t_order WHERE id = #{id}")
Order selectIgnoreLogicDelete(@Param("id") Long id);
```

### 3.11 多数据源

```xml
<dependency>
    <groupId>com.baomidou</groupId>
    <artifactId>dynamic-datasource-spring-boot3-starter</artifactId>
    <version>4.3.0</version>
</dependency>
```

```yaml
spring:
  datasource:
    dynamic:
      primary: master
      strict: false
      datasource:
        master:
          url: jdbc:mysql://master:3306/db
          username: root
          password: xxx
        slave:
          url: jdbc:mysql://slave:3306/db
          username: root
          password: xxx
```

```java
@DS("slave")
public List<Order> queryFromSlave() {
    return orderMapper.selectList(null);
}
```

**注意**：

- **`@DS` 只对当前方法生效**，同类内部调用不生效（AOP 限制）
- **`@DS` 不能和 `@Transactional` 同时用在同一方法上**（事务开启时数据源已确定）
- **主从延迟**：写后立即读从库可能读不到

### 3.12 生产配置清单

```yaml
mybatis-plus:
  mapper-locations: classpath*:/mapper/**/*.xml
  configuration:
    map-underscore-to-camel-case: true
    default-statement-timeout: 30        # SQL 超时 30 秒
    default-executor-type: reuse
  global-config:
    banner: false
    db-config:
      id-type: assign_id
      logic-delete-field: deleted
      logic-delete-value: 1
      logic-not-delete-value: 0
```

```java
@Bean
public MybatisPlusInterceptor mybatisPlusInterceptor() {
    MybatisPlusInterceptor interceptor = new MybatisPlusInterceptor();
    interceptor.addInnerInterceptor(new PaginationInnerInterceptor(DbType.MYSQL) {{
        setMaxLimit(500L);
        setOverflow(false);
    }});
    interceptor.addInnerInterceptor(new OptimisticLockerInnerInterceptor());
    interceptor.addInnerInterceptor(new BlockAttackInnerInterceptor());
    return interceptor;
}
```

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| MP 2.x | 早期版本，API 不稳定 |
| **MP 3.0** | 重构，引入 `Wrapper` |
| MP 3.1 | 引入 `PaginationInnerInterceptor` |
| MP 3.4.0 | 引入 `MybatisPlusInterceptor`（统一插件入口） |
| MP 3.4.3 | `LambdaMeta` 缓存优化 |
| MP 3.5.0 | `delval` 支持 SQL 函数 |
| **MP 3.5.3.2** | **修复 `orderBy` 列名注入** |
| MP 3.5.5 | 支持 Spring Boot 3（`mybatis-plus-spring-boot3-starter`） |
| MP 3.5.7 | 支持 JDK 21 |

**Spring Boot 3 必须用 `mybatis-plus-spring-boot3-starter`**，用老的 `mybatis-plus-boot-starter` 会因 `javax.*` → `jakarta.*` 报错。

---

## 5. 对比与选型

### 5.1 MP vs 原生 MyBatis vs JPA

| | 原生 MyBatis | **MyBatis-Plus** | JPA / Hibernate |
|---|---|---|---|
| 单表 CRUD | 手写 | **自动** | 自动 |
| 复杂 SQL | **最强** | 强（XML） | 弱 |
| 学习成本 | 中 | 低 | 高 |
| SQL 可控性 | **最高** | 高 | 低 |
| 分页 | 手写/PageHelper | **内置** | 内置 |
| 逻辑删除 | 手写 | **注解** | `@SQLDelete` |
| 国内使用率 | 高 | **很高** | 中 |

**结论**：**国内互联网项目首选 MyBatis-Plus**。

### 5.2 MP 分页 vs PageHelper

| | MP `PaginationInnerInterceptor` | PageHelper |
|---|---|---|
| 侵入性 | 需传 `Page` 参数 | `startPage` 静态方法 |
| 线程安全 | **安全**（参数传递） | ⚠️ `ThreadLocal`，易被污染 |
| COUNT 优化 | ✅ 自动优化 JOIN | ⚠️ 简单改写 |
| 推荐 | **✅** | 老项目 |

**PageHelper 的坑**：`startPage` 后**必须紧跟查询**，否则分页参数被下一次查询消费。

### 5.3 ID 策略对比

| 策略 | 有序性 | 分布式安全 | 长度 | 推荐 |
|---|---|---|---|---|
| 自增 `AUTO` | ✅ | ❌ | 小 | 单体应用 |
| **雪花 `ASSIGN_ID`** | ✅ 趋势递增 | ✅ | 19 位 | **✅ 分布式** |
| UUID | ❌ | ✅ | 36 字符 | ❌ |
| 号段模式 | ✅ | ✅ | 中 | 高并发 |

---

## 6. 常见坑

### 6.1 坑一：`Long` ID 传给前端精度丢失

**现象**：前端拿到的 ID 后几位变成 0。

**原因**：JS `Number` 最大安全整数 `2^53 - 1`，19 位 `Long` 超出。

**修复**：`@JsonSerialize(using = ToStringSerializer.class)` 或全局配置。

### 6.2 坑二：`update(wrapper)` 不触发自动填充

```java
// ❌ updatedAt 不填充
orderService.update(Wrappers.<Order>lambdaUpdate().eq(Order::getId, 1L).set(Order::getStatus, 2));

// ✅ 用实体
Order u = new Order();
u.setStatus(2);
orderService.update(u, Wrappers.<Order>lambdaUpdate().eq(Order::getId, 1L));
```

### 6.3 坑三：逻辑删除 + 唯一索引冲突

见 2.6。**唯一索引必须带 `deleted`**。

### 6.4 坑四：逻辑删除后手写 SQL 查不到

**原因**：手写 SQL 不带 `deleted = 0`，但 MP 注入的 SQL 带。

**修复**：手写 SQL 也要加 `AND deleted = 0`。

### 6.5 坑五：`@TableField(exist = false)` 忘记加

```java
// ❌ 报错：Unknown column 'items' in 'field list'
private List<OrderItem> items;

// ✅
@TableField(exist = false)
private List<OrderItem> items;
```

### 6.6 坑六：分页插件没注册

**现象**：`page()` 返回全部数据，`total` 为 0。

**原因**：忘记注册 `PaginationInnerInterceptor`。

**修复**：注册 `MybatisPlusInterceptor` + `PaginationInnerInterceptor`。

### 6.7 坑七：分页插件顺序错误

**现象**：多租户场景下 COUNT 查出了其他租户的数据。

**修复**：`TenantLineInnerInterceptor` 必须在 `PaginationInnerInterceptor` **之前**。

### 6.8 坑八：`selectOne` 查出多条抛异常

```java
// 抛 TooManyResultsException
orderMapper.selectOne(Wrappers.<Order>lambdaQuery().eq(Order::getUserId, 1L));
```

**修复**：

```java
// ① 加 LIMIT 1
orderMapper.selectOne(wrapper.last("LIMIT 1"));

// ② 用 selectList 取第一条
List<Order> list = orderMapper.selectList(wrapper);
return list.isEmpty() ? null : list.get(0);

// ③ MP 3.5.7+ 的 selectOne(wrapper, false) 不抛异常
orderMapper.selectOne(wrapper, false);
```

### 6.9 坑九：`saveBatch` 没开 `rewriteBatchedStatements`

**现象**：`saveBatch` 比逐条 `save` 快不了多少。

**修复**：URL 加 `rewriteBatchedStatements=true`。

### 6.10 坑十：乐观锁字段没查出来

```java
// ❌ 只查部分字段，version 为 null
orderMapper.selectList(Wrappers.<Order>lambdaQuery().select(Order::getId, Order::getStatus));

// 更新时 version 为 null → 乐观锁失效
```

**修复**：**查的时候必须带上 `version`**。

### 6.11 坑十一：`@DS` 在同类内部调用失效

```java
@Service
public class OrderService {
    public void a() {
        this.b();   // ❌ 同类调用，@DS 不生效（AOP 代理未经过）
    }

    @DS("slave")
    public void b() { ... }
}
```

**修复**：**拆到不同类**，或注入自身代理。

### 6.12 坑十二：`@DS` + `@Transactional` 冲突

```java
@DS("slave")
@Transactional
public void method() {
    // ❌ 事务开启时数据源已绑定，@DS 可能不生效
}
```

**修复**：**`@DS` 放在 `@Transactional` 外层**（不同类/方法）。

### 6.13 坑十三：雪花算法时钟回拨

**现象**：偶发 `IllegalArgumentException: Clock moved backwards`。

**修复**：

- NTP 配置 `-x` 参数（渐进调整）
- 或捕获异常后等待重试
- 或换 `Leaf`/`UidGenerator`

### 6.14 坑十四：`Wrapper` 复用导致条件叠加

```java
// ❌ 错误：同一个 wrapper 被多次使用
LambdaQueryWrapper<Order> w = Wrappers.lambdaQuery();
w.eq(Order::getUserId, 1L);
orderMapper.selectList(w);
w.eq(Order::getStatus, 2);   // 条件叠加了！
orderMapper.selectList(w);   // WHERE user_id = 1 AND status = 2
```

**修复**：**每次新建 wrapper**。

### 6.15 坑十五：`like` 导致全表扫

```java
w.like(Order::getOrderNo, keyword);
// → WHERE order_no LIKE '%keyword%'  ← 索引失效
```

**修复**：

- **前缀匹配**：`likeRight` → `LIKE 'keyword%'`（走索引）
- **全文索引**：`MATCH ... AGAINST`
- **ES**：数据量大时用搜索引擎

### 6.16 坑十六：MP 版本与 Spring Boot 3 不兼容

**现象**：`java.lang.NoClassDefFoundError: javax/servlet/...`

**修复**：用 `mybatis-plus-spring-boot3-starter`。

---

## 7. 自测

### 概念问

1. MP 的 `BaseMapper` 方法是怎么注入的？
2. `LambdaQueryWrapper` 怎么把 `User::getName` 解析成 `name` 列？

### 对比问

3. MP 分页和 PageHelper 的区别？
4. `ASSIGN_ID` 和 `AUTO` 的适用场景？

### 场景问

5. 「逻辑删除 + 唯一索引」怎么设计？
6. 「前端反馈 ID 精度丢失」怎么排查和修复？

### 参考答案要点

1. 启动时 `MybatisMapperAnnotationBuilder` 扫描 `BaseMapper` 子接口，为每个方法动态生成 `MappedStatement`（SQL 模板在启动时拼好），注册到 `Configuration`。
2. `SFunction` 是 `Serializable` 的 Lambda，通过 `writeReplace` 拿到 `SerializedLambda`，读 `implMethodName`（`getName`），用 `PropertyNamer.methodToProperty` 转成 `name`，再查 `TableInfo` 得到列名。结果缓存在 `ConcurrentHashMap`。
3. MP 分页通过**方法参数传 `Page`**，线程安全；PageHelper 用 `ThreadLocal` 存分页参数，`startPage` 后必须紧跟查询，否则参数被污染。
4. `AUTO` 适合单体、单库、需要短 ID 的场景；`ASSIGN_ID` 适合分布式、分库分表、需要趋势递增的场景。**注意 `ASSIGN_ID` 要序列化成字符串给前端**。
5. 唯一索引包含 `deleted` 字段：`UNIQUE KEY uk_x (col, deleted)`；`deleted` 类型与 `id` 一致，未删除为 `0`，删除时设为 `id`（`@TableLogic(value = "0", delval = "id")`）。
6. ① 抓包看响应 JSON 里的 ID 是否准确（后端准、前端不准 → JS 精度问题）；② 全局配置 `Long` 序列化为 `String`；③ 或给 ID 字段加 `@JsonSerialize(using = ToStringSerializer.class)`。

---

## 8. 延伸阅读

- 上一章：动态 SQL、ResultMap 与批量操作
- 下一章：Spring 事务与持久层整合
- MyBatis-Plus 官方文档 <https://baomidou.com>
- 《MyBatis-Plus 源码分析》· `AbstractMethod` / `TableInfo`
- 第 7 卷第 11 章：慢查询优化与分页优化

---

**下一章** → [第 8 章 · Spring 事务与持久层整合](08-Spring事务与持久层整合.md)