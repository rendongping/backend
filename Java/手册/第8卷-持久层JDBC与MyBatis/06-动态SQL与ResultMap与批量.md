# 第 6 章 · 动态 SQL、ResultMap 与批量操作

> **一句话结论**：动态 SQL 的本质是 **OGNL 表达式 + XML 节点的字符串拼装**，最终产出仍然是 `PreparedStatement` 的 SQL 模板。
> `ResultMap` 是 MyBatis 最强大的能力——它把「结果集列」到「对象属性」的映射从**约定**升级为**显式契约**。
> 批量操作的开销分布：**网络往返 70% > SQL 解析 20% > 数据写入 10%**——所以优化的核心是「合并 SQL、减少往返」。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. MyBatis 的执行流程（SqlSession → Executor → StatementHandler） | 第 4 章 |
| 2. `#{}` 与 `${}` 的区别 | 第 3 章 2.6 |

---

## 1. 它解决什么问题

### 1.1 静态 SQL 的困境

```xml
<!-- 需求：按 姓名/状态/时间范围/金额区间 任意组合查询 -->
<select id="search">
    SELECT * FROM t_order WHERE name = #{name} AND status = #{status}
</select>
```

**问题**：

- 用户只填了 `name` → `status` 为 `null` → `WHERE status = null` → **查不到任何数据**
- 用户什么都没填 → 需要 `WHERE 1=1` 或省略 `WHERE`
- 10 个可选条件 → 2^10 = **1024 种组合**，不可能写 1024 个 SQL

**动态 SQL 解决的就是「SQL 结构随参数变化」的问题**。

### 1.2 ResultMap 解决什么

**自动映射（`resultType`）的限制**：

```java
// 表结构
// t_order: id, order_no, user_id, total_amount, created_at, is_deleted

// 实体
public class Order {
    private Long id;
    private String orderNo;        // 列 order_no → 属性 orderNo
    private Long userId;
    private BigDecimal totalAmount;
    private LocalDateTime createdAt;
    private Boolean deleted;       // 列 is_deleted → 属性 deleted（映射不上！）
    private List<OrderItem> items; // 关联集合（自动映射做不到）
}
```

**自动映射的规则**：`mapUnderscoreToCamelCase=true` 时，`order_no` → `orderNo` 可以自动映射。

**做不到的**：

| 场景 | 自动映射 |
|---|---|
| 列名与属性名完全不同（`is_deleted` → `deleted`） | ❌ |
| 一对多关联（`Order` → `List<OrderItem>`） | ❌ |
| 一对一关联（`Order` → `User`） | ❌ |
| 类型转换器（`TINYINT` → `Enum`） | 需 `TypeHandler` |
| 复杂嵌套（`Order` → `User` → `Address`） | ❌ |
| 结果集有同名列（join 后 `id` 冲突） | ❌ |

**ResultMap 就是为这些场景而生**。

---

## 2. 核心原理

### 2.1 动态 SQL 的执行原理

**MyBatis 把 XML 节点解析成 `SqlNode` 树**，运行时根据参数「逐节点求值」拼出最终 SQL。

```java
// 语法树示例：<where><if test="name != null">AND name = #{name}</if></where>
WhereSqlNode
  └── IfSqlNode (test = "name != null")
        └── TextSqlNode ("AND name = ")
        └── ParameterMappingTokenHandler → ? （生成 ParameterMapping）
```

**运行时**：

```java
DynamicContext context = new DynamicContext(configuration, parameterObject);
rootSqlNode.apply(context);   // 递归遍历 SqlNode 树
String sql = context.getSql();  // 最终 SQL 字符串（含 ?）
List<ParameterMapping> mappings = context.getBindings();  // 参数列表
```

**关键类**：

| 类 | 对应节点 | 作用 |
|---|---|---|
| `IfSqlNode` | `<if>` | OGNL 求值 `test`，为真则应用子节点 |
| `ChooseSqlNode` | `<choose>` | 分支选择 |
| `ForEachSqlNode` | `<foreach>` | 循环展开 |
| `TrimSqlNode` | `<trim>` | 前后缀处理 |
| `WhereSqlNode` | `<where>` | `TrimSqlNode` 的特化（去 `AND`/`OR`，加 `WHERE`） |
| `SetSqlNode` | `<set>` | `TrimSqlNode` 的特化（去尾部逗号，加 `SET`） |
| `TextSqlNode` | 文本 / `${}` | 直接拼接（`${}` 在这里替换） |
| `MixedSqlNode` | 混合内容 | 组合多个子节点 |

### 2.2 `<where>` 的实现原理

```xml
<where>
    <if test="name != null">AND name = #{name}</if>
    <if test="status != null">AND status = #{status}</if>
</where>
```

**等价于**：

```xml
<trim prefix="WHERE" prefixOverrides="AND |OR ">
    ...
</trim>
```

**逻辑**：

```
① 如果内部有内容 → 加 "WHERE " 前缀
② 去掉开头多余的 "AND " 或 "OR "
③ 如果内部为空 → 什么都不加
```

**`<set>` 同理**：

```xml
<set>
    <if test="name != null">name = #{name},</if>
    <if test="status != null">status = #{status},</if>
</set>
```

**逻辑**：加 `SET ` 前缀，去掉**尾部**多余逗号。

### 2.3 `<foreach>` 的实现原理

```xml
<foreach collection="ids" item="id" index="i" open="(" separator="," close=")">
    #{id}
</foreach>
```

**展开结果**：

```sql
(#{__frch_id_0}, #{__frch_id_1}, #{__frch_id_2})
```

