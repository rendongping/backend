# 第 6 章 · `TreeMap` 与 `Comparator`

> **一句话结论**：`TreeMap` 是**基于红黑树的有序 Map**，所有操作 O(log n)，遍历时按 key 从小到大。
> 排序规则由 `Comparable`（元素自带）或 `Comparator`（外部传入）决定。
> **最大的坑：用 `o1 - o2` 写比较器会整数溢出，必须用 `Integer.compare`。**

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 什么是接口？`Comparable` 和 `Comparator` 都是接口，为什么要有两个？ | 第 2 卷第 4 章 |
| 2. 泛型方法的写法 `<T extends Comparable<T>>` | 本卷第 9 章 |
| 3. 二叉搜索树的基本性质（左小右大） | 本章 2.1 节会简述 |

---

## 1. 它解决什么问题

`HashMap` 查找快，但**无序**。业务里常有「按 key 排序遍历」「找某个范围的数据」的需求：

- 学生成绩按分数从高到低排名
- 时间序列按时间排序
- 找「价格在 100~200 之间的商品」
- 找「比某个值大的最小元素」（`ceilingKey`）

这些 `HashMap` 都做不到（要么每次遍历排序，要么放弃 O(1)）。`TreeMap` 用红黑树在 O(log n) 内同时支持**有序遍历**和**范围查询**。

---

## 2. 核心原理

### 2.1 红黑树是什么（够用版）

红黑树是一种**自平衡二叉搜索树**，满足：

1. 每个节点非红即黑
2. 根节点是黑
3. 叶子（NIL）是黑
4. 红节点的子节点必须是黑（不能红红相连）
5. 从任一节点到其所有叶子的路径，黑节点数量相同

**它保证树高始终是 O(log n)**，所以查找、插入、删除都是 O(log n)。插入/删除后通过「变色 + 旋转」恢复平衡。

> 本手册不逐行讲旋转。你只需知道：**红黑树是「近似平衡的二叉搜索树」，增删查都是 O(log n)**，比 `HashMap` 的 O(1) 慢，但换来有序性。

### 2.2 `TreeMap` 的结构

```java
public class TreeMap<K,V> {
    private final Comparator<? super K> comparator;   // 外部比较器，可为 null
    private transient Entry<K,V> root;                // 红黑树根
    private transient int size;

    static final class Entry<K,V> {
        K key; V value;
        Entry<K,V> left, right, parent;
        boolean color;   // true=黑，false=红
    }
}
```

每个节点有 `left/right/parent` 三个指针 + 颜色标记。

### 2.3 排序规则：`Comparable` vs `Comparator`

| | `Comparable` | `Comparator` |
|---|---|---|
| 包 | `java.lang` | `java.util` |
| 方法 | `int compareTo(T o)` | `int compare(T o1, T o2)` |
| 实现位置 | **元素类自己实现** | **外部单独写一个比较器** |
| 排序规则 | 一种（自然顺序） | 可以写无数种 |
| 典型 | `String`、`Integer` 都实现了 | 按年龄排、按价格排…… |

```java
// Comparable：元素自己会比较
public class Student implements Comparable<Student> {
    private int score;
    @Override
    public int compareTo(Student o) {
        return Integer.compare(this.score, o.score);   // 按分数升序
    }
}
TreeSet<Student> byScore = new TreeSet<>();   // 用自然顺序

// Comparator：外部定义规则
TreeSet<Student> byName = new TreeSet<>(Comparator.comparing(Student::getName));
```

**优先级**：`TreeMap` 构造时传了 `Comparator` 就用它；没传就用 key 的 `compareTo`。**两者都没有 → 运行时抛 `ClassCastException`**。

### 2.4 比较器的返回值约定

`compare(o1, o2)` 返回：

| 返回值 | 含义 |
|---|---|
| 负数 | `o1 < o2`，`o1` 排前面 |
| 0 | `o1 == o2`（**视为相等，TreeMap 会去重！**） |
| 正数 | `o1 > o2`，`o1` 排后面 |

