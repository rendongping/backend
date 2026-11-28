# 基础设施与中间件 · JVM 运行时与性能诊断

**本文档中引用的文件**
- [第6卷/00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)
- [第6卷/01-类加载机制与双亲委派.md](../../../Java/手册/第6卷-JVM与性能/01-类加载机制与双亲委派.md)(L19-L246)、(L575-L650)
- [第6卷/02-运行时数据区.md](../../../Java/手册/第6卷-JVM与性能/02-运行时数据区.md)(L38-L106)、(L254-L319)
- [第6卷/03-对象创建与内存布局.md](../../../Java/手册/第6卷-JVM与性能/03-对象创建与内存布局.md)(L206-L275)、(L544-L569)
- [第6卷/04-垃圾回收算法与分代理论.md](../../../Java/手册/第6卷-JVM与性能/04-垃圾回收算法与分代理论.md)(L220-L304)、(L611-L621)
- [第6卷/05-垃圾收集器全景.md](../../../Java/手册/第6卷-JVM与性能/05-垃圾收集器全景.md)(L157-L231)、(L316-L356)、(L516-L549)
- [第6卷/06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L94-L531)、(L609-L682)
- [第6卷/07-JVM参数速查与调优.md](../../../Java/手册/第6卷-JVM与性能/07-JVM参数速查与调优.md)(L246-L335)、(L619-L707)
- [第6卷/08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L38-L55)、(L299-L428)、(L483-L583)、(L627-L752)、(L816-L903)
- [第6卷/09-本卷通关与易错点总表.md](../../../Java/手册/第6卷-JVM与性能/09-本卷通关与易错点总表.md)(L8-L296)
- [00-阅读指南.md](../../../Java/手册/00-阅读指南.md)(L184-L193)
- [Java后端学习规划.md](../../../Java/Java后端学习规划.md)(L189-L202)
- [业务异常设计.md](../业务逻辑层/业务异常设计.md)(L201-L207)

