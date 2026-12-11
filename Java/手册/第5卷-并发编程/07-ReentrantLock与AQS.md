# 第 7 章 · ReentrantLock 与 AQS

> **一句话结论**：`ReentrantLock` 是基于 **AQS（AbstractQueuedSynchronizer）** 实现的可重入锁。
> AQS 的核心只有两个东西：**`volatile int state`（同步状态）** + **CLH 双向队列（等待线程）**。
> 理解 AQS 的「CAS 抢 state → 失败入队 → 自旋 → `LockSupport.park` 挂起 → 前驱唤醒」流程，
> 就能理解 `Semaphore`、`CountDownLatch`、`ReentrantReadWriteLock` 等所有 JUC 工具。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. `volatile` 与 CAS 基本概念 | 本卷第 5 章 |
| 2. `synchronized` 与锁升级 | 本卷第 4 章 |
| 3. happens-before 的锁规则 | 本卷第 6 章 |
| 4. `LockSupport` 是什么 | 本章 2.3 会讲 |

---

## 1. 它解决什么问题

`synchronized` 有四个限制：

1. **不能中断**：等锁的线程无法被中断
2. **不能超时**：只能一直等
3. **非公平**：无法保证 FIFO
4. **单条件**：只有一个等待队列，无法按条件分类唤醒

`ReentrantLock` 全部解决，代价是**必须手动 `unlock()`**。

```java
ReentrantLock lock = new ReentrantLock();

lock.lock();
try {
    // 临界区
} finally {
    lock.unlock();   // 必须在 finally 里！
}
```

---

## 2. 核心原理

### 2.1 AQS 的整体结构

```java
public abstract class AbstractQueuedSynchronizer {
    private volatile int state;              // 同步状态（核心！）
    private transient volatile Node head;    // 队列头（哨兵节点）
    private transient volatile Node tail;    // 队列尾

    static final class Node {
        volatile int waitStatus;   // 节点状态
        volatile Node prev;
        volatile Node next;
        volatile Thread thread;    // 等待的线程
        Node nextWaiter;           // 条件队列的链接
    }
}
```

**两个核心**：

| 组件 | 作用 |
|---|---|
| `volatile int state` | 表示「锁被持有几次」/「剩余许可数」/「倒计数」 |
| CLH 双向队列 | 存放等待的线程，FIFO |

**`state` 在不同工具中的含义**：

| 工具 | `state` 含义 |
|---|---|
| `ReentrantLock` | 0 = 未锁，>0 = 重入次数 |
| `Semaphore` | 剩余许可数 |
| `CountDownLatch` | 剩余计数 |
| `ReentrantReadWriteLock` | 高 16 位 = 读锁数，低 16 位 = 写锁重入数 |

**模板方法模式**：AQS 定义骨架，子类实现 `tryAcquire`/`tryRelease`/`tryAcquireShared`/`tryReleaseShared`/`isHeldExclusively`。

### 2.2 加锁流程（`ReentrantLock.lock()`）

```java
// ReentrantLock.NonfairSync
final void lock() {
    if (compareAndSetState(0, 1))     // ① CAS 抢锁
        setExclusiveOwnerThread(Thread.currentThread());
    else
        acquire(1);                    // ② 抢不到，走 AQS
}

// AQS.acquire
public final void acquire(int arg) {
    if (!tryAcquire(arg) &&                              // ③ 再试一次
        acquireQueued(addWaiter(Node.EXCLUSIVE), arg))   // ④ 入队并等待
        selfInterrupt();
}
```

**完整流程图**：

```
lock()
  │
  ├─ CAS(state: 0 → 1) 成功？
  │    ├─ 是 → 设置 owner = 当前线程，返回（拿到锁）
  │    └─ 否 ↓
  │
  ├─ tryAcquire(1)  ← NonfairSync 的实现
  │    │
  │    ├─ state == 0 ?
  │    │    ├─ 是 → CAS(0 → 1) 成功？
  │    │    │         ├─ 是 → 设置 owner，返回 true
  │    │    │         └─ 否 → 返回 false
  │    │    └─ 否 ↓
  │    │
  │    ├─ 当前线程 == owner（重入）？
  │    │    ├─ 是 → state += 1，返回 true
  │    │    └─ 否 → 返回 false
  │    │
  │    └─ 返回 false
  │
  └─ acquireQueued(addWaiter(EXCLUSIVE), 1)
       │
       ├─ addWaiter：创建 Node，CAS 加入队尾
       │
       └─ acquireQueued：循环
            │
            ├─ 前驱是 head 且 tryAcquire 成功？
            │    ├─ 是 → 设为 head，返回 false（拿到锁）
            │    └─ 否 ↓
            │
            ├─ shouldParkAfterFailedAcquire(前驱)
            │    │  前驱 waitStatus == SIGNAL(-1)？
            │    ├─ 是 → 返回 true（可以挂起）
            │    └─ 否 → CAS 把前驱设为 SIGNAL，返回 false（再自旋一次）
            │
            └─ parkAndCheckInterrupt()  ← LockSupport.park() 挂起
                 被唤醒后检查中断标志
```

