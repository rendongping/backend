# 第 6 章 · 终止操作与 Collectors

> **一句话结论**：终止操作触发流水线执行并产生结果。分两类：**归约型**（`reduce`、`count`、`sum`）和**收集型**（`collect`）。
> `Collectors` 是 Stream 的「瑞士军刀」，最常用的三个：`toList`/`toMap`/`groupingBy`。
> 掌握 `groupingBy` + `counting`/`summingInt`/`averagingDouble` 的组合，就能写出任何聚合逻辑。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 中间操作与惰性求值 | 本卷第 4、5 章 |
| 2. `Map` 与 `HashMap` 原理 | 第 3 卷第 3 章 |
| 3. 函数式接口 | 本卷第 1 章 |

---

## 1. 它解决什么问题

数据加工完了，要变成最终结果：一个列表、一个 Map、一个分组统计、一个总数。终止操作就是「收口」的那一步。

---

## 2. 核心原理

### 2.1 终止操作分类

| 类别 | 方法 | 返回 |
|---|---|---|
| **遍历** | `forEach`、`forEachOrdered` | `void` |
| **收集** | `collect`、`toList`、`toArray` | 集合/数组 |
| **归约** | `reduce`、`count`、`min`、`max`、`sum`、`average` | 值 |
| **匹配** | `anyMatch`、`allMatch`、`noneMatch` | `boolean` |
| **查找** | `findFirst`、`findAny` | `Optional` |

**必须记住**：没有终止操作，前面所有中间操作都不会执行。

### 2.2 匹配操作

```java
boolean anyAdult = users.stream().anyMatch(u -> u.getAge() >= 18);   // 有任一满足
boolean allAdult = users.stream().allMatch(u -> u.getAge() >= 18);   // 全部满足
boolean noneMinor = users.stream().noneMatch(u -> u.getAge() < 18);  // 全不满足
```

三者都是**短路**的：`anyMatch` 找到一个就停，`allMatch` 找到不满足的就停。

**空流语义**：
- `anyMatch` → `false`
- `allMatch` → `true`（空集上「所有元素都满足」恒真）
- `noneMatch` → `true`

### 2.3 查找操作

```java
Optional<User> first = users.stream().filter(u -> u.getAge() > 30).findFirst();
Optional<User> any = users.parallelStream().findAny();   // 并行时用，不保证是第一个
```

`findFirst` 保证顺序（并行流下开销大）；`findAny` 不保证，并行下更快。

### 2.4 归约 `reduce`

`reduce` 是 Stream 的**通用归约**，其他统计都能用 `reduce` 实现。

**三种形式**：

```java
// 形式一：只有累加器，返回 Optional（空流时为空）
Optional<Integer> sum1 = list.stream().reduce((a, b) -> a + b);

// 形式二：有初始值，返回具体类型（空流时返回初始值）
Integer sum2 = list.stream().reduce(0, (a, b) -> a + b);

// 形式三：并行版本，多一个 combiner（合并并行结果）
Integer sum3 = list.stream().reduce(0, Integer::sum, Integer::sum);
```

**并行 `reduce` 的三参数**：

```java
// identity：初始值
// accumulator：(部分结果, 元素) -> 新部分结果
// combiner：(部分结果1, 部分结果2) -> 合并结果
Integer sum = list.parallelStream()
        .reduce(0, Integer::sum, Integer::sum);
```

**`reduce` 求最大值**：

```java
Optional<Integer> max = list.stream().reduce(Integer::max);
Optional<String> longest = list.stream().reduce((a, b) -> a.length() >= b.length() ? a : b);
```

### 2.5 数值流专用归约

```java
IntStream ints = list.stream().mapToInt(Integer::intValue);

int sum = ints.sum();
OptionalInt max = ints.max();
OptionalInt min = ints.min();
OptionalDouble avg = ints.average();
long count = ints.count();
IntSummaryStatistics stats = ints.summaryStatistics();
// stats.getCount() / getSum() / getMin() / getMax() / getAverage()
```

`IntSummaryStatistics` 一次遍历拿到全部统计，很实用。

### 2.6 `collect` 与 `Collectors`

`collect` 接收一个 `Collector`，`Collectors` 工具类提供了大量预置收集器。

