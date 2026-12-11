# 附录 B · 易错点总表

> **一句话结论**：**全书 10 卷的「坑」按主题汇总到这里**。**复习时只看这一份**，每条都是「现象 → 原因 → 正确做法」。
> **用法**：① 面试前扫一遍；② 排查线上问题时按关键词搜；③ 每卷通关总表里的坑，这里做**跨卷归类**，方便看出「同一个坑在不同层反复出现」。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 本卷的「常见坑」段落在哪 | 每章第 6 节 |
| 2. 各卷的易错点总表在哪 | 每卷最后一个文件 |
| 3. 我踩过哪些坑 | 自己建一份「故障库」 |

---

## 0. 全书的「元坑」——十个反复出现的模式

> **这 10 条是「坑的母体」**。后面所有具体的坑，基本都能归到这 10 类。

| # | 元坑 | 表现 | 本质 |
|---|---|---|---|
| M1 | **默认值陷阱** | 不配就用了「不安全的默认」（`noeviction`、`acks=1`、`latest` tag、`MaxRAMPercentage=25`） | 默认值是「通用」不是「生产」 |
| M2 | **非原子操作** | 两条命令之间被打断（`SETNX`+`EXPIRE`、先查后改、check-then-act） | 缺 CAS / 缺事务 / 缺 Lua |
| M3 | **可见性缺失** | 一个线程改了，另一个看不到（无 `volatile`、无 `synchronized`、缓存没删） | 缺 happens-before |
| M4 | **超时缺失** | 没有超时 → 无限等待 → 线程池打满 → 雪崩（Feign 默认 60s、锁无 TTL、连接无 timeout） | 分布式里「不设超时 = 等待永久」 |
| M5 | **重试放大** | 多层都重试 → 3×3×3 = 27 倍 | 重试必须「只在一层」且「有退避」 |
| M6 | **资源不释放** | 连接/流/锁/`ThreadLocal` 没关（`try-with-resources` 忘了、`remove()` 忘了） | 缺 finally / 缺自动关闭 |
| M7 | **边界与精度** | 整数溢出、`float` 算钱、分页 `offset` 深翻、`>` vs `>=` | 用 `BigDecimal`、用游标分页、想清楚边界 |
| M8 | **并发修改** | 遍历中修改集合（`ConcurrentModificationException`）、`HashMap` 并发 `put` | 用并发容器 / `Iterator.remove()` |
| M9 | **配置与代码不一致** | 改了配置没生效（前缀改名、`@RefreshScope` 位置错、profile 没激活） | 配置有「加载时机」和「优先级」 |
| M10 | **监控缺失** | 出事了才发现没埋点（无 `lag` 监控、无命中率、无 GC 日志） | 「不能度量就不能运维」 |

---

## 1. 第 1 卷 · 语言基础

| # | 坑 | 正确做法 |
|---|---|---|
| 1 | `==` 比较 `String` | 比内容用 `equals()`；`==` 比引用 |
| 2 | `Integer` 缓存 -128~127 | 超出范围 `==` 为 `false`；用 `equals()` |
| 3 | `float` / `double` 算钱 | **必须 `BigDecimal`**，且用 `String` 构造 |
| 4 | `BigDecimal.equals()` 比 scale | `1.0` 与 `1.00` 不等；比值用 `compareTo()==0` |
| 5 | `BigDecimal.divide()` 除不尽 | 抛 `ArithmeticException`；必须指定 scale + RoundingMode |
| 6 | `switch` 忘 `break`（传统写法） | 用 `switch` 表达式（`->`）避免穿透 |
| 7 | 数组 `length` 与 `String.length()` | 数组是字段、String 是方法 |
| 8 | 基本类型数组默认值 | `int[]` 默认 0，`boolean[]` 默认 false |
| 9 | `char + int` 得到 `int` | `'a' + 1` 是 98，要 `(char)('a'+1)` |
| 10 | 整数除法丢小数 | `5/2 == 2`；要 `5/2.0` 或先转 double |
| 11 | `%` 对负数 | `-5 % 3 == -2`（Java 取余，不是取模） |
| 12 | `>>` 与 `>>>` | `>>` 算术右移（保符号），`>>>` 逻辑右移 |
| 13 | 移位位数超过 32/64 | `1 << 32 == 1`（只取低 5 位） |
| 14 | `var` 不能用于字段/参数 | 只能局部变量 + 必须有初始值 |
| 15 | 递归无终止条件 | `StackOverflowError` |
| 16 | 方法重载选哪个 | 编译期按「静态类型」选，不是运行时类型 |
| 17 | 可变参数传 `null` | `f((Object[]) null)` 与 `f((Object) null)` 不同 |
| 18 | `try-with-resources` 顺序 | **逆序关闭**；若 `try` 中已有主要异常，`close()` 抛出的异常会被抑制并通过 `getSuppressed()` 附加到主要异常上 |
| 19 | `finally` 里 `return` | **吞掉** try 里的异常和返回值 |
| 20 | 受检异常被 `catch` 后忽略 | 至少记日志 |

---

## 2. 第 2 卷 · 面向对象与常用类