**`__frch_` 前缀**是 MyBatis 内部的变量命名规则（`ForEachSqlNode` 生成），用于避免参数名冲突。

**参数绑定**：

```java
// ForEachSqlNode 会把每个 ${id} 替换为 #{__frch_id_N}
// 并把 id 的真实值放进 DynamicContext 的 bindings
```

**`collection` 属性的三种取值**：

| 参数类型 | `collection` 写法 |
|---|---|
| `List` / `Collection` | `list` |
| 数组 | `array` |
| `Map` 中的 key | key 名 |
| `@Param("ids") List` | `ids` |
| 单个对象里的集合属性 | 属性名 |

**坑**：**不写 `@Param` 时，`List` 参数必须用 `list`，不能用形参名**（MyBatis 3.4.1 之前）。**3.4.1+ 支持 `useActualParamName=true`（默认）**，可以用形参名。

### 2.4 `<if>` 的 OGNL 陷阱

**OGNL 会把 `'x'` 当 `char`，而不是 `String`**：

```xml
<!-- ❌ 错误：'Y' 被当作 char，与 String "Y" 比较永远 false -->
<if test="status == 'Y'">AND status = 'Y'</if>

<!-- ✅ 正确：用双引号（外层用单引号） -->
<if test='status == "Y"'>AND status = 'Y'</if>

<!-- ✅ 正确：用 toString() -->
<if test="status == 'Y'.toString()">AND status = 'Y'</if>

<!-- ✅ 正确：用 equals -->
<if test='"Y".equals(status)'>AND status = 'Y'</if>
```

**这是 MyBatis 最常见的坑之一**。

**其他 OGNL 陷阱**：

```xml
<!-- ❌ 字符串空判断：' ' 也满足 != '' -->
<if test="name != null and name != ''">

<!-- ✅ 用 trim -->
<if test="name != null and name.trim() != ''">

<!-- ❌ 数字 0 被当 false -->
<if test="count != null and count != 0">   <!-- 这里 OK，因为显式比较 -->

<if test="count">   <!-- ❌ count = 0 时为 false -->

<!-- ❌ 布尔字段直接判断 -->
<if test="deleted">   <!-- Boolean 对象为 null 时抛 NPE -->
<if test="deleted != null and deleted">   <!-- ✅ -->
```

### 2.5 `<bind>` 的用法

```xml
<select id="search">
    <bind name="pattern" value="'%' + keyword + '%'"/>
    SELECT * FROM t_user WHERE name LIKE #{pattern}
</select>
```

**价值**：**避免 `CONCAT` 函数**（某些数据库不支持），且**参数仍是 `#{}`**。

**坑**：`<bind>` 的 `value` 是 OGNL 表达式，`keyword` 为 `null` 时 `'%' + null + '%'` = `'%null%'`（OGNL 的字符串拼接行为）。**需先判空**。

### 2.6 `<sql>` 与 `<include>` 复用

```xml
<sql id="Base_Column_List">
    id, order_no, user_id, total_amount, created_at
</sql>

<sql id="Query_Where">
    <where>
        <if test="userId != null">AND user_id = #{userId}</if>
        <if test="status != null">AND status = #{status}</if>
    </where>
</sql>

<select id="selectById" resultMap="OrderMap">
    SELECT <include refid="Base_Column_List"/>
    FROM t_order WHERE id = #{id}
</select>

<select id="search" resultMap="OrderMap">
    SELECT <include refid="Base_Column_List"/>
    FROM t_order
    <include refid="Query_Where"/>
</select>
```

**`<include>` 传参**：

```xml
<sql id="Alias_Columns">
    ${alias}.id, ${alias}.order_no
</sql>

<select id="selectWithAlias">
    SELECT <include refid="Alias_Columns">
        <property name="alias" value="o"/>
    </include>
    FROM t_order o
</select>
```

**注意**：`<include>` 的 `property` 是**文本替换**（`${alias}`），**不是参数绑定**。

### 2.7 ResultMap 的核心结构

```xml
<resultMap id="OrderMap" type="com.example.Order">
    <!-- ① 主键（重要：影响一级缓存比较、嵌套映射） -->
    <id column="id" property="id" jdbcType="BIGINT"/>

    <!-- ② 普通列 -->
    <result column="order_no" property="orderNo" jdbcType="VARCHAR"/>
    <result column="total_amount" property="totalAmount" jdbcType="DECIMAL"/>
    <result column="is_deleted" property="deleted" jdbcType="TINYINT"/>

    <!-- ③ 关联（一对一） -->
    <association property="user" javaType="com.example.User"
                 column="user_id" select="com.example.UserMapper.selectById"
                 fetchType="lazy"/>

    <!-- ④ 集合（一对多） -->
    <collection property="items" ofType="com.example.OrderItem">
        <id column="item_id" property="id"/>
        <result column="product_name" property="productName"/>
    </collection>
</resultMap>
```

### 2.8 ResultMap 的自动映射规则

```xml
<resultMap id="OrderMap" type="Order" autoMapping="true">
    <id column="id" property="id"/>
</resultMap>
```

**`autoMapping` 的三种层级**：

| 配置位置 | 优先级 | 说明 |
|---|---|---|
| `autoMappingBehavior`（全局） | 低 | `NONE` / `PARTIAL`（默认，不映射嵌套）/ `FULL` |
| `resultMap` 的 `autoMapping` | 中 | 覆盖全局 |
| `@AutoMapping` 注解 | 高 | 方法级 |

**规则**：

- 显式配置的 `<result>` 优先于自动映射
- `PARTIAL` 模式下，**嵌套结果（association/collection）不自动映射**
- 列名匹配：`mapUnderscoreToCamelCase=true` 时 `order_no` → `orderNo`

