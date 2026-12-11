# 第 2 章 · `ArrayList` 与 `LinkedList`

> **一句话结论**：`ArrayList` 是「一个会自动扩容的数组」，`LinkedList` 是「双向链表」。
> 但**「LinkedList 增删快」是个半真命题**——只有你已经拿到节点引用时才快，按索引增删仍是 O(n)。
> 所以真实项目里 **99% 用 `ArrayList`**，`LinkedList` 主要出现在面试题里。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 数组在内存里是连续的吗？`int[] a = new int[10]` 占多大空间？ | 第 1 卷第 5 章《数组》 |
| 2. 什么是「扩容」？为什么数组不能原地变长？ | 第 1 卷第 5 章 |
| 3. 什么是链表？单链表和双向链表差在哪？ | 第 1 卷第 5 章 |
| 4. `System.arraycopy` 是干什么的？ | 第 1 卷第 5 章 |

---

## 1. 它解决什么问题

数组能存数据，但长度固定。业务里「用户列表」有多少人？没人知道。于是需要一个**能自动变长的数组**——这就是 `ArrayList`。

```java
List<String> list = new ArrayList<>();   // 一开始根本没分配 10 个格子
list.add("a");   // 第一个元素才真正分配数组
// 一直 add，装满了它自己翻倍
```

`LinkedList` 解决的是另一个问题：**频繁在头部插入**。数组头插要把所有元素后移，链表头插只改两个指针。

---

## 2. 核心原理

### 2.1 `ArrayList` 的底层结构

`ArrayList` 内部就三个字段（JDK 21 简化）：

```java
public class ArrayList<E> {
    transient Object[] elementData;   // 真正存数据的数组
    private int size;                 // 实际元素个数（不是数组长度！）
    // modCount 在父类 AbstractList，用于 fail-fast（第 8 章）
}
```

**关键区分**：

| 概念 | 含义 | 获取方式 |
|---|---|---|
| `size` | 实际装了几个元素 | `list.size()` |
| `elementData.length`（容量） | 数组能装几个 | 无公开方法，反射才能看 |

`size <= capacity` 永远成立。`size` 是「用了多少」，`capacity` 是「能装多少」。

### 2.2 扩容机制（必须背下来）

```
add 一个元素时：
1. 先检查 size + 1 会不会超过 capacity
2. 不超 → 直接 elementData[size++] = e，结束
3. 超了 → 扩容：
   newCapacity = oldCapacity + (oldCapacity >> 1)   // 即 1.5 倍
   如果还不够 → 直接用需要的最小容量
   如果超过 MAX_ARRAY_SIZE → 用 Integer.MAX_VALUE
   Arrays.copyOf(elementData, newCapacity)          // 拷贝到新数组
4. 再放入元素
```

**三个必须记住的数字**：

| 阶段 | 容量 |
|---|---|
| `new ArrayList<>()` 后 | **0**（空数组 `DEFAULTCAPACITY_EMPTY_ELEMENTDATA`） |
| 第一次 `add` | **10**（`DEFAULT_CAPACITY`） |
| 之后每次装满 | × 1.5 |

```java
// JDK 21 源码（简化）
private Object[] grow(int minCapacity) {
    int oldCapacity = elementData.length;
    if (oldCapacity > 0) {
        int newCapacity = oldCapacity + (oldCapacity >> 1);  // 1.5 倍
        if (newCapacity - minCapacity < 0)
            newCapacity = minCapacity;
        return elementData = Arrays.copyOf(elementData, newCapacity);
    } else {
        return elementData = new Object[Math.max(DEFAULT_CAPACITY, minCapacity)];
    }
}
```

> **为什么是 1.5 倍而不是 2 倍？** 2 倍增长（`HashMap` 用 2 倍）会导致「上一次扩容的空间 + 新空间」永远无法被后续分配复用（因为总和总是差一点），1.5 倍则可以让释放的旧空间在若干次扩容后被重新利用，减少内存碎片。这是工程权衡，不是数学最优。

### 2.3 扩容的代价

每次扩容都要 `Arrays.copyOf`（底层 `System.arraycopy`，是 native 方法，很快但仍是 O(n)）。

扩容是**均摊 O(1)**：n 次 add 总共拷贝约 2n 个元素，平均每次 add 拷贝 2 个，所以均摊下来是常数。

**但如果你能预估大小，一定要预设容量**：

```java
// 反例：装 100 万个元素，会扩容约 20 次，拷贝上百万次
List<Integer> bad = new ArrayList<>();

// 正例：一次分配到位，零扩容
List<Integer> good = new ArrayList<>(1_000_000);
```

### 2.4 `ArrayList` 的增删细节

```java
// add(index, e)：把 index 及之后的元素整体后移一位
public void add(int index, E element) {
    System.arraycopy(elementData, index, elementData, index + 1, size - index);
    elementData[index] = element;
    size++;
}

// remove(index)：把 index 之后的元素整体前移一位
public E remove(int index) {
    E oldValue = elementData(index);
    int numMoved = size - index - 1;
    if (numMoved > 0)
        System.arraycopy(elementData, index + 1, elementData, index, numMoved);
    elementData[--size] = null;   // 帮助 GC 回收
    return oldValue;
}
```