**关键点**：

1. **非公平锁在 `lock()` 时先 CAS 抢一次**，抢不到才入队——这就是「插队」
2. **入队后不是立即 `park`**，而是先自旋一次，把前驱的 `waitStatus` 设为 `SIGNAL`（表示「我挂起后需要你唤醒我」）
3. **只有前驱是 head 时才尝试抢锁**——保证 FIFO
4. **`park` 的线程是 `WAITING` 状态**（不是 `BLOCKED`）

### 2.3 `LockSupport.park` / `unpark`

```java
LockSupport.park();              // 挂起当前线程（WAITING）
LockSupport.unpark(thread);      // 唤醒指定线程
LockSupport.parkNanos(nanos);
LockSupport.parkUntil(deadline);
```

**与 `wait`/`notify` 的区别**：

| | `Object.wait/notify` | `LockSupport.park/unpark` |
|---|---|---|
| 是否需要 `synchronized` | 必须 | 不需要 |
| 是否需要先等后唤 | 必须（否则丢失通知） | **不需要**（有许可机制） |
| 唤醒指定线程 | ❌（`notify` 随机） | ✅（`unpark(t)` 精确） |
| 虚假唤醒 | 会 | 会（需循环检查） |

**许可机制**：每个线程有一个「许可」标志（最多 1 个）。

- `unpark(t)`：设置许可为 1（如果已经是 1，不变）
- `park()`：许可为 1 则消费并立即返回；为 0 则阻塞

**所以 `unpark` 可以先于 `park` 调用**——这是 `wait/notify` 做不到的。

### 2.4 解锁流程（`unlock()`）

```java
public void unlock() {
    sync.release(1);
}

// AQS.release
public final boolean release(int arg) {
    if (tryRelease(arg)) {          // ① state -= 1，减到 0 才算释放
        Node h = head;
        if (h != null && h.waitStatus != 0)
            unparkSuccessor(h);     // ② 唤醒后继
        return true;
    }
    return false;
}

// ReentrantLock.Sync.tryRelease
protected final boolean tryRelease(int releases) {
    int c = getState() - releases;
    if (Thread.currentThread() != getExclusiveOwnerThread())
        throw new IllegalMonitorStateException();   // 不是持有者不能解锁
    boolean free = false;
    if (c == 0) {                                   // 重入次数减到 0
        free = true;
        setExclusiveOwnerThread(null);
    }
    setState(c);                                    // volatile 写
    return free;
}
```

**`unparkSuccessor`**：

```java
private void unparkSuccessor(Node node) {
    int ws = node.waitStatus;
    if (ws < 0)
        compareAndSetWaitStatus(node, ws, 0);   // 清除 SIGNAL

    Node s = node.next;
    if (s == null || s.waitStatus > 0) {        // 后继是 null 或已取消
        s = null;
        for (Node t = tail; t != null && t != node; t = t.prev)   // 从尾部往前找
            if (t.waitStatus <= 0) { s = t; break; }
    }
    if (s != null)
        LockSupport.unpark(s.thread);           // 唤醒
}
```

**为什么从尾部往前找**：`next` 指针在 `addWaiter` 时可能还没设置好（CAS 先设置 `tail`，再设置 `next`），而 `prev` 一定是对的。

### 2.5 公平锁 vs 非公平锁

```java
// 非公平锁的 tryAcquire
final boolean nonfairTryAcquire(int acquires) {
    // ... 直接 CAS 抢，不管队列里有没有人
}

// 公平锁的 tryAcquire
protected final boolean tryAcquire(int acquires) {
    // ... 先检查 hasQueuedPredecessors()
    if (!hasQueuedPredecessors() && compareAndSetState(0, acquires)) {
        // 队列里没人（或只有自己）才抢
    }
}

// hasQueuedPredecessors：队列里是否有「比我等得更久」的线程
```

