# 第 8 章 · 迭代器与 `ConcurrentModificationException`

> **一句话结论**：`for-each` 底层就是迭代器。迭代器内部有个 `expectedModCount`，
> 每次 `next()` 都检查它是否等于集合的 `modCount`——不等就抛 `ConcurrentModificationException`。
> 这叫 **fail-fast（快速失败）**。**遍历中删元素的唯一正确方式是 `iterator.remove()` 或 `removeIf()`**。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. `for-each` 是什么语法糖？它编译后变成什么？ | 本章 2.1 节 |
| 2. 什么是接口？`Iterator` 是接口还是类？ | 第 2 卷第 4 章 |
| 3. `ArrayList` 的 `size` 和内部数组的关系 | 本卷第 2 章 |

---

## 1. 它解决什么问题

### 1.1 遍历的统一抽象

`ArrayList` 是数组、`LinkedList` 是链表、`HashSet` 是哈希表——它们的内部结构完全不同。如果每种集合都要用不同的方式遍历，代码就没法统一。

**迭代器模式**把「遍历」抽象成一个接口，所有集合都实现它：

```java
public interface Iterator<E> {
    boolean hasNext();   // 还有没有下一个
    E next();            // 取下一个并后移
    void remove();       // 删除刚取出的元素（可选操作）
}
```

这样 `for (X x : collection)` 对所有集合都成立。

### 1.2 遍历中修改的灾难

```java
List<String> list = new ArrayList<>(List.of("a", "b", "c"));
for (String s : list) {
    if (s.equals("b")) list.remove(s);   // ConcurrentModificationException
}
```

为什么报错？因为**遍历时集合的结构被改了，迭代器「不知道」**，继续按旧的索引走就可能越界或漏元素。fail-fast 就是**主动报错，而不是悄悄给出错误结果**。

---

## 2. 核心原理

### 2.1 `for-each` 的真相

```java
// 你写的
for (String s : list) {
    System.out.println(s);
}

// 编译器实际生成的（等价）
for (Iterator<String> it = list.iterator(); it.hasNext(); ) {
    String s = it.next();
    System.out.println(s);
}
```

`for-each` 只能用于实现了 `Iterable` 接口的对象，`Iterable` 只要求一个方法：`Iterator<T> iterator()`。

### 2.2 `modCount` 与 `expectedModCount`

`AbstractList`（`ArrayList` 的父类）有一个字段：

```java
protected transient int modCount = 0;   // 结构修改次数（增、删）
```

- 每次 `add` / `remove` / `clear` 等**改变结构**的操作，`modCount++`
- 迭代器创建时，把自己的 `expectedModCount` 设为当时的 `modCount`

```java
// ArrayList.Itr（简化）
private class Itr implements Iterator<E> {
    int cursor;                    // 下一个要返回的元素下标
    int lastRet = -1;              // 上一个返回的元素下标
    int expectedModCount = modCount;   // 创建迭代器时快照

    public boolean hasNext() {
        return cursor != size;
    }

    public E next() {
        checkForComodification();   // 每次 next 都检查！
        // ... 返回元素
    }

    final void checkForComodification() {
        if (modCount != expectedModCount)
            throw new ConcurrentModificationException();
    }
}
```

### 2.3 为什么遍历中 `list.remove` 会抛异常

```java
for (String s : list) {              // 迭代器 expectedModCount = 3
    if (s.equals("b")) {
        list.remove(s);              // modCount 变成 4，但迭代器还以为是 3
    }
    // 下一轮 it.next() → checkForComodification → 4 != 3 → 抛异常
}
```

**注意**：异常不一定在 `remove` 那一刻抛，而是在**下一次 `next()`** 时才抛。这就是为什么有时「删完最后一个元素」不报错——因为循环结束了，`next()` 没再被调用。

```java
// 删倒数第二个元素，恰好不抛异常（因为删完 size 变了，hasNext 直接返回 false）
List<String> list = new ArrayList<>(List.of("a", "b"));
for (String s : list) {
    if (s.equals("a")) list.remove(s);   // 不抛！但这是巧合，不可依赖
}
```

### 2.4 `iterator.remove()` 为什么不抛异常

迭代器的 `remove` 会**同步更新 `expectedModCount`**：

```java
public void remove() {
    if (lastRet < 0) throw new IllegalStateException();
    checkForComodification();
    ArrayList.this.remove(lastRet);      // 真正删除，modCount++
    cursor = lastRet;                    // 修正游标
    lastRet = -1;
    expectedModCount = modCount;         // ★ 同步快照，消除差异
}
```

**这是唯一安全的「遍历中删除」方式**。

---

## 3. 正确用法

### 3.1 方式一：`iterator.remove()`

```java
Iterator<String> it = list.iterator();
while (it.hasNext()) {
    String s = it.next();
    if (s.startsWith("x")) {
        it.remove();   // 安全
    }
}
```

### 3.2 方式二：`removeIf`（推荐，最简洁）

```java
list.removeIf(s -> s.startsWith("x"));
```

`removeIf` 内部就是用迭代器实现的，安全且简洁。

### 3.3 方式三：`Collectors` 过滤重建（函数式）

```java
list = list.stream()
        .filter(s -> !s.startsWith("x"))
        .collect(Collectors.toList());
```

### 3.4 `Map` 的遍历删除

