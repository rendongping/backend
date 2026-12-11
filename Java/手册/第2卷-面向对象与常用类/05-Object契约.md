# 第 5 章 · `Object` 契约：`equals` / `hashCode` / `toString`

> **一句话结论**：`Object` 的三个方法定义了 Java 对象的**基本契约**。
> 最关键的只有一条：**重写 `equals` 必须同时重写 `hashCode`，且两者必须基于同一组字段**。
> 违反这条契约，`HashMap`、`HashSet`、`List.contains` 全部会给出错误结果，而且**不报错、不抛异常**——这是最难查的 bug。

---

## 0. 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. `==` 和 `equals` 的区别？ | 第 1 卷第 2 章 2.4 |
| 2. 引用类型在栈和堆上怎么存？ | 第 1 卷第 5 章 |
| 3. 什么是哈希？ | 第 3 卷第 3 章（可先跳过，本章有补充） |

---

## 1. 它解决什么问题

### 1.1 默认的 `equals` 不够用

```java
public class Point {
    private final int x, y;

    public Point(int x, int y) {
        this.x = x;
        this.y = y;
    }
}

Point p1 = new Point(1, 2);
Point p2 = new Point(1, 2);

System.out.println(p1 == p2);          // false（不同对象）
System.out.println(p1.equals(p2));     // false ← 期望 true！
```

**原因**：`Object.equals` 的默认实现就是 `==`：

```java
public boolean equals(Object obj) {
    return (this == obj);
}
```

**业务上**，`Point(1,2)` 和 `Point(1,2)` 应该是「同一个点」。所以必须重写 `equals`。

### 1.2 默认的 `hashCode` 让 `HashMap` 失效

```java
Map<Point, String> map = new HashMap<>();
map.put(new Point(1, 2), "A");

System.out.println(map.get(new Point(1, 2)));    // null ← 期望 "A"
```

**原因**：`HashMap` 用 `hashCode()` 定位桶，用 `equals()` 在桶内比对。

- `new Point(1,2)` 两次的 `hashCode()` **不同**（默认基于对象地址）
- 所以定位到**不同的桶**，永远找不到

### 1.3 默认的 `toString` 无法阅读

```java
System.out.println(new Point(1, 2));
// Point@1b6d3586     ← 完全没用
```

**日志里出现这种输出，排查问题等于瞎猜**。

### 1.4 三个方法的职责

| 方法 | 职责 | 默认行为 | 是否该重写 |
|---|---|---|---|
| `equals(Object)` | **逻辑相等** | `==`（引用相等） | 值类型必须重写 |
| `hashCode()` | **哈希值**，供哈希容器定位 | 基于地址（近似） | 重写 `equals` 时必须 |
| `toString()` | **人类可读的字符串** | `类名@十六进制哈希` | 几乎总是 |

---

## 2. 核心原理

### 2.1 `equals` 的五条契约

`Object.equals` 的 Javadoc 规定了**五条必须遵守的规则**：

| 规则 | 含义 | 违反后果 |
|---|---|---|
| **自反性**（Reflexive） | `x.equals(x)` 必须为 `true` | 集合里找不到自己 |
| **对称性**（Symmetric） | `x.equals(y)` 为 `true` ⟺ `y.equals(x)` 为 `true` | `List.contains` 结果不稳定 |
| **传递性**（Transitive） | `x.equals(y)` 且 `y.equals(z)` ⟹ `x.equals(z)` | 集合行为不可预测 |
| **一致性**（Consistent） | 多次调用结果不变（前提是对象没被修改） | 哈希容器彻底失效 |
| **非空性**（Non-null） | `x.equals(null)` 必须为 `false` | 各种 NPE |

**这五条不是建议，是契约**。`HashMap`、`HashSet`、`ArrayList.contains`、`Stream.distinct` 全部依赖它们。

### 2.2 违反契约的经典案例

#### 违反对称性：`instanceof` + 可继承类

```java
public class Parent {
    private final String name;

    public Parent(String name) { this.name = name; }

    @Override
    public boolean equals(Object o) {
        if (!(o instanceof Parent)) return false;
        return Objects.equals(name, ((Parent) o).name);
    }
}

public class Child extends Parent {
    private final int extra;

    public Child(String name, int extra) {
        super(name);
        this.extra = extra;
    }

    @Override
    public boolean equals(Object o) {
        if (!(o instanceof Child c)) return false;
        return super.equals(c) && extra == c.extra;
    }
}

Parent p = new Parent("a");
Child c = new Child("a", 1);

p.equals(c);    // true  ← Parent.equals 只比 name
c.equals(p);    // false ← Child.equals 要求 o 是 Child
// 💥 违反对称性！
```

**这就是为什么《Effective Java》说：可继承的类用 `getClass()` 而不是 `instanceof`**。

```java
// ✅ 用 getClass() 保证对称
@Override
public boolean equals(Object o) {
    if (o == null || getClass() != o.getClass()) return false;
    Parent p = (Parent) o;
    return Objects.equals(name, p.name);
}

p.equals(c);    // false
c.equals(p);    // false
// ✅ 对称了
```

**但 `getClass()` 又违反里氏替换**：子类对象永远不等于父类对象，即使逻辑上应该相等。

**结论**：**不要给可继承的类写 `equals`**。要么把类改成 `final`，要么用组合而非继承。

#### 违反传递性：`BigDecimal` 的历史坑

```java
BigDecimal a = new BigDecimal("1.0");
BigDecimal b = new BigDecimal("1.00");

System.out.println(a.equals(b));              // false！scale 不同
System.out.println(a.compareTo(b) == 0);      // true

Set<BigDecimal> set = new HashSet<>();
set.add(a);
set.add(b);
System.out.println(set.size());               // 2（两个都进去了）
```

**`BigDecimal.equals` 同时比较 `value` 和 `scale`**：