> **证据边界说明**：本仓库是纯 Markdown 知识仓库，已在仓库根目录与 `Java/` 全量检索 `*.java`、`pom.xml`、`build.gradle`、`application.yml`、Dockerfile、启动脚本，**均不存在**。因此本文所述「JVM 运行时与性能诊断」不是某个正在运行服务的运行时配置，而是**手册第 6 卷所定义的一套 JVM 运行时认知模型与诊断规范**：内存分区事实、GC 行为规则、参数模板、工具用法、排查 SOP 全部可回溯到 `Java/手册/第6卷-JVM与性能/` 下的 10 个 Markdown 文件。文中出现的 `-Xmx`、`jcmd`、`-Xlog:gc*` 等属于**手册正文给出的通用 JVM 用法示例**，不代表本仓库存在可启动的 Java 进程；本文不虚构任何服务类、Bean、配置文件或生产实例。

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构概览](#架构概览)
5. [详细组件分析](#详细组件分析)
6. [配置参数详解](#配置参数详解)
7. [使用示例](#使用示例)
8. [监控与异常处理](#监控与异常处理)
9. [性能考虑](#性能考虑)
10. [故障排除指南](#故障排除指南)
11. [总结](#总结)

## 简介

「JVM 运行时与性能诊断」是手册第 6 卷围绕**「线上问题的根因大多在 JVM 里」**这一判断所建立的完整能力链：能画出内存结构 → 能读懂 GC 日志 → 能用工具定位问题。本卷明确声明其目标不是背参数，而是这三件事。来源：[00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)(L1-L8)

- **该模块的驱动场景**（导读给出的 6 组「你以为 vs 真因」对照）：服务跑 3 天 OOM 的根因是本地缓存没设上限 / `ThreadLocal` 没清；CPU 100% 但 QPS 很低的根因是死循环 / 频繁 Full GC / 正则回溯；接口 P99 从 50ms 涨到 2s 的根因是 Full GC 停顿 / 元空间扩容；`OutOfMemoryError: Metaspace` 的根因是 CGLIB/反射动态生成类太多；`NoClassDefFoundError` 的根因是类加载器冲突 / 静态块抛异常；「堆内存没满但 OOM」的根因是直接内存 / 元空间 / 线程栈溢出。来源：[00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)(L11-L22)
- **技术选型基线**：全卷以 **JDK 21（LTS）** 为基线，同时标注 JDK 8 / 11 / 17 差异。关键版本节点为：JDK 8 永久代 → 元空间、默认收集器 Parallel；JDK 9 统一日志框架 `-Xlog`、G1 成为默认；JDK 11 ZGC 实验性；JDK 14 CMS 移除、ZGC 支持 Windows；JDK 15 偏向锁默认禁用；JDK 17 ZGC 正式；JDK 21 分代 ZGC（`-XX:+ZGenerational`）与虚拟线程。来源：[00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)(L144-L159)
- **能力验收口径**：规划侧第 18 周把本模块的掌握标准定为「能画出 JVM 内存模型，能说清对象创建到回收全过程，能说出 CPU 100%/OOM/死锁的完整排查步骤」。来源：[Java后端学习规划.md](../../../Java/Java后端学习规划.md)(L189-L202)
- **模块边界**：字节码指令详解在第 1 卷、并发编程（锁与线程池）在第 5 卷、数据库性能在第 7 卷、Spring 启动性能在第 9 卷、分布式链路追踪在第 10 卷，本模块不涉及。来源：[00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)(L132-L141)
- **一处目录口径差异**：[00-阅读指南.md](../../../Java/手册/00-阅读指南.md)(L184-L193) 为第 6 卷列出的是 9 个**主题条目**（JVM 架构与内存区域、对象的一生、类加载与双亲委派、垃圾回收与收集器、GC 日志与调优参数、OOM 分类与排查、线上问题排查完整流程、工具链、性能优化方法论）；实际落盘的 10 个文件采用「00 导读 + 01~09 章节」的另一种切分（把「OOM 分类」与「排查流程」合入第 8 章，把「性能优化方法论」合入第 7 章）。两者是主题清单与落盘文件的映射差异，不是内容缺失。

**本节来源**
- [第6卷/00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)(L1-L22)、(L132-L159)
- [第6卷/09-本卷通关与易错点总表.md](../../../Java/手册/第6卷-JVM与性能/09-本卷通关与易错点总表.md)(L8-L296)
- [Java后端学习规划.md](../../../Java/Java后端学习规划.md)(L189-L202)
- [00-阅读指南.md](../../../Java/手册/00-阅读指南.md)(L184-L193)

## 项目结构

该模块在仓库中的落点是 `Java/手册/第6卷-JVM与性能/` 目录下的 **10 个 Markdown 文件（`00`~`09`）**，不是 Java 包结构。每个文件承担诊断链条上的一个环节：

```mermaid
graph TB
  ROOT["Java/手册/第6卷-JVM与性能/"]

  ROOT --> C00["00-本卷导读.md<br/>场景表 + 8 个卡点 + 版本基线"]
  ROOT --> C01["01-类加载机制与双亲委派.md<br/>类从 .class 到能用"]
  ROOT --> C02["02-运行时数据区.md<br/>内存分区 + 各区域异常"]
  ROOT --> C03["03-对象创建与内存布局.md<br/>new 五步 + 对象头 + 逃逸分析"]
  ROOT --> C04["04-垃圾回收算法与分代理论.md<br/>可达性分析 + 分代 + 晋升"]
  ROOT --> C05["05-垃圾收集器全景.md<br/>Serial/Parallel/CMS/G1/ZGC"]
  ROOT --> C06["06-GC日志与停顿分析.md<br/>读日志 + 算停顿 + 判泄漏"]
  ROOT --> C07["07-JVM参数速查与调优.md<br/>四套参数模板 + 调优顺序"]
  ROOT --> C08["08-性能诊断工具与线上排查.md<br/>工具链 + 五大排查 SOP"]
  ROOT --> C09["09-本卷通关与易错点总表.md<br/>通关题 + 坑表 + 衔接"]
```

**图表来源**
- [第6卷/00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)(L39-L52)、(L162-L175)

按诊断职责可以把这 10 个文件分成三层：

| 层 | 文件 | 承担职责 |
|---|---|---|
| 认知层（结构事实） | `01`、`02`、`03` | 类怎么加载、内存怎么分区、对象怎么创建与布局 |
| 机制层（回收行为） | `04`、`05`、`06` | 谁被回收、用哪个收集器回收、如何从日志观测回收 |
| 操作层（调优与取证） | `07`、`08`、`09` | 参数怎么设、工具怎么用、SOP 怎么走、坑怎么避 |

`00-本卷导读.md` 给出 8 个核心卡点，并把每个卡点定位到具体章节：说不清内存区域 → 第 2 章；不知道类怎么加载 → 第 1 章；不知道对象何时被回收 → 第 3 章；分不清 GC 算法与收集器 → 第 4、5 章；看不懂 GC 日志 → 第 6 章；不会调参数 → 第 7 章；不会用诊断工具 → 第 8 章；线上问题没有排查思路 → 第 8 章。来源：[00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)(L24-L36)

**本节来源**
- [第6卷/00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)(L24-L52)、(L162-L175)

## 核心组件

### 组件一：运行时数据区（内存分区模型）

这是整个诊断体系的**坐标系**——所有 OOM 类型都能映射到某一块区域。手册的全景图把 JVM 进程切成三组：线程共享（堆、方法区/元空间）、线程私有（程序计数器、虚拟机栈、本地方法栈）、堆外（直接内存）。来源：[02-运行时数据区.md](../../../Java/手册/第6卷-JVM与性能/02-运行时数据区.md)(L38-L71)

```mermaid
graph TB
  PROC["JVM 进程"]

  PROC --> SHARED["线程共享"]
  PROC --> PRIVATE["线程私有（每线程一份）"]
  PROC --> OFF["堆外（不受 -Xmx 限制）"]

  SHARED --> HEAP["堆 Heap<br/>新生代 Eden+S0+S1 / 老年代 Old"]
  SHARED --> META["方法区 / 元空间 Metaspace<br/>类元信息、常量、静态变量、运行时常量池、JIT 代码缓存"]

  PRIVATE --> PC["程序计数器 PC Register<br/>当前字节码指令地址"]
  PRIVATE --> VMSTACK["虚拟机栈 VM Stack<br/>栈帧 × N：局部变量表/操作数栈/动态链接/返回地址"]
  PRIVATE --> NATIVE["本地方法栈"]

  OFF --> DIRECT["直接内存 Direct Memory<br/>DirectByteBuffer"]

  HEAP --> PHEAP["-Xms / -Xmx"]
  META --> PMETA["-XX:MaxMetaspaceSize"]
  VMSTACK --> PXSS["-Xss"]
  DIRECT --> PDIRECT["-XX:MaxDirectMemorySize"]
```

**图表来源**
- [第6卷/02-运行时数据区.md](../../../Java/手册/第6卷-JVM与性能/02-运行时数据区.md)(L38-L71)、(L254-L263)

区域与异常的对应关系（诊断时直接查这张表）：

| 区域 | 线程 | 存什么 | 参数 | 异常 |
|---|---|---|---|---|
| 程序计数器 | 私有 | 字节码地址 | 无 | **不会 OOM**（唯一） |
| 虚拟机栈 | 私有 | 栈帧 | `-Xss` | `StackOverflowError` / OOM |
| 本地方法栈 | 私有 | native 栈帧 | `-Xss` | 同上 |
| 堆 | 共享 | 对象、数组 | `-Xms`/`-Xmx` | `OOM: Java heap space` |
| 方法区/元空间 | 共享 | 类元信息、常量池 | `-XX:MaxMetaspaceSize` | `OOM: Metaspace` |
| 直接内存 | 共享 | `DirectByteBuffer` | `-XX:MaxDirectMemorySize` | `OOM: Direct buffer memory` |

来源：[02-运行时数据区.md](../../../Java/手册/第6卷-JVM与性能/02-运行时数据区.md)(L254-L263)

两个容易画错的细节：`new User()` 时，引用变量 `user` 在栈的局部变量表、对象实例在堆、类元信息在元空间、`static` 字段在堆（JDK 7+ 挂在 `Class` 对象尾部）；「对象一定在堆上」有例外——逃逸分析 + 标量替换可让对象完全在栈上分配，TLAB 让对象在**线程私有的 Eden 子区域**分配以避免同步。来源：[02-运行时数据区.md](../../../Java/手册/第6卷-JVM与性能/02-运行时数据区.md)(L265-L282)

### 组件二：类加载与双亲委派

类生命周期 7 阶段：加载 → 验证 → 准备 → 解析 → 初始化 → 使用 → 卸载，其中「验证 + 准备 + 解析」合称链接（Linking）。**加载阶段由 `ClassLoader` 完成，后续阶段由 JVM 主导**。来源：[01-类加载机制与双亲委派.md](../../../Java/手册/第6卷-JVM与性能/01-类加载机制与双亲委派.md)(L33-L61)

| 阶段 | 做什么 |
|---|---|
| 加载 | 通过全限定名获取二进制字节流；生成 `Class` 对象 |
| 验证 | 文件格式、元数据、字节码、符号引用验证 |
| 准备 | 为**静态变量**分配内存并**赋零值** |
| 解析 | 符号引用 → 直接引用 |
| 初始化 | 执行 `<clinit>()`（静态变量赋值 + 静态块） |
| 使用 | 正常使用 |
| 卸载 | 类被 GC（条件苛刻） |

来源：[01-类加载机制与双亲委派.md](../../../Java/手册/第6卷-JVM与性能/01-类加载机制与双亲委派.md)(L40-L48)

准备阶段的「零值」与初始化的「真值」分离是排查「静态字段读到 0/null」类问题的关键：`public static int value = 123;` 在准备阶段是 `0`，初始化阶段才变 `123`；**例外**是 `static final` 编译期常量，在准备阶段就等于 `123`（写在 `ConstantValue` 属性里）。来源：[01-类加载机制与双亲委派.md](../../../Java/手册/第6卷-JVM与性能/01-类加载机制与双亲委派.md)(L63-L88)

类加载器体系与双亲委派：`Bootstrap`（C++ 实现，`getParent()` 返回 `null`，加载 `JAVA_HOME/lib`）→ `Platform`（JDK 9+，前身是 JDK 8 的 `ExtClassLoader`）→ `App`（加载 `classpath`）→ 自定义。`ClassLoader.loadClass` 的默认实现是「先查已加载缓存 → 委派父加载器 → 父加载器失败才 `findClass`」，因此**双亲委派不是强制的，只是默认实现**。来源：[01-类加载机制与双亲委派.md](../../../Java/手册/第6卷-JVM与性能/01-类加载机制与双亲委派.md)(L177-L246)

### 组件三：对象生命周期与回收机制

对象从 `new` 到回收的完整链路（手册第 4 章 2.12 节给出的主干）：

1. `new` → 尝试 TLAB → 分配在 Eden
2. Eden 满 → Minor GC，存活对象进 S0（年龄 1），死亡对象清理
3. 下次 Minor GC，Eden 存活 + S0 存活 → S1，年龄 +1

来源：[04-垃圾回收算法与分代理论.md](../../../Java/手册/第6卷-JVM与性能/04-垃圾回收算法与分代理论.md)(L296-L304)

对象晋升老年代的**四个条件（满足任一）**：年龄达阈值（`-XX:MaxTenuringThreshold`，默认 15，CMS 默认 6）；**动态年龄判定**（Survivor 中同年龄对象总和 > Survivor 一半，则该年龄及以上直接晋升）；大对象直接进老年代（`-XX:PretenureSizeThreshold`，G1 用 Humongous）；Survivor 空间不足导致晋升失败触发空间分配担保。来源：[04-垃圾回收算法与分代理论.md](../../../Java/手册/第6卷-JVM与性能/04-垃圾回收算法与分代理论.md)(L220-L241)

GC 的四种类型与 Full GC 的六个触发条件：

| 类型 | 范围 | 触发条件 | 停顿 |
|---|---|---|---|
| Minor GC / Young GC | 新生代 | Eden 满 | 短 |
| Major GC / Old GC | 老年代 | 老年代满（CMS 特有） | 长 |
| Mixed GC | 新生代 + 部分老年代 | G1 特有 | 中 |
| Full GC | 整个堆 + 元空间 | 多种 | **最长** |

Full GC 触发条件：老年代空间不足、元空间不足（`MetaspaceSize` 达阈值）、空间分配担保失败、`System.gc()`（可用 `-XX:+ExplicitGCInvokesConcurrent` 转为并发）、CMS 的 `Concurrent Mode Failure`、G1 的 `to-space exhausted`。来源：[04-垃圾回收算法与分代理论.md](../../../Java/手册/第6卷-JVM与性能/04-垃圾回收算法与分代理论.md)(L276-L295)

### 组件四：观测与诊断工具链

工具全景及其「是否需要停应用」，并给出优先级结论——`jcmd` 是新标准，优先于各单独工具：

| 工具 | 用途 | 是否需要停应用 |
|---|---|---|
| `jps` | 列出 Java 进程 | 否 |
| `jstat` | GC/类加载统计 | 否 |
| `jinfo` | 查看/修改参数 | 否 |
| `jmap` | 堆直方图/堆 dump | `-histo:live` 会触发 GC |
| `jstack` | 线程栈 | 否（有短暂 safepoint） |
| `jcmd` | 万能（上面的合集） | 否 |
| `jfr` | 飞行记录 | 否（开销 < 1%） |
| Arthas | 在线诊断（阿里） | 否 |
| MAT | 堆 dump 分析 | 离线 |
| async-profiler | CPU/内存火焰图 | 否 |
| `perf` | 系统级性能 | 否 |

来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L38-L55)

**本节来源**
- [第6卷/01-类加载机制与双亲委派.md](../../../Java/手册/第6卷-JVM与性能/01-类加载机制与双亲委派.md)(L33-L88)、(L177-L246)
- [第6卷/02-运行时数据区.md](../../../Java/手册/第6卷-JVM与性能/02-运行时数据区.md)(L38-L71)、(L254-L282)
- [第6卷/04-垃圾回收算法与分代理论.md](../../../Java/手册/第6卷-JVM与性能/04-垃圾回收算法与分代理论.md)(L220-L304)
- [第6卷/08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L38-L55)

## 架构概览

手册把「性能诊断」设计成一条**先取证、后归因、再改一个参数**的单向流水线，而不是「猜参数 → 重启」的循环。这条流水线串起运行时数据区（坐标系）、GC 日志（时间线）、诊断工具（现场取证）三部分：

```mermaid
sequenceDiagram
  participant OP as 排查者
  participant OS as 操作系统层
  participant LOG as GC 日志
  participant CMD as jcmd/JFR
  participant DUMP as heap dump / MAT

  OP->>OS : top / top -Hp 定位进程与线程
  OP->>LOG : grep Pause 看 Full GC 与停顿
  LOG-->>OP : 停顿时间、GC 类型、原因、堆前后占用
  alt 停顿/频率异常
    OP->>CMD : jstat -gcutil 看趋势
    OP->>CMD : jcmd Thread.print / GC.heap_info
    CMD-->>OP : 线程状态分布、分代占用
  else 内存持续增长
    OP->>CMD : jcmd VM.native_memory summary
    CMD-->>OP : 判断堆内还是堆外
    OP->>DUMP : 间隔取两次 dump 做对比
    DUMP-->>OP : 支配树 / Compare Basket 定位持有者
  end
  OP->>OP : 明确目标 → 只改一个参数 → 压测验证
```

**图表来源**
- [第6卷/06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L163-L189)
- [第6卷/07-JVM参数速查与调优.md](../../../Java/手册/第6卷-JVM与性能/07-JVM参数速查与调优.md)(L309-L335)
- [第6卷/08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L483-L583)

调优侧的固定顺序（7 步）与核心原则：明确目标（延迟 P99 还是吞吐 QPS）→ 收集数据（GC 日志 + JFR + 监控）→ 定位瓶颈（GC / CPU / IO / 锁竞争）→ **只改一个参数**（改多个无法归因）→ 压测验证（同负载对比）→ 灰度上线 → 记录（参数 + 原因 + 效果）。来源：[07-JVM参数速查与调优.md](../../../Java/手册/第6卷-JVM与性能/07-JVM参数速查与调优.md)(L309-L335)

学习路径也被手册按目标拆成三条：面试冲刺 3 天（01+02+03 → 04+05 → 06+09）、实战能力 1 周（01~03 打基础 → 04~06 GC 深入 → 07 参数 → 08 工具实操）、深度研究 2 周+（读 HotSpot 源码、JFR + JMC、ZGC 染色指针与读屏障）。来源：[00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)(L55-L86)

**本节来源**
- [第6卷/00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)(L55-L86)
- [第6卷/07-JVM参数速查与调优.md](../../../Java/手册/第6卷-JVM与性能/07-JVM参数速查与调优.md)(L309-L335)

## 详细组件分析

### GC 日志解析详细实现

JDK 9+ 统一日志格式的一条 Young GC：

```
[2024-01-15T10:23:45.123+0800][123.456s][info][gc] GC(42) Pause Young (Normal) (G1 Evacuation Pause) 1024M->256M(2048M) 12.345ms
```

| 部分 | 含义 |
|---|---|
| `[2024-01-15T10:23:45.123+0800]` | 绝对时间（`time`） |
| `[123.456s]` | JVM 启动后秒数（`uptime`） |
| `[info]` | 日志级别（`level`） |
| `[gc]` | 标签（`tags`） |
| `GC(42)` | 第 42 次 GC |
| `Pause Young (Normal)` | GC 类型 Young，原因 Normal |
| `(G1 Evacuation Pause)` | 具体阶段 |
| `1024M->256M(2048M)` | GC 前 → GC 后（堆总大小） |
| `12.345ms` | **停顿时间** |

来源：[06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L94-L118)

#### 关键解析点解析

1. **Full GC 那一行怎么读**：
```
[2024-01-15T10:25:00.000+0800][198.333s][info][gc] GC(50) Pause Full (G1 Evacuation Pause) 2048M->1024M(2048M) 2345.678ms
```
`2345.678ms` = 2.3 秒停顿，就是「接口超时」的元凶。来源：(L119-L125)

2. **`Concurrent` 阶段的正确理解**：以 `Concurrent` 开头的阶段**不 STW**，但会**占用 CPU**——这是「以为并发阶段不耗时」这个坑的根源。来源：(L127-L134)

3. **Region 级细节（`-Xlog:gc+heap=debug`）**：`Eden regions: 128->0(128)` 表示 Eden 全清空，`Old regions: 64->48` 表示 Mixed GC 回收了 16 个 Region，`Humongous regions: 4->2` 反映大对象区域变化。来源：(L136-L152)

4. **安全点日志（STW 不只发生在 GC）**：`-Xlog:safepoint` 输出中要区分 `Reaching safepoint`（所有线程到达安全点的时间，可能很长）与 `At safepoint`（实际执行时间，即 GC 停顿）；若 `Reaching safepoint` 超过 100ms，说明有线程长时间没到安全点（大循环、`Thread.sleep`、JNI 调用）。来源：(L314-L333)

### GC 日志分析流程（SOP）

```mermaid
flowchart TD
  A["开始：拿到 gc.log"] --> B{"有没有 Pause Full"}
  B --> |有| C["重点分析 Full GC 原因"]
  B --> |没有| D{"Young 最大停顿 > 200ms"}
  D --> |是| E["新生代太大或对象太多"]
  D --> |否| F{"Young GC > 10 次/分钟"}
  F --> |是| G["新生代太小 / 分配速率太高"]
  F --> |否| H{"Old Region 增长快"}
  H --> |是| I["对象过早晋升 / 内存泄漏"]
  H --> |否| J{"Mixed GC 后 Old 是否下降"}
  J --> |没下降| K["存活对象太多或回收不彻底"]
  J --> |下降| L["GC 层面基本健康"]
  C --> L
```

**图表来源**
- [第6卷/06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L163-L189)

健康指标基线：停顿 P99 < 200ms（G1）、Young GC < 10 次/分钟、吞吐量 > 99%、晋升速率缓慢增长、Full GC 次数理想值为 **0**。来源：[06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L153-L162)

吞吐量与停顿可以直接从日志算：取最后一行 uptime 作为总运行时间，把所有 `Pause` 行的毫秒数累加作为 GC 总停顿，吞吐量 = 1 − GC 总停顿 / 总运行时间。手册示例：运行 3600s、GC 总停顿 3600ms → 吞吐量 99.9%。G1 典型停顿分布：健康 P50 5ms / P99 50ms / Max 200ms；有压力 20/200/500ms；有问题 100/800/3000ms。来源：[06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L284-L313)

### 内存泄漏的判定方法

判定标准不是「占用高」，而是「**多次 Full GC 后 GC 后占用是否持续上升**」。手册给的样例：`Pause Full 500M->200M` → `900M->400M` → `1800M->700M` → `2000M->900M`，每次回收约 1100M，但 **GC 后占用从 200M → 400M → 700M → 900M 持续上升 → 内存泄漏**。进一步取证用两次 dump 对比：

```bash
jmap -dump:live,format=b,file=heap1.hprof <pid>
# 等 1 小时
jmap -dump:live,format=b,file=heap2.hprof <pid>
# 用 MAT 对比（Histogram → Compare Basket）
```

来源：[06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L212-L235)

一个完整的端到端案例（P99 从 100ms 涨到 1.5s）：① `grep "Pause Full" gc.log | wc -l` 得 47 次 Full GC；② 看原因，GC 后仍占 7.8G（95%）→ 对象几乎全活 → 泄漏或堆太小；③ 看 Young 行的堆前后值，确认 Old Region 持续增长；④ `jmap -dump` + MAT，Histogram 显示 `java.util.HashMap$Node` 占 60%，Dominator Tree 显示某个 `static Map` 持有 500 万 entry；⑤ 根因是本地缓存 `Map<String, Result>` 没有淘汰策略；⑥ 改为带 `maximumSize(10_000)` 与 `expireAfterWrite(10 分钟)` 的 Caffeine 缓存，Full GC 归零、P99 回到 80ms。来源：[06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L346-L409)

### 收集器选型详细实现

G1 的核心思想是「把堆分成等大 Region，优先回收垃圾最多的 Region」。Region 大小 1~32MB（2 的幂），由 `-XX:G1HeapRegionSize` 指定，默认堆大小 / 2048；大于半个 Region 的对象是 Humongous，需连续多个 Region 存放。四个阶段：初始标记（STW，借用 Minor GC 停顿）→ 并发标记（SATB）→ 最终标记（STW，处理 SATB 队列残留）→ 筛选回收（STW，按回收价值排序，复制算法）。Mixed GC 触发时机是老年代占用达到 `-XX:InitiatingHeapOccupancyPercent`（默认 45%）。来源：[05-垃圾收集器全景.md](../../../Java/手册/第6卷-JVM与性能/05-垃圾收集器全景.md)(L157-L189)

收集器对比与选型：

| 收集器 | 分代 | 算法 | 停顿 | 吞吐 | 堆大小 | 状态 |
|---|---|---|---|---|---|---|
| Serial | 是 | 复制 + 标记-压缩 | 长 | 中 | 小 | 可用 |
| ParNew | 是 | 复制 | 中 | 中 | 中 | 移除（14） |
| Parallel | 是 | 复制 + 标记-压缩 | 中长 | **最高** | 中 | 可用 |
| CMS | 是 | 复制 + 标记-清除 | 短 | 中 | 中 | 移除（14） |
| **G1** | 逻辑分代 | 复制（Region） | **可预测** | 中高 | 中~大 | **默认** |
| Shenandoah | 是（JDK 21+） | 并发压缩 | **极短** | 中 | 大 | 可用 |
| **ZGC** | 是（21+） | 染色指针 + 并发压缩 | **< 1ms** | 中 | **超大** | 可用 |
| Epsilon | 无 | 无 | 无 | 最高 | 任意 | 测试用 |

来源：[05-垃圾收集器全景.md](../../../Java/手册/第6卷-JVM与性能/05-垃圾收集器全景.md)(L316-L328)

```mermaid
flowchart TD
  S["开始选型"] --> Q1{"服务对延迟敏感吗"}
  Q1 --> |不敏感 离线任务| P["Parallel（吞吐优先）"]
  Q1 --> |敏感| Q2{"堆大小与 P99 目标"}
  Q2 --> |堆 < 32G| G["G1（默认）"]
  Q2 --> |堆 ≥ 32G 或 P99 < 10ms| Z["ZGC"]
  S --> Q3{"需要超大堆 > 4TB 或非 Oracle JDK"}
  Q3 --> |是| SH["Shenandoah"]
  S --> Q4{"堆 < 2G / 单核 / 客户端"}
  Q4 --> |是| SE["Serial"]
```

**图表来源**
- [第6卷/05-垃圾收集器全景.md](../../../Java/手册/第6卷-JVM与性能/05-垃圾收集器全景.md)(L329-L356)

ZGC 的目标是「亚毫秒级停顿（< 1ms）且不随堆大小增长」，核心技术之一是**染色指针**——64 位指针只用 42 位存地址，剩下 22 位存标志。来源：[05-垃圾收集器全景.md](../../../Java/手册/第6卷-JVM与性能/05-垃圾收集器全景.md)(L223-L231)

### 逃逸分析与对象分配详细实现

JIT 的逃逸分析把对象分为不逃逸、方法逃逸、线程逃逸三种状态，并派生三种优化：栈上分配（HotSpot **没有真正实现**，用标量替换达到类似效果）、标量替换（`-XX:+EliminateAllocations`，默认开启，需先开 `-XX:+DoEscapeAnalysis`）、锁消除（`-XX:+EliminateLocks`，默认开启）。**逃逸分析只在 JIT 编译后的代码生效**，解释执行时不生效，要跑够次数（`-XX:CompileThreshold`）才看得到效果。来源：[03-对象创建与内存布局.md](../../../Java/手册/第6卷-JVM与性能/03-对象创建与内存布局.md)(L206-L266)

对象大小计算规则：对象头 Mark Word（8）+ Klass Pointer（4，压缩）= 12 字节；数组额外加 4 字节长度；实例数据按字段类型累加；最终**对齐到 8 字节的整数倍**。来源：[03-对象创建与内存布局.md](../../../Java/手册/第6卷-JVM与性能/03-对象创建与内存布局.md)(L268-L275)

**本节来源**
- [第6卷/03-对象创建与内存布局.md](../../../Java/手册/第6卷-JVM与性能/03-对象创建与内存布局.md)(L206-L275)
- [第6卷/05-垃圾收集器全景.md](../../../Java/手册/第6卷-JVM与性能/05-垃圾收集器全景.md)(L157-L231)、(L316-L356)
- [第6卷/06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L94-L152)、(L163-L189)、(L212-L235)、(L284-L333)、(L346-L409)

## 配置参数详解

### 应用程序配置

**本仓库不存在 `application.yml` 或任何应用配置文件**（已在根目录与 `Java/` 检索确认）。本模块的「配置」在手册中对应的是 **JVM 启动参数模板**，共四套，按部署形态区分。

模板 A —— 通用 Web 服务（4C8G，G1）：

```bash
-Xms4g -Xmx4g
-Xss512k
-XX:MetaspaceSize=256m -XX:MaxMetaspaceSize=512m
-XX:MaxDirectMemorySize=512m
-XX:+UseG1GC
-XX:MaxGCPauseMillis=200
-XX:G1HeapRegionSize=4m
-XX:InitiatingHeapOccupancyPercent=45
-Xlog:gc*:file=/logs/gc.log:time,uptime,level,tags:filecount=10,filesize=50m
-XX:+HeapDumpOnOutOfMemoryError
-XX:HeapDumpPath=/logs/
-XX:+ExitOnOutOfMemoryError
```

模板 B —— 大堆低延迟（16C32G，ZGC）：

```bash
-Xms24g -Xmx24g
-Xss1m
-XX:MetaspaceSize=512m -XX:MaxMetaspaceSize=1g
-XX:MaxDirectMemorySize=2g
-XX:+UseZGC
-XX:+ZGenerational
-XX:SoftMaxHeapSize=20g
-Xlog:gc*:file=/logs/gc.log:time,uptime,level,tags:filecount=10,filesize=100m
-XX:+HeapDumpOnOutOfMemoryError
-XX:HeapDumpPath=/logs/
```

模板 C —— 容器化（K8s 2C4G）：

```bash
-XX:MaxRAMPercentage=70.0
-XX:InitialRAMPercentage=70.0
-Xss512k
-XX:MaxMetaspaceSize=256m
-XX:MaxDirectMemorySize=256m
-XX:+UseG1GC
-XX:MaxGCPauseMillis=200
-Xlog:gc*:file=/logs/gc.log:time,uptime,level,tags:filecount=5,filesize=20m
-XX:+HeapDumpOnOutOfMemoryError
-XX:+ExitOnOutOfMemoryError
```

**为什么是 70% 不是 80%**：剩下 30% 要给元空间、线程栈、直接内存、Code Cache、JVM 自身以及堆外分配。

模板 D —— 批处理（吞吐优先）：

```bash
-Xms16g -Xmx16g
-XX:+UseParallelGC
-XX:ParallelGCThreads=8
-XX:MaxGCPauseMillis=1000
-XX:GCTimeRatio=99
-XX:+UseAdaptiveSizePolicy
-XX:+HeapDumpOnOutOfMemoryError
```

来源：[07-JVM参数速查与调优.md](../../../Java/手册/第6卷-JVM与性能/07-JVM参数速查与调优.md)(L246-L308)

### 参数说明表

| 参数 | 归属区域 | 默认/建议 | 说明 |
|---|---|---|---|
| `-Xms` / `-Xmx` | 堆 | **两者设成一样** | 不一样会因堆扩容触发 Full GC，造成周期性卡顿 |
| `-Xss` | 虚拟机栈 / 本地方法栈 | 512k~1m | `-Xss8m` × 1000 线程 = 8G 栈内存，直接压缩可创建线程数 |
| `-XX:MetaspaceSize` / `-XX:MaxMetaspaceSize` | 元空间 | 生产**必须设上限** | 不设上限时类泄漏会吃光物理内存被 OS 杀掉，且**没有 OOM 日志** |
| `-XX:MaxDirectMemorySize` | 直接内存 | 用 Netty 就必须显式设 | 不设时直接内存可涨到 `-Xmx` 量级，进程内存翻倍导致容器被杀 |
| `-XX:+UseG1GC` | 收集器 | JDK 9+ 默认 | 普通 Web 服务（4~32G）首选 |
| `-XX:MaxGCPauseMillis` | G1 | 100~300ms | 设太小（如 20ms）→ 每次只回收很少 Region → 回收跟不上分配 → 频繁 GC |
| `-XX:G1HeapRegionSize` | G1 | 堆/2048，1~32MB | 影响 Humongous 判定阈值（大于半个 Region） |
| `-XX:InitiatingHeapOccupancyPercent` | G1 | 45% | 老年代占用达此比例触发并发标记 |
| `-XX:G1ReservePercent` | G1 | 10% | 预留空间，防 `to-space exhausted` |
| `-XX:+UseZGC` + `-XX:+ZGenerational` | 收集器 | JDK 21+ | 大堆低延迟；JDK 11 需先 `-XX:+UnlockExperimentalVMOptions` |
| `-XX:MaxRAMPercentage` | 容器堆 | 70~75% | **不能用 100%**，否则堆占满容器导致 OOM Killer |
| `-Xlog:gc*:...` | GC 日志 | 生产必开 | JDK 9+ 统一日志；带 `filecount`/`filesize` 做滚动 |
| `-XX:+HeapDumpOnOutOfMemoryError` + `-XX:HeapDumpPath` | OOM 取证 | 生产必开 | 不设路径会把 dump 写进工作目录撑爆磁盘；dump 大小 ≈ 堆大小 |
| `-XX:ErrorFile` | 崩溃日志 | 生产建议 | 如 `-XX:ErrorFile=/logs/hs_err_pid%p.log` |
| `-XX:NativeMemoryTracking` | 堆外取证 | 排查期临时开 | 有 5~10% 性能开销，**排查完关掉**，不要常开 |

来源：[07-JVM参数速查与调优.md](../../../Java/手册/第6卷-JVM与性能/07-JVM参数速查与调优.md)(L619-L707)、(L246-L308)
来源：[05-垃圾收集器全景.md](../../../Java/手册/第6卷-JVM与性能/05-垃圾收集器全景.md)(L197-L222)
来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L577-L583)、(L629-L644)
来源：[02-运行时数据区.md](../../../Java/手册/第6卷-JVM与性能/02-运行时数据区.md)(L304-L319)

G1 侧另有完整参数表（`G1NewSizePercent` 默认 5%、`G1MaxNewSizePercent` 默认 60%、`G1MixedGCLiveThresholdPercent` 默认 85%、`G1HeapWastePercent` 默认 5%、`G1MixedGCCountTarget` 默认 8、JDK 10+ 默认开启 `G1UseAdaptiveIHOP`）。来源：[05-垃圾收集器全景.md](../../../Java/手册/第6卷-JVM与性能/05-垃圾收集器全景.md)(L197-L212)

**本节来源**
- [第6卷/07-JVM参数速查与调优.md](../../../Java/手册/第6卷-JVM与性能/07-JVM参数速查与调优.md)(L246-L308)、(L619-L707)
- [第6卷/05-垃圾收集器全景.md](../../../Java/手册/第6卷-JVM与性能/05-垃圾收集器全景.md)(L197-L222)
- [第6卷/02-运行时数据区.md](../../../Java/手册/第6卷-JVM与性能/02-运行时数据区.md)(L304-L319)

## 使用示例

> 以下命令均为手册正文给出的**通用 JVM 用法示例**，用于说明参数与工具如何使用；本仓库没有可启动的 Java 应用，因此这些命令不在本仓库内执行。

### 基础使用示例

#### 场景 1：确认自己 JVM 的默认参数

```bash
# 看自己 JVM 的默认参数（过滤堆/GC/元空间相关项）
java -XX:+PrintFlagsFinal -version | grep -i "heap\|gc\|metaspace"

# 开 GC 日志（JDK 9+ 统一日志）
java -Xlog:gc*:file=gc.log -jar app.jar

# 看堆直方图（注意：-histo:live 会触发一次 GC）
jmap -histo:live <pid> | head -20

# 看线程栈
jstack <pid> > stack.txt
```

来源：[00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)(L104-L121)

#### 场景 2：用 `jcmd` 作为统一入口

```bash
jcmd -l                                    # 列出进程
jcmd <pid> help                            # 列出所有可用命令
jcmd <pid> VM.version
jcmd <pid> VM.flags
jcmd <pid> VM.command_line
jcmd <pid> VM.system_properties
jcmd <pid> VM.uptime
jcmd <pid> Thread.print                    # = jstack
jcmd <pid> GC.heap_info                    # = jmap -heap
jcmd <pid> GC.class_histogram              # = jmap -histo:live
jcmd <pid> GC.heap_dump /logs/heap.hprof   # = jmap -dump
jcmd <pid> GC.run                          # = System.gc()
jcmd <pid> VM.native_memory summary        # 需要 -XX:NativeMemoryTracking
jcmd <pid> VM.metaspace
jcmd <pid> JFR.start duration=60s filename=app.jfr
jcmd <pid> JFR.dump filename=app.jfr
```

手册的理由是「一个工具覆盖全部，不需要记那么多命令」，并在容器场景强调 `jcmd` 在 JRE 里也有（JDK 9+），而 `jstack`/`jmap` 可能没有。来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L299-L321)、(L687-L709)

#### 场景 3：用 `jstat` 看 GC 趋势与健康判据

```bash
jstat -gcutil <pid> 1000 100   # 每 1 秒输出一次，共 100 次
jstat -gc   <pid> 1000         # 看 Capacity/Used 详细数值
```

`jstat -gcutil` 的列含义：`S0`/`S1` Survivor 使用率、`E` Eden 使用率、`O` 老年代使用率、`M` 元空间使用率、`YGC`/`YGCT` Young GC 次数与总时间、`FGC`/`FGCT` Full GC 次数与总时间、`GCT` GC 总时间。**健康判据**：`O` 长期 < 70%、`FGC` 不增长、`GCT / uptime` < 1%。来源：[06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L453-L497)

### 高级使用示例

#### 高级场景 1：Arthas 在线诊断（不重启、不改代码）

| 命令 | 用途 |
|---|---|
| `dashboard` | 实时面板（线程/内存/GC） |
| `thread -n 3` | 最忙的 3 个线程 |
| `thread -b` | **找阻塞其他线程的线程（死锁神器）** |
| `sc` / `sm` / `jad` | 搜类 / 搜方法 / 反编译 |
| `watch` | 观察方法入参/返回值/异常 |
| `trace` | 追踪方法调用链路耗时 |
| `stack` / `monitor` / `tt` | 调用栈 / 执行统计 / 时间隧道 |
| `profiler` | 生成火焰图 |
| `heapdump` | 堆 dump |

```bash
trace com.example.Service process '#cost > 100'
watch com.example.Service process '{params, returnObj, throwExp}' -x 2
thread -b
profiler start
# 等 30 秒
profiler stop --format html     # 生成 arthas-output/profiler.html
```

来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L353-L428)

#### 高级场景 2：JFR 作为「黑匣子」生产常开

```bash
# 启动时开启（JDK 11+ 免费，开销 < 1%）
-XX:StartFlightRecording=filename=/logs/app.jfr,duration=300s,settings=profile

# 运行时开启 / dump / 停止
jcmd <pid> JFR.start name=rec settings=profile duration=300s filename=/logs/app.jfr
jcmd <pid> JFR.dump name=rec filename=/logs/app.jfr
jcmd <pid> JFR.stop name=rec
```

用 JMC 打开 `.jfr` 可看：Garbage Collections（每次 GC 的停顿与原因）、Allocation（按类/线程的分配量，找分配热点）、Threads（线程状态与锁竞争）、Method Profiling、Exceptions、File I/O、Socket I/O。来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L322-L352)

#### 高级场景 3：GC 日志分析工具链

- **GCViewer**（开源）：`java -jar gcviewer.jar gc.log`，看吞吐量、停顿分布、堆使用曲线（锯齿状 = 正常，持续上升 = 泄漏）
- **GCeasy**（在线）：上传日志自动生成报告，含吞吐量、停顿统计、问题诊断提示、推荐参数，免费版够用
- **JClarity Censum**（商业）：更专业但收费
- **JFR + JMC**（推荐）：开销 < 1%，可生产常开

来源：[06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L236-L283)

#### 高级场景 4：生产环境取证配置与一键采集

```bash
# GC 日志
-Xlog:gc*:file=/logs/gc.log:time,uptime,level,tags:filecount=10,filesize=50m
# OOM 自动 dump
-XX:+HeapDumpOnOutOfMemoryError
-XX:HeapDumpPath=/logs/heapdump/
# 崩溃日志
-XX:ErrorFile=/logs/hs_err_pid%p.log
# JFR（可选，开销低）
-XX:StartFlightRecording=filename=/logs/app.jfr,maxsize=500m,maxage=1h,settings=profile
```

一键采集脚本按顺序落盘 `VM.version`、`VM.flags`、`VM.command_line`、`VM.system_properties`、`VM.uptime`、`Thread.print`、`GC.heap_info`、`GC.class_histogram`，再用 `grep "java.lang.Thread.State" | sort | uniq -c` 统计线程状态、用 `grep -A 20 "Found one Java-level deadlock"` 抽死锁段，最后打包；堆 dump 一行默认注释掉，注明「大堆慎用，很慢」。来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L629-L686)

**本节来源**
- [第6卷/00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)(L104-L121)
- [第6卷/06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L236-L283)、(L453-L497)
- [第6卷/08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L299-L428)、(L629-L686)、(L687-L709)

## 监控与异常处理

### 异常处理机制

本模块的「异常」在手册中对应 **OOM 类型 → 排查方向** 的映射表，这是异常分类的第一入口：

| OOM 类型 | 排查方向 |
|---|---|
| `Java heap space` | 大对象 / 缓存无界 / 泄漏 |
| `Metaspace` | 动态类生成 / 热部署 |
| `Direct buffer memory` | Netty 未 release |
| `unable to create new native thread` | 线程数超限 |
| `GC overhead limit exceeded` | 堆太小 / 泄漏 |

来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L503-L512)

区域级异常映射（与运行时数据区一一对应）：程序计数器**不会 OOM**；虚拟机栈与本地方法栈抛 `StackOverflowError` 或 OOM；堆抛 `OOM: Java heap space`；元空间抛 `OOM: Metaspace`；直接内存抛 `OOM: Direct buffer memory`。来源：[02-运行时数据区.md](../../../Java/手册/第6卷-JVM与性能/02-运行时数据区.md)(L254-L263)

`Error` 与 `Exception` 的处置边界在业务侧文档已定义：`OutOfMemoryError`、`StackOverflowError`、`NoClassDefFoundError` 属于 `Error`，通常不可恢复、可能掩盖真正故障、JVM 可能已处于不一致状态，因此**不应 catch**，只在「顶层兜底记录后重新抛出」与「明确知道可恢复」两种场景处理。来源：[业务异常设计.md](../业务逻辑层/业务异常设计.md)(L201-L207)

### 监控指标

#### 维度 1：GC 日志五指标

- **停顿时间（Pause）**：日志里的 `xxx ms`，G1 下 P99 < 200ms
- **GC 频率**：单位时间 GC 次数，Young < 10 次/分钟
- **吞吐量**：1 − GC 总时间/运行时间，> 99%
- **晋升速率**：Old Region 增长速度，应缓慢增长
- **Full GC 次数**：`Pause Full` 出现次数，理想为 0

来源：[06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L153-L162)

#### 维度 2：`jstat` 实时判据

- **`O` 列**（老年代使用率）：长期 < 70%
- **`FGC`**（Full GC 次数）：不增长
- **`GCT / uptime`**：< 1%

来源：[06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L479-L484)

#### 维度 3：安全点

- **`Reaching safepoint`**：所有线程到达安全点的耗时，> 100ms 说明有大循环 / `Thread.sleep` / JNI 调用把线程挡在安全点外
- **`At safepoint`**：实际在安全点内执行的耗时（GC 停顿）

来源：[06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L314-L333)

#### 监控流程图

```mermaid
flowchart TD
  A["常态监控"] --> B{"Full GC 次数是否增长"}
  B --> |增长| C["取 Full GC 原因 + GC 后占用趋势"]
  B --> |不增长| D{"老年代 O 是否长期 < 70%"}
  D --> |否| E["看晋升速率与 Humongous 分配"]
  D --> |是| F{"Young 停顿 P99 是否 < 200ms"}
  F --> |否| G["看新生代大小与分配速率"]
  F --> |是| H{"GCT/uptime 是否 < 1%"}
  H --> |否| I["吞吐不足：考虑换收集器或调堆"]
  H --> |是| J["健康：保持 JFR 常开 + 日志滚动"]
```

**图表来源**
- [第6卷/06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L153-L162)、(L479-L484)、(L414-L425)

### 异常处理流程

```mermaid
sequenceDiagram
  participant APP as 应用进程
  participant JVM as JVM
  participant FS as 磁盘日志目录
  participant OPS as 排查者

  APP->>JVM : 分配对象 / 加载类 / 申请直接内存
  JVM->>JVM : 空间不足，先尝试 GC
  alt GC 后仍无法满足
    JVM->>FS : HeapDumpOnOutOfMemoryError 触发 dump
    JVM->>FS : 抛出对应 OOM 类型
    JVM-->>OPS : 日志出现 OOM 关键字
    OPS->>OPS : 按 OOM 类型确定排查方向
    OPS->>FS : 读取 heap dump 用 MAT 分析
  else GC 后满足
    JVM-->>APP : 继续执行
    JVM-->>OPS : GC 日志记录一次回收
  end
```

**图表来源**
- [第6卷/04-垃圾回收算法与分代理论.md](../../../Java/手册/第6卷-JVM与性能/04-垃圾回收算法与分代理论.md)(L276-L295)
- [第6卷/08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L483-L512)
- [第6卷/07-JVM参数速查与调优.md](../../../Java/手册/第6卷-JVM与性能/07-JVM参数速查与调优.md)(L692-L707)

**本节来源**
- [第6卷/02-运行时数据区.md](../../../Java/手册/第6卷-JVM与性能/02-运行时数据区.md)(L254-L263)
- [第6卷/06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L153-L162)、(L314-L333)、(L414-L425)、(L479-L484)
- [第6卷/08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L483-L512)
- [业务逻辑层/业务异常设计.md](../业务逻辑层/业务异常设计.md)(L201-L207)

## 性能考虑

### 维度 1：堆与元空间

1. **`-Xms` 与 `-Xmx` 必须一致**：不一致会因堆扩容触发 Full GC，表现为周期性卡顿。
2. **元空间必须设上限**：不设 `MaxMetaspaceSize` 时，类泄漏会吃光物理内存被 OS 杀掉，**且没有 OOM 日志**，最难排查。
3. **不要用「调大堆」解决 OOM**：如果根因是内存泄漏，调大堆只是把崩溃从 3 天延后到 6 天；正确做法是先 dump 分析找到泄漏点。

来源：[07-JVM参数速查与调优.md](../../../Java/手册/第6卷-JVM与性能/07-JVM参数速查与调优.md)(L619-L631)、(L686-L691)

### 维度 2：容器与堆外

- **容器优先用 `MaxRAMPercentage`（70~75%）而不是 `-Xmx`**：写死 `-Xmx` 在换机器/改限制后参数不匹配；用百分比或模板注入。
- **`MaxRAMPercentage=100` 是坑**：堆占满容器 → 元空间/线程栈/直接内存没地方 → OOM Killer。
- **用 Netty/NIO 必须显式设 `MaxDirectMemorySize`**：否则直接内存可涨到 `-Xmx` 量级，进程内存翻倍导致容器被杀。
- **`-Xss` 不要贪大**：`-Xss8m` 下 1000 线程 = 8G 栈内存，直接限制可创建线程数；512k~1m 足够。
- **dump 磁盘容量要预留**：dump 大小 ≈ 堆大小，`HeapDumpPath` 应指向独立目录并配合定时清理（如 `find /logs/heapdump -name "*.hprof" -mtime +7 -delete`）。

来源：[07-JVM参数速查与调优.md](../../../Java/手册/第6卷-JVM与性能/07-JVM参数速查与调优.md)(L633-L666)、(L692-L707)

### 维度 3：GC 行为与参数写法

- **G1 下不要再设 `-Xmn`**：G1 自己管理新生代大小，设了会关闭自适应。
- **`MaxGCPauseMillis` 建议 100~300ms**：设太小会让 G1 每次只回收很少 Region，回收跟不上分配导致频繁 GC。
- **`to-space exhausted` 的三个处置方向**：调大 `G1ReservePercent`、降低 IHOP、增大堆。
- **参数位置有讲究**：`java -jar app.jar -Xmx4g` 是错的（`-jar` 之后的参数传给应用），正确是 `java -Xmx4g -jar app.jar`。
- **`JAVA_TOOL_OPTIONS` 中的空格会被当参数**：如 `-Dfoo=hello world` 中的 `world` 会被当成单独 JVM 参数报错，应改用 `JAVA_OPTS` 显式展开或 argfile。
- **GC 日志要滚动**：推荐 `filecount=10,filesize=50m`（约 500MB）+ safepoint 日志 60MB，磁盘可接受；日志要与应用日志分文件。
- **`-Xlog:gc*` 信息量大**：常态够用，定位 Region 细节时再临时加 `-Xlog:gc+heap=debug`。
- **改参数前后要做同负载对比压测**，而不是改完直接上线。

来源：[05-垃圾收集器全景.md](../../../Java/手册/第6卷-JVM与性能/05-垃圾收集器全景.md)(L213-L222)、(L516-L549)
来源：[07-JVM参数速查与调优.md](../../../Java/手册/第6卷-JVM与性能/07-JVM参数速查与调优.md)(L645-L691)
来源：[06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L414-L425)、(L517-L531)、(L609-L682)

### 维度 4：对象与分配侧

- **减少对象大小**：对象头固定 12 字节（Mark Word 8 + 压缩 Klass Pointer 4），实例字段顺序会影响对齐后的总大小，最终对齐到 8 字节整数倍。
- **逃逸分析依赖 JIT**：只在编译后生效，要跑够次数才见效，不能用微基准的冷启动阶段判断效果。
- **大对象是 Full GC 的常见推手**：G1 下 `PretenureSizeThreshold` 无效，大对象以 Humongous 形式占连续 Region，可能因找不到连续 Region 分配失败。

来源：[03-对象创建与内存布局.md](../../../Java/手册/第6卷-JVM与性能/03-对象创建与内存布局.md)(L206-L275)、(L544-L569)
来源：[04-垃圾回收算法与分代理论.md](../../../Java/手册/第6卷-JVM与性能/04-垃圾回收算法与分代理论.md)(L611-L621)

## 故障排除指南

### 常见问题及解决方案

#### 1. OOM

**问题现象**：日志出现 `OutOfMemoryError`，或进程被 OS 杀掉且没有 OOM 日志（元空间未设上限的典型表现）。

**排查步骤**：
1. `grep "OutOfMemoryError" app.log` 确认 OOM 类型
2. 若启动时加了 `-XX:+HeapDumpOnOutOfMemoryError`，直接分析已有 dump
3. 没有 dump 就**趁进程还活着**立即 `jcmd <pid> GC.heap_dump /logs/heap.hprof`
4. `jcmd <pid> GC.class_histogram | head -20` 看对象分布
5. 用 MAT 打开 dump 分析支配树

来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L485-L501)

