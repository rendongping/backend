# 第 2 章 · Lambda 与变量捕获

> **一句话结论**：Lambda 是「匿名函数」的简写，本质是函数式接口的实例。
> 它能**访问**外部局部变量，但**不能修改**——被访问的局部变量必须是 `final` 或 effectively final。
> 原因是 lambda 捕获的是**变量值的副本**，不是变量本身。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 什么是函数式接口？ | 本卷第 1 章 |
| 2. 匿名内部类怎么写？lambda 是它的简化 | 第 2 卷第 4 章 |
| 3. 局部变量和成员变量在内存里分别存在哪？ | 第 1 卷第 5 章、第 2 卷第 1 章 |

---

## 1. 它解决什么问题

### 1.1 匿名内部类的冗长

```java
// JDK 8 之前
button.addActionListener(new ActionListener() {
    @Override
    public void actionPerformed(ActionEvent e) {
        System.out.println("clicked");
    }
});
```

真正有信息量的只有 `System.out.println("clicked")` 这一行，其余全是模板。

### 1.2 Lambda 的写法

```java
button.addActionListener(e -> System.out.println("clicked"));
```

**Lambda 把「方法」压缩成「参数 → 函数体」的形式**，去掉类名、方法名、`@Override` 等冗余。

---

## 2. 核心原理

### 2.1 Lambda 的语法

```
(参数列表) -> { 方法体 }
```

| 形式 | 示例 |
|---|---|
| 无参数 | `() -> 42` |
| 一个参数（可省略括号） | `x -> x * 2` |
| 多个参数 | `(a, b) -> a + b` |
| 带类型 | `(String a, String b) -> a + b` |
| 表达式体（自动 return） | `x -> x * x` |
| 语句块（需显式 return） | `x -> { return x * x; }` |

**关键规则**：

1. **参数类型可省略**（编译器推断）
2. **单参数可省略括号**
3. **单表达式可省略 `{}` 和 `return`**
4. **不能有 `return` 语句的表达式体**（要么全表达式，要么全语句块）

```java
// 合法
Function<Integer, Integer> f1 = x -> x + 1;
Function<Integer, Integer> f2 = x -> { return x + 1; };
Function<Integer, Integer> f3 = (Integer x) -> x + 1;

// 非法：混用
Function<Integer, Integer> bad = x -> { x + 1 };   // 语句块里没有 return
```

### 2.2 Lambda 的本质：函数式接口的实例

Lambda **不是**一个独立类型，它必须赋给一个函数式接口。编译后，它会被转成该接口的实现（JDK 8 用 `invokedynamic` 指令，运行时生成实现类）。

```java
Runnable r = () -> System.out.println("hi");
// 等价于
Runnable r = new Runnable() {
    @Override
    public void run() {
        System.out.println("hi");
    }
};
```

### 2.3 变量捕获：能读不能改

```java
int count = 0;
Runnable r = () -> System.out.println(count);   // 可以读
count++;                                         // 编译错误！count 不是 effectively final
```

**为什么不能改**：lambda 捕获的是**变量值的副本**（值捕获，类似闭包但只读）。如果允许修改，就会出现「lambda 里的 count 和外面的 count 是两个不同的东西」的混乱。

### 2.4 什么是 effectively final

**effectively final**：一个变量**声明后从未被重新赋值**，即使没写 `final` 关键字，也算 effectively final。

```java
int a = 10;
a = 20;              // a 被重新赋值 → 不是 effectively final
Runnable r1 = () -> System.out.println(a);   // 编译错误

int b = 10;
Runnable r2 = () -> System.out.println(b);   // 正确，b 是 effectively final
```

**判断标准**：只看「有没有被再赋值」，不看「有没有被读」。

```java
int c = 0;
c++;                       // 相当于 c = c + 1，重新赋值 → 不是 effectively final
Runnable r3 = () -> System.out.println(c);  // 编译错误
```