- `new BigDecimal("1.0")` → `unscaledValue=10, scale=1`
- `new BigDecimal("1.00")` → `unscaledValue=100, scale=2`
- 值相等但 `scale` 不同 → `equals` 返回 `false`

**这是 `BigDecimal` 的「特性」，不是 bug**（Javadoc 明确说明了）。

**正确做法**：用 `compareTo() == 0` 判断数值相等。

```java
// ✅ 用 TreeSet + Comparator 按数值比较
Set<BigDecimal> set = new TreeSet<>(BigDecimal::compareTo);
set.add(new BigDecimal("1.0"));
set.add(new BigDecimal("1.00"));
System.out.println(set.size());    // 1
```

详见第 10 章。

#### 违反一致性：可变字段参与 `equals`

```java
public class MutablePoint {
    private int x, y;

    @Override
    public boolean equals(Object o) {
        if (!(o instanceof MutablePoint p)) return false;
        return x == p.x && y == p.y;      // ⚠️ 字段可变
    }

    @Override
    public int hashCode() {
        return Objects.hash(x, y);        // ⚠️ 哈希值会变
    }

    public void setX(int x) { this.x = x; }
}

Set<MutablePoint> set = new HashSet<>();
MutablePoint p = new MutablePoint(1, 2);
set.add(p);
System.out.println(set.contains(p));    // true

p.setX(3);                              // 改了字段
System.out.println(set.contains(p));    // false ← 但对象还在 set 里！
System.out.println(set.size());         // 1
```

**后果**：对象变成了集合里「找不到但确实存在」的幽灵，**内存泄漏**。

**结论**：**参与 `equals` / `hashCode` 的字段必须是不可变的**。

### 2.3 `hashCode` 的三条契约

| 规则 | 含义 |
|---|---|
| **一致性** | 对象未修改时，多次调用 `hashCode()` 必须返回相同值 |
| **相等对象哈希相同** | `x.equals(y)` 为 `true` ⟹ `x.hashCode() == y.hashCode()` |
| **不等对象哈希可相同** | `x.equals(y)` 为 `false` 时，哈希值**可以**相同（哈希冲突） |

**注意第三条**：哈希相同**不**代表相等。这是哈希表的正常现象（不同对象落到同一个桶）。

**关键推论（反命题不成立）**：

```java
x.hashCode() == y.hashCode()    // 不能推出 x.equals(y) 为 true
x.equals(y) == true             // 必然推出 x.hashCode() == y.hashCode()
```

### 2.4 为什么 `equals` 和 `hashCode` 必须一起重写

**`HashMap.get(key)` 的查找过程**：

```
① 计算 key.hashCode()，经过扰动函数得到 hash
② hash & (capacity - 1) 定位到桶（数组下标）
③ 遍历桶内的链表/红黑树
④ 对每个节点：先比 hash，再比 ==，最后比 equals
⑤ 找到则返回 value，否则返回 null
```

**图示**：

```
HashMap 内部数组（capacity = 16）
┌────┬────┬────┬────┬────┬────┬────┬────┐
│ 0  │ 1  │ 2  │ 3  │ .. │    │    │ 15 │
└────┴────┴────┴────┴────┴────┴────┴────┘
              │
              ▼  hash & 15 == 2 的 key 都在这里
        ┌──────────┐
        │ Node(K,V)│ → Node(K,V) → null
        └──────────┘
           ↑ 桶内靠 equals 比对
```

**只重写 `equals` 不重写 `hashCode`**：

```java
public class Point {
    private final int x, y;

    @Override
    public boolean equals(Object o) {
        if (!(o instanceof Point p)) return false;
        return x == p.x && y == p.y;
    }
    // ❌ 没重写 hashCode
}

Map<Point, String> map = new HashMap<>();
map.put(new Point(1, 2), "A");
map.get(new Point(1, 2));    // null
```

**过程**：

1. `put` 时：`hashCode()` = `0x1234`（默认基于地址）→ 桶 4 → 存入
2. `get` 时：`hashCode()` = `0x5678`（新对象，不同地址）→ 桶 8 → **桶 8 是空的** → 返回 `null`
3. **连 `equals` 都没被调用**

**只重写 `hashCode` 不重写 `equals`**：

```java
// 两个不同对象 hashCode 相同，但 equals 是 ==
map.put(p1, "A");
map.get(p2);    // 定位到同一个桶，但 equals 返回 false → null
```

**结论**：**必须同时重写，且基于同一组字段**。

### 2.5 一个正确的 `equals` 模板

```java
public final class Point {
    private final int x;
    private final int y;

    public Point(int x, int y) {
        this.x = x;
        this.y = y;
    }

    @Override
    public boolean equals(Object o) {
        // ① 自反性快速路径（性能优化）
        if (this == o) return true;

        // ② 类型检查 + 非空检查（合并在一步）
        //    o == null 时 instanceof 返回 false，所以不用单独判 null
        if (!(o instanceof Point p)) return false;

        // ③ 逐字段比较
        return x == p.x && y == p.y;
    }

    @Override
    public int hashCode() {
        // 基础类型用对应包装类的 hashCode
        return 31 * Integer.hashCode(x) + Integer.hashCode(y);
        // 或 JDK 7+ 的便捷方法：
        // return Objects.hash(x, y);
    }

    @Override
    public String toString() {
        return "Point{x=" + x + ", y=" + y + "}";
    }
}
```

**逐行解释**：

| 步骤 | 代码 | 作用 |
|---|---|---|
| ① | `if (this == o) return true;` | 引用相同必然相等，省去后续开销 |
| ② | `if (!(o instanceof Point p)) return false;` | 同时处理 `null` 和类型错误 |
| ③ | `x == p.x && y == p.y` | 逐字段比较 |

**为什么 `instanceof` 能处理 `null`**：

```java
Object o = null;
System.out.println(o instanceof Point);    // false（不抛 NPE）
```

Java 规范：`instanceof` 对 `null` 一律返回 `false`。

**为什么用 `final class`**：避免子类破坏对称性（见 2.2 节）。

