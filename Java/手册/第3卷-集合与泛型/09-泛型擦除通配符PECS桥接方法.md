# 第 9 章 · 泛型：擦除、通配符 PECS、桥接方法

> **一句话结论**：泛型是**编译期的类型检查工具**，运行时会被**擦除**（`List<String>` 和 `List<Integer>` 运行时是同一个 `List`）。
> 擦除带来一系列限制（不能 `new T[]`、不能 `instanceof List<String>`）。
> 通配符 `? extends T` 是「生产者，只能读」，`? super T` 是「消费者，只能写」——**PECS 原则**。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 什么是「类型」？为什么需要类型检查？ | 第 1 卷第 2 章 |
| 2. 继承关系：`String` 是 `Object` 的子类吗？ | 第 2 卷第 3 章 |
| 3. 方法重写与重载的区别 | 第 1 卷第 6 章 |
| 4. 什么是「编译期」和「运行期」？ | 第 1 卷第 1 章 |

---

## 1. 它解决什么问题

### 1.1 没有泛型的痛苦

JDK 5 之前，集合只能存 `Object`：

```java
List list = new ArrayList();
list.add("hello");
list.add(123);          // 什么都能放，编译器不管
String s = (String) list.get(1);   // ClassCastException！运行时才炸
```

**问题**：

1. **类型不安全**：什么都能放，取出来才知道错
2. **要强制转换**：每次 `get` 都要强转，代码丑陋且易错
3. **错误发现晚**：编译期不报，运行时才 `ClassCastException`

### 1.2 泛型带来的改变

```java
List<String> list = new ArrayList<>();
list.add("hello");
list.add(123);          // 编译期就报错！
String s = list.get(0); // 不需要强转
```

**泛型把「类型错误」从运行时提前到编译期**。这是它最大的价值。

---

## 2. 核心原理

### 2.1 泛型的三种用法

```java
// 1. 泛型类
public class Box<T> {
    private T content;
    public void set(T content) { this.content = content; }
    public T get() { return content; }
}
Box<String> box = new Box<>();

// 2. 泛型方法（<T> 写在返回值前）
public static <T> T identity(T value) { return value; }

// 3. 泛型接口
public interface Repository<T, ID> {
    T findById(ID id);
    void save(T entity);
}
```

### 2.2 类型擦除：泛型只在编译期存在

**核心事实**：泛型信息**不会被保留到运行时**。编译器在编译后会把所有 `T` 替换成它的上界（默认 `Object`），并在需要的地方插入强制转换。

```java
// 你写的
List<String> list = new ArrayList<>();
list.add("hello");
String s = list.get(0);

// 编译后（擦除后，等价于）
List list = new ArrayList();
list.add("hello");
String s = (String) list.get(0);   // 编译器自动插入强转
```

**证明**：

```java
List<String> a = new ArrayList<>();
List<Integer> b = new ArrayList<>();
System.out.println(a.getClass() == b.getClass());   // true！运行时都是 ArrayList
System.out.println(a.getClass().getName());         // java.util.ArrayList
```

`List<String>` 和 `List<Integer>` 在运行时是**同一个类**，泛型参数被擦掉了。

### 2.3 擦除带来的 6 个限制

| 限制 | 原因 | 示例 |
|---|---|---|
| 不能 `new T()` | 运行时不知道 `T` 是什么 | `new T()` ❌ |
| 不能 `new T[]` | 同上 | `new T[10]` ❌ |
| 不能 `instanceof T` | 擦除后无法判断 | `x instanceof T` ❌ |
| 不能 `instanceof List<String>` | 擦除后都是 `List` | `x instanceof List<String>` ❌ |
| 静态成员不能用类型参数 | 静态属于类本身，不依赖实例的泛型 | `static T field;` ❌ |
| 基本类型不能作类型参数 | 擦除后是 `Object`，基本类型不是对象 | `List<int>` ❌，用 `List<Integer>` |

### 2.4 桥接方法：擦除后的「补丁」

考虑泛型类的继承：

```java
public class Node<T> {
    public void set(T value) { }
}

public class StringNode extends Node<String> {
    @Override
    public void set(String value) { }   // 重写
}
```

擦除后 `Node` 的 `set` 变成了 `set(Object)`，而 `StringNode` 是 `set(String)`——**参数类型不同，不是重写！** 多态会失效。

编译器为此**自动生成一个桥接方法**：

```java
// 编译器在 StringNode 里偷偷生成
public void set(Object value) {       // 桥接方法（bridge method）
    set((String) value);              // 强转后调用真正的 set(String)
}
```