**解决方案方向**：按 OOM 类型对应方向处理（堆 → 大对象/无界缓存/泄漏；Metaspace → 动态类生成/热部署；Direct buffer → Netty 未 release；native thread → 线程数超限；GC overhead → 堆太小/泄漏）。缓存侧的修复范式是把无界 `static Map` 换成有容量与过期策略的缓存。来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L503-L512)、[06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L391-L409)

#### 2. CPU 100%

**问题现象**：CPU 打满但 QPS 很低（导读明确指出「被攻击了」通常是误判，真因是死循环 / 频繁 Full GC / 正则回溯）。

**排查步骤**：
1. `top` 确认是 Java 进程
2. `top -Hp <pid>` 找最忙线程
3. `printf "%x\n" <tid>` 把线程 ID 转十六进制
4. `jstack <pid> | grep -A 30 "nid=0x<hex>"` 看栈
5. 若是 GC 线程，`grep "Pause" gc.log | tail -20` 回到 GC 分析

注意 `jstack` 输出里的 `nid` 本身就是十六进制，与 `top -Hp` 的十进制需换算。来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L513-L530)、(L877-L887)

#### 3. 接口超时 / 变慢

**排查步骤**：
1. `grep "Pause" gc.log | tail -50` 先看 GC
2. `jstack <pid> | grep "Thread.State" | sort | uniq -c` 看线程状态分布
3. `jstack <pid> | grep -A 10 "http-nio" | grep "at com.example"` 看是否卡在某个方法
4. `trace com.example.Service * '#cost > 500'` 用 Arthas 找慢方法

