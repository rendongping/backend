# 第 6 章 · JMM 与 happens-before

> **一句话结论**：JMM（Java 内存模型）是一份**规范**，规定了多线程下变量的读写何时对其他线程可见。
> 它的核心是 **happens-before 规则**——只要满足这些规则，就不需要额外同步；
> 不满足，就可能有可见性/有序性问题。**理解 happens-before，比背 volatile 的屏障更重要**。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 原子性/可见性/有序性 | 本卷第 3 章 |
| 2. `volatile` 的语义与屏障 | 本卷第 5 章 |
| 3. `synchronized` 的内存语义 | 本卷第 4 章 |

---

## 1. 它解决什么问题

**问题**：不同 CPU 架构（x86、ARM）的内存模型不同。如果 Java 直接暴露硬件语义，同一段代码在不同机器上行为不同，那「一次编写，到处运行」就破产了。

**JMM 的回答**：定义一套**统一的、与硬件无关**的内存模型，编译器/虚拟机负责在各平台上插入合适的屏障。

**JMM 规定的三件事**：

1. **线程之间如何通信**（通过主内存）
2. **什么情况下写对读可见**（happens-before）
3. **哪些重排序是禁止的**

---

## 2. 核心原理

### 2.1 JMM 的抽象结构

**注意**：JMM 里的「工作内存」和「主内存」是**抽象概念**，不是真实的 CPU 缓存和 RAM。

```
┌──────────────┐  ┌──────────────┐
│   线程 A      │  │   线程 B      │
│ ┌──────────┐ │  │ ┌──────────┐ │
│ │ 工作内存  │ │  │ │ 工作内存  │ │   ← 抽象：缓存 + 寄存器 + 编译器优化
│ │ x 副本    │ │  │ │ x 副本    │ │
│ └────┬─────┘ │  │ └────┬─────┘ │
└──────┼───────┘  └──────┼───────┘
       │                 │
   ┌───┴─────────────────┴───┐
   │       主内存（堆）        │
   │       x = 0             │
   └─────────────────────────┘
```

**JMM 的 8 种原子操作**（了解即可）：

| 操作 | 作用 |
|---|---|
| `lock` | 主内存：标记变量为线程独占 |
| `unlock` | 主内存：释放锁定 |
| `read` | 主内存 → 工作内存（传输） |
| `load` | 工作内存：把 read 的值放入变量副本 |
| `use` | 工作内存 → 执行引擎 |
| `assign` | 执行引擎 → 工作内存 |
| `store` | 工作内存 → 主内存（传输） |
| `write` | 主内存：把 store 的值放入变量 |

**这套操作模型是 JMM 早期的描述方式**（JSR-133 之前），现在更准确的理解是 **happens-before**。

### 2.2 happens-before 的定义

> **A happens-before B**：A 的结果对 B 可见，且 A 在 B 之前发生（在**可见性**意义上，不一定是时间顺序）。

**关键理解**：

- happens-before **不表示时间上的先后**
- 它表示**可见性保证**：如果 A hb B，那么 A 的写对 B 可见
- 如果两个操作之间**没有** happens-before 关系，JVM **可以任意重排**它们

**例子**：

```java
int a = 1;   // 操作 A
int b = 2;   // 操作 B
```

单线程内 `A hb B`（程序顺序规则），但 JVM 仍可能**重排**成先执行 B 再执行 A——因为重排后**结果不变**（as-if-serial）。

**但如果有跨线程依赖**：

```java
// 线程 1
x = 42;          // A
flag = true;     // B（volatile 写）

// 线程 2
if (flag) {      // C（volatile 读）
    print(x);    // D
}
```

- `A hb B`（程序顺序）
- `B hb C`（volatile 规则）
- `C hb D`（程序顺序）
- 由传递性：**`A hb D`** → D 一定看到 `x = 42`

### 2.3 八条 happens-before 规则

#### 规则一：程序顺序规则（Program Order Rule）

> 在**同一个线程**内，按代码顺序，前面的操作 hb 后面的操作。

