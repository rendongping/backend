# 第 10 章 · 原子类与 CAS

> **一句话结论**：CAS（Compare-And-Swap）是**无锁编程**的基石，靠 CPU 的 `cmpxchg` 指令实现「比较并交换」的原子性。
> 原子类（`AtomicInteger` 等）就是 CAS 的封装。它比锁快，但有 **ABA 问题**、**自旋开销**、**只能保证单个变量**三个局限。
> **高并发计数用 `LongAdder`，不要用 `AtomicLong`**。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. `volatile` 的语义 | 本卷第 5 章 |
| 2. happens-before | 本卷第 6 章 |
| 3. 为什么 `count++` 不安全 | 本卷第 3 章 |

---

## 1. 它解决什么问题

```java
private volatile int count;
public void inc() { count++; }   // 仍然不安全！
```

需要**原子地**「读-改-写」。三种方案：

| 方案 | 性能 | 阻塞 |
|---|---|---|
| `synchronized` | 中 | 会 |
| `AtomicInteger` | 高 | 不会 |
| `LongAdder`（高并发） | 最高 | 不会 |

```java
private final AtomicInteger count = new AtomicInteger();
public void inc() { count.incrementAndGet(); }   // 线程安全
```

---

## 2. 核心原理

### 2.1 CAS 的三个操作数

```java
// 伪代码
boolean cas(V, expected, newValue) {
    if (V == expected) {     // 比较
        V = newValue;        // 交换
        return true;
    }
    return false;
}
```

**整个「比较 + 交换」是原子的**，由 CPU 指令保证：

- x86：`lock cmpxchg`
- ARM：`ldrex` / `strex`（LL/SC）

**Java 的入口**：`sun.misc.Unsafe.compareAndSwapInt` → JVM → `Atomic::cmpxchg` → CPU 指令。

### 2.2 `AtomicInteger` 的字段

```java
public class AtomicInteger extends Number implements java.io.Serializable {
    private static final Unsafe U = Unsafe.getUnsafe();
    private static final long VALUE = U.objectFieldOffset(
            AtomicInteger.class, "value");

    private volatile int value;   // 关键：volatile

    public final int get() { return value; }

    public final boolean compareAndSet(int expected, int update) {
        return U.compareAndSetInt(this, VALUE, expected, update);
    }

    public final int incrementAndGet() {
        return U.getAndAddInt(this, VALUE, 1) + 1;
    }
}
```

**`incrementAndGet` 的实际实现**（JDK 8+）：

```java
// Unsafe.getAndAddInt
public final int getAndAddInt(Object o, long offset, int delta) {
    int v;
    do {
        v = getIntVolatile(o, offset);    // 读（volatile）
    } while (!compareAndSwapInt(o, offset, v, v + delta));   // CAS 失败就重试
    return v;
}
```

**这就是「自旋 CAS」**：

```
读当前值 v
  ↓
CAS(v, v+1) 成功？
  ├─ 是 → 结束
  └─ 否 → 说明被别人改了，重新读，再试
```

### 2.3 ABA 问题

**问题**：CAS 只比较「值」，不比较「版本」。

```
线程 1：读到 A
线程 2：把 A 改成 B，又改回 A
线程 1：CAS(A, C) 成功 —— 但它以为没人动过！
```

**危害场景**：栈/链表的 CAS 操作。

```java
// 用 CAS 实现无锁栈的 pop
public T pop() {
    Node<T> oldHead;
    Node<T> newHead;
    do {
        oldHead = head;
        if (oldHead == null) return null;
        newHead = oldHead.next;
    } while (!head.compareAndSet(oldHead, newHead));   // ABA 危险
    return oldHead.item;
}

// 线程 1 读到 head = A（A.next = B）
// 线程 2 pop A，再 pop B，再 push A（此时 A.next = null）
// 线程 1 CAS 成功，head = B —— 但 B 已经被 pop 了！
```

**修复：`AtomicStampedReference`**

```java
AtomicStampedReference<Node> head = new AtomicStampedReference<>(null, 0);

int[] stampHolder = new int[1];
Node oldHead = head.get(stampHolder);
int oldStamp = stampHolder[0];
// ...
head.compareAndSet(oldHead, newHead, oldStamp, oldStamp + 1);
```