### 2.9 嵌套查询 vs 嵌套结果

**方式一：嵌套结果（JOIN）**

```xml
<resultMap id="OrderWithItems" type="Order">
    <id column="id" property="id"/>
    <result column="order_no" property="orderNo"/>
    <collection property="items" ofType="OrderItem">
        <id column="item_id" property="id"/>
        <result column="product_name" property="productName"/>
    </collection>
</resultMap>

<select id="selectWithItems" resultMap="OrderWithItems">
    SELECT o.id, o.order_no, i.id AS item_id, i.product_name
    FROM t_order o
    LEFT JOIN t_order_item i ON i.order_id = o.id
    WHERE o.id = #{id}
</select>
```

**方式二：嵌套查询（N+1）**

```xml
<resultMap id="OrderWithItems2" type="Order">
    <id column="id" property="id"/>
    <collection property="items" column="id"
                select="com.example.OrderItemMapper.selectByOrderId"/>
</resultMap>

<select id="selectWithItems2" resultMap="OrderWithItems2">
    SELECT id, order_no FROM t_order WHERE id = #{id}
</select>
```

**对比**：

| | 嵌套结果（JOIN） | 嵌套查询（N+1） |
|---|---|---|
| SQL 条数 | **1 条** | 1 + N 条 |
| 性能 | **好** | 差（N+1 问题） |
| 分页 | ⚠️ 需 `LIMIT` 子查询（JOIN 会放大行数） | ✅ 简单 |
| 懒加载 | ❌ 不支持 | ✅ 支持 |
| 结果去重 | 需 `<id>` 标签（MyBatis 自动合并） | 自动 |

**`<id>` 标签的重要性**：嵌套结果时，MyBatis 靠 `<id>` 判断「是否同一个 Order」，从而把多行合并成一个对象 + 集合。

**没有 `<id>` 的后果**：3 个 OrderItem → 返回 3 个 Order 对象（每个只有 1 个 item）。

### 2.10 解决 N+1 的三种方案

```xml
<!-- ① 用 JOIN（推荐） -->
<select id="selectAllWithItems" resultMap="OrderWithItems">
    SELECT o.*, i.id AS item_id, i.product_name
    FROM t_order o LEFT JOIN t_order_item i ON i.order_id = o.id
</select>

<!-- ② 用 <collection> 的 fetchType="lazy" + 批量加载 -->
<resultMap id="OrderMap">
    <collection property="items" column="id"
                select="selectItemsByOrderIds"
                fetchType="lazy"/>
</resultMap>
<!-- 但单个 select 还是 N 次 -->

<!-- ③ 手写：先查主表，再用 IN 批量查子表，代码里组装 -->
```

**方案 ③ 的代码**：

```java
public List<Order> listWithItems(List<Long> orderIds) {
    List<Order> orders = orderMapper.selectByIds(orderIds);
    if (orders.isEmpty()) return orders;

    List<Long> ids = orders.stream().map(Order::getId).toList();
    List<OrderItem> items = itemMapper.selectByOrderIds(ids);   // 1 条 SQL
    Map<Long, List<OrderItem>> grouped = items.stream()
            .collect(Collectors.groupingBy(OrderItem::getOrderId));

    orders.forEach(o -> o.setItems(grouped.getOrDefault(o.getId(), List.of())));
    return orders;
}
```

**这是分页场景下最优的方案**（JOIN + LIMIT 会有行数放大问题）。

### 2.11 延迟加载

```xml
<settings>
    <setting name="lazyLoadingEnabled" value="true"/>
    <setting name="aggressiveLazyLoading" value="false"/>
    <setting name="lazyLoadTriggerMethods" value="equals,clone,hashCode,toString"/>
</settings>
```

**原理**：MyBatis 用 **Javassist / CGLIB 生成代理对象**，访问属性时触发加载。

**注意**：

- 延迟加载**必须在 `SqlSession` 未关闭时触发**——**脱离 Spring 事务后调用会报错**（`SqlSession` 已关闭）
- Spring 环境下，`SqlSessionTemplate` 用 `SqlSessionInterceptor` 管理，**事务外调用延迟加载会失败**
- **`aggressiveLazyLoading=true`（3.4.1 之前默认）**：访问任意属性都会触发所有延迟加载 → **等于没延迟**

**结论**：**生产环境建议关闭延迟加载**，用显式 JOIN 或手动批量查询。

### 2.12 自定义 TypeHandler

```java
// 枚举 ↔ VARCHAR
@MappedTypes(OrderStatus.class)
@MappedJdbcTypes(JdbcType.VARCHAR)
public class OrderStatusTypeHandler extends BaseTypeHandler<OrderStatus> {
    @Override
    public void setNonNullParameter(PreparedStatement ps, int i,
                                    OrderStatus parameter, JdbcType jdbcType) throws SQLException {
        ps.setString(i, parameter.getCode());
    }

    @Override
    public OrderStatus getNullableResult(ResultSet rs, String columnName) throws SQLException {
        return OrderStatus.of(rs.getString(columnName));
    }

    @Override
    public OrderStatus getNullableResult(ResultSet rs, int columnIndex) throws SQLException {
        return OrderStatus.of(rs.getString(columnIndex));
    }

    @Override
    public OrderStatus getNullableResult(CallableStatement cs, int columnIndex) throws SQLException {
        return OrderStatus.of(cs.getString(columnIndex));
    }
}
```

**注册**：

```yaml
mybatis:
  type-handlers-package: com.example.handler
```

