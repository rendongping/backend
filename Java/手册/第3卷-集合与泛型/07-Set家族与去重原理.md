# 第 7 章 · `Set` 家族与去重原理

> **一句话结论**：`Set` 就是「key 固定为某个值的 Map」——`HashSet` 内部就是一个 `HashMap`，
> 元素作为 key，value 是一个固定的 `PRESENT` 假对象。
> 所以**去重的本质就是 `hashCode` 定位 + `equals` 比较**：
> 没重写 `hashCode`，`HashSet` 永远认为对象不同，去重直接失效。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. `equals` 和 `hashCode` 的契约（相等对象 hashCode 必须相等） | 第 2 卷第 5 章 |
| 2. `HashMap` 的 put / 去重逻辑 | 本卷第 3 章 |
| 3. `LinkedHashSet` / `TreeSet` 的底层 | 本卷第 5、6 章 |

---

## 1. 它解决什么问题

「去重」是极常见需求：标签、权限、去重后的 IP、不重复的商品 ID……

用 `List` 手动去重是 O(n²)：

```java
List<String> unique = new ArrayList<>();
for (String s : raw) {
    if (!unique.contains(s)) unique.add(s);   // contains 每次遍历，O(n²)
}
```

`Set` 把去重做到 O(1)（哈希）或 O(log n)（树），且语义清晰：「这是一个不重复的集合」。

---

## 2. 核心原理

### 2.1 `HashSet` = `HashMap` 的马甲

```java
public class HashSet<E> {
    private transient HashMap<E, Object> map;   // 内部就是一个 HashMap
    private static final Object PRESENT = new Object();   // 占位 value

    public boolean add(E e) {
        return map.put(e, PRESENT) == null;   // 只关心 key，value 永远是 PRESENT
    }

    public boolean contains(Object o) {
        return map.containsKey(o);
    }

    public boolean remove(Object o) {
        return map.remove(o) == PRESENT;
    }
}
```

**看懂这段源码，`HashSet` 的一切行为都能推导出来**：

| 问题 | 答案 |
|---|---|
| 为什么能 O(1) 去重？ | 因为底层是 `HashMap` 的 `put` |
| 为什么元素要重写 `hashCode` / `equals`？ | 因为 `HashMap` 靠它们定位和比较 key |
| 为什么允许 1 个 null？ | `HashMap` 允许 1 个 null key |
| 为什么无序？ | `HashMap` 无序 |
| 为什么 `add` 返回 boolean？ | `put` 返回 null 表示之前不存在（新插入） |

### 2.2 去重的完整判定流程

`add(e)` 时，`HashMap` 内部做三件事判断「是否重复」：

```
1. 算 hash = spread(e.hashCode())        // 哈希扰动
2. 定位桶 i = (n - 1) & hash
3. 遍历桶内的链表/红黑树：
   for 每个节点 node:
       if (node.hash == hash && (node.key == e || e.equals(node.key)))
           → 找到相同 key，覆盖 value，返回旧值（add 返回 false，未新增）
   → 没找到，插入新节点（add 返回 true）
```

**关键点**：**先比 hash，再比 equals**。

- `hash` 不同 → 直接认为不同（连 `equals` 都不调）
- `hash` 相同 → 再调 `equals` 确认

所以：**只重写 `equals` 不重写 `hashCode`，两个「内容相同」的对象 hash 不同，会落到不同桶，永远判为不同 → 去重失效**。这就是「必须同时重写」的根本原因。

### 2.3 三种 `Set` 的底层

| | `HashSet` | `LinkedHashSet` | `TreeSet` |
|---|---|---|---|
| 底层 | `HashMap` | `LinkedHashMap` | `TreeMap` |
| 顺序 | 无序 | 插入顺序 | 排序顺序 |
| 去重依据 | `hashCode` + `equals` | `hashCode` + `equals` | `compare`（或 `compareTo`）返回 0 |
| 查找 | O(1) | O(1) | O(log n) |
| null 元素 | 允许 1 个 | 允许 1 个 | 不允许 |

**特别注意 `TreeSet` 的去重依据是 `compare` 返回 0，而不是 `equals`**：

```java
TreeSet<String> set = new TreeSet<>(String.CASE_INSENSITIVE_ORDER);
set.add("A");
set.add("a");   // compare("A","a")==0 → 视为重复，被拒绝
System.out.println(set.size());   // 1，尽管 "A".equals("a") 是 false
```

### 2.4 `HashSet` 的扩容

`HashSet` 的扩容完全由内部 `HashMap` 决定：默认容量 16、负载因子 0.75，元素超过 `16 × 0.75 = 12` 时翻倍到 32。

```java
// 预估元素数时预设容量，避免扩容
Set<String> set = new HashSet<>(expectedSize / 0.75f + 1);  // 常用公式
```

---

## 3. 正确用法

### 3.1 正确的去重（保序）

```java
// 不保序
Set<String> set = new HashSet<>(list);

// 保序（保持原列表首次出现顺序）
List<String> unique = new ArrayList<>(new LinkedHashSet<>(list));

// 排序去重
Set<String> sorted = new TreeSet<>(list);
```

### 3.2 自定义对象去重（必须重写两个方法）

```java
public class User {
    private final String id;
    private final String name;

    // ... 构造、getter

    @Override
    public boolean equals(Object o) {
        if (this == o) return true;
        if (!(o instanceof User u)) return false;   // JDK 16+ 模式匹配
        return Objects.equals(id, u.id);
    }

    @Override
    public int hashCode() {
        return Objects.hash(id);
    }
}

// 现在可以正确去重了
Set<User> users = new HashSet<>();
users.add(new User("1", "张三"));
users.add(new User("1", "张三"));   // 被拒绝
System.out.println(users.size());   // 1
```