两个判读陷阱：`RUNNABLE` 不等于死循环（可能在 IO）；**只看一次 `jstack` 不足以定性**，要多次采样。来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L532-L546)、(L826-L844)

#### 4. 内存持续增长

**排查步骤**：
1. `jcmd <pid> VM.native_memory summary` 先判断是堆还是堆外（需启动时加 `-XX:NativeMemoryTracking=summary`）
2. 堆涨：`jcmd <pid> GC.heap_info` + `jcmd <pid> GC.class_histogram | head -20`
3. 堆外涨（`Internal`/`Other`）：大概率是 Netty `DirectByteBuffer` 泄漏，用 `jcmd <pid> VM.native_memory detail | grep -i "other\|internal"`
4. 间隔取两次 dump 做对比

注意 `NativeMemoryTracking` 有 5~10% 开销，**排查完要关掉**，不要常开。来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L548-L563)、(L577-L583)、(L861-L865)

#### 5. 死锁

**排查步骤**：
1. `jstack <pid> | grep -A 30 "Found one Java-level deadlock"`
2. Arthas `thread -b` 直接找出阻塞其他线程的线程
3. JConsole/VisualVM 的「检测死锁」按钮

来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L565-L575)、(L389-L397)

#### 6. `NoClassDefFoundError` / 类相关故障

