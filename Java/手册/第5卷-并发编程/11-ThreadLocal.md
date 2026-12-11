# 第 11 章 · ThreadLocal

> **一句话结论**：`ThreadLocal` 给**每个线程一份独立的变量副本**，用空间换空间（不是换时间），彻底避免共享。
> 它的数据存在 **`Thread` 对象的 `threadLocals` 字段（`ThreadLocalMap`）** 里，**不是存在 `ThreadLocal` 对象里**。
> **最大的坑是内存泄漏**：线程池里线程复用，不 `remove()` 就会一直持有 value。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 强/软/弱/虚引用 | 第 6 卷 JVM 分册（本章 2.3 有简述） |
| 2. 线程池的线程复用 | 本卷第 8 章 |
| 3. 哈希冲突的解决方式 | 第 3 卷 HashMap 章 |

---

## 1. 它解决什么问题

**场景**：一个请求链路上多个方法都需要「当前用户 ID」，但不想一层层传参。

```java
// 方案一：层层传参（侵入性强）
public void a(Long userId) { b(userId); }
public void b(Long userId) { c(userId); }
public void c(Long userId) { /* 用 userId */ }

// 方案二：ThreadLocal（隐式传递）
public class UserContext {
    private static final ThreadLocal<Long> CURRENT_USER = new ThreadLocal<>();

    public static void set(Long userId) { CURRENT_USER.set(userId); }
    public static Long get() { return CURRENT_USER.get(); }
    public static void clear() { CURRENT_USER.remove(); }
}

// 使用
UserContext.set(userId);
a();   // a/b/c 里随时 UserContext.get()
```

**本质**：把「线程」当作 key 的隐式 Map。

---

## 2. 核心原理

### 2.1 结构：数据存在 `Thread` 里

```java
public class Thread implements Runnable {
    ThreadLocal.ThreadLocalMap threadLocals = null;           // 普通变量
    ThreadLocal.ThreadLocalMap inheritableThreadLocals = null; // 可继承
}

public class ThreadLocal<T> {
    public T get() {
        Thread t = Thread.currentThread();
        ThreadLocalMap map = getMap(t);      // t.threadLocals
        if (map != null) {
            ThreadLocalMap.Entry e = map.getEntry(this);   // key 是 ThreadLocal 本身
            if (e != null) return (T) e.value;
        }
        return setInitialValue();
    }

    public void set(T value) {
        Thread t = Thread.currentThread();
        ThreadLocalMap map = getMap(t);
        if (map != null) map.set(this, value);
        else createMap(t, value);
    }
}
```

**关键点**：

```
Thread 对象
  └─ threadLocals: ThreadLocalMap
       └─ Entry[] table
            ├─ Entry(key = ThreadLocalA, value = 值A)
            ├─ Entry(key = ThreadLocalB, value = 值B)
            └─ ...
```

**所以**：

- 每个线程有自己的 `ThreadLocalMap`
- Map 的 **key 是 `ThreadLocal` 对象**，**value 是线程私有的值**
- 数据生命周期跟随**线程**，不是跟随 `ThreadLocal`

### 2.2 `ThreadLocalMap` 的实现

```java
static class ThreadLocalMap {
    static class Entry extends WeakReference<ThreadLocal<?>> {
        Object value;                          // 强引用！
        Entry(ThreadLocal<?> k, Object v) {
            super(k);                          // key 是弱引用
            value = v;                         // value 是强引用
        }
    }

    private Entry[] table;
    private static final int INITIAL_CAPACITY = 16;

    // 哈希：用 ThreadLocal 的 threadLocalHashCode
    private static final int HASH_INCREMENT = 0x61c88647;   // 黄金分割数

    private static int nextHashCode() {
        return nextHashCode.getAndAdd(HASH_INCREMENT);
    }
}
```

**三个关键设计**：

1. **key 是弱引用**（`WeakReference<ThreadLocal>`）
2. **value 是强引用**
3. **哈希用「开放地址法」**（不是链表），冲突时线性探测下一个槽位

**为什么用 `0x61c88647`**：这是黄金分割数 `(√5 - 1) / 2 * 2^32`，能让哈希值均匀分布，减少冲突。

### 2.3 弱引用与内存泄漏

**引用链**：

