# 第 8 章 · `Record` 与不可变数据

> **一句话结论**：`record`（JDK 16 正式）是**「透明的不可变数据载体」**——
> 一行声明，编译器自动生成**全参构造方法、访问器、`equals`/`hashCode`/`toString`**。
> 它**不是**「简化的 JavaBean」：`record` 是 `final` 的、字段是 `private final` 的、**没有 setter**。
> 它解决的真正问题是：**让「值对象」在语言层面表达「值语义」**，而不是靠人肉写 40 行样板代码。

---

## 0. 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. `equals`/`hashCode` 的契约？ | 第 5 章 2.1、2.3 |
| 2. `final` 字段意味着什么？ | 第 1 章 2.7 |
| 3. 为什么可变对象不能做哈希 key？ | 第 5 章坑 3 |

---

## 1. 它解决什么问题

### 1.1 手写值对象的痛苦

```java
// 一个「二维坐标」值对象，手写要 50 行
public final class Point {
    private final int x;
    private final int y;

    public Point(int x, int y) {
        this.x = x;
        this.y = y;
    }

    public int getX() { return x; }
    public int getY() { return y; }

    @Override
    public boolean equals(Object o) {
        if (this == o) return true;
        if (!(o instanceof Point p)) return false;
        return x == p.x && y == p.y;
    }

    @Override
    public int hashCode() {
        return 31 * Integer.hashCode(x) + Integer.hashCode(y);
    }

    @Override
    public String toString() {
        return "Point{x=" + x + ", y=" + y + "}";
    }
}
```

**问题**：

1. **样板代码多**：50 行里有 45 行是「必须写但没信息量」的
2. **容易写错**：忘了 `hashCode`、`equals` 用了 `==`、`toString` 漏字段
3. **改字段要改 5 处**：加一个 `z`，构造方法、访问器、`equals`、`hashCode`、`toString` 全要改
4. **意图不明确**：看代码不知道「这是个值对象」

### 1.2 `record` 的写法

```java
public record Point(int x, int y) { }
```

**编译后等价于上面 50 行**（细节略有差异，见 2.2）。

**收益**：

| 收益 | 说明 |
|---|---|
| **代码量** | 1 行 vs 50 行 |
| **不可能写错** | 编译器保证三方法一致 |
| **改字段只改一处** | 加 `z` 只需改声明 |
| **意图明确** | `record` 就是「值对象」的语言级标记 |
| **不可变** | 字段自动 `private final`，没有 setter |

### 1.3 不可变数据的价值

**为什么强调「不可变」**：

| 场景 | 可变对象的问题 | 不可变的好处 |
|---|---|---|
| **多线程共享** | 需要加锁 | 天然线程安全 |
| **做 `Map` key / `Set` 元素** | 改了字段就找不到 | 哈希恒定 |
| **作为方法返回值** | 调用方可能改内部状态 | 安全传递 |
| **缓存** | 缓存对象被改，缓存失效 | 缓存永远有效 |
| **调试** | 对象状态随时在变，难复现 | 状态固定，易复现 |

**这就是为什么 JDK 8 引入 `java.time` 替代 `Date`**——`Date` 可变带来的 bug 太多了。

---

## 2. 核心原理

### 2.1 `record` 的基本语法

```java
public record Point(int x, int y) { }
```

**组成部分**：

```
public record Point(int x, int y) { }
       ↑      ↑     ↑          ↑
     修饰符  关键字 记录名    组件列表（components）
```

**组件（component）** 不是「字段」，是**声明的一部分**。编译器根据组件生成：

| 生成物 | 内容 |
|---|---|
| `private final` 字段 | 每个组件一个 |
| 规范构造方法 | 全参构造方法 |
| 访问器方法 | `x()`、`y()`（**不是 `getX()`**） |
| `equals` | 比较所有组件 |
| `hashCode` | 基于所有组件 |
| `toString` | `Point[x=1, y=2]` |

**注意访问器命名**：`x()` 不是 `getX()`。这是**刻意的设计**——`record` 不是 JavaBean。

### 2.2 编译器生成的内容

```java
public record Point(int x, int y) { }
```

**等价于**（反编译后）：

```java
public final class Point extends java.lang.Record {
    private final int x;
    private final int y;

    public Point(int x, int y) {
        this.x = x;
        this.y = y;
    }

    public int x() { return this.x; }
    public int y() { return this.y; }

    @Override
    public boolean equals(Object o) {
        return o instanceof Point p && p.x == this.x && p.y == this.y;
    }

    @Override
    public int hashCode() {
        // 用 invokedynamic 调 ObjectMethods.bootstrap
        return ...;
    }

    @Override
    public String toString() {
        // "Point[x=1, y=2]"
        return ...;
    }
}
```

**关键点**：

1. **`final class`**：`record` 不能被继承
2. **`extends java.lang.Record`**：所有 `record` 的父类
3. **字段 `private final`**：不可变
4. **`equals` 用 `instanceof`**：因为 `record` 是 `final`，不存在子类问题
5. **`hashCode`/`toString` 用 `invokedynamic`**：由 `ObjectMethods` 生成，性能优于手写 `Objects.hash`

### 2.3 `record` 的六条规则

| 规则 | 说明 |
|---|---|
| ① 隐式 `final` | 不能被继承 |
| ② 隐式继承 `java.lang.Record` | 不能 `extends` 其他类 |
| ③ 组件隐式 `private final` | 不可变 |
| ④ 不能声明实例字段（除组件外） | 只能有静态字段 |
| ⑤ 可以 `implements` 接口 | 支持多态 |
| ⑥ 可以声明额外方法 | 但不能改组件值 |

**验证规则 ④**：

```java
public record Point(int x, int y) {
    private int z;              // ❌ 编译错误：实例字段必须来自组件
    private static int count;   // ✅ 静态字段可以
}
```

**为什么禁止额外实例字段**：`record` 的语义是「**所有状态都由组件构成**」。加额外字段就破坏了「透明性」——`equals`/`hashCode`/`toString` 只考虑组件，额外字段会导致不一致。

### 2.4 规范构造方法（Canonical Constructor）

**默认的规范构造方法**：

```java
public record Range(int from, int to) { }

// 等价于
public Range(int from, int to) {
    this.from = from;
    this.to = to;
}
```

**自定义规范构造方法（用于校验）**：

```java
public record Range(int from, int to) {
    // ① 规范构造方法：参数列表必须与组件完全一致
    public Range(int from, int to) {
        if (from > to) {
            throw new IllegalArgumentException("from 不能大于 to");
        }
        this.from = from;
        this.to = to;
    }
}
```

**⚠️ 注意**：规范构造方法里**必须给所有字段赋值**（编译器检查）。

**紧凑构造方法（Compact Constructor，JDK 16+）**：