```java
// 错误：直接删
for (Map.Entry<String, Integer> e : map.entrySet()) {
    if (e.getValue() == 0) map.remove(e.getKey());   // CME
}

// 正确一：迭代器
Iterator<Map.Entry<String, Integer>> it = map.entrySet().iterator();
while (it.hasNext()) {
    if (it.next().getValue() == 0) it.remove();
}

// 正确二：removeIf（JDK 8+）
map.entrySet().removeIf(e -> e.getValue() == 0);
```

### 3.5 安全地边遍历边收集

```java
// 如果只是想「筛选」，不要边遍历边删，直接新建一个集合
List<String> result = new ArrayList<>();
for (String s : list) {
    if (!s.startsWith("x")) result.add(s);
}
```

---

## 4. 版本对照

| 场景 | 老写法 | 现代写法 |
|---|---|---|
| 遍历删除 | `Iterator` + `it.remove()` | `removeIf` |
| 遍历筛选 | 循环 + 新集合 | `stream().filter().collect()` |
| `Map` 遍历 | `keySet()` + `get` | `entrySet()` / `forEach` |
| 遍历 Map 删除 | 迭代器 | `entrySet().removeIf()` |

---

## 5. 对比与选型

### 5.1 fail-fast vs fail-safe

| | fail-fast | fail-safe |
|---|---|---|
| 代表 | `ArrayList`、`HashMap` | `CopyOnWriteArrayList`、`ConcurrentHashMap` |
| 遍历中修改 | 抛 `ConcurrentModificationException` | 不抛，但不保证看到最新数据 |
| 原理 | `modCount` 检查 | 遍历快照 / 弱一致迭代器 |
| 适用 | 单线程 | 并发 |

### 5.2 删除方式选型

| 场景 | 推荐 |
|---|---|
| 按条件批量删 | `removeIf` |
| 需要复杂逻辑（如删后做其他操作） | `Iterator.remove()` |
| 需要生成新集合 | `stream().filter()` |
| 并发集合 | 直接删（`CopyOnWriteArrayList` 等） |

---

## 6. 常见坑

### 6.1 坑一：`for-each` 里 `list.remove`

```java
for (String s : list) {
    if (...) list.remove(s);   // 抛 CME（或漏删）
}
```

这是最高频的集合 bug。改 `removeIf` 或 `Iterator.remove()`。

### 6.2 坑二：`Arrays.asList` 的迭代器不支持 `remove`

```java
List<String> list = Arrays.asList("a", "b", "c");
list.removeIf(s -> s.equals("a"));   // UnsupportedOperationException
```

`Arrays.asList` 返回的是定长视图，`remove` 操作不支持。

### 6.3 坑三：用 `for (int i...)` 删元素导致漏删

```java
// 错误：删了 i 位置的元素后，后面的元素前移，i 又++，跳过一个
for (int i = 0; i < list.size(); i++) {
    if (list.get(i).startsWith("x")) list.remove(i);
}

// 正确：倒序遍历
for (int i = list.size() - 1; i >= 0; i--) {
    if (list.get(i).startsWith("x")) list.remove(i);
}
```

### 6.4 坑四：以为 `ConcurrentHashMap` 遍历中能随意 `remove`

`ConcurrentHashMap` 的迭代器是弱一致的，遍历中 `remove` **不会抛 CME**，但删除的元素可能已不在本次遍历范围内。语义上安全，但结果要理解清楚。

### 6.5 坑五：多线程同时修改（真正的并发问题）

`fail-fast` 检测到 `modCount` 变化就抛异常，但它**不是线程安全的保证**——它只是「尽量早发现」。多线程下仍可能漏检或误判。真正的并发用并发集合（第 5 卷）。

---

## 7. 自测

### 概念问

1. `for-each` 编译后变成什么？它依赖哪个接口？
2. `modCount` 和 `expectedModCount` 分别是什么？什么时候比较？

### 对比问

3. 为什么 `list.remove()` 会抛 `ConcurrentModificationException`，而 `iterator.remove()` 不会？
4. fail-fast 和 fail-safe 迭代器的区别？

### 场景问

5. 「删除列表中所有 null 元素」——写出最简洁的写法。
6. 「遍历 Map，删除 value 为 0 的条目」——怎么写？

### 参考答案要点

1. 变成 `for (Iterator it = c.iterator(); it.hasNext(); )`，依赖 `Iterable` 接口。
2. `modCount` 是集合的结构修改次数；`expectedModCount` 是迭代器创建时的快照。每次 `next()` 时比较，不等就抛异常。
3. `iterator.remove()` 会同步 `expectedModCount = modCount`；`list.remove()` 只改 `modCount`，迭代器不知道。
4. fail-fast 遍历中修改立即抛异常；fail-safe 基于快照/弱一致，不抛但可能看不到最新数据。
5. `list.removeIf(Objects::isNull)`。
6. `map.entrySet().removeIf(e -> e.getValue() == 0)`。

---

## 8. 延伸阅读

- 下一章：泛型：擦除、通配符 PECS、桥接方法
- JDK 源码：`java.util.ArrayList.Itr#checkForComodification`
- 第 5 卷：并发集合的弱一致迭代器

---

**下一章** → [第 9 章 · 泛型：擦除、通配符 PECS、桥接方法](09-泛型擦除通配符PECS桥接方法.md)