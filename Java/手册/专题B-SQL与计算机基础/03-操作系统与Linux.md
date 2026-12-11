# 第 3 章 · 操作系统、Linux 与部署

> **一句话结论**：操作系统通过进程、虚拟内存和系统调用管理资源；Linux 部署的关键是明确进程由谁启动、工作目录和环境是什么、日志到哪里、异常退出如何重启以及资源不足怎样排查。

## 0. 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 进程与线程有什么区别 | 第 5 卷并发基础 |
| JVM 堆、栈和直接内存是什么 | 第 6 卷运行时数据区 |
| BIO/NIO 与阻塞有什么关系 | [专题 A 第 5 章](../专题A-工程化与语言进阶/05-Java-IO与NIO.md) |

## 1. 它解决什么问题

Java 代码最终仍要使用 CPU、内存、文件、Socket 和系统时钟。操作系统负责隔离和调度这些资源，Linux 命令与服务管理则让应用能够部署、观察和恢复。

## 2. 核心原理

### 2.1 进程、线程与上下文切换

进程拥有独立的虚拟地址空间和资源集合，同一进程内线程共享大部分进程资源，但各自拥有执行上下文和栈。

```text
进程创建/销毁：地址空间、资源表等，成本较高
线程创建/销毁：执行上下文、栈等，成本相对较低
上下文切换：保存当前执行状态，恢复另一个执行状态
```

常见线程状态包括运行、就绪、阻塞和等待。线程数超过 CPU 可并行能力后，增加线程主要增加排队和切换，不会线性增加吞吐。

### 2.2 虚拟内存与缺页

每个进程看到连续的虚拟地址空间，操作系统和硬件通过页表把它映射到物理页：

```text
虚拟地址 → MMU/页表 → 物理地址
              ↓ 缺页
        分配物理页或从存储换回
```

- 分页减少外部碎片并支持按需加载和换页。
- 分段按逻辑区域管理地址空间，现代通用系统更常见的是分页及段页式结合。
- LRU、CLOCK 等页面置换策略决定内存紧张时淘汰哪些页。
- 频繁换页会形成抖动，CPU 大量时间用于处理缺页而不是业务。

JVM 的堆、元空间、线程栈和直接内存最终都落在进程地址空间中。容器限制还需要同时考虑这些内存，而不只是 `-Xmx`。

### 2.3 用户态、内核态与系统调用

文件、网络和内存映射等特权操作需要通过系统调用进入内核。用户态/内核态切换以及数据复制都有成本。

“零拷贝”通常指减少不必要的 CPU 数据复制和上下文切换，例如合适的 `sendfile` 路径，并不意味着整个处理过程完全没有复制或没有成本。

### 2.4 IO 模型的联系

阻塞、非阻塞描述调用是否等待；同步、异步关注结果由谁等待或通知。IO 多路复用让一个线程管理多个连接的就绪事件，但业务处理仍可能阻塞，需要结合线程模型分析。

## 3. 正确用法

### 3.1 文件、权限与管道

```bash
pwd
ls -lah
mkdir -p /tmp/java-demo && cd /tmp/java-demo
cp app.jar app.jar.bak
mv app.jar.bak backup/
find /var/log -maxdepth 2 -type f -name '*.log'

chmod 640 app.conf
chown app:app app.jar app.conf
```

权限由所有者、所属组和其他人三类读、写、执行位组成。不要对配置、密钥和目录一律 `chmod 777`。

管道与重定向：

```bash
ps -ef | grep '[j]ava'
grep -n 'ERROR' app.log | tail -20
command > output.log 2>&1
command < input.txt
```

`>` 会截断目标文件，`>>` 追加；不确定时先确认文件内容。

### 3.2 进程、资源与网络

```bash
ps -ef --forest
top
top -Hp <pid>
kill -TERM <pid>
free -h
df -h
du -sh /var/log/*
ss -lntp
curl -v --connect-timeout 3 http://127.0.0.1:8080/health
```

先发送 SIGTERM 让应用优雅退出，确认无响应后再评估 SIGKILL。`kill -9` 不会给应用执行关闭钩子的机会。

日志检索：

```bash
tail -f app.log
less app.log
grep -n 'traceId=abc' app.log
awk '{print $1}' access.log | sort | uniq -c | sort -rn | head
sed -n '100,160p' app.log
```

### 3.3 一次最小 jar 部署

开发验证可临时运行：

```bash
nohup java -jar /opt/app/app.jar > /opt/app/app.log 2>&1 &
echo $!
```