这样通过 `Node` 引用调用时，动态绑定仍能找到 `StringNode.set(String)`。

**验证**：

```java
for (var m : StringNode.class.getDeclaredMethods()) {
    System.out.println(m.getName() + " " + m.isBridge());
}
// 输出：set false
//       set true   ← 桥接方法
```

> 桥接方法是**类型擦除的补偿机制**，日常开发不用管，但面试常问「泛型擦除后多态怎么保证」。

### 2.5 通配符：`? extends` 和 `? super`

```java
List<? extends Number> upper;   // 上界通配符：元素是 Number 或其子类
List<? super Integer> lower;    // 下界通配符：元素是 Integer 或其父类
List<?> unknown;                // 无界通配符：等价于 ? extends Object
```

**核心规则（必须记住）**：

| 通配符 | 能读吗 | 能写吗 | 记忆 |
|---|---|---|---|
| `? extends T` | ✅ 能读（读出来是 `T`） | ❌ 不能写（除了 null） | **生产者**（往外给数据） |
| `? super T` | ⚠️ 只能读成 `Object` | ✅ 能写 `T` 及其子类 | **消费者**（往里放数据） |
| `?` | 只能读成 `Object` | ❌ 不能写 | 只读 |

**为什么 `? extends T` 不能写**：

```java
List<? extends Number> list = new ArrayList<Integer>();  // 实际是 Integer 列表
list.add(1.5);   // 编译错误！如果允许，就往 Integer 列表里塞了 Double
```

编译器不知道 `list` 真实类型是 `List<Integer>` 还是 `List<Double>`，为了类型安全，**禁止写入**。

**为什么 `? super T` 不能读成 T**：

```java
List<? super Integer> list = new ArrayList<Number>();  // 实际是 Number 列表
list.add(1);              // 可以写 Integer（Integer 是 Number 子类）
Object o = list.get(0);   // 只能读成 Object（可能是 Number、Object...）
Integer i = list.get(0);  // 编译错误！读出来不一定是 Integer
```

### 2.6 PECS 原则

**PECS = Producer Extends, Consumer Super**

- 如果这个容器**给你提供数据**（你只读）→ 用 `? extends T`
- 如果这个容器**接收你的数据**（你只写）→ 用 `? super T`
- 如果既要读又要写 → 不要用通配符，用确定的 `T`

**经典例子**：`Collections.copy`

```java
public static <T> void copy(List<? super T> dest, List<? extends T> src) {
    for (int i = 0; i < src.size(); i++) {
        dest.set(i, src.get(i));
        // src 是生产者 → extends（只读）
        // dest 是消费者 → super（只写）
    }
}
```

---

## 3. 正确用法

### 3.1 泛型类的标准写法

```java
public class Result<T> {
    private final int code;
    private final String message;
    private final T data;

    public Result(int code, String message, T data) {
        this.code = code;
        this.message = message;
        this.data = data;
    }

    public static <T> Result<T> success(T data) {
        return new Result<>(200, "OK", data);
    }

    public static <T> Result<T> fail(String message) {
        return new Result<>(500, message, null);
    }
}
```

### 3.2 泛型方法

```java
// 交换数组两个元素
public static <T> void swap(T[] arr, int i, int j) {
    T tmp = arr[i];
    arr[i] = arr[j];
    arr[j] = tmp;
}

// 带边界的泛型方法：T 必须可比较
public static <T extends Comparable<T>> T max(List<T> list) {
    T max = list.get(0);
    for (T t : list) {
        if (t.compareTo(max) > 0) max = t;
    }
    return max;
}
```

### 3.3 多个边界的写法

```java
// T 必须同时是 Number 的子类，且实现 Comparable
public static <T extends Number & Comparable<T>> T max(List<T> list) { ... }
```

**注意**：类只能有一个（且必须放第一个），接口可以有多个，用 `&` 连接。

### 3.4 用通配符让 API 更灵活

```java
// 不够灵活：只能接受 List<Number>
public void printAll(List<Number> list) { ... }

// 更灵活：接受 List<Number>、List<Integer>、List<Double>...
public void printAll(List<? extends Number> list) {
    for (Number n : list) System.out.println(n);
}
```

### 3.5 安全的泛型数组创建

```java
// 不能直接 new T[]，用反射 + 强转
@SuppressWarnings("unchecked")
public static <T> T[] createArray(Class<T> clazz, int size) {
    return (T[]) java.lang.reflect.Array.newInstance(clazz, size);
}
```

---

## 4. 版本对照