```java
int a = 1;    // hb
int b = 2;    // 这句
```

**注意**：这条规则**不禁止重排序**，只保证「如果重排了，结果必须和顺序执行一致」。

#### 规则二：监视器锁规则（Monitor Lock Rule）

> 对一个锁的 **unlock** hb 于后续对**同一个锁**的 lock。

```java
// 线程 A
synchronized (lock) {
    x = 42;         // 在 unlock 之前
}                    // unlock

// 线程 B
synchronized (lock) {   // lock（hb 于 A 的 unlock）
    print(x);            // 一定看到 42
}
```

**这是 `synchronized` 保证可见性的原因**。

#### 规则三：volatile 变量规则（Volatile Variable Rule）

> 对一个 volatile 变量的**写** hb 于后续对**同一个变量**的**读**。

```java
// 线程 A
x = 42;
flag = true;      // volatile 写

// 线程 B
if (flag) {       // volatile 读
    print(x);     // 看到 42
}
```

#### 规则四：线程启动规则（Thread Start Rule）

> `Thread.start()` hb 于该线程中的**任何操作**。

```java
int x = 42;
Thread t = new Thread(() -> {
    print(x);   // 一定看到 42
});
t.start();
```

**为什么**：`start()` 之前的所有写，对新线程可见。

#### 规则五：线程终止规则（Thread Termination Rule）

> 线程中的所有操作 hb 于其他线程从该线程的 `join()` **成功返回**。

```java
Thread t = new Thread(() -> {
    x = 42;
});
t.start();
t.join();        // join 返回后
print(x);        // 一定看到 42
```

#### 规则六：线程中断规则（Thread Interruption Rule）

> 对线程 `interrupt()` 的调用 hb 于被中断线程**检测到中断**（`isInterrupted()` 或抛 `InterruptedException`）。

```java
// 线程 A
t.interrupt();

// 线程 B（t）
if (Thread.interrupted()) {   // 一定看到中断标志
    ...
}
```

#### 规则七：对象终结规则（Finalizer Rule）

> 一个对象的**构造器结束** hb 于它的 `finalize()` 方法开始。

**实践意义**：`finalize()` 里能看到构造器里赋的所有值。（但 `finalize` 已废弃。）

#### 规则八：传递性（Transitivity）

> 如果 `A hb B` 且 `B hb C`，那么 `A hb C`。

**这是最重要的一条**——它让前面 7 条规则可以组合出复杂的可见性保证。

### 2.4 八条规则速记表

| # | 规则 | 一句话 |
|---|---|---|
| 1 | 程序顺序 | 同线程内，前面的 hb 后面的 |
| 2 | 监视器锁 | unlock hb 后续 lock |
| 3 | volatile | volatile 写 hb 后续读 |
| 4 | 线程启动 | `start()` hb 新线程所有操作 |
| 5 | 线程终止 | 线程所有操作 hb `join()` 返回 |
| 6 | 线程中断 | `interrupt()` hb 检测到中断 |
| 7 | 对象终结 | 构造器结束 hb `finalize()` 开始 |
| 8 | 传递性 | A hb B, B hb C ⇒ A hb C |

### 2.5 final 字段的特殊语义

JMM 对 `final` 字段有**额外保证**：

> **正确构造的对象**（构造器中没有 `this` 逸出），所有线程看到的 `final` 字段都是**构造器里赋的值**。

```java
public class FinalDemo {
    final int x;
    int y;

    public FinalDemo() {
        x = 1;   // final
        y = 2;   // 普通
    }
}

// 线程 A
shared = new FinalDemo();

// 线程 B（通过某种方式拿到 shared）
print(shared.x);   // 一定是 1（final 保证）
print(shared.y);   // 可能是 0！（如果没有安全发布）
```

**`final` 的实现**：编译时在 `final` 字段写之后插入 **StoreStore 屏障**，在读之前插入 **LoadLoad 屏障**。

**「this 逸出」的危险**：