| | 非公平锁 | 公平锁 |
|---|---|---|
| 吞吐量 | 高 | 低 |
| 饥饿 | 可能 | 不会 |
| 实现 | CAS 直接抢 | 先检查队列 |
| 默认 | ✅ | 需 `new ReentrantLock(true)` |

**为什么非公平更快**：避免了「唤醒线程 → 线程真正开始跑」之间的延迟。刚释放锁的线程可能马上又拿到（数据还在 CPU 缓存里）。

### 2.6 `Condition`：多条件队列

```java
ReentrantLock lock = new ReentrantLock();
Condition notFull = lock.newCondition();
Condition notEmpty = lock.newCondition();

// 生产者
lock.lock();
try {
    while (queue.size() == capacity) {
        notFull.await();          // 释放锁，进入 notFull 条件队列
    }
    queue.add(item);
    notEmpty.signal();            // 唤醒 notEmpty 上的一个线程
} finally {
    lock.unlock();
}

// 消费者
lock.lock();
try {
    while (queue.isEmpty()) {
        notEmpty.await();
    }
    T item = queue.poll();
    notFull.signal();
    return item;
} finally {
    lock.unlock();
}
```

**`Condition` 与 `Object.wait/notify` 的对应**：

| `Object` | `Condition` |
|---|---|
| `wait()` | `await()` |
| `notify()` | `signal()` |
| `notifyAll()` | `signalAll()` |

**优势**：一个锁可以有**多个 `Condition`**，按条件精确唤醒。`synchronized` 只有一个等待队列，`notifyAll` 会唤醒所有（包括不该唤醒的）。

**`Condition` 内部结构**：每个 `Condition` 有自己的**条件队列**（单向链表）。`await()` 时把线程从 CLH 队列移到条件队列；`signal()` 时移回 CLH 队列。

### 2.7 可重入的实现

```java
// 重入：state += 1
if (current == getExclusiveOwnerThread()) {
    int nextc = c + acquires;
    if (nextc < 0) throw new Error("Maximum lock count exceeded");
    setState(nextc);
    return true;
}
```

**重入上限**：`state` 是 int，最大 `Integer.MAX_VALUE`（实际达不到）。

### 2.8 AQS 的两种模式

| 模式 | 方法 | 用于 |
|---|---|---|
| **独占（Exclusive）** | `tryAcquire` / `tryRelease` | `ReentrantLock`、`ReentrantReadWriteLock` 的写锁 |
| **共享（Shared）** | `tryAcquireShared` / `tryReleaseShared` | `Semaphore`、`CountDownLatch`、`ReadWriteLock` 的读锁 |

**共享模式的关键**：`tryAcquireShared` 返回 `>= 0` 表示成功，且**会继续唤醒后继节点**（`doReleaseShared`），因为可能有多个线程能同时获得。

### 2.9 `ReentrantReadWriteLock` 的 state 复用

```java
// 一个 int 存两个值
// 高 16 位：读锁持有数
// 低 16 位：写锁重入数

static final int SHARED_SHIFT   = 16;
static final int SHARED_UNIT    = (1 << SHARED_SHIFT);       // 65536
static final int MAX_COUNT      = (1 << SHARED_SHIFT) - 1;   // 65535
static final int EXCLUSIVE_MASK = (1 << SHARED_SHIFT) - 1;   // 65535

static int sharedCount(int c)    { return c >>> SHARED_SHIFT; }        // 读锁数
static int exclusiveCount(int c) { return c & EXCLUSIVE_MASK; }        // 写锁数
```

**这就是为什么读锁最多 65535 个，写锁重入最多 65535 次**。

---

## 3. 正确用法

### 3.1 标准模板

```java
private final ReentrantLock lock = new ReentrantLock();

public void doWork() {
    lock.lock();
    try {
        // 临界区
    } finally {
        lock.unlock();   // 必须！
    }
}
```

### 3.2 可中断锁

```java
try {
    lock.lockInterruptibly();   // 等待时可以被 interrupt 打断
    try {
        // 临界区
    } finally {
        lock.unlock();
    }
} catch (InterruptedException e) {
    Thread.currentThread().interrupt();
    // 处理中断
}
```

### 3.3 带超时的锁

```java
boolean acquired = false;
try {
    acquired = lock.tryLock(3, TimeUnit.SECONDS);
    if (!acquired) {
        // 拿不到锁，走降级逻辑
        return fallback();
    }
    // 临界区
} catch (InterruptedException e) {
    Thread.currentThread().interrupt();
} finally {
    if (acquired) lock.unlock();   // 只在拿到锁时才解锁！
}
```

