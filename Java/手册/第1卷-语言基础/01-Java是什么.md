# 第 1 章 · Java 是什么：从源码到运行的完整旅程

> **一句话结论**：你写的 `.java` 是给人看的文本，`javac` 把它翻译成**字节码** `.class`，
> JVM 再逐条解释/编译字节码执行。Java 的「一次编写，到处运行」不是编译成机器码，
> 而是**每个平台装一个自己的 JVM**——字节码是通用的，JVM 是平台的。

---

## 0. 前置自检

本章是全书第一章，不需要任何前置知识。但如果你能回答下面 3 个问题，可以快速扫读：

| 问题 | 答不上说明 |
|---|---|
| 1. 「编译」和「解释」有什么区别？ | 正常，第 3 节会讲 |
| 2. `.exe` 文件为什么在 Mac 上不能直接运行？ | 正常，第 2 节会讲 |
| 3. 内存里「栈」和「堆」大致是什么？ | 正常，第 4 节会讲 |

---

## 1. 它解决什么问题

### 1.1 先看一个真实痛点

假设你用 C 语言写了一个程序，编译出来是 `hello.exe`。
这个文件里全是 **x86 指令**——只有 Intel/AMD 的 CPU 能懂。

现在老板说：「这个程序也要在 Mac 上跑，还要在服务器（Linux ARM）上跑。」

你怎么办？

**方案 A：每个平台重新编译一次**

```
hello.c ──gcc(Windows)──→ hello.exe     （x86 指令）
hello.c ──gcc(Mac)─────→ hello_mac      （ARM 指令）
hello.c ──gcc(Linux)───→ hello_linux    （ARM 指令）
```

问题：
- 要维护 3 套编译环境
- C 语言里有大量「平台相关」的代码（比如 `#ifdef _WIN32`），改起来极其痛苦
- 更麻烦的是：**编译一次就要在对应平台上做**，你手上只有 Windows

**方案 B：不编译成机器码，编译成「中间语言」**

```
hello.java ──javac──→ hello.class   （字节码，平台无关）
                            │
              ┌─────────────┼─────────────┐
              ↓             ↓             ↓
        Windows JVM     Mac JVM      Linux JVM
              ↓             ↓             ↓
          x86 指令      ARM 指令      ARM 指令
```

这就是 Java 的做法。**同一份 `hello.class`，三个平台都能跑**，因为每个平台都装了一个「能读懂字节码、并把它翻译成本平台指令」的程序——**JVM**。

### 1.2 所以 Java 到底解决了什么

一句话：**把「平台差异」这件麻烦事，从每个程序员身上，转移到了 JVM 厂商身上。**

你只写一份代码，Oracle/OpenJDK/各种厂商负责让 JVM 在每个平台上都能跑。

### 1.3 代价是什么

天下没有免费的午餐。Java 为此付出了两个代价：

**代价一：多了一层翻译，启动慢、内存占用高**

C 程序编译完直接是机器码，CPU 拿来就跑。
Java 程序要先启动 JVM（JVM 自己就要几十 MB 内存），再由 JVM 解释字节码。

> **这就是为什么**：Java 适合长时间运行的服务端程序（JVM 启动成本被摊薄了），
> 而不适合写「点一下就要立刻响应」的命令行小工具。

**代价二：不能直接操作内存**

C 可以用指针随便指，Java 不行（有 `Unsafe` 但那是后门）。这既是限制也是保护——**内存安全**是 Java 能大规模用于服务端的重要原因。

---

## 2. 核心原理：一次运行到底发生了什么

### 2.1 完整链路图