```java
public record Range(int from, int to) {
    // ② 紧凑构造方法：不写参数列表，不写 this.x = x
    public Range {
        if (from > to) {
            throw new IllegalArgumentException("from 不能大于 to");
        }
        // 编译器自动在末尾插入 this.from = from; this.to = to;
    }
}
```

**紧凑构造方法的规则**：

1. **不写参数列表**：`public Range { }`
2. **不能给字段赋值**：`this.from = from` 是编译错误（编译器自动生成）
3. **可以对参数赋值**：`from = Math.max(from, 0)` ← 会生效！

**参数重新赋值是允许的**：

```java
public record Range(int from, int to) {
    public Range {
        if (from > to) {
            // 交换，而不是抛异常
            int tmp = from;
            from = to;
            to = tmp;
        }
        // 编译器生成的赋值用的是修改后的 from/to
    }
}

new Range(10, 1).from();    // 1
new Range(10, 1).to();      // 10
```

**这是紧凑构造方法的隐藏能力**：**参数是局部变量，可以改**。

**三种构造方法的对比**：

```java
// ① 默认
public record Point(int x, int y) { }

// ② 规范构造方法（显式全参）
public record Point(int x, int y) {
    public Point(int x, int y) {
        this.x = x;
        this.y = y;
    }
}

// ③ 紧凑构造方法（推荐）
public record Point(int x, int y) {
    public Point {
        // 校验逻辑
    }
}
```

### 2.5 访问器方法

```java
public record Point(int x, int y) { }

Point p = new Point(1, 2);
p.x();       // 1
p.y();       // 2
```

**可以自定义访问器**（覆盖默认的）：

```java
public record User(String name, String email) {
    @Override
    public String email() {
        return email == null ? "" : email.toLowerCase();    // 每次调用都计算
    }
}
```

**⚠️ 自定义访问器有风险**：`equals`/`hashCode`/`toString` 用的是**字段原值**，不是访问器返回值。

```java
User u1 = new User("a", "A@X.COM");
User u2 = new User("a", "a@x.com");

u1.email();                // "a@x.com"
u2.email();                // "a@x.com"
u1.equals(u2);             // false！（字段值不同）
```

**这会导致「看起来相等但不 equals」的困惑**。

**正确做法**：在**构造方法里规范化**，而不是在访问器里。

```java
public record User(String name, String email) {
    public User {
        email = email == null ? "" : email.toLowerCase();    // 构造时规范化
    }
}

new User("a", "A@X.COM").email();      // "a@x.com"
new User("a", "A@X.COM").equals(new User("a", "a@x.com"));    // true ✅
```

**规则**：**规范化逻辑放构造方法，访问器保持「纯读取」**。

### 2.6 `record` 的 `equals` / `hashCode` / `toString`

**`equals`**：**所有组件都相等**才相等。

```java
new Point(1, 2).equals(new Point(1, 2));    // true
new Point(1, 2).equals(new Point(1, 3));    // false
```

**`hashCode`**：基于所有组件，**用 `invokedynamic` + `ObjectMethods`**。

```java
// 实际字节码
invokedynamic #0  // ObjectMethods.bootstrap
```

**性能**：比 `Objects.hash(a, b)` **快**（无数组分配，无装箱）。

**`toString`**：格式是 `类名[字段1=值1, 字段2=值2]`。

```java
new Point(1, 2).toString();    // "Point[x=1, y=2]"
```

**注意是 `[]` 不是 `{}`**（与常见的 `{}` 约定不同，但 `record` 用 `[]`）。

**数组组件的问题**：

```java
public record Tags(String[] values) { }

Tags t1 = new Tags(new String[]{"a", "b"});
Tags t2 = new Tags(new String[]{"a", "b"});

t1.equals(t2);      // false！（数组用 == 比较）
t1.hashCode() == t2.hashCode();    // 可能 false
```

**因为 `record` 生成的 `equals` 对数组组件用的是 `==`（引用比较），不是 `Arrays.equals`**。

**修**：**避免在 `record` 里放数组**，用 `List`。

```java
public record Tags(List<String> values) {
    public Tags {
        values = List.copyOf(values);    // 防御性复制 + 不可变
    }
}

new Tags(List.of("a", "b")).equals(new Tags(List.of("a", "b")));    // true ✅
```

### 2.7 `record` 与继承

**`record` 不能 `extends` 任何类**（已经隐式继承 `Record`）：

```java
public record Point(int x, int y) extends Object { }    // ❌ 编译错误
```

**`record` 是 `final`，不能被继承**：

```java
public record Point(int x, int y) { }
public record Point3D(int x, int y, int z) extends Point { }    // ❌ 编译错误
```

**但 `record` 可以 `implements` 接口**：

```java
public sealed interface Shape permits Circle, Rectangle { }

public record Circle(double radius) implements Shape { }
public record Rectangle(double width, double height) implements Shape { }
```

**这是 `record` + `sealed` + 模式匹配的黄金组合**（见 3.4）。

### 2.8 `record` 的序列化

**`record` 的序列化是「安全的」**：

```java
public record User(String name, int age) implements Serializable { }
```

**与普通类的区别**：

| | 普通类 | `record` |
|---|---|---|
| 序列化机制 | 反射读写字段 | **调用规范构造方法** |
| 能否绕过构造方法 | ✅（反序列化不调构造） | ❌（必须走构造） |
| 能否伪造状态 | ✅（改字节流） | ❌（构造方法校验生效） |
| `readObject` / `writeObject` | 可自定义 | **不能自定义** |
| `serialVersionUID` | 建议声明 | 自动计算（基于组件） |

**这是 `record` 的安全优势**：**反序列化时构造方法的校验一定会执行**。

```java
public record Range(int from, int to) implements Serializable {
    public Range {
        if (from > to) throw new IllegalArgumentException();
    }
}

// 反序列化恶意数据 from=10, to=1 → 抛异常，对象创建失败
// 普通类可能绕过构造方法，创建出非法对象
```

**注意**：`record` **不能实现 `Externalizable`**。

---

## 3. 正确用法

### 3.1 `record` 的适用场景

| 场景 | 适合 | 说明 |
|---|---|---|
| **DTO / VO** | ✅✅✅ | 接口返回、请求参数 |
| **值对象** | ✅✅✅ | `Money`、`Range`、`Point` |
| **多返回值** | ✅✅✅ | 替代 `Map<String,Object>` |
| **`Map` 的复合 key** | ✅✅✅ | 天然不可变 + 正确哈希 |
| **模式匹配的载体** | ✅✅✅ | 配合 `sealed` |
| **配置项** | ✅✅ | 不可变配置 |
| **JPA 实体** | ❌ | 需要无参构造 + 可变字段 |
| **需要 setter 的 bean** | ❌ | 用普通类 |
| **需要继承的类** | ❌ | `record` 是 `final` |
| **含可变状态的类** | ❌ | 破坏不可变性 |

