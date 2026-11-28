# 业务逻辑层 · 不可变数据与 DTO 契约

**本文档引用的文件**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)
- [第2卷/01-类与对象.md](../../../Java/手册/第2卷-面向对象与常用类/01-类与对象.md)(L980-L1016)
- [第2卷/02-封装与访问控制.md](../../../Java/手册/第2卷-面向对象与常用类/02-封装与访问控制.md)(L422-L517)
- [第2卷/05-Object契约.md](../../../Java/手册/第2卷-面向对象与常用类/05-Object契约.md)(L85-L97)
- [第2卷/06-字符串不可变性与常量池.md](../../../Java/手册/第2卷-面向对象与常用类/06-字符串不可变性与常量池.md)(L88-L146)
- [第2卷/12-本卷通关与易错点总表.md](../../../Java/手册/第2卷-面向对象与常用类/12-本卷通关与易错点总表.md)(L2107-L2125)
- [第2卷/00-本卷导读.md](../../../Java/手册/第2卷-面向对象与常用类/00-本卷导读.md)(L61-L77)
- [Java后端学习规划.md](../../../Java/Java后端学习规划.md)(L60-L69)

> **证据边界说明**：已在仓库根目录与 `Java/` 全量检索 `*.java`、`pom.xml`、`build.gradle`、`*.sql`，均不存在（`find` 结果为空）。本仓库是纯 Markdown 知识仓库，不存在 `domain/`、`model/`、`entity/`、`dto/`、`repository/` 等代码包，也没有任何 DDL。因此本文所述「不可变数据与 DTO 契约」是**手册正文所定义的数据契约规范**，其条款、示例与限制条件全部可回溯到下列 Markdown 正文的段落；本文不虚构任何实体类、表结构或分层代码。

## 目录
1. [简介](#简介)
2. [项目结构概述](#项目结构概述)
3. [核心应用服务](#核心应用服务)
4. [架构概览](#架构概览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能考虑](#性能考虑)
8. [故障排除指南](#故障排除指南)
9. [结论](#结论)

## **简介**

「不可变数据与 DTO 契约」是第 2 卷中围绕**值语义数据载体**形成的一整套约束集：用什么语法声明（`record`）、哪些字段能进载体（组件）、字段如何校验与规范化（紧凑构造方法）、集合与可变对象如何隔离（防御性复制）、三方法如何保证一致（编译器生成）、跨框架边界如何序列化（Jackson / MyBatis / JWS 序列化）、哪些角色**不能**用它承担（JPA 实体、需要 setter 的 bean）。

- **契约定位**：手册把 `record` 定义为「**透明的不可变数据载体**」——一行声明即由编译器生成全参构造方法、访问器、`equals`/`hashCode`/`toString`；它显式**不是**「简化的 JavaBean」：`record` 是 `final` 的、字段是 `private final` 的、没有 setter。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L3-L6)
- **要解决的问题**：手写值对象约 50 行中有 45 行是「必须写但没信息量」的样板，且容易漏 `hashCode`、`toString` 漏字段、加一个字段要改 5 处、意图不可见。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L22-L62)
- **DTO 侧的核心产出指标**：第 2 卷导读把第 8 章的过关标准明确写成「能用 `record` 替代 80% 的 DTO」，学习规划第 4 周的掌握标准则是「能用 `Record` 定义一个 DTO」。来源：[00-本卷导读.md](../../../Java/手册/第2卷-面向对象与常用类/00-本卷导读.md)(L61-L77)、[Java后端学习规划.md](../../../Java/Java后端学习规划.md)(L60-L69)
- **与分层规范的衔接**：规划在第 27 周把 `Entity / DTO / VO / BO` 的区别与转换、避免 Entity 直接暴露给前端列为分层规范条目，本文的载体契约即为其中「DTO/VO 用不可变载体表达」这一侧的落地依据。来源：[Java后端学习规划.md](../../../Java/Java后端学习规划.md)(L290-L296)

**本节来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L1-L94)
- [第2卷/00-本卷导读.md](../../../Java/手册/第2卷-面向对象与常用类/00-本卷导读.md)(L61-L77)

## **项目结构概述**

该契约在仓库中的落点不是代码包，而是第 2 卷内 4 个正文章节 + 1 个验收总表，各自承担契约的一个侧面。

```mermaid
graph TB
  V2["Java/手册/第2卷-面向对象与常用类/"]

  V2 --> C1["01-类与对象.md<br/>final 语义 + 手写不可变对象范式"]
  V2 --> C2["02-封装与访问控制.md<br/>字段 private / 集合防御性复制"]
  V2 --> C5["05-Object契约.md<br/>equals-hashCode-toString 五条契约"]
  V2 --> C6["06-字符串不可变性与常量池.md<br/>不可变范本 String"]
  V2 --> C8["08-Record与不可变数据.md<br/>契约主体：载体语法与限制"]
  V2 --> C12["12-本卷通关与易错点总表.md<br/>15 个坑验收 + PayResponse 样例"]

  C1 --> C8
  C2 --> C8
  C5 --> C8
  C6 --> C8
  C8 --> C12
```

**图示来源**
- [第2卷/00-本卷导读.md](../../../Java/手册/第2卷-面向对象与常用类/00-本卷导读.md)(L61-L77)
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L10-L18)

契约主体章（第 8 章）共 1,920 行，内部按手册统一骨架排布，可视为该契约的目录索引：

| 章内小节 | 契约职责 |
|---|---|
| 1 它解决什么问题 | 手写值对象的成本、不可变的五类收益场景 |
| 2 核心原理 | 组件与编译器生成物、六条规则、构造方法、访问器、三方法、继承、序列化 |
| 3 正确用法 | 适用场景表、DTO 标准写法、多返回值、ADT、值对象、复合 Map key、JSON、MyBatis、防御性复制 |
| 4 版本对照 | JDK 14 预览 → 16 正式 → 17 `sealed` → 21 记录模式 |
| 5 对比与选型 | `record` vs 普通类 vs Lombok、vs `enum`、vs `Map`、vs JPA 实体 |
| 6 常见坑 | 15 条违约场景与修法 |
| 7 自测 | 概念问 / 对比问 / 场景问（含三层迁移检查清单） |

**本节来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L1-L94)、(L787-L904)
- [第2卷/00-本卷导读.md](../../../Java/手册/第2卷-面向对象与常用类/00-本卷导读.md)(L61-L77)

## **核心应用服务**

### 服务一：载体声明与编译器代劳（`record` 语法层）

契约的第一层是「声明即约定」。`record Point(int x, int y) { }` 中的 `x`、`y` 是**组件（component）**而不是字段，编译器依据组件生成六项内容：`private final` 字段、规范构造方法、访问器 `x()`/`y()`、`equals`、`hashCode`、`toString`。访问器刻意使用 `x()` 而非 `getX()`，因为 `record` 不是 JavaBean。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L100-L125)