> **更简单**：如果 `User` 是不可变数据，直接用 `record`，它自动生成正确的 `equals` / `hashCode`（第 2 卷第 8 章）。

### 3.3 集合运算

```java
Set<Integer> a = new HashSet<>(Set.of(1, 2, 3, 4));
Set<Integer> b = new HashSet<>(Set.of(3, 4, 5, 6));

// 交集
Set<Integer> intersection = new HashSet<>(a);
intersection.retainAll(b);        // {3, 4}

// 并集
Set<Integer> union = new HashSet<>(a);
union.addAll(b);                  // {1,2,3,4,5,6}

// 差集（a 有 b 没有）
Set<Integer> diff = new HashSet<>(a);
diff.removeAll(b);                // {1, 2}
```

### 3.4 不可变 Set

```java
Set<String> fixed = Set.of("A", "B", "C");   // 不可变，不允许 null
```

---

## 4. 版本对照

| 场景 | 老写法 | 现代写法 |
|---|---|---|
| 创建 Set | `new HashSet<>(Arrays.asList(...))` | `Set.of(...)`（不可变） |
| 去重 | 循环 `contains` | `new HashSet<>(list)` |
| 集合运算 | 手写循环 | `retainAll` / `addAll` / `removeAll` |
| 自定义对象去重 | 手写 equals/hashCode | `record` 自动生成 |

---

## 5. 对比与选型

### 5.1 三种 Set 选型

| 需求 | 选择 |
|---|---|
| 只去重，不在乎顺序 | `HashSet` |
| 去重 + 保留插入顺序 | `LinkedHashSet` |
| 去重 + 自动排序 | `TreeSet` |
| 只读常量集合 | `Set.of()` |

### 5.2 `Set` vs `List`

| | `List` | `Set` |
|---|---|---|
| 重复 | 允许 | 不允许 |
| 顺序 | 有（插入序） | 取决于实现 |
| 按索引访问 | 支持 | 不支持 |
| 查找 | O(n)（`contains`） | O(1) / O(log n) |
| 典型用途 | 有序列表、允许重复 | 去重、成员判断 |

---

## 6. 常见坑

### 6.1 坑一：自定义对象只重写 `equals` 不重写 `hashCode`

```java
class Bad {
    String id;
    @Override public boolean equals(Object o) { ... }   // 只重写了 equals
    // 没重写 hashCode
}
Set<Bad> set = new HashSet<>();
set.add(new Bad("1"));
set.add(new Bad("1"));
System.out.println(set.size());   // 2！去重失效
```

**原因**：`hashCode` 用的是 `Object` 默认实现（对象地址相关），两个内容相同的对象 hash 不同，落到不同桶，`equals` 根本没机会被调用。

### 6.2 坑二：修改了作为 key 的对象

```java
Set<User> set = new HashSet<>();
User u = new User("1", "张三");
set.add(u);
u.setId("2");            // 修改了参与 hashCode 的字段
set.contains(u);         // false！hash 变了，找不到原来那个桶
```

**规则**：放进 `HashSet` / 作为 `HashMap` key 的对象，**参与 `hashCode` 的字段必须不可变**。

### 6.3 坑三：`TreeSet` 用 `a - b` 比较溢出（见第 6 章 6.1）

### 6.4 坑四：以为 `HashSet` 有序

`HashSet` 遍历顺序和插入顺序无关，且扩容后会变。要顺序用 `LinkedHashSet`。

### 6.5 坑五：`Set.of()` 里放重复元素或 null

```java
Set.of("a", "a");    // IllegalArgumentException（重复）
Set.of("a", null);   // NullPointerException
```

`Set.of` 在创建时就检查，重复直接抛异常（而不是静默去重）。

---

## 7. 自测

### 概念问

1. `HashSet` 内部是什么？`add` 方法是怎么实现的？
2. `HashSet` 去重时，`hashCode` 和 `equals` 分别起什么作用？

### 对比问

3. `HashSet`、`LinkedHashSet`、`TreeSet` 的去重依据分别是什么？
4. 为什么只重写 `equals` 不重写 `hashCode`，去重会失效？

### 场景问

5. 「对一批用户按 id 去重，保留首次出现的顺序」——怎么写？
6. 「判断一个字符串里有没有重复字符」——用什么结构？

### 参考答案要点

1. 内部是 `HashMap`，元素作为 key、`PRESENT` 作为 value；`add` = `map.put(e, PRESENT) == null`。
2. `hashCode` 定位桶（快速缩小范围），`equals` 在桶内确认是否真的相同。先比 hash 再比 equals。
3. `HashSet`/`LinkedHashSet` 靠 `hashCode` + `equals`；`TreeSet` 靠 `compare` 返回 0。
4. 不重写 `hashCode` 时，两个内容相同的对象 hash 不同，落到不同桶，`equals` 不会被调用，判为不同。
5. `new ArrayList<>(new LinkedHashSet<>(users))`，前提是 `User` 正确重写了 `equals`/`hashCode`（或用 `record`）。
6. `HashSet<Character>`，遍历字符串，`add` 返回 false 即有重复。

---

## 8. 延伸阅读

- 下一章：迭代器与 `ConcurrentModificationException`
- JDK 源码：`java.util.HashSet`（很短，值得通读）
- 第 2 卷第 5 章：`equals` / `hashCode` 契约

---

**下一章** → [第 8 章 · 迭代器与 `ConcurrentModificationException`](08-迭代器与ConcurrentModificationException.md)