```java
public class Unsafe {
    final int x;
    static Unsafe instance;

    public Unsafe() {
        instance = this;   // this 逸出！其他线程可能在构造完成前拿到
        x = 42;            // 可能还没执行
    }
}
```

**这是为什么「不要在构造器里注册监听器 / 启动线程 / 把 this 传出去」**。

### 2.6 重排序的三种类型

| 类型 | 谁做的 | 例子 |
|---|---|---|
| **编译器重排序** | Javac / JIT | 调整语句顺序、提升循环不变量 |
| **指令级并行重排序** | CPU | 乱序执行、流水线 |
| **内存系统重排序** | CPU 缓存 / 写缓冲 | store buffer 延迟写入 |

**JMM 通过内存屏障禁止特定重排序**：

| 屏障 | 禁止的重排 |
|---|---|
| `LoadLoad` | 前面的读 与 后面的读 |
| `StoreStore` | 前面的写 与 后面的写 |
| `LoadStore` | 前面的读 与 后面的写 |
| `StoreLoad` | 前面的写 与 后面的读（最贵） |

**不同 CPU 的默认行为**：

| 架构 | 默认重排序 | 需要的屏障 |
|---|---|---|
| x86（TSO） | 只允许 StoreLoad | 只需 StoreLoad |
| ARM/Power | 允许所有 | 需要完整屏障 |

**这就是为什么 x86 上 volatile 读几乎零开销**。

### 2.7 as-if-serial 语义

> 单线程程序，无论如何重排序，**执行结果不能改变**。

```java
int a = 1;      // ①
int b = 2;      // ②
int c = a + b;  // ③（依赖 ① ②）

// 可以重排为 ② ① ③，但不能重排为 ③ ① ②
```

**as-if-serial 只保证单线程**。多线程下，重排序会暴露出来——这就是并发 bug 的根源。

### 2.8 顺序一致性模型 vs JMM

**顺序一致性（Sequential Consistency）**：理论模型，所有操作按全序执行，且每个线程内部顺序不变。**最直观但性能最差**。

**JMM 不是顺序一致性**：它允许重排序，只保证 happens-before 关系。

**例子**（经典的「指令重排」谜题）：

```java
// 初始：a = 0, b = 0, x = 0, y = 0

// 线程 1
a = 1;
x = b;

// 线程 2
b = 1;
y = a;

// 问：x == 0 && y == 0 可能吗？
```

**答案：可能**。因为 `a = 1; x = b;` 可能被重排为 `x = b; a = 1;`，两个线程都这样，就得到 `x=0, y=0`。

**这证明了 JMM 不是顺序一致性**。要禁止这种重排，需要 `volatile`。

---

## 3. 正确用法

### 3.1 用 happens-before 分析代码

```java
public class SafeInit {
    private int data;
    private volatile boolean initialized = false;

    public void init() {
        data = 42;              // ①
        initialized = true;     // ② volatile 写
    }

    public void use() {
        if (initialized) {      // ③ volatile 读
            System.out.println(data);   // ④
        }
    }
}
```

**分析**：

- ① hb ②（程序顺序）
- ② hb ③（volatile 规则）
- ③ hb ④（程序顺序）
- 由传递性：① hb ④ → ④ 一定看到 `data = 42`

**如果没有 volatile**：①②③④ 之间都没有 hb 关系，④ 可能看到 `data = 0`。

### 3.2 安全发布对象的四种方式

```java
// 方式一：静态初始化（类加载时完成，JVM 保证安全）
public static final Config CONFIG = new Config();

// 方式二：volatile 字段
private volatile Config config;
public void setConfig(Config c) { config = c; }

// 方式三：final 字段
public class Holder {
    private final Config config;
    public Holder(Config c) { this.config = c; }
}

// 方式四：锁保护
private Config config;
public synchronized void setConfig(Config c) { config = c; }
public synchronized Config getConfig() { return config; }
```

**不安全发布**：

```java
// 危险：其他线程可能看到未初始化完成的对象
public static Config config;
public static void init() { config = new Config(); }
```

### 3.3 用 `CountDownLatch` 建立 happens-before

