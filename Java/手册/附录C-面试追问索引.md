# 附录 C · 面试追问索引

> **一句话结论**：**面试的胜负不在「第一问答对」，在「第二问、第三问能不能接住」**。本附录把全书知识点整理成**追问链**——每个主题都是一条「A → 那 B 呢 → 那 C 呢」的路径，答到第几层，就是你的真实水平。
> **用法**：① 准备面试时**按链自问自答**（不是背单题）；② 面试中被追问时，**判断对方在探哪一层**；③ 答不上时知道「缺的是哪一卷」。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 你能把一个知识点讲出「三层」吗 | 本附录 §0 |
| 2. 你知道面试官为什么追问吗 | 本附录 §0 |
| 3. 你有没有「答不上就停住」的经历 | 本附录 §0 |

---

## 0. 追问的四个层级（先理解规则）

> **面试官追问，不是在为难你，是在「探边界」**。他要知道你的知识是「背的」还是「懂的」。

| 层级 | 面试官在问什么 | 你的回答应该 |
|---|---|---|
| **L1 · 是什么** | 定义、概念 | 一句话准确说出 |
| **L2 · 为什么** | 原理、设计动机 | 说出「没有它会怎样」 |
| **L3 · 怎么做** | 实现、参数、代码 | 说出「关键步骤 + 关键参数」 |
| **L4 · 什么时候不行** | 边界、失效、对比 | **说出「它的缺陷 + 替代方案」** |

**⚠️ 大部分候选人卡在 L3→L4 之间**。**L4 才是「高级/资深」的分水岭**——因为 L4 是「踩过坑」的证据。

**回答模板（L4）**：

```
「它能解决 X，但在 Y 情况下会失效，因为 Z。
 所以生产上通常配 W 兜底，或者干脆换成 V。」
```

---

## 1. Java 基础（第 1~4 卷）

### 1.1 `String` 追问链

```
Q1: String 为什么不可变？
  → final 类 + final char[]/byte[] + 所有「修改」方法返回新对象

Q2: 不可变有什么好处？
  → ① 线程安全（无需同步）② 可缓存 hashCode ③ 常量池复用 ④ 安全（作为参数不被改）

Q3: 那字符串拼接怎么办？
  → 少量用 +（编译器优化成 StringBuilder）；循环里必须显式 StringBuilder

Q4: 为什么循环里 + 不行？
  → 每次 + 都 new 一个 StringBuilder + new 一个 String → O(n²) 的对象创建

Q5: StringBuilder 和 StringBuffer 区别？
  → 前者非线程安全（快），后者 synchronized（慢，已基本不用）

Q6: 那 JDK 9 之后 String 底层改了什么？
  → char[] → byte[] + coder 字段（Latin-1 用 1 字节/字符，省一半内存）

Q7: 常量池在哪？
  → JDK 7 之前在永久代，JDK 8+ 在堆里（所以可以被 GC）

Q8: intern() 有什么用？有什么风险？
  → 返回字符串常量池中的规范引用；池中的 String 对象位于堆中，无限 intern 不同字符串会占用堆并增加 GC 压力

Q9: 那什么时候该用 intern()？
  → 大量重复字符串（如枚举值、状态码）且数量有限；必须有上界
```

**卡在哪层 → 看哪**：L1~L2 → 第 2 卷第 6 章；L3~L4 → 第 2 卷第 6、7 章。

### 1.2 `equals` / `hashCode` 追问链

```
Q1: 为什么重写 equals 必须重写 hashCode？
  → HashMap 先用 hashCode 定位桶，再用 equals 比较；hashCode 不一致 → 两个「相等」的对象落在不同桶

Q2: 只重写 hashCode 不重写 equals 呢？
  → 两个「不相等」的对象可能落同一桶，但 equals 返回 false → 都能存进去（只是性能差）

Q3: hashCode 可以返回常量吗？
  → 可以，但所有元素挤一个桶 → 退化成链表 → O(n)

Q4: 为什么用 31 作为乘数？
  → ① 奇素数（减少碰撞）② 31 * i 可优化成 (i << 5) - i ③ 经验值，实测分布好

Q5: HashMap 的 hash 函数为什么还要 ^ (h >>> 16)？
  → 让高位参与运算（因为桶下标只取低位），减少碰撞

Q6: 那如果 key 是可变对象呢？
  → 改 key 后 hashCode 变 → 找不到；key 必须不可变（或用不可变字段做 key）

Q7: 两个对象 equals 相等，hashCode 必须相等吗？
  → 必须（契约）；反之不要求（hashCode 相等可以不 equals）
```

### 1.3 泛型追问链

```
Q1: 泛型擦除是什么？
  → 编译后类型参数被擦成「上界」（默认 Object），运行时不存在 List<String> 和 List<Integer> 的区别

Q2: 为什么 Java 要擦除？
  → 向后兼容（JDK 5 之前已有大量集合代码）；代价是运行时拿不到泛型信息

Q3: 擦除带来什么问题？
  → ① 不能 new T[] ② 不能 instanceof List<String> ③ 不能重载 f(List<String>) / f(List<Integer>) ④ 静态成员不能用 T

Q4: 那怎么在运行时拿到泛型？
  → ① 通过「子类继承带泛型的父类」+ 反射 getGenericSuperclass（Spring 就是这么干的）② 显式传 Class<T>

Q5: PECS 是什么？
  → Producer Extends, Consumer Super：只读用 ? extends T，只写用 ? super T

Q6: 为什么 List<Object> 不是 List<String> 的父类？
  → 泛型不协变；如果可以，就能往 List<String> 里塞 Object 了

Q7: 那 List<? extends Number> 能 add 吗？
  → 不能（除了 null）；因为编译器不知道实际是 List<Integer> 还是 List<Double>

Q8: 桥接方法是什么？
  → 泛型类被继承并指定具体类型时，编译器生成「桥接方法」保证多态；反射会看到两个方法，用 isBridge() 过滤
```