| # | 坑 | 正确做法 |
|---|---|---|
| 21 | 重写 `equals` 不重写 `hashCode` | **必须成对重写**，否则 `HashMap` 找不到 |
| 22 | `equals` 没判 `null` 和类型 | 用 `Objects.equals()`；先 `instanceof` |
| 23 | `equals` 违反对称性 | `a.equals(b)` 与 `b.equals(a)` 必须一致 |
| 24 | `static` 方法被「重写」 | `static` 是**隐藏**不是重写，按静态类型调 |
| 25 | 构造器里调可重写方法 | 子类字段还没初始化 → **NPE** |
| 26 | `this()` 与 `super()` 同时用 | 只能有一个，且必须在第一行 |
| 27 | 父类无无参构造 | 子类必须显式 `super(...)` |
| 28 | 接口 `default` 方法冲突 | 两个接口同名 → 实现类**必须**重写 |
| 29 | 抽象类能有构造器吗 | **能**（给子类用），但不能 `new` |
| 30 | 接口字段隐式 `public static final` | 不能有实例字段 |
| 31 | `String` 拼接在循环里 | 用 `StringBuilder`（编译器只优化「单表达式」） |
| 32 | `String.intern()` 滥用 | 字符串常量池中的 `String` 对象位于堆中；无限 intern 不同字符串会占用堆并增加 GC 压力 |
| 33 | `substring` 在 JDK 6 内存泄漏 | JDK 7+ 已复制，但老代码要注意 |
| 34 | 文本块缩进规则 | 以「最小公共缩进」为准，注意结尾 `"""` 位置 |
| 35 | `Record` 是浅不可变 | 字段是引用类型时，内部仍可变 |
| 36 | `Record` 不能继承类 | 但能实现接口 |
| 37 | `SimpleDateFormat` 非线程安全 | 用 `DateTimeFormatter`（不可变） |
| 38 | `Calendar.MONTH` 从 0 开始 | 用 `LocalDate.getMonthValue()`（1 基） |
| 39 | `LocalDateTime` 无时区 | 跨时区用 `ZonedDateTime` / `Instant` |
| 40 | 日期格式化 `YYYY` vs `yyyy` | **`YYYY` 是「周所在年」**，跨年周会错 |
| 41 | 异常吞掉堆栈 | `throw new XxxException(e.getMessage())` 丢根因；要传 `e` |
| 42 | `catch (Exception e)` 一把抓 | 分类处理；至少区分「可重试」与「不可重试」 |
| 43 | 业务异常用 `RuntimeException` 还是受检 | 业务异常用**非受检**，强制调用方处理用受检 |
| 44 | `finally` 里 `close()` 抛异常 | 用 `try-with-resources` |

---

## 3. 第 3 卷 · 集合与泛型

| # | 坑 | 正确做法 |
|---|---|---|
| 45 | `ArrayList` 没指定初始容量 | 已知大小就 `new ArrayList<>(n)`，避免多次扩容 |
| 46 | `Arrays.asList()` 返回定长列表 | `add`/`remove` 抛 `UnsupportedOperationException` |
| 47 | `List.of()` 不可变 | 需要可变就 `new ArrayList<>(List.of(...))` |
| 48 | `List.of()` 不接受 `null` | 传 `null` 抛 NPE |
| 49 | `subList()` 是视图 | 改原列表会影响子列表；反之亦然 |
| 50 | 遍历中 `list.remove()` | 用 `Iterator.remove()` 或 `removeIf()` |
| 51 | `HashMap` 并发 `put` | JDK 8 可能丢数据/死循环（JDK 7 头插死循环）；用 `ConcurrentHashMap` |
| 52 | `HashMap` 的 key 可变 | 改 key 后 `hashCode` 变 → 找不到 |
| 53 | `HashMap` 初始容量算法 | 传 `n` 实际是「≥n 的最小 2 的幂」；要 `(int)(n/0.75)+1` |
| 54 | `HashMap` 树化阈值 | 链表 ≥8 且容量 ≥64 才树化 |
| 55 | `ConcurrentHashMap` 不允许 `null` | key 和 value 都不能 `null` |
| 56 | `ConcurrentHashMap` 的 `size()` 是估算 | 并发下不精确；要精确得加锁 |
| 57 | `ConcurrentHashMap` 复合操作非原子 | `get` 后 `put` 要 `computeIfAbsent` / `merge` |
| 58 | `LinkedHashMap` 的 LRU | 要重写 `removeEldestEntry` 且 `accessOrder=true` |
| 59 | `TreeMap` 的 key 必须可比较 | 否则 `ClassCastException`；或传 `Comparator` |
| 60 | `Comparator` 违反传递性 | `TimSort` 抛 `IllegalArgumentException: Comparison method violates its general contract!` |
| 61 | `Comparator` 减法溢出 | `o1 - o2` 可能溢出；用 `Integer.compare()` |
| 62 | `HashSet` 的 `equals`/`hashCode` | 同第 21 条 |
| 63 | 泛型擦除导致 `instanceof List<String>` 非法 | 只能 `instanceof List` |
| 64 | 泛型数组不能创建 | `new T[]` 非法；用 `(T[]) new Object[n]` 或 `Array.newInstance` |
| 65 | PECS 记反 | **Producer Extends, Consumer Super** |
| 66 | `List<Object>` 不是 `List<String>` 的父类 | 泛型不协变 |
| 67 | 静态方法不能用类泛型参数 | 要自己声明 `<T>` |
| 68 | 桥接方法导致反射拿到两个方法 | `isBridge()` 过滤 |
| 69 | `Collections.unmodifiableList` 是视图 | 原列表改了它也跟着改 |
| 70 | 迭代器 `forEachRemaining` 后失效 | 迭代器是一次性的 |

---

## 4. 第 4 卷 · 函数式与 Stream