反编译后的等价形态给出了六条硬约束的成因：

```java
public final class Point extends java.lang.Record {
    private final int x;
    private final int y;
    public Point(int x, int y) { this.x = x; this.y = y; }
    public int x() { return this.x; }
    public int y() { return this.y; }
    // equals: o instanceof Point p && p.x == this.x && p.y == this.y
    // hashCode / toString: invokedynamic -> ObjectMethods.bootstrap
}
```

- **`final class`**：不能被继承；**`extends java.lang.Record`**：不能再 `extends` 其他类
- **`equals` 用 `instanceof`**：因为 `record` 是 `final`，不存在子类对称性问题
- **`hashCode`/`toString` 用 `invokedynamic` + `ObjectMethods`**：性能优于手写 `Objects.hash`

来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L127-L173)

**六条规则**（契约的可判定部分，L175-L195）：

| 规则 | 说明 |
|---|---|
| ① 隐式 `final` | 不能被继承 |
| ② 隐式继承 `java.lang.Record` | 不能 `extends` 其他类 |
| ③ 组件隐式 `private final` | 不可变 |
| ④ 不能声明组件以外的实例字段 | 只能有静态字段 |
| ⑤ 可以 `implements` 接口 | 支持多态 |
| ⑥ 可以声明额外方法 | 但不能改组件值 |

规则 ④ 的理由被明确写出：`record` 的语义是「所有状态都由组件构成」，额外实例字段会让 `equals`/`hashCode`/`toString` 与真实状态不一致，破坏「透明性」。

**本节来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L100-L195)

### 服务二：入参校验与规范化（构造方法层）

契约要求**校验与规范化发生在构造期**，而不是散落在 getter 或调用方：

1. **规范构造方法**：参数列表必须与组件完全一致，且**必须给所有字段赋值**（编译器检查）。
2. **紧凑构造方法**（JDK 16+）：`public Range { }`，不写参数列表、不能给字段赋值，但**可以对参数赋值**——参数是局部变量，改完由编译器用改后的值生成赋值。
3. 三种构造方法（默认 / 显式规范 / 紧凑）中，手册标注紧凑构造方法为推荐写法。

```java
public record User(String name, String email) {
    public User {
        email = email == null ? "" : email.toLowerCase();    // 构造时规范化
    }
}
```