### 1.4 Stream 追问链

```
Q1: Stream 和集合的区别？
  → 集合是「数据」，Stream 是「计算」；Stream 不存储、不修改源、惰性求值、只能消费一次

Q2: 惰性求值是什么意思？
  → 中间操作只是「记下要做什么」，终止操作才真正执行

Q3: 那 peek 为什么有时候不执行？
  → peek 是中间操作；没有终止操作就不执行；且 JDK 9+ 对「能优化掉的 peek」可能跳过

Q4: parallelStream 一定更快吗？
  → 不。数据量小、IO 密集、有共享状态、任务不可拆分 → 更慢

Q5: parallelStream 用什么线程池？
  → 公共 ForkJoinPool.commonPool()（大小 = CPU 核数 - 1）；阻塞任务会拖垮全局

Q6: 那怎么用自定义池？
  → 把任务提交到自定义 ForkJoinPool 再执行 stream（技巧性写法，不推荐滥用）

Q7: Collectors.toMap 有什么坑？
  → ① key 重复抛 IllegalStateException（要传 merge）② value 为 null 抛 NPE（HashMap.merge 的限制）

Q8: 为什么 value 为 null 会 NPE？
  → toMap 内部用 map.merge()，而 merge 对 null value 抛 NPE
```

---

## 2. 并发编程（第 5 卷）

### 2.1 `volatile` 追问链

```
Q1: volatile 保证什么？
  → 可见性 + 有序性（禁止重排序），不保证原子性

Q2: 可见性怎么实现的？
  → 写：StoreStore 屏障 + 强制刷回主存；读：LoadLoad 屏障 + 强制从主存读

Q3: 为什么 i++ 用 volatile 不安全？
  → i++ 是「读-改-写」三步，volatile 只保证每步看到最新值，不保证三步整体原子

Q4: 那什么场景 volatile 够用？
  → ① 状态标志位（boolean flag）② 一次性发布（双重检查锁定的 instance）③ 独立写入不依赖当前值

Q5: DCL 单例为什么需要 volatile？
  → 防止「指令重排」导致其他线程拿到「未初始化完成」的对象（分配内存 → 赋值引用 → 初始化，2 和 3 可能重排）

Q6: volatile 和 synchronized 区别？
  → volatile 轻量（无锁、不阻塞）、只保证可见性+有序性；synchronized 保证三者（原子+可见+有序）但阻塞

Q7: volatile 数组呢？
  → 只保证「数组引用」的可见性，不保证「数组元素」的可见性
```

### 2.2 `synchronized` 追问链

```
Q1: synchronized 锁的是什么？
  → 对象（实例方法锁 this，静态方法锁 Class，代码块锁指定对象）

Q2: 锁信息存在哪？
  → 对象头的 Mark Word

Q3: 锁升级过程？
  → 无锁 → 偏向锁 → 轻量级锁（CAS 自旋）→ 重量级锁（OS 互斥量）

Q4: 为什么要有偏向锁？
  → 大多数场景「同一个线程反复进入」，偏向锁只需在 Mark Word 记线程 ID，无 CAS 开销

Q5: 偏向锁现在还用吗？
  → JDK 15 默认关闭，JDK 18 移除；因为「撤销偏向」的成本高，且现代应用竞争多

Q6: 锁能降级吗？
  → 不能（HotSpot 实现上不降级）

Q7: synchronized 和 ReentrantLock 区别？
  → ① 前者 JVM 实现（自动释放），后者 JDK 实现（手动 unlock）② 后者支持公平锁、可中断、超时、多条件队列

Q8: 为什么 ReentrantLock 的 lock() 要放在 try 外面？
  → 如果 lock() 抛异常（如中断），finally 里的 unlock() 会抛 IllegalMonitorStateException，掩盖原异常
```

### 2.3 线程池追问链

```
Q1: 线程池 7 个参数？
  → corePoolSize、maximumPoolSize、keepAliveTime、unit、workQueue、threadFactory、handler

Q2: 任务提交后的流程？
  → 核心线程未满 → 建核心线程；核心满 → 入队；队列满 → 建非核心；非核心也满 → 拒绝策略

Q3: 为什么阿里规约禁止 Executors？
  → newFixedThreadPool / newSingleThreadExecutor 用无界队列 → 任务堆积 → OOM；newCachedThreadPool 的 maximumPoolSize 是 Integer.MAX_VALUE → 线程爆炸

Q4: 队列怎么选？
  → ArrayBlockingQueue（有界，推荐）/ LinkedBlockingQueue（要指定容量）/ SynchronousQueue（不排队，直接交给线程）/ PriorityBlockingQueue（优先级）

Q5: 拒绝策略有哪些？
  → AbortPolicy（抛异常，默认）、CallerRunsPolicy（调用线程执行，天然限流）、DiscardPolicy（静默丢）、DiscardOldestPolicy（丢最老的）

Q6: 线程数怎么定？
  → CPU 密集：N+1；IO 密集：N × (1 + 等待时间/计算时间)；最终要压测

Q7: 容器里 availableProcessors() 准吗？
  → JDK 8u191+ 感知 cgroup；更早版本返回宿主机核数 → 线程爆炸

Q8: 线程池怎么监控？
  → getActiveCount / getQueue().size() / getCompletedTaskCount；配 Micrometer

Q9: 线程池怎么优雅关闭？
  → shutdown()（不接新任务，等已提交的完成）→ awaitTermination → 超时则 shutdownNow()
```