| # | 坑 | 正确做法 |
|---|---|---|
| 71 | Stream 只能消费一次 | 复用会 `IllegalStateException: stream has already been operated upon or closed` |
| 72 | 中间操作不执行 | 没有终止操作 → 什么都不做 |
| 73 | `peek` 当 `forEach` 用 | `peek` 是给调试的；无终止操作时不执行 |
| 74 | Lambda 捕获的变量必须 effectively final | 要改就用数组/`AtomicInteger` |
| 75 | `parallelStream` 用错场景 | IO 密集、数据量小、有共享状态 → **更慢** |
| 76 | `parallelStream` 用公共 ForkJoinPool | 阻塞任务会拖垮全局；用自定义池 |
| 77 | `Collectors.toMap` 键重复 | 抛 `IllegalStateException`；要传 merge 函数 |
| 78 | `Collectors.toMap` value 为 `null` | **抛 NPE**（`HashMap.merge`）；用 `forEach` 手工放 |
| 79 | `Collectors.groupingBy` 下游为 `null` | 抛 NPE；先过滤 |
| 80 | `Optional.get()` 不判空 | 用 `orElse` / `orElseThrow` / `ifPresent` |
| 81 | `Optional` 当字段/参数 | 官方建议只作返回值 |
| 82 | `Optional.of(null)` | 抛 NPE；可空用 `ofNullable` |
| 83 | `orElse` 与 `orElseGet` | `orElse` **总会执行**（哪怕不为空） |
| 84 | `findFirst` 在并行流 | 保证顺序但慢；不要求顺序用 `findAny` |
| 85 | `reduce` 无初始值返回 `Optional` | 空流时为空 |
| 86 | `IntStream.range` 与 `rangeClosed` | 前者不含右端 |
| 87 | `flatMap` 与 `map` 混用 | `map` 返回 Stream 会得到 `Stream<Stream<T>>` |
| 88 | 方法引用与 Lambda 的选择 | 方法引用更短，但有重载时可能歧义 |
| 89 | `Stream.of(int[])` | 得到 `Stream<int[]>`（一个元素）；用 `Arrays.stream()` |
| 90 | `distinct()` 依赖 `equals`/`hashCode` | 自定义对象必须重写 |

---

## 5. 第 5 卷 · 并发编程

| # | 坑 | 正确做法 |
|---|---|---|
| 91 | `volatile` 保证原子性 | **只保证可见性 + 有序性**；`i++` 仍不安全 |
| 92 | `i++` 不是原子操作 | 读-改-写三步；用 `AtomicInteger` 或加锁 |
| 93 | `synchronized` 锁对象变了 | 锁的是「对象」不是「引用变量」；`String` 常量池做锁是灾难 |
| 94 | 锁 `Integer` / `String` | 缓存/常量池导致「不同业务锁同一对象」 |
| 95 | `synchronized` 锁 `this` 与锁 `Class` | 前者实例级，后者类级 |
| 96 | 锁升级不可逆 | 偏向 → 轻量 → 重量，不会降级 |
| 97 | 偏向锁在 JDK 15+ 默认关闭 | JDK 18 移除；不要依赖 |
| 98 | `wait()` 必须在 `synchronized` 内 | 否则 `IllegalMonitorStateException` |
| 99 | `wait()` 要用 `while` 不用 `if` | 防**虚假唤醒** |
| 100 | `notify()` 与 `notifyAll()` | 多个等待者时用 `notifyAll`，否则可能「信号丢失」 |
| 101 | `Thread.sleep(0)` 不是让出 | 用 `Thread.yield()` |
| 102 | `interrupt()` 不会停线程 | 只是设标志；要配合 `isInterrupted()` 或抛 `InterruptedException` |
| 103 | 吞掉 `InterruptedException` | 必须 `Thread.currentThread().interrupt()` 恢复标志 |
| 104 | 线程池用 `Executors.newFixedThreadPool` | 队列无界 → OOM；**必须手写 `ThreadPoolExecutor`** |
| 105 | 线程池队列选错 | `LinkedBlockingQueue` 无界 → 任务堆积；`SynchronousQueue` → 无排队 |
| 106 | 线程池拒绝策略默认 `AbortPolicy` | 抛异常；要考虑 `CallerRunsPolicy` 或自定义 |
| 107 | 线程池核心线程不回收 | `allowCoreThreadTimeOut(true)` 才会 |
| 108 | 线程池 `shutdown` 与 `shutdownNow` | 前者等任务完成，后者中断 |
| 109 | 线程池参数按「CPU 核数」拍 | IO 密集应更大（`N × (1 + 等待/计算)`） |
| 110 | 容器里 `Runtime.availableProcessors()` | 返回宿主机核数（JDK 8 老版本）→ 线程爆炸 |
| 111 | `ThreadLocal` 不 `remove()` | 线程池复用 → 内存泄漏 + 数据串号 |
| 112 | `InheritableThreadLocal` 在线程池失效 | 线程池线程是复用的，不会重新继承；用 TTL |
| 113 | `CompletableFuture` 用默认线程池 | 公共 `ForkJoinPool` 会被阻塞任务拖垮 |
| 114 | `CompletableFuture` 异常被吞 | 必须 `exceptionally` / `handle` / `whenComplete` |
| 115 | `CompletableFuture.allOf().join()` | `join` 不抛受检异常；任一失败要单独处理 |
| 116 | `CountDownLatch` 不能重用 | 重用要 `CyclicBarrier` 或新建 |
| 117 | `CyclicBarrier` 的 `await` 超时 | 超时会 `BrokenBarrierException` |
| 118 | `Semaphore` 不 `release` | 用 `try-finally` |
| 119 | `ReentrantLock` 不 `unlock` | 必须 `try-finally`；`lock()` 放在 `try` **外面** |
| 120 | 公平锁性能差 | 非公平吞吐更高；公平锁只在「防饥饿」时用 |
| 121 | `tryLock` 不设超时 | 用 `tryLock(timeout, unit)` |
| 122 | 死锁四条件 | 互斥、持有并等待、不可剥夺、循环等待；**打破任一即可** |
| 123 | 死锁排查 | `jstack` 找 `Found one Java-level deadlock` |
| 124 | `CAS` 的 ABA 问题 | 用 `AtomicStampedReference` |
| 125 | `CAS` 自旋开销 | 高竞争下 `LongAdder` 优于 `AtomicLong` |
| 126 | `LongAdder.sum()` 不精确 | 并发下是估算；要精确得 `sumThenReset` 后不再写 |
| 127 | 虚拟线程 `synchronized` 会 pin | JDK 21 中 `synchronized` 块内阻塞会 pin 载体线程；用 `ReentrantLock` |
| 128 | 虚拟线程池化 | **不要池化**，每个任务一个虚拟线程 |
| 129 | 虚拟线程 `ThreadLocal` 开销 | 百万虚拟线程 × ThreadLocal → 内存爆炸；用 `ScopedValue`（预览） |
| 130 | `ForkJoinPool` 的任务要「可拆分」 | 拆分不当反而更慢 |