### 2.5 为什么成员变量可以改

```java
public class Counter {
    private int count = 0;

    public void increment() {
        Runnable r = () -> count++;   // 可以！count 是成员变量
        r.run();
    }
}
```

**原因**：成员变量存在**对象（堆）**里，lambda 捕获的是 `this` 引用，通过 `this.count` 访问的是**同一块内存**，不存在「副本」问题。局部变量存在**栈帧**里，方法返回后就销毁了，lambda 必须捕获副本。

### 2.6 变量捕获的内存模型

```
方法栈帧                        lambda 对象（堆）
┌──────────────┐              ┌──────────────────┐
│ int a = 10   │──捕获副本──→ │ 隐藏字段 a = 10  │
│ (局部变量)    │              │ (lambda 内部)    │
└──────────────┘              └──────────────────┘
方法返回后栈帧销毁，但 lambda 对象里的副本还在
```

如果允许修改 `a`，lambda 修改的是副本，外面的 `a` 不会变——这会造成「看起来改了其实没改」的错觉。所以 Java 干脆**禁止修改**。

---

## 3. 正确用法

### 3.1 需要「修改」外部变量时

用**可变容器**（数组、`AtomicInteger`、自定义 holder）：

```java
// 错误：不能改局部变量
int sum = 0;
list.forEach(x -> sum += x);   // 编译错误

// 方案一：用数组（数组引用不变，但元素可变）
int[] sum = {0};
list.forEach(x -> sum[0] += x);
System.out.println(sum[0]);

// 方案二：用 AtomicInteger
AtomicInteger total = new AtomicInteger();
list.forEach(total::addAndGet);

// 方案三：用 Stream 的 reduce（最优雅）
int total2 = list.stream().mapToInt(Integer::intValue).sum();
```

### 3.2 用成员变量

```java
public class Accumulator {
    private int sum = 0;

    public void addAll(List<Integer> list) {
        list.forEach(x -> sum += x);   // 成员变量可以改
    }
}
```

### 3.3 lambda 里用 `this`

```java
public class Service {
    private String name = "svc";

    public Runnable task() {
        return () -> System.out.println(this.name);   // this 指向 Service 实例
    }
}
```

**注意**：lambda 里的 `this` 指向**外层对象**，不像匿名内部类里 `this` 指向匿名类自己。

```java
// 匿名内部类：this 是匿名类实例
Runnable r1 = new Runnable() {
    @Override
    public void run() {
        System.out.println(this);   // 匿名类对象
    }
};

// lambda：this 是外层对象
Runnable r2 = () -> System.out.println(this);   // 外层对象
```

### 3.4 常用场景

```java
// 排序
list.sort((a, b) -> a.getAge() - b.getAge());

// 遍历
map.forEach((k, v) -> System.out.println(k + "=" + v));

// 线程
new Thread(() -> doWork()).start();

// 回调
executor.submit(() -> process());

// 条件
list.removeIf(s -> s.isEmpty());
```

---

## 4. 版本对照

| 场景 | 老写法 | Lambda |
|---|---|---|
| 线程 | `new Thread(new Runnable() {...})` | `new Thread(() -> ...)` |
| 排序 | 匿名 `Comparator` | `(a, b) -> ...` |
| 事件 | 匿名 `Listener` | `e -> ...` |
| 遍历 | `for` 循环 | `forEach(x -> ...)` |

---

## 5. 对比与选型

### 5.1 Lambda vs 匿名内部类

| | Lambda | 匿名内部类 |
|---|---|---|
| 代码量 | 少 | 多 |
| 适用 | 函数式接口 | 任意接口/抽象类 |
| `this` 指向 | 外层对象 | 匿名类自己 |
| 编译产物 | `invokedynamic` | 生成 `Outer$1.class` |
| 变量捕获 | 必须 effectively final | 必须 final（JDK 8 前） |