```
 ①你写代码
┌──────────────────┐
│ Hello.java       │   ← 纯文本，UTF-8 编码
│ public class ... │
└────────┬─────────┘
         │ ② javac Hello.java
         ↓
┌──────────────────┐
│ Hello.class      │   ← 二进制文件，内容是「字节码」
│ CAFEBABE ...     │      开头 4 字节固定是魔数 CAFEBABE
└────────┬─────────┘
         │ ③ java Hello
         ↓
┌──────────────────────────────────────┐
│              JVM 内部                 │
│                                      │
│  ④ 类加载器（ClassLoader）            │
│     把 Hello.class 读进内存，          │
│     变成一个 Class 对象                │
│              ↓                        │
│  ⑤ 字节码校验器                        │
│     检查字节码是否合法（防止恶意代码）    │
│              ↓                        │
│  ⑥ 执行引擎                            │
│     ┌─────────────────────┐           │
│     │ 解释器：逐条翻译执行   │           │
│     │  JIT：热点代码编译成机器码│          │
│     └─────────────────────┘           │
│              ↓                        │
│  ⑦ 运行时数据区（内存）                 │
│     栈 / 堆 / 方法区 / 程序计数器        │
└──────────────────────────────────────┘
         │
         ↓
      输出结果
```

下面逐环节拆解。

### 2.2 第 ① 步：源码

```java
// Hello.java
public class Hello {
    public static void main(String[] args) {
        System.out.println("Hello, Java!");
    }
}
```

三个必须知道的规则：

**规则一：文件名必须和 `public class` 的名字完全一致**

`public class Hello` 必须存在 `Hello.java` 里。大小写敏感。
（如果类不是 `public`，文件名可以不同，但这是坏习惯，别学。）

**规则二：`main` 方法是入口**

```java
public static void main(String[] args)
```

四个部分缺一不可：

| 部分 | 含义 | 去掉会怎样 |
|---|---|---|
| `public` | 公开，JVM 要能调用它 | JVM 找不到入口，报 `Main method not found` |
| `static` | 静态，不需要创建对象就能调用 | 同样找不到入口 |
| `void` | 无返回值 | 编译报错 |
| `String[] args` | 命令行参数 | 编译报错 |

> **为什么必须是 `static`**：JVM 启动时还没有任何对象，它没法「new 一个 Hello 再调用 main」，所以 `main` 必须是静态的。
> 这个设计在 1995 年就定了，现在看有点笨拙，但改不了了。

**规则三：Java 严格区分大小写**

`Hello` 和 `hello` 是两个不同的东西。`System` 不能写成 `system`。

### 2.3 第 ② 步：`javac` 编译

```bash
javac Hello.java
```

编译器干了这些事：

```
Hello.java（字符流）
    ↓ ① 词法分析：切成 token
[public] [class] [Hello] [{] [public] [static] ...
    ↓ ② 语法分析：检查结构是否合法
生成「抽象语法树」(AST)
    ↓ ③ 语义分析：检查类型对不对、方法存不存在
    ↓ ④ 生成字节码
Hello.class
```

**关键认知**：`javac` **不优化代码**。

C 的 `gcc -O2` 会做大量优化（循环展开、常量折叠、指令重排）。
`javac` 几乎不做这些——它只负责「翻译成合法的字节码」。

> **为什么**：因为优化留给了运行时的 JIT。JIT 能看到「这段代码实际跑在什么 CPU 上、哪些分支真的被走到」，能做比静态编译更激进的优化。
> 这个设计叫「**把优化推迟到运行时**」，是 Java 性能追上 C++ 的关键。

**看看 `.class` 里到底是什么**

```bash
javap -c Hello.class
```

输出（简化）：

```
public class Hello {
  public Hello();
    Code:
       0: aload_0
       1: invokespecial #1   // Method java/lang/Object."<init>":()V
       4: return

  public static void main(java.lang.String[]);
    Code:
       0: getstatic     #7   // Field java/lang/System.out:Ljava/io/PrintStream;
       3: ldc           #13  // String Hello, Java!
       5: invokevirtual #15  // Method java/io/PrintStream.println:(Ljava/lang/String;)V
       8: return
}
```

注意几点：

1. **多了一个无参构造方法** `public Hello()`——你没写，编译器自动加了
2. `main` 被编译成了 4 条指令：取 `System.out` → 加载字符串常量 → 调用 `println` → 返回
3. 指令名 `aload_0`、`getstatic`、`invokevirtual` 都是**字节码指令**，一共 200 多条