---

## 6. 第 6 卷 · JVM 与性能

| # | 坑 | 正确做法 |
|---|---|---|
| 131 | `-Xmx` 设成物理内存 | 留出堆外/OS；容器里用 `MaxRAMPercentage` |
| 132 | 容器里 `-Xmx` 按宿主机算 | JDK 8u191+ 才感知 cgroup；老版本必须手设 |
| 133 | `OutOfMemoryError: Metaspace` | 动态生成类太多（CGLIB/反射）；调 `MaxMetaspaceSize` |
| 134 | `OutOfMemoryError: Direct buffer memory` | Netty/NIO 直接内存泄漏；`-XX:MaxDirectMemorySize` |
| 135 | `OutOfMemoryError: unable to create new native thread` | 线程数超限（`ulimit -u` / 内存不足） |
| 136 | `StackOverflowError` 调 `-Xss` | 先查递归；`-Xss` 大会减少可创建线程数 |
| 137 | 堆 dump 在生产直接 `jmap` | **会 STW**；用 `-XX:+HeapDumpOnOutOfMemoryError` 自动 dump |
| 138 | GC 日志没开 | JDK 9+ 用 `-Xlog:gc*:file=gc.log:time,uptime,level,tags` |
| 139 | `System.gc()` | 只是「建议」；`-XX:+DisableExplicitGC` 可禁 |
| 140 | 频繁 Full GC 只调堆 | 先查**内存泄漏**（老年代持续增长）；调参是治标 |
| 141 | `finalize()` 释放资源 | 不可靠、已弃用；用 `Cleaner` / `try-with-resources` |
| 142 | 强引用导致缓存不释放 | 用软/弱引用或 Caffeine |
| 143 | `ThreadLocal` 的 key 是弱引用 | value 是强引用 → 泄漏（同第 111 条） |
| 144 | 类加载器泄漏 | 容器 reload 后旧 ClassLoader 不释放（`ThreadLocal`、静态字段、JDBC 驱动） |
| 145 | 双亲委派被打破 | SPI（`Thread.currentThread().getContextClassLoader()`）、Tomcat、OSGi |
| 146 | `Class.forName` 会初始化 | `ClassLoader.loadClass` 不会 |
| 147 | 对象大小估算 | 对象头 12B（压缩指针）+ 字段 + 对齐到 8B |
| 148 | 压缩指针 `-XX:+UseCompressedOops` | 堆 < 32G 默认开；超 32G 失效 → 对象变大 |
| 149 | G1 的 `MaxGCPauseMillis` | 是「目标」不是「保证」；设太小反而频繁 GC |
| 150 | ZGC 需要大堆 | 小堆（< 4G）用 G1 更好 |
| 151 | `jstat` 的 `OU` 列 | 老年代使用量；持续上涨 = 泄漏信号 |
| 152 | `jstack` 看不到「卡在 native」 | 用 `jstack -m` 或 `pstack` |
| 153 | Arthas `trace` 影响性能 | 只 `trace` 单个方法 + 限定次数 |
| 154 | 火焰图看不懂 | 看「宽」= 耗时占比；自顶向下找「自己的代码」 |
| 155 | CPU 100% 排查 | `top -Hp` 找线程 → `printf %x` 转 16 进制 → `jstack` 搜 |

---

## 7. 第 7 卷 · 数据库

