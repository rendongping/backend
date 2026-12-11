# 第 7 章 · JVM 参数速查与调优

> **一句话结论**：JVM 参数**不需要背全**，只需要记住**「两大三小」**：`-Xms/-Xmx`、`-Xss`、`-XX:MetaspaceSize/MaxMetaspaceSize`，
> 再加上**收集器选择**和**日志/OOM 保护**。调优的正确顺序是 **先定位瓶颈 → 再改一个参数 → 再验证**，
> 而不是「抄一套参数就上生产」。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 堆的内存结构 | 本卷第 2 章 |
| 2. G1 的关键参数 | 本卷第 5 章 |
| 3. GC 日志怎么看 | 本卷第 6 章 |

---

## 1. 它解决什么问题

**参数调优的三个误区**：

| 误区 | 后果 |
|---|---|
| 「别人生产用这套参数，我也抄」 | 负载不同，抄了更糟 |
| 「参数越多越好」 | 互相冲突，问题更难查 |
| 「先调参数再看问题」 | 掩盖真实 bug |

**正确心态**：

> **90% 的性能问题不是 JVM 参数能解决的**。先查代码（慢 SQL、无界缓存、线程池配置），再调 JVM。

---

## 2. 核心原理

### 2.1 参数分类

| 类别 | 前缀 | 示例 | 稳定性 |
|---|---|---|---|
| **标准参数** | `-` | `-version`、`-cp` | 所有 JVM 都支持 |
| **非标准（X）** | `-X` | `-Xms`、`-Xmx`、`-Xss` | 变化少 |
| **高级（XX）** | `-XX:` | `-XX:MaxGCPauseMillis` | **可能随版本变** |

**`-XX` 的两种写法**：

```bash
-XX:+UseG1GC          # 布尔型（+ 开启，- 关闭）
-XX:MaxGCPauseMillis=200   # 键值型
```

### 2.2 堆内存参数（最重要）

```bash
-Xms4g        # 初始堆大小
-Xmx4g        # 最大堆大小
```

**铁律**：**`-Xms` 和 `-Xmx` 设成一样**。

**原因**：

- 不一样 → 堆会动态扩容/收缩 → **每次扩容触发 Full GC**
- 一样 → 启动就占满，避免运行时抖动

**怎么定大小**：

```
堆 = 老年代常驻对象 × 2~3 倍
```

**经验值**：

| 服务类型 | 堆大小 |
|---|---|
| 小服务（API 网关） | 1~2G |
| 中等服务（业务 API） | 4~8G |
| 大服务（数据处理） | 8~16G |
| 超大（缓存/搜索） | 16~32G（**别超 32G**，压缩指针失效） |

**容器里**：用 `-XX:MaxRAMPercentage=75.0` 代替硬编码。

### 2.3 新生代参数

```bash
-Xmn2g                      # 新生代大小（G1 下不要设）
-XX:NewRatio=2              # 老年代:新生代 = 2:1
-XX:SurvivorRatio=8         # Eden:S0:S1 = 8:1:1
-XX:MaxTenuringThreshold=15 # 晋升年龄（最大 15）
-XX:TargetSurvivorRatio=50  # 动态年龄判定阈值
```

**G1 下只保留 `MaxTenuringThreshold`**，其余不要设。

**Parallel 下**可以用 `-Xmn` 或 `NewRatio`，但**不要同时设**。

### 2.4 元空间参数

```bash
-XX:MetaspaceSize=256m          # 首次 GC 阈值（不是初始大小！）
-XX:MaxMetaspaceSize=512m       # 上限（生产必须设）
-XX:CompressedClassSpaceSize=256m  # 压缩类空间
```

**坑**：`MetaspaceSize` 是**触发第一次 Metaspace GC 的阈值**，不是初始分配大小。

**为什么不设上限很危险**：类泄漏时元空间会**吃光物理内存**，被 OS OOM Killer 杀掉（没有 `OutOfMemoryError` 日志，很难排查）。