> ★★★ **拓展**：想彻底搞懂字节码，看《JVM 规范》第 6 章（指令集）。第一遍不用看。

### 2.4 第 ③ 步：`java` 启动 JVM

```bash
java Hello
```

注意：**不要写 `java Hello.class`**。`java` 命令后面跟的是**类名**，不是文件名。

这一条命令背后发生了：

```
1. 启动 JVM 进程
2. 创建「启动类加载器」(Bootstrap ClassLoader)
3. 用启动类加载器加载 JDK 核心类库（java.lang.* 等）
4. 创建「应用类加载器」(App ClassLoader)
5. 用应用类加载器加载 Hello.class
6. 找到 Hello.main(String[]) 方法
7. 执行
```

### 2.5 第 ④ 步：类加载（ClassLoader）

**类加载器的作用**：把 `.class` 文件的字节读进内存，转换成一个 `Class` 对象。

为什么要转成 `Class` 对象？因为 Java 是面向对象的——类本身也得是个对象，才能被反射、被检查、被操作。

**双亲委派模型**

Java 有三级类加载器，加载一个类时是这样问的：

```
     要加载 com.example.Foo
              ↓
    ┌─────────────────────┐
    │ AppClassLoader      │  「我爸加载过吗？」
    │ （加载你写的类）      │────────┐
    └─────────────────────┘        ↓
                          ┌─────────────────────┐
                          │ ExtClassLoader      │ 「我爸加载过吗？」
                          │ （加载扩展 jar）      │────────┐
                          └─────────────────────┘        ↓
                                                ┌─────────────────────┐
                                                │ BootstrapClassLoader│
                                                │ （加载 JDK 核心类）   │
                                                └─────────────────────┘
                                                         ↓
                                                   「我没加载过，
                                                    也加载不了
                                                    （不在我的范围）」
                                                         ↓
                          逐层往下：Ext 试 → App 试 → 加载成功
```

**为什么要这样设计**：

1. **安全**：你写一个 `java.lang.String` 类，永远不会被加载——因为 `BootstrapClassLoader` 已经加载过真正的 `String` 了。防止有人用同名类替换核心类搞破坏。
2. **避免重复**：同一个类只加载一次。

> **常见面试追问**：「怎么打破双亲委派？」
> 答：重写 `ClassLoader.loadClass()` 方法。典型场景是 **Tomcat**（每个 webapp 一个类加载器，实现应用隔离）和 **JDBC 的 SPI 机制**（`DriverManager` 在核心库里，但要加载你引入的 MySQL 驱动，核心类加载器看不到，只能用线程上下文类加载器「反向委派」）。
> 详见第 6 卷第 3 章。

### 2.6 第 ⑤ 步：字节码校验

JVM 会检查字节码是否合法：

- 魔数是不是 `CAFEBABE`
- 版本号是否支持
- 有没有非法跳转（跳到方法外面去）
- 操作数栈是否溢出
- 类型是否匹配

**为什么要校验**：因为 `.class` 文件可以被手工构造。如果 JVM 不校验，恶意 `.class` 可以直接越界访问内存，整个沙箱就崩了。

### 2.7 第 ⑥ 步：执行引擎——解释 + JIT

这是 Java 性能的核心，必须搞懂。

**解释器（Interpreter）**

逐条读字节码，翻译成机器码，执行，再读下一条。

优点：启动快，不用等编译。
缺点：慢。同一条指令执行 100 万次，就要翻译 100 万次。

**JIT 编译器（Just-In-Time，即时编译）**

JVM 会统计每个方法/循环的执行次数。超过阈值（默认约 10000 次，参数 `-XX:CompileThreshold`）就认为它是「**热点代码**」，把它**编译成机器码**缓存起来，下次直接执行机器码。

```
方法 foo() 被调用：
  第 1 次    → 解释执行
  第 2 次    → 解释执行
  ...
  第 10000 次 → 触发 JIT，编译成机器码
  第 10001 次 → 直接跑机器码（快 10~100 倍）
```