#### 收集为集合

```java
List<String> list = stream.collect(Collectors.toList());
Set<String> set = stream.collect(Collectors.toSet());
// 指定实现类
List<String> arrayList = stream.collect(Collectors.toCollection(ArrayList::new));
TreeSet<String> treeSet = stream.collect(Collectors.toCollection(TreeSet::new));
```

#### 收集为 Map

```java
// 基本用法
Map<Long, User> byId = users.stream()
        .collect(Collectors.toMap(User::getId, Function.identity()));

// 值做转换
Map<Long, String> idToName = users.stream()
        .collect(Collectors.toMap(User::getId, User::getName));

// 键冲突时保留后者（不加这个参数，键冲突抛 IllegalStateException）
Map<String, User> byDept = users.stream()
        .collect(Collectors.toMap(User::getDept, Function.identity(), (a, b) -> b));

// 指定 Map 实现
Map<String, User> linked = users.stream()
        .collect(Collectors.toMap(User::getDept, Function.identity(),
                                  (a, b) -> a, LinkedHashMap::new));
```

#### 分组 `groupingBy`（最重要）

```java
// 一级分组
Map<String, List<User>> byDept = users.stream()
        .collect(Collectors.groupingBy(User::getDept));

// 分组 + 计数
Map<String, Long> countByDept = users.stream()
        .collect(Collectors.groupingBy(User::getDept, Collectors.counting()));

// 分组 + 求和
Map<String, Integer> salaryByDept = users.stream()
        .collect(Collectors.groupingBy(User::getDept, Collectors.summingInt(User::getSalary)));

// 分组 + 平均
Map<String, Double> avgSalaryByDept = users.stream()
        .collect(Collectors.groupingBy(User::getDept,
                Collectors.averagingInt(User::getSalary)));

// 分组 + 取字段
Map<String, List<String>> namesByDept = users.stream()
        .collect(Collectors.groupingBy(User::getDept, Collectors.mapping(User::getName,
                Collectors.toList())));

// 多级分组
Map<String, Map<String, List<User>>> byDeptAndCity = users.stream()
        .collect(Collectors.groupingBy(User::getDept,
                Collectors.groupingBy(User::getCity)));

// 分组 + 最大值对象
Map<String, Optional<User>> maxByDept = users.stream()
        .collect(Collectors.groupingBy(User::getDept,
                Collectors.maxBy(Comparator.comparingInt(User::getSalary))));

// 指定返回 Map 实现（保持顺序）
Map<String, List<User>> ordered = users.stream()
        .collect(Collectors.groupingBy(User::getDept, LinkedHashMap::new, Collectors.toList()));
```

#### 分区 `partitioningBy`

`groupingBy` 的特例：按 `boolean` 分两组，结果 Map 一定有两个键 `true` / `false`。

```java
Map<Boolean, List<User>> adultPartition = users.stream()
        .collect(Collectors.partitioningBy(u -> u.getAge() >= 18));

List<User> adults = adultPartition.get(true);
List<User> minors = adultPartition.get(false);
```

**和 `groupingBy` 的区别**：`partitioningBy` 结果**一定包含两个键**（即使某一组为空），`groupingBy` 只包含出现过的键。

#### 拼接 `joining`

```java
String names = users.stream()
        .map(User::getName)
        .collect(Collectors.joining(", ", "[", "]"));   // [a, b, c]

// 无分隔符
String concat = list.stream().collect(Collectors.joining());
```

#### 其他常用收集器

| 收集器 | 作用 |
|---|---|
| `counting()` | 计数 |
| `summingInt/Long/Double(f)` | 求和 |
| `averagingInt/Long/Double(f)` | 平均 |
| `minBy(cmp)` / `maxBy(cmp)` | 最小/最大 |
| `mapping(f, downstream)` | 先转换再收集 |
| `filtering(pred, downstream)` | 先过滤再收集（JDK 9+） |
| `flatMapping(f, downstream)` | 先拍平再收集（JDK 9+） |
| `reducing(...)` | 自定义归约 |
| `teeing(c1, c2, merger)` | 一次遍历同时做两件事（JDK 12+） |
| `summarizingInt(f)` | 汇总统计（count/sum/min/max/avg） |