```java
CountDownLatch latch = new CountDownLatch(1);
int[] result = new int[1];

new Thread(() -> {
    result[0] = compute();   // ①
    latch.countDown();       // ②（内部有 volatile 写）
}).start();

latch.await();               // ③（内部有 volatile 读）
print(result[0]);            // ④ 一定看到
```

**原理**：`CountDownLatch` 内部用 `AQS` 的 `volatile int state`，`countDown` 是 volatile 写，`await` 是 volatile 读，建立了 hb 关系。

### 3.4 用 `ConcurrentHashMap` 的 hb 保证

```java
ConcurrentHashMap<String, Object> map = new ConcurrentHashMap<>();

// 线程 A
map.put("key", value);   // ①

// 线程 B
Object v = map.get("key");   // ②
// 如果 ② 拿到了非 null，说明 ① 已完成，value 的内容对 ② 可见
```

**原理**：`ConcurrentHashMap` 内部用 volatile 读写 Node 的 `val` 和 `next`，`put` 和 `get` 之间建立了 hb 关系。

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| JDK 1.4 及之前 | 旧内存模型，volatile 语义不完整，final 语义不完整 |
| **JDK 1.5** | **JSR-133 新内存模型**：volatile 增强、final 语义、happens-before 规则 |
| JDK 9 | `VarHandle` 提供更细粒度内存语义 |

**JDK 1.5 是分水岭**：在此之前 DCL 单例是错的，`final` 字段也不能保证可见性。

---

## 5. 对比与选型

### 5.1 happens-before vs 时间顺序

| | happens-before | 时间顺序 |
|---|---|---|
| 含义 | 可见性保证 | 物理时间先后 |
| A hb B | A 的结果对 B 可见 | A 在 B 之前发生 |
| 关系 | **不要求** A 时间上先于 B | 强要求 |

**关键**：`A hb B` **不意味着** A 在时间上先执行。JVM 可以重排，只要结果符合 hb 的可见性保证。

### 5.2 各种同步手段的 hb 来源

| 手段 | hb 来源 |
|---|---|
| `synchronized` | 监视器锁规则 |
| `volatile` | volatile 规则 |
| `final` | final 字段规则 |
| `Thread.start()` | 线程启动规则 |
| `Thread.join()` | 线程终止规则 |
| `interrupt()` | 线程中断规则 |
| `CountDownLatch` | 内部 AQS 的 volatile |
| `Semaphore` | 内部 AQS 的 volatile |
| `ConcurrentHashMap` | 节点 volatile 字段 |
| `AtomicInteger` | 内部 volatile + CAS |
| `BlockingQueue` | 内部锁 + 条件 |

**结论**：**JUC 里的所有工具类，都通过 volatile 或锁建立了 happens-before 关系**。用好它们，就不需要自己操心内存屏障。

### 5.3 什么时候需要显式考虑 JMM

| 场景 | 需要吗 |
|---|---|
| 用 `synchronized` / `ReentrantLock` | 不需要（已保证） |
| 用 JUC 容器（`ConcurrentHashMap` 等） | 不需要 |
| 用 `volatile` 标志位 | 需要理解（确认 hb 链完整） |
| 手写无锁代码（CAS） | 需要深入理解 |
| 用 `final` 字段 | 需要理解（避免 this 逸出） |

---

## 6. 常见坑

### 6.1 坑一：以为「写了就能看到」

```java
// 线程 A
config = loadConfig();   // 普通写

// 线程 B
if (config != null) {    // 可能永远为 null
    use(config);
}
```

没有 hb 关系，B 可能永远看不到。

### 6.2 坑二：以为「volatile 变量之后的所有写都可见」

```java
// 线程 A
flag = true;      // volatile 写
data = 42;        // 普通写（在 volatile 写之后）

// 线程 B
if (flag) {       // volatile 读
    print(data);  // 可能是 0！
}
```

**volatile 只保证「写之前的操作」对「读之后的操作」可见**。`data = 42` 在 volatile 写**之后**，不受保护。