反例是「在自定义访问器里规范化」：`equals`/`hashCode`/`toString` 使用**字段原值**而非访问器返回值，会出现 `u1.email()` 与 `u2.email()` 都是 `"a@x.com"` 但 `u1.equals(u2)` 为 `false` 的困惑。契约结论一句话：**规范化逻辑放构造方法，访问器保持「纯读取」**。

来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L197-L338)、(L952-L970)

### 服务三：值对象与 DTO 的标准写法

手册给出请求/响应两类 DTO 的参考实现，并把收益落到工程效果上：

```java
// 请求 DTO
public record CreateOrderRequest(
        @NotNull Long userId,
        @NotEmpty List<OrderItem> items,
        @NotNull BigDecimal totalAmount
) {
    public CreateOrderRequest {
        items = List.copyOf(items);        // 防御性复制
    }
}

// 响应 DTO
public record OrderResponse(Long id, String orderNo, BigDecimal amount,
                            OrderStatus status, LocalDateTime createdAt) {
    public static OrderResponse from(Order order) { /* 静态工厂 */ }
}
```

- **不可变**：Controller 拿到的请求对象不能被下游改
- **`List.copyOf`**：防止调用方修改 list
- **`toString` 自动**：日志直接打；**`equals` 自动**：测试断言方便
- **校验注解位置**：`@NotNull` 等放在**组件**上，会传播到字段、构造参数、访问器

值对象侧的参考实现是 `Money`：紧凑构造方法内做 `Objects.requireNonNull` 与精度校验，`add`/`multiply` 返回新对象，跨币种相加抛 `IllegalArgumentException`。手册给出的成本对比是「`Money` 手写要 80+ 行，`record` 只需 20 行」，并据此论证「成本降低 → 用的人变多 → 代码质量提升」。

来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L470-L527)、(L613-L644)

### 服务四：不可变对象的手写基线（无 `record` 时的等价契约）

在 `record` 之前（或必须用普通类时），契约由五条手写规则表达，与 `record` 的生成结果同构：

```java
public final class Money {                        // ① final 类
    private final BigDecimal amount;              // ② final 字段
    private final String currency;

    public Money(BigDecimal amount, String currency) {
        this.amount = Objects.requireNonNull(amount);
        this.currency = Objects.requireNonNull(currency);
    }
    // ③ 不提供 setter
    public Money add(Money other) {               // ④ 修改操作返回新对象
        if (!this.currency.equals(other.currency)) throw new IllegalArgumentException("币种不同");
        return new Money(this.amount.add(other.amount), this.currency);
    }
    public BigDecimal getAmount() { return amount; }   // ⑤ 不可变类型可直接返回
}
```

配套的两条封装规则同样属于该契约：类设计「字段一律 `private`、能不提供 setter 就不提供、集合字段要防御性复制、可变对象字段也要防御性复制」；以及「`final` 引用不等于不可变」——`final List<String> list` 仍可 `list.add(...)`，真正不可变要靠 `List.of()` / `List.copyOf()` / `Collections.unmodifiableList()`。

**本节来源**
- [第2卷/01-类与对象.md](../../../Java/手册/第2卷-面向对象与常用类/01-类与对象.md)(L980-L1016)、(L1263-L1275)
- [第2卷/02-封装与访问控制.md](../../../Java/手册/第2卷-面向对象与常用类/02-封装与访问控制.md)(L422-L517)、(L740-L751)

### 服务五：序列化与框架边界契约

| 边界 | 契约要点 |
|---|---|
| Java 序列化 | `record` 反序列化**必须调用规范构造方法**，因此构造期校验一定执行，无法用字节流伪造非法状态；不能自定义 `readObject`/`writeObject`，不能实现 `Externalizable` |
| `serialVersionUID` | 显式声明**会被忽略**，实际用基于组件自动计算的值；改组件即视为不同类型 |
| Jackson | 2.12+ 原生支持并走规范构造方法；旧版需 `jackson-module-parameter-names` + 编译期 `-parameters`；`LocalDate` 需 `jackson-datatype-jsr310`；字段名映射用组件上的 `@JsonProperty` |
| MyBatis | 3.5.x 起支持 `record` 作查询结果；需参数名与列名匹配并开启 `-parameters`，更稳妥用 `resultMap` + `<constructor>` |
| JPA | **不能做实体**（需要无参构造、非 `final` 类、可变字段以支持延迟加载代理）；JPA 2.2 / Hibernate 6 同样不支持，但**支持 `record` 做投影 DTO** |
| Spring | 支持 `record` 做 Bean（单构造方法自动注入），但不能用 `@Autowired` 字段注入 |

来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L418-L449)、(L669-L732)、(L881-L904)、(L1026-L1038)、(L1092-L1101)