**两种 JIT 编译器**

| 编译器 | 参数 | 特点 | 适用 |
|---|---|---|---|
| C1（Client） | `-client` | 编译快，优化少 | 启动性能敏感、短生命周期程序 |
| C2（Server） | `-server` | 编译慢，优化激进 | 长时间运行的服务端 |

现代 JVM 默认用**分层编译**（Tiered Compilation）：先用 C1 快速编译，跑热了再用 C2 深度优化。兼顾启动和峰值性能。

> **这就是为什么**：
> - 一个 Java 服务刚启动时慢，跑几分钟后才快 → JIT 还没编译完
> - 「预热」是 Java 性能测试的必备步骤 → 不预热测出来的是解释器性能
> - 微服务频繁重启会损失性能 → 每次重启 JIT 都要重新预热

**JIT 能做哪些解释器做不到的优化**

| 优化 | 说明 |
|---|---|
| 方法内联 | 把小方法的代码直接展开到调用处，省掉调用开销 |
| 逃逸分析 | 发现对象没「逃出」方法，直接在栈上分配，不用 GC |
| 锁消除 | 发现锁对象只有当前线程用，直接去掉锁 |
| 死代码消除 | 发现某分支永不执行，删掉 |
| 循环展开 | 把循环体复制几份，减少循环判断次数 |

> ★★★ **拓展**：想看 JIT 到底优化了什么，用 `-XX:+PrintCompilation` 和 `-XX:+UnlockDiagnosticVMOptions -XX:+PrintInlining`。第 6 卷会讲。

### 2.8 第 ⑦ 步：运行时数据区

JVM 运行时把内存分成几块。这里先给全景，第 6 卷细讲。

```
┌─────────────────────────────────────────────────┐
│                    JVM 内存                      │
│                                                 │
│  ┌───────────────────────────────────────────┐  │
│  │  线程共享区域                                │  │
│  │  ┌─────────────┐  ┌──────────────────────┐│  │
│  │  │   堆 Heap    │  │ 方法区 Metaspace      ││  │
│  │  │  new 出来的   │  │ 类元信息、静态变量、    ││  │
│  │  │  对象都在这   │  │ 常量池                ││  │
│  │  │  GC 主战场    │  │                      ││  │
│  │  └─────────────┘  └──────────────────────┘│  │
│  └───────────────────────────────────────────┘  │
│                                                 │
│  ┌───────────────────────────────────────────┐  │
│  │  线程私有区域（每个线程一份）                  │  │
│  │  ┌──────────────┐ ┌──────────┐ ┌────────┐ │  │
│  │  │ 虚拟机栈 Stack│ │本地方法栈 │ │程序计数器│ │  │
│  │  │ 栈帧：局部变量 │ │          │ │ PC     │ │  │
│  │  │ 操作数栈、返回 │ │          │ │        │ │  │
│  │  └──────────────┘ └──────────┘ └────────┘ │  │
│  └───────────────────────────────────────────┘  │
└─────────────────────────────────────────────────┘
```

本章只需记住两条：

1. **`new` 出来的对象在堆里**，所有线程共享
2. **局部变量（含方法参数）在栈里**，每个线程独有

剩下的第 6 卷再讲。

---

## 3. 正确用法

### 3.1 用命令行跑第一个程序

**步骤 1：建目录，写文件**

```bash
mkdir demo && cd demo
```

创建 `Hello.java`：

```java
public class Hello {
    public static void main(String[] args) {
        System.out.println("Hello, Java!");
    }
}
```

**步骤 2：编译**

```bash
javac Hello.java
```

成功的话，目录里多了一个 `Hello.class`。

**步骤 3：运行**

```bash
java Hello
```

输出：

```
Hello, Java!
```

**步骤 4：看看字节码**

```bash
javap -c Hello
```

### 3.2 三个最常踩的坑

**坑 1：`java Hello.class`**