**注意**：`finally` 里必须判断 `acquired`，否则没拿到锁就 `unlock` 会抛 `IllegalMonitorStateException`。

### 3.4 `tryLock()` 无参版本：立即返回

```java
if (lock.tryLock()) {
    try {
        // 临界区
    } finally {
        lock.unlock();
    }
} else {
    // 拿不到，做别的
}
```

### 3.5 多条件队列

```java
public class BoundedBuffer<T> {
    private final Object[] items;
    private int putIndex, takeIndex, count;
    private final ReentrantLock lock = new ReentrantLock();
    private final Condition notFull = lock.newCondition();
    private final Condition notEmpty = lock.newCondition();

    public void put(T x) throws InterruptedException {
        lock.lock();
        try {
            while (count == items.length) notFull.await();
            items[putIndex] = x;
            if (++putIndex == items.length) putIndex = 0;
            count++;
            notEmpty.signal();
        } finally { lock.unlock(); }
    }

    @SuppressWarnings("unchecked")
    public T take() throws InterruptedException {
        lock.lock();
        try {
            while (count == 0) notEmpty.await();
            T x = (T) items[takeIndex];
            items[takeIndex] = null;
            if (++takeIndex == items.length) takeIndex = 0;
            count--;
            notFull.signal();
            return x;
        } finally { lock.unlock(); }
    }
}
```

### 3.6 读写锁

```java
private final ReentrantReadWriteLock rwLock = new ReentrantReadWriteLock();
private final Lock r = rwLock.readLock();
private final Lock w = rwLock.writeLock();

public Value get(String key) {
    r.lock();
    try { return cache.get(key); }
    finally { r.unlock(); }
}

public void put(String key, Value v) {
    w.lock();
    try { cache.put(key, v); }
    finally { w.unlock(); }
}
```

**注意**：`ReentrantReadWriteLock` 支持**锁降级**（写锁 → 读锁），**不支持锁升级**（读锁 → 写锁，会死锁）。

```java
// 锁降级：正确
w.lock();
try {
    // 修改数据
    r.lock();     // 在持有写锁时获取读锁
} finally {
    w.unlock();   // 释放写锁，仍持有读锁
}
try {
    // 读数据
} finally {
    r.unlock();
}
```

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| JDK 1.5 | `ReentrantLock`、AQS 引入 |
| JDK 1.6 | `synchronized` 优化后性能接近 `ReentrantLock` |
| JDK 8 | `StampedLock`（乐观读，性能更好但不可重入） |
| JDK 21 | 虚拟线程下 `ReentrantLock` 优于 `synchronized`（不 pin） |

---

## 5. 对比与选型

### 5.1 `synchronized` vs `ReentrantLock`

| | `synchronized` | `ReentrantLock` |
|---|---|---|
| 释放 | 自动 | 手动 `finally` |
| 可中断 | ❌ | ✅ `lockInterruptibly` |
| 超时 | ❌ | ✅ `tryLock(timeout)` |
| 公平 | ❌ | ✅ |
| 条件 | 1 个 | 多个 `Condition` |
| 性能 | 接近 | 略优（高竞争） |
| 虚拟线程 | JDK 21 会 pin | 不 pin |
| 推荐 | **优先** | 需要高级功能 |

### 5.2 三种锁对比

| | `ReentrantLock` | `ReentrantReadWriteLock` | `StampedLock` |
|---|---|---|---|
| 可重入 | ✅ | ✅ | ❌ |
| 读写分离 | ❌ | ✅ | ✅ |
| 乐观读 | ❌ | ❌ | ✅ |
| 锁升级 | — | ❌ | ✅（转换） |
| 复杂度 | 低 | 中 | 高 |

**`StampedLock` 适合读极多写极少的场景**，但**不可重入**、**不支持 `Condition`**，用错容易死锁。

### 5.3 选型决策

```
需要锁？
  ├─ 简单互斥 → synchronized
  ├─ 需要超时/中断/公平/多条件 → ReentrantLock
  ├─ 读多写少 → ReentrantReadWriteLock
  ├─ 读极多写极少、能接受不可重入 → StampedLock
  └─ 虚拟线程环境 → ReentrantLock（避免 pin）
```

---

## 6. 常见坑

### 6.1 坑一：忘了 `finally` 里 `unlock`

```java
// 错误：异常时锁永远不释放
lock.lock();
doSomething();   // 抛异常
lock.unlock();

// 正确
lock.lock();
try {
    doSomething();
} finally {
    lock.unlock();
}
```