| # | 坑 | 正确做法 |
|---|---|---|
| 156 | 索引用 `LIKE '%x'` | 左模糊失效；用全文索引 / ES |
| 157 | 索引列做函数运算 | `WHERE DATE(create_time)=...` 失效；改范围查询 |
| 158 | 隐式类型转换 | `WHERE varchar_col = 123` 失效；类型要一致 |
| 159 | `OR` 连接不同列 | 可能失效；用 `UNION` |
| 160 | 联合索引不满足最左前缀 | 跳列失效（`a,c` 查不到 `a,b,c` 的 `b` 部分） |
| 161 | 范围查询后的列失效 | `a=1 AND b>2 AND c=3` 中 `c` 用不上索引 |
| 162 | `NULL` 与索引 | `IS NULL` 可用索引；`!=` 通常失效 |
| 163 | `SELECT *` | 无法覆盖索引 + 传输浪费 |
| 164 | 深分页 `LIMIT 1000000, 10` | 用「游标分页」`WHERE id > last_id LIMIT 10` |
| 165 | 索引不是越多越好 | 写放大 + 优化器选择困难；单表 ≤ 5 个 |
| 166 | 区分度低的列建索引 | 性别、状态位 → 意义不大（除非覆盖索引） |
| 167 | 事务里做远程调用 | 事务被拉长 → 锁等待 → 连接池耗尽 |
| 168 | `@Transactional` 同类调用 | 自调用不走代理 → **事务失效** |
| 169 | `@Transactional` 用在 `private` | 代理拦不到 |
| 170 | 异常被 catch 后不抛 | 事务不回滚；要 `TransactionAspectSupport.currentTransactionStatus().setRollbackOnly()` |
| 171 | 默认只回滚 `RuntimeException` | 受检异常要 `rollbackFor = Exception.class` |
| 172 | 事务里读到自己未提交的 | 正常（同事务可见） |
| 173 | 事务隔离级别与幻读 | RR 下 InnoDB 用「间隙锁」防幻读（当前读） |
| 174 | MVCC 只对「快照读」有效 | `SELECT ... FOR UPDATE` 是当前读 |
| 175 | RR 下「更新丢失」 | 用 `FOR UPDATE` 或乐观锁 `version` |
| 176 | 死锁只 `try-catch` 重试 | 先查「加锁顺序」是否一致 |
| 177 | 死锁日志 `SHOW ENGINE INNODB STATUS` | 看 `LATEST DETECTED DEADLOCK` |
| 178 | `redo log` 与 `binlog` 两阶段提交 | 保证「主从一致」；崩溃恢复看 `redo` 是否 `commit` |
| 179 | `binlog` 格式 | `ROW` 最安全（`STATEMENT` 有不确定性函数问题） |
| 180 | 主从延迟 | 读从库可能读到旧数据；「写后读」走主库 |
| 181 | 分库分表后跨库 JOIN | 不能 JOIN；做冗余 / 广播表 / 内存拼装 |
| 182 | 分片键选错 | 选「查询高频且分布均匀」的列；避免热点 |
| 183 | 全局 ID 用 `AUTO_INCREMENT` | 分表后冲突；用号段/雪花 |
| 184 | `COUNT(*)` 慢 | InnoDB 不存行数；用近似值或计数表 |
| 185 | `utf8` 不是真 UTF-8 | MySQL 的 `utf8` 是 3 字节；用 `utf8mb4` |
| 186 | 时间字段用 `varchar` | 用 `DATETIME` / `TIMESTAMP`（注意时区与 2038） |
| 187 | `DECIMAL` 与 `FLOAT` 存钱 | **必须 `DECIMAL`** |
| 188 | 大字段 `TEXT`/`BLOB` 与行溢出 | 影响查询；拆表或存 OSS |
| 189 | 连接池 `maxActive` 过大 | 数据库连接数上限（`max_connections`）被打满 |
| 190 | 连接池不测活 | 网络闪断后拿到死连接；配 `validationQuery` |

---

## 8. 第 8 卷 · 持久层 JDBC 与 MyBatis

| # | 坑 | 正确做法 |
|---|---|---|
| 191 | 字符串拼 SQL | **SQL 注入**；用 `PreparedStatement` / `#{}` |
| 192 | `#{}` 与 `${}` 混用 | `${}` 是字符串替换（可注入）；只用于表名/排序（且要白名单） |
| 193 | `PreparedStatement` 不关 | 用 `try-with-resources` |
| 194 | 批量插入循环单条 | 用 `addBatch` / `executeBatch`；或 `rewriteBatchedStatements=true` |
| 195 | 事务在 DAO 层开 | 事务边界应在 Service |
| 196 | 连接池 `maxLifetime` 大于 DB 的 `wait_timeout` | 会拿到被服务端关闭的连接 |
| 197 | HikariCP 的 `connectionTimeout` 太短 | 高负载下误判超时 |
| 198 | MyBatis 一级缓存跨 `SqlSession` | 一级缓存是 `SqlSession` 级；`Spring` 下同一事务内共享 |
| 199 | 一级缓存导致「查不到最新数据」 | 同事务内更新后再查会命中旧缓存；`flushCache` |
| 200 | 二级缓存与多表 | 跨表更新不会自动失效 → 脏数据；慎用 |
| 201 | 二级缓存需要 `Serializable` | 否则报错 |
| 202 | `resultMap` 与 `resultType` 混用 | 复杂映射用 `resultMap` |
| 203 | 驼峰映射没开 | `map-underscore-to-camel-case=true` |
| 204 | 动态 SQL `<if test="x != null and x != ''">` | 数字 0 会被判空；`Integer` 用 `!= null` |
| 205 | `<foreach>` 集合为空 | 生成 `IN ()` 语法错误；加判空 |
| 206 | `#{}` 在 `ORDER BY` 无效 | 排序字段只能用 `${}` + 白名单 |
| 207 | 批量 `foreach` 过大 | SQL 过长 / 超 `max_allowed_packet`；分批 |
| 208 | `useGeneratedKeys` 拿不到主键 | 批量插入时某些驱动不支持；用 `selectKey` |
| 209 | MyBatis-Plus 逻辑删除与唯一索引冲突 | 删除后再插入同值 → 唯一键冲突；唯一索引要带「删除标记」 |
| 210 | MyBatis-Plus `updateById` 不更新 `null` | 默认忽略 `null`；要更新用 `UpdateWrapper` |
| 211 | 分页插件没配 | `Page` 参数不生效，返回全量 |
| 212 | `@Transactional` 与 MyBatis 缓存 | 更新后清缓存 |
| 213 | `SqlSession` 线程安全 | 不是线程安全的；`SqlSessionTemplate` 才安全 |
| 214 | Mapper 接口没被扫描 | `@MapperScan` 或 `@Mapper` |
| 215 | XML 与注解混用同名方法 | 报「Mapped Statements collection already contains value」 |

---

## 9. 第 9 卷 · Web 与 Spring

