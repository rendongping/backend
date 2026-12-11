# 第 4 章 · synchronized 与锁升级

> **一句话结论**：`synchronized` 是 JVM 内置的**可重入、非公平**锁，同时保证原子性、可见性、有序性。
> 它的实现靠**对象头 Mark Word** 记录锁状态，JDK 6 引入**锁升级**（无锁 → 偏向锁 → 轻量级锁 → 重量级锁）来降低开销。
> **最重要的实践结论**：锁的对象必须是**所有线程共享的同一个 final 对象**，且**锁的范围要尽量小**。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 原子性/可见性/有序性 | 本卷第 3 章 |
| 2. 对象内存布局（对象头） | 第 6 卷 JVM 分册（先看本章 2.1 的简化版） |
| 3. 线程状态 `BLOCKED` | 本卷第 2 章 |

---

## 1. 它解决什么问题

```java
public class Counter {
    private int count = 0;
    public void increment() { count++; }
}
```

`count++` 有原子性、可见性、有序性三个问题。`synchronized` **一次解决三个**：

```java
public class Counter {
    private int count = 0;
    public synchronized void increment() { count++; }
}
```

**代价**：同一时刻只有一个线程能进入，其他线程阻塞。所以 `synchronized` 的核心权衡是：**正确性 vs 并发度**。

---

## 2. 核心原理

### 2.1 对象的内存布局

```
┌─────────────────────────────────────┐
│            对象头（Header）           │
│  ┌───────────────────────────────┐  │
│  │ Mark Word（8 字节，64 位 JVM）  │  │  ← 锁信息存这里
│  ├───────────────────────────────┤  │
│  │ Klass Pointer（4/8 字节）      │  │  ← 指向类元数据
│  └───────────────────────────────┘  │
├─────────────────────────────────────┤
│          实例数据（Instance Data）    │  ← 成员变量
├─────────────────────────────────────┤
│          对齐填充（Padding）          │
└─────────────────────────────────────┘
```

**Mark Word 的 64 位在不同锁状态下的含义**：

| 锁状态 | Mark Word 内容（简化） | 标志位 |
|---|---|---|
| **无锁** | hashCode(31) + 分代年龄(4) + 0 + 01 | `01` |
| **偏向锁** | 线程ID(54) + epoch(2) + 分代年龄(4) + 1 + 01 | `01` |
| **轻量级锁** | 指向栈中 Lock Record 的指针(62) + 00 | `00` |
| **重量级锁** | 指向 Monitor 对象的指针(62) + 10 | `10` |
| **GC 标记** | 空 + 11 | `11` |

**关键**：Mark Word 只有 64 位，不同状态下复用同一块空间——**这就是为什么「锁升级后不能降级」**（降级需要恢复之前的信息，成本太高）。

### 2.2 `synchronized` 的三种用法

```java
// 1. 修饰实例方法 → 锁的是 this
public synchronized void m1() { }

// 2. 修饰静态方法 → 锁的是 Class 对象
public static synchronized void m2() { }

// 3. 修饰代码块 → 锁的是指定对象
public void m3() {
    synchronized (lock) { }
}
```

**等价写法**：

```java
public synchronized void m1() { }
// 等价于
public void m1() {
    synchronized (this) { }
}
```

```java
public static synchronized void m2() { }
// 等价于
public static void m2() {
    synchronized (Counter.class) { }
}
```

### 2.3 Monitor（管程）原理

`synchronized` 的底层是 **Monitor**（`ObjectMonitor`，C++ 实现）：

```cpp
// HotSpot 源码 ObjectMonitor 简化结构
class ObjectMonitor {
    void*     _owner;      // 持有锁的线程
    int       _count;      // 重入次数
    ObjectWaiter* _cxq;    // 竞争队列（Contention Queue）
    ObjectWaiter* _EntryList;  // 入口列表
    ObjectWaiter* _WaitSet;    // 等待集合（wait 的线程）
};
```

**加锁流程**：

```
线程执行 monitorenter
        ↓
_owner == null ?
  ├── 是 → _owner = 当前线程，_count = 1，成功
  └── 否 → _owner == 当前线程 ?
            ├── 是 → _count++（重入）
            └── 否 → 进入 _EntryList，阻塞（BLOCKED）

线程执行 monitorexit
        ↓
_count-- > 0 ?
  ├── 是 → 仍持有锁
  └── 否 → _owner = null，唤醒 _EntryList 中的线程
```