### 2.5 栈参数

```bash
-Xss1m    # 每个线程的栈大小
```

**默认**：Linux x64 1MB。

**权衡**：

- 太小 → `StackOverflowError`（递归深）
- 太大 → 线程数受限（`线程数 × Xss` 是物理内存开销）

**经验**：

| 场景 | `-Xss` |
|---|---|
| 普通服务 | 512k ~ 1m |
| 递归多的算法 | 2m |
| 虚拟线程 | 不需要调（虚拟线程栈在堆上） |

### 2.6 直接内存参数

```bash
-XX:MaxDirectMemorySize=512m
```

**默认**：等于 `-Xmx`。

**必须设**（如果用了 Netty/NIO）：

- 不设 → 直接内存可能涨到 `-Xmx` 大小 → **进程总内存 = 堆 + 直接内存 ≈ 2 倍 `-Xmx`**
- 容器里必被 OOM Killer 杀

### 2.7 收集器参数

```bash
# G1（推荐）
-XX:+UseG1GC
-XX:MaxGCPauseMillis=200
-XX:G1HeapRegionSize=8m
-XX:InitiatingHeapOccupancyPercent=45
-XX:G1ReservePercent=10

# ZGC（大堆低延迟）
-XX:+UseZGC
-XX:+ZGenerational        # JDK 21+

# Parallel（吞吐优先）
-XX:+UseParallelGC
-XX:ParallelGCThreads=8

# Serial（小内存）
-XX:+UseSerialGC
```

### 2.8 GC 日志与 OOM 保护

```bash
# GC 日志
-Xlog:gc*:file=/logs/gc.log:time,uptime,level,tags:filecount=10,filesize=50m

# OOM 时自动 dump
-XX:+HeapDumpOnOutOfMemoryError
-XX:HeapDumpPath=/logs/heapdump/

# OOM 时执行脚本（可选）
-XX:OnOutOfMemoryError="/opt/scripts/restart.sh"

# 退出前 dump（JDK 9+）
-XX:+ExitOnOutOfMemoryError    # OOM 后直接退出，避免半死不活
```

**`ExitOnOutOfMemoryError` 的价值**：OOM 后 JVM 可能处于**不可用状态**（线程池挂了、锁没释放），继续运行只会返回错误。**直接退出让 K8s 重启**更健康。

### 2.9 其他常用参数

#### 崩溃日志

```bash
-XX:ErrorFile=/logs/hs_err_pid%p.log
-XX:+HeapDumpOnOutOfMemoryError
```

#### 偏向锁（JDK 15 前）

```bash
-XX:-UseBiasedLocking      # JDK 15+ 默认禁用
```

#### 编译相关

```bash
-XX:ReservedCodeCacheSize=256m    # JIT 代码缓存（默认 240M）
-XX:+PrintCompilation              # 打印 JIT 编译
-XX:CICompilerCount=4              # 编译线程数
```

#### 容器相关

```bash
-XX:+UseContainerSupport           # 默认开启（8u191+）
-XX:MaxRAMPercentage=75.0
-XX:InitialRAMPercentage=75.0
```

#### 调试

```bash
-XX:+PrintFlagsFinal               # 打印最终生效参数
-XX:+PrintCommandLineFlags         # 打印用户设置的参数
-XX:+UnlockDiagnosticVMOptions     # 解锁诊断参数
-XX:+PrintGCDetails                # JDK 8
```

### 2.10 查看参数是否生效

```bash
# 看所有参数的最终值
java -XX:+PrintFlagsFinal -version | grep -i maxheap

# 看用户显式设置的参数
java -XX:+PrintCommandLineFlags -version
```

**`PrintCommandLineFlags` 输出**：

```
-XX:InitialHeapSize=4294967296 -XX:MaxHeapSize=4294967296 -XX:+UseG1GC
```