| # | 坑 | 正确做法 |
|---|---|---|
| 216 | `@Autowired` 字段注入 | 用构造器注入（可测、不可变、早失败） |
| 217 | 循环依赖用字段注入「能跑」 | Boot 2.6+ 默认禁止；重构依赖方向 |
| 218 | `@Component` 与 `@Bean` 混淆 | 自己的类用 `@Component`；第三方类用 `@Bean` |
| 219 | `@Configuration` 与 `@Component` | `@Configuration` 是 `proxyBeanMethods=true`（CGLIB 保证单例） |
| 220 | `@Configuration` 类里方法互相调用 | 不代理时（`proxyBeanMethods=false`）会 new 多个实例 |
| 221 | Bean 名冲突 | 默认「类名首字母小写」；同名会覆盖（`allow-bean-definition-overriding`） |
| 222 | `@PostConstruct` 与 `afterPropertiesSet` 顺序 | `@PostConstruct` 先 |
| 223 | `BeanPostProcessor` 里注入 Bean | 会「过早初始化」；用 `ObjectProvider` 延迟 |
| 224 | AOP 同类调用失效 | 自调用不走代理；注入自身 / `AopContext.currentProxy()` |
| 225 | AOP 只对 `public` 生效 | JDK 代理只能代理接口方法；CGLIB 不能代理 `final` |
| 226 | `@Transactional` 与 AOP 顺序 | 事务切面默认 `Ordered.LOWEST_PRECEDENCE` |
| 227 | Filter 与 Interceptor 顺序 | Filter（Servlet）→ Interceptor（Spring MVC）→ AOP（方法） |
| 228 | `HandlerInterceptor` 的 `postHandle` 不执行 | 抛异常时不执行；`afterCompletion` 一定执行 |
| 229 | `@ControllerAdvice` 抓不到 Filter 异常 | Filter 在 DispatcherServlet 之前 |
| 230 | `@RequestBody` 只能读一次 | 需要重复读用 `ContentCachingRequestWrapper` |
| 231 | `@RequestParam` 与 `@PathVariable` 混 | 前者查 query/form，后者查路径 |
| 232 | `@Valid` 不生效 | 缺 `spring-boot-starter-validation`；或没加 `@Validated` 在类上（分组校验） |
| 233 | 嵌套对象校验 | 内层字段要加 `@Valid` |
| 234 | 校验异常处理 | `MethodArgumentNotValidException`（Body）/ `BindException`（Form） |
| 235 | 统一响应包装了 `String` | `HttpMessageConverter` 选错 → 返回纯文本；用 `ResponseEntity` 或配置 |
| 236 | 静态资源被拦截 | `WebMvcConfigurer.addResourceHandlers` |
| 237 | 跨域 `@CrossOrigin` 与网关重复 | 会「重复头」；只在一处配 |
| 238 | `OPTIONS` 预检失败 | 安全框架要放行 `OPTIONS` |
| 239 | Session 与 JWT 混用 | 选一种；JWT 无状态但无法「立即注销」 |
| 240 | JWT 存敏感信息 | JWT 是 Base64 不是加密；可被解码 |
| 241 | JWT 无法撤销 | 配「黑名单 + 短过期 + refresh token」 |
| 242 | `ThreadLocal` 存用户不清理 | 线程池复用 → 串号（同第 111 条） |
| 243 | 幂等只做「前端防重」 | 后端必须做（Redis / 唯一索引 / 状态机） |
| 244 | 限流用「单机内存」 | 集群要 Redis / 网关 |
| 245 | `@Async` 同类调用失效 | 同 AOP 自调用问题 |
| 246 | `@Async` 用默认线程池 | 用自定义 `ThreadPoolTaskExecutor` |
| 247 | `@Scheduled` 多实例重复执行 | 分布式环境要加锁 / 用调度中心 |
| 248 | `spring.factories` 在 Boot 3 不生效 | 改 `AutoConfiguration.imports`（见附录 A） |
| 249 | `spring.redis.*` 在 Boot 3 不生效 | 改 `spring.data.redis.*`（见附录 A） |
| 250 | `**` 在 `@GetMapping` 中间 | Boot 3 的 `PathPatternParser` 只允许在末尾 |
| 251 | Gateway 里写阻塞代码 | WebFlux 事件循环被阻塞 → 网关卡死 |
| 252 | Feign 没配超时 | 默认 60s → 下游挂了线程池打满 |
| 253 | Feign 重试 + 非幂等接口 | 重复下单；非幂等接口禁重试 |
| 254 | 没有熔断 | 一个慢服务拖垮全站 |
| 255 | TraceId 跨线程丢失 | MDC 是 ThreadLocal；用 TTL / 手动传递 |

---

## 10. 第 10 卷 · 缓存与中间件