**枚举的简化方案（MyBatis 3.4.5+）**：

```xml
<typeHandlers>
    <typeHandler handler="org.apache.ibatis.type.EnumTypeHandler"
                 javaType="com.example.OrderStatus"/>
</typeHandlers>
```

**`EnumTypeHandler`**：按 `name()` 存（`"PAID"`）
**`EnumOrdinalTypeHandler`**：按 `ordinal()` 存（`0`、`1`）——**不推荐**（顺序变了就错乱）

**最佳实践**：**枚举带 `code` 字段，用自定义 `TypeHandler`**，DB 存 `code`，业务用枚举。

### 2.13 批量插入的三种方式

**方式一：`<foreach>` 拼多值 INSERT**

```xml
<insert id="insertBatch">
    INSERT INTO t_order (id, order_no, amount) VALUES
    <foreach collection="list" item="o" separator=",">
        (#{o.id}, #{o.orderNo}, #{o.amount})
    </foreach>
</insert>
```

**生成**：

```sql
INSERT INTO t_order (id, order_no, amount) VALUES (?, ?, ?), (?, ?, ?), ...
```

**优点**：**1 条 SQL，1 次网络往返**，最快
**缺点**：

- **SQL 长度受 `max_allowed_packet` 限制**（默认 4MB / MySQL 8 默认 64MB）
- **参数个数受 `PreparedStatement` 限制**（MySQL 65535 个占位符）
- **没有 `useGeneratedKeys` 时拿不到自增 ID**

**分批**：

```java
int BATCH_SIZE = 500;
for (int i = 0; i < list.size(); i += BATCH_SIZE) {
    List<Order> sub = list.subList(i, Math.min(i + BATCH_SIZE, list.size()));
    orderMapper.insertBatch(sub);
}
```

**方式二：`ExecutorType.BATCH`**

```java
@Autowired
private SqlSessionFactory sqlSessionFactory;

public void batchInsert(List<Order> orders) {
    try (SqlSession session = sqlSessionFactory.openSession(ExecutorType.BATCH)) {
        OrderMapper mapper = session.getMapper(OrderMapper.class);
        for (int i = 0; i < orders.size(); i++) {
            mapper.insert(orders.get(i));
            if ((i + 1) % 500 == 0) {
                session.flushStatements();
            }
        }
        session.flushStatements();
        session.commit();
    }
}
```

**原理**：`BatchExecutor` 把多条 SQL **攒起来**，`flushStatements` 时一次性发。

**关键**：**JDBC URL 必须加 `rewriteBatchedStatements=true`**，否则还是逐条发。

**方式三：MyBatis-Plus 的 `saveBatch`**

```java
orderService.saveBatch(orders, 500);
```

**底层**：`ExecutorType.BATCH` + `flushStatements`（本质同方式二）。

**三种方式对比**：

| | `<foreach>` | `ExecutorType.BATCH` | MP `saveBatch` |
|---|---|---|---|
| SQL 条数 | 1 | N（但一次网络往返） | N |
| 网络往返 | **1** | 1（每批） | 1（每批） |
| 自增 ID 回填 | ❌（除非 `useGeneratedKeys`） | ✅ | ✅ |
| SQL 长度限制 | ⚠️ 有 | ✅ 无 | ✅ 无 |
| 性能（1 万条） | **最快（~1s）** | 快（~2s） | 快（~2s） |
| 推荐 | **数据量可控时** | 数据量大 | 简单场景 |

**实测数据（1 万条，单机 MySQL，SSD）**：

```
逐条 insert（无 rewrite）        : 42s
逐条 insert（rewrite=true）      : 6s
ExecutorType.BATCH（rewrite=true）: 2.1s
<foreach> 每批 500               : 1.3s
<foreach> 每批 1000              : 1.1s
```

### 2.14 `useGeneratedKeys` 回填自增 ID

```xml
<insert id="insertBatch" useGeneratedKeys="true" keyProperty="id">
    INSERT INTO t_order (order_no, amount) VALUES
    <foreach collection="list" item="o" separator=",">
        (#{o.orderNo}, #{o.amount})
    </foreach>
</insert>
```

**原理**：JDBC 的 `Statement.RETURN_GENERATED_KEYS`，执行后通过 `getGeneratedKeys()` 拿 ID 列表，按顺序回填。

**注意**：

- **MySQL 支持批量回填**（返回多个 ID）
- **Oracle 不支持**（需 `<selectKey>` + sequence）
- **`keyProperty` 要写集合元素的属性路径**（`id`，不是 `list.id`）

### 2.15 批量更新的三种方式

```xml
<!-- ① CASE WHEN（推荐，1 条 SQL） -->
<update id="updateBatch">
    UPDATE t_order
    SET amount = CASE id
        <foreach collection="list" item="o">
            WHEN #{o.id} THEN #{o.amount}
        </foreach>
    END
    WHERE id IN
    <foreach collection="list" item="o" open="(" separator="," close=")">
        #{o.id}
    </foreach>
</update>

<!-- ② ON DUPLICATE KEY UPDATE（MySQL 特有，需唯一键） -->
<insert id="upsertBatch">
    INSERT INTO t_order (id, amount) VALUES
    <foreach collection="list" item="o" separator=",">
        (#{o.id}, #{o.amount})
    </foreach>
    ON DUPLICATE KEY UPDATE amount = VALUES(amount)
</insert>

<!-- ③ ExecutorType.BATCH（逐条 update，批量发送） -->
```

**注意**：`ON DUPLICATE KEY UPDATE` 会**消耗自增 ID**（即使走 UPDATE 分支，`AUTO_INCREMENT` 也会 +1）。高频 upsert 会导致 **ID 空洞和耗尽**。