**字节码**：

```java
synchronized (lock) {
    doSomething();
}

// 编译后
monitorenter
  ... doSomething() ...
monitorexit        ← 正常路径
```

**编译器会自动加 `try-finally`** 保证异常时也能 `monitorexit`：

```java
// 实际等价于
monitorenter
try {
    doSomething();
} finally {
    monitorexit;
}
```

> 这就是为什么 `synchronized` **不会因为异常而死锁**——`monitorexit` 一定执行。

### 2.4 锁升级过程（核心）

```
    无锁
     │  第一次进入同步块
     ↓
   偏向锁（只有一个线程反复进入）
     │  第二个线程来竞争
     ↓
  轻量级锁（交替执行，竞争不激烈）
     │  竞争加剧 / 自旋失败
     ↓
  重量级锁（真正的互斥，线程阻塞）
```

**注意**：**锁只能升级，不能降级**（除了 GC 的 STW 时可能重置偏向锁）。

#### 阶段一：偏向锁（Biased Locking）

**动机**：大多数情况下，锁**总是由同一个线程多次获得**，没有竞争。

**做法**：第一次加锁时，把**线程 ID 写入 Mark Word**。之后同一线程进入，只需比较线程 ID：

```java
if (markWord.threadId == currentThread.id) {
    // 直接进入，无任何 CAS 操作
}
```

**成本**：一次 CAS（第一次）+ 每次比较（几乎零成本）。

**撤销**：另一个线程来竞争时，需要**撤销偏向锁**（STW 操作，需在安全点）。

**JDK 15 起默认禁用**（`-XX:-UseBiasedLocking`），因为：

- 撤销成本高（STW）
- 现代应用（如使用了大量 `synchronized` 的框架）偏向锁命中率低
- 与虚拟线程不兼容

#### 阶段二：轻量级锁（Lightweight Locking）

**动机**：多个线程**交替**执行同步块（不是同时竞争），用 CAS 就能解决，不需要真的阻塞。

**做法**：

1. 在当前线程栈帧里创建 **Lock Record**（锁记录）
2. 把 Mark Word **复制**到 Lock Record 的 `Displaced Mark Word`
3. 用 **CAS** 把 Mark Word 替换为**指向 Lock Record 的指针**
4. CAS 成功 → 获得锁；失败 → 自旋重试

```
加锁前：
  对象 Mark Word: [hashCode | age | 0 | 01]

加锁后：
  对象 Mark Word: [指向 Lock Record 的指针 | 00]
  线程栈 Lock Record:
    - Displaced Mark Word: [hashCode | age | 0 | 01]
    - Owner: 线程指针
```

**解锁**：用 CAS 把 `Displaced Mark Word` 写回对象头。

**自旋**：CAS 失败时，线程**不立即阻塞**，而是循环重试若干次（`-XX:PreBlockSpin`，默认自适应）。

**为什么自旋有效**：线程阻塞/唤醒涉及**用户态→内核态切换**（约几微秒），如果锁很快释放，自旋更划算。

**自适应自旋**：JVM 根据**上次自旋的成功率**动态调整次数。成功率高就多转，失败多就少转。

#### 阶段三：重量级锁（Heavyweight Locking）

**动机**：竞争激烈，自旋白费 CPU，不如直接阻塞。

**做法**：Mark Word 指向 `ObjectMonitor`，线程进入 `_EntryList` 阻塞（`BLOCKED` 状态），由操作系统调度。

**成本**：用户态↔内核态切换，约 1~10 微秒。

#### 升级触发条件总结

| 从 | 到 | 触发条件 |
|---|---|---|
| 无锁 | 偏向锁 | 第一次进入同步块 |
| 偏向锁 | 轻量级锁 | 有其他线程尝试获取锁 |
| 轻量级锁 | 重量级锁 | CAS 自旋失败（竞争激烈） |

### 2.5 锁消除（Lock Elimination）

**JIT 编译器**发现某个锁**不可能被其他线程访问**时，直接消除。

```java
public String concat(String a, String b) {
    StringBuffer sb = new StringBuffer();   // StringBuffer 的方法都是 synchronized
    sb.append(a);
    sb.append(b);
    return sb.toString();
}
// sb 是局部变量，不可能逃逸，JIT 会消除所有 synchronized
```