**问题现象**：报 `NoClassDefFoundError`，直觉是「jar 没打进去」。

**排查方向**：导读给出的真因是类加载器冲突或静态块抛异常；手册进一步区分了 `NoClassDefFoundError` 与 `ClassNotFoundException`，并列出「静态块抛异常导致类不可用」「同一类被两个加载器加载」「热部署导致类泄漏」「动态生成类导致 Metaspace OOM」等具体成因。来源：[00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)(L15-L22)、[01-类加载机制与双亲委派.md](../../../Java/手册/第6卷-JVM与性能/01-类加载机制与双亲委派.md)(L575-L650)

#### 7. 容器里工具不可用

**问题现象**：容器里没有 `jstack`/`jmap`（用了 JRE 镜像），或 `jps` 看不到进程。

**处置方案**（手册给出四条）：改用 JRE 也带的 `jcmd`；换 JDK 镜像（如 `FROM eclipse-temurin:21-jdk`）；`kubectl exec` 进 Pod 临时装 JDK；`kubectl cp` 把 dump 文件拷出。进程假死、`jstack` 无响应时用 `kill -3 <pid>` 取线程栈（输出到 `catalina.out` / `nohup.out` / 容器 stdout，只输出一次且不会终止进程）；进程已崩溃时用 `jhsdb jmap/jstack/jinfo --pid <pid>`（需先 `ulimit -c unlimited`）。来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L687-L738)、(L845-L851)