### 2.4 `ThreadLocal` 追问链

```
Q1: ThreadLocal 原理？
  → 每个 Thread 有一个 ThreadLocalMap，key 是 ThreadLocal 的弱引用，value 是强引用

Q2: 为什么要用弱引用做 key？
  → ThreadLocal 对象没外部引用时可被 GC，避免 key 泄漏

Q3: 那 value 为什么还会泄漏？
  → key 被 GC 后变成 null，但 value 仍被 Entry 强引用 → 无法访问也无法回收 → 泄漏

Q4: 怎么避免？
  → 用完必须 remove()（在 finally 里）

Q5: 线程池里不 remove 会怎样？
  → ① 内存泄漏 ② 更严重：**数据串号**（下一个任务拿到上一个任务的用户信息）

Q6: InheritableThreadLocal 有什么用？
  → 子线程继承父线程的值（创建时复制）

Q7: 为什么在线程池里 InheritableThreadLocal 失效？
  → 线程池的线程是「复用」的，创建时继承一次，之后不再继承

Q8: 那异步场景怎么传上下文？
  → 阿里 TTL（TransmittableThreadLocal）：包装 Runnable/Callable，在提交和执行的边界做「复制-回放-恢复」

Q9: MDC 的 TraceId 为什么会丢？
  → MDC 底层是 ThreadLocal；跨线程（线程池/CompletableFuture）就丢；用 TTL 或手动传递
```

### 2.5 虚拟线程追问链（JDK 21）

```
Q1: 虚拟线程是什么？
  → JVM 调度的轻量线程，不绑定 OS 线程；阻塞时自动「卸载」载体线程

Q2: 和平台线程的区别？
  → 平台线程 1:1 映射 OS 线程（MB 级栈）；虚拟线程 M:N（KB 级，可百万级）

Q3: 适合什么场景？
  → IO 密集（HTTP 调用、DB 查询）；不适合 CPU 密集

Q4: 需要池化吗？
  → **不需要**，每个任务 new 一个；池化反而失去意义

Q5: 有什么坑？
  → ① synchronized 块内阻塞会 pin 载体线程（用 ReentrantLock）② ThreadLocal 百万实例 → 内存爆炸（用 ScopedValue）③ 老库用 native/线程本地存储可能不兼容

Q6: 那线程池还有用吗？
  → 有，但角色变了：从「限制并发数」变成「限制对下游的压力」（信号量/限流器）
```

---

## 3. JVM（第 6 卷）

### 3.1 内存与 GC 追问链

```
Q1: JVM 内存区域？
  → 线程私有：程序计数器、虚拟机栈、本地方法栈；线程共享：堆、方法区（Metaspace）

Q2: 堆怎么分代？
  → 新生代（Eden + 2×Survivor，默认 8:1:1）+ 老年代

Q3: 对象什么时候进老年代？
  → ① 年龄达阈值（默认 15）② 大对象直接进（-XX:PretenureSizeThreshold）③ 动态年龄判定（Survivor 中同龄对象总和 > 一半）④ 空间分配担保

Q4: 为什么分代？
  → 弱分代假说：绝大多数对象朝生夕死 → 新生代用复制算法（快），老年代用标记-整理

Q5: Minor GC / Major GC / Full GC 区别？
  → Minor 只扫新生代；Major 扫老年代（CMS 特有说法）；Full 扫全堆 + Metaspace

Q6: 什么触发 Full GC？
  → ① 老年代空间不足 ② Metaspace 不足 ③ 显式 System.gc() ④ 空间分配担保失败 ⑤ CMS concurrent mode failure

Q7: G1 和 CMS 区别？
  → G1 分 Region、可预测停顿（MaxGCPauseMillis）、标记-整理（无碎片）；CMS 是标记-清除（有碎片）、已废弃

Q8: G1 的「可预测停顿」怎么做到？
  → 维护每个 Region 的「回收价值」（垃圾占比/回收耗时），按「收益优先」挑选 Region 组成回收集合

Q9: ZGC 为什么能做到 < 1ms？
  → 染色指针 + 读屏障 + 并发标记/转移/重定位，几乎所有工作都并发

Q10: 什么时候选 ZGC？
  → 大堆（> 16G）+ 低延迟要求；小堆用 G1 更好（ZGC 有固定开销）
```

### 3.2 线上排查追问链

```
Q1: CPU 100% 怎么排查？
  → top -Hp 找最忙线程 → printf %x 转 16 进制 → jstack 搜 nid → 看栈

Q2: 如果是 GC 线程占满 CPU？
  → 看 jstat -gcutil，老年代接近 100% → 内存泄漏或堆太小

Q3: 内存溢出怎么排查？
  → ① 看 OOM 类型（Java heap / Metaspace / Direct buffer / unable to create native thread）② 有 dump 用 MAT ③ 没 dump 就 -XX:+HeapDumpOnOutOfMemoryError

Q4: 怎么判断是「泄漏」还是「不够」？
  → Full GC 后老年代仍持续上涨 → 泄漏；Full GC 后能降下来 → 不够

Q5: 接口变慢但 CPU 不高？
  → ① 锁等待（jstack 看 BLOCKED）② IO 等待（DB/下游/磁盘）③ GC 停顿（看 GC 日志）④ 线程池排队（看队列长度）

Q6: 怎么定位「哪个方法慢」？
  → Arthas trace（单次调用链路）/ async-profiler 火焰图（整体热点）

Q7: Arthas trace 会影响性能吗？
  → 会；只 trace 单个方法 + 限定次数（-n）；生产慎用

Q8: 火焰图怎么看？
  → 横轴是「采样占比」（宽 = 耗时多），纵轴是调用栈；找「自己的代码」里最宽的那块
```