**依赖逃逸分析**（Escape Analysis）。开启：`-XX:+DoEscapeAnalysis`（默认开）。

### 2.6 锁粗化（Lock Coarsening）

**JIT 编译器**发现一系列连续的加锁/解锁操作，会合并成一次大锁。

```java
for (int i = 0; i < 1000; i++) {
    synchronized (lock) {   // 1000 次加锁解锁
        count++;
    }
}

// JIT 优化为
synchronized (lock) {       // 1 次
    for (int i = 0; i < 1000; i++) {
        count++;
    }
}
```

**注意**：这是 JIT 的自动优化，**不要依赖它**——手写代码时还是应该把锁的范围写对。

### 2.7 可重入性

```java
public synchronized void a() {
    b();   // 调用另一个 synchronized 方法
}
public synchronized void b() { }
```

**同一线程可以重复获取同一把锁**，靠 `ObjectMonitor._count` 计数。

**为什么需要可重入**：否则递归调用、方法间调用会自己把自己锁死。

**重入次数上限**：`_count` 是 int，理论上有上限（实际不可能达到）。

### 2.8 公平性

`synchronized` 是**非公平**的：新来的线程可能**插队**抢到锁，`_EntryList` 里等待的线程继续等。

**为什么非公平**：公平锁要维护队列顺序，吞吐量低。非公平锁允许插队，减少线程唤醒开销（刚释放锁的线程可能马上又拿到）。

**结果**：可能出现**线程饥饿**（某个线程一直抢不到）。

### 2.9 `synchronized` 与 `volatile` 的语义

`synchronized` 除了互斥，还有**内存语义**：

```
线程 A                   线程 B
─────────────────────────────────
synchronized(lock) {            ← 获得锁：清空工作内存，从主内存读
    x = 42;                     ← 写操作
}                               ← 释放锁：把工作内存刷回主内存

                          synchronized(lock) {   ← 获得锁：从主内存读，能看到 x=42
                              read(x);
                          }
```

**这等价于 volatile 的读写屏障**，所以 `synchronized` 同时保证可见性和有序性。

---

## 3. 正确用法

### 3.1 锁对象的选择

```java
// ✅ 推荐：private final 专用锁对象
private final Object lock = new Object();
public void m() {
    synchronized (lock) { ... }
}

// ⚠️ 可以但不好：锁 this（外部代码可能也锁这个对象）
public synchronized void m() { ... }

// ⚠️ 静态方法锁 Class
public static synchronized void m() { ... }

// ❌ 禁止：锁 String 常量（常量池复用，可能被别人锁）
synchronized ("lock") { ... }

// ❌ 禁止：锁基本类型包装类（缓存复用）
synchronized (Integer.valueOf(1)) { ... }

// ❌ 禁止：锁可变对象
private Object lock = new Object();
public void setLock(Object l) { lock = l; }   // 锁变了！
```

### 3.2 缩小锁的范围

```java
// 差：锁住了整个方法（包括不需要同步的部分）
public synchronized void process(Order order) {
    validate(order);          // 不需要同步
    order.setStatus(PAID);    // 不需要同步
    updateDb(order);          // 需要同步（假设）
    sendNotification(order);  // 不需要同步（慢 IO）
}

// 好：只锁必要部分
public void process(Order order) {
    validate(order);
    order.setStatus(PAID);
    synchronized (lock) {
        updateDb(order);
    }
    sendNotification(order);
}
```

### 3.3 避免在锁内做耗时操作

```java
// 严重错误：锁内做 IO
public synchronized void handle() {
    String data = httpClient.get(url);   // 可能耗时几百毫秒
    process(data);
}

// 正确：锁外做 IO
public void handle() {
    String data = httpClient.get(url);
    synchronized (lock) {
        process(data);
    }
}
```

### 3.4 避免锁嵌套（死锁）

```java
// 危险：两个方法加锁顺序相反
public void transferAtoB(Account a, Account b, int amount) {
    synchronized (a) {
        synchronized (b) { ... }
    }
}

public void transferBtoA(Account b, Account a, int amount) {
    synchronized (b) {
        synchronized (a) { ... }   // 死锁！
    }
}

// 修复：统一加锁顺序（按 id 排序）
public void transfer(Account from, Account to, int amount) {
    Account first = from.getId() < to.getId() ? from : to;
    Account second = from.getId() < to.getId() ? to : from;
    synchronized (first) {
        synchronized (second) { ... }
    }
}
```

