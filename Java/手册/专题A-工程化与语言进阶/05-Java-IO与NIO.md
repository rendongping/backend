# 第 5 章 · Java IO、NIO 与网络编程

> **一句话结论**：字节流处理二进制，字符流按指定字符集处理文本，`Path`/`Files` 是现代文件 API；NIO 的 Channel、Buffer 和 Selector 分别负责数据传输、数据缓冲和就绪事件多路复用，不能把“非阻塞”简单理解成“业务一定更快”。

## 0. 前置自检

| 问题 | 答不上就去看 |
|---|---|
| `try-with-resources` 如何关闭资源 | 第 2 卷异常体系 |
| 为什么引用类型方法参数可能共享对象 | 第 1 卷数组与方法 |
| 线程阻塞和线程池有什么关系 | 第 5 卷可先读基础概念，学完后再回看 Selector |

## 1. 它解决什么问题

程序需要读取配置、保存文件、处理上传、调用网络服务。IO 编程的关键不只是 API，而是四个边界：

1. 字节与字符如何转换。
2. 资源如何可靠关闭。
3. 大数据如何分块而不是全部装入内存。
4. 等待网络或磁盘时，线程是否被占用。

## 2. 核心原理

### 2.1 字节、字符与编码

```text
文件/网络中的字节 → InputStreamReader(指定 UTF-8) → 字符
字符 → OutputStreamWriter(指定 UTF-8) → 文件/网络中的字节
```

`InputStream` / `OutputStream` 面向字节，`Reader` / `Writer` 面向字符。图片、压缩包和协议帧使用字节流；文本需要明确 UTF-8 等字符集，不能依赖平台默认编码。

### 2.2 缓冲与资源关闭

缓冲流减少频繁的小块系统调用，但不能替代正确的关闭。`try-with-resources` 会按声明逆序关闭资源；若主要操作和关闭都抛异常，关闭异常会被抑制并附加到主要异常上。

### 2.3 Channel、Buffer、Selector

- `Channel`：类似双向的数据通道，如 `FileChannel`、`SocketChannel`。
- `Buffer`：一块带位置状态的缓冲区，核心状态为 `position`、`limit`、`capacity`。
- `Selector`：监听多个非阻塞 Channel 的可读、可写、可连接等就绪事件。

Buffer 从写模式切换为读模式时调用 `flip()`：limit 设为当前 position，position 回到 0。`clear()` 准备再次写入，`compact()` 保留未读数据并腾出写入空间。

### 2.4 BIO、NIO、AIO

| 模型 | 等待方式 | Java API | 主要成本 |
|---|---|---|---|
| BIO | 读/连接时线程阻塞 | `Socket`、`ServerSocket` | 大量连接需要大量线程或受控线程池 |
| NIO | 可非阻塞，Selector 处理就绪事件 | `SocketChannel`、`Selector` | 状态机和缓冲区处理更复杂 |
| AIO | 完成通知或回调 | `AsynchronousSocketChannel` | 编程模型与平台实现更复杂 |

NIO 也支持阻塞模式；是否非阻塞由 Channel 配置决定。Selector 解决的是连接等待管理，不会让单次磁盘读写自动变快。

## 3. 正确用法

### 3.1 现代文件 API

下面是完整可运行示例：

```java
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.List;

public class FileDemo {
    public static void main(String[] args) throws IOException {
        Path path = Path.of("target", "demo.txt");
        Files.createDirectories(path.getParent());
        Files.writeString(
                path,
                "第一行\n第二行\n",
                StandardCharsets.UTF_8,
                StandardOpenOption.CREATE,
                StandardOpenOption.TRUNCATE_EXISTING,
                StandardOpenOption.WRITE);

        List<String> lines = Files.readAllLines(path, StandardCharsets.UTF_8);
        System.out.println(lines);
    }
}
```

`readAllLines` 和 `readString` 适合小文件。大文件使用流式读取、缓冲区或 `Files.lines`；`Files.lines` 返回的 Stream 也应使用 try-with-resources 关闭。

### 3.2 分块复制

```java
import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;

public class CopyDemo {
    public static void main(String[] args) throws IOException {
        Path source = Path.of("source.bin");
        Path target = Path.of("target.bin");
        try (InputStream in = new BufferedInputStream(Files.newInputStream(source));
             OutputStream out = new BufferedOutputStream(Files.newOutputStream(target))) {
            byte[] buffer = new byte[8192];
            int read;
            while ((read = in.read(buffer)) != -1) {
                out.write(buffer, 0, read);
            }
        }
    }
}
```

运行前准备 `source.bin`。注意 `write` 使用实际读取长度，不能每次写整个缓冲区。

### 3.3 TCP 服务端与客户端

服务端完整示例，一次处理一个客户端，便于观察 BIO 的阻塞：