### 5.2 什么时候用 lambda，什么时候用方法引用

| 场景 | 用哪个 |
|---|---|
| 逻辑简单、一行 | Lambda |
| 只是调用一个已有方法 | 方法引用（第 3 章） |
| 逻辑复杂、多行 | 独立方法 + 方法引用，或保持 lambda |

---

## 6. 常见坑

### 6.1 坑一：修改被捕获的局部变量

```java
int count = 0;
list.forEach(x -> count++);   // 编译错误：count 不是 effectively final
```

用 `AtomicInteger` 或 `reduce`。

### 6.2 坑二：循环变量捕获

```java
// 错误：JDK 8 之前的老问题
for (int i = 0; i < 3; i++) {
    new Thread(() -> System.out.println(i)).start();   // 可能都打印 3
}
```

**JDK 8 的增强 for 循环**每次迭代的变量是独立的 effectively final，所以没问题：

```java
for (String s : list) {
    new Thread(() -> System.out.println(s)).start();   // 正确，每个 s 独立
}
```

但传统 `for (int i...)` 的 `i` 是同一个变量，会被修改，不能捕获。需要时用局部副本：

```java
for (int i = 0; i < 3; i++) {
    int finalI = i;   // 每次迭代创建新的 effectively final 变量
    new Thread(() -> System.out.println(finalI)).start();
}
```

### 6.3 坑三：lambda 里的 `this`

```java
public class A {
    private String name = "A";
    public Runnable r() {
        return new Runnable() {
            private String name = "inner";
            public void run() {
                System.out.println(this.name);   // "inner"
            }
        };
    }
    public Runnable r2() {
        return () -> System.out.println(this.name);   // "A"，不是匿名类的
    }
}
```

### 6.4 坑四：lambda 不是对象

```java
Object o = () -> System.out.println("hi");   // 编译错误！lambda 不能赋给 Object
```

lambda 只能赋给函数式接口，因为它没有独立类型。

### 6.5 坑五：lambda 里抛受检异常

```java
list.forEach(s -> {
    Files.readAllLines(Path.of(s));   // 编译错误！IOException 是受检异常
});
```

`Consumer.accept` 不声明异常，所以 lambda 里不能抛受检异常。解决：try-catch 包起来，或自定义 `ThrowingConsumer`。

---

## 7. 自测

### 概念问

1. Lambda 是什么？它的类型由什么决定？
2. 什么是 effectively final？

### 对比问

3. Lambda 和匿名内部类在 `this` 上有什么区别？
4. 为什么 lambda 不能修改捕获的局部变量，但能修改成员变量？

### 场景问

5. 「统计列表中所有元素的和」——用 lambda 怎么写？为什么不能直接 `sum += x`？
6. 「在 lambda 里调用一个会抛 IOException 的方法」——怎么处理？

### 参考答案要点

1. Lambda 是函数式接口的实例（匿名函数）；类型由目标类型（赋值目标/方法参数类型）决定。
2. 声明后从未被重新赋值的变量，即使没写 final 也算 effectively final。
3. lambda 的 `this` 指向外层对象；匿名内部类的 `this` 指向匿名类实例。
4. 局部变量存在栈帧里，lambda 捕获的是值副本，改副本没意义；成员变量存在堆对象里，通过 `this` 访问同一块内存。
5. `list.stream().mapToInt(Integer::intValue).sum()` 或 `reduce`；局部变量 `sum` 被重新赋值就不是 effectively final，lambda 不能捕获可修改的变量。
6. 在 lambda 内部 try-catch 包裹；或自定义 `@FunctionalInterface` 允许抛受检异常，再包装。

---

## 8. 延伸阅读

- 下一章：方法引用
- JLS §15.27：Lambda 表达式规范
- 《Effective Java》Item 42：Lambda 优于匿名类

---

**下一章** → [第 3 章 · 方法引用](03-方法引用.md)