```
Thread (强引用，线程池里长期存活)
  └─ threadLocals (ThreadLocalMap)
       └─ Entry[] table
            └─ Entry
                 ├─ key: WeakReference → ThreadLocal（弱引用）
                 └─ value: Object（强引用）
```

**两种情况**：

**情况 A：`ThreadLocal` 对象被 GC 了（外部没有强引用）**

```
ThreadLocal 对象 ──弱引用──> Entry.key = null
                              Entry.value = 大对象（强引用，无法回收）
```

**结果**：`Entry` 的 key 变成 `null`，但 value 还被 `Thread` 的 `ThreadLocalMap` 强引用着 → **内存泄漏**。

**情况 B：线程结束**

线程对象被 GC，`ThreadLocalMap` 一起被回收 → 不会泄漏。

**所以泄漏只发生在「线程长期存活」的场景**：**线程池**。

### 2.4 `ThreadLocalMap` 的自清理机制

`ThreadLocalMap` 有**探测式清理**（`expungeStaleEntry`）：

```java
// get / set / remove 时，如果发现 key == null 的 Entry，会清理它
private int expungeStaleEntry(int staleSlot) {
    Entry[] tab = table;
    int len = tab.length;

    tab[staleSlot].value = null;   // 清空 value
    tab[staleSlot] = null;         // 清空 Entry
    size--;

    // 继续向后清理，直到遇到 null 槽位
    for (int i = nextIndex(staleSlot, len); (e = tab[i]) != null; i = nextIndex(i, len)) {
        ThreadLocal<?> k = e.get();
        if (k == null) {
            e.value = null;
            tab[i] = null;
            size--;
        } else {
            // rehash：把后面的元素往前挪
        }
    }
    return i;
}
```

**但这只是「尽力而为」**：

- 只在 `get`/`set`/`remove` 时触发
- 如果某个 `ThreadLocal` 之后再也不用，它的 `Entry` 永远不会被访问 → 永远不清理

**所以必须手动 `remove()`**。

### 2.5 为什么 key 用弱引用

**如果 key 用强引用**：

```
Thread → ThreadLocalMap → Entry → key (ThreadLocal)
                                   ↑
                          即使外部不用了，也无法回收
```

**整个 `ThreadLocal` 对象都泄漏**（包括它的类加载器，可能导致类加载器泄漏）。

**用弱引用**：外部不用时，`ThreadLocal` 可以被回收，只是 value 泄漏（比整个对象泄漏好一些）。

**结论**：**弱引用只是「减轻」泄漏，不能「消除」**。真正解决靠 `remove()`。

### 2.6 `InheritableThreadLocal`（父子线程传递）

```java
public class InheritableThreadLocal<T> extends ThreadLocal<T> {
    // 在 Thread 构造时，把父线程的 inheritableThreadLocals 复制给子线程
    private static void copyInheritedThreadLocals(Thread parent, Thread child) {
        // ...
    }
}
```

**用法**：

```java
InheritableThreadLocal<String> tl = new InheritableThreadLocal<>();
tl.set("父线程的值");

new Thread(() -> {
    System.out.println(tl.get());   // "父线程的值"
}).start();
```

**致命缺陷**：**只在线程创建时复制**。**线程池里的线程是复用的，不会重新复制**。

```java
// 错误：线程池里 InheritableThreadLocal 失效
InheritableThreadLocal<String> tl = new InheritableThreadLocal<>();
tl.set("请求A");
executor.submit(() -> {
    // 第一次可能拿到 "请求A"（如果线程是新建的）
    // 之后线程复用，拿到的是上一次的值！
    System.out.println(tl.get());
});
```

**修复**：用 `TransmittableThreadLocal`（阿里 TTL）或 `TaskDecorator`。

### 2.7 `TransmittableThreadLocal`（TTL）

阿里的开源组件，解决线程池场景的传递：

```java
// Maven: com.alibaba:transmittable-thread-local
TransmittableThreadLocal<String> tl = new TransmittableThreadLocal<>();
tl.set("请求A");

Runnable task = TtlRunnable.get(() -> {
    System.out.println(tl.get());   // 正确拿到 "请求A"
});
executor.submit(task);
```

**原理**：在任务提交时**捕获**当前线程的 TTL 值，在任务执行时**回放**，执行后**恢复**。

**Spring 集成**：自定义 `TaskDecorator`。