### 2.6 `hashCode` 的写法

**写法 1：`Objects.hash()`（最简洁，但有开销）**

```java
@Override
public int hashCode() {
    return Objects.hash(x, y, name);
}
```

**内部实现**：

```java
public static int hash(Object... values) {
    return Arrays.hashCode(values);    // ① 创建数组
}
```

**问题**：每次调用都**创建一个 `Object[]`**（可变参数），有 GC 压力。**高频调用的场景（如 `HashMap` 的 key）不要用**。

**写法 2：手写（推荐用于性能敏感场景）**

```java
@Override
public int hashCode() {
    int result = Integer.hashCode(x);
    result = 31 * result + Integer.hashCode(y);
    result = 31 * result + Objects.hashCode(name);     // 处理 null
    return result;
}
```

**为什么用 31**：

1. **31 是奇素数**：乘法不容易产生碰撞
2. **`31 * i == (i << 5) - i`**：JIT 可以优化成移位和减法
3. **这是《Effective Java》的推荐，也是 JDK 源码的惯例**

**写法 3：`record`（JDK 16+，自动生成）**

```java
public record Point(int x, int y) { }
```

编译器自动生成 `equals`、`hashCode`、`toString`，**都是基于所有组件字段**，且**完全符合契约**。

**这是现代 Java 的首选**——除非有特殊需求，不要手写。

### 2.7 `Objects` 工具类

```java
import java.util.Objects;

// ① null 安全的 equals
Objects.equals(a, b);        // a 为 null 时不会 NPE

// ② null 检查
Objects.requireNonNull(obj);                    // null 则抛 NPE
Objects.requireNonNull(obj, "obj 不能为空");     // 自定义消息

// ③ null 安全 hash
Objects.hashCode(obj);       // obj 为 null 返回 0

// ④ 多字段 hash
Objects.hash(a, b, c);

// ⑤ null 时用默认值
Objects.requireNonNullElse(obj, defaultValue);         // JDK 9+
Objects.requireNonNullElseGet(obj, () -> compute());   // JDK 9+

// ⑥ toString 的 null 处理
Objects.toString(obj, "N/A");
```

**`Objects.equals` 的源码**：

```java
public static boolean equals(Object a, Object b) {
    return (a == b) || (a != null && a.equals(b));
}
```

**注意**：它先比引用（快），再调 `a.equals(b)`。所以 `a` 为 `null` 时走 `a == b` 分支，不会 NPE。

### 2.8 `toString` 的契约与规范

**Javadoc 要求**：

> 返回一个「简洁但信息丰富、易于阅读」的字符串。建议所有子类重写此方法。

**格式约定**（《Effective Java》推荐）：

```java
// 格式：类名{字段1=值1, 字段2=值2}
return "Point{x=" + x + ", y=" + y + "}";
```

**为什么这个格式好**：

1. **可读**：一眼看出是哪个类的哪个字段
2. **可解析**：日志系统、调试器能识别
3. **可搜索**：`grep "x=1"` 能找到

**绝对不要在 `toString` 里做的事**：

| 禁止 | 原因 |
|---|---|
| 输出密码、token、身份证号 | 日志泄漏 |
| 输出超大集合 | 日志爆炸 |
| 抛异常 | 调试时二次崩溃 |
| 依赖可变状态做复杂计算 | 性能问题 |
| 输出 `this` 造成递归 | `StackOverflowError` |

**递归的坑**：

```java
public class Node {
    private Node parent;

    @Override
    public String toString() {
        return "Node{parent=" + parent + "}";    // 💥 无限递归
    }
}
```

**因为 `parent` 的 `toString` 又会输出它的 `parent`**……

**修**：只输出 ID。

```java
@Override
public String toString() {
    return "Node{id=" + id + ", parentId=" + (parent == null ? null : parent.id) + "}";
}
```

**敏感字段的处理**：

```java
public class User {
    private String name;
    private String password;

    @Override
    public String toString() {
        return "User{name='" + name + "', password='***'}";    // ✅ 脱敏
    }
}
```

---

## 3. 正确用法

### 3.1 `equals` 实现检查清单

写 `equals` 时逐条对照：

- [ ] 参数类型是 `Object`（不是自己）
- [ ] 第一行 `if (this == o) return true;`
- [ ] 用 `instanceof`（`final` 类）或 `getClass()`（可继承类）
- [ ] 所有「逻辑上决定相等」的字段都参与比较
- [ ] 用 `Objects.equals()` 比较引用类型字段
- [ ] 用 `==` 比较基础类型字段
- [ ] 用 `Float.compare` / `Double.compare` 比较浮点（不要用 `==`）
- [ ] 加了 `@Override`
- [ ] **同时重写了 `hashCode`**

**浮点比较的坑**：

```java
// ❌ 用 == 比较 float/double
return this.price == other.price;      // NaN != NaN，-0.0 == 0.0

// ✅ 用包装类的 compare
return Double.compare(this.price, other.price) == 0;
```

**`Double.compare` 的语义**：

- `Double.compare(NaN, NaN) == 0` → `NaN` 等于自己（符合自反性）
- `Double.compare(-0.0, 0.0) != 0` → `-0.0` 不等于 `0.0`（符合 IEEE 754）

### 3.2 `record`：现代首选

```java
public record Point(int x, int y) { }
```

**自动生成**：

```java
// 等价于手写
public final class Point extends Record {
    private final int x;
    private final int y;

    public Point(int x, int y) { this.x = x; this.y = y; }
    public int x() { return x; }
    public int y() { return y; }

    @Override public boolean equals(Object o) {
        return o instanceof Point p && p.x == x && p.y == y;
    }

    @Override public int hashCode() {
        return 31 * Integer.hashCode(x) + Integer.hashCode(y);    // 实际用的是 invokedynamic
    }

    @Override public String toString() {
        return "Point[x=" + x + ", y=" + y + "]";
    }
}
```

**`record` 的 `equals` 用的是 `instanceof`**（因为 `record` 是 `final`，不存在子类问题）。