### 3.2 DTO 的标准写法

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
public record OrderResponse(
        Long id,
        String orderNo,
        BigDecimal amount,
        OrderStatus status,
        LocalDateTime createdAt
) {
    public static OrderResponse from(Order order) {
        return new OrderResponse(
                order.getId(),
                order.getOrderNo(),
                order.getAmount(),
                order.getStatus(),
                order.getCreatedAt()
        );
    }
}
```

**收益**：

1. **不可变**：Controller 拿到的请求对象不能被下游改
2. **`List.copyOf`**：防止调用方修改 list
3. **`toString` 自动**：日志直接打
4. **`equals` 自动**：测试断言方便

**`@NotNull` 等校验注解放在哪**：

```java
// ✅ 放在组件上（会传播到字段、构造参数、访问器）
public record CreateOrderRequest(@NotNull Long userId) { }
```

**Lombok 与 `record` 的选择**：

| | `record` | Lombok `@Value` |
|---|---|---|
| 依赖 | 无（JDK 16+） | 需要 Lombok |
| IDE 支持 | ✅ 原生 | 需插件 |
| 继承 | ❌ | ✅（可以继承类） |
| 可变字段 | ❌ | ❌ |
| 编译期可见 | ✅ | ❌（生成代码不在源码里） |
| 推荐 | **新项目优先** | 老项目 / 需要继承 |

### 3.3 多返回值

```java
// ❌ 用 Map（类型不安全）
public Map<String, Object> divide(int a, int b) {
    Map<String, Object> result = new HashMap<>();
    result.put("quotient", a / b);
    result.put("remainder", a % b);
    return result;
}
// 调用方：int q = (int) result.get("quotient");  ← 强转 + 可能 NPE

// ❌ 用数组（语义不清）
public int[] divide(int a, int b) {
    return new int[]{a / b, a % b};
}
// 调用方：result[0] 是什么？result[1] 是什么？

// ✅ 用 record
public record DivisionResult(int quotient, int remainder) { }

public DivisionResult divide(int a, int b) {
    return new DivisionResult(a / b, a % b);
}
// 调用方：result.quotient()、result.remainder()  ← 清晰
```

**这是 `record` 最实用的场景之一**。

### 3.4 代数数据类型（`sealed` + `record` + 模式匹配）

```java
// ① 密封接口：限定所有实现
public sealed interface Expr permits Num, Add, Mul, Neg { }

// ② record 实现
public record Num(double value) implements Expr { }
public record Add(Expr left, Expr right) implements Expr { }
public record Mul(Expr left, Expr right) implements Expr { }
public record Neg(Expr operand) implements Expr { }

// ③ 模式匹配求值（穷尽，无 default）
public static double eval(Expr e) {
    return switch (e) {
        case Num n -> n.value();
        case Add a -> eval(a.left()) + eval(a.right());
        case Mul m -> eval(m.left()) * eval(m.right());
        case Neg n -> -eval(n.operand());
    };
}
```

**这就是「代数数据类型」（ADT）**：`sealed` 定义「和类型」（sum type），`record` 定义「积类型」（product type）。

**加新实现时的编译期保护**：

```java
public sealed interface Expr permits Num, Add, Mul, Neg, Div { }    // 加 Div

public record Div(Expr left, Expr right) implements Expr { }

// 所有 switch 立刻编译报错：
// "the switch expression does not cover all possible input values"
// → 强制你处理新情况
```

**这是 `if-else` / 继承无法提供的安全保障**。

**记录模式（JDK 21）**：可以直接解构嵌套 `record`。

```java
public static double eval(Expr e) {
    return switch (e) {
        case Num(double v) -> v;                                    // 解构
        case Add(var l, var r) -> eval(l) + eval(r);
        case Mul(var l, var r) -> eval(l) * eval(r);
        case Neg(var x) -> -eval(x);
    };
}

// 嵌套解构
case Add(Num(var a), Num(var b)) -> a + b;    // 直接匹配「两个数字相加」
```

### 3.5 值对象

```java
public record Money(BigDecimal amount, Currency currency) {
    public Money {
        Objects.requireNonNull(amount, "amount");
        Objects.requireNonNull(currency, "currency");
        if (amount.scale() > currency.getDefaultFractionDigits()) {
            throw new IllegalArgumentException("金额精度超过货币精度");
        }
    }

    public Money add(Money other) {
        requireSameCurrency(other);
        return new Money(amount.add(other.amount), currency);
    }

    public Money multiply(int factor) {
        return new Money(amount.multiply(BigDecimal.valueOf(factor)), currency);
    }

    private void requireSameCurrency(Money other) {
        if (!currency.equals(other.currency)) {
            throw new IllegalArgumentException("货币不同，不能相加");
        }
    }
}
```

**`record` 让「值对象」的代码量降到可接受的程度**，从而**鼓励你写值对象**。

**对比手写**：`Money` 手写要 80+ 行，`record` 只需 20 行。**成本降低 → 用的人变多 → 代码质量提升**。

### 3.6 `record` 的复合 Map key

```java
// ❌ 用 String 拼接做 key
Map<String, Integer> cache = new HashMap<>();
String key = userId + ":" + productId;    // 容易冲突、类型不安全

// ❌ 用 List 做 key（可以，但语义不清）
Map<List<Object>, Integer> cache = new HashMap<>();

// ✅ 用 record
public record CacheKey(Long userId, Long productId) { }
Map<CacheKey, Integer> cache = new HashMap<>();
cache.put(new CacheKey(1L, 2L), 100);
```

**收益**：

1. **类型安全**：编译器检查参数
2. **哈希正确**：`record` 生成的 `hashCode` 基于所有字段
3. **可读**：`new CacheKey(1L, 2L)` 比 `"1:2"` 清晰
4. **不可变**：不会因修改导致失效

### 3.7 `record` 与 JSON 序列化

**Jackson（2.12+ 原生支持 `record`）**：

```java
public record UserDto(Long id, String name, LocalDate birthday) { }

// 序列化
String json = objectMapper.writeValueAsString(new UserDto(1L, "张三", LocalDate.of(1990, 1, 1)));
// {"id":1,"name":"张三","birthday":"1990-01-01"}

// 反序列化
UserDto dto = objectMapper.readValue(json, UserDto.class);    // ✅ 走规范构造方法
```

**注意**：

- **Jackson 2.12 之前**需要 `jackson-module-parameter-names` + 编译时 `-parameters`
- **`LocalDate` 需要 `jackson-datatype-jsr310`**
- **紧凑构造方法的校验会执行**（这是好事）

**字段名映射**：

```java
public record UserDto(
        @JsonProperty("user_id") Long id,      // 组件上打注解
        String name
) { }
```

**`@JsonCreator` 通常不需要**（Jackson 2.12+ 自动识别规范构造方法）。

### 3.8 `record` 与 MyBatis

**MyBatis 3.5.x 起支持 `record` 作为查询结果**：

```xml
<select id="findById" resultType="com.example.UserDto">
    SELECT id, name, birthday FROM users WHERE id = #{id}