---

## 4. 数据库（第 7 卷）

### 4.1 索引追问链

```
Q1: 为什么用 B+ 树不用 B 树？
  → ① 非叶子节点不存数据 → 同样磁盘页能存更多索引项 → 树更矮（3~4 层）② 叶子节点链表 → 范围查询快

Q2: 为什么不用红黑树/哈希？
  → 红黑树太高（磁盘 IO 多）；哈希不支持范围查询

Q3: 聚簇索引和二级索引区别？
  → 聚簇索引叶子存「整行数据」；二级索引叶子存「主键值」→ 需要「回表」

Q4: 什么是覆盖索引？
  → 查询的列全在索引里 → 不用回表；EXPLAIN 的 Extra 显示 Using index

Q5: 什么是最左前缀？
  → 联合索引 (a,b,c)：能用到 a / a,b / a,b,c；不能跳过 a 直接用 b

Q6: 为什么范围查询后面的列用不上索引？
  → 范围查询后，后面的列在索引里「局部有序」而非「全局有序」，无法二分

Q7: 索引失效的常见情况？
  → ① 左模糊 LIKE '%x' ② 列上做函数/运算 ③ 隐式类型转换 ④ OR 连接不同列 ⑤ 不满足最左前缀 ⑥ 区分度太低（优化器放弃）

Q8: 为什么「区分度低」会失效？
  → 优化器估算「走索引 + 回表」比「全表扫」更贵 → 放弃索引

Q9: 索引越多越好吗？
  → 不是。写放大（每次写要维护所有索引）+ 占用空间 + 优化器选择困难；单表 ≤ 5 个

Q10: 为什么建议用自增主键？
  → ① 顺序插入 → 减少页分裂 ② 二级索引存主键 → 主键越小索引越小
```

### 4.2 事务与 MVCC 追问链

```
Q1: 事务的 ACID 怎么保证？
  → A：undo log（回滚）；C：约束 + 业务；I：锁 + MVCC；D：redo log（崩溃恢复）

Q2: MVCC 是什么？
  → 多版本并发控制：读操作读「快照」，不加锁；写操作产生新版本

Q3: MVCC 怎么实现？
  → ① 隐藏字段（trx_id、roll_pointer）② undo log 版本链 ③ ReadView（活跃事务列表）

Q4: ReadView 什么时候生成？
  → RC：每次 SELECT 都生成；RR：第一次 SELECT 生成，之后复用

Q5: 这怎么解释 RC 有幻读、RR 没有？
  → RC 每次读都是新快照 → 能看到别人提交的插入 → 幻读；RR 复用快照 → 看不到

Q6: RR 完全没幻读吗？
  → 快照读没幻读；**当前读**（FOR UPDATE / UPDATE）有幻读，靠「间隙锁」防

Q7: 间隙锁是什么？
  → 锁住「索引记录之间的间隙」，防止其他事务在间隙中插入

Q8: 间隙锁有什么代价？
  → 并发度下降 + 更容易死锁

Q9: 什么情况下间隙锁会失效？
  → ① RC 隔离级别下没有间隙锁 ② 查询没走索引 → 锁全表

Q10: 死锁怎么排查？
  → SHOW ENGINE INNODB STATUS 看 LATEST DETECTED DEADLOCK；先看「加锁顺序」是否不一致
```

### 4.3 主从与分库分表追问链

```
Q1: 主从复制的流程？
  → 主库写 binlog → 从库 IO 线程拉取写 relay log → SQL 线程重放

Q2: 主从延迟的原因？
  → ① 从库单线程重放（老版本）② 大事务 ③ 从库压力大 ④ 网络

Q3: 怎么解决「写后读」读到旧数据？
  → ① 写后一段时间内强制走主库 ② 用 GTID 判断是否追上 ③ 半同步复制

Q4: 半同步复制能完全解决吗？
  → 不能；只保证「至少一个从库收到」，不保证「已重放」

Q5: 分库分表怎么分？
  → 水平（按行拆，分片键 hash/range）+ 垂直（按列拆，冷热分离）

Q6: 分片键怎么选？
  → ① 查询高频 ② 分布均匀（防热点）③ 尽量让「一次查询只落一个分片」

Q7: 分表后跨分片查询怎么办？
  → ① 冗余字段（空间换时间）② 广播表（小表全量复制）③ 内存拼装 ④ ES 做查询

Q8: 分表后全局 ID 怎么办？
  → 号段模式（推荐，不依赖时钟）/ 雪花（注意时间回拨）/ UUID（无序，不推荐做主键）

Q9: 分表后事务怎么办？
  → ① 尽量让「一个事务只操作一个分片」② 分布式事务（Seata/Saga）③ 最终一致（消息表）
```

---

## 5. Web 与 Spring（第 9 卷）

### 5.1 IoC 与循环依赖追问链