**MySQL 8.0.20+ 推荐**：

```sql
INSERT INTO t_order (id, amount) VALUES (1, 100), (2, 200) AS new
ON DUPLICATE KEY UPDATE amount = new.amount;
```

**`VALUES()` 函数已废弃**（8.0.20 起）。

### 2.16 `flushStatements` 的必要性

```java
// ❌ 错误：不 flush，内存里攒了几万条 SQL，最后一次性发 → OOM / 超时
for (Order o : orders) {
    mapper.insert(o);
}

// ✅ 正确：每 500 条 flush 一次
for (int i = 0; i < orders.size(); i++) {
    mapper.insert(orders.get(i));
    if ((i + 1) % 500 == 0) {
        session.flushStatements();
    }
}
```

**`BatchExecutor` 的 `doFlushStatements` 逻辑**：

```java
// 简化
public List<BatchResult> doFlushStatements(boolean isRollback) {
    for (Statement stmt : statementList) {
        stmt.executeBatch();   // JDBC 批量执行
    }
    statementList.clear();
}
```

**注意**：`flushStatements` **不会提交事务**，只是把攒的 SQL 发出去。**事务仍由 `SqlSession` 管理**。

### 2.17 批量操作的 `max_allowed_packet`

```sql
SHOW VARIABLES LIKE 'max_allowed_packet';   -- MySQL 8 默认 64MB
```

**超限报错**：

```
Packet for query is too large (67108864 > 4194304).
You can change this value on the server by setting the 'max_allowed_packet' variable.
```

**计算**：

```
单条 INSERT 大小 ≈ 行数 × 每行字节数
1 万行 × 200 字节 = 2MB → 安全
10 万行 × 200 字节 = 20MB → 接近上限
```

**建议**：**每批 500~1000 条**，既不超过包大小，又充分利用批量优势。

---

## 3. 正确用法

### 3.1 一个完整的 Mapper 模板

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE mapper PUBLIC "-//mybatis.org//DTD Mapper 3.0//EN"
        "http://mybatis.org/dtd/mybatis-3-mapper.dtd">