**自定义 `equals`（罕见，但要会）**：

```java
public record User(String email, String name) {
    @Override
    public boolean equals(Object o) {
        // 只按 email 判断相等
        return o instanceof User u && Objects.equals(email, u.email);
    }

    @Override
    public int hashCode() {
        return Objects.hashCode(email);
    }
}
```

**注意**：`record` 只允许「收紧」语义，不能引入可变状态。

### 3.3 什么时候不该重写 `equals`

**情况 1：类的每个实例本身就是唯一的**

```java
// 线程、连接、事务：两个对象就是两个不同的东西
public class Connection {
    // 不重写 equals，用默认的引用相等
}
```

**情况 2：类不需要「逻辑相等」的概念**

```java
public class ThreadPoolExecutor {
    // 两个线程池不「相等」，只比较是不是同一个
}
```

**情况 3：父类已经重写了，子类不需要改**

```java
// 子类没有新增参与相等判断的字段
public class SpecialPoint extends Point {
    // 没有新字段，继承父类的 equals 即可
}
```

**情况 4：可继承的类且无法保证对称性**

**《Effective Java》的建议**：**不要给可继承的类写 `equals`**。要么 `final`，要么用组合。

### 3.4 `toString` 的最佳实践

**模板 1：简单字段拼接**

```java
@Override
public String toString() {
    return "User{id=" + id + ", name='" + name + "'}";
}
```

**模板 2：`StringBuilder`（多字段）**

```java
@Override
public String toString() {
    StringBuilder sb = new StringBuilder("Order{");
    sb.append("id=").append(id);
    sb.append(", amount=").append(amount);
    sb.append(", status=").append(status);
    sb.append('}');
    return sb.toString();
}
```

**模板 3：`String.format`（需要格式化）**

```java
@Override
public String toString() {
    return String.format("Order{id=%d, amount=%.2f, status=%s}", id, amount, status);
}
```

**性能提示**：`toString` 通常不在热路径上，**可读性优先**。但**避免在日志级别未开启时构造字符串**：

```java
// ❌ 即使 debug 没开也会构造字符串
log.debug("order={}", order.toString());

// ✅ 用占位符，SLF4J 会延迟构造
log.debug("order={}", order);
```

**Lombok 的 `@ToString`**：

```java
@ToString
public class User {
    private Long id;
    private String name;
    @ToString.Exclude
    private String password;      // 排除敏感字段
}
```

**注意**：Lombok 是编译期代码生成，**会出现在 IDE 里但不在源码里**，排查问题时要注意。

### 3.5 `getClass()` vs `instanceof` 的选择

```java
// 选择 1：instanceof（用于 final 类）
public final class Point {
    @Override
    public boolean equals(Object o) {
        return o instanceof Point p && x == p.x && y == p.y;
    }
}

// 选择 2：getClass()（用于可继承类）
public class Base {
    @Override
    public boolean equals(Object o) {
        if (o == null || getClass() != o.getClass()) return false;
        Base b = (Base) o;
        return Objects.equals(field, b.field);
    }
}
```

**决策表**：

| 类 | 用哪个 | 理由 |
|---|---|---|
| `final` 类 | `instanceof` | 没有子类，不会不对称 |
| `record` | `instanceof`（编译器生成） | `record` 是 `final` |
| 可继承类 | `getClass()` | 保证对称性 |
| 抽象类 | **不写 `equals`** | 无法保证子类契约 |

**`getClass()` 的代价**：

```java
class Base { /* getClass() 版本 */ }
class Child extends Base { }

new Base("a").equals(new Child("a"));    // false
new Child("a").equals(new Base("a"));    // false
// ✅ 对称，但子类对象永远不等于父类对象
```

**如果业务上 `Child("a")` 应该等于 `Base("a")`**，那就**不该用继承**——用组合。

---

## 4. 版本对照

| 特性 | 版本 | 说明 |
|---|---|---|
| `Object.equals` / `hashCode` / `toString` | 1.0 | |
| `Objects.equals` / `hash` | **JDK 7** | `java.util.Objects` |
| `Integer.hashCode(int)` 等静态方法 | **JDK 8** | 避免装箱 |
| `Objects.requireNonNullElse` | **JDK 9** | null 默认值 |
| `record` 自动生成三方法 | **JDK 16** | 现代首选 |

**旧写法对照**：

```java
// ❌ JDK 7 之前：手写 null 检查
@Override
public boolean equals(Object o) {
    if (o == null) return false;
    if (!(o instanceof Point)) return false;
    Point p = (Point) o;
    if (this.x != p.x) return false;
    if (this.y != p.y) return false;
    if (this.name == null) {
        if (p.name != null) return false;
    } else if (!this.name.equals(p.name)) {
        return false;
    }
    return true;
}

// ✅ JDK 7+
@Override
public boolean equals(Object o) {
    return o instanceof Point p
        && x == p.x
        && y == p.y
        && Objects.equals(name, p.name);
}
```

```java
// ❌ JDK 16 之前：手写整个类
public final class Point {
    private final int x, y;
    public Point(int x, int y) { this.x = x; this.y = y; }
    public int x() { return x; }
    public int y() { return y; }
    @Override public boolean equals(Object o) { ... }
    @Override public int hashCode() { ... }
    @Override public String toString() { ... }
}

// ✅ JDK 16+
public record Point(int x, int y) { }
```

---

## 5. 对比与选型

### 5.1 `==` vs `equals`

| | `==` | `equals` |
|---|---|---|
| 适用类型 | 基础类型 + 引用类型 | 只能引用类型 |
| 比较内容 | 基础类型比**值**，引用类型比**地址** | 由实现决定（默认比地址） |
| 能否重写 | ❌ | ✅ |
| 性能 | 极快 | 取决于实现 |
| 用途 | 判断「是不是同一个」 | 判断「逻辑上是否相等」 |