| 场景 | 老写法 | 现代写法 |
|---|---|---|
| 创建集合 | `new ArrayList()` + 强转 | `new ArrayList<>()`（菱形推断） |
| 泛型方法调用 | `Util.<String>method()` | `Util.method()`（自动推断） |
| 类型判断 | `instanceof` + 强转 | JDK 16+ `instanceof` 模式匹配 |
| 局部变量 | `List<String> list = ...` | `var list = ...`（JDK 10+） |

---

## 5. 对比与选型

### 5.1 通配符速查

| 你想做的事 | 用哪个 | 示例 |
|---|---|---|
| 只读，接受子类型 | `? extends T` | `List<? extends Number>` |
| 只写，接受父类型 | `? super T` | `List<? super Integer>` |
| 只读，不关心类型 | `?` | `List<?>` |
| 读写都要 | 确定的 `T` | `<T> void f(List<T> list)` |

### 5.2 `List<Object>` vs `List<?>`

```java
List<Object> a = new ArrayList<String>();   // 编译错误！泛型不协变
List<?> b = new ArrayList<String>();        // 正确
```

**泛型不协变**：`List<String>` **不是** `List<Object>` 的子类型，即使 `String` 是 `Object` 的子类。这是为了类型安全（如果允许，就能往 `List<String>` 里塞非 String 对象）。

---

## 6. 常见坑

### 6.1 坑一：以为 `List<String>` 是 `List<Object>` 的子类

```java
List<Object> list = new ArrayList<String>();   // 编译错误
```

**正确**：用通配符 `List<? extends Object>` 或 `List<?>`。

### 6.2 坑二：`? extends T` 里 `add`

```java
List<? extends Number> list = new ArrayList<Integer>();
list.add(1);   // 编译错误！即使 1 是 Integer
```

**原因**：编译器不知道真实类型，禁止写入。

### 6.3 坑三：泛型数组创建

```java
List<String>[] arr = new List<String>[10];   // 编译错误（或警告）
```

**正确**：用 `List<List<String>>`，或反射 + `@SuppressWarnings`。

### 6.4 坑四：可变参数 + 泛型 = 堆污染警告

```java
@SafeVarargs   // 告诉编译器「我保证安全」
public static <T> List<T> of(T... items) {
    return Arrays.asList(items);
}
```

### 6.5 坑五：静态方法用类的泛型参数

```java
public class Box<T> {
    static T value;   // 编译错误！静态成员不能用类类型参数
}
```

**原因**：静态成员属于类本身，不依赖实例，而 `T` 是实例级别的。

### 6.6 坑六：`<T>` 和 `?` 分不清

```java
// T 是「一个确定的类型」，方法内部可以用它声明变量、创建对象
public <T> void f(List<T> list) {
    T item = list.get(0);   // 可以
}

// ? 是「某个未知类型」，方法内部不能把它当具体类型用
public void g(List<?> list) {
    Object item = list.get(0);   // 只能读成 Object
}
```

---

## 7. 自测

### 概念问

1. 什么是类型擦除？`List<String>` 和 `List<Integer>` 运行时是什么？
2. 什么是桥接方法？为什么需要它？

### 对比问

3. `? extends T` 和 `? super T` 分别能读还是能写？为什么？
4. `List<Object>` 和 `List<?>` 有什么区别？

### 场景问

5. 「写一个方法，把一个 List 的元素全部加到另一个 List」——签名怎么写？
6. 「`List<String>` 能不能赋给 `List<Object>`？为什么？」

### 参考答案要点

1. 泛型信息编译后被擦除成上界（默认 `Object`）；运行时 `List<String>` 和 `List<Integer>` 都是 `java.util.ArrayList`。
2. 擦除后子类重写的方法参数类型与父类不一致，编译器自动生成一个「参数为 Object、内部强转后调用真正方法」的桥接方法，保证多态。
3. `? extends T` 只能读（读成 T），不能写（不知道真实类型）；`? super T` 只能写 T 及子类，读只能读成 Object。
4. `List<Object>` 可以 add 任何对象；`List<?>` 只能读成 Object，不能 add（除 null）。
5. `public static <T> void copy(List<? super T> dest, List<? extends T> src)`（PECS）。
6. 不能。泛型不协变，若允许则能往 `List<String>` 里塞非 String 对象，破坏类型安全。

---

## 8. 延伸阅读

- 下一章：集合最佳实践
- 《Effective Java》第 5 章：泛型（Item 26~33）
- JDK 源码：`java.lang.reflect.Method#isBridge`

---

**下一章** → [第 10 章 · 集合最佳实践](10-集合最佳实践.md)