## **架构概览**

契约在「一次请求」链路上的作用位置，按手册第 8 章场景问 Q6 的三层迁移检查清单还原：

```mermaid
graph TD
  CLIENT[客户端] --> CTRL["Controller 层<br/>CreateOrderRequest (record, @Valid)"]
  CTRL --> SVC["Service 层<br/>OrderService (record 构造注入)"]
  SVC --> MAPPER["Mapper 层<br/>OrderRecord (resultMap constructor 映射)"]
  MAPPER --> DB[(数据库)]
  SVC --> RESP["OrderResponse (record)"]
  RESP --> CLIENT
  SVC --> CACHE["缓存<br/>record implements Serializable"]

  CTRL -.-> R1["约束：Jackson 2.12+ / 注解放组件 / List.copyOf"]
  SVC -.-> R2["约束：字段 final 不能字段注入 / 不能有可变状态"]
  MAPPER -.-> R3["约束：-parameters 或显式 resultMap / 列序匹配组件序"]
  CACHE -.-> R4["约束：序列化走构造方法 / serialVersionUID 被忽略"]
```

**图示来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L1570-L1690)

契约的判定流程（决定「这个类型能不能用 `record` 表达」）：

```mermaid
flowchart TD
  S[开始：一个数据载体] --> A{需要无参构造或 setter?}
  A -->|是| N1[用普通类 / Lombok]
  A -->|否| B{需要被继承?}
  B -->|是| N1
  B -->|否| C{是 JPA 实体?}
  C -->|是| N2[普通类做实体，record 只做投影 DTO]
  C -->|否| D{含数组组件?}
  D -->|是| E[改用 List 组件]
  D -->|否| F{含可变对象或集合组件?}
  F -->|是| G[紧凑构造方法里 List.copyOf / 逐元素复制]
  F -->|否| H[直接 record]
  E --> H
  G --> H
  H --> I{含敏感字段?}
  I -->|是| J[覆盖 toString 做脱敏]
  I -->|否| K[完成]
  J --> K
```

**图示来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L455-L468)、(L881-L904)、(L936-L946)、(L734-L783)、(L980-L998)

## **详细组件分析**

### 组件一：`record` 生成物与三方法一致性

```mermaid
classDiagram
  class java_lang_Record
  class Point {
    -int x
    -int y
    +Point(int x, int y)
    +int x()
    +int y()
    +boolean equals(Object o)
    +int hashCode()
    +String toString()
  }
  java_lang_Record <|-- Point
```

- `equals`：**所有组件都相等**才相等；`hashCode` 基于所有组件，经 `invokedynamic` 由 `ObjectMethods` 生成，比 `Objects.hash(a, b)` 少一次数组分配与装箱
- `toString` 格式为 `类名[字段1=值1, 字段2=值2]`，是 `[]` 而非常见的 `{}`
- **数组组件是契约禁区**：生成的 `equals` 对数组用 `==`（引用比较）而非 `Arrays.equals`，因此 `new Tags(new String[]{"a"}).equals(new Tags(new String[]{"a"}))` 为 `false`；修法是改用 `List` 组件并在构造方法内 `List.copyOf`

`record` 在此同时充当 `Object` 契约的**兜底实现**：`equals` 五条契约（自反、对称、传递、一致、非空）是 `HashMap`、`HashSet`、`List.contains`、`Stream.distinct` 的共同依赖，而「新增字段忘记在 `equals` 里比较」这类坑的官方防护建议就是「加单元测试，或直接用 `record`」。第 5 章进一步把 `record` 列为「现代首选」写法，并说明只允许「收紧」语义、不能引入可变状态。

```mermaid
sequenceDiagram
  participant C as 调用方
  participant R as record 实例
  participant M as ObjectMethods
  C->>R: new Tags(List.of("a","b"))
  R->>R: 紧凑构造方法：List.copyOf 规范化
  C->>R: equals(other)
  R->>R: instanceof + 逐组件比较
  C->>R: hashCode()
  R->>M: invokedynamic bootstrap
  M-->>R: 基于全部组件的哈希
  C->>R: toString()
  R-->>C: Tags[values=[a, b]]
```

**图示来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L127-L173)、(L340-L390)
- [第2卷/05-Object契约.md](../../../Java/手册/第2卷-面向对象与常用类/05-Object契约.md)(L85-L97)、(L551-L600)

**本节来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L127-L173)、(L340-L390)、(L936-L946)
- [第2卷/05-Object契约.md](../../../Java/手册/第2卷-面向对象与常用类/05-Object契约.md)(L85-L97)、(L930-L944)

### 组件二：防御性复制与「对象图不可变」边界