### 3.5 用 `synchronized` 实现等待/通知

```java
public class BlockingQueue<T> {
    private final Queue<T> queue = new LinkedList<>();
    private final int capacity;

    public BlockingQueue(int capacity) { this.capacity = capacity; }

    public synchronized void put(T item) throws InterruptedException {
        while (queue.size() == capacity) {
            wait();
        }
        queue.offer(item);
        notifyAll();
    }

    public synchronized T take() throws InterruptedException {
        while (queue.isEmpty()) {
            wait();
        }
        T item = queue.poll();
        notifyAll();
        return item;
    }
}
```

### 3.6 读多写少：用 `ReentrantReadWriteLock` 替代

```java
// synchronized 读写互斥，读读也互斥 —— 浪费
private final ReadWriteLock rwLock = new ReentrantReadWriteLock();
private final Lock readLock = rwLock.readLock();
private final Lock writeLock = rwLock.writeLock();

public Value get(String key) {
    readLock.lock();
    try { return cache.get(key); }
    finally { readLock.unlock(); }
}

public void put(String key, Value v) {
    writeLock.lock();
    try { cache.put(key, v); }
    finally { writeLock.unlock(); }
}
```

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| JDK 1.0 | `synchronized` 只有重量级锁 |
| JDK 1.6 | 引入偏向锁、轻量级锁、自适应自旋、锁消除、锁粗化（"锁优化"） |
| JDK 9 | 默认开启 `-XX:+UseBiasedLocking` |
| JDK 15 | **默认禁用偏向锁**（JEP 374） |
| JDK 21 | 虚拟线程中 `synchronized` 阻塞会 **pin** 载体线程 |

**JDK 15+ 的锁升级**：无锁 → 轻量级锁 → 重量级锁（跳过偏向锁）。

---

## 5. 对比与选型

### 5.1 四种锁状态对比

| | 无锁 | 偏向锁 | 轻量级锁 | 重量级锁 |
|---|---|---|---|---|
| 适用 | 无竞争 | 同一线程反复进入 | 交替执行 | 激烈竞争 |
| 开销 | 0 | 一次 CAS | 每次 CAS | 阻塞/唤醒 |
| Mark Word | hashCode | 线程 ID | Lock Record 指针 | Monitor 指针 |
| 线程状态 | RUNNABLE | RUNNABLE | RUNNABLE（自旋） | BLOCKED |

### 5.2 `synchronized` vs `ReentrantLock`

| | `synchronized` | `ReentrantLock` |
|---|---|---|
| 实现 | JVM（Monitor） | JDK（AQS） |
| 释放 | 自动（异常也释放） | 必须 `finally` 手动释放 |
| 可中断 | ❌ | ✅ `lockInterruptibly()` |
| 超时 | ❌ | ✅ `tryLock(timeout)` |
| 公平锁 | ❌ | ✅ |
| 条件变量 | 1 个（`wait`/`notify`） | 多个（`Condition`） |
| 性能 | JDK 6+ 优化后接近 | 略优（高竞争下） |
| 推荐 | **优先用** | 需要高级功能时用 |

**选择原则**：**能用 `synchronized` 就用 `synchronized`**，需要超时/可中断/公平/多条件时才用 `ReentrantLock`。

### 5.3 锁粒度对比

| 方案 | 并发度 | 复杂度 |
|---|---|---|
| 锁整个对象 | 低 | 低 |
| 锁部分代码 | 中 | 中 |
| 分段锁（`ConcurrentHashMap`） | 高 | 高 |
| 无锁（CAS） | 最高 | 最高 |

---

## 6. 常见坑

### 6.1 坑一：锁的对象不是同一个

```java
// 错误：每次 new 一个锁
public void m() {
    Object lock = new Object();
    synchronized (lock) { ... }   // 完全无效
}

// 错误：不同实例锁不同的 this
Counter c1 = new Counter();
Counter c2 = new Counter();
// c1.m() 和 c2.m() 可以同时执行

// 正确：锁同一个共享对象
private static final Object LOCK = new Object();
```