```
Q1: Bean 的生命周期？
  → 实例化 → 属性填充 → Aware 回调 → BeanPostProcessor.before → @PostConstruct / afterPropertiesSet / init-method → BeanPostProcessor.after（AOP 代理在这里）→ 使用 → @PreDestroy / destroy

Q2: 三级缓存是什么？
  → singletonObjects（成品）、earlySingletonObjects（半成品）、singletonFactories（ObjectFactory）

Q3: 为什么需要三级而不是两级？
  → 三级缓存里的 ObjectFactory 是为了「延迟生成代理」；如果只两级，就得「提前创建代理」→ 破坏 AOP 的正常时机

Q4: 构造器注入能解决循环依赖吗？
  → 不能；因为「实例化」阶段就需要依赖，还没到「属性填充」→ 没有半成品可暴露

Q5: prototype 作用域能解决吗？
  → 不能；Spring 不为 prototype 缓存半成品

Q6: Boot 2.6+ 为什么默认禁止循环依赖？
  → 循环依赖是「设计问题」；Spring 希望暴露问题而不是默默兜底

Q7: 那怎么解决？
  → ① 重构依赖方向（抽第三方）② @Lazy（注入代理，延迟解析）③ setter 注入（不推荐）
```

### 5.2 AOP 追问链

```
Q1: AOP 的两种代理？
  → JDK 动态代理（基于接口，Proxy + InvocationHandler）；CGLIB（基于继承，生成子类）

Q2: Spring 怎么选？
  → 有接口默认 JDK；Boot 2.x 起默认 CGLIB（proxyTargetClass=true）

Q3: CGLIB 的限制？
  → 不能代理 final 类 / final 方法 / private 方法

Q4: 为什么自调用 AOP 失效？
  → 自调用走的是「this」，不是代理对象 → 不经过拦截器链

Q5: 怎么解决？
  → ① 注入自身（@Lazy 避免循环）② AopContext.currentProxy()（需 exposeProxy=true）③ 拆到另一个 Bean

Q6: AOP 和 Filter/Interceptor 的顺序？
  → Filter（Servlet 层）→ DispatcherServlet → Interceptor（preHandle）→ Controller → AOP（方法调用）→ Interceptor（postHandle）→ 视图 → afterCompletion

Q7: 为什么 Filter 抛异常 @ControllerAdvice 抓不到？
  → Filter 在 DispatcherServlet 之前，异常还没进入 Spring MVC 的处理链

Q8: 多个 AOP 切面怎么排序？
  → @Order / Ordered / PriorityOrdered；数值越小越先执行（进入时），退出时反过来
```

### 5.3 事务追问链

```
Q1: @Transactional 的原理？
  → AOP 代理 + TransactionInterceptor；方法前后开启/提交/回滚事务

Q2: 什么情况下失效？
  → ① 自调用 ② private/final/static 方法 ③ 异常被吞 ④ 非 RuntimeException 默认不回滚 ⑤ 类没被 Spring 管理 ⑥ 多线程（事务绑定 ThreadLocal）

Q3: 传播行为有哪几种？
  → REQUIRED（默认，有则加入无则新建）、REQUIRES_NEW（挂起当前，新建）、NESTED（嵌套，savepoint）、SUPPORTS、NOT_SUPPORTED、MANDATORY、NEVER

Q4: REQUIRED 和 REQUIRES_NEW 的区别？
  → 前者共用事务（一起回滚）；后者独立事务（内层回滚不影响外层，但要注意连接池占用）

Q5: NESTED 和 REQUIRES_NEW 区别？
  → NESTED 是同一个物理事务的 savepoint（外层回滚内层也回滚）；REQUIRES_NEW 是两个物理事务

Q6: 事务里做远程调用有什么问题？
  → 事务被拉长 → 锁等待 → 连接池耗尽；应该「事务外调用」或「异步 + 补偿」

Q7: 事务和缓存的顺序？
  → 先提交事务，再删缓存（否则可能删了又被旧值写回）
```

### 5.4 Spring Boot 追问链

```
Q1: @SpringBootApplication 做了什么？
  → @SpringBootConfiguration + @EnableAutoConfiguration + @ComponentScan

Q2: 自动配置的原理？
  → @EnableAutoConfiguration 导入 AutoConfigurationImportSelector → 读取 AutoConfiguration.imports（2.7+）→ 按 @ConditionalOnXxx 过滤 → 注册 Bean

Q3: 条件注解有哪些？
  → @ConditionalOnClass / OnMissingClass / OnBean / OnMissingBean / OnProperty / OnWebApplication / OnExpression

Q4: 为什么自定义 starter 要加 @ConditionalOnMissingBean？
  → 让用户能覆盖默认配置

Q5: spring.factories 和 AutoConfiguration.imports 区别？
  → 前者通用 SPI（一个文件装所有扩展点，加载慢）；后者专用（一行一个类名，只装自动配置）；Boot 2.7 引入，3.0 移除前者中的自动配置键

Q6: 配置加载优先级？
  → 命令行 > 环境变量 > application-{profile}.yml > application.yml > @PropertySource > 默认值

Q7: 怎么在启动时做校验？
  → ApplicationRunner / CommandLineRunner（ApplicationRunner 拿 ApplicationArguments）

Q8: 启动慢怎么排查？
  → --debug 看 CONDITIONS EVALUATION REPORT / 用 spring-boot-startup 的 ApplicationStartup 埋点
```

---

## 6. 缓存与中间件（第 10 卷）

### 6.1 Redis 追问链