**`PrintFlagsFinal` 的 `:=` 表示被用户或 JVM 修改过**：

```
uintx MaxHeapSize := 4294967296    {product}
```

### 2.11 参数模板

#### 模板 A：通用 Web 服务（4C8G，G1）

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

#### 模板 B：大堆低延迟（16C32G，ZGC）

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

#### 模板 C：容器化（K8s 2C4G）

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

**为什么 70% 不是 80%**：剩下 30% 要给元空间、线程栈、直接内存、Code Cache、JVM 自身、以及**堆外分配**。

#### 模板 D：批处理（吞吐优先）

```bash
-Xms16g -Xmx16g
-XX:+UseParallelGC
-XX:ParallelGCThreads=8
-XX:MaxGCPauseMillis=1000
-XX:GCTimeRatio=99
-XX:+UseAdaptiveSizePolicy
-XX:+HeapDumpOnOutOfMemoryError
```

### 2.12 调优的正确顺序

```
第 1 步：明确目标
  → 是延迟问题（P99）还是吞吐问题（QPS）？

第 2 步：收集数据
  → GC 日志 + JFR + 监控（CPU/内存/线程）

第 3 步：定位瓶颈
  → 是 GC？是 CPU？是 IO？是锁竞争？

第 4 步：只改一个参数
  → 改多个参数无法归因

第 5 步：压测验证
  → 同样负载对比

第 6 步：灰度上线
  → 观察真实指标

第 7 步：记录
  → 参数 + 原因 + 效果
```

**核心原则**：**一次只改一个参数**。

### 2.13 常见调优场景

#### 场景 1：Full GC 频繁

**症状**：日志里 `Pause Full` 多，P99 抖动。

**排查顺序**：

1. **看 Full GC 后占用**：如果不降 → 内存泄漏（查代码）
2. **看晋升速率**：如果对象过早晋升 → 调大新生代或 `MaxTenuringThreshold`
3. **看大对象**：如果有 Humongous → 减少大对象或调大 Region
4. **看元空间**：如果 `Metadata GC Threshold` → 调大 `MaxMetaspaceSize`

**参数调整**：

```bash
# 增大堆
-Xmx8g

# G1：提前并发标记
-XX:InitiatingHeapOccupancyPercent=35

# G1：增加预留
-XX:G1ReservePercent=15
```

#### 场景 2：Young GC 停顿长

**症状**：`Pause Young` 超过 200ms。

**原因**：新生代太大 / 存活对象太多。

**参数调整**：

```bash
# G1：降低目标停顿
-XX:MaxGCPauseMillis=100

# Parallel：减小新生代
-Xmn2g
```

#### 场景 3：Young GC 太频繁

**症状**：每秒好几次 Minor GC。

**原因**：新生代太小 / 分配速率太高。

**参数调整**：

```bash
# 增大新生代（Parallel）
-Xmn4g

# G1：增大最小新生代占比
-XX:G1NewSizePercent=20
```

**但先查代码**：是不是在循环里 `new` 大对象？

#### 场景 4：CPU 100%

**先分清**：

```bash
top -Hp <pid>          # 找最忙的线程
printf "%x\n" <tid>    # 转十六进制
jstack <pid> | grep -A 20 "nid=0x<hex>"   # 看栈
```

**三种可能**：

1. **业务代码死循环** → 修代码
2. **GC 线程忙** → 看 GC 日志
3. **JIT 编译线程忙** → 启动阶段正常

#### 场景 5：内存持续增长但不 OOM

**排查**：

```bash
jcmd <pid> VM.native_memory summary    # 需要 -XX:NativeMemoryTracking=summary
```

**看哪块在涨**：

- `Java Heap` → 堆（正常增长到 `-Xmx`）
- `Class` → 元空间（类泄漏）
- `Thread` → 线程太多
- `Code` → JIT 代码缓存（正常，有上限）
- `GC` → 收集器元数据
- `Internal` / `Other` → **直接内存泄漏**