| # | 坑 | 正确做法 |
|---|---|---|
| 256 | `keys *` 扫全库 | 阻塞主线程；用 `SCAN` |
| 257 | 大 key（10 万元素） | 单次操作阻塞；拆分/分桶 |
| 258 | 热 key | 本地缓存 + 多副本 + 读写分离 |
| 259 | 用 `String` 存对象整体更新 | 用 `Hash` 只更新字段 |
| 260 | 用 `Set` 做排行榜 | 用 `ZSet`（跳表） |
| 261 | 以为「Redis 单线程所以慢」 | 纯内存 + epoll + 无锁，10 万 QPS |
| 262 | 只开 RDB | 可能丢「最后一次快照后」的数据 |
| 263 | AOF `always` | QPS 掉到几千；用 `everysec` |
| 264 | 主从异步复制以为强一致 | 用 `WAIT` 缓解 |
| 265 | 哨兵能分片 | 哨兵只做高可用；分片用 Cluster |
| 266 | Cluster 跨 slot 多 key | `CROSSSLOT`；用 hash tag `{user1}:a` |
| 267 | 以为「过期立刻释放内存」 | 惰性 + 定期删除；可能长期占内存 |
| 268 | 默认 `noeviction` | 内存满 → 写报错；缓存场景必须改 |
| 269 | 没配 `maxmemory` | 吃满物理内存 → 被 OOM Killer 杀 |
| 270 | 缓存穿透用「空值」但不设 TTL | 数据后来存在了也查不到；TTL 1~5 分钟 |
| 271 | 布隆过滤器「能删元素」 | 标准布隆不支持删除；用计数布隆/布谷鸟 |
| 272 | 击穿互斥锁没超时 | 死锁 → 全站阻塞；`SET NX EX` |
| 273 | 雪崩只加随机 TTL | 还要防「Redis 整体挂」→ 多级缓存 + 熔断降级 |
| 274 | 雪崩时「重试」 | 重试放大流量；快速失败 + 降级 |
| 275 | 没做缓存预热 | 重启后瞬间打穿 DB |
| 276 | 「先更新 DB 再更新缓存」 | 并发下脏缓存；用「更新 DB 再删缓存」 |
| 277 | 「先删缓存再更新 DB」 | 并发下脏缓存；用延迟双删 |
| 278 | 延迟双删的延迟拍脑袋 | 延迟 > 一次读操作最长耗时（500ms~1s） |
| 279 | 强一致场景用缓存 | 缓存本质最终一致；资金类不缓存 |
| 280 | 缓存永不过期 + 主动更新 | 更新失败 → 永久脏；必须配兜底 TTL |
| 281 | `SETNX` + `EXPIRE` 两条命令 | 非原子；用 `SET key val NX EX 30` |
| 282 | 解锁不校验持有者 | 可能删别人的锁；Lua「比较 value 再删」 |
| 283 | 锁没有自动续期 | 业务超 TTL → 提前释放；看门狗 |
| 284 | 以为 RedLock 绝对安全 | 依赖时钟、无法防 GC 停顿；用 fencing token |
| 285 | 用分布式锁保证「绝对互斥」 | 锁是「效率工具」；正确性靠 DB 唯一索引/乐观锁 |
| 286 | 用 `synchronized` 做跨 JVM 锁 | 只在单 JVM 内有效 |
| 287 | 以为 MQ 保证不丢 | 生产/存储/消费三段都可能丢 |
| 288 | `sendAsync` 不检查回调 | 必须检查失败并重试 + 落库 |
| 289 | Kafka `acks=1` 就以为可靠 | 关键数据用 `acks=all` |
| 290 | 消费「先 ACK 再处理」 | 处理失败 → 消息丢；先处理成功再 ACK |
| 291 | 以为 MQ 保证顺序 | 只有单分区 + 单消费者有序 |
| 292 | 顺序消息用「全局一个队列」 | 吞吐暴跌；按业务 key 分区 |
| 293 | 消息重复消费不处理 | 至少一次 → 必须幂等 |
| 294 | 幂等只做 Redis 去重 | Redis 挂了/过期 → 重复；DB 唯一索引兜底 |
| 295 | 消费者无限重试 | 毒消息阻塞队列；最大重试 + 死信队列 |
| 296 | 没监控消费积压 | 监控 `lag` 并告警 |
| 297 | 用 MQ 做 RPC | MQ 是异步的；同步用 RPC |
| 298 | 消息体 > 1MB | 大对象存 OSS，消息只传 URL |
| 299 | `location` 优先级搞错 | `=` > `^~` > `~` > 最长前缀 > `/` |
| 300 | `proxy_pass` 带 `/` 路径错乱 | 带路径 = 替换前缀；不带 = 原样保留 |
| 301 | 不配 `keepalive` | 端口耗尽（TIME_WAIT）→ 502 |
| 302 | 配了 keepalive 但缺 `http_version 1.1` + `Connection ""` | 三行缺一不可 |
| 303 | `limit_req` 用 `$remote_addr` | 用 `$binary_remote_addr`（省内存） |
| 304 | `limit_req` 不加 `nodelay` | 突发请求排队 |
| 305 | `gzip_types` 没加 `application/json` | 默认只压 `text/html` |
| 306 | 压缩图片 | JPEG/PNG 已压缩 → 更大 |
| 307 | `add_header` 在 `location` 覆盖父块 | 子块有 `add_header` 就不再继承 |
| 308 | 以为「容器是轻量 VM」 | 是被 Namespace/Cgroups 隔离的进程 |
| 309 | `RUN` 分开写 + 后面删文件 | 删除不减小镜像；同一层删 |
| 310 | `COPY . .` 没 `.dockerignore` | 把 `.git`/`target` 打进镜像 |
| 311 | 用 `latest` tag | 不可复现；固定版本或 digest |
| 312 | JVM 不感知容器内存 | JDK 8u191 前按宿主机算堆 → OOMKilled |
| 313 | `MaxRAMPercentage=100` | 非堆无处分配 → OOMKilled；设 60~75% |
| 314 | 把 `OOMKilled` 当 `OutOfMemoryError` | 前者是内核 SIGKILL（exit 137），无 Java 异常 |
| 315 | `ENTRYPOINT` 用 shell 形式 | PID 1 是 sh，收不到 SIGTERM |
| 316 | 默认 `bridge` 按容器名访问 | 默认 bridge 无 DNS；用自定义网络 |
| 317 | 日志无 `max-size` | 撑爆磁盘 → 所有容器挂 |
| 318 | `HEALTHCHECK` 无 `start-period` | Java 启动期被判 unhealthy |
| 319 | `depends_on` 只保证启动顺序 | 用 `condition: service_healthy` |
| 320 | 容器以 root 运行 | 逃逸后是宿主机 root；用 `USER` |
| 321 | 以为「拆小就是微服务」 | 拆开引入分布式复杂度；先模块化单体 |
| 322 | 多服务共享一个 DB | 无法独立演进；Database per Service |
| 323 | 注册中心选 CP（ZK） | 选举期全站不可用；注册中心应选 AP |
| 324 | Sentinel 规则不持久化 | 重启全丢；接 Nacos |
| 325 | Liveness 检查依赖 DB | DB 一挂所有容器被重启；依赖放 Readiness |
| 326 | `@RefreshScope` 加在业务 Bean | 配置变更导致 Bean 重建 → 请求受影响 |
| 327 | Nacos 2.x 只开 8848 | 还要 9848/9849（gRPC） |
| 328 | 用物理时间戳排序事件 | 时钟漂移/回拨；用逻辑时钟 |
| 329 | 以为「CAP 三选二」 | P 必然发生；分区时在 C/A 选 |
| 330 | Raft 部署偶数节点 | 容错和「减一」一样但更贵；用奇数 |
| 331 | 雪花算法不处理时间回拨 | ID 重复；等待/抛异常/禁 NTP 回拨 |
| 332 | 雪花 workerId 手工配 | 可能重复；ZK 自动分配 |
| 333 | 以为「MQ 恰好一次」 | 至少一次 + 消费端幂等 |
| 334 | 分布式锁无 fencing token | 锁过期后旧持有者仍写 |
| 335 | 多层级都配重试 | 27 次放大 → 打爆下游 |