```
Q1: Redis 为什么快？
  → 纯内存 + epoll 多路复用 + 单线程无锁 + 高效数据结构（跳表/压缩列表/intset）

Q2: 单线程不会成为瓶颈吗？
  → 命令执行是单线程（避免锁竞争），网络 IO 在 6.0+ 是多线程；瓶颈在「网络带宽」和「大 key」

Q3: 那为什么不用多线程执行命令？
  → 多线程要加锁，锁竞争 + 上下文切换的开销 > 并行收益

Q4: RDB 和 AOF 怎么选？
  → 都要（混合持久化）；RDB 做备份/主从全量同步，AOF 保「最多丢 1 秒」

Q5: AOF 重写是什么？
  → BGREWRITEAOF：fork 子进程，按「当前数据状态」生成最小命令集

Q6: fork 会阻塞吗？
  → fork 本身短暂阻塞（复制页表）；之后靠 COW（写时复制），但如果写入量大 → 内存翻倍

Q7: 过期 key 怎么删？
  → 惰性删除（访问时判断）+ 定期删除（每秒 10 次，每次抽样 20 个）

Q8: 内存满了怎么办？
  → 配 maxmemory + 淘汰策略；缓存场景用 allkeys-lru / allkeys-lfu

Q9: LRU 和 LFU 区别？
  → LRU 看「最近访问时间」（偶发批量扫描会污染）；LFU 看「访问频次」（更适合热点）

Q10: Redis 的 LRU 是精确的吗？
  → 不是，是「近似 LRU」（采样 5 个，淘汰最久未用的）
```

### 6.2 缓存三大问题追问链

```
Q1: 穿透、击穿、雪崩的区别？
  → 穿透：查「不存在」的数据；击穿：单个热点 key 过期；雪崩：大量 key 同时过期或 Redis 挂

Q2: 穿透怎么解？
  → ① 空值缓存（短 TTL 1~5 分钟）② 布隆过滤器 ③ 参数校验

Q3: 布隆过滤器的原理？
  → 多个 hash 函数映射到位数组；全为 1 才「可能存在」；有假阳性无假阴性

Q4: 布隆过滤器能删元素吗？
  → 标准版不能（多个元素共享 bit 位）；用计数布隆或布谷鸟过滤器

Q5: 击穿怎么解？
  → ① 互斥锁（SET NX EX，只让一个线程重建）② 逻辑过期（返回旧值 + 异步刷新）

Q6: 互斥锁要注意什么？
  → ① 锁必须超时 ② 拿到锁后二次检查缓存 ③ 锁粒度按 key

Q7: 逻辑过期要注意什么？
  → 必须真的异步（线程池）；且要防「多个线程同时触发刷新」（用锁或 CAS）

Q8: 雪崩怎么解？
  → ① 随机 TTL ② 多级缓存 ③ 熔断降级 ④ 缓存预热 ⑤ Redis 高可用（哨兵/Cluster）

Q9: 雪崩时能重试吗？
  → 不能；重试放大流量；应该「快速失败 + 降级」
```

### 6.3 缓存一致性追问链

```
Q1: 缓存和 DB 怎么保证一致？
  → Cache Aside（读：先缓存后 DB 回填；写：先更新 DB 再删缓存）+ 延迟双删 + 兜底 TTL

Q2: 为什么是「删缓存」不是「更新缓存」？
  → ① 更新有并发覆盖问题 ② 写多读少时是白更新 ③ 删除更简单，按需重建

Q3: 「先更新 DB 再删缓存」还有什么问题？
  → 极小概率：读请求在「删除后、DB 提交前」读到旧值并写回缓存

Q4: 延迟双删的延迟怎么定？
  → 延迟 > 一次读操作的最长耗时（含查 DB + 写缓存），通常 500ms~1s

Q5: 延迟双删能 100% 保证吗？
  → 不能；只是把概率降到极低；强一致场景不要用缓存

Q6: 还有什么方案？
  → ① MQ 异步删（要保证 MQ 可靠）② binlog 订阅（Canal，按主键 hash 保序）

Q7: 强一致场景怎么办？
  → 不缓存，或「读写都走 DB」，或「缓存只做只读副本 + 定期全量刷新」
```

### 6.4 分布式锁追问链

```
Q1: 分布式锁的四个条件？
  → 互斥、防死锁（TTL）、防误删（value 校验）、可重入（可选）

Q2: SETNX + EXPIRE 有什么问题？
  → 非原子；SETNX 成功后崩溃 → 死锁；用 SET key val NX EX 30

Q3: 解锁怎么防误删？
  → Lua 脚本「比较 value 再 del」

Q4: 锁过期了业务没完怎么办？
  → 看门狗自动续期（Redisson 默认每 10s 续到 30s）

Q5: 看门狗在什么情况下失效？
  → 客户端进程崩溃（定时任务停了 → 锁自然过期，这是「正确」行为）；或 GC 停顿超过 TTL

Q6: RedLock 可靠吗？
  → 有争议（Martin Kleppmann vs antirez）；依赖时钟、无法防 GC 停顿；关键场景用 fencing token

Q7: fencing token 是什么？
  → 每次加锁返回一个递增的 token；写操作带上 token，存储层拒绝「旧 token」的写

Q8: 分布式锁能保证绝对互斥吗？
  → 不能；它是「效率工具」（降低冲突概率），正确性要靠 DB 唯一索引/乐观锁兜底
```

### 6.5 消息队列追问链