**结论**：

- 尾部 add / remove：O(1)
- 中间 add / remove：O(n)（要挪元素）
- 按索引 get / set：O(1)

### 2.5 `LinkedList` 的底层结构

```java
public class LinkedList<E> {
    transient int size;
    transient Node<E> first;   // 头节点
    transient Node<E> last;    // 尾节点

    private static class Node<E> {
        E item;
        Node<E> next;
        Node<E> prev;   // 双向
    }
}
```

每个元素是一个 `Node`，`prev` 指向前一个，`next` 指向后一个。头尾都有引用。

### 2.6 `LinkedList` 的「增删快」真相

```java
// get(index) 的源码：从近的一端开始走
Node<E> node(int index) {
    if (index < (size >> 1)) {          // 前半段：从头走
        Node<E> x = first;
        for (int i = 0; i < index; i++) x = x.next;
        return x;
    } else {                            // 后半段：从尾走
        Node<E> x = last;
        for (int i = size - 1; i > index; i--) x = x.prev;
        return x;
    }
}

// add(index, e)：先 node(index) 定位，再插
public void add(int index, E element) {
    // ...
    if (index == size)
        linkLast(element);              // 尾插 O(1)
    else
        linkBefore(element, node(index)); // 先 O(n) 定位，再 O(1) 插入
}
```

**真相**：

| 操作 | 实际复杂度 | 为什么 |
|---|---|---|
| `add(e)` 尾插 | O(1) | 有 `last` 引用 |
| `add(0, e)` 头插 | O(1) | 有 `first` 引用 |
| `add(index, e)` 中间 | **O(n)** | 要先走 `node(index)` |
| `remove(0)` / `removeLast()` | O(1) | — |
| `remove(index)` 中间 | **O(n)** | 要先定位 |
| `get(index)` | **O(n)** | 要走链表 |

所以「LinkedList 增删快」只在 **`addFirst` / `addLast` / `removeFirst` / `removeLast`** 时成立，也就是当它被当**队列/栈**用时。**中间插入依然是 O(n)**，和 `ArrayList` 一个量级（但 `ArrayList` 的挪动是**连续内存的 memmove，CPU 缓存友好**，实际往往比链表走指针还快）。

> **反直觉但真实**：很多基准测试表明，即使在中间插入，`ArrayList` 也常比 `LinkedList` 快——因为数组是连续内存、CPU 缓存命中率高，而链表节点分散在堆里、每次都要跳指针、缓存 miss。**「链表插入快」是理论复杂度，不等于实际更快。**

### 2.7 `ArrayList` vs `LinkedList` 内存对比

| | `ArrayList` | `LinkedList` |
|---|---|---|
| 每个元素开销 | 4/8 字节引用 | 引用 + 两个指针（约 24 字节/节点） |
| 内存连续性 | 连续，缓存友好 | 分散，缓存不友好 |
| 100 万个 Integer | 约 4~8 MB | 约 24 MB + 对象头 |

`LinkedList` 内存开销是 `ArrayList` 的 **3~6 倍**。

---

## 3. 正确用法

### 3.1 预估容量（最实用的优化）

```java
// 已知大概要装多少，直接给初始容量
List<Order> orders = new ArrayList<>(expectedCount);

// 从已有集合构造时，容量自动 = 源集合大小 + 一点余量
List<Order> copy = new ArrayList<>(existingOrders);
```

### 3.2 批量删除用 `removeIf` 或 `removeAll`

```java
// 反例：边遍历边删，抛 ConcurrentModificationException（第 8 章）
for (String s : list) {
    if (s.startsWith("x")) list.remove(s);
}

// 正例一：removeIf（JDK 8+，内部用迭代器安全删除）
list.removeIf(s -> s.startsWith("x"));

// 正例二：removeAll（批量）
list.removeAll(Set.of("x1", "x2"));
```

### 3.3 用 `ArrayDeque` 代替 `LinkedList` 当栈/队列

```java
// 不推荐
Deque<String> stack = new LinkedList<>();
Deque<String> queue = new LinkedList<>();

// 推荐：ArrayDeque 更快、更省内存
Deque<String> stack = new ArrayDeque<>();
Deque<String> queue = new ArrayDeque<>();
```

`ArrayDeque` 是**环形数组**实现的，兼具数组的缓存友好和双端操作 O(1)，是 JDK 官方推荐的栈/队列实现。

### 3.4 不可变列表用 `List.of`

```java
// 常量、配置、方法返回值，用不可变集合防止被改
private static final List<String> ALLOWED = List.of("A", "B", "C");
```

---

## 4. 版本对照

| 场景 | 旧写法 | 现代写法 |
|---|---|---|
| 遍历删除 | `Iterator` + `it.remove()` | `removeIf` |
| 栈 | `new Stack<>()` | `new ArrayDeque<>()` |
| 队列 | `new LinkedList<>()` | `new ArrayDeque<>()` |
| 不可变列表 | `Collections.unmodifiableList(...)` | `List.of(...)` |
| 转数组 | `list.toArray(new String[0])` | `list.toArray(String[]::new)` |