</select>
```

```java
public record UserDto(Long id, String name, LocalDate birthday) { }
```

**要求**：

- **参数名与列名匹配**（或用 `@Column` / `resultMap`）
- **开启 `-parameters` 编译选项**（或用 `@ConstructorArgs`）

**更稳妥的方式**：用 `resultMap` 显式映射。

```xml
<resultMap id="userDtoMap" type="com.example.UserDto">
    <constructor>
        <arg column="id" javaType="java.lang.Long"/>
        <arg column="name" javaType="java.lang.String"/>
        <arg column="birthday" javaType="java.time.LocalDate"/>
    </constructor>
</resultMap>
```

**注意**：`record` 没有无参构造，**不能用 `resultType` 自动映射**（除非列顺序与组件顺序完全一致且开启 `-parameters`）。

### 3.9 `record` 的防御性复制

**`record` 的字段是 `final`，但对象本身可能可变**：

```java
public record Team(String name, List<Member> members) { }

List<Member> list = new ArrayList<>(List.of(new Member("a")));
Team t = new Team("team", list);

list.add(new Member("b"));       // ⚠️ 改了外部 list
t.members().size();              // 2（record 内部也变了！）

t.members().add(new Member("c"));    // ⚠️ 直接改内部 list
```

**修**：构造时复制 + 访问器返回不可变。

```java
public record Team(String name, List<Member> members) {
    public Team {
        members = List.copyOf(members);      // ① 构造时复制
    }
    // ② List.copyOf 返回不可变 list，访问器直接返回即可
}

List<Member> list = new ArrayList<>(List.of(new Member("a")));
Team t = new Team("team", list);

list.add(new Member("b"));
t.members().size();              // 1 ✅（不受影响）

t.members().add(new Member("c"));    // 💥 UnsupportedOperationException ✅
```

**对于可变元素，还要更深一层**：

```java
public record Team(String name, List<Member> members) {
    public Team {
        members = members.stream()
                .map(Member::copy)              // 复制每个元素
                .toList();
    }
}
```

**或者让 `Member` 本身是 `record`**（推荐）。

**规则**：**`record` 只保证「引用不可变」，不保证「对象图不可变」**。深层不可变要靠类型设计。

---

## 4. 版本对照

| 特性 | 版本 | 说明 |
|---|---|---|
| `record` 预览 | **JDK 14**（JEP 359） | 首次预览 |
| `record` 二次预览 | **JDK 15**（JEP 384） | 加了密封类支持 |
| **`record` 正式** | **JDK 16**（JEP 395） | |
| 记录模式（预览） | **JDK 19/20** | `case Point(int x, int y)` |
| **记录模式正式** | **JDK 21**（JEP 440） | |
| `sealed` | **JDK 17** | 配合 `record` 用 |

**JDK 16 之前的替代**：

```java
// ❌ JDK 16 之前：手写 50 行
public final class Point {
    private final int x, y;
    public Point(int x, int y) { this.x = x; this.y = y; }
    public int x() { return x; }
    public int y() { return y; }
    @Override public boolean equals(Object o) { ... }
    @Override public int hashCode() { ... }
    @Override public String toString() { ... }
}

// ⚠️ 或用 Lombok
@Value
public class Point {
    int x;
    int y;
}

// ✅ JDK 16+
public record Point(int x, int y) { }
```

**`record` 与 Lombok `@Value` 的细微差异**：

| | `record` | Lombok `@Value` |
|---|---|---|
| 访问器名 | `x()` | `getX()` |
| `equals` | `instanceof` | `getClass()`（可配置） |
| 可继承 | ❌ | ✅ |
| 序列化 | 特殊机制（走构造） | 普通机制 |
| 编译期可见 | ✅ | ❌ |

---

## 5. 对比与选型

### 5.1 `record` vs 普通类 vs Lombok

| | `record` | 普通类 | Lombok `@Value` |
|---|---|---|---|
| 代码量 | 1 行 | 50+ 行 | 3 行 |
| 不可变 | ✅ 强制 | 需自觉 | ✅ |
| 访问器 | `x()` | 手写 | `getX()` |
| 继承 | ❌ | ✅ | ✅ |
| 额外实例字段 | ❌ | ✅ | ✅ |
| 依赖 | 无 | 无 | Lombok |
| 序列化安全 | ✅ | ❌ | ❌ |
| 推荐场景 | **值对象、DTO** | 实体、有行为的类 | 老项目 |

### 5.2 `record` vs `enum`

| | `record` | `enum` |
|---|---|---|
| 实例数量 | 任意 | **有限且固定** |
| 是否有身份 | 无（值语义） | 有（每个常量唯一） |
| 能否 `==` 比较 | ❌（用 `equals`） | ✅ |
| 适用 | 值对象 | 有限集合 |

```java
// ✅ 枚举：有限状态
public enum OrderStatus { CREATED, PAID, SHIPPED }

// ✅ record：任意值
public record Money(BigDecimal amount, Currency currency) { }
```

**`record` 不能替代 `enum`**，反过来也不行。

### 5.3 `record` vs `Map` 做多返回值

| | `record` | `Map<String, Object>` |
|---|---|---|
| 类型安全 | ✅ | ❌（强转） |
| 字段名 | ✅ 编译期检查 | ❌ 字符串易错 |
| 可读性 | ✅ | ❌ |
| 灵活性 | ❌（字段固定） | ✅（任意字段） |
| 性能 | ✅（无哈希开销） | ❌ |

**结论**：**只要字段是已知的、固定的，就用 `record`**。`Map` 只适合真正动态的场景（如配置项）。

### 5.4 `record` vs `class` 用于 JPA 实体

**JPA 实体不能用 `record`**：

| JPA 要求 | `record` |
|---|---|
| 无参构造方法 | ❌ 只有全参 |
| 非 `final` 类 | ❌ 隐式 `final` |
| 可变字段（延迟加载代理） | ❌ `private final` |
| 字段可被反射修改 | ❌ 不可变 |

**JPA 2.2 / Hibernate 6 也不支持 `record` 做实体**（但支持 `record` 做投影 DTO）。

```java
// ✅ record 可以做投影
public record OrderSummary(Long id, BigDecimal total, long itemCount) { }

@Query("""
        SELECT new com.example.OrderSummary(o.id, o.total, COUNT(i))
        FROM Order o JOIN o.items i
        GROUP BY o.id, o.total
        """)
List<OrderSummary> findSummaries();
```

---

## 6. 常见坑

### 坑 1：以为 `record` 的访问器是 `getX()`

```java
public record Point(int x, int y) { }