### 监控和调试

#### 启用调试级 GC / 安全点日志

```bash
# Region 级细节
-Xlog:gc+heap=debug

# 排查 STW 时加安全点日志（与 GC 日志分文件）
-Xlog:gc*:file=/logs/gc.log:time,uptime,level,tags:filecount=10,filesize=50m
-Xlog:safepoint=info:file=/logs/safepoint.log:time,uptime:filecount=3,filesize=20m
```

来源：[06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L136-L152)、(L420-L424)

#### 监控命令

```bash
# 快速统计：Young/Mixed/Full 次数 + 停顿总/平均/最大 + 最近 10 次 Full GC
grep -c 'Pause Young' gc.log
grep -c 'Pause Young (Mixed)' gc.log
grep -c 'Pause Full' gc.log
grep 'Pause' gc.log | grep -oP '\d+\.\d+(?=ms)' | awk '{sum+=$1; n++; if($1>max) max=$1} END {printf "次数:%d 总停顿:%.2f 平均:%.2f 最大:%.2f\n", n, sum, sum/n, max}'

# 火焰图（CPU / 内存分配 / 锁竞争）
./profiler.sh -d 30 -f /tmp/cpu.html <pid>     # 最宽的栈 = 最耗 CPU 的路径
```

来源：[06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L426-L452)
来源：[08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L740-L752)