**`AtomicMarkableReference`**：只关心「是否被改过」（boolean 标记），不关心改了几次。

### 2.4 自旋的代价

```java
// 100 个线程同时 incrementAndGet
// 每次只有 1 个成功，99 个失败重试
// 失败重试又消耗 CPU，加剧竞争
```

**问题**：

1. **CPU 空转**：失败线程一直循环
2. **缓存行争用**：所有线程 CAS 同一个变量，导致缓存行在 CPU 间来回弹（cache line ping-pong）
3. **高竞争下比锁还慢**

**解决**：

- 分散热点（`LongAdder`）
- 退避（`Thread.yield()` / `Thread.onSpinWait()`）
- 限制重试次数

### 2.5 `LongAdder` 的原理（分段累加）

```java
public class LongAdder extends Striped64 {
    // 基值
    transient volatile long base;
    // 分散的 Cell 数组（2 的幂）
    transient volatile Cell[] cells;

    public void add(long x) {
        Cell[] cs;
        long b, v;
        int m;
        Cell c;
        if ((cs = cells) != null || !casBase(b = base, b + x)) {
            // base CAS 失败 → 用 Cell
            int index = getProbe();              // 线程的哈希
            boolean uncontended = true;
            if (cs == null || (m = cs.length - 1) < 0 ||
                (c = cs[index & m]) == null ||
                !(uncontended = c.cas(v = c.value, v + x)))
                longAccumulate(x, null, uncontended);
        }
    }

    public long sum() {
        long sum = base;
        Cell[] cs = cells;
        if (cs != null) {
            for (Cell c : cs) {
                if (c != null) sum += c.value;
            }
        }
        return sum;
    }
}
```

**核心思想**：

```
AtomicLong:  所有线程 CAS 同一个 value → 争用严重

LongAdder:   base  +  Cell[0]  Cell[1]  Cell[2]  ...  Cell[n]
              ↑
              每个线程按 hash 分散到不同的 Cell
              最后 sum() 时全部加起来
```

**性能对比**（16 线程累加 1000 万次）：

| 实现 | 耗时 |
|---|---|
| `AtomicLong` | ~1500 ms |
| `LongAdder` | ~100 ms |

**`LongAdder` 的代价**：

- `sum()` **不是原子的**（遍历时其他线程可能正在改）
- **内存占用更大**（每个 Cell 一个缓存行填充）
- **不适合需要精确读的场景**（如序列号生成）

**`Cell` 的缓存行填充**：

```java
@jdk.internal.vm.annotation.Contended   // JDK 9+
static final class Cell {
    volatile long value;
}
```

`@Contended` 让每个 `Cell` 独占一个缓存行（64 字节），避免伪共享。

### 2.6 原子类的家族

| 类 | 作用 |
|---|---|
| `AtomicInteger` / `AtomicLong` | 整型 |
| `AtomicBoolean` | 布尔 |
| `AtomicReference<V>` | 对象引用 |
| `AtomicIntegerArray` / `AtomicLongArray` / `AtomicReferenceArray` | 数组元素 |
| `AtomicIntegerFieldUpdater` / `AtomicLongFieldUpdater` / `AtomicReferenceFieldUpdater` | 某个类的字段 |
| `AtomicStampedReference` | 带版本号（解决 ABA） |
| `AtomicMarkableReference` | 带布尔标记 |
| `LongAdder` / `LongAccumulator` | 高并发累加 |
| `DoubleAdder` / `DoubleAccumulator` | 浮点累加 |

### 2.7 `AtomicReferenceFieldUpdater` 的用途

**场景**：不能改类定义（第三方类），但想对它的某个 `volatile` 字段做 CAS。

```java
public class Node {
    volatile Node next;   // 必须 volatile
}

private static final AtomicReferenceFieldUpdater<Node, Node> NEXT_UPDATER =
        AtomicReferenceFieldUpdater.newUpdater(Node.class, Node.class, "next");

NEXT_UPDATER.compareAndSet(node, expected, newNext);
```

**要求**：

1. 字段必须 `volatile`
2. 字段不能是 `private`（除非调用方有权限）
3. 字段类型必须匹配

**典型用途**：`ConcurrentLinkedQueue` 内部就用这个。