```java
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;

public class EchoServer {
    public static void main(String[] args) throws IOException {
        try (ServerSocket server = new ServerSocket(8080);
             Socket socket = server.accept();
             BufferedReader in = new BufferedReader(new InputStreamReader(
                     socket.getInputStream(), StandardCharsets.UTF_8));
             PrintWriter out = new PrintWriter(new OutputStreamWriter(
                     socket.getOutputStream(), StandardCharsets.UTF_8), true)) {
            System.out.println("客户端已连接");
            String line;
            while ((line = in.readLine()) != null) {
                out.println("echo: " + line);
            }
        }
    }
}
```

客户端完整示例：

```java
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;

public class EchoClient {
    public static void main(String[] args) throws IOException {
        try (Socket socket = new Socket("127.0.0.1", 8080);
             PrintWriter out = new PrintWriter(new OutputStreamWriter(
                     socket.getOutputStream(), StandardCharsets.UTF_8), true);
             BufferedReader in = new BufferedReader(new InputStreamReader(
                     socket.getInputStream(), StandardCharsets.UTF_8))) {
            out.println("hello");
            System.out.println(in.readLine());
        }
    }
}
```

先启动服务端再启动客户端。生产服务端需要处理超时、协议边界、异常、线程上限和优雅关闭；本例的行协议只适合学习。

### 3.4 Selector 事件循环骨架

以下是片段，展示事件处理顺序，不包含注册和异常处理：

```java
while (running) {
    selector.select();
    var selected = selector.selectedKeys().iterator();
    while (selected.hasNext()) {
        SelectionKey key = selected.next();
        selected.remove();
        if (!key.isValid()) {
            continue;
        }
        if (key.isAcceptable()) {
            accept(key);
        }
        if (key.isReadable()) {
            read(key);
        }
        if (key.isWritable()) {
            write(key);
        }
    }
}
```

已处理的 key 要从 selected set 移除。读写前还要处理半包、粘包、写不完、连接关闭和取消事件；这正是 Netty 等框架存在的意义。

### 3.5 序列化与零拷贝

- Java 原生序列化依赖类结构，`serialVersionUID` 用于版本兼容判断；不要反序列化不可信数据。
- 跨系统数据通常选择 JSON、Protobuf 等明确协议。
- `FileChannel.transferTo` 可在合适场景减少用户态与内核态之间的数据复制，但收益取决于操作系统、文件和发送路径。

## 4. 版本对照

| 旧写法 | 当前建议 |
|---|---|
| `new File(...)` + 大量手工路径拼接 | `Path.of` + `Files` |
| 依赖平台默认字符集 | 显式 `StandardCharsets.UTF_8` |
| `finally` 中逐个关闭 | `try-with-resources` |
| 每连接 `new Thread` | 受控线程池、虚拟线程或合适的事件驱动模型 |
| 不可信输入原生反序列化 | 明确、安全的数据协议 |

## 5. 对比与选型

| 场景 | 建议 |
|---|---|
| 小型配置文件 | `Files.readString` / `writeString` |
| 大文件处理 | 缓冲流、分块或内存映射，并测量内存占用 |
| 少量连接、简单业务 | BIO + 有界执行模型，代码更直观 |
| 大量长连接 | Selector/Netty 等事件驱动方案 |
| 大量阻塞式调用 | 评估 JDK 21 虚拟线程，同时限制下游并发 |
| 跨系统对象传输 | 明确协议，不依赖 Java 原生序列化 |

## 6. 常见坑

1. **文本乱码**：读取和写入字符集不一致，或依赖不同机器的默认编码。
2. **输出少写或多写**：忽略 `read` 的实际返回值，应使用 `out.write(buffer, 0, read)`。
3. **Buffer 忘记 `flip()`**：写入后直接读会得到错误位置上的数据。
4. **把非阻塞等同于无限吞吐**：下游 DB、CPU 和业务锁仍会成为瓶颈。
5. **Selector 不处理半包**：一次 read 不保证得到一条完整业务消息。
6. **网络资源无超时**：连接、读取和写入都可能长期等待，应设置并测试超时策略。

## 7. 自测

1. 字节流和字符流的选择依据是什么？
2. `Buffer.flip()` 改变了哪两个关键状态？
3. Selector 解决什么问题，又不能解决什么问题？
4. 为什么行协议 `readLine()` 不适合直接作为所有生产协议？
5. 原生 Java 序列化为什么不能用于不可信输入？

**参考答案**：

1. 二进制使用字节流；文本使用字符流并明确字符集。
2. limit 变为写入时的 position，position 重置为 0，准备读取已写内容。
3. 它集中管理大量连接的就绪等待；不能消除业务阻塞、协议解析和下游容量限制。
4. 它需要明确换行与字符集，还存在超长行、二进制数据和消息边界等限制。
5. 不可信数据可能触发危险类构造与复杂对象图处理，应使用受限且明确的数据格式。

## 8. 延伸阅读

- [Java NIO API](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/nio/package-summary.html)
- [Java Files API](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/nio/file/Files.html)
- [下一章：反射、注解、动态代理与 SPI](06-反射与注解.md)
- 第 9 卷 Tomcat 的 NIO Connector，可在完成本章后阅读。

**下一章** → [反射、注解、动态代理与 SPI](06-反射与注解.md)