```java
public class TtlTaskDecorator implements TaskDecorator {
    @Override
    public Runnable decorate(Runnable runnable) {
        return TtlRunnable.get(runnable);
    }
}

@Bean
public ThreadPoolTaskExecutor taskExecutor() {
    ThreadPoolTaskExecutor executor = new ThreadPoolTaskExecutor();
    executor.setTaskDecorator(new TtlTaskDecorator());
    // ...
    return executor;
}
```

---

## 3. 正确用法

### 3.1 标准模板：`try-finally` + `remove`

```java
public class UserContext {
    private static final ThreadLocal<Long> CURRENT_USER = new ThreadLocal<>();

    public static void set(Long userId) {
        CURRENT_USER.set(userId);
    }

    public static Long get() {
        return CURRENT_USER.get();
    }

    public static void clear() {
        CURRENT_USER.remove();   // 必须！
    }
}

// 使用（Web 拦截器）
public class UserInterceptor implements HandlerInterceptor {
    @Override
    public boolean preHandle(HttpServletRequest req, HttpServletResponse resp, Object handler) {
        UserContext.set(parseUserId(req));
        return true;
    }

    @Override
    public void afterCompletion(HttpServletRequest req, HttpServletResponse resp,
                                Object handler, Exception ex) {
        UserContext.clear();   // 必须！否则线程池场景泄漏
    }
}
```

### 3.2 带初始值的 `ThreadLocal`

```java
// 方式一：匿名内部类
private static final ThreadLocal<SimpleDateFormat> DATE_FORMAT =
        new ThreadLocal<SimpleDateFormat>() {
            @Override
            protected SimpleDateFormat initialValue() {
                return new SimpleDateFormat("yyyy-MM-dd HH:mm:ss");
            }
        };

// 方式二：withInitial（推荐）
private static final ThreadLocal<SimpleDateFormat> DATE_FORMAT =
        ThreadLocal.withInitial(() -> new SimpleDateFormat("yyyy-MM-dd HH:mm:ss"));
```

**注意**：`SimpleDateFormat` 不是线程安全的，用它做 `ThreadLocal` 是经典用法。**但 JDK 8+ 应该用 `DateTimeFormatter`（线程安全）**，不需要 `ThreadLocal`。

### 3.3 用 `ThreadLocal` 缓存非线程安全对象

```java
private static final ThreadLocal<StringBuilder> BUILDER =
        ThreadLocal.withInitial(() -> new StringBuilder(256));

public String build(String... parts) {
    StringBuilder sb = BUILDER.get();
    sb.setLength(0);   // 复用前清空
    for (String p : parts) sb.append(p);
    return sb.toString();
}
```

**适用**：创建成本高、可复用、非线程安全的对象。

**不适用**：对象很轻量（如 `StringBuilder`），用 `ThreadLocal` 反而增加复杂度。

### 3.4 `ThreadLocal` 做事务上下文

```java
public class TransactionContext {
    private static final ThreadLocal<Connection> CONN = new ThreadLocal<>();

    public static void begin() {
        CONN.set(DataSource.getConnection());
    }

    public static Connection get() {
        return CONN.get();
    }

    public static void commit() {
        try {
            Connection c = CONN.get();
            if (c != null) c.commit();
        } finally {
            close();
        }
    }

    private static void close() {
        try {
            Connection c = CONN.get();
            if (c != null) c.close();
        } catch (SQLException e) {
            // log
        } finally {
            CONN.remove();   // 必须
        }
    }
}
```

**这就是 Spring 的 `TransactionSynchronizationManager` 的原理**。

### 3.5 多个 `ThreadLocal` 合并成一个

```java
// 差：3 个 ThreadLocal，3 次 Map 查找
private static final ThreadLocal<Long> USER_ID = new ThreadLocal<>();
private static final ThreadLocal<String> TENANT_ID = new ThreadLocal<>();
private static final ThreadLocal<String> TRACE_ID = new ThreadLocal<>();

// 好：1 个 ThreadLocal 存上下文对象
public class RequestContext {
    final Long userId;
    final String tenantId;
    final String traceId;
    // ...
}

private static final ThreadLocal<RequestContext> CTX = new ThreadLocal<>();
```

**优势**：减少 Map 查找、减少 `Entry` 数量、一次 `remove()` 全清。