**本节来源**
- [第6卷/08-性能诊断工具与线上排查.md](../../../Java/手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md)(L483-L583)、(L687-L752)、(L816-L903)
- [第6卷/06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L136-L152)、(L420-L452)
- [第6卷/01-类加载机制与双亲委派.md](../../../Java/手册/第6卷-JVM与性能/01-类加载机制与双亲委派.md)(L575-L650)
- [第6卷/00-本卷导读.md](../../../Java/手册/第6卷-JVM与性能/00-本卷导读.md)(L15-L22)

## 总结

「JVM 运行时与性能诊断」模块的核心特点：

1. **以分区模型为坐标系**：六块运行时数据区各自绑定一个参数与一种异常（程序计数器不会 OOM、栈 `StackOverflowError`、堆 `Java heap space`、元空间 `Metaspace`、直接内存 `Direct buffer memory`），任何 OOM 都能先落到区域再落到参数。
2. **以 GC 日志为时间线**：五指标（停顿、频率、吞吐、晋升速率、Full GC 次数）+ 五步 SOP（Full GC → Young 停顿 → Young 频率 → 晋升 → Mixed），把「接口变慢」这类业务现象翻译成可计算的数据。
3. **以 `jcmd` + JFR 为取证主力**：`jcmd` 一个工具覆盖 `jstack`/`jmap`/`jinfo` 的能力且 JRE 也自带；JFR 开销 < 1% 可生产常开，是「黑匣子」。
4. **以「一次只改一个参数」为操作纪律**：七步调优顺序（目标 → 数据 → 瓶颈 → 单参数 → 压测 → 灰度 → 记录）把调优从试错变成可归因实验。
5. **以坑表为风险控制清单**：参数侧 12 个坑、GC 日志侧 10 个坑、收集器侧 10 个坑、诊断工具侧 12 个坑、运行时数据区侧 10 个坑、类加载侧 10 个坑，均在各章「常见坑」小节成文，并在 `09-本卷通关与易错点总表.md` 汇总。

