# 第 5 章 · volatile

> **一句话结论**：`volatile` 保证**可见性**和**有序性**（禁止重排序），**不保证原子性**。
> 它适合做**状态标志位**和**双重检查锁的实例引用**，绝不适合做计数器。
> 底层靠**内存屏障**实现：写前插 StoreStore，写后插 StoreLoad；读后插 LoadLoad + LoadStore。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 原子性/可见性/有序性 | 本卷第 3 章 |
| 2. CPU 缓存与主内存 | 本卷第 3 章 2.2 |
| 3. `synchronized` 的内存语义 | 本卷第 4 章 2.9 |

---

## 1. 它解决什么问题

```java
public class Worker {
    private boolean stopped = false;   // 没有 volatile

    public void run() {
        while (!stopped) {              // 可能永远看不到 stopped 变成 true
            doWork();
        }
    }

    public void stop() { stopped = true; }
}
```

**问题**：`run()` 线程可能永远不退出，因为：

1. JIT 把 `while (!stopped)` 优化成 `if (!stopped) while(true){}`（**提升**优化）
2. `stopped` 的修改留在 CPU 缓存里，另一个线程看不到

**加 `volatile` 就解决了**：

```java
private volatile boolean stopped = false;
```

**成本**：一次 volatile 写的开销约为普通写的 10~100 倍（但仍远低于锁）。

---

## 2. 核心原理

### 2.1 volatile 的两个语义

#### 语义一：可见性

**写 volatile 变量**：立即刷到主内存，并**使其他 CPU 缓存中该变量的副本失效**（通过 MESI 协议的 cache line 失效）。

**读 volatile 变量**：从主内存读（或至少保证读到最新值）。

```
线程 A                         线程 B
──────────────────────────────────────────
volatile x = 42;
  ↓ 写屏障：刷主内存
  ↓ 使其他缓存失效
                              读 volatile x
                                ↓ 读屏障：从主内存读
                                → 看到 42
```

#### 语义二：有序性（禁止重排序）

JMM 规定 volatile 的读写**不能与它前后的某些操作重排序**：

| 屏障 | 位置 | 作用 |
|---|---|---|
| **StoreStore** | volatile 写**之前** | 保证前面的普通写先刷出去 |
| **StoreLoad** | volatile 写**之后** | 保证 volatile 写不被后面的读写重排（开销最大） |
| **LoadLoad** | volatile 读**之后** | 保证前面的读先完成 |
| **LoadStore** | volatile 读**之后** | 保证读不被后面的写重排 |

**关键结论**：

- volatile 写 = `StoreStore` + 写 + `StoreLoad`
- volatile 读 = 读 + `LoadLoad` + `LoadStore`

**StoreLoad 屏障是最贵的**（要清空 store buffer），这也是 volatile 写比普通写慢的原因。

### 2.2 volatile 与 JMM 的 happens-before

JMM 有一条规则：

> **对一个 volatile 变量的写，happens-before 于后续对同一个 volatile 变量的读。**

这意味着：

```java
// 线程 A
a = 1;              // 普通写
b = 2;              // 普通写
flag = true;        // volatile 写

// 线程 B
if (flag) {         // volatile 读
    // 这里一定能看到 a=1, b=2
    assert a == 1;
    assert b == 2;
}
```

**为什么**：volatile 写的 `StoreStore` 屏障保证了 `a=1`、`b=2` 在 `flag=true` 之前刷出；volatile 读的 `LoadLoad` 屏障保证了读到 `flag` 后，后续读能看到之前的所有写。

**这是 volatile 最有价值的用法**：用一个 volatile 标志位，保护一批普通变量的发布。

### 2.3 volatile 不保证原子性

```java
private volatile int count = 0;
public void inc() { count++; }   // 仍然不安全！
```

`count++` 是三步骤，volatile 只能保证「每次读到的都是最新值」，但**读和写之间仍可能被插入**：

```
初始 count = 0

线程 A                        线程 B
──────────────────────────────────────────
读 count = 0（最新）
                              读 count = 0（最新）
计算 1
                              计算 1
写 count = 1
                              写 count = 1   ← 覆盖

最终 1，但执行了 2 次
```

**修复**：

- `AtomicInteger`（CAS）
- `synchronized`
- `LongAdder`（高并发）

### 2.4 volatile 的字节码与实现

```java
private volatile int flag;

// 字节码
getfield flag    // 读
putfield flag    // 写
// 访问标志里有 ACC_VOLATILE，JVM 据此插入内存屏障
```

**HotSpot 的实现**：在 x86 上，volatile 写用 `lock addl $0, (%rsp)` 指令（一个空操作但带 lock 前缀，会触发缓存一致性协议）；volatile 读在 x86 上无需额外指令（x86 的内存模型是 TSO，读天然有序）。

**这就是为什么「volatile 读几乎无开销，volatile 写有开销」**。

### 2.5 volatile 数组的陷阱

```java
private volatile int[] arr = new int[10];

arr[0] = 1;   // 不是 volatile 写！只是普通数组元素写
```

