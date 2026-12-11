# 第 5 章 · `LinkedHashMap` 与 LRU

> **一句话结论**：`LinkedHashMap` = `HashMap` + 一条双向链表，链表决定遍历顺序。
> 默认是**插入顺序**；把构造参数 `accessOrder` 设为 `true`，就变成**访问顺序**——
> 最近访问的元素被移到链表尾部，最久没访问的在头部。**再重写 `removeEldestEntry`，
> 就得到一个 O(1) 的 LRU 缓存，全程不到 10 行代码。**

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. `HashMap` 的底层结构和 put 流程 | 本卷第 3 章 |
| 2. `HashMap` 的节点 `Node` 长什么样？ | 本卷第 3 章 2.1 节 |
| 3. 什么是 LRU？它淘汰谁？ | 本章 1.2 节会讲 |
| 4. 方法重写（`@Override`）的规则 | 第 2 卷第 3 章 |

---

## 1. 它解决什么问题

### 1.1 `HashMap` 无序带来的麻烦

```java
Map<String, Integer> map = new HashMap<>();
map.put("one", 1);
map.put("two", 2);
map.put("three", 3);
System.out.println(map);   // 可能是 {two=2, one=1, three=3}，和放入顺序无关
```

业务里经常需要「按放入顺序遍历」：配置项、日志字段、报表列……`HashMap` 做不到。`LinkedHashMap` 就是为此而生。

### 1.2 什么是 LRU

**LRU（Least Recently Used，最近最少使用）**：缓存满了，淘汰「最久没被访问」的那个。

```
容量 3 的缓存，访问序列：A B C A D
   A → [A]
   B → [A B]
   C → [A B C]
   A → [B C A]   （A 被访问，移到最近使用端）
   D → [C A D]   （满了，淘汰最久未用的 B）
```

LRU 是「局部性原理」的直接应用：最近用过的，未来大概率还会用。

---

## 2. 核心原理

### 2.1 `LinkedHashMap` 的结构

```java
public class LinkedHashMap<K,V> extends HashMap<K,V> {
    static class Entry<K,V> extends HashMap.Node<K,V> {
        Entry<K,V> before, after;   // 在 HashMap.Node 基础上加两个指针
    }
    transient LinkedHashMap.Entry<K,V> head;   // 双向链表头
    transient LinkedHashMap.Entry<K,V> tail;   // 双向链表尾
    final boolean accessOrder;                 // false=插入顺序，true=访问顺序
}
```

**关键**：`LinkedHashMap` 的每个节点**同时**在两张「网」里：

1. **哈希表**（继承自 `HashMap`）：负责 O(1) 查找
2. **双向链表**：负责维护顺序

```
哈希桶：[0] → [1] → [2] → ...
                    ↓
                Entry(a) ←→ Entry(b) ←→ Entry(c)   ← 双向链表串起所有元素
                (head)                    (tail)
```

### 2.2 插入顺序 vs 访问顺序

```java
// 插入顺序（默认）：链表顺序 = put 的顺序
Map<String, Integer> insertOrder = new LinkedHashMap<>();

// 访问顺序：每次 get/put 已存在的 key，把该节点移到链表尾部
Map<String, Integer> accessOrder = new LinkedHashMap<>(16, 0.75f, true);
```

**访问顺序的机制**：`HashMap` 里留了一个钩子方法 `afterNodeAccess`，`LinkedHashMap` 重写了它：

```java
// 每次 get 或 put 已存在 key 后调用
void afterNodeAccess(Node<K,V> e) {
    if (accessOrder) {
        // 把节点 e 移到链表尾部（最近使用端）
        moveNodeToLast(e);
    }
}
```

`HashMap` 在 `getNode` / `putVal` 里调用了这个钩子，`LinkedHashMap` 借此实现了「访问即移到尾部」。

### 2.3 `removeEldestEntry`：LRU 的开关

```java
// 默认返回 false，即永不淘汰
protected boolean removeEldestEntry(Map.Entry<K,V> eldest) {
    return false;
}
```

`HashMap` 在**插入新节点后**调用 `afterNodeInsertion`，后者会调 `removeEldestEntry(head)`：

```java
void afterNodeInsertion(boolean evict) {
    LinkedHashMap.Entry<K,V> first;
    if (evict && (first = head) != null && removeEldestEntry(first)) {
        K key = first.key;
        removeNode(hash(key), key, null, false, true);   // 删掉链表头（最久未用）
    }
}
```

**所以 LRU 的实现就三步**：

1. `accessOrder = true`（访问顺序）
2. 重写 `removeEldestEntry`，返回 `size() > capacity`
3. 完事

---

## 3. 正确用法：10 行实现 LRU

```java
public class LRUCache<K, V> extends LinkedHashMap<K, V> {
    private final int capacity;

    public LRUCache(int capacity) {
        super(capacity, 0.75f, true);   // true = 访问顺序
        this.capacity = capacity;
    }

    @Override
    protected boolean removeEldestEntry(Map.Entry<K, V> eldest) {
        return size() > capacity;       // 超容量就淘汰链表头（最久未用）
    }
}
```

测试：

```java
LRUCache<String, Integer> cache = new LRUCache<>(3);
cache.put("A", 1);   // [A]
cache.put("B", 2);   // [A B]
cache.put("C", 3);   // [A B C]
cache.get("A");      // [B C A]   A 被访问，移到尾部
cache.put("D", 4);   // [C A D]   淘汰 B
System.out.println(cache.keySet());   // [C, A, D]
System.out.println(cache.containsKey("B"));  // false
```

### 3.1 线程安全的 LRU