Point p = new Point(1, 2);
p.getX();      // ❌ 编译错误
p.x();         // ✅
```

**框架兼容问题**：

- **Jackson 2.12+**：支持 `x()` 风格 ✅
- **旧版 Jackson / Gson**：可能找不到属性 ❌
- **JSP / Thymeleaf**：用 `getX()` 约定，可能不兼容 ⚠️
- **BeanUtils.copyProperties**：用 `getX()` 约定，**不兼容** ❌

**修**：需要 `getX()` 时手动加。

```java
public record Point(int x, int y) {
    public int getX() { return x; }      // 兼容旧框架
    public int getY() { return y; }
}
```

### 坑 2：`record` 里放数组

```java
public record Tags(String[] values) { }

new Tags(new String[]{"a"}).equals(new Tags(new String[]{"a"}));    // false
```

**原因**：`record` 生成的 `equals` 对数组用 `==`。

**修**：用 `List`。

### 坑 3：`record` 里的可变对象没防御性复制

见 3.9 节。

### 坑 4：紧凑构造方法里给字段赋值

```java
public record Point(int x, int y) {
    public Point {
        this.x = x;      // ❌ 编译错误：紧凑构造方法不能给字段赋值
    }
}
```

**修**：直接给**参数**赋值（不是字段）。

```java
public record Point(int x, int y) {
    public Point {
        x = Math.max(x, 0);      // ✅ 改参数，编译器会用改后的值赋值
    }
}
```

### 坑 5：自定义访问器导致 `equals` 不一致

见 2.5 节。

### 坑 6：`record` 用于 JPA 实体

见 5.4 节。

### 坑 7：`record` 的 `toString` 包含敏感信息

```java
public record LoginRequest(String username, String password) { }

log.info("login: {}", request);
// login: LoginRequest[username=admin, password=123456]  ← 密码泄漏！
```

**修**：覆盖 `toString`。

```java
public record LoginRequest(String username, String password) {
    @Override
    public String toString() {
        return "LoginRequest[username=" + username + ", password=***]";
    }
}
```

### 坑 8：`record` 不能有 `abstract` 方法

```java
public record Point(int x, int y) {
    public abstract void foo();      // ❌ 编译错误：record 是 final
}
```

### 坑 9：`record` 实现接口时忘记实现方法

```java
public interface Shape { double area(); }

public record Circle(double r) implements Shape { }    // ❌ 未实现 area()
```

### 坑 10：`record` 的组件名与 `Object` 方法冲突

```java
public record Foo(String toString) { }      // ❌ 编译错误：与 Object.toString() 冲突
public record Bar(int hashCode) { }         // ❌
public record Baz(String clone) { }         // ⚠️ 允许但危险
```

**组件名不能是**：`clone`、`finalize`、`getClass`、`hashCode`、`notify`、`notifyAll`、`toString`、`wait`。

### 坑 11：`record` 的序列化与 `serialVersionUID`

```java
public record User(String name) implements Serializable {
    private static final long serialVersionUID = 1L;    // ⚠️ 会被忽略
}
```

**`record` 忽略显式声明的 `serialVersionUID`**，使用**基于组件自动计算的**值。

**后果**：改了组件（加字段、改名）→ `serialVersionUID` 变化 → 反序列化失败。

**这是 `record` 序列化的设计选择**：**组件变了就是不同的类型**。

### 坑 12：`record` 的 `equals` 与 Hibernate 代理

```java
public record User(Long id, String name) { }

// Hibernate 代理？record 不能被代理（final）
// 所以 record 不能做延迟加载的实体
```

### 坑 13：`record` 的 `List.copyOf` 遇到 `null` 元素

```java
public record Team(List<String> members) {
    public Team {
        members = List.copyOf(members);      // 💥 元素为 null 时 NPE
    }
}

new Team(Arrays.asList("a", null));    // NullPointerException
```

**修**：先过滤或用 `Collections.unmodifiableList`。

```java
public record Team(List<String> members) {
    public Team {
        members = Collections.unmodifiableList(new ArrayList<>(members));    // 允许 null
    }
}
```

### 坑 14：`record` 的 `hashCode` 与 `BigDecimal`

```java
public record Money(BigDecimal amount, String currency) { }

new Money(new BigDecimal("1.0"), "CNY")
    .equals(new Money(new BigDecimal("1.00"), "CNY"));    // false（scale 不同）
```

**这是 `BigDecimal` 的固有问题**（第 5 章坑 12）。

**修**：构造时统一 `scale`。

```java
public record Money(BigDecimal amount, String currency) {
    public Money {
        amount = amount.setScale(2, RoundingMode.HALF_UP);    // 统一精度
    }
}
```

### 坑 15：`record` 与 `@Autowired` 构造注入

```java
@Component
public record OrderService(OrderRepository repo) { }    // ✅ Spring 4.3+ 支持
```

**Spring 支持 `record` 做 Bean**（单构造方法自动注入）。

**但**：`record` 的字段是 `final`，**不能用 `@Autowired` 字段注入**（本来也不推荐）。

---

## 7. 自测

### 概念问

**Q1：`record` 相比手写类，编译器生成了哪些东西？**

<details>
<summary>参考答案</summary>

**`public record Point(int x, int y) { }` 生成**：

| 生成物 | 内容 |
|---|---|
| **类声明** | `public final class Point extends java.lang.Record` |
| **字段** | `private final int x;` `private final int y;` |
| **规范构造方法** | `public Point(int x, int y) { this.x = x; this.y = y; }` |
| **访问器** | `public int x()` `public int y()` |
| **`equals`** | 所有组件相等 |
| **`hashCode`** | 基于所有组件（`invokedynamic`） |
| **`toString`** | `"Point[x=1, y=2]"` |

**反编译验证**：

```bash
javap -p Point.class
```

```
public final class Point extends java.lang.Record {
  private final int x;
  private final int y;
  public Point(int, int);
  public java.lang.String toString();
  public final int hashCode();
  public final boolean equals(java.lang.Object);
  public int x();
  public int y();
}
```

**注意 `hashCode` 和 `equals` 是 `final`**（防止子类覆盖，但 `record` 本来就是 `final`）。

**不生成的东西**：

- ❌ 无参构造方法
- ❌ `setter`
- ❌ `getX()` 风格访问器
- ❌ `Builder`
- ❌ 默认值

**`hashCode` 的实现**（`ObjectMethods`）：

```java
// 实际字节码
invokedynamic #0:makeHashCode:(Ljava/lang/invoke/MethodHandles$Lookup;Ljava/lang/String;
    Ljava/lang/invoke/TypeDescriptor;Ljava/lang/Class;[Ljava/lang/invoke/MethodHandle;)
    Ljava/lang/invoke/CallSite;