契约中最容易被误解的一条：**`record` 只保证「引用不可变」，不保证「对象图不可变」**。

```java
public record Team(String name, List<Member> members) { }

List<Member> list = new ArrayList<>(List.of(new Member("a")));
Team t = new Team("team", list);
list.add(new Member("b"));        // ⚠️ 外部 list 变了，record 内部也变了
t.members().add(new Member("c")); // ⚠️ 直接改内部 list
```

两级修法：

1. **构造时复制**：`members = List.copyOf(members);` —— 外部改动不再影响内部，且访问器返回的是不可变 list，`t.members().add(...)` 抛 `UnsupportedOperationException`
2. **元素级复制**：`members.stream().map(Member::copy).toList()`，或让 `Member` 本身是 `record`（手册标注为推荐）

边界条件：`List.copyOf` 不允许 `null` 元素，`new Team(Arrays.asList("a", null))` 会 NPE；需要容忍 `null` 时改用 `Collections.unmodifiableList(new ArrayList<>(members))`。

同一规则在封装章以「坑 2：返回内部集合的引用」出现：`getItems()` 直接 `return items;` 会让外部 `leaked.clear()` 清空内部状态，修法是 `List.copyOf(items)` 或 `Collections.unmodifiableList(items)`。

**本节来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L734-L783)、(L1049-L1069)
- [第2卷/02-封装与访问控制.md](../../../Java/手册/第2卷-面向对象与常用类/02-封装与访问控制.md)(L483-L517)、(L740-L751)

### 组件三：不可变性的收益来源与 JDK 层证据

契约之所以把不可变作为默认，依据是五类场景的对比：多线程共享（免加锁）、`Map` key / `Set` 元素（哈希恒定）、方法返回值（安全传递）、缓存（不会失效）、调试（状态固定易复现）。手册同时指出 JDK 8 用 `java.time` 取代可变的 `Date` 正是这一逻辑的结果。

`String` 是该契约在 JDK 内部的实证样本：

- 若 `String` 可变，将出现「无法安全共享、线程不安全、`hashCode` 不能缓存、不能做 `Map` key」四个后果
- JDK 9+ 的 Compact Strings 把内部结构改为 `byte[] value` + `byte coder`（`0`=LATIN1 每字符 1 字节，`1`=UTF16 每字符 2 字节），纯 ASCII 字符串内存减半；`hash` 字段仍是缓存的哈希值
- `hashCode` 采用「`h == 0 && value.length > 0` 才算并缓存」的懒计算，**因为不可变所以永远有效**；可变的 `StringBuilder` 则不缓存、每次重算——这正是 `String` 适合做 `HashMap` key 的原因之一

通关总表把这条链收束成一句设计原则：可变对象做 key 会导致「对象还在 `HashMap` 里但永远访问不到」的内存泄漏，因此「`Money` 设计成 `final` + `final` 字段——**值对象必须不可变**」。

**本节来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L82-L94)
- [第2卷/06-字符串不可变性与常量池.md](../../../Java/手册/第2卷-面向对象与常用类/06-字符串不可变性与常量池.md)(L20-L58)、(L88-L146)、(L347-L368)
- [第2卷/12-本卷通关与易错点总表.md](../../../Java/手册/第2卷-面向对象与常用类/12-本卷通关与易错点总表.md)(L450-L467)

### 组件四：`sealed` + `record` 的代数数据契约

契约的多态侧由「密封接口定义和类型 + `record` 定义积类型 + 穷尽 `switch`」构成：

```java
public sealed interface Expr permits Num, Add, Mul, Neg { }
public record Num(double value) implements Expr { }
public record Add(Expr left, Expr right) implements Expr { }

public static double eval(Expr e) {
    return switch (e) {
        case Num n -> n.value();
        case Add a -> eval(a.left()) + eval(a.right());
        // ... 无 default
    };
}
```

- **加实现即编译报错**：新增 `Div` 后所有 `switch` 立刻报 "the switch expression does not cover all possible input values"，强制处理新情况——手册明确这是 `if-else` 与继承无法提供的安全保障
- **记录模式（JDK 21 正式）**支持解构与嵌套解构：`case Add(Num(var a), Num(var b)) -> a + b;`

同一模式在验收层被用于 API 响应体契约：`PayResponse<T>` 以 `record` 承载 `success / code / message / action / details / traceId / data`，并用 `ok` / `fail` 两个静态工厂构造，错误码枚举提供用户可见文案与建议行为。

```mermaid
classDiagram
  class Expr {
    <<sealed interface>>
  }
  class Num {
    +double value()
  }
  class Add {
    +Expr left()
    +Expr right()
  }
  class Mul {
    +Expr left()
    +Expr right()
  }
  Expr <|.. Num
  Expr <|.. Add
  Expr <|.. Mul
```

