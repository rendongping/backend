# 第 4 章 · `ConcurrentHashMap`

> **一句话结论**：`ConcurrentHashMap` 是线程安全的哈希表。JDK 7 用「分段锁」（Segment），
> JDK 8+ 改为「CAS + synchronized 锁单个桶头」——锁粒度从「段」细到「桶」，
> 并发度大幅提升。它**不允许 null key / null value**，`size()` 在并发下只能是近似值。
> **绝对不要用 `Hashtable` 或 `Collections.synchronizedMap` 替代它。**

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. `HashMap` 的 put 流程（哈希扰动、下标、链表/红黑树、扩容） | 本卷第 3 章 |
| 2. 什么是 `synchronized`？锁的是什么？ | 第 5 卷第 4 章 |
| 3. 什么是 CAS？它为什么不用加锁？ | 第 5 卷第 10 章 |
| 4. 什么是「可见性」？`volatile` 保证什么？ | 第 5 卷第 5 章 |
| 5. `HashMap` 多线程下会出什么问题？ | 本卷第 3 章末 |

> 第 2、3 题答不上也能读，本章会解释 CAS 的基本含义。但建议先了解 `HashMap` put 流程。

---

## 1. 它解决什么问题

### 1.1 `HashMap` 在多线程下的三种死法

| 问题 | 后果 |
|---|---|
| JDK 7 头插法 + 并发扩容 | 链表成环 → `get` 死循环 → CPU 100% |
| JDK 8 并发 put | 数据覆盖、size 不准、丢元素 |
| 并发扩容 | 元素被搬到错误位置 |

**为什么 `HashMap` 会成环（JDK 7）**：JDK 7 扩容时用**头插法**把旧链表元素搬到新数组，多线程同时扩容时，两个线程可能把链表指针互相指向，形成环。JDK 8 改成**尾插法**，环没了，但并发下仍会丢数据。

### 1.2 为什么不用 `Hashtable`

`Hashtable` 的每个方法都加 `synchronized`——**整张表一把锁**，同一时刻只能有一个线程操作，并发度等于 1，性能极差。

```java
public synchronized V put(K key, V value) { ... }   // Hashtable：整表锁
```

### 1.3 `ConcurrentHashMap` 的目标

- 读操作**完全无锁**（JDK 8）
- 写操作只锁**一个桶**，不同桶可以并行写
- 扩容支持**多线程协助迁移**

---

## 2. 核心原理

### 2.1 JDK 7：分段锁（Segment）

```
ConcurrentHashMap
├── Segment[0]  ← 继承 ReentrantLock，一把锁
│     └── HashEntry[] 数组 + 链表
├── Segment[1]
├── ...
└── Segment[15]  （默认 16 段，并发度 16）
```

- 每个 `Segment` 是一把独立的锁，锁住一段数据
- 不同 Segment 上的写操作可以真正并行
- 并发度 = Segment 数量（默认 16），**一旦初始化不能改**

**缺点**：并发度固定；内存开销大（每个 Segment 都是一个完整的小 HashMap）。

### 2.2 JDK 8+：CAS + synchronized 锁桶头

JDK 8 彻底抛弃 Segment，回归「数组 + 链表 + 红黑树」，但用更细的锁：

```java
// JDK 8 put 的核心逻辑（简化）
final V putVal(K key, V value, boolean onlyIfAbsent) {
    if (key == null || value == null) throw new NullPointerException();
    int hash = spread(key.hashCode());
    for (Node<K,V>[] tab = table;;) {
        Node<K,V> f; int n, i, fh;
        if (tab == null || (n = tab.length) == 0)
            tab = initTable();                       // ① 懒初始化，CAS 保证只有一个线程初始化
        else if ((f = tabAt(tab, i = (n - 1) & hash)) == null) {
            if (casTabAt(tab, i, null, new Node<>(hash, key, value)))
                break;                               // ② 桶为空：CAS 直接放，无锁
        }
        else if ((fh = f.hash) == MOVED)
            tab = helpTransfer(tab, f);              // ③ 正在扩容：帮忙迁移
        else {
            synchronized (f) {                       // ④ 桶非空：锁住桶头节点
                // 在链表/红黑树里插入或更新
            }
        }
    }
    addCount(1L, binCount);                          // ⑤ 更新计数（baseCount + CounterCell）
    return null;
}
```

**四种情况分别处理**：

| 情况 | 处理 | 是否加锁 |
|---|---|---|
| 桶为空 | CAS 直接放入新节点 | 无锁 |
| 桶正在迁移（`MOVED`） | 当前线程协助扩容 | 无锁 |
| 桶有元素 | `synchronized(桶头节点)` 后插入 | 锁单个桶 |
| 初始化 | CAS 竞争，只有一个线程成功 | CAS |

**关键点**：

1. **锁对象是桶的头节点**（`f`），不是整个表——不同桶互不影响
2. **读操作完全无锁**：`get` 用 `volatile` 读 `tabAt`，靠 `Node.val` 的 `volatile` 保证可见性
3. **`MOVED` 标记**：扩容时把桶头替换为一个 `ForwardingNode`（hash = -1），其他线程看到就帮忙迁移