---

## 3. 正确用法

### 3.1 用 `-XX:+PrintFlagsFinal` 确认参数

```bash
java -XX:+PrintFlagsFinal -Xms4g -Xmx4g -XX:+UseG1GC -version 2>&1 | grep -E "MaxHeapSize|UseG1GC|MaxGCPauseMillis"
```

### 3.2 Dockerfile 里的参数

```dockerfile
FROM eclipse-temurin:21-jre

ENV JAVA_OPTS="-XX:MaxRAMPercentage=70.0 \
  -XX:InitialRAMPercentage=70.0 \
  -Xss512k \
  -XX:MaxMetaspaceSize=256m \
  -XX:MaxDirectMemorySize=256m \
  -XX:+UseG1GC \
  -XX:MaxGCPauseMillis=200 \
  -Xlog:gc*:file=/logs/gc.log:time,uptime,level,tags:filecount=5,filesize=20m \
  -XX:+HeapDumpOnOutOfMemoryError \
  -XX:HeapDumpPath=/logs/ \
  -XX:+ExitOnOutOfMemoryError"

ENTRYPOINT ["sh", "-c", "java $JAVA_OPTS -jar /app/app.jar"]
```

**注意**：`$JAVA_OPTS` 不加引号会被 word splitting（在 `sh -c` 里是期望行为）。

### 3.3 Spring Boot 的 `JAVA_TOOL_OPTIONS`

```yaml
# docker-compose.yml
environment:
  - JAVA_TOOL_OPTIONS=-XX:MaxRAMPercentage=70.0 -XX:+UseG1GC
```

**`JAVA_TOOL_OPTIONS` 会被所有 JVM 自动读取**（包括 `jps`、`jmap` 等工具），会打印：

```
Picked up JAVA_TOOL_OPTIONS: ...
```

**`JAVA_OPTS` 只对显式使用它的脚本生效**。

### 3.4 用 `jinfo` 动态查看/修改部分参数

```bash
# 查看
jinfo -flag MaxHeapSize <pid>
jinfo -flags <pid>

# 修改（只有 manageable 参数可以）
jinfo -flag +HeapDumpOnOutOfMemoryError <pid>
jinfo -flag MaxHeapFreeRatio=70 <pid>
```

**可以动态修改的参数**（`manageable`）：

```bash
java -XX:+PrintFlagsFinal -version | grep manageable
```

### 3.5 用 `jcmd` 更现代

```bash
jcmd <pid> VM.flags                    # 所有参数
jcmd <pid> VM.system_properties
jcmd <pid> VM.command_line             # 启动命令
jcmd <pid> VM.set_flag MaxHeapFreeRatio 70   # 动态设置
```

### 3.6 K8s 资源限制与 JVM 参数

```yaml
resources:
  requests:
    memory: "4Gi"
    cpu: "2"
  limits:
    memory: "4Gi"
    cpu: "2"
```

**JVM 参数**：

```bash
-XX:MaxRAMPercentage=70.0    # 4G × 70% = 2.8G 堆
```

**为什么不用 100%**：

```
4G 容器
├─ 堆 2.8G
├─ 元空间 256M
├─ 线程栈 200 × 512k = 100M
├─ 直接内存 256M
├─ Code Cache 240M
├─ JVM 自身 ~100M
└─ 剩余 ~200M（给 OS + 堆外）
```

**注意**：`MaxRAMPercentage` 基于 **cgroup limit**，但如果同时设了 `-Xmx`，**`-Xmx` 优先**。

### 3.7 虚拟线程相关

```bash
# JDK 21 虚拟线程不需要调栈大小
# 但要注意：
-XX:+UseG1GC              # 虚拟线程推荐 G1
# 不要设 -Xss（虚拟线程栈在堆上，按需增长）
```

**虚拟线程的栈**：存在**堆**里（`StackChunk` 对象），所以**不占 `-Xss`**，但**占堆内存**。

---