### 2.8 `LongAccumulator`：自定义累加

```java
// 求最大值
LongAccumulator max = new LongAccumulator(Math::max, Long.MIN_VALUE);
max.accumulate(5);
max.accumulate(3);
max.accumulate(9);
long result = max.get();   // 9

// 求和（等价 LongAdder）
LongAccumulator sum = new LongAccumulator(Long::sum, 0L);
```

### 2.9 `VarHandle`（JDK 9+）

`Unsafe` 是内部 API，JDK 9 起用 `VarHandle` 替代：

```java
private static final VarHandle VALUE;
private volatile int value;

static {
    try {
        VALUE = MethodHandles.lookup().findVarHandle(
                MyClass.class, "value", int.class);
    } catch (ReflectiveOperationException e) {
        throw new ExceptionInInitializerError(e);
    }
}

public boolean cas(int expected, int update) {
    return VALUE.compareAndSet(this, expected, update);
}
```

**`VarHandle` 的访问模式**（比 `Atomic*` 更细粒度）：

| 模式 | 语义 | 开销 |
|---|---|---|
| `getPlain` / `setPlain` | 无任何保证 | 最低 |
| `getOpaque` / `setOpaque` | 保证程序顺序（不重排） | 低 |
| `getAcquire` / `setRelease` | 单向屏障 | 中 |
| `getVolatile` / `setVolatile` | 完整 volatile | 高 |
| `compareAndSet` | CAS | 高 |
| `getAndAdd` | 原子加法 | 高 |

---

## 3. 正确用法

### 3.1 计数器：`AtomicLong` vs `LongAdder`

```java
// 低并发 / 需要精确读：AtomicLong
private final AtomicLong sequence = new AtomicLong();

public long nextId() {
    return sequence.incrementAndGet();   // 返回精确值
}

// 高并发统计：LongAdder
private final LongAdder requestCount = new LongAdder();

public void onRequest() {
    requestCount.increment();
}

public long getCount() {
    return requestCount.sum();   // 最终一致
}
```

**选择原则**：

| 场景 | 选择 |
|---|---|
| 需要「自增并返回」的精确值（ID 生成） | `AtomicLong` |
| 只写多、读少的统计（QPS、计数） | `LongAdder` |
| 并发度低（< 4 线程） | `AtomicLong`（更省内存） |

### 3.2 状态机：`AtomicReference` + 不可变对象

```java
public class OrderState {
    private final String status;
    private final long updateTime;

    public OrderState(String status, long updateTime) {
        this.status = status;
        this.updateTime = updateTime;
    }
}

private final AtomicReference<OrderState> state =
        new AtomicReference<>(new OrderState("CREATED", now()));

public boolean pay() {
    OrderState old = state.get();
    if (!"CREATED".equals(old.status)) {
        return false;
    }
    OrderState next = new OrderState("PAID", now());
    return state.compareAndSet(old, next);   // 原子状态转换
}
```

**优势**：状态和附加信息（时间戳）一起原子更新，不需要锁。

### 3.3 一次性初始化（`AtomicReference` + CAS）

```java
private final AtomicReference<Config> config = new AtomicReference<>();

public Config getConfig() {
    Config c = config.get();
    if (c == null) {
        Config newConfig = loadConfig();   // 可能耗时，可能被多次调用
        if (config.compareAndSet(null, newConfig)) {
            c = newConfig;
        } else {
            c = config.get();              // 别人先设置了，用别人的
        }
    }
    return c;
}
```

**注意**：`loadConfig()` 可能被多次调用（浪费），但保证只有一个结果生效。如果 `loadConfig()` 有副作用，用锁。

### 3.4 用 `AtomicInteger` 做自旋锁

```java
public class SpinLock {
    private final AtomicReference<Thread> owner = new AtomicReference<>();

    public void lock() {
        Thread current = Thread.currentThread();
        while (!owner.compareAndSet(null, current)) {
            Thread.onSpinWait();   // JDK 9+，提示 CPU 正在自旋
        }
    }

    public void unlock() {
        owner.compareAndSet(Thread.currentThread(), null);
    }
}
```

**注意**：这不是可重入的，且高竞争下性能差。**生产环境用 `ReentrantLock`**。