### 3.6 虚拟线程下的 `ThreadLocal`

```java
// 虚拟线程可能创建数百万个，每个都有自己的 ThreadLocalMap
// 内存开销巨大
ThreadLocal<BigObject> tl = new ThreadLocal<>();

// JDK 21 推荐：ScopedValue（预览）
static final ScopedValue<User> CURRENT_USER = ScopedValue.newInstance();

ScopedValue.where(CURRENT_USER, user).run(() -> {
    // 作用域内可见
});
// 出了作用域自动失效，无需 remove
```

**JDK 21 的 `ScopedValue`**（JEP 446，预览）是 `ThreadLocal` 的现代替代，**自动清理、不可变、支持虚拟线程**。

---

## 4. 版本对照

| 版本 | 变化 |
|---|---|
| JDK 1.2 | `ThreadLocal` 引入 |
| JDK 1.5 | `InheritableThreadLocal`（实际 1.2 就有） |
| JDK 5 | 泛型化 |
| JDK 8 | `ThreadLocal.withInitial()` |
| JDK 21 | `ScopedValue`（预览）、虚拟线程注意 `ThreadLocal` 内存 |

---

## 5. 对比与选型

### 5.1 `ThreadLocal` vs 局部变量

| | `ThreadLocal` | 局部变量 |
|---|---|---|
| 作用域 | 整个线程 | 方法内 |
| 传递 | 隐式 | 显式传参 |
| 生命周期 | 需手动清理 | 方法结束自动回收 |
| 适用 | 跨方法共享线程上下文 | 方法内临时数据 |

### 5.2 `ThreadLocal` vs `synchronized`

| | `ThreadLocal` | `synchronized` |
|---|---|---|
| 思路 | 避免共享（每线程一份） | 控制共享访问 |
| 内存 | 每线程一份（多） | 一份 |
| 性能 | 无竞争 | 有竞争 |
| 适用 | 线程私有状态 | 共享状态 |

### 5.3 `ThreadLocal` vs `InheritableThreadLocal` vs TTL

| | `ThreadLocal` | `InheritableThreadLocal` | `TransmittableThreadLocal` |
|---|---|---|---|
| 父子线程传递 | ❌ | ✅（创建时） | ✅（每次提交） |
| 线程池 | ❌ | ❌（失效） | ✅ |
| 依赖 | JDK | JDK | 阿里 TTL |
| 适用 | 单线程内 | 手动创建子线程 | 线程池 |

### 5.4 选型决策

```
需要线程上下文？
  ├─ 单线程内共享 → ThreadLocal
  ├─ 手动 new Thread 传递 → InheritableThreadLocal
  ├─ 线程池传递 → TransmittableThreadLocal（TTL）
  └─ JDK 21+ 虚拟线程 → ScopedValue（预览）
```

---

## 6. 常见坑

### 6.1 坑一：忘了 `remove()`（最致命的坑）

```java
// 错误：线程池场景下，下一个请求会拿到上一个请求的值
public void handle() {
    UserContext.set(userId);
    doWork();
    // 忘了 clear()
}

// 正确
public void handle() {
    UserContext.set(userId);
    try {
        doWork();
    } finally {
        UserContext.clear();
    }
}
```

**后果**：

1. **内存泄漏**（value 无法回收）
2. **数据串号**（下一个请求读到上一个请求的用户）

**这是生产事故的常见原因**。

### 6.2 坑二：以为 `remove()` 能清所有 `ThreadLocal`

```java
tlA.remove();   // 只清 tlA
// tlB、tlC 还在
```

每个 `ThreadLocal` 都要单独 `remove()`。

### 6.3 坑三：`ThreadLocal` 声明成非 `static`

```java
// 错误：每个实例一个 ThreadLocal，浪费内存
public class Service {
    private final ThreadLocal<Long> tl = new ThreadLocal<>();
}

// 正确：static final
public class Service {
    private static final ThreadLocal<Long> TL = new ThreadLocal<>();
}
```

**非 static 的问题**：每个 `Service` 实例都有自己的 `ThreadLocal`，同一个线程访问多个实例时，`ThreadLocalMap` 会有多个 `Entry`。

### 6.4 坑四：`ThreadLocal` 存大对象