```

**`ObjectMethods.bootstrap` 会生成一个高度优化的 `hashCode`**，比 `Objects.hash(a, b)` 快（无数组分配、无装箱）。

</details>

**Q2：`record` 的紧凑构造方法有什么特殊之处？**

<details>
<summary>参考答案</summary>

**紧凑构造方法（Compact Constructor）** 是 `record` 独有的语法糖。

**三个特殊规则**：

**① 不写参数列表**

```java
public record Range(int from, int to) {
    public Range {          // ← 没有 (int from, int to)
        // ...
    }
}
```

**② 不能给字段赋值**

```java
public record Range(int from, int to) {
    public Range {
        this.from = from;    // ❌ 编译错误
        // 编译器会在末尾自动插入 this.from = from; this.to = to;
    }
}
```

**③ 可以给参数赋值（关键！）**

```java
public record Range(int from, int to) {
    public Range {
        if (from > to) {
            int tmp = from;
            from = to;
            to = tmp;        // ✅ 改的是参数（局部变量）
        }
        // 编译器用修改后的 from/to 赋值给字段
    }
}

new Range(10, 1).from();    // 1
new Range(10, 1).to();      // 10
```

**为什么允许改参数**：参数在紧凑构造方法里是**局部变量**，改它们不影响什么，但编译器生成的赋值语句会**用改后的值**。

**这提供了「规范化」的能力**：

```java
public record User(String name, String email) {
    public User {
        name = name == null ? "" : name.strip();              // 规范化
        email = email == null ? "" : email.toLowerCase(Locale.ROOT);
    }
}
```

**对比「普通构造方法」**：

```java
public record Range(int from, int to) {
    // 普通规范构造方法
    public Range(int from, int to) {
        if (from > to) {
            int tmp = from;
            from = to;
            to = tmp;
        }
        this.from = from;      // 必须手写赋值
        this.to = to;
    }
}
```

**紧凑构造方法的好处**：

1. **不用重复参数列表**（避免改组件时忘记改构造方法）
2. **不用手写 `this.x = x`**
3. **规范化逻辑集中在顶部**

**注意**：紧凑构造方法**不能调用 `this(...)`**（委托构造方法）。

```java
public record Range(int from, int to) {
    public Range {
        this(0, 0);      // ❌ 编译错误
    }
}
```

**但可以有额外的非规范构造方法**：

```java
public record Range(int from, int to) {
    // 规范构造方法（紧凑）
    public Range {
        if (from > to) throw new IllegalArgumentException();
    }

    // 额外的构造方法：必须委托给规范构造方法
    public Range(int to) {
        this(0, to);     // ✅ 委托
    }
}
```

</details>

**Q3：为什么 `record` 不能有额外的实例字段？**

<details>
<summary>参考答案</summary>

**因为 `record` 的语义是「所有状态都由组件构成」——这是「透明性」的要求**。

**如果允许额外字段**：

```java
public record Point(int x, int y) {
    private int cachedHash;      // 假设允许
}
```

**会破坏什么**：

**① `equals` / `hashCode` / `toString` 只考虑组件**

```java
Point p1 = new Point(1, 2);
Point p2 = new Point(1, 2);
p1.cachedHash = 100;
p2.cachedHash = 200;

p1.equals(p2);    // true（只比 x, y）
// 但两个对象的「完整状态」不同
```

**② 反序列化会丢失额外字段**

```java
// 序列化：只写组件
// 反序列化：走规范构造方法，只设组件
// cachedHash 永远是 0
```

**③ 破坏「值对象」的语义**

值对象的定义是：**两个对象的所有可观察状态都相等时，它们就是同一个值**。额外字段要么可观察（破坏 `equals` 契约），要么不可观察（那就没有存在的意义）。

**④ 与模式匹配冲突**

```java
case Point(int x, int y) -> ...    // 解构只关心组件
// 额外字段无法被解构
```

**允许的替代方案**：

**① 静态字段**

```java
public record Point(int x, int y) {
    private static final Point ORIGIN = new Point(0, 0);    // ✅
    private static int instanceCount;                        // ✅
}
```

**静态字段属于类，不属于实例**，不影响 `equals`。

**② 用方法代替字段**

```java
public record Point(int x, int y) {
    public int manhattanDistance() {        // ✅ 计算属性
        return Math.abs(x) + Math.abs(y);
    }
}
```

**③ 用组合**

```java
public record Point(int x, int y, Metadata metadata) {
    // 需要额外状态 → 变成组件
}
```

**④ 用普通类**

```java
// 真的需要缓存字段 → 用普通类
public final class ExpensivePoint {
    private final int x, y;
    private int cachedHash;      // 懒计算缓存
    // ...
}
```

**设计哲学**：

> **`record` 是「透明的数据」，不是「带数据的对象」。**
> 需要隐藏状态、缓存、可变性 → 用普通类。

</details>

### 对比问

**Q4：`record` 和 Lombok 的 `@Value` / `@Data` 有什么区别？**

<details>
<summary>参考答案</summary>

| | `record` | Lombok `@Value` | Lombok `@Data` |
|---|---|---|---|
| 不可变 | ✅ 强制 | ✅ | ❌（有 setter） |
| 访问器 | `x()` | `getX()` | `getX()` |
| `equals` | `instanceof` | `getClass()`（可配） | `getClass()` |
| 继承 | ❌ | ✅ | ✅ |
| 额外字段 | ❌ | ✅ | ✅ |
| 无参构造 | ❌ | ❌ | ✅（`@NoArgsConstructor`） |
| 依赖 | **无** | Lombok | Lombok |
| IDE 支持 | ✅ 原生 | 需插件 | 需插件 |
| 编译期可见 | ✅ | ❌ | ❌ |
| 序列化 | 走构造方法（安全） | 普通机制 | 普通机制 |
| 推荐 | **新项目值对象** | 需要继承时 | **不推荐**（可变） |

**关键差异 1：访问器命名**

```java
// record
public record Point(int x) { }
p.x();

// Lombok
@Value
public class Point { int x; }
p.getX();
```

**这影响框架兼容性**：

- **Jackson 2.12+**：两者都支持
- **BeanUtils / 老框架**：只认 `getX()`

**关键差异 2：`equals` 的实现**

```java
// record：instanceof（因为 final）
o instanceof Point p && p.x == x