```
错误: 找不到或无法加载主类 Hello.class
```

原因：`java` 后面跟的是**类名**，不是文件名。

正确：`java Hello`

**坑 2：`javac` 之后找不到类**

现象：编译成功，但 `java Hello` 报 `NoClassDefFoundError`。

原因：`.class` 不在当前目录，或者 `classpath` 没配。

正确：确认 `Hello.class` 和你在同一目录；或者用 `java -cp . Hello` 显式指定当前目录为 classpath。

**坑 3：`public class` 名和文件名不一致**

```
错误: 类 Hello 是公共的, 应在名为 Hello.java 的文件中声明
```

正确：改文件名，或者去掉 `public`（不推荐）。

### 3.3 现代写法：直接运行源码（JDK 11+）

从 JDK 11 开始，可以单文件直接跑，不用先 `javac`：

```bash
java Hello.java
```

> **版本差异**：JDK 11 起支持「单文件源码启动」，JDK 11~21 都可用。适合写小脚本、做实验。
> 但**生产代码不要这么干**——它每次都要重新编译，且不支持多文件项目。

---

## 4. 版本对照

### 4.1 各版本的关键变化

| 版本 | 年份 | 对初学者最相关的变化 |
|---|---|---|
| JDK 1.0 | 1996 | 诞生 |
| JDK 5 | 2004 | 泛型、自动装箱、增强 for、枚举、可变参数 —— **写法和现在基本一致了** |
| JDK 8 | 2014 | Lambda、Stream、`Optional`、接口默认方法、新日期 API —— **最重要的版本** |
| JDK 11 | 2018 | 单文件源码启动、`var`（局部变量类型推断）、`String` 新方法 |
| JDK 17 | 2021 | `Record`、`sealed` 类、文本块、`switch` 表达式 —— **LTS** |
| JDK 21 | 2023 | **虚拟线程**、模式匹配 `switch`、`SequencedCollection` —— **当前主流 LTS** |

> **为什么本手册用 JDK 21**：它是 2023 年发布的 LTS（长期支持）版本，Spring Boot 3.x 基线是 JDK 17+，企业主流正在从 8/11 往 17/21 迁移。学 21 不会错。

### 4.2 旧教程里会看到、但现在不该用的写法

```java
// ❌ 旧写法（JDK 5 之前）
List list = new ArrayList();          // 裸类型，没有泛型
Iterator it = list.iterator();
while (it.hasNext()) {
    String s = (String) it.next();    // 手动强转，运行时可能 ClassCastException
}
```

```java
// ✅ 现代写法
List<String> list = new ArrayList<>();
for (String s : list) {               // 增强 for
    System.out.println(s);
}
```

```java
// ❌ 旧写法
Date now = new Date();
SimpleDateFormat fmt = new SimpleDateFormat("yyyy-MM-dd");
String s = fmt.format(now);           // SimpleDateFormat 非线程安全！
```

```java
// ✅ 现代写法（JDK 8+）
String s = LocalDate.now().format(DateTimeFormatter.ISO_LOCAL_DATE);
```

---

## 5. 对比与选型

### 5.1 Java vs 其他语言：为什么选 Java 做后端

| 维度 | Java | Go | Python | Node.js |
|---|---|---|---|---|
| 启动速度 | 慢（JVM 启动 0.5~2s） | 极快（编译成单文件） | 快 | 快 |
| 峰值性能 | 高（JIT 优化后接近 C++） | 高 | 低（GIL 限制） | 中 |
| 内存占用 | 高 | 低 | 中 | 中 |
| 生态成熟度 | 极高（Spring 全家桶） | 中 | 高（但 Web 生态弱） | 高 |
| 适合场景 | 大型企业系统、金融、电商 | 云原生、中间件 | 数据/AI/脚本 | 高并发 I/O |

**结论**：
- 要**进大厂做业务后端** → Java 岗位最多，生态最全
- 要**做云原生基础设施** → Go
- 要**做数据/AI** → Python