**图示来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L558-L611)
- [第2卷/12-本卷通关与易错点总表.md](../../../Java/手册/第2卷-面向对象与常用类/12-本卷通关与易错点总表.md)(L1502-L1520)

**本节来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L558-L611)
- [第2卷/12-本卷通关与易错点总表.md](../../../Java/手册/第2卷-面向对象与常用类/12-本卷通关与易错点总表.md)(L1502-L1520)

### 组件五：选型边界（适用与禁用清单）

手册给出的适用性判定表，是该契约最直接的落地清单：

| 场景 | 适合 | 说明 |
|---|---|---|
| DTO / VO | ✅✅✅ | 接口返回、请求参数 |
| 值对象 | ✅✅✅ | `Money`、`Range`、`Point` |
| 多返回值 | ✅✅✅ | 替代 `Map<String,Object>` |
| `Map` 的复合 key | ✅✅✅ | 天然不可变 + 正确哈希 |
| 模式匹配的载体 | ✅✅✅ | 配合 `sealed` |
| 配置项 | ✅✅ | 不可变配置 |
| JPA 实体 | ❌ | 需要无参构造 + 可变字段 |
| 需要 setter 的 bean | ❌ | 用普通类 |
| 需要继承的类 | ❌ | `record` 是 `final` |
| 含可变状态的类 | ❌ | 破坏不可变性 |

三类横向对比结论：

- **vs Lombok `@Value`**：`record` 无依赖、IDE 原生、编译期可见、访问器 `x()`、`equals` 用 `instanceof`、序列化走构造；Lombok 可继承、访问器 `getX()`。新项目优先 `record`，老项目或需要继承用 `@Value`
- **vs `enum`**：`record` 实例任意、无身份、必须用 `equals`；`enum` 有限固定、有身份、可 `==`。两者互不可替代
- **vs `Map<String,Object>` 做多返回值**：只要字段已知且固定就用 `record`（类型安全、编译期检查字段名、无哈希开销），`Map` 只留给真正动态的场景

**本节来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L455-L468)、(L529-L556)、(L646-L667)、(L823-L904)

## **依赖关系分析**

```mermaid
graph TD
  PLAN["Java后端学习规划.md<br/>第 4 周 Record / 第 27 周 分层规范"] --> GUIDE["手册/00-阅读指南.md<br/>第 2 卷 ↔ 第 4~6 周"]
  GUIDE --> CH1["第 1 章 类与对象<br/>final 语义、不可变对象范式"]
  CH1 --> CH2["第 2 章 封装与访问控制<br/>private、集合防御复制"]
  CH2 --> CH5["第 5 章 Object 契约<br/>equals/hashCode 五条契约"]
  CH5 --> CH6["第 6 章 字符串不可变性<br/>不可变范本与哈希缓存"]
  CH6 --> CH8["第 8 章 Record 与不可变数据<br/>载体契约主体"]
  CH8 --> GATE["第 12 章 通关与易错点总表<br/>15 个坑 + PayResponse 样例"]
  CH8 --> NEXT3["第 9 卷 DTO / 第 4 卷 Stream 中间结果"]
  CH6 --> NEXT5["第 5 卷 线程安全 / 第 10 卷 缓存 key"]
```

**图示来源**
- [第2卷/12-本卷通关与易错点总表.md](../../../Java/手册/第2卷-面向对象与常用类/12-本卷通关与易错点总表.md)(L2206-L2217)
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L10-L18)

依赖特点：

1. **前置依赖以「前置自检」形式显式声明**：第 8 章开头要求先掌握 `equals`/`hashCode` 契约（第 5 章 2.1、2.3）、`final` 字段含义（第 1 章 2.7）、可变对象为何不能做哈希 key（第 5 章坑 3）。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L10-L18)
2. **向后被复用**：通关总表的衔接清单把 `Record`（第 8 章）指向「第 9 卷 DTO、第 4 卷 Stream 的中间结果」，把「不可变性（第 6、8 章）」指向「第 5 卷线程安全、第 10 卷缓存 key」。来源：[12-本卷通关与易错点总表.md](../../../Java/手册/第2卷-面向对象与常用类/12-本卷通关与易错点总表.md)(L2206-L2217)
3. **版本依赖是硬条件**：`record` JDK 14 预览（JEP 359）→ 15 二次预览（JEP 384）→ **16 正式（JEP 395）**；`sealed` JDK 17；记录模式 JDK 19/20 预览、**21 正式（JEP 440）**。跨版本前需回退到手写 `final` 类或 Lombok。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L787-L821)
4. **框架版本依赖**：Jackson 2.12、MyBatis 3.5.x、Spring 4.3+（构造注入）、Hibernate 6（投影 DTO）构成契约可用性的外部条件。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L669-L732)、(L892-L904)、(L1092-L1101)
5. **文档→代码的映射依赖**：手册内容与学习周次的耦合由指南的卷次映射表固定（第 2 卷 ↔ 第 4~6 周）。来源：[00-阅读指南.md](../../../Java/手册/00-阅读指南.md)(L105-L118)