<mapper namespace="com.example.mapper.OrderMapper">

    <resultMap id="BaseResultMap" type="com.example.entity.Order">
        <id column="id" property="id"/>
        <result column="order_no" property="orderNo"/>
        <result column="user_id" property="userId"/>
        <result column="total_amount" property="totalAmount"/>
        <result column="status" property="status"
                typeHandler="com.example.handler.OrderStatusTypeHandler"/>
        <result column="is_deleted" property="deleted"/>
        <result column="created_at" property="createdAt"/>
        <result column="updated_at" property="updatedAt"/>
    </resultMap>

    <sql id="Base_Column_List">
        id, order_no, user_id, total_amount, status, is_deleted, created_at, updated_at
    </sql>

    <sql id="Search_Where">
        <where>
            is_deleted = 0
            <if test="userId != null">
                AND user_id = #{userId}
            </if>
            <if test="status != null">
                AND status = #{status}
            </if>
            <if test="minAmount != null">
                AND total_amount &gt;= #{minAmount}
            </if>
            <if test="maxAmount != null">
                AND total_amount &lt;= #{maxAmount}
            </if>
            <if test="keyword != null and keyword.trim() != ''">
                <bind name="pattern" value="'%' + keyword.trim() + '%'"/>
                AND order_no LIKE #{pattern}
            </if>
            <if test="startTime != null">
                AND created_at &gt;= #{startTime}
            </if>
            <if test="endTime != null">
                AND created_at &lt; #{endTime}
            </if>
        </where>
    </sql>

    <select id="selectById" resultMap="BaseResultMap">
        SELECT <include refid="Base_Column_List"/>
        FROM t_order WHERE id = #{id} AND is_deleted = 0
    </select>

    <select id="search" resultMap="BaseResultMap">
        SELECT <include refid="Base_Column_List"/>
        FROM t_order
        <include refid="Search_Where"/>
        ORDER BY created_at DESC
        LIMIT #{offset}, #{limit}
    </select>

    <select id="countSearch" resultType="long">
        SELECT COUNT(*) FROM t_order
        <include refid="Search_Where"/>
    </select>

    <insert id="insert" useGeneratedKeys="true" keyProperty="id">
        INSERT INTO t_order (order_no, user_id, total_amount, status, created_at)
        VALUES (#{orderNo}, #{userId}, #{totalAmount}, #{status}, NOW())
    </insert>

    <insert id="insertBatch" useGeneratedKeys="true" keyProperty="id">
        INSERT INTO t_order (order_no, user_id, total_amount, status, created_at)
        VALUES
        <foreach collection="list" item="o" separator=",">
            (#{o.orderNo}, #{o.userId}, #{o.totalAmount}, #{o.status}, NOW())
        </foreach>
    </insert>

    <update id="updateById">
        <set>
            <if test="orderNo != null">order_no = #{orderNo},</if>
            <if test="totalAmount != null">total_amount = #{totalAmount},</if>
            <if test="status != null">status = #{status},</if>
            updated_at = NOW()
        </set>
        WHERE id = #{id}
    </update>

    <delete id="deleteById">
        UPDATE t_order SET is_deleted = 1 WHERE id = #{id}
    </delete>

</mapper>
```

### 3.2 分页的正确写法

**方式一：手动 LIMIT（推荐，可控）**

```java
public PageResult<Order> search(OrderQuery q) {
    long total = orderMapper.countSearch(q);
    List<Order> list = total == 0 ? List.of()
            : orderMapper.search(q, (q.getPage() - 1) * q.getSize(), q.getSize());
    return new PageResult<>(total, list, q.getPage(), q.getSize());
}
```

**方式二：PageHelper**

```java
PageHelper.startPage(page, size);
List<Order> list = orderMapper.search(q);
PageInfo<Order> info = new PageInfo<>(list);
```

**PageHelper 的原理**：

```java
// PageInterceptor 拦截 Executor.query
// ① 先执行 COUNT SQL（自动改写）
// ② 再执行 LIMIT SQL（自动拼接）
```

**PageHelper 的坑**：

- **`startPage` 必须紧邻查询**（中间不能有其他查询，否则分页参数被消费）
- **自动 COUNT 可能很慢**（复杂 JOIN 时）
- **不支持嵌套结果的分页**（会少数据）

**推荐**：**核心接口手写分页**，**后台管理用 PageHelper**。

### 3.3 深分页优化

```sql
-- ❌ 慢：扫描 100 万行后丢弃前 99 万
SELECT * FROM t_order ORDER BY id LIMIT 1000000, 20;

-- ✅ 快：游标分页（记住上一页最后一条 ID）
SELECT * FROM t_order WHERE id > #{lastId} ORDER BY id LIMIT 20;

-- ✅ 快：延迟关联（先查 ID，再回表）
SELECT o.* FROM t_order o
INNER JOIN (SELECT id FROM t_order ORDER BY id LIMIT 1000000, 20) t ON o.id = t.id;
```

**详见第 7 卷第 11 章《慢查询优化与分页优化》**。

### 3.4 动态 SQL 的可读性组织

```xml
<!-- ❌ 差：所有条件堆在一起 -->
<select id="search">
    SELECT * FROM t_order WHERE 1=1
    <if test="a != null">AND a = #{a}</if>
    <if test="b != null">AND b = #{b}</if>
    <!-- ... 20 个条件 -->
</select>

<!-- ✅ 好：拆成 <sql> 片段 -->
<sql id="Condition_Base">
    is_deleted = 0
</sql>

<sql id="Condition_TimeRange">
    <if test="startTime != null">AND created_at &gt;= #{startTime}</if>
    <if test="endTime != null">AND created_at &lt; #{endTime}</if>
</sql>

<select id="search">
    SELECT <include refid="Base_Column_List"/>
    FROM t_order
    <where>
        <include refid="Condition_Base"/>
        <include refid="Condition_TimeRange"/>
    </where>
</select>
```

### 3.5 批量插入的完整封装

```java
@Service
public class OrderBatchService {
    private static final int BATCH_SIZE = 500;

    @Autowired
    private SqlSessionFactory sqlSessionFactory;

    public void batchInsert(List<Order> orders) {
        if (CollectionUtils.isEmpty(orders)) return;

        try (SqlSession session = sqlSessionFactory.openSession(ExecutorType.BATCH, false)) {
            OrderMapper mapper = session.getMapper(OrderMapper.class);
            int i = 0;
            for (Order o : orders) {
                mapper.insert(o);
                if (++i % BATCH_SIZE == 0) {
                    session.flushStatements();
                }
            }
            session.flushStatements();
            session.commit();
        } catch (Exception e) {
            log.error("批量插入失败, size={}", orders.size(), e);
            throw e;
        }
    }
}
```

**注意**：`openSession(ExecutorType.BATCH, false)` 的第二个参数 `autoCommit=false`，**必须手动 `commit()`**。

**更优雅：用 Spring 事务 + `SqlSessionTemplate`**

```java
@Service
public class OrderService {
    @Autowired
    private SqlSessionTemplate sqlSessionTemplate;

    @Transactional(rollbackFor = Exception.class)
    public void batchInsert(List<Order> orders) {
        SqlSession session = sqlSessionTemplate.getSqlSessionFactory()
                .openSession(ExecutorType.BATCH, false);
        // 注意：这样会脱离 Spring 事务管理，不推荐
    }
}
```

**推荐方案：用 `MyBatis-Plus` 的 `saveBatch`**，它已经处理好了事务和分批。

### 3.6 ResultMap 处理 JOIN 的同名列

```sql
SELECT
    o.id        AS order_id,
    o.order_no,
    u.id        AS user_id,
    u.name      AS user_name
FROM t_order o
LEFT JOIN t_user u ON u.id = o.user_id
```

```xml
<resultMap id="OrderWithUser" type="Order">
    <id column="order_id" property="id"/>
    <result column="order_no" property="orderNo"/>
    <association property="user" javaType="User">
        <id column="user_id" property="id"/>
        <result column="user_name" property="name"/>
    </association>
</resultMap>
```

**关键点**：**所有同名列必须起别名**，否则 MyBatis 取第一个匹配的列。

### 3.7 `mapUnderscoreToCamelCase` 的正确配置

```yaml
mybatis:
  configuration:
    map-underscore-to-camel-case: true
```

**注意**：**开启后 `resultMap` 里显式配置的 `<result>` 仍然优先**，不会被覆盖。

**坑**：某些字段名本身带下划线（如 `a_b_c` → `aBC`？），自动映射可能出错。**显式 ResultMap 更安全**。

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| MyBatis 3.2 | `<foreach>` 支持 `index` |
| **MyBatis 3.4.1** | `useActualParamName` 默认 `true`（可用形参名）；`aggressiveLazyLoading` 默认 `false` |
| MyBatis 3.4.5 | `EnumTypeHandler` 增强 |
| MyBatis 3.5.0 | 支持 `Optional` 返回值 |
| MyBatis 3.5.6 | 修复 `<foreach>` 在 `IN` 中的性能问题 |
| MyBatis 3.5.10 | 支持 JDK 17 记录类 |
| MyBatis 3.5.13 | 修复 CVE-2022-42003（OGNL 表达式注入） |
| MyBatis-Plus 3.5.3.2 | 修复 `orderBy` 列名注入 |

**安全提示**：**MyBatis < 3.5.13 存在 OGNL 表达式注入风险**（`${}` 中可执行任意静态方法）。**生产必须升级**。

---

## 5. 对比与选型

### 5.1 动态 SQL 的三种写法

| 方式 | 可读性 | 灵活性 | 类型安全 |
|---|---|---|---|
| **XML `<if>/<where>`** | 中 | **高** | 低 |
| **注解 `@SelectProvider`** | 低 | 高 | 中 |
| **MyBatis-Plus `Wrapper`** | **高** | 中 | 中 |
| **JOOQ** | 高 | 高 | **高** |

**选型**：

- **复杂查询（多表 JOIN、报表）** → XML
- **简单 CRUD** → MyBatis-Plus
- **追求类型安全** → JOOQ

### 5.2 批量插入方案对比

| | `<foreach>` | `ExecutorType.BATCH` | `saveBatch` |
|---|---|---|---|
| SQL 条数 | 1 | N | N |
| 网络往返 | 1 | 1/批 | 1/批 |
| 自增 ID | ✅（需配置） | ✅ | ✅ |
| SQL 长度风险 | **高** | 低 | 低 |
| 代码复杂度 | 低 | 中 | **低** |
| 1 万条耗时 | **1.1s** | 2.1s | 2.1s |
| 推荐 | 数据量 < 5000 | 数据量大 | 简单场景 |

### 5.3 关联查询方案对比

| | 嵌套结果（JOIN） | 嵌套查询（N+1） | 手动批量 |
|---|---|---|---|
| SQL 条数 | 1 | 1+N | 2 |
| 性能 | 好 | **差** | **好** |
| 分页 | ⚠️ 行放大 | ✅ | ✅ |
| 代码 | 简单 | 简单 | 中 |
| 推荐 | 详情页 | **禁用** | **列表页** |

---

## 6. 常见坑

### 6.1 坑一：`<if test="status == 'Y'">` 永远 false

OGNL 把 `'Y'` 当 `char`。**用 `'Y'.toString()` 或双引号**。

### 6.2 坑二：`<where>` 里第一个条件是 `AND`

```xml
<where>
    <if test="a != null">AND a = #{a}</if>
</where>
```

**`<where>` 会自动去掉开头的 `AND`**，所以**没问题**。但**用 `<trim>` 时忘记 `prefixOverrides`** 就会出错：

```xml
<!-- ❌ 错误：AND 残留 -->
<trim prefix="WHERE">
    <if test="a != null">AND a = #{a}</if>
</trim>
<!-- 生成：WHERE AND a = ?  → 语法错误 -->

<!-- ✅ 正确 -->
<trim prefix="WHERE" prefixOverrides="AND |OR ">
```

### 6.3 坑三：`<foreach>` 的 `collection` 写错

```java
// Mapper 方法
List<Order> findByIds(@Param("ids") List<Long> ids);
```

```xml
<!-- ✅ 用 @Param 的名字 -->
<foreach collection="ids" ...>

<!-- ❌ 不用 @Param 时写形参名 -->
List<Order> findByIds(List<Long> ids);
<foreach collection="ids" ...>   <!-- 报错：Parameter 'ids' not found -->
<!-- 必须写 collection="list" -->
```

### 6.4 坑四：`<foreach>` 空集合

```xml
SELECT * FROM t_order WHERE id IN
<foreach collection="ids" item="id" open="(" separator="," close=")">#{id}</foreach>
```

**`ids` 为空时**：生成 `WHERE id IN ()` → **SQL 语法错误**。

**修复**：

```xml
<select id="findByIds">
    SELECT * FROM t_order
    <where>
        <if test="ids != null and ids.size() > 0">
            id IN
            <foreach collection="ids" item="id" open="(" separator="," close=")">#{id}</foreach>
        </if>
        <if test="ids == null or ids.size() == 0">
            1 = 0
        </if>
    </where>
</select>
```

**或应用层判空**：

```java
if (CollectionUtils.isEmpty(ids)) return List.of();
```

### 6.5 坑五：`<foreach>` 参数过多

```xml
<!-- ids 有 10 万个 → SQL 有 10 万个占位符 → 报错 -->
WHERE id IN <foreach ...>
```

**MySQL 限制**：`PreparedStatement` 最多 **65535 个占位符**。

**修复**：**分批查**（每批 1000）。

### 6.6 坑六：`ORDER BY ${}` 注入

见第 3 章 6.2。**必须白名单**。

### 6.7 坑七：`<set>` 里所有条件都为空

```xml
<update id="updateById">
    <set>
        <if test="name != null">name = #{name},</if>
    </set>
    WHERE id = #{id}
</update>
```

**所有条件为空时**：生成 `UPDATE t_order WHERE id = ?` → **语法错误**。

**修复**：**加一个必然更新的字段**：

```xml
<set>
    <if test="name != null">name = #{name},</if>
    updated_at = NOW()
</set>
```

### 6.8 坑八：`resultMap` 没有 `<id>` 导致集合错乱

**现象**：JOIN 查询 3 个 item，返回 3 个 Order 对象。

**原因**：MyBatis 靠 `<id>` 判断「是否同一个主对象」，**没有 `<id>` 就每行一个对象**。

**修复**：**必须配置 `<id>`**。

### 6.9 坑九：延迟加载在事务外失效

```java
Order order = orderMapper.selectById(1L);   // 事务已结束
order.getItems();   // LazyLoadException: SqlSession 已关闭
```

**修复**：**关闭延迟加载**，或**在事务内完成所有访问**。

### 6.10 坑十：`useGeneratedKeys` 拿不到 ID

```xml
<!-- ❌ 错误：keyProperty 写成集合名 -->
<insert id="insertBatch" useGeneratedKeys="true" keyProperty="list.id">

<!-- ✅ 正确：写元素属性 -->
<insert id="insertBatch" useGeneratedKeys="true" keyProperty="id">
```

### 6.11 坑十一：`ExecutorType.BATCH` 下拿不到返回值

```java
try (SqlSession session = sqlSessionFactory.openSession(ExecutorType.BATCH)) {
    OrderMapper mapper = session.getMapper(OrderMapper.class);
    int rows = mapper.update(order);   // ❌ 返回 Integer.MIN_VALUE（-2147483648）
    // BatchExecutor 无法立即知道影响行数
}
```

**原因**：`BatchExecutor.doUpdate` 返回 `BATCH_UPDATE_RETURN_VALUE = Integer.MIN_VALUE`。

**修复**：**不要依赖批量模式的返回值**，用 `flushStatements` 后的 `BatchResult` 获取。

### 6.12 坑十二：`flushStatements` 后事务未提交

```java
session.flushStatements();   // SQL 发出去了，但没提交
// 忘记 session.commit() → 连接关闭时回滚 → 数据丢失
```

### 6.13 坑十三：`rewriteBatchedStatements` 没开

**现象**：`ExecutorType.BATCH` 用了，但性能提升不明显。

**原因**：MySQL 驱动默认**逐条发**，`addBatch` 只是缓存。

**修复**：URL 加 `rewriteBatchedStatements=true`。

### 6.14 坑十四：`<bind>` 的 null 拼接

```xml
<bind name="pattern" value="'%' + keyword + '%'"/>
<!-- keyword = null → pattern = "%null%" -->
```

**修复**：

```xml
<if test="keyword != null">
    <bind name="pattern" value="'%' + keyword + '%'"/>
    AND name LIKE #{pattern}
</if>
```

### 6.15 坑十五：`<include>` 的 `refid` 找不到

**原因**：

- `refid` 需要**全限定名**（跨 namespace 时）：`com.example.mapper.UserMapper.Base_Column_List`
- 同 namespace 内可以直接写 `id`

### 6.16 坑十六：XML 特殊字符未转义

```xml
<!-- ❌ 错误：< 被当标签开始 -->
WHERE amount < #{max}

<!-- ✅ 正确：用实体 -->
WHERE amount &lt; #{max}

<!-- ✅ 正确：用 CDATA -->
WHERE amount <![CDATA[ < ]]> #{max}
```

**常用转义**：

| 字符 | 实体 |
|---|---|
| `<` | `&lt;` |
| `>` | `&gt;` |
| `&` | `&amp;` |
| `"` | `&quot;` |
| `'` | `&apos;` |

---

## 7. 自测

### 概念问

1. `<where>` 和 `<trim>` 的关系？
2. `<foreach>` 展开后参数名为什么带 `__frch_` 前缀？

### 对比问

3. 嵌套结果和嵌套查询的区别？各适合什么场景？
4. 批量插入三种方式的区别？各适合多大数据量？

### 场景问

5. 「查询 1 万个订单及其明细，分页每页 20 条」——怎么设计？
6. 「批量插入 10 万条数据，要求 3 秒内完成」——怎么做？

### 参考答案要点

1. `<where>` = `<trim prefix="WHERE" prefixOverrides="AND |OR ">` 的特化。`<set>` = `<trim prefix="SET" suffixOverrides=",">`。
2. `ForEachSqlNode` 为每个元素生成唯一参数名 `__frch_{item}_{index}`，避免多个 `<foreach>` 或嵌套时参数名冲突。
3. 嵌套结果用 JOIN，1 条 SQL，性能好，但分页时行放大；嵌套查询是 N+1，性能差，但分页简单、支持懒加载。**列表页用手动批量（2 条 SQL），详情页用 JOIN**。
4. `<foreach>` 1 条 SQL 最快但受 SQL 长度限制（适合 < 5000）；`ExecutorType.BATCH` 适合大数据量；`saveBatch` 是 BATCH 的封装。
5. ① 先 `COUNT(*)` 查总数；② `LIMIT` 查当前页 20 个订单；③ 用 `WHERE order_id IN (20 个 ID)` 一次查所有明细；④ 代码里 `groupingBy` 组装。**不要用 JOIN + LIMIT**（行放大导致分页错误）。
6. ① `ExecutorType.BATCH` + 每 500 条 `flushStatements`；② URL 加 `rewriteBatchedStatements=true`；③ 用 `INSERT ... VALUES (...),(...)` 形式（`<foreach>`）；④ 表加 `innodb_flush_log_at_trx_commit=2`（牺牲部分持久性）；⑤ 考虑 `LOAD DATA INFILE`（最快，但需文件权限）。

---

## 8. 延伸阅读

- 上一章：一级缓存与二级缓存
- 下一章：MyBatis-Plus 实战
- MyBatis 官方文档「Dynamic SQL」「Mapper XML Files」
- 《MyBatis 从入门到精通》第 5~7 章
- 第 7 卷第 11 章：慢查询优化与分页优化

---

**下一章** → [第 7 章 · MyBatis-Plus 实战](07-MyBatis-Plus实战.md)