```
Q1: MQ 怎么保证不丢？
  → 三段：生产（同步发送 + 重试 + 落库）、存储（同步刷盘 + 多副本）、消费（处理成功再 ACK）

Q2: Kafka 的 acks 有哪几种？
  → 0（不等）、1（Leader 确认）、all/-1（ISR 全部确认）

Q3: acks=all 就绝对不丢吗？
  → 还要配 min.insync.replicas ≥ 2 + unclean.leader.election.enable=false

Q4: MQ 怎么保证不重复？
  → 做不到；「至少一次」+ 消费端幂等

Q5: 幂等怎么做？
  → ① Redis 去重（setnx + 过期）② DB 唯一索引（兜底）③ 状态机（只允许特定状态流转）④ 乐观锁 version

Q6: 只做 Redis 去重够吗？
  → 不够；Redis 挂了/过期/主从切换丢数据 → 重复；必须 DB 唯一索引兜底

Q7: MQ 怎么保证顺序？
  → 单分区 + 单消费者；或按业务 key 分区（同一订单同一分区）

Q8: 全局顺序怎么做？
  → 一个分区，但吞吐暴跌；通常不需要全局顺序

Q9: 消息积压怎么处理？
  → ① 定位原因（消费者挂了/变慢/生产突增）② 扩消费者 + 扩分区 ③ 分区不够就「临时 topic 转存 + 大量消费者并行」④ 事后加 lag 监控

Q10: 死信队列能自动恢复吗？
  → 不能；只是「隔离」，需要人工/定时处理
```

### 6.6 Nginx / Docker 追问链

```
Q1: Nginx 为什么快？
  → epoll + 异步非阻塞 + 多进程（master-worker）+ sendfile 零拷贝

Q2: location 优先级？
  → = > ^~ > ~ / ~* > 最长前缀 > /

Q3: proxy_pass 带不带 / 的区别？
  → 带路径 = 替换 location 前缀；不带 = 原样保留

Q4: 502 / 504 / 499 分别是什么？
  → 502 后端连不上/返回非法响应；504 后端超时；499 客户端先断开

Q5: 后端端口耗尽怎么解？
  → upstream keepalive + proxy_http_version 1.1 + proxy_set_header Connection ""

Q6: 为什么三行缺一不可？
  → keepalive 开启连接池；http_version 1.1 才支持长连接；Connection "" 清掉默认的 close

Q7: 容器和 VM 的区别？
  → 容器共享内核（Namespace 隔离 + Cgroups 限制），VM 有独立内核

Q8: Docker 三大基石？
  → Namespace（隔离）、Cgroups（限制）、UnionFS（分层镜像）

Q9: 镜像分层的好处？
  → 层复用（省空间）+ 构建缓存（快）

Q10: 为什么 RUN 里删文件不减小镜像？
  → 删除只在新层加「白障」，文件仍在底层；必须同一层内删

Q11: 容器 OOMKilled 怎么排查？
  → docker inspect 看 OOMKilled/ExitCode 137 → 检查 MaxRAMPercentage、线程数、直接内存

Q12: MaxRAMPercentage 为什么不能设 100？
  → 堆外还有 Metaspace、线程栈、直接内存、CodeCache → 超限被内核杀
```

---

## 7. 分布式基础（第 10 卷第 11 章）

```
Q1: CAP 怎么理解？
  → P（分区）必然发生；分区时在 C（一致性）和 A（可用性）之间选

Q2: 为什么 P 必须保留？
  → 网络分区是「客观事实」，不是「要不要」；放弃 P 等于放弃分布式

Q3: PACELC 是什么？
  → 补充 CAP：正常时（E）在 L（延迟）和 C（一致性）之间选

Q4: 一致性模型谱系？
  → 线性一致 > 顺序一致 > 因果一致 > 读你所写 > 最终一致

Q5: 线性一致为什么贵？
  → 需要「多数派确认」→ 跨机房至少 1 个 RTT（30ms+）

Q6: Raft 为什么新 Leader 一定包含已提交日志？
  → 已提交日志在多数派上；新 Leader 需多数票；两个多数派必有交集

Q7: Raft 为什么用随机超时？
  → 避免「同时竞选」导致选票分散、活锁

Q8: Raft 部署几个节点？
  → 奇数（3/5/7）；偶数容错和「减一」一样但更贵

Q9: 脑裂怎么防？
  → 多数派（少数派无法提交）+ lease + fencing token

Q10: Redis 脑裂怎么防？
  → min-replicas-to-write 1 + min-replicas-max-lag 10

Q11: 分布式 ID 怎么选？
  → 号段模式（推荐，不依赖时钟）/ 雪花（趋势递增，注意时间回拨）/ UUID（不推荐做主键）

Q12: 雪花的时间回拨怎么处理？
  → ① 小幅回拨等待 ② 大幅回拨抛异常 ③ 用历史时间 + 序列号 ④ 换 workerId ⑤ 禁用 NTP 回拨（makestep -1）

Q13: 消息「恰好一次」能做到吗？
  → 跨系统做不到；只能「至少一次 + 消费端幂等」
```

---

## 8. 高频「反问」与「场景题」索引

> 面试官常给一个场景，看你能不能「串起来」。