#### `teeing`：一次遍历两个结果（JDK 12+）

```java
// 同时求最大值和最小值
record MinMax(int min, int max) {}
MinMax mm = list.stream().collect(Collectors.teeing(
        Collectors.minBy(Integer::compare),
        Collectors.maxBy(Integer::compare),
        (min, max) -> new MinMax(min.orElse(0), max.orElse(0))
));
```

---

## 3. 正确用法

### 3.1 分组统计三件套

```java
// 每个部门的：人数、总工资、平均工资
Map<String, Long> count = users.stream()
        .collect(Collectors.groupingBy(User::getDept, Collectors.counting()));

Map<String, Integer> total = users.stream()
        .collect(Collectors.groupingBy(User::getDept, Collectors.summingInt(User::getSalary)));

Map<String, Double> avg = users.stream()
        .collect(Collectors.groupingBy(User::getDept, Collectors.averagingInt(User::getSalary)));
```

### 3.2 一次遍历拿到全部统计

```java
Map<String, IntSummaryStatistics> stats = users.stream()
        .collect(Collectors.groupingBy(User::getDept,
                Collectors.summarizingInt(User::getSalary)));

stats.forEach((dept, s) -> System.out.printf(
        "%s: 人数=%d, 总额=%d, 平均=%.1f, 最高=%d%n",
        dept, s.getCount(), s.getSum(), s.getAverage(), s.getMax()));
```

### 3.3 转 Map 时处理重复键

```java
// 重复键时保留工资高的
Map<String, User> topByDept = users.stream()
        .collect(Collectors.toMap(
                User::getDept,
                Function.identity(),
                BinaryOperator.maxBy(Comparator.comparingInt(User::getSalary))));
```

### 3.4 分组后组内排序取 Top N

```java
Map<String, List<User>> top3ByDept = users.stream()
        .collect(Collectors.groupingBy(User::getDept,
                Collectors.collectingAndThen(
                        Collectors.toList(),
                        l -> l.stream()
                              .sorted(Comparator.comparingInt(User::getSalary).reversed())
                              .limit(3)
                              .toList())));
```

---

## 4. 版本对照

| 场景 | 老写法 | Stream |
|---|---|---|
| 计数 | 循环 `count++` | `count()` |
| 求和 | 循环累加 | `sum()` / `reduce` |
| 分组 | `Map<String, List>` + 循环 | `groupingBy` |
| 转 Map | 循环 `map.put` | `toMap` |
| 拼接 | `StringBuilder` | `joining` |
| 收集为 List | `collect(Collectors.toList())` | `toList()`（JDK 16+） |

---

## 5. 对比与选型

### 5.1 `groupingBy` vs `partitioningBy`

| | `groupingBy` | `partitioningBy` |
|---|---|---|
| 分组键 | 任意类型 | 只能是 boolean |
| 结果键 | 出现过的分组 | 一定包含 `true`/`false` |
| 用途 | 多组分类 | 二分类 |

### 5.2 `toMap` vs `groupingBy`

| 场景 | 用哪个 |
|---|---|
| 一个键对应**一个值** | `toMap` |
| 一个键对应**多个值**（列表） | `groupingBy` |

```java
// 一个 id 对应一个 user → toMap
Map<Long, User> byId = users.stream().collect(Collectors.toMap(User::getId, u -> u));

// 一个 dept 对应多个 user → groupingBy
Map<String, List<User>> byDept = users.stream().collect(Collectors.groupingBy(User::getDept));
```

### 5.3 收集器选择速查

| 想要 | 用 |
|---|---|
| List | `toList()` / `Collectors.toList()` |
| Set | `Collectors.toSet()` |
| 指定集合类型 | `toCollection(LinkedList::new)` |
| Map | `toMap(k, v)` |
| 分组 | `groupingBy(f)` |
| 二分类 | `partitioningBy(p)` |
| 计数 | `counting()` |
| 求和 | `summingInt(f)` |
| 平均 | `averagingInt(f)` |
| 拼接 | `joining(sep)` |
| 全部统计 | `summarizingInt(f)` |
| 分组后转换 | `mapping(f, downstream)` |

---