### 2.3 `get` 为什么无锁

```java
public V get(Object key) {
    int h = spread(key.hashCode());
    Node<K,V>[] tab; Node<K,V> e;
    if ((tab = table) != null && (e = tabAt(tab, (tab.length - 1) & h)) != null) {
        // 直接读，不加锁
        if (e.hash == h && (ek = e.key) == key || (ek != null && key.equals(ek)))
            return e.val;
        // 链表/红黑树遍历...
    }
    return null;
}
```

- `table` 和 `Node.val` 都是 `volatile`，保证读到的是最新值
- 即使读到正在被修改的节点，`volatile` 保证不会读到「半个对象」
- 所以 `get` 无需加锁，性能极高

### 2.4 计数：`baseCount` + `CounterCell`

`size()` 在并发下很难精确。JDK 8 用类似 `LongAdder` 的分段计数：

```java
private transient volatile long baseCount;         // 基础计数
private transient volatile CounterCell[] counterCells;  // 分散计数
```

- 无竞争时直接 CAS 更新 `baseCount`
- 有竞争时，把增量分散到不同 `CounterCell`（减少 CAS 失败）
- `size()` = `baseCount` + 所有 `CounterCell` 之和

**注意**：`size()` 返回的是**近似值**（统计过程中可能有其他线程在改）。需要精确值用 `mappingCount()`（返回 `long`，也只是近似）。

### 2.5 扩容：多线程协助迁移

- 扩容时，老数组的每个桶迁移完，就放一个 `ForwardingNode`
- 其他线程 put 时遇到 `ForwardingNode`，就调用 `helpTransfer` **一起迁移**
- 迁移时按「步长」划分区间，每个线程负责一段，避免重复劳动

这就是为什么 `ConcurrentHashMap` 扩容不会像 `HashMap` 那样成为单点瓶颈。

### 2.6 为什么不允许 null

```java
if (key == null || value == null) throw new NullPointerException();
```

**根本原因：并发下无法区分「不存在」和「值为 null」**。

`HashMap` 可以用 `containsKey` 判断，因为单线程下 `get` 返回 null 后，`containsKey` 的结果是稳定的。但 `ConcurrentHashMap` 中：

```java
// 线程 A
if (map.get(key) == null) {   // 返回 null
    // 线程 B 可能刚 put(key, null) 又 remove 了
}
// 无法区分：key 不存在？还是 value 就是 null？
```

`get` 返回 null 时，你无法确定是「没有这个 key」还是「key 对应的 value 是 null」，而再调 `containsKey` 时状态可能已变。**为了消除歧义，直接禁止 null**。

---

## 3. 正确用法

### 3.1 原子复合操作（重点）

`ConcurrentHashMap` 提供了多个**原子复合操作**，这是它相对「加锁的 HashMap」最大的价值：

```java
ConcurrentHashMap<String, Integer> map = new ConcurrentHashMap<>();

// 1. putIfAbsent：不存在才放
map.putIfAbsent("a", 1);

// 2. computeIfAbsent：不存在才计算并放入（懒加载缓存）
map.computeIfAbsent("b", k -> expensiveCompute(k));

// 3. compute：计算新值（可返回 null 删除）
map.compute("a", (k, v) -> v == null ? 1 : v + 1);

// 4. merge：合并（最常用的计数写法）
map.merge("count", 1, Integer::sum);

// 5. replace：存在才替换
map.replace("a", 1, 2);

// 6. remove(key, value)：值匹配才删
map.remove("a", 2);
```

**为什么必须用这些方法**：

```java
// 错误：check-then-act 不是原子的
if (!map.containsKey("a")) {
    map.put("a", 1);   // 两个线程可能都判断为不存在，都 put
}

// 正确：一个原子操作
map.putIfAbsent("a", 1);
```

### 3.2 遍历

```java
// 弱一致性迭代器：遍历时不会抛 ConcurrentModificationException
for (Map.Entry<String, Integer> e : map.entrySet()) {
    // 遍历过程中其他线程的修改可能看到也可能看不到，但不会抛异常
}
```

**注意**：`ConcurrentHashMap` 的迭代器是**弱一致**的——不保证反映某一时刻的完整快照，但保证不抛异常、不重复。

### 3.3 更新时的注意事项

```java
// 错误：在 computeIfAbsent 里修改同一个 map
map.computeIfAbsent("a", k -> {
    map.put("b", 2);   // 可能死锁或抛异常！
    return 1;
});
```

`computeIfAbsent` 的映射函数执行时会持有桶锁，**里面不能修改同一个 map**。

---

## 4. 版本对照