### 5.2 JVM 语言不止 Java

| 语言 | 特点 | 现状 |
|---|---|---|
| Java | 主流 | 绝对主导 |
| Kotlin | 语法简洁，空安全 | Android 首选，后端有使用 |
| Scala | 函数式 + 面向对象 | 大数据（Spark）在用 |
| Groovy | 动态，脚本化 | Gradle 构建脚本在用 |

它们都能编译成字节码，跑在同一个 JVM 上。这也是「字节码 + JVM」设计的额外好处。

---

## 6. 常见坑

### 坑 1：以为 Java 是「编译型语言」或「解释型语言」

**现象**：面试被问「Java 是编译型还是解释型」，答不上来。

**原因**：Java 两者都是，而且是「先编译后解释 + 运行时再编译」。

**正确理解**：

```
源码 ──javac(编译)──→ 字节码 ──JVM解释器(解释)──→ 执行
                          └────JIT(运行时编译)──→ 机器码 ──→ 执行
```

标准答法：**Java 是「编译 + 解释 + JIT 混合执行」的语言。**

### 坑 2：以为 JVM 只有一种

**现象**：看到 `HotSpot`、`OpenJ9`、`GraalVM` 不知道是什么。

**正确理解**：JVM 是一份**规范**（Oracle 发布的《JVM Specification》），任何按规范实现的程序都叫 JVM。

| JVM 实现 | 特点 |
|---|---|
| HotSpot | Oracle/OpenJDK 默认，最主流 |
| OpenJ9 | IBM 出品，内存占用低 |
| GraalVM | 支持 AOT 编译成原生镜像，启动极快（毫秒级） |

日常说「JVM」默认指 HotSpot。

### 坑 3：`main` 方法写成 `Main` 或漏掉 `static`

**现象**：

```
错误: 在类 Hello 中找不到主方法, 请将主方法定义为:
   public static void main(String[] args)
```

**原因**：JVM 按固定签名找入口，差一个字符都不行。

**正确做法**：用 IDE 的 `psvm` 模板（IntelliJ）快速生成。

### 坑 4：以为 `.class` 文件是加密的、别人看不到源码

**现象**：以为把 `.class` 发给客户就安全了。

**原因**：`.class` 里有完整的类结构、方法名、字符串常量。用 `javap -c` 就能反编译，用 JD-GUI / CFR 能还原出接近源码的 Java 代码。

**正确做法**：真要保护代码，用**代码混淆**（ProGuard、Allatori）或**加密类加载器**。但这些只是提高门槛，不是绝对安全。

### 坑 5：环境变量配错导致 `javac` 找不到

**现象**：

```
'javac' 不是内部或外部命令
```

**原因**：`JAVA_HOME` 没配，或 `PATH` 里没加 `%JAVA_HOME%\bin`。

**正确做法（Windows）**：

1. 设 `JAVA_HOME = C:\Program Files\Java\jdk-21`
2. 在 `PATH` 里加 `%JAVA_HOME%\bin`
3. **重启命令行**（改环境变量后旧窗口不生效）
4. 验证：`java -version` 和 `javac -version` 版本号一致

> **注意**：如果 `java -version` 和 `javac -version` 版本不一致，说明 `PATH` 里有两个 JDK，或者 `JAVA_HOME` 指错了。

---

## 7. 自测

### 概念问

**Q1：`javac` 和 `java` 分别做什么？**

<details>
<summary>参考答案</summary>

- `javac`：编译器。把 `.java` 源码编译成 `.class` 字节码。**不做优化**。
- `java`：启动器。启动 JVM，加载 `.class`，执行 `main` 方法。

关键区别：`javac` 是**编译期**，`java` 是**运行期**。编译错误在 `javac` 阶段暴露，运行时错误在 `java` 阶段暴露。

</details>

**Q2：为什么说 Java 是「一次编写，到处运行」？**

<details>
<summary>参考答案</summary>

因为 `javac` 编译出的字节码是**平台无关**的，不包含任何特定 CPU 的指令。平台相关性被转移到了 JVM 上——每个平台装一个对应的 JVM 即可。