```java
Integer a = 127, b = 127;
Integer c = 128, d = 128;

System.out.println(a == b);          // true（Integer 缓存 -128~127）
System.out.println(c == d);          // false（超出缓存范围）
System.out.println(c.equals(d));     // true

String s1 = "abc";
String s2 = new String("abc");
System.out.println(s1 == s2);        // false
System.out.println(s1.equals(s2));   // true
```

**规则**：**引用类型比较一律用 `equals`**（`null` 检查用 `==`）。

### 5.2 `Objects.hash` vs 手写

| | `Objects.hash(...)` | 手写 `31 *` |
|---|---|---|
| 简洁性 | ✅ 一行 | 多行 |
| 性能 | ❌ 每次创建 `Object[]` | ✅ 无额外分配 |
| 可读性 | ✅ 好 | 一般 |
| 适用 | 低频调用、非哈希 key | 高频调用、哈希 key |

**性能对比（粗略）**：

```java
// Objects.hash(a, b, c)
// → 创建 Object[3] → 遍历 → 计算
// 约 10~20 ns

// 手写
// 约 2~5 ns
```

**建议**：

- 普通 DTO / VO → `Objects.hash`
- 高频 `HashMap` 的 key → 手写或 `record`
- 已经有 `record` → 什么都不用写

### 5.3 `record` vs 手写类

| | `record` | 手写类 |
|---|---|---|
| 代码量 | 1 行 | 40+ 行 |
| `equals` / `hashCode` / `toString` | 自动 | 手写 |
| 不可变性 | ✅ 强制 | 需自觉 |
| 能否继承 | ❌ `final` | ✅ |
| 能否有可变字段 | ❌ | ✅ |
| 能否自定义 `equals` | ✅（罕见） | ✅ |
| 适合 | 值对象、DTO、消息 | 有行为的实体 |

**选型**：

- **纯数据载体** → `record`
- **有业务行为的实体**（如 JPA 实体）→ 普通类（JPA 要求无参构造 + 可变字段）
- **需要继承** → 普通类

---

## 6. 常见坑

### 坑 1：重写 `equals` 不重写 `hashCode`

```java
@Override public boolean equals(Object o) { ... }
// ❌ 忘了 hashCode
```

**现象**：`HashMap.get()` 返回 `null`，`HashSet.contains()` 返回 `false`，但 `List.contains()` 正常（`List` 不用哈希）。

**这是最经典的 Java 坑**。

### 坑 2：`equals` 参数写成自己的类型

```java
public boolean equals(Point p) { ... }     // ❌ 这是重载，不是重写！
```

**结果**：`Objects.equals`、`HashMap` 调的还是 `Object.equals`（引用比较）。

**修**：参数必须是 `Object`，并加 `@Override`。

### 坑 3：`hashCode` 用了可变字段

```java
private int x;
@Override public int hashCode() { return x; }    // ⚠️ x 可变
```

**后果**：对象放进 `HashSet` 后改字段，就再也找不到了（内存泄漏）。

### 坑 4：`equals` 用了 `==` 比较引用字段

```java
@Override
public boolean equals(Object o) {
    if (!(o instanceof User u)) return false;
    return this.name == u.name;      // ❌ 比地址
}
```

**修**：`Objects.equals(this.name, u.name)`。

### 坑 5：`equals` 用了 `==` 比较 `Double`

```java
return this.price == other.price;     // ❌ NaN != NaN
```

**修**：`Double.compare(this.price, other.price) == 0`。

### 坑 6：`instanceof` + 可继承类导致不对称

见 2.2 节。

### 坑 7：`equals` 忘记比较新增字段

```java
public class User {
    private String name;
    private String email;      // 新增

    @Override
    public boolean equals(Object o) {
        return o instanceof User u && Objects.equals(name, u.name);
        // ❌ 忘了比 email
    }
}
```

**结果**：两个 `email` 不同的 `User` 被认为相等。

**防护**：加单元测试，或直接用 `record`。

### 坑 8：`hashCode` 返回常量

```java
@Override
public int hashCode() {
    return 42;      // ❌ 所有对象哈希相同
}
```

**虽然符合契约**（相等对象哈希相同），但**所有对象落到同一个桶**，`HashMap` 退化成链表，O(1) → O(n)。

### 坑 9：`toString` 里输出敏感信息

```java
@Override
public String toString() {
    return "User{password='" + password + "'}";    // ❌ 日志泄漏
}
```

### 坑 10：`toString` 无限递归

```java
class Node {
    private Node parent;
    @Override public String toString() {
        return "Node{parent=" + parent + "}";    // 💥 栈溢出
    }
}
```

**修**：只输出 ID，或用 `System.identityHashCode(parent)`。

### 坑 11：`equals` 里抛异常

```java
@Override
public boolean equals(Object o) {
    return this.name.equals(((User) o).name);    // 💥 o 不是 User 时 ClassCastException
}
```

**修**：先 `instanceof` 检查。

### 坑 12：`BigDecimal` 用 `equals` 判等

```java
new BigDecimal("1.0").equals(new BigDecimal("1.00"));    // false
```

**修**：`compareTo() == 0`。

### 坑 13：数组字段用 `equals`

```java
private int[] values;

@Override
public boolean equals(Object o) {
    return Arrays.equals(values, ((X) o).values);    // ✅ 正确
    // return Objects.equals(values, other.values);  // ❌ 比数组引用
}
```

**修**：`Arrays.equals`（一维）/ `Arrays.deepEquals`（多维）。

### 坑 14：`equals` 里用了 `getClass()` 但类有代理

```java
// Hibernate / Spring AOP 生成的代理类
user.getClass() != proxy.getClass();      // 永远不等
```

**现象**：从数据库查出的实体和缓存里的实体不 `equals`。

**修**：用 `instanceof`（如果类是 `final` 或有明确层次），或用业务 ID 判等。

### 坑 15：`Objects.hash` 传数组

```java
int[] arr = {1, 2, 3};
Objects.hash(arr);      // ⚠️ 只用了数组的引用，不是内容
```