### 6.2 坑二：`tryLock` 失败还 `unlock`

```java
// 错误
try {
    lock.tryLock(1, TimeUnit.SECONDS);
    // ...
} finally {
    lock.unlock();   // 没拿到锁就 unlock → IllegalMonitorStateException
}

// 正确
boolean acquired = lock.tryLock(1, TimeUnit.SECONDS);
try {
    if (acquired) { /* ... */ }
} finally {
    if (acquired) lock.unlock();
}
```

### 6.3 坑三：不是持有者却 `unlock`

```java
lock.lock();
new Thread(() -> lock.unlock()).start();   // IllegalMonitorStateException
```

### 6.4 坑四：`await()` 前没持有锁

```java
Condition c = lock.newCondition();
c.await();   // IllegalMonitorStateException
```

`await`/`signal` 必须在 `lock()` 之后。

### 6.5 坑五：`await` 用 `if` 而不是 `while`

```java
// 错误
if (queue.isEmpty()) notEmpty.await();
// 被唤醒后可能队列又空了

// 正确
while (queue.isEmpty()) notEmpty.await();
```

### 6.6 坑六：读写锁的锁升级死锁

```java
// 死锁：持有读锁时申请写锁
r.lock();
try {
    w.lock();   // 永远拿不到（其他读锁不释放）
```

**只能降级，不能升级**。

### 6.7 坑七：以为公平锁一定更快

**公平锁吞吐量更低**（要维护队列顺序，减少插队带来的缓存优势）。**默认用非公平**。

### 6.8 坑八：`Condition` 的 `signal` 唤醒错对象

```java
// 错误：用 notEmpty.signal() 唤醒等待 notFull 的线程
notEmpty.signal();   // 唤醒的是 notEmpty 队列上的线程
```

每个 `Condition` 有自己的队列，`signal` 只唤醒自己队列上的线程。

### 6.9 坑九：`ReentrantLock` 与 `synchronized` 混用

```java
synchronized (this) {
    lock.lock();   // 两把不同的锁，容易死锁
}
```

**不要混用**。

### 6.10 坑十：以为 AQS 队列是 FIFO 就一定公平

**非公平锁下，新来的线程可以插队**，即使队列里有等待者。只有公平锁才严格 FIFO。

---

## 7. 自测

### 概念问

1. AQS 的两个核心组成部分是什么？`state` 在 `ReentrantLock` 里表示什么？
2. `ReentrantLock` 加锁时，`lock()` 方法做了什么？

### 对比问

3. 公平锁和非公平锁的实现区别是什么？为什么非公平更快？
4. `Condition` 相比 `Object.wait/notify` 有什么优势？

### 场景问

5. 「实现一个生产者-消费者队列，要求生产者和消费者分别唤醒」——用 `ReentrantLock` + `Condition` 怎么写？
6. 「一个接口调用需要拿锁，但不想无限等待」——怎么写？

### 参考答案要点

1. `volatile int state` + CLH 双向队列；`state` 表示锁的重入次数（0 = 未锁）。
2. 先 CAS 把 `state` 从 0 改成 1，成功则设置 owner 并返回；失败则调用 `acquire(1)`，再试一次 `tryAcquire`，还失败就 `addWaiter` 入队，然后 `acquireQueued` 自旋 + `park`。
3. 公平锁在 `tryAcquire` 里先调 `hasQueuedPredecessors()` 检查有没有更早的等待者；非公平锁直接 CAS 抢。非公平更快是因为避免了「唤醒 → 线程真正开始运行」的延迟，且刚释放锁的线程数据还在缓存里。
4. 一个锁可以有多个 `Condition`，按条件精确唤醒；`Object` 只有一个等待队列。
5. 两个 `Condition`（`notFull`、`notEmpty`），生产者等 `notFull`、唤醒 `notEmpty`；消费者反之。
6. `tryLock(timeout, unit)`，拿不到走降级逻辑；`finally` 里判断 `acquired` 再 `unlock`。

---

## 8. 延伸阅读

- 下一章：线程池完全解析
- 第 9 章：并发工具类（`Semaphore`、`CountDownLatch` 都是 AQS 实现）
- AQS 源码（`java.util.concurrent.locks.AbstractQueuedSynchronizer`）
- 《Java 并发编程的艺术》第 5 章：Java 中的锁

---

**下一章** → [第 8 章 · 线程池完全解析](08-线程池完全解析.md)