## 4. 版本对照

| 参数 | JDK 8 | JDK 11 | JDK 17 | JDK 21 |
|---|---|---|---|---|
| `-XX:PermSize` | ✅ | ❌ | ❌ | ❌ |
| `-XX:MaxPermSize` | ✅ | ❌ | ❌ | ❌ |
| `-XX:+UseConcMarkSweepGC` | ✅ | ✅（废弃） | ❌ | ❌ |
| `-XX:+UseParNewGC` | ✅ | ✅（废弃） | ❌ | ❌ |
| `-XX:+UseG1GC` | ✅ | ✅ | ✅（默认） | ✅（默认） |
| `-XX:+UseZGC` | ❌ | ✅（实验） | ✅ | ✅ |
| `-XX:+ZGenerational` | ❌ | ❌ | ❌ | ✅ |
| `-XX:+UseBiasedLocking` | ✅（默认开） | ✅ | ✅（默认关） | 移除 |
| `-Xlog` | ❌ | ✅ | ✅ | ✅ |
| `-XX:MaxRAMPercentage` | 8u191+ | ✅ | ✅ | ✅ |
| `-XX:+UseContainerSupport` | 8u191+ | ✅（默认） | ✅ | ✅ |

**升级踩坑**：

- JDK 8 → 11：`-XX:PermSize`、`-XX:MaxPermSize` **必须删**（否则启动失败）
- JDK 11 → 17：`-XX:+UseConcMarkSweepGC` **必须删**
- JDK 17 → 21：`-XX:+UseBiasedLocking` **必须删**（已移除）

### 4.1 JDK 8 参数 → JDK 9+ 日志参数对照

| JDK 8 | JDK 9+ |
|---|---|
| `-XX:+PrintGCDetails` | `-Xlog:gc*` |
| `-Xloggc:gc.log` | `-Xlog:gc:file=gc.log` |
| `-XX:+PrintSafepointStatistics` | `-Xlog:safepoint` |

---

## 5. 对比与选型

### 5.1 堆大小设置方式对比

| 方式 | 适用 | 示例 |
|---|---|---|
| 固定大小 | 物理机/VM | `-Xms4g -Xmx4g` |
| 百分比 | 容器 | `-XX:MaxRAMPercentage=70` |
| 默认 | 开发环境 | 不设（1/4 物理内存） |

### 5.2 参数设置位置对比

| 位置 | 优先级 | 适用 |
|---|---|---|
| 命令行 | 最高 | 生产 |
| `JAVA_TOOL_OPTIONS` | 中 | 容器 |
| `_JAVA_OPTIONS` | 中 | 临时调试 |
| `JAVA_OPTS` | 取决于脚本 | 传统部署 |
| `@argfile` | 取决于引用 | 参数太多时 |

### 5.3 参数太多时用 argfile

```bash
# jvm.options 文件（一行一个参数）
-Xms4g
-Xmx4g
-XX:+UseG1GC
-Xlog:gc*:file=/logs/gc.log

# 引用
java @jvm.options -jar app.jar
```

**JDK 9+ 支持**，避免命令行过长（Windows 有 8191 字符限制）。

---

## 6. 常见坑

### 6.1 坑一：`-Xms` 和 `-Xmx` 不一样

**后果**：堆扩容触发 Full GC，周期性卡顿。

**修复**：设成一样。

### 6.2 坑二：不设 `MaxMetaspaceSize`

**后果**：类泄漏时吃光物理内存，被 OS 杀掉，**没有 OOM 日志**。

**修复**：生产必须设。

### 6.3 坑三：容器里用 `-Xmx` 而不是 `MaxRAMPercentage`

**后果**：换机器/改限制后参数不匹配。

**修复**：用百分比，或用 Helm/Kustomize 模板注入。

### 6.4 坑四：`MaxRAMPercentage=100`

**后果**：堆占满容器 → 元空间/线程栈/直接内存没地方 → OOM Killer。