| 特性 | JDK 7 | JDK 8+（JDK 21） |
|---|---|---|
| 数据结构 | Segment[] + HashEntry[] + 链表 | Node[] + 链表 + 红黑树 |
| 锁机制 | 分段锁（ReentrantLock） | CAS + synchronized（锁桶头） |
| 并发度 | 固定（默认 16） | 等于桶数量，动态 |
| 扩容 | 单线程 | 多线程协助 |
| 计数 | `Segment.count` 累加 | `baseCount` + `CounterCell` |
| 红黑树 | 无 | 有（链表长度 ≥ 8 且容量 ≥ 64 时树化） |

---

## 5. 对比与选型

### 5.1 四种线程安全 Map 对比

| | `Hashtable` | `Collections.synchronizedMap` | `ConcurrentHashMap` | `HashMap` |
|---|---|---|---|---|
| 锁粒度 | 整表 | 整表（包装） | 单个桶 | 无锁 |
| 读并发 | 阻塞 | 阻塞 | 无锁 | — |
| 写并发 | 1 | 1 | 桶级并行 | — |
| null key/value | 不允许 | 允许（取决于内部） | 不允许 | 允许 |
| 性能 | 差 | 差 | 好 | 单线程最好 |
| 推荐 | **淘汰** | **淘汰** | **并发首选** | 单线程首选 |

### 5.2 选型结论

| 场景 | 选择 |
|---|---|
| 单线程 / 只读共享 | `HashMap` |
| 多线程读写 | `ConcurrentHashMap` |
| 多线程只读（初始化后不变） | `Map.copyOf()` / `Collections.unmodifiableMap` |
| 需要 LRU + 线程安全 | 自己加锁包装 `LinkedHashMap`，或用 Caffeine |

---

## 6. 常见坑

### 6.1 坑一：把 `ConcurrentHashMap` 当「完全线程安全」用

```java
// 错误：复合操作不是原子的
if (map.size() < 10) {
    map.put(key, value);   // 判断和放入之间可能被其他线程插入
}

// 正确：用原子操作或外部加锁
map.compute(key, (k, v) -> map.size() < 10 ? value : v);
```

`ConcurrentHashMap` 保证**单个操作**原子，**不保证多个操作的组合**原子。

### 6.2 坑二：`size()` 当精确值用

```java
if (map.size() == 0) {
    // 这个判断在并发下可能不准
}
```

需要精确控制用 `AtomicInteger` 或外部锁。

### 6.3 坑三：在 `computeIfAbsent` 里做耗时操作

```java
map.computeIfAbsent(key, k -> {
    return callRemoteApi(k);   // 持锁期间调用远程接口，阻塞整个桶！
});
```

`computeIfAbsent` 执行期间持有桶锁，耗时操作会阻塞该桶的其他写操作。耗时计算应先在外部完成。

### 6.4 坑四：用 `null` 值

```java
map.put("a", null);   // NullPointerException
```

需要「可能为 null」的语义，用 `Optional` 或 `containsKey` + 哨兵值。

### 6.5 坑五：`ConcurrentHashMap` 嵌套 `compute` 死锁

```java
map.compute("a", (k, v) -> map.compute("b", (k2, v2) -> 1));  // 可能死锁
```

嵌套修改同一个 map 的 `compute` 系列方法，可能因锁顺序导致死锁。

---

## 7. 自测

### 概念问

1. JDK 7 和 JDK 8 的 `ConcurrentHashMap` 在锁机制上有什么本质区别？
2. `ConcurrentHashMap` 的 `get` 为什么可以不加锁？

### 对比问

3. `ConcurrentHashMap` 和 `Hashtable` 的性能差异根源是什么？
4. `ConcurrentHashMap` 为什么不允许 null key 和 null value？

### 场景问

5. 「多线程统计每个 URL 被访问的次数」——怎么写最安全高效？
6. 「用 ConcurrentHashMap 做本地缓存，key 不存在时查数据库」——注意什么？

### 参考答案要点

1. JDK 7 用 Segment 分段锁（锁一段）；JDK 8 用 CAS + synchronized 锁单个桶头节点，锁粒度更细，并发度更高。
2. `table` 和 `Node.val` 都是 `volatile`，保证可见性；读操作不需要互斥，不会读到不一致状态。
3. `Hashtable` 整表一把锁，并发度 1；`ConcurrentHashMap` 桶级锁 + 无锁读，并发度高。
4. 并发下 `get` 返回 null 无法区分「key 不存在」和「value 是 null」，`containsKey` 结果又可能已变，为消除歧义直接禁止。
5. `map.merge(url, 1, Integer::sum)`，原子且高效。
6. 用 `computeIfAbsent`，但**不要在映射函数里做耗时 IO**（持桶锁）；应该先查数据库再放入，或用双重检查 + 外部锁控制回源。

---

## 8. 延伸阅读

- 下一章：`LinkedHashMap` 与 LRU
- JDK 源码：`java.util.concurrent.ConcurrentHashMap#putVal`、`#get`、`#helpTransfer`
- 第 5 卷第 10 章：CAS 与原子类（理解 `casTabAt` 的基础）

---

**下一章** → [第 5 章 · `LinkedHashMap` 与 LRU](05-LinkedHashMap与LRU.md)