```java
ThreadLocal<byte[]> buffer = new ThreadLocal<>();
buffer.set(new byte[10 * 1024 * 1024]);   // 10MB
// 线程池里 200 个线程 → 2GB！
```

### 6.5 坑五：`ThreadLocal` 存可变对象后跨请求复用

```java
private static final ThreadLocal<List<String>> LIST =
        ThreadLocal.withInitial(ArrayList::new);

public void handle() {
    List<String> list = LIST.get();
    list.add("x");   // 忘了 clear，下一个请求会看到 "x"
}
```

**修复**：`try-finally` 里 `LIST.remove()`，或每次 `set(new ArrayList<>())`。

### 6.6 坑六：`InheritableThreadLocal` 在线程池失效

见 2.6。**用 TTL**。

### 6.7 坑七：`ThreadLocal` + 异步任务

```java
UserContext.set(userId);
CompletableFuture.runAsync(() -> {
    UserContext.get();   // null！异步线程不是当前线程
});
```

**修复**：手动传递

```java
Long userId = UserContext.get();
CompletableFuture.runAsync(() -> {
    UserContext.set(userId);
    try { /* ... */ } finally { UserContext.clear(); }
});
```

或用 TTL 的 `TtlRunnable`。

### 6.8 坑八：`ThreadLocal` 的哈希冲突

`ThreadLocalMap` 用**开放地址法**，冲突时线性探测。`ThreadLocal` 数量多时性能下降。

**建议**：合并成一个上下文对象（见 3.5）。

### 6.9 坑九：以为 `ThreadLocal` 是「线程安全的变量」

`ThreadLocal` 只保证**每个线程有独立副本**，如果 value 本身是共享对象，仍然不安全：

```java
// 错误：所有线程的 ThreadLocal 都指向同一个对象
SharedObject shared = new SharedObject();
ThreadLocal<SharedObject> tl = ThreadLocal.withInitial(() -> shared);
```

### 6.10 坑十：Spring 的 `RequestContextHolder` 忘了清

Spring MVC 的 `RequestContextHolder` 内部用 `ThreadLocal`，**Spring 已经帮你清理**（`FrameworkServlet` 的 `finally` 里 `resetContextHolders`）。但**自定义的 `ThreadLocal` 必须自己清**。

---

## 7. 自测

### 概念问

1. `ThreadLocal` 的数据存在哪里？key 和 value 分别是什么？
2. 为什么 `Entry` 的 key 用弱引用？这会带来什么问题？

### 对比问

3. `ThreadLocal` 和 `synchronized` 的思路有什么区别？
4. `InheritableThreadLocal` 为什么在线程池里失效？

### 场景问

5. 「Web 请求里传递 userId，用 `ThreadLocal` 怎么写？」——完整代码。
6. 「线程池里 `ThreadLocal` 串号了，怎么排查和修复？」

### 参考答案要点

1. 存在 `Thread` 对象的 `threadLocals` 字段（`ThreadLocalMap`）里；key 是 `ThreadLocal` 对象（弱引用），value 是线程私有的值（强引用）。
2. 弱引用让 `ThreadLocal` 对象本身能被回收，避免整个 `ThreadLocal` 泄漏；但 value 仍被 `Thread` 强引用，导致 value 泄漏（key 为 null 的 Entry）。
3. `ThreadLocal` 是「避免共享」（每线程一份副本，空间换安全）；`synchronized` 是「控制共享」（一份数据加锁访问）。
4. `InheritableThreadLocal` 只在**线程创建时**复制父线程的值；线程池的线程是复用的，不会重新复制，所以拿到的是旧值。
5. 拦截器 `preHandle` 里 `set`，`afterCompletion` 里 `remove()`；用 `static final ThreadLocal` + `try-finally`。
6. 排查：打印 `ThreadLocal` 的值，看是否是上一个请求的数据；修复：`try-finally` 里 `remove()`，或用 TTL 处理异步传递。

---

## 8. 延伸阅读

- 上一章：原子类与 CAS
- 下一章：死锁
- 第 8 章：线程池（`ThreadLocal` 泄漏的前提）
- 第 9 卷 Spring：`TransactionSynchronizationManager`、`RequestContextHolder`
- JEP 446：Scoped Values（预览）

---

**下一章** → [第 12 章 · 死锁、活锁与线程饥饿](12-死锁.md)