**修复**：**70~75%**。

### 6.5 坑五：G1 下还设 `-Xmn`

**后果**：关闭 G1 新生代自适应。

**修复**：删掉。

### 6.6 坑六：不设 `MaxDirectMemorySize` 却用 Netty

**后果**：直接内存涨到 `-Xmx` → 进程内存翻倍 → 容器被杀。

**修复**：显式设 `-XX:MaxDirectMemorySize`。

### 6.7 坑七：`-Xss` 设太大

**后果**：线程数受限（`线程数 × Xss` 消耗物理内存）。

```bash
-Xss8m    # 1000 线程 = 8G 栈内存！
```

**修复**：512k~1m 足够。

### 6.8 坑八：参数顺序错误

```bash
# 错误：-jar 之后的参数传给应用，不是 JVM
java -jar app.jar -Xmx4g

# 正确
java -Xmx4g -jar app.jar
```

### 6.9 坑九：`JAVA_TOOL_OPTIONS` 里的引号被当参数

```bash
export JAVA_TOOL_OPTIONS="-Xmx4g -Dfoo=hello world"
# "world" 会被当成单独的 JVM 参数 → 报错
```

**修复**：用 `JAVA_OPTS` + 显式展开，或用 argfile。

### 6.10 坑十：以为调大堆就能解决 OOM

**如果 OOM 是内存泄漏**，调大堆只是**延后崩溃**（从 3 天变成 6 天）。

**先 dump 分析**，找到泄漏点。

### 6.11 坑十一：`-XX:+HeapDumpOnOutOfMemoryError` 但没设路径

**后果**：dump 文件写到工作目录，可能撑爆磁盘。

**修复**：设 `-XX:HeapDumpPath`，并确保磁盘够大（dump 大小 ≈ 堆大小）。

### 6.12 坑十二：多个 dump 文件撑爆磁盘

**修复**：

```bash
-XX:HeapDumpPath=/logs/heapdump/   # 独立目录
# 配合定时清理脚本
find /logs/heapdump -name "*.hprof" -mtime +7 -delete
```

---

## 7. 自测

### 概念问

1. 「两大三小」指哪些参数？
2. 为什么 `-Xms` 和 `-Xmx` 要设成一样？

### 细节问

3. `-XX:MetaspaceSize` 是什么含义？是初始大小吗？
4. 容器里为什么 `MaxRAMPercentage` 不设 100%？

### 场景问

5. 「Full GC 频繁」的排查顺序？
6. 「进程内存涨但堆没满」怎么查？

### 参考答案要点

1. 两大：`-Xms`/`-Xmx`；三小：`-Xss`、`-XX:MetaspaceSize`/`-XX:MaxMetaspaceSize`、`-XX:MaxDirectMemorySize`。
2. 避免运行时堆扩容/收缩触发 Full GC，造成周期性卡顿。
3. **不是初始大小**，是**第一次触发 Metaspace GC 的阈值**（达到后触发 GC 并可能扩容）。
4. 堆只占进程内存的一部分，还要给元空间、线程栈、直接内存、Code Cache、JVM 自身；100% 会被 OOM Killer 杀。
5. 看 Full GC 后占用是否下降（泄漏？）→ 看晋升速率（过早晋升？）→ 看大对象（Humongous？）→ 看元空间（是否 `Metadata GC Threshold`）。
6. `jcmd <pid> VM.native_memory summary`（需开 `NativeMemoryTracking`），看是哪块在涨（Heap/Class/Thread/Code/Internal）。

---

## 8. 延伸阅读

- 上一章：GC 日志与停顿分析
- 下一章：性能诊断工具与线上排查
- 第 2 章：运行时数据区（各区域与参数对应）
- 第 5 章：垃圾收集器全景
- JEP 197：Segmented Code Cache

---

**下一章** → [第 8 章 · 性能诊断工具与线上排查](08-性能诊断工具与线上排查.md)