**关键**：返回 0 时，`TreeMap` 认为两个 key 相同，**后者覆盖前者**。这是「按某个字段排序时数据莫名丢失」的根源（见 6.2）。

### 2.5 范围查询 API

```java
TreeMap<Integer, String> map = new TreeMap<>();
map.put(1, "a"); map.put(3, "c"); map.put(5, "e"); map.put(7, "g");

map.firstKey();              // 1
map.lastKey();               // 7
map.ceilingKey(4);           // 5   ≥4 的最小 key
map.floorKey(4);             // 3   ≤4 的最大 key
map.higherKey(3);            // 5   严格大于 3
map.lowerKey(3);             // 1   严格小于 3
map.headMap(5);              // {1=a, 3=c}   不含 5
map.tailMap(5);              // {5=e, 7=g}   含 5
map.subMap(3, 7);            // {3=c, 5=e}   左闭右开
```

这些是 `HashMap` 完全没有的能力。

---

## 3. 正确用法

### 3.1 用 `Comparator.comparing` 链式构建

```java
// 按年龄升序，年龄相同按姓名升序
Comparator<Person> cmp = Comparator
        .comparingInt(Person::getAge)
        .thenComparing(Person::getName);

// 降序：reversed()
Comparator<Person> byAgeDesc = Comparator.comparingInt(Person::getAge).reversed();

// 处理 null：null 排最前
Comparator<String> nullsFirst = Comparator.nullsFirst(Comparator.naturalOrder());
```

### 3.2 正确的整数比较（避免溢出）

```java
// 错误：大数相减溢出
Comparator<Integer> bad = (a, b) -> a - b;
bad.compare(Integer.MAX_VALUE, -1);   // 溢出成负数，结果完全错误

// 正确
Comparator<Integer> good = Integer::compare;
// 或
Comparator<Integer> good2 = Comparator.comparingInt(x -> x);
```

### 3.3 按对象字段排序的 `TreeMap`

```java
// key 是自定义对象：必须给 Comparator，或让对象实现 Comparable
TreeMap<Person, String> byAge = new TreeMap<>(Comparator.comparingInt(Person::getAge));
```

### 3.4 找范围数据

```java
// 找价格在 [100, 200] 的商品
NavigableMap<Integer, Product> priceMap = new TreeMap<>();
// ... 填充
SortedMap<Integer, Product> range = priceMap.subMap(100, true, 200, true);  // 双闭区间
```

---

## 4. 版本对照

| 场景 | 老写法 | 现代写法 |
|---|---|---|
| 比较器 | 匿名内部类 `new Comparator<>() {...}` | Lambda / `Comparator.comparing` |
| 多字段排序 | 手写 if-else 比较 | `thenComparing` |
| 降序 | 交换参数 | `.reversed()` |
| 找范围 | 遍历过滤 | `subMap` / `headMap` / `tailMap` |

---

## 5. 对比与选型

### 5.1 `HashMap` vs `TreeMap` vs `LinkedHashMap`

| | `HashMap` | `TreeMap` | `LinkedHashMap` |
|---|---|---|---|
| 底层 | 哈希表 | 红黑树 | 哈希表 + 链表 |
| 顺序 | 无序 | key 排序 | 插入/访问顺序 |
| 查找 | O(1) | O(log n) | O(1) |
| 范围查询 | 不支持 | **支持** | 不支持 |
| null key | 允许 1 个 | **不允许**（无法比较） | 允许 1 个 |
| 用途 | 通用 | 有序、范围 | 保序、LRU |

### 5.2 选型结论

| 场景 | 选择 |
|---|---|
| 只需键值、不在乎顺序 | `HashMap` |
| 需要 key 有序遍历 | `TreeMap` |
| 需要范围查询（找区间、找前后） | `TreeMap` |
| 需要排行榜（按分数） | `TreeMap` 或直接排序 List |
| 需要插入顺序 | `LinkedHashMap` |

---

## 6. 常见坑

### 6.1 坑一：`a - b` 整数溢出

