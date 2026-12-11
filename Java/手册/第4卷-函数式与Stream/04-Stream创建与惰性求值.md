# 第 4 章 · Stream 创建与惰性求值

> **一句话结论**：Stream 是「数据处理的流水线」。它分三段：**创建 → 中间操作 → 终止操作**。
> 中间操作是**惰性**的——不调用终止操作，整条流水线一步都不会执行。
> **Stream 只能消费一次**，用完就废，再操作会抛 `IllegalStateException`。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 函数式接口与 Lambda | 本卷第 1、2 章 |
| 2. 集合的遍历方式 | 第 3 卷第 8 章 |
| 3. 方法引用 | 本卷第 3 章 |

---

## 1. 它解决什么问题

### 1.1 命令式 vs 声明式

```java
// 命令式：告诉计算机「怎么做」
List<String> result = new ArrayList<>();
for (User u : users) {
    if (u.getAge() >= 18) {
        String name = u.getName();
        if (name != null && !name.isEmpty()) {
            result.add(name.toUpperCase());
        }
    }
}
Collections.sort(result);

// 声明式：告诉计算机「要什么」
List<String> result = users.stream()
        .filter(u -> u.getAge() >= 18)
        .map(User::getName)
        .filter(n -> n != null && !n.isEmpty())
        .map(String::toUpperCase)
        .sorted()
        .toList();
```

**区别**：命令式关注「循环、判断、添加」的步骤；声明式关注「过滤、转换、排序」的意图。后者更接近需求描述，且**每一步都可以独立理解和测试**。

### 1.2 Stream 不是集合

| | 集合 | Stream |
|---|---|---|
| 存储 | 存数据 | 不存数据，只描述处理 |
| 能否重复遍历 | 可以 | **只能消费一次** |
| 是否惰性 | 否（立即存储） | 是（终止操作才执行） |
| 大小 | 有限 | 可以无限（`generate`/`iterate`） |

---

## 2. 核心原理

### 2.1 Stream 的三段式

```
数据源 ──创建──→ Stream ──中间操作──→ Stream ──中间操作──→ Stream ──终止操作──→ 结果
  List           .stream()   .filter()              .map()              .collect()
```

| 阶段 | 方法 | 特点 |
|---|---|---|
| **创建** | `stream()`、`Stream.of()`、`Arrays.stream()` | 产生一个 Stream |
| **中间操作** | `filter`、`map`、`sorted`、`distinct`、`limit`、`skip`、`flatMap` | **返回新 Stream，惰性** |
| **终止操作** | `collect`、`forEach`、`count`、`reduce`、`anyMatch`、`findFirst` | **触发执行，返回结果** |

**一条流水线只能有一个终止操作**。

### 2.2 惰性求值（最重要）

```java
// 这句代码什么都不会发生！
Stream<String> s = list.stream().filter(x -> {
    System.out.println("filter " + x);
    return true;
});
// 没有输出，因为没有终止操作

// 加上终止操作才会执行
s.count();   // 这时才真正遍历
```

**为什么惰性**：

1. **性能优化**：多个中间操作可以合并成一次遍历（loop fusion）
2. **短路**：`findFirst`、`anyMatch` 找到就停，不需要处理全部数据
3. **支持无限流**：`Stream.iterate(...).limit(10)` 只在需要时计算

### 2.3 惰性 + 短路的威力

```java
List<Integer> list = List.of(1, 2, 3, 4, 5, 6, 7, 8, 9, 10);

// 找到第一个大于 5 的数，找到就停，不会处理全部
Optional<Integer> first = list.stream()
        .filter(x -> x > 5)
        .findFirst();   // 处理到 6 就停
```

如果不用短路，要遍历全部 10 个；短路后只处理 6 个。

### 2.4 Stream 只能消费一次

```java
Stream<String> s = list.stream();
s.forEach(System.out::println);   // 第一次 OK
s.forEach(System.out::println);   // IllegalStateException: stream has already been operated upon or closed
```

**原因**：Stream 内部维护一个「已消费」标记，防止重复使用导致状态混乱。需要再用就重新 `list.stream()`。

### 2.5 创建 Stream 的 5 种方式

```java
// 1. 集合
Stream<String> s1 = list.stream();

// 2. 数组
Stream<String> s2 = Arrays.stream(array);
Stream<String> s3 = Stream.of("a", "b", "c");

// 3. 数值范围
IntStream s4 = IntStream.range(0, 10);        // 0~9
IntStream s5 = IntStream.rangeClosed(1, 10);  // 1~10

// 4. 无限流（必须配 limit 或短路终止）
Stream<Integer> s6 = Stream.iterate(0, n -> n + 1).limit(10);   // 0,1,2,...9
Stream<Double> s7 = Stream.generate(Math::random).limit(5);

// 5. 文件
try (Stream<String> lines = Files.lines(Path.of("a.txt"))) {
    lines.forEach(System.out::println);
}
```

---

## 3. 正确用法

### 3.1 标准流水线

```java
List<String> result = users.stream()
        .filter(u -> u.getAge() >= 18)       // 过滤
        .map(User::getName)                  // 转换
        .distinct()                          // 去重
        .sorted()                            // 排序
        .limit(10)                           // 取前 10
        .toList();                           // 收集
```

### 3.2 数值流（避免装箱）