**模块价值与适用场景**：这套内容适用于三类任务——把「OOM / CPU 100% / 接口变慢 / 内存持续增长 / 死锁」五类线上现象落到可执行步骤；为新服务选择收集器与参数模板（G1 默认、ZGC 大堆低延迟、Parallel 吞吐优先、Shenandoah 超大堆或非 Oracle JDK）；以及作为第 5 卷（并发）、第 9 卷（Spring）、第 10 卷（链路追踪）性能讨论的底层依据。

**已知边界**：本模块内容全部来自手册正文，**不包含任何真实运行实例的实测数据**；文中所有参数值、命令、阈值均为手册给出的通用值或示例值。`09-本卷通关与易错点总表.md` 的通关题分 A/B/C 三级（必须画出、必须能解释原理、必须能动手排查），并给出与其他卷的衔接与面试高频追问 TOP 20，可作为该模块的自测入口。来源：[09-本卷通关与易错点总表.md](../../../Java/手册/第6卷-JVM与性能/09-本卷通关与易错点总表.md)(L8-L55)、(L238-L296)

**本节来源**
- [第6卷/02-运行时数据区.md](../../../Java/手册/第6卷-JVM与性能/02-运行时数据区.md)(L254-L263)
- [第6卷/06-GC日志与停顿分析.md](../../../Java/手册/第6卷-JVM与性能/06-GC日志与停顿分析.md)(L153-L189)
- [第6卷/07-JVM参数速查与调优.md](../../../Java/手册/第6卷-JVM与性能/07-JVM参数速查与调优.md)(L309-L335)
- [第6卷/05-垃圾收集器全景.md](../../../Java/手册/第6卷-JVM与性能/05-垃圾收集器全景.md)(L316-L356)
- [第6卷/09-本卷通关与易错点总表.md](../../../Java/手册/第6卷-JVM与性能/09-本卷通关与易错点总表.md)(L8-L55)、(L238-L296)