---

## 5. 对比与选型

### 5.1 复杂度总表

| 操作 | `ArrayList` | `LinkedList` | `ArrayDeque` |
|---|---|---|---|
| `get(index)` | O(1) | O(n) | 不支持（只能两端） |
| `add(e)` 尾插 | 均摊 O(1) | O(1) | 均摊 O(1) |
| `add(0, e)` 头插 | O(n) | O(1) | O(1) |
| `add(index, e)` | O(n) | O(n) | — |
| `remove(index)` | O(n) | O(n) | — |
| `removeFirst/Last` | O(n) / O(1) | O(1) | O(1) |
| 内存 | 省 | 费 3~6 倍 | 省 |
| 缓存友好 | 是 | 否 | 是 |

### 5.2 选型结论

| 场景 | 选择 |
|---|---|
| 通用列表、随机访问、尾部增删 | `ArrayList` |
| 需要栈 / 队列 / 双端操作 | `ArrayDeque` |
| 频繁在中间插入且已持有节点引用 | `LinkedList`（极罕见） |
| 多线程 | 用 `CopyOnWriteArrayList` 或外部加锁（第 5 卷） |

**一句话**：**默认 `ArrayList`；要栈/队列用 `ArrayDeque`；`LinkedList` 基本不用。**

---

## 6. 常见坑

### 6.1 坑一：以为 `new ArrayList<>(10)` 后 `size` 是 10

```java
List<String> list = new ArrayList<>(10);
System.out.println(list.size());   // 0！不是 10
```

**原因**：`10` 是**容量**（capacity），不是元素个数。`size()` 返回实际元素数。

### 6.2 坑二：`Arrays.asList` 的 `add` 抛异常（见第 1 章 6.1）

### 6.3 坑三：`remove(int)` 与 `remove(Object)` 的重载陷阱

```java
List<Integer> list = new ArrayList<>(List.of(1, 2, 3));
list.remove(1);          // 删的是「索引 1」，即元素 2 —— 不是删元素 1！
list.remove(Integer.valueOf(1));  // 这才是删元素 1
```

**原因**：`remove(int index)` 和 `remove(Object o)` 是两个重载，传 `int` 字面量走索引版本。

### 6.4 坑四：`subList` 返回的是「视图」不是副本

```java
List<String> list = new ArrayList<>(List.of("a", "b", "c", "d"));
List<String> sub = list.subList(1, 3);   // ["b", "c"]
sub.set(0, "X");                          // 原 list 也变了！变成 ["a", "X", "c", "d"]
list.add("e");                            // 之后再用 sub 会抛 ConcurrentModificationException
```

**正确做法**：要独立副本就 `new ArrayList<>(list.subList(1, 3))`。

### 6.5 坑五：`LinkedList` 当 List 用导致性能灾难

```java
LinkedList<String> list = new LinkedList<>();
for (int i = 0; i < 100_000; i++) list.add("x");
// 下面这个循环是 O(n²)，100 万次指针跳转
for (int i = 0; i < list.size(); i++) {
    System.out.println(list.get(i));
}
```

---

## 7. 自测

### 概念问

1. `ArrayList` 的 `size` 和 `capacity` 有什么区别？`new ArrayList<>()` 后两者分别是多少？
2. `ArrayList` 扩容是几倍？为什么不是 2 倍？

### 对比问

3. 为什么说「LinkedList 增删快」是半真命题？
4. `ArrayDeque` 相比 `LinkedList` 当队列有什么优势？

### 场景问

5. 「实现一个 undo 栈，最多保存 50 步」——用什么？怎么控制大小？
6. 「一个已知有 10 万条记录的列表，要频繁按索引读取」——用什么？注意什么？

### 参考答案要点

1. `size` 是实际元素数，`capacity` 是数组能装多少。`new ArrayList<>()` 后 size=0，capacity=0（第一次 add 才变 10）。
2. 1.5 倍。2 倍增长会让新旧空间总和永远无法被后续分配复用，1.5 倍可减少内存碎片。
3. 只有头尾增删 O(1)；中间增删要先 `node(index)` 定位，仍是 O(n)，且缓存不友好，实际常比 `ArrayList` 慢。
4. `ArrayDeque` 基于环形数组，内存连续、缓存友好、无每个节点的指针开销，比 `LinkedList` 更快更省内存。
5. `ArrayDeque`，每次 push 后判断 `size() > 50` 则 `removeLast()`。
6. `ArrayList`，并预设容量 `new ArrayList<>(100_000)` 避免扩容。

---

## 8. 延伸阅读

- 下一章：`HashMap` 完全解析（本卷核心）
- JDK 源码：`java.util.ArrayList#grow`、`java.util.LinkedList#node`
- 基准测试：JMH 对比 `ArrayList` / `LinkedList` 实际性能

---

**下一章** → [第 3 章 · HashMap 完全解析](03-HashMap完全解析.md)