长期服务使用 systemd。先创建专用低权限用户和目录，再配置 `/etc/systemd/system/java-demo.service`：

```ini
[Unit]
Description=Java Demo Service
After=network-online.target

[Service]
Type=simple
User=app
Group=app
WorkingDirectory=/opt/app
ExecStart=/usr/bin/java -XX:MaxRAMPercentage=70.0 -jar /opt/app/app.jar
SuccessExitStatus=143
Restart=on-failure
RestartSec=5
TimeoutStopSec=30
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

启动与检查：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now java-demo
sudo systemctl status java-demo
journalctl -u java-demo -n 100 --no-pager
```

`Restart=on-failure` 不能代替健康检查和告警；配置变更后要重新加载并观察实际状态。

### 3.4 日志轮转

`/etc/logrotate.d/java-demo` 示例：

```text
/opt/app/logs/*.log {
    daily
    rotate 14
    maxsize 100M
    missingok
    notifempty
    compress
    delaycompress
    copytruncate
}
```

`copytruncate` 适合不能重新打开日志文件的应用，但复制与截断之间可能产生少量日志丢失。应用支持按大小和日期滚动时，优先使用应用自身的滚动策略，避免双层轮转。

### 3.5 SSH、压缩与 Vim

```bash
ssh user@server
scp app.jar user@server:/tmp/
tar -czf app.tar.gz app/
tar -xzf app.tar.gz -C /tmp/
vim app.conf
```

Vim 最低掌握：按 `i` 插入，按 Esc 回普通模式，`:wq` 保存退出，`:q!` 放弃修改退出，`/keyword` 搜索。

## 4. 版本与环境对照

| 场景 | 建议 |
|---|---|
| Windows 学习 Linux | 使用 WSL2 或 Linux 虚拟机，保持路径和权限语义一致 |
| `netstat` 老教程 | 新环境优先 `ss`，理解旧命令即可 |
| `service app start` 老教程 | 现代发行版通常使用 `systemctl` |
| 容器部署 | systemd 概念仍有助于理解主机，但应用生命周期交由编排系统管理 |
| 只看 `-Xmx` 估算进程内存 | 同时检查 RSS、元空间、线程栈、直接内存和容器限制 |

## 5. 对比与选型

| 需求 | 方案 |
|---|---|
| 临时本地验证 | 前台运行或 nohup，记录 PID 和日志 |
| 虚拟机长期服务 | systemd + 专用用户 + journald/滚动日志 |
| 容器长期服务 | 容器健康检查、重启策略和资源限制 |
| 应用支持日志滚动 | 使用应用滚动，避免重复 logrotate |
| 线上 CPU 高 | top → 线程 → JFR/jstack/perf 等，按证据深入 |

## 6. 常见坑

1. **线程数当成吞吐越高越好**：CPU、锁和下游容量决定上限。
2. **只看 Java 堆判断 OOMKilled**：容器杀掉的是整个进程，堆外内存同样计入。
3. **生产长期使用 nohup**：缺少统一重启、权限、日志和开机管理。
4. **systemd 工作目录错误**：相对路径配置和日志可能找不到。
5. **直接 `kill -9`**：可能造成数据不一致和恢复成本，应先优雅停止。
6. **应用与 logrotate 双重滚动**：可能产生丢日志、空文件或压缩冲突。

## 7. 自测

1. 为什么增加线程不一定提高吞吐？
2. 虚拟内存和缺页中断分别解决什么、带来什么成本？
3. 为什么容器只限制 `-Xmx` 仍可能 OOMKilled？
4. systemd 相比 nohup 多提供哪些能力？
5. 为什么不能把零拷贝理解为完全没有复制和开销？

**参考答案**：

1. 超过 CPU 和下游容量后，新增线程主要增加排队、切换和共享资源竞争。
2. 虚拟内存提供隔离和按需映射；缺页需要内核分配或换入页面，频繁时产生明显 IO 和调度成本。
3. RSS 还包括元空间、线程栈、直接内存、代码缓存和本地库等。
4. 开机启动、失败重启、权限隔离、停止超时、状态和统一日志管理。
5. 它只是减少部分数据复制与切换，仍有页表、DMA、协议和应用处理成本。

## 8. 延伸阅读

- [Linux man-pages](https://man7.org/linux/man-pages/)
- [systemd.service 文档](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html)
- [第 6 卷 JVM 线上排查](../第6卷-JVM与性能/08-性能诊断工具与线上排查.md)
- [下一章：专题通关与后续衔接](04-专题通关.md)

**下一章** → [专题通关与后续衔接](04-专题通关.md)