## 6. 常见坑

### 6.1 坑一：`toMap` 键重复抛异常

```java
// 两个 user 的 dept 相同 → IllegalStateException: Duplicate key
Map<String, User> map = users.stream()
        .collect(Collectors.toMap(User::getDept, Function.identity()));
```

**修复**：加合并函数 `(a, b) -> a`。

### 6.2 坑二：`toMap` 值为 null 抛 NPE

```java
// 如果 getName() 返回 null → NullPointerException
Map<Long, String> map = users.stream()
        .collect(Collectors.toMap(User::getId, User::getName));
```

`HashMap` 允许 null 值，但 `Collectors.toMap` 内部用 `map.merge`，`merge` 不接受 null 值。**这是最常见的坑**。

**修复**：

```java
// 方案一：过滤掉 null
.collect(Collectors.toMap(User::getId, u -> u.getName() == null ? "" : u.getName()));

// 方案二：手动收集
Map<Long, String> map = new HashMap<>();
users.forEach(u -> map.put(u.getId(), u.getName()));
```

### 6.3 坑三：`groupingBy` 的键不能为 null

```java
// 如果 getDept() 返回 null → NullPointerException
users.stream().collect(Collectors.groupingBy(User::getDept));
```

**修复**：先过滤或用默认值 `u -> Objects.requireNonNullElse(u.getDept(), "unknown")`。

### 6.4 坑四：`reduce` 的初始值类型

```java
// 错误：identity 和元素类型不匹配，编译错误
int sum = list.stream().reduce(0, (a, b) -> a + b);   // list 是 List<String>

// 正确
int totalLength = list.stream().reduce(0, (acc, s) -> acc + s.length(), Integer::sum);
```

### 6.5 坑五：并行 `reduce` 忘了 combiner

```java
// 错误：并行流用两参数 reduce，结果可能错
Integer sum = list.parallelStream().reduce(0, Integer::sum);   // 对加法碰巧对，对减法会错

// 正确：三参数
Integer sum2 = list.parallelStream().reduce(0, Integer::sum, Integer::sum);
```

### 6.6 坑六：`forEach` 修改外部集合

```java
// 不推荐
List<String> result = new ArrayList<>();
stream.forEach(result::add);

// 推荐
List<String> result = stream.toList();
```

### 6.7 坑七：`collect(Collectors.toList())` 不保证可变

虽然目前返回 `ArrayList`，但**规范不保证**。需要可变集合时用 `toCollection(ArrayList::new)`。

---

## 7. 自测

### 概念问

1. 终止操作有哪些类别？各举两个方法。
2. `reduce` 的三个参数分别是什么含义？

### 对比问

3. `groupingBy` 和 `partitioningBy` 有什么区别？
4. `toMap` 和 `groupingBy` 分别适合什么场景？

### 场景问

5. 「按部门分组，统计每个部门的人数和平均工资」——写出代码。
6. 「把用户列表转成 `Map<Long, String>`（id → name），id 重复时保留后者」——写出代码。

### 参考答案要点

1. 遍历（`forEach`）、收集（`collect`/`toList`）、归约（`reduce`/`count`/`sum`）、匹配（`anyMatch`/`allMatch`）、查找（`findFirst`/`findAny`）。
2. `identity` 初始值；`accumulator` 累加器；`combiner` 并行时合并部分结果。
3. `groupingBy` 按键任意类型分组，只含出现的键；`partitioningBy` 按 boolean 分两组，一定含 `true`/`false` 两个键。
4. `toMap` 用于一键一值；`groupingBy` 用于一键多值（列表）。
5. 
```java
Map<String, Long> count = users.stream().collect(Collectors.groupingBy(User::getDept, Collectors.counting()));
Map<String, Double> avg = users.stream().collect(Collectors.groupingBy(User::getDept, Collectors.averagingInt(User::getSalary)));
```
6. `users.stream().collect(Collectors.toMap(User::getId, User::getName, (a, b) -> b))`。

---

## 8. 延伸阅读

- 下一章：并行流
- `java.util.stream.Collectors` Javadoc
- 《Java 8 实战》第 6 章：用流收集数据

---

**下一章** → [第 7 章 · 并行流](07-并行流.md)