### 3.5 数组元素原子操作

```java
// 错误：volatile int[] 不能保护元素
private volatile int[] counters = new int[10];
counters[0]++;   // 不安全

// 正确
private final AtomicIntegerArray counters = new AtomicIntegerArray(10);
counters.incrementAndGet(0);
```

### 3.6 用 `LongAdder` 做分段统计

```java
public class Metrics {
    private final LongAdder totalRequests = new LongAdder();
    private final LongAdder failedRequests = new LongAdder();
    private final LongAdder totalLatency = new LongAdder();

    public void record(long latencyMs, boolean success) {
        totalRequests.increment();
        totalLatency.add(latencyMs);
        if (!success) failedRequests.increment();
    }

    public double avgLatency() {
        long n = totalRequests.sum();
        return n == 0 ? 0 : (double) totalLatency.sum() / n;
    }
}
```

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| JDK 1.5 | `AtomicInteger` 等基础原子类（基于 `Unsafe`） |
| JDK 5 | `AtomicStampedReference`、`AtomicMarkableReference`、`*FieldUpdater` |
| JDK 8 | `LongAdder`、`LongAccumulator`、`DoubleAdder`（`Striped64`） |
| JDK 8 | `AtomicInteger` 内部改用 `Unsafe.getAndAddInt`（更精简） |
| JDK 9 | `VarHandle` 替代 `Unsafe`；`@Contended` 公开 |
| JDK 9 | `Thread.onSpinWait()` |
| JDK 17+ | `Atomic*` 内部逐步迁移到 `VarHandle` |

---

## 5. 对比与选型

### 5.1 CAS vs 锁

| | CAS | 锁 |
|---|---|---|
| 阻塞 | 不阻塞（自旋） | 阻塞 |
| 低竞争 | 快 | 慢（上下文切换） |
| 高竞争 | 慢（自旋浪费） | 稳定 |
| 死锁 | 不会 | 可能 |
| 适用 | 简单状态更新 | 复杂临界区 |

### 5.2 `AtomicLong` vs `LongAdder`

| | `AtomicLong` | `LongAdder` |
|---|---|---|
| 读 | 精确、原子 | `sum()` 非原子 |
| 写（低并发） | 快 | 略慢（多一层判断） |
| 写（高并发） | 慢（争用） | 快（分散） |
| 内存 | 8 字节 | base + Cell 数组 |
| 适用 | ID 生成、精确计数 | QPS、统计 |

### 5.3 原子类选型

```
要原子操作？
  ├─ 单个 int/long/boolean/引用
  │    ├─ 低并发 → AtomicInteger / AtomicLong
  │    └─ 高并发计数 → LongAdder
  ├─ 数组元素 → AtomicIntegerArray
  ├─ 第三方类的字段 → Atomic*FieldUpdater
  ├─ 需要防 ABA → AtomicStampedReference
  └─ 多个变量要一起原子 → AtomicReference<不可变对象>
```

### 5.4 `AtomicReference<不可变对象>` vs 锁

| | `AtomicReference` + 不可变对象 | 锁 |
|---|---|---|
| 并发度 | 高（无锁） | 低 |
| 一致性 | 单次 CAS 原子 | 整个临界区原子 |
| 适用 | 状态机、配置替换 | 复杂多步操作 |

---

## 6. 常见坑

### 6.1 坑一：`AtomicInteger` 用在 `if` 里做复合判断

```java
// 错误：check-then-act 不是原子的
if (counter.get() < 100) {
    counter.incrementAndGet();   // 可能超过 100
}

// 正确：用 CAS 循环
int old;
do {
    old = counter.get();
    if (old >= 100) return false;
} while (!counter.compareAndSet(old, old + 1));
```

或者直接用 `getAndUpdate`：

```java
counter.getAndUpdate(v -> v < 100 ? v + 1 : v);
```

### 6.2 坑二：忘记 ABA

用 `AtomicStampedReference`。**但注意**：大多数业务场景（计数器、状态标志）不需要防 ABA，只有**链表/栈/队列**等指针操作才需要。

### 6.3 坑三：高竞争下用 `AtomicLong`

```java
// 100 个线程同时 incrementAndGet → 大量 CAS 失败重试
private final AtomicLong counter = new AtomicLong();
```