**运行时外部依赖：无。** 仓库内不存在 `pom.xml` / `build.gradle` / `application.yml`，上文出现的 Jackson、MyBatis、Spring、Hibernate 版本号均为**正文讲授的兼容性条件**，不是本仓库的依赖声明。

**本节来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L10-L18)、(L787-L821)
- [第2卷/12-本卷通关与易错点总表.md](../../../Java/手册/第2卷-面向对象与常用类/12-本卷通关与易错点总表.md)(L2206-L2217)
- [Java/手册/00-阅读指南.md](../../../Java/手册/00-阅读指南.md)(L105-L118)

## **性能考虑**

契约中与性能直接相关的判定，全部来自正文的可验证断言：

1. **`hashCode` 用 `invokedynamic` + `ObjectMethods`**：相比 `Objects.hash(a, b)` 少一次数组分配与装箱，手册结论是「比 `Objects.hash` 快」。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L167-L173)、(L349-L356)
2. **不可变带来哈希可缓存**：`String` 的 `hash` 字段懒算后长期有效，可变类型每次重算；这是不可变对象适合做 `HashMap` key 的根因。来源：[06-字符串不可变性与常量池.md](../../../Java/手册/第2卷-面向对象与常用类/06-字符串不可变性与常量池.md)(L347-L368)
3. **`List.copyOf` 的代价与副作用**：复制换来隔离，代价是每次构造一次集合拷贝；同时 `List.copyOf` 拒绝 `null` 元素，需要容忍 `null` 时退化到 `Collections.unmodifiableList(new ArrayList<>(...))`。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L734-L783)、(L1049-L1069)
4. **`record` 优于 `Map` 做多返回值**：`Map` 方案有哈希开销与装箱/强转成本，`record` 无。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L869-L879)
5. **缓存场景的兼容性成本**：`record` 的 `serialVersionUID` 基于组件自动计算，改组件（加字段、改名）会导致反序列化失败——这是「组件变了就是不同类型」的设计选择，需要在缓存值类型演进时显式评估。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L1026-L1038)

**本节来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L167-L173)、(L349-L356)、(L734-L783)、(L869-L879)、(L1026-L1038)
- [第2卷/06-字符串不可变性与常量池.md](../../../Java/手册/第2卷-面向对象与常用类/06-字符串不可变性与常量池.md)(L347-L368)

## **故障排除指南**

按总表口径，第 8 章共 15 个坑；下表列出跨框架与数据正确性影响最大的一批，以及正文给出的修法。

| # | 症状 / 坑 | 根因 | 修法 |
|---|---|---|---|
| 1 | `p.getX()` 编译错误；`BeanUtils.copyProperties`、Thymeleaf 取不到值 | 访问器是 `x()` 不是 `getX()` | 需要 JavaBean 约定时手写 `getX()`，或改用 MapStruct |
| 2 | 内容相同的两个载体 `equals` 为 `false` | 组件是数组，生成的 `equals` 用 `==` | 改用 `List` 组件 + `List.copyOf` |
| 3 | 外部改 list 后 `record` 内部同步变化 | 只保证引用不可变 | 构造方法里 `List.copyOf`，或让元素本身是 `record` |
| 4 | 紧凑构造方法里 `this.x = x` 编译错误 | 紧凑构造方法禁止给字段赋值 | 直接改**参数**：`x = Math.max(x, 0);` |
| 5 | `toString` 把密码打进日志 | 默认输出全部组件 | 覆盖 `toString`，敏感字段固定输出 `***`（本文档同样按脱敏处理，不复现明文） |
| 6 | Jackson 反序列化失败 | 版本 < 2.12 | 升级 Jackson 或使用 `@JsonCreator` |
| 7 | MyBatis 映射结果为 `null` | 编译缺 `-parameters` | 加编译参数或改用显式 `resultMap` |
| 8 | JPA 报错 / 延迟加载失效 | `record` 不能做实体，且 `final` 无法被 Hibernate 代理 | 实体用普通类，`record` 只做投影 DTO |
| 9 | `List.copyOf` 抛 NPE | 集合含 `null` 元素 | 先过滤，或 `Collections.unmodifiableList(new ArrayList<>(...))` |
| 10 | `1.0` 与 `1.00` 的两个金额载体不相等 | `BigDecimal` 的 `equals`/`hashCode` 含 `scale` | 构造时统一 `amount.setScale(2, RoundingMode.HALF_UP)` |
| 11 | 反序列化后校验形同虚设 / 组件改名后缓存读不出 | `record` 走规范构造方法、`serialVersionUID` 基于组件 | 把校验留在构造方法（这是安全特性）；把组件变更视为类型变更并处理缓存兼容 |
| 12 | 组件名编译错误 | 组件名与 `Object` 方法冲突 | 避免 `toString`/`hashCode`/`clone`/`finalize`/`getClass`/`notify`/`notifyAll`/`wait` |