### 6.2 坑二：锁 `String` 常量

```java
// 危险：字符串常量池复用，其他代码也可能锁 "LOCK"
synchronized ("LOCK") { ... }

// 危险：intern() 后是同一个对象
synchronized (key.intern()) { ... }
```

### 6.3 坑三：锁包装类

```java
// 危险：Integer.valueOf(1) 会返回缓存对象（-128~127）
synchronized (Integer.valueOf(1)) { ... }
```

### 6.4 坑四：锁可变对象

```java
private Object lock = new Object();
public void setLock(Object l) { this.lock = l; }   // 锁被换掉了
```

用 `final`。

### 6.5 坑五：`synchronized` 方法里调用外部方法

```java
public synchronized void process() {
    callback.onComplete();   // 回调里可能又调回本类，或长时间阻塞
}
```

**风险**：死锁、锁持有时间过长。**原则**：不要在锁内调用外部代码（"开放调用"原则）。

### 6.6 坑六：以为 `synchronized` 能防止所有并发问题

```java
private final List<Item> list = new ArrayList<>();

public synchronized void add(Item i) { list.add(i); }

public List<Item> getAll() {
    return list;   // 返回内部引用，外部可以随意修改！
}
```

**修复**：返回副本 `new ArrayList<>(list)` 或不可变视图。

### 6.7 坑七：`synchronized` 修饰 `static` 方法锁的是 Class

```java
public static synchronized void m1() { }
public synchronized void m2() { }
// m1 锁 Counter.class，m2 锁 this，两者不互斥！
```

### 6.8 坑八：偏向锁导致的 STW

JDK 15 之前，大量使用偏向锁的应用在启动/GC 时可能因为**批量撤销偏向锁**而 STW。

### 6.9 坑九：虚拟线程里用 `synchronized` 阻塞

```java
// JDK 21：synchronized 块内阻塞会 pin 载体线程
synchronized (lock) {
    Thread.sleep(1000);   // 钉住载体线程，虚拟线程优势丧失
}

// 修复：用 ReentrantLock
lock.lock();
try { Thread.sleep(1000); } finally { lock.unlock(); }
```

JDK 24 已修复此问题（JEP 491），但 JDK 21 上仍需注意。

### 6.10 坑十：以为锁升级会降级

**锁只升级不降级**（除 GC 时重置偏向锁）。所以一旦升级到重量级锁，后续一直是重量级锁——**高并发场景下不要指望「热点过去后自动变快」**。

---

## 7. 自测

### 概念问

1. `synchronized` 修饰实例方法、静态方法、代码块，锁的对象分别是什么？
2. 锁升级的四个阶段是什么？各阶段的 Mark Word 存什么？

### 对比问

3. 偏向锁、轻量级锁、重量级锁分别适合什么场景？
4. `synchronized` 和 `ReentrantLock` 有什么区别？什么时候用哪个？

### 场景问

5. 「两个账户互相转账，怎么避免死锁？」——写出代码。
6. 「一个方法里既有 DB 操作又有 HTTP 调用，都要同步，怎么写？」——说明原则。

### 参考答案要点

1. 实例方法锁 `this`；静态方法锁 `Class` 对象；代码块锁括号里的对象。
2. 无锁（hashCode）→ 偏向锁（线程 ID）→ 轻量级锁（Lock Record 指针）→ 重量级锁（Monitor 指针）。
3. 偏向锁：同一线程反复进入；轻量级锁：多线程交替执行、竞争短；重量级锁：激烈竞争。
4. `synchronized` 自动释放、不可中断、非公平、单条件；`ReentrantLock` 手动释放、可中断、可超时、可公平、多条件。优先 `synchronized`，需要高级功能用 `ReentrantLock`。
5. 按账户 id 排序后依次加锁，保证所有线程加锁顺序一致。
6. 锁外做 IO（DB、HTTP），锁内只做内存操作；把锁范围缩到最小。

---

## 8. 延伸阅读

- 下一章：`volatile`
- 第 6 章：JMM 与 happens-before
- 第 7 章：`ReentrantLock` 与 AQS
- 《深入理解 Java 虚拟机》第 13 章：线程安全与锁优化
- JEP 374：Deprecate and Disable Biased Locking

---

**下一章** → [第 5 章 · volatile](05-volatile.md)