```java
// 错误：Integer.MAX_VALUE - (-1) 溢出
List<Integer> list = new ArrayList<>(List.of(Integer.MAX_VALUE, -1, 0));
list.sort((a, b) -> a - b);   // 结果错乱
```

**正确**：`Integer.compare(a, b)` 或 `Comparator.comparingInt`。

### 6.2 坑二：按字段排序时返回 0 导致去重

```java
// 想按年龄排序保存所有学生，但同年龄的都被覆盖了！
TreeMap<Student, String> map = new TreeMap<>(
    Comparator.comparingInt(Student::getAge));   // 年龄相同的 compare 返回 0
map.put(new Student("张三", 20), "A");
map.put(new Student("李四", 20), "B");   // 覆盖了张三！size = 1
```

**原因**：`TreeMap` 用 `compare` 判断 key 是否相等，返回 0 就视为同一个 key。

**正确做法**：比较器加上唯一字段（如 id）作为最后一级：

```java
Comparator<Student> cmp = Comparator
        .comparingInt(Student::getAge)
        .thenComparing(Student::getId);   // 保证不相等
```

### 6.3 坑三：`TreeMap` 用 `null` key

```java
new TreeMap<String, Integer>().put(null, 1);   // NullPointerException
```

`TreeMap` 需要对 key 调用 `compareTo`，`null` 无法比较。`HashMap` 可以（`null` 的 hash 固定为 0）。

### 6.4 坑四：比较器与 `equals` 不一致

```java
// 比较器认为相等，但 equals 认为不等 → 集合行为诡异
Comparator<String> caseInsensitive = String.CASE_INSENSITIVE_ORDER;
TreeSet<String> set = new TreeSet<>(caseInsensitive);
set.add("A");
set.add("a");   // 被去重（比较器认为相等），但 "A".equals("a") 是 false
```

**建议**：比较器返回 0 的语义应尽量与 `equals` 一致，否则会出现「集合里没有，但 contains 返回 true/false 反直觉」的问题。

### 6.5 坑五：`subMap` 返回视图，修改会影响原 map

```java
SortedMap<Integer, String> sub = map.subMap(1, 5);
sub.clear();   // 原 map 的 [1,5) 区间也被清空！
```

要独立副本就 `new TreeMap<>(map.subMap(1, 5))`。

---

## 7. 自测

### 概念问

1. `TreeMap` 的底层是什么？为什么它能保证有序？
2. `Comparable` 和 `Comparator` 有什么区别？`TreeMap` 优先用哪个？

### 对比问

3. `TreeMap` 和 `HashMap` 在查找、有序性、null key 上分别怎样？
4. 为什么 `TreeMap` 不允许 null key？

### 场景问

5. 「学生成绩按分数从高到低排名，同分按学号升序」——写出比较器。
6. 「找价格在 100~200 之间、按价格排序的商品」——用什么结构？用什么方法？

### 参考答案要点

1. 红黑树（自平衡二叉搜索树）；中序遍历天然有序，查找 O(log n)。
2. `Comparable` 是元素自带一种自然顺序；`Comparator` 是外部可写多种规则。`TreeMap` 构造时传了 `Comparator` 就用它，否则用 key 的 `compareTo`。
3. `TreeMap` O(log n) 有序、不允许 null key；`HashMap` O(1) 无序、允许 1 个 null key。
4. 需要对 key 调用 `compareTo`，`null` 无法比较。
5. `Comparator.comparingInt(Student::getScore).reversed().thenComparing(Student::getId)`。
6. `TreeMap<Integer, Product>`，用 `subMap(100, true, 200, true)`。

---

## 8. 延伸阅读

- 下一章：`Set` 家族与去重原理
- JDK 源码：`java.util.TreeMap#getCeilingEntry`、`#put`
- 第 2 卷第 3 章：多态（理解 `Comparator` 作为函数式接口）

---

**下一章** → [第 7 章 · `Set` 家族与去重原理](07-Set家族与去重原理.md)