| 场景题 | 考察链 | 去哪看 |
|---|---|---|
| 「设计一个秒杀系统」 | 限流 → 缓存 → 库存扣减（Redis + Lua 或 DB 乐观锁）→ 异步下单（MQ）→ 幂等 → 防超卖 | 第 10 卷 4/6/7 章 |
| 「接口从 50ms 变 2s，怎么排查」 | Nginx 日志 → 网关 → 服务 RT → 缓存命中率 → DB 慢查询 → 下游 RT → GC | 第 10 卷 12 章 |
| 「缓存和 DB 不一致怎么办」 | Cache Aside → 延迟双删 → MQ/binlog → 兜底 TTL → 接受最终一致 | 第 10 卷 5 章 |
| 「消息积压 100 万条」 | 定位原因 → 扩消费者/分区 → 临时 topic 转存 → 事后监控 | 第 10 卷 7 章 |
| 「容器反复重启」 | docker inspect → OOMKilled / Liveness / 启动报错 → MaxRAMPercentage / start-period | 第 10 卷 9 章 |
| 「CPU 100% 怎么排查」 | top -Hp → 转 16 进制 → jstack → 看是业务线程还是 GC | 第 6 卷 8 章 |
| 「线上 Full GC 频繁」 | jstat → 老年代是否持续上涨 → 泄漏 vs 不够 → dump + MAT | 第 6 卷 6/8 章 |
| 「慢 SQL 怎么优化」 | EXPLAIN → 索引 → 回表 → 深分页 → 覆盖索引 → 分表 | 第 7 卷 6/11 章 |
| 「怎么保证接口幂等」 | 唯一索引 / Redis 去重 / 状态机 / 乐观锁 / token | 第 9 卷 14 章 |
| 「微服务怎么拆」 | DDD 限界上下文 → 先模块化单体 → 绞杀者模式 → Database per Service | 第 10 卷 10 章 |
| 「分布式事务怎么选」 | 本地 > 本地消息表/事务消息 > TCC > Saga > 2PC | 第 10 卷 10 章 |
| 「怎么设计一个短链系统」 | 发号器（号段/雪花）→ Base62 → Redis 映射 → 布隆过滤器防穿透 → 301/302 | 第 10 卷 1/4/11 章 |
| 「怎么设计一个排行榜」 | ZSet（跳表）→ 分页 ZREVRANGE → 同分按时间（score 拼时间戳）→ 大 key 分桶 | 第 10 卷 1 章 |

---

## 9. 回答技巧（比知识更重要）

### 9.1 三个「不要」

| ❌ 不要 | 原因 |
|---|---|
| **不要背定义** | 「volatile 保证可见性」谁都会说；要接「怎么实现的、什么时候不够」 |
| **不要硬撑** | 不会就说「这块我只到 X 层，Y 层没深入」——**比瞎编好一万倍** |
| **不要只答一层** | 面试官问 A，你答完 A 要主动补「但 B 情况下会…」 |

### 9.2 三个「要」

| ✅ 要 | 具体做法 |
|---|---|
| **要主动分层** | 「这个问题分三层：概念、原理、坑」——先给结构，再填内容 |
| **要给数字** | 「Redis 单机 10 万 QPS」「跨机房线性一致 30ms」「线程池队列 2000」——数字是「真用过」的证据 |
| **要讲踩过的坑** | 「我们线上遇到过…最后是…」——**这是 L4 的唯一凭证** |

### 9.3 「不会」的标准答法

```
「这块我了解 X（说清边界），
 但 Y 我没深入做过（承认边界），
 我的理解是 Z（给出推测），
 如果需要我可以回去查证（态度）。」
```

---

## 10. 自测：追问链能不能接住

> **通关标准**：从上面 40+ 条追问链里**随机抽 10 条**，每条能答到 **L3（怎么做）**，其中 3 条能答到 **L4（什么时候不行）**。

| 链 | L1 | L2 | L3 | L4 |
|---|---|---|---|---|
| volatile | | | | |
| ThreadLocal | | | | |
| 线程池参数 | | | | |
| 虚拟线程 | | | | |
| G1 | | | | |
| B+ 树 | | | | |
| MVCC | | | | |
| 循环依赖 | | | | |
| AOP 自调用 | | | | |
| 事务失效 | | | | |
| 缓存击穿 | | | | |
| 缓存一致性 | | | | |
| 分布式锁 | | | | |
| MQ 可靠性 | | | | |
| Nginx keepalive | | | | |
| Docker OOMKilled | | | | |
| CAP | | | | |
| Raft | | | | |
| 雪花回拨 | | | | |

---

## 11. 延伸阅读

| 主题 | 去哪看 |
|---|---|
| 全部易错点 | **附录 B** |
| 版本迁移 | **附录 A** |
| 命令与配置速查 | **附录 D** |
| 各卷通关题 | 每卷最后一个文件 |
| 面试追问的「为什么」 | 《Java 并发编程实战》《深入理解 Java 虚拟机》《高性能 MySQL》《Redis 设计与实现》《Designing Data-Intensive Applications》 |

---

## 本章小结

```
追问的四个层级：
  L1 是什么    —— 定义
  L2 为什么    —— 原理、设计动机
  L3 怎么做    —— 实现、参数
  L4 什么时候不行 —— 缺陷 + 替代（分水岭）

回答模板（L4）：
  「它能解决 X，但在 Y 情况下会失效，因为 Z。
   所以生产上通常配 W 兜底，或者换成 V。」

三条铁律：
  ① 不背定义，要接「怎么实现」「什么时候不够」
  ② 不硬撑，不会就说「我只到 X 层」
  ③ 主动补「但 B 情况下会…」

最后一句：
  「面试官不指望你什么都会，他只想确认：
    你会的那部分，是真的懂，还是背的。」
```

---

→ 返回 [阅读指南](./00-阅读指南.md)