**原因**：`Objects.hash(Object... values)` 把 `arr` 当成**一个**元素（`Object[]` 里套 `int[]`），然后调 `arr.hashCode()`（引用哈希）。

**修**：

```java
Arrays.hashCode(arr);       // ✅ 一维
Arrays.deepHashCode(arr2d); // ✅ 多维
```

---

## 7. 自测

### 概念问

**Q1：为什么重写 `equals` 必须重写 `hashCode`？**

<details>
<summary>参考答案</summary>

**因为哈希容器（`HashMap` / `HashSet` / `ConcurrentHashMap`）的查找分两步：先用 `hashCode` 定位桶，再用 `equals` 在桶内比对**。

**只重写 `equals` 会怎样**：

```java
public class Point {
    private final int x, y;

    @Override
    public boolean equals(Object o) {
        return o instanceof Point p && x == p.x && y == p.y;
    }
    // 没重写 hashCode → 用 Object 的（基于地址）
}

Map<Point, String> map = new HashMap<>();
map.put(new Point(1, 2), "A");           // hashCode = 0x1234 → 桶 4
map.get(new Point(1, 2));                // hashCode = 0x5678 → 桶 8 → 空 → null
```

**关键**：`get` 时算出的哈希不同，定位到**不同的桶**，**根本不会调用 `equals`**。

**契约要求**：

> `x.equals(y)` 为 `true` ⟹ `x.hashCode() == y.hashCode()`

**逆命题不要求**：哈希相同不意味着相等（哈希冲突是正常的）。

**图示**：

```
正确实现：
  x.equals(y) = true  →  x.hashCode() == y.hashCode()  →  同一个桶  →  equals 确认  →  找到 ✓

只重写 equals：
  x.equals(y) = true  →  x.hashCode() != y.hashCode()  →  不同桶  →  找不到 ✗
```

**验证方法**：

```java
Point p1 = new Point(1, 2);
Point p2 = new Point(1, 2);

System.out.println(p1.equals(p2));              // true
System.out.println(p1.hashCode() == p2.hashCode());   // 必须也是 true
```

</details>

**Q2：`equals` 的五条契约是什么？各举一个违反的例子。**

<details>
<summary>参考答案</summary>

| 契约 | 定义 | 违反示例 |
|---|---|---|
| **自反性** | `x.equals(x)` 恒为 `true` | `return false;` 直接返回 |
| **对称性** | `x.equals(y)` ⟺ `y.equals(x)` | `instanceof` + 可继承类 |
| **传递性** | `x=y` 且 `y=z` ⟹ `x=z` | 父子类混合比较 |
| **一致性** | 对象未变时结果恒定 | 参与比较的字段可变 |
| **非空性** | `x.equals(null)` 为 `false` | 抛 NPE |

**违反对称性（最常见）**：

```java
class Parent {
    @Override public boolean equals(Object o) {
        return o instanceof Parent p && Objects.equals(name, p.name);
    }
}
class Child extends Parent {
    @Override public boolean equals(Object o) {
        return o instanceof Child c && super.equals(c) && extra == c.extra;
    }
}

new Parent("a").equals(new Child("a", 1));    // true
new Child("a", 1).equals(new Parent("a"));    // false  💥
```

**违反传递性**：

```java
class ColorPoint extends Point {
    private final Color color;
    // 如果 equals 只比 color（忽略坐标），可能传递性断裂
}
```

**违反一致性**：

```java
class Mutable {
    private int x;
    @Override public boolean equals(Object o) {
        return o instanceof Mutable m && x == m.x;    // x 可变
    }
}
```

**违反非空性**：

```java
@Override
public boolean equals(Object o) {
    return this.name.equals(((User) o).name);    // o 为 null 时 NPE
}
```

**为什么这些契约重要**：`HashMap`、`HashSet`、`List.contains`、`Stream.distinct` 的算法**都建立在契约成立的前提上**。违反契约 → 行为不可预测，且**不报错**。

</details>

**Q3：`getClass()` 和 `instanceof` 在 `equals` 里怎么选？**

<details>
<summary>参考答案</summary>

| | `instanceof` | `getClass()` |
|---|---|---|
| 对称性 | ❌ 可继承类会破坏 | ✅ 保证 |
| 里氏替换 | ✅ 子类可等于父类 | ❌ 子类永不等于父类 |
| 适用 | `final` 类、`record` | 可继承类 |
| 代理兼容 | ✅ 代理对象也能匹配 | ❌ 代理类 `getClass()` 不同 |

**决策规则**：

```
类是 final 吗（或 record）？
├─ 是 → instanceof（安全，且支持代理）
└─ 否 → getClass()（保证对称性）
     └─ 但如果真的需要子类等于父类 → 说明不该用继承，改用组合
```

**`instanceof` 的对称性问题**：

```java
class Parent {
    public boolean equals(Object o) {
        return o instanceof Parent p && ...;    // Child 也是 Parent
    }
}
class Child extends Parent {
    public boolean equals(Object o) {
        return o instanceof Child c && ...;     // Parent 不是 Child
    }
}
// p.equals(c) = true，c.equals(p) = false → 不对称
```

**`getClass()` 的严格性问题**：

```java
class Parent {
    public boolean equals(Object o) {
        return o != null && getClass() == o.getClass() && ...;
    }
}
// 即使 Child 没有新增字段，Child 也不等于 Parent
```

**Hibernate / JPA 的坑**：

```java
User user = em.find(User.class, 1L);           // 可能是 HibernateProxy
user.getClass() != User.class;                 // true（代理类）
// 用 getClass() 会导致 equals 永远 false
```

**修**：用 `instanceof` + 业务 ID 判断，或用 `Hibernate.getClass(user)` 取真实类型。

**《Effective Java》的原话**：

> 如果类允许继承，用 `getClass()`；如果类是 `final`，用 `instanceof`。
> 但更好的做法是：**不要给可继承的类写 `equals`**。