**换 `LongAdder`**。

### 6.4 坑四：`LongAdder.sum()` 当作精确值

```java
long before = adder.sum();
doWork();
long after = adder.sum();
long delta = after - before;   // 不准确！期间可能有其他线程在加
```

### 6.5 坑五：`AtomicReference` 里放可变对象

```java
// 错误：CAS 只比较引用，对象内容被改了也发现不了
AtomicReference<List<String>> ref = new AtomicReference<>(new ArrayList<>());
ref.get().add("x");   // 不是原子操作

// 正确：用不可变对象
AtomicReference<List<String>> ref = new AtomicReference<>(List.of());
ref.updateAndGet(list -> {
    List<String> copy = new ArrayList<>(list);
    copy.add("x");
    return List.copyOf(copy);
});
```

### 6.6 坑六：`*FieldUpdater` 的字段不是 `volatile`

```java
public class Node {
    Node next;   // 少了 volatile → newUpdater 抛 IllegalArgumentException
}
```

### 6.7 坑七：`AtomicReference` 的 `compareAndSet` 用 `equals` 比较

**CAS 用 `==` 比较引用，不是 `equals`**！

```java
AtomicReference<String> ref = new AtomicReference<>("abc");
ref.compareAndSet("abc", "def");   // 可能失败！因为 "abc" 可能是不同对象
```

**修复**：用同一个引用，或用 `AtomicReference` 存单例/不可变对象。

### 6.8 坑八：把 `AtomicInteger` 当 `int` 用

```java
AtomicInteger a = new AtomicInteger(1);
a = null;   // 引用被置空，其他线程 NPE
```

`AtomicInteger` 本身是**可变对象**，不要重新赋值引用。用 `final`。

### 6.9 坑九：以为原子类能替代锁

```java
// 错误：两个变量需要一起原子更新
AtomicInteger x = new AtomicInteger();
AtomicInteger y = new AtomicInteger();

x.set(1);
y.set(2);   // 其他线程可能看到 x=1, y=0
```

**修复**：用 `AtomicReference<Point>` 存不可变对象，或加锁。

### 6.10 坑十：自旋没有退避

```java
// 错误：100 个线程疯狂自旋，CPU 100%
while (!cas(...)) { }

// 正确：加退避
while (!cas(...)) {
    Thread.onSpinWait();   // JDK 9+
}
```

---

## 7. 自测

### 概念问

1. CAS 的三个操作数是什么？它靠什么保证原子性？
2. 什么是 ABA 问题？怎么解决？

### 对比问

3. `AtomicLong` 和 `LongAdder` 有什么区别？各自适合什么场景？
4. CAS 和锁分别适合什么场景？

### 场景问

5. 「100 个线程同时统计 QPS」——用什么？为什么？
6. 「用 `AtomicInteger` 实现「最多 100 个通过」的限流」——写出代码。

### 参考答案要点

1. `V`（内存位置）、`expected`（期望值）、`newValue`（新值）；靠 CPU 的 `lock cmpxchg` 指令保证。
2. 线程 1 读到 A，线程 2 把 A 改成 B 再改回 A，线程 1 CAS 成功但实际数据已变；用 `AtomicStampedReference`（加版本号）解决。
3. `AtomicLong` 所有线程 CAS 同一个变量，高并发争用严重；`LongAdder` 用 base + Cell 数组分散热点，高并发快但 `sum()` 非原子。ID 生成用 `AtomicLong`，QPS 统计用 `LongAdder`。
4. CAS 适合简单状态更新（低竞争快、无死锁）；锁适合复杂临界区（高竞争稳定）。
5. `LongAdder`，因为高并发下 `AtomicLong` 的 CAS 争用严重。
6. CAS 循环：读旧值，若 `>= 100` 返回失败，否则 `compareAndSet(old, old+1)`；或用 `getAndUpdate`。

---

## 8. 延伸阅读

- 上一章：并发工具类
- 下一章：`ThreadLocal`
- 第 5 章：`volatile`（CAS 的基础）
- `java.util.concurrent.atomic` 包源码
- `Striped64`（`LongAdder` 的父类）

---

**下一章** → [第 11 章 · ThreadLocal](11-ThreadLocal.md)