`LinkedHashMap` 不是线程安全的。需要并发时**必须外部加锁**：

```java
public class SyncLRUCache<K, V> {
    private final Map<K, V> map;

    public SyncLRUCache(int capacity) {
        this.map = Collections.synchronizedMap(
            new LinkedHashMap<>(capacity, 0.75f, true) {
                @Override
                protected boolean removeEldestEntry(Map.Entry<K, V> eldest) {
                    return size() > capacity;
                }
            });
    }
}
```

> **注意**：`Collections.synchronizedMap` 只能保证单个方法原子，`get` 之后判空再 `put` 这类复合操作仍需外部 `synchronized`。生产环境建议直接用 **Caffeine**（支持 LRU/LFU/过期，高并发优化）。

### 3.2 其他保序需求

```java
// 需要按插入顺序序列化（如 JSON 字段顺序）
Map<String, Object> ordered = new LinkedHashMap<>();
ordered.put("id", 1);
ordered.put("name", "张三");
ordered.put("age", 20);   // 序列化后字段顺序就是 id, name, age
```

---

## 4. 版本对照

| 场景 | 老写法 | 现代写法 |
|---|---|---|
| LRU 缓存 | 手写双向链表 + HashMap | `LinkedHashMap(accessOrder=true)` |
| 生产级缓存 | `LinkedHashMap` + 加锁 | Caffeine / Guava Cache |
| 保序 Map | `TreeMap`（按 key 排序，不是插入序） | `LinkedHashMap` |

---

## 5. 对比与选型

### 5.1 三种 Map 的顺序对比

| | `HashMap` | `LinkedHashMap` | `TreeMap` |
|---|---|---|---|
| 遍历顺序 | 无序 | 插入序 / 访问序 | key 排序 |
| 查找 | O(1) | O(1) | O(log n) |
| 额外内存 | 无 | 每节点两个指针 | 红黑树结构 |
| LRU | 做不到 | **天然支持** | 做不到 |

### 5.2 选型结论

| 场景 | 选择 |
|---|---|
| 只需键值查找 | `HashMap` |
| 需要遍历顺序稳定 | `LinkedHashMap` |
| 需要 LRU / 访问序 | `LinkedHashMap(accessOrder=true)` |
| 需要按 key 排序 / 范围查询 | `TreeMap` |
| 高并发生产缓存 | Caffeine |

---

## 6. 常见坑

### 6.1 坑一：忘了 `accessOrder=true`

```java
// 错误：默认是插入顺序，get 不会改变顺序，LRU 失效
new LinkedHashMap<>(16, 0.75f);   // 第三个参数默认 false

// 正确
new LinkedHashMap<>(16, 0.75f, true);
```

### 6.2 坑二：`removeEldestEntry` 判断写反

```java
// 错误：容量判断写反，会导致刚放入就被删
return size() < capacity;

// 正确
return size() > capacity;
```

### 6.3 坑三：以为 `LinkedHashMap` 线程安全

它不是。多线程下会像 `HashMap` 一样出问题。并发场景要么外部加锁，要么用 Caffeine。

### 6.4 坑四：`get` 也算「访问」，会改变顺序

```java
LinkedHashMap<String, Integer> map = new LinkedHashMap<>(16, 0.75f, true);
map.put("a", 1);
map.put("b", 2);
map.get("a");   // 顺序变成 [b, a]！get 也会触发 afterNodeAccess
```

如果不希望 `get` 改变顺序，就别用 `accessOrder=true`。

### 6.5 坑五：`containsKey` 不触发访问

```java
map.containsKey("a");   // 不会改变顺序（内部用 getNode 但不调 afterNodeAccess）
```

细节：`containsKey` 走的是 `getNode`，但**不会**触发 `afterNodeAccess`，所以不计入「访问」。而 `get` 会。

---

## 7. 自测

### 概念问

1. `LinkedHashMap` 相比 `HashMap` 多了什么结构？它如何同时保证 O(1) 查找和有序遍历？
2. `accessOrder` 参数控制什么？

### 对比问

3. `LinkedHashMap` 的插入顺序和访问顺序有什么区别？分别适合什么场景？
4. `LinkedHashMap` 实现 LRU 和「自己写双向链表 + HashMap」相比，优势在哪？

### 场景问

5. 「实现一个容量为 100 的本地 LRU 缓存」——写出核心代码。
6. 「需要一个 Map，遍历时字段顺序和写入一致，用于 JSON 序列化」——用什么？

### 参考答案要点

1. 多了双向链表（`before`/`after` 指针、`head`/`tail`）。哈希表负责查找 O(1)，双向链表负责顺序。
2. `accessOrder=false`（默认）插入顺序；`true` 访问顺序（每次 get/put 已存在 key 把节点移到尾部）。
3. 插入顺序适合「配置、序列化字段顺序」；访问顺序适合「LRU、最近使用优先」。
4. 复用 `HashMap` 的哈希逻辑和扩容，只需重写 `removeEldestEntry`，代码量极少、不易出错。
5. 继承 `LinkedHashMap`，`super(100, 0.75f, true)`，重写 `removeEldestEntry` 返回 `size() > 100`。
6. `LinkedHashMap`（默认插入顺序），或 `Map.of` 不行（无序）。

---

## 8. 延伸阅读

- 下一章：`TreeMap` 与 `Comparator`
- JDK 源码：`java.util.LinkedHashMap#afterNodeAccess`、`#afterNodeInsertion`、`#removeEldestEntry`
- Caffeine 官方文档：生产级本地缓存

---

**下一章** → [第 6 章 · `TreeMap` 与 `Comparator`](06-TreeMap与Comparator.md)