// Lombok @Value：getClass()（因为可能被继承）
o != null && getClass() == o.getClass() && ...
```

**关键差异 3：序列化**

```java
// record：反序列化必须走规范构造方法 → 校验生效
// Lombok：普通反序列化 → 可以绕过构造方法（安全风险）
```

**关键差异 4：编译产物**

```java
// record：字节码里有 equals/hashCode/toString
// Lombok：注解处理器生成，IDE 里看不到源码
```

**这导致的问题**：

- **调试时**：Lombok 生成的代码在堆栈里显示为「合成方法」
- **代码审查时**：看不到实际逻辑
- **升级时**：Lombok 版本与 JDK 版本强耦合（JDK 21 需要 Lombok 1.18.30+）

**选择建议**：

| 场景 | 选择 |
|---|---|
| 新项目 + JDK 16+ + 值对象/DTO | **`record`** |
| 需要继承 | Lombok `@Value` |
| 老项目已用 Lombok | 保持 Lombok（一致性） |
| 需要 `getX()` 兼容旧框架 | Lombok 或 `record` + 手写 getter |
| JPA 实体 | Lombok `@Getter @Setter` |

**迁移建议**：**新代码用 `record`，老代码不动**。混用是可以的。

</details>

**Q5：`record` 的 `equals` 为什么用 `instanceof` 而不是 `getClass()`？**

<details>
<summary>参考答案</summary>

**因为 `record` 是 `final` 的，不存在子类，所以 `instanceof` 不会破坏对称性**。

**回顾第 5 章的规则**：

| 类 | 用哪个 | 原因 |
|---|---|---|
| `final` 类 | `instanceof` | 无子类 → 不会不对称 |
| 可继承类 | `getClass()` | 保证对称性 |

**`record` 是 `final`**：

```java
public record Point(int x, int y) { }

// 编译器生成
public final class Point extends Record { ... }
//            ↑ final
```

**所以 `instanceof` 是安全的**：

```java
// 不可能存在 class SubPoint extends Point
// 所以 o instanceof Point 等价于 o.getClass() == Point.class
```

**`instanceof` 的优势**：

**① 性能更好**

```java
// instanceof：一次类型检查
if (o instanceof Point p) { ... }

// getClass()：一次方法调用 + 一次引用比较
if (o != null && getClass() == o.getClass()) { ... }
```

**② 代码更简洁**

```java
// instanceof
return o instanceof Point p && x == p.x && y == p.y;

// getClass()
if (o == null || getClass() != o.getClass()) return false;
Point p = (Point) o;
return x == p.x && y == p.y;
```

**③ 代理友好**

虽然 `record` 不能被 Hibernate 代理（`final`），但**某些 AOP 框架可能生成代理**（如 Spring 的 CGLIB 对 `final` 类会失败，但字节码增强框架可能可以）。

**实际上 `record` 不能被 CGLIB 代理**（`final` 类无法继承），所以这一点不适用。

**④ 与 JDK 惯例一致**

JDK 中所有 `final` 类的 `equals` 都用 `instanceof`：

```java
// String（final）
public boolean equals(Object anObject) {
    if (this == anObject) return true;
    return (anObject instanceof String aString) && ...;
}

// Integer（final）
public boolean equals(Object obj) {
    if (obj instanceof Integer) { ... }
    return false;
}
```

**对比：可继承类的 `getClass()`**

```java
// AbstractList（可继承）
// 实际上 AbstractList 没有重写 equals

// java.util.Date（可继承但有 equals，历史错误）
public boolean equals(Object obj) {
    return obj instanceof Date && getTime() == ((Date) obj).getTime();
    // ⚠️ 这导致 java.sql.Timestamp 与 Date 的不对称问题
}
```

**`java.sql.Timestamp` 的著名 bug**：

```java
Date d = new Date(1000);
Timestamp t = new Timestamp(1000);

d.equals(t);    // true
t.equals(d);    // false  ← 不对称！
```

**原因**：`Timestamp.equals` 除了比时间还比 `nanos`，而 `Date.equals` 只比时间。

**这是 `instanceof` + 可继承类 + 子类加字段的经典失败案例**。

**`record` 从设计上避免了这个问题**：**`final` + 不能加字段**。

</details>

### 场景问

**Q6：你有一个 `Order` 类，需要在 Controller、Service、Mapper 三层传递。原来用普通类 + Lombok，现在想改成 `record`。需要注意什么？**

<details>
<summary>参考答案</summary>

**逐层检查**：

**① Controller 层**

```java
// 请求体
public record CreateOrderRequest(
        @NotNull Long userId,
        @NotEmpty List<OrderItemRequest> items
) {
    public CreateOrderRequest {
        items = List.copyOf(items);      // 防御性复制
    }
}

@PostMapping("/orders")
public OrderResponse create(@Valid @RequestBody CreateOrderRequest req) { }
```

**检查点**：

- **Jackson 版本**：需要 2.12+ 才原生支持 `record`
- **`@Valid` 校验**：注解放在组件上，会传播到字段和构造参数
- **`List` 防御性复制**：必须加，否则调用方可以改

**② Service 层**

```java
@Service
public class OrderService {
    private final OrderRepository repo;

    // ✅ Spring 4.3+ 支持 record 构造注入
    public OrderService(OrderRepository repo) { this.repo = repo; }

    public OrderResponse create(CreateOrderRequest req) {
        Order order = Order.create(req.userId(), req.items());
        repo.save(order);
        return OrderResponse.from(order);
    }
}
```

**检查点**：

- **`record` 做 Bean**：Spring 支持（单构造方法自动注入）
- **不能用 `@Autowired` 字段注入**（字段 `final`）
- **不能有可变状态**（如 `private int counter`）

**③ Mapper 层**

```java
public interface OrderMapper {
    @Select("SELECT * FROM orders WHERE id = #{id}")
    OrderRecord findById(Long id);      // ⚠️ 需要验证映射
}
```

**检查点**：

- **MyBatis 3.5.x+** 支持 `record` 结果映射
- **需要 `-parameters` 编译选项**（否则参数名丢失）
- **或显式 `resultMap`**（更稳妥）
- **列顺序必须匹配组件顺序**（自动映射时）

**推荐**：**显式 `resultMap`**。

```xml
<resultMap id="orderRecordMap" type="com.example.OrderRecord">
    <constructor>
        <idArg column="id" javaType="java.lang.Long"/>
        <arg column="order_no" javaType="java.lang.String"/>
        <arg column="amount" javaType="java.math.BigDecimal"/>
        <arg column="status" javaType="com.example.OrderStatus"/>
    </constructor>
</resultMap>
```

**④ 序列化/缓存**

```java
// Redis 缓存
@Cacheable("orders")
public OrderResponse getOrder(Long id) { }