```java
// 用 IntStream 处理数字，避免 Integer 装箱
int sum = list.stream().mapToInt(Integer::intValue).sum();
double avg = list.stream().mapToInt(Integer::intValue).average().orElse(0);
OptionalInt max = list.stream().mapToInt(Integer::intValue).max();
```

### 3.3 无限流 + limit

```java
// 生成前 10 个斐波那契数
Stream.iterate(new int[]{0, 1}, f -> new int[]{f[1], f[0] + f[1]})
        .limit(10)
        .map(f -> f[0])
        .forEach(System.out::println);
```

### 3.4 从 Stream 回到集合

```java
List<String> list = stream.toList();                         // JDK 16+，不可变
List<String> mutable = stream.collect(Collectors.toList());  // 可变
Set<String> set = stream.collect(Collectors.toSet());
String[] arr = stream.toArray(String[]::new);
```

---

## 4. 版本对照

| 场景 | 老写法 | 现代写法 |
|---|---|---|
| 收集为 List | `collect(Collectors.toList())` | `toList()`（JDK 16+） |
| 遍历 | `for` 循环 | `forEach` |
| 计数 | `size()` | `count()` |
| 判断存在 | `contains` | `anyMatch` |

> **注意**：`toList()`（JDK 16+）返回**不可变列表**，`collect(Collectors.toList())` 返回可变列表。需要修改结果用后者。

---

## 5. 对比与选型

### 5.1 Stream vs for 循环

| 场景 | 推荐 |
|---|---|
| 简单遍历（只打印） | `forEach` 或 for 循环 |
| 复杂的多步转换 | Stream |
| 需要 `break` / `continue` | for 循环（Stream 不支持） |
| 需要修改外部变量 | for 循环（Stream 不适合副作用） |
| 需要索引 | for 循环（Stream 无索引） |
| 并行处理 | `parallelStream`（谨慎） |

### 5.2 什么时候**不该**用 Stream

1. **有复杂控制流**（`break`、`continue`、`return` 提前退出）
2. **需要操作索引**
3. **逻辑很短**（如只打印一个元素）
4. **有大量副作用**（Stream 鼓励无副作用）
5. **性能敏感且数据量小**（Stream 有额外开销）

> Stream 不是「所有 for 循环的替代品」，而是「**数据转换流水线**」的表达工具。选错了反而更难读。

---

## 6. 常见坑

### 6.1 坑一：Stream 重复使用

```java
Stream<String> s = list.stream();
s.filter(x -> x.startsWith("A"));
s.count();   // IllegalStateException！s 已被 filter 消费
```

**正确**：每次重新 `list.stream()`。

### 6.2 坑二：以为中间操作立即执行

```java
list.stream().filter(x -> {
    System.out.println("processing " + x);   // 不会打印！
    return true;
});
// 没有终止操作，什么都不发生
```

### 6.3 坑三：`toList()` 返回不可变列表

```java
List<String> list = stream.toList();
list.add("x");   // UnsupportedOperationException
```

需要可变列表用 `new ArrayList<>(stream.toList())` 或 `collect(Collectors.toList())`。

### 6.4 坑四：无限流忘了 `limit`

```java
Stream.iterate(0, n -> n + 1).forEach(System.out::println);   // 死循环！
```

无限流必须配 `limit` 或短路终止操作（`findFirst`、`anyMatch`）。

### 6.5 坑五：在 Stream 里修改外部集合

```java
List<String> result = new ArrayList<>();
list.stream().forEach(result::add);   // 能跑，但不推荐（副作用）
```

Stream 鼓励**无副作用**，收集结果用 `collect` / `toList`。

### 6.6 坑六：`Files.lines` 忘了关闭

```java
// 错误：文件句柄泄漏
Stream<String> lines = Files.lines(path);
lines.count();

// 正确：try-with-resources
try (Stream<String> lines = Files.lines(path)) {
    lines.count();
}
```

---

## 7. 自测

### 概念问

1. Stream 的三个阶段分别是什么？各有哪些方法？
2. 什么是惰性求值？为什么 Stream 要惰性？

### 对比问

3. Stream 和集合有什么区别？
4. `toList()` 和 `collect(Collectors.toList())` 有什么区别？

### 场景问

5. 「找出列表中第一个大于 100 的数」——用 Stream 怎么写？为什么高效？
6. 「生成前 20 个偶数」——用 Stream 怎么写？

### 参考答案要点

1. 创建（`stream`/`of`/`range`）、中间操作（`filter`/`map`/`sorted`/`limit` 等，返回 Stream）、终止操作（`collect`/`forEach`/`count`/`reduce` 等，返回结果）。
2. 中间操作不立即执行，直到终止操作才整条流水线执行；好处是合并遍历、短路、支持无限流。
3. 集合存数据、可重复遍历；Stream 不存数据、只描述处理、只能消费一次、惰性。
4. `toList()` 返回不可变列表（JDK 16+）；`collect(Collectors.toList())` 返回可变列表。
5. `list.stream().filter(x -> x > 100).findFirst()`；短路，找到就停。
6. `Stream.iterate(0, n -> n + 2).limit(20)`。

---

## 8. 延伸阅读

- 下一章：中间操作详解
- `java.util.stream.Stream` Javadoc
- 《Java 8 实战》第 4 章：引入流

---

**下一章** → [第 5 章 · 中间操作详解](05-中间操作详解.md)