**正确顺序**：

```java
data = 42;        // 先写数据
flag = true;      // 再写标志（volatile）
```

### 6.3 坑三：this 逸出

```java
public class Bad {
    private final int x;

    public Bad(EventBus bus) {
        bus.register(this);   // this 逸出！
        x = 42;               // 可能还没执行，其他线程就调用了 onEvent
    }
}
```

**修复**：构造器里不做「发布 this」的事。

### 6.4 坑四：构造器里启动线程

```java
public class Bad {
    private int x;

    public Bad() {
        new Thread(() -> print(x)).start();   // 子线程可能看到 x=0
        x = 42;
    }
}
```

**修复**：提供 `start()` 方法，构造完成后由调用方启动。

### 6.5 坑五：以为 `join()` 之前的所有线程操作都可见

```java
Thread t1 = new Thread(() -> { x = 1; });
Thread t2 = new Thread(() -> { y = 2; });
t1.start();
t2.start();
t1.join();
t2.join();
print(x + ", " + y);   // 都能看到吗？
```

**是的**，因为 `join()` 返回建立了 hb 关系。但注意：**t1 和 t2 之间没有 hb 关系**，它们互相看不到对方的写。

### 6.6 坑六：用 `Thread.sleep()` 代替同步

```java
// 错误：sleep 不建立 hb 关系
new Thread(() -> { data = 42; }).start();
Thread.sleep(1000);   // 靠「等一会儿」保证可见性 —— 不可靠！
print(data);
```

`sleep` 不建立 hb，只是碰巧在 x86 上通常能看到。**必须用 join / volatile / 锁**。

### 6.7 坑七：以为 `static` 变量天然可见

```java
// 错误：static 只表示「类级别」，不表示「线程安全」
private static int count;
```

### 6.8 坑八：忽略 `long`/`double` 的非原子性

```java
// 32 位 JVM 上，long 的读写可能不是原子的
private long value;   // 可能读到「一半旧值 + 一半新值」

// 修复
private volatile long value;   // volatile long 保证原子读写的可见性
```

**注意**：`volatile long` 在 JLS 里保证原子性（因为 volatile 变量不允许字撕裂）。

---

## 7. 自测

### 概念问

1. happens-before 是什么意思？它和时间顺序有什么关系？
2. 说出 8 条 happens-before 规则中的至少 5 条。

### 对比问

3. JMM 和顺序一致性模型有什么区别？
4. `final` 字段的语义是什么？为什么能保证可见性？

### 场景问

5. 「`data = 42; flag = true;` 和 `flag = true; data = 42;`（flag 是 volatile），哪个正确？」——为什么？
6. 「`Thread.sleep(1000)` 之后读另一个线程写的变量，能看到吗？」——为什么？

### 参考答案要点

1. A hb B 表示 A 的结果对 B 可见；不要求 A 在时间上先执行，只要求可见性保证。
2. 程序顺序、监视器锁、volatile、线程启动、线程终止、线程中断、对象终结、传递性。
3. 顺序一致性要求所有操作按全序执行（最直观但性能差）；JMM 允许重排序，只保证 hb 关系。
4. 正确构造后，所有线程看到的 final 字段都是构造器里赋的值；实现上在 final 写后插 StoreStore，读前插 LoadLoad。
5. 前者正确。volatile 只保证「volatile 写之前的操作」对「volatile 读之后的操作」可见；`data` 必须在 `flag` 之前写。
6. 不保证。`sleep` 不建立 hb 关系，只是碰巧在 x86 上通常能看到；必须用 `join`/`volatile`/锁。

---

## 8. 延伸阅读

- 下一章：`ReentrantLock` 与 AQS
- JSR-133 FAQ（最权威的 JMM 文档）
- 《Java 并发编程的艺术》第 3 章：Java 内存模型
- 《深入理解 Java 虚拟机》第 12 章：Java 内存模型与线程

---

**下一章** → [第 7 章 · ReentrantLock 与 AQS](07-ReentrantLock与AQS.md)