// 需要 Serializable
public record OrderResponse(...) implements Serializable { }
```

**检查点**：

- **`record` 的序列化走构造方法**（安全，但组件改名会破坏兼容）
- **`serialVersionUID` 被忽略**（自动计算）
- **JSON 序列化**：Jackson 2.12+ OK

**⑤ 测试**

```java
@Test
void shouldCreateOrder() {
    CreateOrderRequest req = new CreateOrderRequest(1L, List.of(...));
    OrderResponse resp = service.create(req);

    // record 的 equals 让断言更简单
    assertThat(resp).isEqualTo(new OrderResponse(1L, "ORD001", ...));
}
```

**常见问题清单**：

| 问题 | 原因 | 修法 |
|---|---|---|
| Jackson 反序列化失败 | 版本 < 2.12 | 升级或用 `@JsonCreator` |
| MyBatis 映射为 `null` | 缺 `-parameters` | 加编译参数或 `resultMap` |
| BeanUtils 复制失败 | 访问器是 `x()` 不是 `getX()` | 手写 getter 或用 MapStruct |
| Thymeleaf 取不到值 | 同上 | 手写 `getX()` |
| JPA 报错 | `record` 不能做实体 | 用普通类 + `record` 做投影 |
| `List` 被外部修改 | 没防御性复制 | 构造方法里 `List.copyOf` |
| `toString` 泄漏敏感信息 | 默认输出所有字段 | 覆盖 `toString` |

**渐进式迁移建议**：

```
① 先迁 DTO（Controller 层，风险最低）
   ↓ 验证 Jackson 兼容
② 再迁内部值对象（Money、Range 等）
   ↓ 无外部依赖，最安全
③ 再迁 Service 的返回值
   ↓ 验证缓存序列化
④ Mapper 的查询结果最后迁（要验证映射）
   ↓
⑤ JPA 实体不迁（record 不支持）
```

**不要一次全改**。先在一个模块试点，验证框架兼容性。

</details>

**Q7：你需要一个「配置项」对象，包含 20 个字段，其中大部分有默认值。用 `record` 合适吗？**

<details>
<summary>参考答案</summary>

**不合适。`record` 的短板正是「大量可选字段 + 默认值」**。

**问题**：

```java
public record AppConfig(
        String host, int port, int timeout, int maxConnections,
        boolean ssl, String sslCert, String sslKey,
        // ... 还有 13 个
) { }
```

**三个痛点**：

**① 构造方法参数爆炸**

```java
new AppConfig("localhost", 8080, 3000, 100, false, null, null, ...);
// 谁记得住第 5 个参数是什么？
```

**② 没有默认值**

```java
// 必须传全部 20 个参数
new AppConfig("localhost", 8080, 3000, 100, false, null, null, ...);
```

**③ 加字段破坏所有调用方**

```java
// 加一个字段 → 所有 new AppConfig(...) 编译报错
```

**方案 1：`record` + `Builder`（推荐）**

```java
public record AppConfig(
        String host, int port, int timeout, int maxConnections
) {
    public static Builder builder() {
        return new Builder();
    }

    public static final class Builder {
        private String host = "localhost";      // 默认值
        private int port = 8080;
        private int timeout = 3000;
        private int maxConnections = 100;

        public Builder host(String host) { this.host = host; return this; }
        public Builder port(int port) { this.port = port; return this; }
        public Builder timeout(int timeout) { this.timeout = timeout; return this; }
        public Builder maxConnections(int n) { this.maxConnections = n; return this; }

        public AppConfig build() {
            return new AppConfig(host, port, timeout, maxConnections);
        }
    }
}

// 用法
AppConfig config = AppConfig.builder()
        .port(9090)
        .timeout(5000)
        .build();
```

**方案 2：`record` + 多个便捷构造方法**

```java
public record AppConfig(String host, int port, int timeout) {
    public AppConfig() {
        this("localhost", 8080, 3000);      // 默认值
    }

    public AppConfig(int port) {
        this("localhost", port, 3000);
    }
}
```

**缺点**：字段多了会爆炸（2^n 种组合）。

**方案 3：用普通类 + 可变字段（配置场景）**

```java
public class AppConfig {
    private String host = "localhost";
    private int port = 8080;
    // getter + setter
}
```

**优点**：简单，适合「读一次配置，之后只读」。

**缺点**：不是不可变，可能被意外修改。

**方案 4：用配置框架（生产环境推荐）**

```java
@ConfigurationProperties(prefix = "app")
public record AppConfig(
        String host, Integer port, Integer timeout
) {
    // Spring Boot 3 支持 record 绑定配置
    public AppConfig {
        host = host == null ? "localhost" : host;
        port = port == null ? 8080 : port;
        timeout = timeout == null ? 3000 : timeout;
    }
}
```

```yaml
# application.yml
app:
  host: localhost
  port: 8080
```

**Spring Boot 3 的特性**：`@ConfigurationProperties` 支持 `record`，且**未配置的字段传 `null`**（所以要用包装类型 + 构造方法赋默认值）。

**方案对比**：

| 方案 | 代码量 | 默认值 | 加字段影响 | 不可变 |
|---|---|---|---|---|
| `record` + `Builder` | 多 | ✅ | ✅ 无影响 | ✅ |
| `record` + 多构造方法 | 中 | ✅ | ❌ 要加构造方法 | ✅ |
| 普通类 | 少 | ✅（字段初始化） | ✅ | ❌ |
| `@ConfigurationProperties` | 少 | ✅ | ✅ | ✅ |

**选择建议**：

| 场景 | 方案 |
|---|---|
| 字段 ≤ 5 个 | 直接 `record`（全参构造） |
| 字段 6~15 个，有默认值 | `record` + `Builder` |
| 字段 > 15 个 | **拆成多个 `record`**（配置分组） |
| 从配置文件读 | `@ConfigurationProperties` + `record` |
| 需要运行时改 | 普通类（或 `record` + `with` 方法） |

**更好的建议：拆分配置**

```java
// ❌ 一个 20 字段的大配置
public record AppConfig(String host, int port, ...) { }

// ✅ 按职责拆分
public record AppConfig(
        ServerConfig server,
        DatabaseConfig database,
        CacheConfig cache
) { }

public record ServerConfig(String host, int port) {
    public ServerConfig {
        host = host == null ? "localhost" : host;
        port = port == 0 ? 8080 : port;
    }
}
```

**每个子配置字段少 → 直接 `record` 全参即可，不需要 Builder**。

**`record` 的 `with` 方法（模拟「修改」）**：

```java
public record AppConfig(String host, int port) {
    public AppConfig withHost(String host) {
        return new AppConfig(host, this.port);
    }
    public AppConfig withPort(int port) {
        return new AppConfig(this.host, port);
    }
}

// 用法
AppConfig c1 = new AppConfig("localhost", 8080);
AppConfig c2 = c1.withPort(9090);      // 新对象，c1 不变
```

**这是「不可变更新的标准模式」**（类似 Kotlin 的 `copy()`）。

</details>

---

## 8. 延伸阅读

| 想深入 | 看什么 |
|---|---|
| `equals` / `hashCode` 契约 | 本卷第 5 章 |
| `sealed` 与模式匹配 | 本卷第 4 章 3.4 |
| 不可变对象设计 | 《Effective Java》第 17 条 |
| JEP 395 Records | OpenJDK 文档 |
| JEP 440 Record Patterns | OpenJDK 文档 |
| 值对象与领域驱动设计 | 《领域驱动设计》第 5 章 |

---

**下一章** → [第 9 章 · 日期时间 API](09-日期时间API.md)