**`volatile` 修饰的是引用，不是数组元素**。要让数组元素有 volatile 语义，用：

- `AtomicIntegerArray`
- `AtomicReferenceArray`
- `VarHandle`（JDK 9+）

### 2.6 volatile 引用类型的语义

```java
private volatile Config config;

// 线程 A
config = loadConfig();   // 构造完成后才赋值

// 线程 B
Config c = config;       // 读到非 null 就一定读到完整构造的对象？
```

**是的**，因为 `volatile` 的 `StoreStore` 屏障保证了「构造完成」在「引用赋值」之前刷出。

**但注意**：如果 `Config` 内部有可变字段，那些字段的修改**不受保护**。volatile 只保护**引用本身**和**赋值前的所有写**。

### 2.7 volatile 与 final 的区别

| | `volatile` | `final` |
|---|---|---|
| 可变 | 可 | 不可 |
| 可见性 | ✅ | ✅（正确构造后） |
| 有序性 | ✅ 禁止重排 | ✅ 禁止构造器内重排到构造器外 |
| 原子性 | ❌ | 赋值本身原子 |
| 性能 | 有屏障开销 | 零开销 |

**最佳实践**：能用 `final` 就用 `final`（零成本），需要可变再用 `volatile`。

---

## 3. 正确用法

### 3.1 场景一：状态标志位（最经典）

```java
public class Worker implements Runnable {
    private volatile boolean running = true;

    @Override
    public void run() {
        while (running) {
            doWork();
        }
        cleanup();
    }

    public void shutdown() { running = false; }
}
```

### 3.2 场景二：一次性安全发布（DCL 单例）

```java
public class Singleton {
    private static volatile Singleton instance;   // 必须 volatile！

    public static Singleton getInstance() {
        if (instance == null) {
            synchronized (Singleton.class) {
                if (instance == null) {
                    instance = new Singleton();
                }
            }
        }
        return instance;
    }
}
```

**不加 volatile 的后果**：`new Singleton()` 的「初始化」和「赋值」可能重排，其他线程看到非 null 但未初始化的对象。

### 3.3 场景三：保护一批普通变量的发布

```java
public class ConfigHolder {
    private int maxConnections;      // 普通变量
    private int timeout;             // 普通变量
    private volatile boolean ready;  // 标志位

    public void init() {
        maxConnections = 100;
        timeout = 3000;
        ready = true;   // volatile 写：保证上面两个写在之前刷出
    }

    public void use() {
        if (ready) {    // volatile 读：保证能看到上面两个写
            // 这里 maxConnections 和 timeout 一定是最新值
        }
    }
}
```

### 3.4 场景四：读写分离的标志 + 数据

```java
// 用 volatile 引用替换整个不可变对象（Copy-on-Write）
private volatile Map<String, String> config = Map.of();

public void reload() {
    Map<String, String> newConfig = loadFromFile();   // 加载新配置
    config = Map.copyOf(newConfig);                   // 原子替换引用
}

public String get(String key) {
    return config.get(key);   // 无需加锁
}
```

**优点**：读完全无锁，写只需一次 volatile 写。**前提**：新对象必须**完全构造好**再赋值。

### 3.5 用 `VarHandle` 获得更细粒度控制（JDK 9+）

```java
private static final VarHandle COUNT;
private volatile int count;

static {
    try {
        COUNT = MethodHandles.lookup().findVarHandle(
                MyClass.class, "count", int.class);
    } catch (Exception e) { throw new Error(e); }
}

public void inc() {
    int old;
    do {
        old = (int) COUNT.getVolatile(this);
    } while (!COUNT.compareAndSet(this, old, old + 1));
}
```

**`VarHandle` 提供的访问模式**：

| 方法 | 语义 |
|---|---|
| `getVolatile` / `setVolatile` | 完整 volatile 语义 |
| `getAcquire` / `setRelease` | 单向屏障（更轻量） |
| `getOpaque` / `setOpaque` | 只保证程序顺序，不保证可见性 |
| `compareAndSet` | CAS |

**普通业务代码用不到**，但理解它能加深对内存语义的理解。

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| JDK 1.4 及之前 | `volatile` 语义弱（只保证不缓存，不禁止重排） |
| **JDK 1.5** | **语义增强**（JSR-133），增加禁止重排序 |
| JDK 9 | 新增 `VarHandle` |

**注意**：JDK 1.4 之前的 volatile 语义不完整，DCL 单例在那个年代是错的。

---

## 5. 对比与选型

### 5.1 volatile vs synchronized

| | `volatile` | `synchronized` |
|---|---|---|
| 原子性 | ❌ | ✅ |
| 可见性 | ✅ | ✅ |
| 有序性 | ✅ | ✅ |
| 阻塞 | 不阻塞 | 阻塞 |
| 开销 | 低（屏障） | 中（锁） |
| 适用 | 单一变量读写 | 复合操作 |

### 5.2 volatile vs AtomicInteger

| | `volatile int` | `AtomicInteger` |
|---|---|---|
| 原子读 | ✅ | ✅ |
| 原子写 | ✅ | ✅ |
| 原子 `++` | ❌ | ✅ |
| CAS | ❌ | ✅ |
| 性能 | 略快（无 CAS） | 略慢 |