</details>

### 对比问

**Q4：`Objects.hash(a, b)` 和手写 `31 * a.hashCode() + b.hashCode()` 有什么区别？怎么选？**

<details>
<summary>参考答案</summary>

**功能上等价**（都是把多个字段的哈希组合成一个），但**性能和可控性不同**。

**`Objects.hash` 的实现**：

```java
public static int hash(Object... values) {
    return Arrays.hashCode(values);
}

// Arrays.hashCode
public static int hashCode(Object a[]) {
    if (a == null) return 0;
    int result = 1;
    for (Object element : a) {
        result = 31 * result + (element == null ? 0 : element.hashCode());
    }
    return result;
}
```

**问题**：

1. **每次调用创建 `Object[]`**（可变参数）→ GC 压力
2. **基础类型自动装箱**（`int` → `Integer`）→ 额外对象
3. **无法控制字段顺序和权重**

**性能对比**：

```java
// Objects.hash(x, y) 在热路径上
// - 创建 Object[2]
// - 装箱 2 个 Integer
// - 遍历计算
// 约 15~25 ns

// 手写
int result = Integer.hashCode(x);
result = 31 * result + Integer.hashCode(y);
// 约 2~3 ns
```

**选择**：

| 场景 | 选择 |
|---|---|
| 普通 DTO，`hashCode` 调用不频繁 | `Objects.hash`（简洁优先） |
| `HashMap` 的 key，高频调用 | 手写 `31 *` |
| JDK 16+ | 用 `record`（编译器生成最优实现） |
| 需要与其他框架兼容 | 手写（可控） |

**`record` 生成的 `hashCode`**：

```java
public record Point(int x, int y) { }

// 编译器生成（用 invokedynamic + ObjectMethods.bootstrap）
// 内部等价于：
int hashCode() {
    int result = 1;
    result = 31 * result + Integer.hashCode(x);
    result = 31 * result + Integer.hashCode(y);
    return result;
}
```

**无额外分配，性能最优**。

**注意 `Objects.hash` 的数组坑**：

```java
int[] arr = {1, 2, 3};
Objects.hash(arr);       // ⚠️ 把 arr 当成一个 Object，调 arr.hashCode()（引用哈希）
Arrays.hashCode(arr);    // ✅ 按内容计算
```

</details>

**Q5：`==` 和 `equals` 什么时候用哪个？**

<details>
<summary>参考答案</summary>

| 场景 | 用 |
|---|---|
| 基础类型比较 | `==` |
| 判断引用是否为 `null` | `==` |
| 判断两个引用是否指向同一对象 | `==`（`this == o` 快速路径） |
| 判断两个对象逻辑上是否相等 | `equals` |
| 枚举比较 | `==`（枚举实例唯一） |
| `String` 内容比较 | `equals`（**不要用 `==`**） |

**`==` 对引用类型的语义**：**比较对象地址**。

```java
String s1 = "abc";              // 常量池
String s2 = "abc";              // 同一个常量池对象
String s3 = new String("abc");  // 堆上新对象

s1 == s2        // true（同一个对象）
s1 == s3        // false（不同对象）
s1.equals(s3)   // true（内容相同）
```

**`Integer` 缓存的坑**：

```java
Integer a = 127, b = 127;
Integer c = 128, d = 128;

a == b    // true（-128~127 走 IntegerCache）
c == d    // false（超出范围，新对象）
```

**规则**：**包装类型一律用 `equals`**。

**枚举可以放心用 `==`**：

```java
enum Status { ACTIVE, INACTIVE }

Status s = Status.ACTIVE;
s == Status.ACTIVE       // ✅ 安全（枚举实例唯一）
s.equals(Status.ACTIVE)  // ✅ 也行，但 == 更简洁且不会 NPE
```

**`==` 永远不会 NPE**：

```java
String s = null;
s == "abc"           // false（安全）
s.equals("abc")      // 💥 NPE
"abc".equals(s)      // ✅ false（常量在前）
Objects.equals(s, "abc")   // ✅ false（最推荐）
```

**总结**：

```java
// 判空
if (obj == null) { }

// 判同一对象
if (this == o) return true;

// 判逻辑相等
if (Objects.equals(a, b)) { }

// 枚举
if (status == Status.ACTIVE) { }
```

</details>

### 场景问

**Q6：你把 `User` 对象放进 `HashSet`，然后改了它的 `name` 字段，之后 `set.contains(user)` 返回 `false`，但 `set.size()` 还是 1。为什么？怎么避免？**

<details>
<summary>参考答案</summary>

**原因**：`name` 参与了 `hashCode` 计算，改字段后**哈希值变了**，但对象在 `HashSet` 里的位置没变。

**过程**：

```java
public class User {
    private String name;
    private int id;

    @Override public int hashCode() { return Objects.hash(name, id); }
    @Override public boolean equals(Object o) { ... }

    public void setName(String name) { this.name = name; }    // 可变
}

Set<User> set = new HashSet<>();
User u = new User("张三", 1);
set.add(u);                      // hashCode = H1 → 桶 5

System.out.println(set.contains(u));    // true

u.setName("李四");                // hashCode 变成 H2 → 应该去桶 11

System.out.println(set.contains(u));    // false
// ① 用 H2 定位到桶 11 → 空的 → 返回 false
// ② 但对象还在桶 5 里！

System.out.println(set.size());         // 1（对象还在）
set.remove(u);                          // false（找不到，删不掉）
```

**后果**：

- **内存泄漏**：对象永远删不掉（除非 `clear()`）
- **重复添加**：可以再 `add(u)`，`set` 变成 2 个元素，但两个都是同一个对象
- **`size()` 与实际可访问元素不一致**

**这是「可变对象做哈希 key」的经典灾难**。

**避免方法**：

**① 参与 `equals`/`hashCode` 的字段设为 `final`**

```java
public final class User {
    private final String name;
    private final int id;

    public User(String name, int id) { this.name = name; this.id = id; }
    // 没有 setter，name 不可变
}
```