来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L908-L1102)、(L1685-L1695)、[12-本卷通关与易错点总表.md](../../../Java/手册/第2卷-面向对象与常用类/12-本卷通关与易错点总表.md)(L2107-L2125)

### 迁移排障的操作顺序

正文对「普通类 + Lombok 改 `record`」给出的渐进顺序，可直接作为排障/改造流程：

1. Controller 层（请求体 + `@Valid` + 防御性复制 + 确认 Jackson ≥ 2.12）
2. Service 层（`record` 做 Bean 的构造注入、移除字段注入与可变状态）
3. Mapper 层（优先显式 `resultMap` + `<constructor>`，避免依赖列序与 `-parameters`）
4. 序列化 / 缓存（`implements Serializable`，评估组件变更的兼容影响）
5. 测试（利用自动 `equals` 做 `assertThat(resp).isEqualTo(new OrderResponse(...))`）

手册建议「先迁 DTO（Controller 层，风险最低）」，与上表 #1、#6 集中出现在该层的事实一致。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L1570-L1697)

### 验收判据

契约的达标口径来自第 2 卷过关清单与导读指标：

- [ ] 能用 `record` 改写一个传统 DTO，并说出它的限制
- [ ] 能手写 `equals` / `hashCode`（不用 IDE），并说出为什么乘 31
- [ ] 能解释「重写 `equals` 不重写 `hashCode` 会导致 `HashSet` 去重失败」
- [ ] 能判断一个字段该用 `private` / `protected` / `public` / 包私有

来源：[12-本卷通关与易错点总表.md](../../../Java/手册/第2卷-面向对象与常用类/12-本卷通关与易错点总表.md)(L2252-L2262)、[00-本卷导读.md](../../../Java/手册/第2卷-面向对象与常用类/00-本卷导读.md)(L61-L77)

**本节来源**
- [第2卷/08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L908-L1102)、(L1570-L1697)
- [第2卷/12-本卷通关与易错点总表.md](../../../Java/手册/第2卷-面向对象与常用类/12-本卷通关与易错点总表.md)(L2107-L2125)、(L2252-L2262)

## **结论**

- **契约主体明确**：不可变数据载体由「组件 + 编译器生成六项 + 六条规则」定义，`equals`/`hashCode`/`toString` 的一致性由编译器而非人工保证，这是它相对手写类与 Lombok 的核心差异。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L100-L195)
- **两条最容易失守的红线**：校验与规范化必须在构造期（紧凑构造方法），集合与可变对象必须防御性复制（`List.copyOf`）；越过任一条，「不可变」只剩引用层面。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L291-L338)、(L734-L783)
- **禁用边界是硬约束**：JPA 实体、需要 setter 的 bean、需要继承的类、含可变状态的类四类明确排除；`record` 在持久层的正确位置是投影 DTO。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L455-L468)、(L881-L904)
- **不可变性不是风格偏好而是依赖前提**：`String` 的哈希缓存、`Map` key 的稳定性、缓存有效性、线程安全共享都建立在它之上，JDK 用 `java.time` 取代可变 `Date` 是同一逻辑的官方背书。来源：[06-字符串不可变性与常量池.md](../../../Java/手册/第2卷-面向对象与常用类/06-字符串不可变性与常量池.md)(L20-L58)、(L347-L368)
- **可执行性受版本与框架门控**：JDK 16（`record` 正式）/17（`sealed`）/21（记录模式）与 Jackson 2.12、MyBatis 3.5.x、Spring 4.3+ 共同决定契约能否落地。来源：[08-Record与不可变数据.md](../../../Java/手册/第2卷-面向对象与常用类/08-Record与不可变数据.md)(L787-L821)、(L1685-L1695)
- **本文的证据形态是文档而非代码**：仓库内无任何 `.java` / DDL / 构建文件，因此未提供数据库表结构一节；所有字段、限制、坑与修法均可回溯到上文标注的 Markdown 段落。