注意：这句话有个隐含前提——**不能使用平台相关的 API**（比如硬编码 `\r\n` 换行、依赖文件路径分隔符 `\` vs `/`）。严格说是「一次编写，到处测试」。

</details>

**Q3：JIT 是什么？为什么需要它？**

<details>
<summary>参考答案</summary>

JIT（Just-In-Time，即时编译）是 JVM 在运行时把**热点字节码**编译成机器码的机制。

为什么需要：
- 纯解释执行太慢（每条指令都要翻译）
- 纯静态编译又无法利用运行时信息（比如「这个分支 99% 走左边」）
- JIT 在运行时收集信息，做针对性优化，兼顾启动速度和峰值性能

</details>

### 对比问

**Q4：解释执行 vs JIT 编译，各自优缺点？**

<details>
<summary>参考答案</summary>

| | 解释执行 | JIT 编译 |
|---|---|---|
| 启动 | 快，立刻能跑 | 慢，要等编译 |
| 峰值性能 | 低 | 高（接近 C++） |
| 内存 | 省 | 费（要存编译后的机器码） |
| 适用 | 冷代码、只跑一次的方法 | 热点代码、循环体 |

现代 JVM 两者都用：**先用解释器跑，跑热了再 JIT**。这叫分层编译。

</details>

**Q5：`java Hello` 和 `java Hello.java` 有什么区别？**

<details>
<summary>参考答案</summary>

- `java Hello`：传统方式。要求 `Hello.class` 已存在（先 `javac` 过）。JVM 加载类并执行。
- `java Hello.java`：JDK 11+ 的单文件源码启动。JVM 内部先编译再执行，不用手动 `javac`。

区别在于**是否需要预先编译**。单文件模式适合小脚本，不适合项目（不支持多文件依赖、不支持模块）。

</details>

### 场景问

**Q6：你写了一个 Java 服务，刚启动时接口响应 200ms，跑了 5 分钟后变成 20ms。为什么？**

<details>
<summary>参考答案</summary>

因为 **JIT 预热**。

刚启动时：
- 所有方法都是解释执行
- 类刚加载，各种缓存（反射缓存、字符串常量池、连接池）都是空的
- Spring 的懒加载组件还没初始化

跑几分钟后：
- 热点方法被 JIT 编译成机器码，快 10~100 倍
- 各种缓存命中
- 连接池已建立

**实践意义**：
1. 压测前必须预热（否则测的是解释器性能）
2. 线上发布要做**灰度 + 预热**，别让新实例直接接全量流量
3. 可以用 `-XX:+AlwaysPreTouch`、`-XX:TieredStopAtLevel` 等参数调整预热行为

</details>

**Q7：你的同事把 `public class UserService` 写在了 `UserSvc.java` 里，编译报错。为什么？怎么改？**

<details>
<summary>参考答案</summary>

**报错**：
```
错误: 类 UserService 是公共的, 应在名为 UserService.java 的文件中声明
```

**原因**：Java 规定，一个 `.java` 文件里最多只能有一个 `public` 类，且**文件名必须与这个 public 类的名字完全一致**（含大小写）。

**改法**（二选一）：
1. 把文件重命名为 `UserService.java`（推荐）
2. 去掉 `public`，改成 `class UserService`（不推荐，会导致其他包无法访问）

</details>

---

## 8. 延伸阅读

| 想深入 | 看什么 |
|---|---|
| 字节码指令集 | 《JVM 规范》第 6 章 |
| 类加载机制 | 第 6 卷第 3 章《类加载与双亲委派》 |
| JIT 优化细节 | 《深入理解 Java 虚拟机》第 11 章 |
| JVM 内存模型 | 第 6 卷第 1 章《JVM 架构与内存区域》 |
| 各 JDK 版本差异 | 附录 A《版本迁移对照表》 |

---

**下一章** → 第 2 章《变量与类型：8 种基本类型、包装类、`var`》