**② 用 `record`（强制不可变）**

```java
public record User(String name, int id) { }
```

**③ 如果必须可变，只让不可变字段参与 `hashCode`**

```java
public class User {
    private final int id;          // 不可变，参与 hashCode
    private String name;           // 可变，不参与

    @Override public int hashCode() { return Integer.hashCode(id); }
    @Override public boolean equals(Object o) {
        return o instanceof User u && id == u.id;
    }

    public void setName(String name) { this.name = name; }    // ✅ 安全
}
```

**④ 用 `id` 作为 `Map` 的 key，而不是对象本身**

```java
Map<Long, User> userMap = new HashMap<>();
userMap.put(user.getId(), user);
// 改 user 的字段不影响 map
```

**问题的本质**：`HashSet` / `HashMap` **假设 key 的哈希值不变**。这是数据结构的前提，不是 bug。

**《Effective Java》第 17 条**：

> **使可变性最小化**。类应该是不可变的，除非有充分理由。

</details>

**Q7：你用 Lombok 的 `@Data` 给 JPA 实体加了 `equals`/`hashCode`，结果 `Set<Entity>` 里出现重复元素，`remove` 也删不掉。为什么？**

<details>
<summary>参考答案</summary>

**原因**：`@Data` 生成的 `equals`/`hashCode` **包含所有字段**，包括**自增主键 `id`**。而 `id` 在 `persist` 之前是 `null`，`persist` 之后才被赋值。

**场景复现**：

```java
@Data
@Entity
public class Order {
    @Id @GeneratedValue
    private Long id;              // persist 前是 null

    private String orderNo;
    private BigDecimal amount;
}

// ① 创建对象（id = null）
Order o1 = new Order();
o1.setOrderNo("A001");

Set<Order> set = new HashSet<>();
set.add(o1);                     // hashCode 基于 (null, "A001", null)

// ② 保存到数据库
em.persist(o1);                  // id 被赋值为 1
// 现在 hashCode 基于 (1, "A001", null) → 变了！

// ③ 再查一次，得到另一个对象
Order o2 = em.find(Order.class, 1L);    // id=1, orderNo="A001"

System.out.println(o1.equals(o2));      // true（字段都一样）
System.out.println(set.contains(o2));   // false（哈希不同，定位不到）
```

**三个具体问题**：

**① 哈希值在 `persist` 后变化**

`id` 从 `null` 变成 `1`，`hashCode` 变了 → 集合里定位不到。

**② 两个「未保存」的对象哈希相同**

```java
Order a = new Order();    // id=null
Order b = new Order();    // id=null
a.equals(b);              // true（如果其他字段也相同）
// 但它们是两个不同的业务对象！
```

**③ 代理对象 `getClass()` 不匹配**

```java
Order proxy = em.getReference(Order.class, 1L);    // HibernateProxy
proxy.getClass() != Order.class;                    // true
// Lombok 用 instanceof，这个没问题
// 但如果手写用 getClass()，就会失败
```

**正确做法**：

**① 用业务主键（自然键）判断相等**

```java
@Entity
public class Order {
    @Id @GeneratedValue
    private Long id;

    @Column(unique = true, nullable = false, updatable = false)
    private String orderNo;              // 业务唯一键，创建时赋值

    @Override
    public boolean equals(Object o) {
        if (this == o) return true;
        if (!(o instanceof Order other)) return false;
        // 未持久化时用对象身份
        if (orderNo == null) return false;
        return orderNo.equals(other.orderNo);
    }

    @Override
    public int hashCode() {
        return orderNo == null ? System.identityHashCode(this) : orderNo.hashCode();
    }
}
```

**② 用 `id`，但配合 `Hibernate` 的规则**

```java
@Override
public boolean equals(Object o) {
    if (this == o) return true;
    if (!(o instanceof Order other)) return false;
    return id != null && id.equals(other.id);
}

@Override
public int hashCode() {
    return getClass().hashCode();    // 常量！保证 persist 前后不变
}
```

**`hashCode` 返回常量**：所有 `Order` 落到同一个桶，性能差，但**正确性优先**（JPA 实体通常数量可控，且不常做 `Set` 成员）。

**③ 不要在 `Set` 里放 JPA 实体**

用 `List` + 手动去重，或用 `Map<Long, Entity>`。

**④ 不要用 `@Data`，用 `@Getter @Setter`**

```java
@Getter
@Setter
@Entity
public class Order {
    // 不生成 equals/hashCode
}
```

**Lombok 注解的正确用法**：

| 注解 | 生成 | 适用 |
|---|---|---|
| `@Data` | getter/setter/equals/hashCode/toString | **DTO，不适用 JPA 实体** |
| `@Value` | 不可变 + 全参构造 + 三方法 | 值对象 |
| `@Getter @Setter` | 只有访问器 | **JPA 实体** |
| `@EqualsAndHashCode(onlyExplicitlyIncluded = true)` | 只包含标记字段 | 需要自定义时 |

**总结**：**JPA 实体的 `equals`/`hashCode` 是 Java 里最麻烦的问题之一**，因为涉及「未持久化 vs 已持久化」「代理对象」「延迟加载」等多个维度。**最简单的解法是：不要用实体做 `Set` 元素或 `Map` key**。

</details>

---

## 8. 延伸阅读

| 想深入 | 看什么 |
|---|---|
| `HashMap` 的哈希定位 | 第 3 卷第 3 章 |
| `String` 的 `equals` 与常量池 | 本卷第 6 章 |
| `BigDecimal` 的 `equals` 陷阱 | 本卷第 10 章 |
| `record` 的完整用法 | 本卷第 8 章 |
| `equals` 契约 | 《Effective Java》第 10、11 条 |
| 不可变对象 | 《Effective Java》第 17 条 |

---

**下一章** → [第 6 章 · 字符串：不可变性与常量池](06-字符串不可变性与常量池.md)