---

## 11. 跨卷「同一个坑」对照

> **同一个本质问题，在不同层以不同面貌出现**。看出这一点，才算真的理解。

| 本质 | 第 5 卷（并发） | 第 7 卷（DB） | 第 9 卷（Spring） | 第 10 卷（中间件） |
|---|---|---|---|---|
| **非原子操作** | `i++` 不是原子 | `SELECT` 后 `UPDATE`（丢失更新） | `@Transactional` 自调用失效 | `SETNX` + `EXPIRE` 两条命令 |
| **可见性** | 缺 `volatile` | 主从延迟读到旧数据 | 一级缓存跨请求 | 缓存与 DB 不一致 |
| **超时缺失** | `wait()` 无超时 | 长事务锁等待 | Feign 默认 60s | 锁无 TTL、连接无 timeout |
| **资源泄漏** | `ThreadLocal` 不 `remove` | 连接不关 | `ThreadLocal` 存用户不清理 | 大 key、无 `maxmemory` |
| **重试放大** | 自旋 CAS 高竞争 | 死锁重试风暴 | Feign 重试 + 非幂等 | 雪崩时重试 |
| **默认值陷阱** | 线程池无界队列 | `utf8` 不是 UTF-8 | `allow-circular-references` | `noeviction`、`acks=1`、`latest` |
| **并发修改** | `HashMap` 并发 `put` | 无 | 单例 Bean 有状态字段 | 缓存更新与读取竞争 |
| **边界** | `Integer` 缓存 127 | 深分页 `offset` | 分页参数无上限 | 大 key 单次操作阻塞 |

---

## 12. 自测：你能说出「为什么错」吗

> **通关标准**：从上面 335 条里**随机抽 30 条**，能不看答案说出「现象 → 原因 → 正确做法」，算通过。

### 抽样自测（10 条）

| # | 坑 | 你的答案 |
|---|---|---|
| 1 | 为什么 `SETNX` + `EXPIRE` 有问题 | |
| 2 | 为什么 `ThreadLocal` 在线程池里会串号 | |
| 3 | 为什么 `@Transactional` 同类调用失效 | |
| 4 | 为什么 `List.of()` 不能 `add` | |
| 5 | 为什么 `MaxRAMPercentage` 不能设 100 | |
| 6 | 为什么 `Collectors.toMap` 的 value 不能为 `null` | |
| 7 | 为什么「先删缓存再更新 DB」会脏 | |
| 8 | 为什么 Nginx 不配 keepalive 会 502 | |
| 9 | 为什么 `Comparator` 用减法会出问题 | |
| 10 | 为什么 `OOMKilled` 没有 Java 异常栈 | |

**参考答案位置**：第 1 条 → 第 10 卷第 6 章；第 2 条 → 第 5 卷第 11 章；第 3 条 → 第 9 卷第 8 章；第 4 条 → 第 3 卷第 1 章；第 5 条 → 第 10 卷第 9 章；第 6 条 → 第 4 卷第 6 章；第 7 条 → 第 10 卷第 5 章；第 8 条 → 第 10 卷第 8 章；第 9 条 → 第 3 卷第 6 章；第 10 条 → 第 10 卷第 9 章。

---

## 13. 延伸阅读

| 主题 | 去哪看 |
|---|---|
| 各卷完整坑表 | 每卷最后一个文件（`本卷通关与易错点总表`） |
| 版本迁移的坑 | **附录 A** |
| 面试追问 | **附录 C** |
| 命令与配置速查 | **附录 D** |
| 建立自己的「故障库」 | 每次线上问题记录「现象 → 排查 → 根因 → 修复」 |

---

## 本章小结

```
全书 335 条坑，归到 10 个「元坑」：

M1  默认值陷阱        —— 默认是「通用」不是「生产」
M2  非原子操作        —— 缺 CAS / 事务 / Lua
M3  可见性缺失        —— 缺 happens-before
M4  超时缺失          —— 不设超时 = 等待永久
M5  重试放大          —— 只在一层重试 + 退避
M6  资源不释放        —— try-with-resources / finally
M7  边界与精度        —— BigDecimal / 游标分页 / 边界值
M8  并发修改          —— 并发容器 / Iterator.remove
M9  配置与代码不一致  —— 加载时机 + 优先级
M10 监控缺失          —— 不能度量就不能运维

复习方法：
  ① 第一遍：按卷扫（找出自己没意识到的）
  ② 第二遍：按「元坑」扫（看出跨层的同构）
  ③ 第三遍：只扫「自己踩过的」（建个人清单）

最后一句：
  「坑表的价值不在『读』，在『对照自己』。」
  「读完觉得『我都知道』，说明你还没真踩过。」
```

---

→ 返回 [阅读指南](./00-阅读指南.md)