**结论**：只读/只写用 `volatile`；需要 `++`/CAS 用 `AtomicInteger`。

### 5.3 什么时候用 volatile

| 场景 | 用不用 |
|---|---|
| 状态标志位（`boolean running`） | ✅ |
| DCL 单例的 `instance` | ✅ |
| 保护一批普通变量的发布 | ✅ |
| 不可变对象的引用替换（COW） | ✅ |
| 计数器 `count++` | ❌ 用 `AtomicInteger` |
| 复合操作（check-then-act） | ❌ 用锁 |
| 多个变量需要一起原子更新 | ❌ 用锁 |

### 5.4 volatile vs LongAdder

| | `volatile long` | `LongAdder` |
|---|---|---|
| 高并发累加 | ❌ 不安全 | ✅ 快（分散热点） |
| 读取精度 | 精确 | 最终一致（`sum()` 时汇总） |
| 内存 | 8 字节 | 多个 Cell |

---

## 6. 常见坑

### 6.1 坑一：用 volatile 做计数器

```java
private volatile int count;
public void inc() { count++; }   // 不安全！
```

### 6.2 坑二：以为 volatile 能保证「多个变量」的原子性

```java
private volatile int x;
private volatile int y;

// 线程 A
x = 1;
y = 2;

// 线程 B
if (y == 2) {
    // 这里 x 一定是 1 吗？不一定！
    // 因为两个 volatile 写之间没有原子性保证
}
```

**修复**：用一个 volatile 标志位保护，或加锁，或用不可变对象整体替换。

### 6.3 坑三：volatile 数组

```java
private volatile int[] arr;
arr[0] = 1;   // 不是 volatile 写
```

用 `AtomicIntegerArray`。

### 6.4 坑四：DCL 忘了 volatile

```java
private static Singleton instance;   // 少了 volatile
```

### 6.5 坑五：volatile 修饰的引用指向可变对象

```java
private volatile List<String> list = new ArrayList<>();

// 线程 A
list.add("x");   // 不是 volatile 写！只是普通方法调用

// 线程 B
list.size();     // 可能看不到 "x"
```

**volatile 只保护引用本身**。要在多线程下改集合，用 `CopyOnWriteArrayList` 或加锁。

### 6.6 坑六：以为 volatile 能替代锁

```java
// 错误：复合操作
private volatile int balance;

public void withdraw(int amount) {
    if (balance >= amount) {      // 检查
        balance -= amount;        // 执行
    }
}
// 两个线程可能都通过检查 → 余额变负
```

### 6.7 坑七：volatile 的性能误判

```java
// 在高频循环里写 volatile，性能可能下降 10 倍
for (int i = 0; i < 100_000_000; i++) {
    volatileFlag = (i % 2 == 0);   // 每次都触发内存屏障
}
```

volatile 写的开销来自 `StoreLoad` 屏障（清空 store buffer）。**高频写场景要慎重**。

### 6.8 坑八：以为 volatile 能防止所有重排序

`volatile` 只禁止**与 volatile 变量相关的**重排序。两个普通变量之间仍可重排：

```java
int a = 1;   // 普通
int b = 2;   // 普通
// a 和 b 的赋值顺序可能被重排
```

---

## 7. 自测

### 概念问

1. `volatile` 保证哪两个特性？不保证哪个？
2. `volatile` 写和读分别插入哪些内存屏障？

### 对比问

3. `volatile` 和 `synchronized` 有什么区别？
4. `volatile int` 和 `AtomicInteger` 分别适合什么场景？

### 场景问

5. 「DCL 单例为什么要加 `volatile`？」——完整解释三步重排。
6. 「`volatile List<String> list`，另一个线程 `list.add(x)`，能看到吗？」——为什么？

### 参考答案要点

1. 保证可见性和有序性，不保证原子性。
2. 写：前 `StoreStore`，后 `StoreLoad`；读：后 `LoadLoad` 和 `LoadStore`。
3. `volatile` 无原子性、不阻塞、开销低；`synchronized` 三者全保证、阻塞、开销中。
4. `volatile int` 适合只读或只写（如标志位）；`AtomicInteger` 适合 `++`、CAS 等复合操作。
5. `new` 分「分配内存 → 初始化 → 赋值引用」；重排后可能「分配 → 赋值 → 初始化」，其他线程看到非 null 但字段未初始化的对象；`volatile` 的 `StoreStore` 屏障禁止这种重排。
6. **看不到**。`volatile` 只保护引用本身，`list.add()` 是对 `ArrayList` 内部数组的普通写，没有 volatile 语义。要用 `CopyOnWriteArrayList` 或加锁。

---

## 8. 延伸阅读

- 下一章：JMM 与 happens-before
- 第 4 章：`synchronized` 与锁升级
- 第 10 章：原子类与 CAS
- JSR-133 FAQ（Java Memory Model）

---

**下一章** → [第 6 章 · JMM 与 happens-before](06-JMM与happens-before.md)