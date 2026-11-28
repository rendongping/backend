# 附录 D · 速查手册

> **一句话结论**：**这是全书的「命令行 + 配置 + 参数」速查页**。不解释原理（原理去正文），只给「要敲什么、要配什么、默认值是多少」。
> **用法**：① 排查问题时直接翻；② 写配置时对照；③ 面试前扫一遍「数字」——**能说出默认值，是「真用过」的证据**。

---

## 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 1. 出问题时你第一反应敲什么命令 | §1~§6 |
| 2. 关键配置的默认值你知道吗 | 每节的「默认值」列 |
| 3. 你知道「改了要重启什么」吗 | 各节末尾的「生效方式」 |

---

## 目录

| 节 | 内容 |
|---|---|
| §1 | JDK / JVM 命令 |
| §2 | JVM 参数速查 |
| §3 | MySQL 命令与参数 |
| §4 | Redis 命令与配置 |
| §5 | Nginx 配置片段 |
| §6 | Docker / K8s 命令 |
| §7 | Spring Boot 配置项 |
| §8 | Linux 排查命令 |
| §9 | 数字速记表 |
| §10 | 端口与默认凭据 |

---

## §1 JDK / JVM 命令

### 1.1 进程与概览

```bash
jps -l                      # 列出 Java 进程（-l 显示主类全名，-v 显示 JVM 参数）
jps -lv                     # 最常用：PID + 主类 + JVM 参数
jcmd                        # 列出所有 Java 进程（JDK 7+ 推荐，替代 jps）
jcmd <pid> help             # 列出该进程支持的所有诊断命令
jcmd <pid> VM.version       # JVM 版本
jcmd <pid> VM.flags         # 生效的 JVM 参数
jcmd <pid> VM.system_properties
jcmd <pid> VM.command_line  # 启动命令行
```

### 1.2 堆与 GC

```bash
jstat -gc <pid> 1000 10     # 每 1s 打印 1 次，共 10 次（最常用）
jstat -gcutil <pid> 1000    # 百分比形式（更直观）
jstat -gccause <pid> 1000   # 附带「上次 GC 原因」
jstat -class <pid>          # 类加载统计
jstat -compiler <pid>       # JIT 编译统计

jmap -heap <pid>            # 堆摘要（会 STW，生产慎用）
jmap -histo <pid> | head -20        # 对象直方图（会 STW）
jmap -histo:live <pid> | head -20   # 只统计存活对象（触发 Full GC，慎用）
jmap -dump:live,format=b,file=/tmp/heap.hprof <pid>   # 堆转储（STW，慎用）
```

**`jstat -gc` 列含义**：

| 列 | 含义 |
|---|---|
| S0C/S1C | Survivor0/1 容量（KB） |
| S0U/S1U | Survivor0/1 已用 |
| EC/EU | Eden 容量/已用 |
| OC/OU | 老年代容量/已用 |
| MC/MU | Metaspace 容量/已用 |
| CCSC/CCSU | 压缩类空间容量/已用 |
| YGC/YGCT | Young GC 次数/总耗时（秒） |
| FGC/FGCT | Full GC 次数/总耗时 |
| GCT | 总 GC 耗时 |

**判读**：`OU` 持续上涨且 Full GC 后不降 → 内存泄漏。

### 1.3 线程

```bash
jstack <pid> > /tmp/stack.txt        # 线程栈
jstack -l <pid>                      # 附带锁信息（找死锁）
jstack -F <pid>                      # 强制 dump（进程无响应时）
jcmd <pid> Thread.print              # 等价于 jstack

# 找最忙线程
top -Hp <pid>                        # 按 CPU 排序的线程
printf '%x\n' <tid>                  # 线程 ID 转 16 进制
grep -A 30 'nid=0x<hex>' /tmp/stack.txt

# 统计线程状态
grep 'java.lang.Thread.State' /tmp/stack.txt | sort | uniq -c | sort -rn
```

**死锁特征**：`Found one Java-level deadlock:` 后跟两个线程互相 `waiting to lock`。

### 1.4 堆外与原生

```bash
jcmd <pid> VM.native_memory summary     # 需启动加 -XX:NativeMemoryTracking=summary
jcmd <pid> VM.native_memory detail
jcmd <pid> VM.metaspace                 # Metaspace 详情
jcmd <pid> GC.heap_info                 # 堆使用情况（比 jmap 轻）
jcmd <pid> GC.class_histogram           # 等价 jmap -histo
jcmd <pid> GC.heap_dump /tmp/h.hprof    # 等价 jmap -dump
```

### 1.5 运行时诊断

```bash
jcmd <pid> Thread.print
jcmd <pid> VM.uptime
jcmd <pid> VM.system_properties
jcmd <pid> JFR.start duration=60s filename=/tmp/a.jfr   # 启动 JFR（低开销）
jcmd <pid> JFR.dump filename=/tmp/a.jfr
jcmd <pid> JFR.stop
```

### 1.6 Arthas 常用

```bash
# 启动
java -jar arthas-boot.jar            # 选进程号

# 类与方法
sc -d com.example.UserService        # 查类（-d 详情）
sm -d com.example.UserService getUser # 查方法
jad com.example.UserService          # 反编译
watch com.example.UserService getUser '{params, returnObj, throwExp}' -x 2
trace com.example.UserService getUser # 调用链耗时（-n 5 限制次数）
monitor -c 5 com.example.UserService getUser   # 每 5s 统计 RT/成功率
stack com.example.UserService getUser          # 谁调用了它

# 线程与 JVM
thread                  # 线程列表（按 CPU 排序）
thread -n 3             # CPU 最高的 3 个线程栈
thread -b               # 找阻塞其他线程的线程
dashboard               # 实时面板
heapdump /tmp/h.hprof   # 堆转储
vmtool --action getInstances --className com.example.Foo --limit 10
```

**⚠️ 生产注意**：`trace`/`watch` 有性能开销，必须 `-n` 限次数。

---

## §2 JVM 参数速查

### 2.1 内存

| 参数 | 默认值 | 说明 |
|---|---|---|
| `-Xms` | 物理内存 1/64 | 初始堆 |
| `-Xmx` | 物理内存 1/4 | 最大堆（**建议 = Xms**，避免动态扩缩） |
| `-Xmn` | 堆的 1/3 | 新生代大小（G1 不推荐用） |
| `-Xss` | 1M（Linux x64） | 线程栈（大会减少可创建线程数） |
| `-XX:MetaspaceSize` | 21M | Metaspace 首次 GC 阈值 |
| `-XX:MaxMetaspaceSize` | 无限制 | Metaspace 上限（**建议设**） |
| `-XX:MaxDirectMemorySize` | = Xmx | 直接内存上限 |
| `-XX:MaxRAMPercentage` | 25.0 | 容器内按「容器内存」的百分比设堆（**推荐 60~75**） |
| `-XX:InitialRAMPercentage` | 1.56 | 初始堆百分比 |
| `-XX:+UseCompressedOops` | 堆 < 32G 时开 | 压缩指针 |
| `-XX:PretenureSizeThreshold` | 0 | 大对象直接进老年代（仅 Serial/ParNew 有效） |

### 2.2 收集器

| 参数 | 说明 |
|---|---|
| `-XX:+UseG1GC` | G1（JDK 9+ 默认） |
| `-XX:+UseZGC` | ZGC（JDK 21 分代 ZGC） |
| `-XX:+UseParallelGC` | 吞吐优先 |
| `-XX:+UseSerialGC` | 单核/小堆 |
| `-XX:MaxGCPauseMillis=200` | G1 目标停顿（**是目标不是保证**） |
| `-XX:G1HeapRegionSize=4m` | Region 大小（1~32M，2 的幂） |
| `-XX:InitiatingHeapOccupancyPercent=45` | G1 触发并发标记的堆占用（默认 45） |
| `-XX:ParallelGCThreads` | 并行 GC 线程数（默认 = CPU 核数，>8 时按 5/8 折算） |
| `-XX:ConcGCThreads` | 并发 GC 线程数（默认 ParallelGCThreads 的 1/4） |
| `-XX:+UseStringDeduplication` | G1 字符串去重（省内存，有 CPU 开销） |
| `-XX:SurvivorRatio=8` | Eden : 单个 Survivor = 8:1 |
| `-XX:MaxTenuringThreshold=15` | 晋升老年代的年龄阈值 |
| `-XX:+ParallelRefProcEnabled` | 并行处理引用（减少 GC 停顿） |

### 2.3 GC 日志（JDK 9+ 统一日志）

```bash
# 推荐配置
-Xlog:gc*:file=/var/log/gc.log:time,uptime,level,tags:filecount=10,filesize=50M

# 拆解
-Xlog:gc*            # 所有 gc 相关标签
:file=/path          # 输出到文件
:time,uptime,level,tags   # 装饰器
:filecount=10,filesize=50M # 滚动

# 常用变体
-Xlog:gc:file=gc.log                      # 只看 GC 事件
-Xlog:gc+heap=debug:file=gc.log           # 带堆详情
-Xlog:safepoint:file=sp.log               # 安全点日志
-Xlog:gc*:stdout:time                     # 输出到控制台
```

**JDK 8 写法（对照）**：`-Xloggc:/var/log/gc.log -XX:+PrintGCDetails -XX:+PrintGCDateStamps -XX:+UseGCLogFileRotation -XX:NumberOfGCLogFiles=10 -XX:GCLogFileSize=50M`

### 2.4 诊断与故障

| 参数 | 说明 |
|---|---|
| `-XX:+HeapDumpOnOutOfMemoryError` | OOM 时自动 dump（**生产必开**） |
| `-XX:HeapDumpPath=/path` | dump 路径 |
| `-XX:+ExitOnOutOfMemoryError` | OOM 直接退出（配合容器重启） |
| `-XX:ErrorFile=/path/hs_err_%p.log` | crash 日志路径 |
| `-XX:+DisableExplicitGC` | 忽略 `System.gc()` |
| `-XX:NativeMemoryTracking=summary` | 开启 NMT（有 5~10% 开销） |
| `-XX:+PrintFlagsFinal` | 打印所有参数最终值（排查「参数是否生效」） |
| `-XX:+UnlockExperimentalVMOptions` | 解锁实验参数 |
| `-XX:+AlwaysPreTouch` | 启动时预触内存页（启动慢但运行稳） |
| `-Djava.security.egd=file:/dev/./urandom` | 加快 SecureRandom 初始化 |

### 2.5 生产推荐模板

```bash
# 容器 4G 内存的服务
java -XX:MaxRAMPercentage=70.0 \
     -XX:InitialRAMPercentage=70.0 \
     -XX:+UseG1GC \
     -XX:MaxGCPauseMillis=200 \
     -XX:+HeapDumpOnOutOfMemoryError \
     -XX:HeapDumpPath=/data/dump \
     -XX:+ExitOnOutOfMemoryError \
     -Xlog:gc*:file=/data/log/gc.log:time,uptime,level,tags:filecount=10,filesize=50M \
     -Duser.timezone=Asia/Shanghai \
     -Dfile.encoding=UTF-8 \
     -jar app.jar
```

---

## §3 MySQL 命令与参数

### 3.1 连接与信息

```bash
mysql -h127.0.0.1 -P3306 -uroot -p

# 库内命令
SHOW DATABASES;
SHOW TABLES;
SHOW CREATE TABLE t\G
SHOW INDEX FROM t;
SHOW TABLE STATUS LIKE 't'\G
SHOW VARIABLES LIKE '%innodb%';
SHOW GLOBAL STATUS LIKE 'Threads_connected';
SELECT VERSION();
```

### 3.2 性能与执行计划

```sql
EXPLAIN SELECT ...;
EXPLAIN ANALYZE SELECT ...;      -- 8.0.18+，实际执行并给真实耗时
SHOW PROFILE;                    -- 5.7（8.0 已移除）
SHOW PROCESSLIST;                -- 当前连接
SELECT * FROM performance_schema.events_statements_summary_by_digest
 ORDER BY SUM_TIMER_WAIT DESC LIMIT 10;   -- 慢 SQL 汇总
SHOW ENGINE INNODB STATUS\G      -- 死锁 / 锁等待 / 事务
```

**EXPLAIN 关键列**：

| 列 | 关注点 |
|---|---|
| `type` | 优→劣：`system > const > eq_ref > ref > range > index > ALL`；出现 `ALL` 且行数大 → 要优化 |
| `key` | 实际用的索引；`NULL` = 没用索引 |
| `rows` | 预估扫描行数（越小越好） |
| `filtered` | 过滤后剩余百分比 |
| `Extra` | `Using index`（覆盖索引，好）、`Using filesort`（要排序，慎）、`Using temporary`（临时表，慎）、`Using index condition`（ICP） |

### 3.3 索引与锁

```sql
-- 索引
ALTER TABLE t ADD INDEX idx_a_b (a, b);
ALTER TABLE t ADD UNIQUE INDEX uk_x (x);
DROP INDEX idx_a_b ON t;

-- 锁
SELECT * FROM performance_schema.data_locks;        -- 8.0（5.7 是 innodb_locks）
SELECT * FROM performance_schema.data_lock_waits;   -- 锁等待
SELECT * FROM information_schema.innodb_trx;        -- 运行中的事务
SELECT * FROM sys.innodb_lock_waits;                -- sys 库视图（更好读）

-- 杀掉
KILL <connection_id>;
KILL QUERY <connection_id>;
```

### 3.4 关键参数

| 参数 | 默认值 | 建议 |
|---|---|---|
| `innodb_buffer_pool_size` | 128M | **物理内存 50~70%**（最重要） |
| `innodb_buffer_pool_instances` | 8（buffer pool ≥ 1G 时） | 每实例 ≥ 1G |
| `innodb_log_file_size` | 48M（8.0.30+ 动态） | 1~2G（大事务多则更大） |
| `innodb_flush_log_at_trx_commit` | 1 | 1（不丢）；2（性能，可能丢 1s） |
| `sync_binlog` | 1 | 1（不丢）；N（性能） |
| `innodb_io_capacity` | 200 | SSD 建议 2000~4000 |
| `innodb_flush_method` | fsync（Linux） | `O_DIRECT`（避免双缓冲） |
| `max_connections` | 151 | 按业务算；配合连接池 |
| `wait_timeout` | 28800 | 建议 600~1800；**要小于连接池 maxLifetime** |
| `interactive_timeout` | 28800 | 同上 |
| `long_query_time` | 10 | 建议 1（或 0.5） |
| `slow_query_log` | OFF | ON |
| `log_bin` | ON（8.0 默认） | ON（主从必需） |
| `binlog_format` | ROW（8.0 默认） | ROW |
| `binlog_expire_logs_seconds` | 2592000（30 天） | 按磁盘容量 |
| `transaction_isolation` | REPEATABLE-READ | RR（默认）或 RC（互联网常用） |
| `character_set_server` | utf8mb4（8.0 默认） | utf8mb4 |
| `sql_mode` | ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,... | 保留严格模式 |
| `innodb_lock_wait_timeout` | 50 | 5~10（快速失败） |
| `innodb_deadlock_detect` | ON | ON（高并发可关 + 靠超时） |
| `max_allowed_packet` | 64M（8.0） | 按批量大小 |

### 3.5 字符集

```sql
-- 建库建表
CREATE DATABASE db DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE TABLE t (...) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 8.0 默认排序规则 utf8mb4_0900_ai_ci（不区分大小写/重音）
-- 要区分大小写：utf8mb4_0900_as_cs / utf8mb4_bin
```

**⚠️ MySQL 的 `utf8` 是 3 字节（最多存 BMP），不是真 UTF-8。存 emoji 必须 `utf8mb4`。**

---

## §4 Redis 命令与配置

### 4.1 连接与信息

```bash
redis-cli -h 127.0.0.1 -p 6379 -a password
redis-cli --bigkeys              # 找大 key（会 SCAN 全库，生产低峰跑）
redis-cli --hotkeys              # 找热 key（需 maxmemory-policy 为 *lfu）
redis-cli --scan --pattern 'user:*' | head -20
redis-cli --latency              # 延迟
redis-cli --stat                 # 实时统计
redis-cli monitor                # 实时命令（**生产慎用，影响性能**）
redis-cli slowlog get 10         # 慢查询
```

### 4.2 库内命令

```
INFO                     # 全量信息
INFO memory              # 内存
INFO stats               # 命中率（keyspace_hits / keyspace_misses）
INFO replication         # 主从
INFO clients             # 连接数
INFO keyspace            # 各 db 的 key 数
DBSIZE                   # 当前 db key 数
CONFIG GET maxmemory
CONFIG SET maxmemory 4gb
CLIENT LIST              # 客户端列表
CLIENT KILL ID <id>
SLOWLOG GET 10
SLOWLOG RESET
MEMORY USAGE <key>       # 单个 key 内存
OBJECT ENCODING <key>    # 底层编码（ziplist/listpack/skiplist/intset）
TTL <key>
TYPE <key>
```

### 4.3 五大类型常用命令

| 类型 | 命令 |
|---|---|
| **String** | `SET k v EX 60 NX` / `GET` / `INCR` / `MSET` / `SETNX` / `GETSET` / `SETEX` |
| **Hash** | `HSET k f v` / `HGET` / `HGETALL` / `HINCRBY` / `HMGET` / `HDEL` |
| **List** | `LPUSH` / `RPUSH` / `LPOP` / `RPOP` / `LRANGE` / `BLPOP`（阻塞） |
| **Set** | `SADD` / `SMEMBERS` / `SISMEMBER` / `SINTER` / `SUNION` / `SDIFF` / `SPOP` |
| **ZSet** | `ZADD` / `ZRANGE` / `ZREVRANGE` / `ZRANGEBYSCORE` / `ZINCRBY` / `ZRANK` / `ZCARD` |

### 4.4 分布式锁（Lua）

```lua
-- 加锁（推荐用 SET 而不是 SETNX+EXPIRE）
SET lock:order:123 <uuid> NX EX 30

-- 解锁（必须比较 value）
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
else
    return 0
end
-- 执行：EVAL "<script>" 1 lock:order:123 <uuid>

-- 续期
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('expire', KEYS[1], ARGV[2])
else
    return 0
end
```

### 4.5 关键配置

| 配置 | 默认 | 建议 |
|---|---|---|
| `maxmemory` | 0（不限） | **必须设**（物理内存 50~75%） |
| `maxmemory-policy` | noeviction | 缓存：`allkeys-lru`；有冷热：`allkeys-lfu`；只缓存过期：`volatile-lru` |
| `maxmemory-samples` | 5 | 5~10（越大越接近精确 LRU） |
| `appendonly` | no | yes（要持久化时） |
| `appendfsync` | everysec | everysec（**不要 always**） |
| `save` | 3600 1 / 300 100 / 60 10000 | 按 RPO 调整；纯缓存可关 |
| `timeout` | 0 | 300（空闲连接超时） |
| `tcp-keepalive` | 300 | 300 |
| `maxclients` | 10000 | 按 fd 上限 |
| `slowlog-log-slower-than` | 10000（μs） | 10000（10ms） |
| `slowlog-max-len` | 128 | 128~1024 |
| `hash-max-listpack-entries` | 128 | 128 |
| `hash-max-listpack-value` | 64 | 64 |
| `zset-max-listpack-entries` | 128 | 128 |
| `list-max-listpack-size` | -2 | -2（8KB） |
| `lazyfree-lazy-expire` | no | yes（大 key 过期不阻塞） |
| `lazyfree-lazy-eviction` | no | yes |
| `lazyfree-lazy-server-del` | no | yes |
| `repl-backlog-size` | 1mb | 64mb（防主从断连全量同步） |
| `min-replicas-to-write` | 0 | 1（防脑裂） |
| `min-replicas-max-lag` | 10 | 10 |

### 4.6 集群

```bash
# 哨兵
redis-sentinel sentinel.conf
SENTINEL masters
SENTINEL get-master-addr-by-name mymaster

# Cluster
redis-cli --cluster create 1.1.1.1:6379 ... --cluster-replicas 1
redis-cli -c -p 7000 cluster info
redis-cli -c -p 7000 cluster nodes
redis-cli --cluster check 1.1.1.1:6379
CLUSTER KEYSLOT <key>
CLUSTER COUNTKEYSINSLOT <slot>
```

**Cluster 限制**：多 key 操作必须同 slot → 用 hash tag `{user1}:name`、`{user1}:age`。

---

## §5 Nginx 配置片段

### 5.1 反向代理 + keepalive（防 502）

```nginx
upstream backend {
    server 10.0.0.1:8080 weight=1 max_fails=2 fail_timeout=10s;
    server 10.0.0.2:8080 weight=1;
    keepalive 64;                       # 连接池大小
    keepalive_requests 1000;
    keepalive_timeout 60s;
}

server {
    location /api/ {
        proxy_pass http://backend/;     # 末尾 / → 替换前缀
        proxy_http_version 1.1;         # ① 必须
        proxy_set_header Connection ""; # ② 必须（清掉 close）
        # ③ upstream 里要有 keepalive —— 三行缺一不可

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_connect_timeout 3s;
        proxy_send_timeout 30s;
        proxy_read_timeout 30s;
        proxy_next_upstream error timeout http_502 http_503;
    }
}
```

### 5.2 限流

```nginx
# 定义在 http 块
limit_req_zone $binary_remote_addr zone=api:10m rate=10r/s;
limit_conn_zone $binary_remote_addr zone=conn:10m;

server {
    location /api/ {
        limit_req zone=api burst=20 nodelay;   # nodelay：突发不排队
        limit_conn conn 20;
        limit_req_status 429;
        limit_conn_status 429;
    }
}
```

### 5.3 压缩与缓存

```nginx
gzip on;
gzip_min_length 1k;
gzip_comp_level 5;
gzip_types text/plain text/css application/json application/javascript
           application/xml text/xml image/svg+xml;
gzip_vary on;

# 静态资源强缓存
location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff2?)$ {
    expires 30d;
    add_header Cache-Control "public, immutable";
    access_log off;
}

# HTML 不缓存
location ~* \.html$ {
    expires -1;
    add_header Cache-Control "no-cache, no-store, must-revalidate";
}
```

**⚠️ `add_header` 陷阱**：子块（location）里只要出现一个 `add_header`，父块的 `add_header` **全部不继承**。

### 5.4 location 优先级

```
=  （精确）          最高
^~ （前缀且不匹配正则）
~  （正则，区分大小写）
~* （正则，不区分）
最长前缀匹配          最低
```

### 5.5 HTTPS + HTTP/2

```nginx
server {
    listen 443 ssl http2;
    server_name example.com;

    ssl_certificate     /etc/nginx/ssl/fullchain.pem;
    ssl_certificate_key /etc/nginx/ssl/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256;
    ssl_prefer_server_ciphers off;
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 1d;
    ssl_stapling on;
    ssl_stapling_verify on;

    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
}
server {
    listen 80;
    server_name example.com;
    return 301 https://$host$request_uri;
}
```

### 5.6 常用排查

```bash
nginx -t                     # 测试配置
nginx -s reload              # 热加载
nginx -s quit                # 优雅退出
nginx -V                     # 编译参数（看有哪些模块）

# 日志格式（加 RT 和 upstream 耗时）
log_format main '$remote_addr - $remote_user [$time_local] "$request" '
                '$status $body_bytes_sent "$http_referer" "$http_user_agent" '
                'rt=$request_time urt=$upstream_response_time '
                'ua=$upstream_addr us=$upstream_status';

# 状态码统计（Top 10）
awk '{print $9}' access.log | sort | uniq -c | sort -rn | head -10
# 慢请求（rt > 1s）
awk -F'rt=' '{split($2,a," "); if (a[1]+0 > 1) print}' access.log
```

---

## §6 Docker / K8s 命令

### 6.1 镜像

```bash
docker build -t app:1.0.0 .
docker build -t app:1.0.0 -f Dockerfile.prod .
docker build --build-arg JAR_FILE=target/app.jar -t app:1.0.0 .
docker images
docker history app:1.0.0                  # 看每层大小（找「为什么镜像大」）
docker inspect app:1.0.0
docker tag app:1.0.0 registry/app:1.0.0
docker push registry/app:1.0.0
docker rmi app:1.0.0
docker image prune -a                     # 清理无用镜像
```

### 6.2 容器

```bash
docker run -d --name app -p 8080:8080 \
  -e SPRING_PROFILES_ACTIVE=prod \
  -v /data/logs:/app/logs \
  --memory=2g --cpus=2 \
  --restart=unless-stopped \
  app:1.0.0

docker ps -a
docker logs -f --tail 200 app
docker logs --since 10m app
docker exec -it app sh
docker inspect app --format '{{.State.Status}} {{.State.ExitCode}} {{.State.OOMKilled}}'
docker stats                              # 实时资源
docker top app
docker cp app:/app/logs/app.log ./
docker stop app && docker rm app
```

**⚠️ `ExitCode 137` = 128 + 9（SIGKILL）→ 通常是 OOMKilled。**

### 6.3 网络与卷

```bash
docker network create mynet
docker network ls
docker network inspect mynet
docker run --network mynet --name app1 ...
# 自定义网络里可用「容器名」做 DNS；默认 bridge 不行

docker volume create data
docker volume ls
docker volume inspect data
```

### 6.4 Compose

```bash
docker compose up -d
docker compose up -d --build
docker compose ps
docker compose logs -f app
docker compose down                    # 停并删容器（保留卷）
docker compose down -v                 # 连卷一起删（⚠️ 数据丢失）
docker compose config                  # 校验并展开配置
```

### 6.5 Dockerfile 最佳实践

```dockerfile
# 多阶段构建
FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /build
COPY pom.xml .
RUN mvn -B dependency:go-offline       # 先拷 pom 拉依赖（利用层缓存）
COPY src ./src
RUN mvn -B clean package -DskipTests

FROM eclipse-temurin:21-jre-alpine
RUN addgroup -S app && adduser -S app -G app
WORKDIR /app
COPY --from=build /build/target/app.jar app.jar
USER app                                # 非 root
ENV TZ=Asia/Shanghai \
    JAVA_OPTS="-XX:MaxRAMPercentage=70 -XX:+UseG1GC"
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=60s --retries=3 \
  CMD wget -qO- http://localhost:8080/actuator/health || exit 1
ENTRYPOINT ["sh", "-c", "exec java $JAVA_OPTS -jar app.jar"]
# exec 让 java 成为 PID 1（能收到 SIGTERM）
```

**关键点**：
- 依赖层与代码层分开（缓存）
- 同一层内 `apt install && rm -rf /var/lib/apt/lists/*`
- `.dockerignore` 排除 `.git`、`target`、`node_modules`
- 固定基础镜像版本（不用 `latest`）
- `exec` + `ENTRYPOINT` 数组形式 → 正确接收信号

### 6.6 K8s 常用

```bash
kubectl get pods -o wide
kubectl get pods -A
kubectl describe pod <pod>              # 看 Events（最重要的排查入口）
kubectl logs -f <pod> -c <container>
kubectl logs --previous <pod>           # 看「上一次崩溃」的日志（CrashLoopBackOff 必用）
kubectl exec -it <pod> -- sh
kubectl port-forward <pod> 8080:8080
kubectl top pod
kubectl top node
kubectl rollout restart deploy/<name>
kubectl rollout status deploy/<name>
kubectl rollout undo deploy/<name>
kubectl scale deploy/<name> --replicas=3
kubectl get events --sort-by=.lastTimestamp
```

**Pod 状态速查**：

| 状态 | 含义 | 常见原因 |
|---|---|---|
| `Pending` | 未调度 | 资源不足 / 亲和性不满足 / PVC 未绑定 |
| `ImagePullBackOff` | 拉不到镜像 | 镜像名错 / 私有仓库没配 secret |
| `CrashLoopBackOff` | 反复崩溃 | 启动报错 / Liveness 太严；`kubectl logs --previous` |
| `OOMKilled` | 被内核杀 | `resources.limits.memory` 太小 / `MaxRAMPercentage` 太高 |
| `Evicted` | 被驱逐 | 节点资源压力 |
| `Terminating` 卡住 | 不退出 | 没处理 SIGTERM / finalizer 卡住 |

---

## §7 Spring Boot 配置项

### 7.1 服务与端口

```yaml
server:
  port: 8080
  shutdown: graceful              # 优雅停机
  tomcat:
    threads:
      max: 200
      min-spare: 10
    max-connections: 8192
    accept-count: 100
    connection-timeout: 20s
  compression:
    enabled: true
    mime-types: application/json,text/html,text/css,application/javascript
    min-response-size: 2KB

spring:
  lifecycle:
    timeout-per-shutdown-phase: 30s
```

### 7.2 数据源（HikariCP）

```yaml
spring:
  datasource:
    url: jdbc:mysql://127.0.0.1:3306/db?useUnicode=true&characterEncoding=utf8&serverTimezone=Asia/Shanghai&rewriteBatchedStatements=true&useSSL=false
    username: root
    password: xxx
    driver-class-name: com.mysql.cj.jdbc.Driver
    hikari:
      minimum-idle: 10
      maximum-pool-size: 20          # 不是越大越好
      connection-timeout: 3000       # 拿连接超时（ms）
      idle-timeout: 600000           # 空闲回收（ms）
      max-lifetime: 1800000          # 30min，必须 < MySQL wait_timeout
      validation-timeout: 3000
      connection-test-query: SELECT 1   # MySQL 驱动 4.0+ 可省（用 isValid）
      pool-name: HikariPool-1
```

**池大小估算**：`连接数 ≈ CPU 核数 × 2 + 有效磁盘数`；实际要压测。

### 7.3 Redis

```yaml
# Boot 3.x
spring:
  data:
    redis:
      host: 127.0.0.1
      port: 6379
      password: xxx
      database: 0
      timeout: 3000ms
      connect-timeout: 3000ms
      lettuce:
        pool:
          max-active: 50
          max-idle: 20
          min-idle: 5
          max-wait: 3000ms
        shutdown-timeout: 200ms
```

**⚠️ Boot 2.x 是 `spring.redis.*`，3.x 改为 `spring.data.redis.*`（见附录 A）。**

### 7.4 MyBatis / MyBatis-Plus

```yaml
mybatis-plus:
  mapper-locations: classpath*:/mapper/**/*.xml
  type-aliases-package: com.example.entity
  configuration:
    map-underscore-to-camel-case: true
    cache-enabled: false            # 二级缓存默认关
    default-statement-timeout: 30
  global-config:
    db-config:
      id-type: auto
      logic-delete-field: deleted
      logic-delete-value: 1
      logic-not-delete-value: 0
```

### 7.5 日志

```yaml
logging:
  level:
    root: INFO
    com.example: DEBUG
  pattern:
    console: "%d{yyyy-MM-dd HH:mm:ss.SSS} [%thread] %-5level [%X{traceId}] %logger{36} - %msg%n"
  file:
    name: /data/log/app.log
  logback:
    rollingpolicy:
      max-file-size: 100MB
      max-history: 30
      total-size-cap: 3GB
```

### 7.6 监控

```yaml
management:
  endpoints:
    web:
      exposure:
        include: health,info,metrics,prometheus
  endpoint:
    health:
      show-details: always
      probes:
        enabled: true               # 开启 liveness/readiness
  health:
    db:
      enabled: true
  metrics:
    tags:
      application: ${spring.application.name}
```

### 7.7 常用开关

```yaml
spring:
  main:
    allow-circular-references: false   # Boot 2.6+ 默认 false（不要打开）
    allow-bean-definition-overriding: false
  jackson:
    date-format: yyyy-MM-dd HH:mm:ss
    time-zone: Asia/Shanghai
    default-property-inclusion: non_null
    serialization:
      write-dates-as-timestamps: false
  servlet:
    multipart:
      max-file-size: 10MB
      max-request-size: 20MB
  mvc:
    pathmatch:
      matching-strategy: path_pattern_parser   # Boot 3 默认
```

---

## §8 Linux 排查命令

### 8.1 CPU

```bash
top -Hp <pid>                    # 进程内线程 CPU 排序
pidstat -u 1 -p <pid>            # 每进程 CPU
mpstat -P ALL 1                  # 每核 CPU
uptime                           # 负载（1/5/15 分钟）
```

### 8.2 内存

```bash
free -h
vmstat 1 5                       # si/so 非 0 → 内存不足在换页
pidstat -r 1 -p <pid>            # 进程内存
cat /proc/<pid>/status | grep VmRSS
smem -t -k                       # 更准的内存统计（含共享内存）
```

### 8.3 磁盘与 IO

```bash
df -h
du -sh /* 2>/dev/null | sort -rh | head
iostat -x 1 5                    # %util 接近 100 → IO 饱和
iotop -o                         # 哪些进程在 IO
lsof | grep deleted              # 已删除但被占用的文件（磁盘不释放的原因）
```

### 8.4 网络

```bash
ss -s                            # 连接统计
ss -lntp                         # 监听端口
ss -antp | awk '{print $1}' | sort | uniq -c   # 连接状态统计
netstat -anp | grep TIME_WAIT | wc -l
tcpdump -i eth0 -nn port 8080 -w /tmp/a.pcap
curl -o /dev/null -s -w 'dns:%{time_namelookup} conn:%{time_connect} ttfb:%{time_starttransfer} total:%{time_total}\n' http://x
mtr -r -c 10 <host>              # 路由 + 丢包
```

### 8.5 文件与句柄

```bash
ulimit -n                        # 单进程 fd 上限
cat /proc/<pid>/limits           # 进程实际限制
ls /proc/<pid>/fd | wc -l        # 当前 fd 数
lsof -p <pid> | wc -l
```

### 8.6 时间与进程

```bash
date; timedatectl                # 时区（容器里常是 UTC）
ps -ef --forest
pstree -p <pid>
strace -p <pid> -f -T            # 系统调用（⚠️ 有开销）
```

---

## §9 数字速记表

> **面试时能说出这些数字，比说「大概」「很快」强一百倍。**

### 9.1 Redis

| 指标 | 数量级 |
|---|---|
| 单机 QPS | 10 万（读）/ 8 万（写） |
| 单命令延迟 | 0.1ms 级（网络 RTT 另算） |
| 同机房 RTT | 0.1~0.5ms |
| 跨机房 RTT | 30~50ms |
| 定期删除频率 | 每秒 10 次，每次抽样 20 个 key |
| 默认 `maxmemory-samples` | 5 |
| 慢查询阈值默认 | 10000 μs = 10ms |
| 主从全量同步 | 与数据量成正比（GB 级 = 分钟级） |
| Cluster slot 数 | 16384 |
| 单 key 建议上限 | value ≤ 10KB；集合元素 ≤ 5000 |
| 单实例建议内存 | ≤ 16G（RDB fork 会翻倍） |

### 9.2 MySQL

| 指标 | 数量级 |
|---|---|
| B+ 树高度 | 3~4 层（千万级数据） |
| 单页大小 | 16KB |
| 一次磁盘 IO | 0.1ms（SSD）/ 10ms（HDD） |
| 主键建议 | 自增 bigint（8 字节） |
| 单表建议行数 | ≤ 2000 万（经验值，按行宽调整） |
| 索引数建议 | ≤ 5 个 |
| 连接数建议 | 应用侧总连接 ≤ `max_connections` 的 80% |
| 主从延迟（同机房） | ms 级 |
| 主从延迟（跨机房） | 10~100ms |

### 9.3 JVM

| 指标 | 数量级 |
|---|---|
| 对象头 | 12B（压缩指针）/ 16B（无压缩） |
| 对象对齐 | 8B |
| 默认新生代占比 | 1/3 |
| Eden : S0 : S1 | 8 : 1 : 1 |
| 晋升年龄阈值 | 15 |
| 压缩指针上限 | 堆 < 32G |
| 默认线程栈 | 1M |
| G1 Region | 1~32M（默认按堆大小算，约 2048 个 Region） |
| 可创建线程数上限 | 数千（受 `ulimit -u` 和内存限制） |

### 9.4 并发与线程池

| 指标 | 数量级 |
|---|---|
| CPU 密集线程数 | N + 1 |
| IO 密集线程数 | N × (1 + 等待/计算) |
| 线程上下文切换 | 1~10 μs |
| `synchronized` 无竞争 | 20 ns 级 |
| CAS 操作 | 10 ns 级 |
| 虚拟线程创建 | ~1 μs（平台线程 ~1 ms） |
| 虚拟线程数量级 | 百万级 |

### 9.5 网络与超时

| 项 | 建议值 |
|---|---|
| 连接超时（connect） | 1~3s |
| 读超时（read） | 按 P99 的 2~3 倍（常见 3~10s） |
| Feign 默认超时 | 60s（**必须改**） |
| 网关超时 | 略大于后端超时 |
| Nginx `proxy_read_timeout` | 30s（长连接/SSE 另配） |
| 重试次数 | 2~3 次，指数退避 |
| 重试层级 | **只在一层重试**（否则 3×3×3=27 倍） |

---

## §10 端口与默认凭据

### 10.1 常用端口

| 端口 | 服务 |
|---|---|
| 22 | SSH |
| 80 / 443 | HTTP / HTTPS |
| 3306 | MySQL |
| 6379 | Redis |
| 26379 | Redis Sentinel |
| 16379 | Redis Cluster 总线（端口+10000） |
| 5672 / 15672 | RabbitMQ（AMQP / 管理台） |
| 9092 | Kafka |
| 2181 | ZooKeeper |
| 8848 / 9848 / 9849 | Nacos（HTTP / gRPC / gRPC） |
| 8080 | Tomcat / Spring Boot 默认 |
| 8081 | 常见第二个服务 |
| 9090 | Prometheus |
| 3000 | Grafana |
| 9200 | Elasticsearch |
| 9411 | Zipkin |
| 8858 | Sentinel Dashboard（常见） |
| 2375 / 2376 | Docker API（⚠️ 不要暴露公网） |
| 6443 | K8s API Server |
| 10250 | Kubelet |

### 10.2 默认凭据（仅本地开发）

| 服务 | 默认 |
|---|---|
| MySQL | `root` / 空（首次需设） |
| Redis | 无密码，db 0~15 |
| RabbitMQ | `guest` / `guest`（仅 localhost） |
| Nacos 1.x | `nacos` / `nacos` |
| Nacos 2.x | 首次启动需设密码 |
| Elasticsearch 8.x | 首次启动生成密码 |
| Grafana | `admin` / `admin`（首次强制改） |
| MinIO | `minioadmin` / `minioadmin` |

**⚠️ 生产必须全部改掉，且不要暴露管理端口到公网。**

---

## §11 自测：你能不看就说出吗

| # | 问题 | 答案在 |
|---|---|---|
| 1 | `jstat -gc` 里哪个列能看出内存泄漏 | §1.2 |
| 2 | 容器 4G，`MaxRAMPercentage` 设多少 | §2.5 |
| 3 | JDK 9+ 的 GC 日志参数怎么写 | §2.3 |
| 4 | `EXPLAIN` 的 `type` 优劣顺序 | §3.2 |
| 5 | `innodb_buffer_pool_size` 设多少 | §3.4 |
| 6 | Redis 缓存场景 `maxmemory-policy` 选哪个 | §4.5 |
| 7 | Nginx keepalive 的三行配置 | §5.1 |
| 8 | `location` 的优先级顺序 | §5.4 |
| 9 | Docker `ExitCode 137` 是什么意思 | §6.2 |
| 10 | Boot 3 的 Redis 配置前缀 | §7.3 |
| 11 | 怎么找「已删除但磁盘没释放」的文件 | §8.3 |
| 12 | Redis 单机 QPS 量级 | §9.1 |
| 13 | 为什么重试只能在一层做 | §9.5 |
| 14 | Nacos 2.x 需要开几个端口 | §10.1 |

---

## 12. 延伸阅读

| 主题 | 去哪看 |
|---|---|
| 参数「为什么这么设」 | 各卷正文章节 |
| 版本迁移 | **附录 A** |
| 易错点 | **附录 B** |
| 面试追问 | **附录 C** |
| JVM 参数详解 | 第 6 卷第 7 章 |
| MySQL 调优 | 第 7 卷第 11 章 |
| Redis 配置 | 第 10 卷第 2、3 章 |
| Nginx 配置 | 第 10 卷第 8 章 |
| Docker | 第 10 卷第 9 章 |

---

## 本章小结

```
速查手册的用法：
  ① 排查时：先看 §8（Linux）→ §1（JVM）→ 对应中间件节
  ② 写配置时：对照默认值，问「为什么要改」
  ③ 面试前：只扫 §9（数字）和 §10（端口）

最重要的 10 个数字：
  Redis 单机 10 万 QPS
  跨机房 RTT 30~50ms
  B+ 树 3~4 层
  单表 2000 万行
  压缩指针上限 32G
  容器堆占比 60~75%
  连接超时 1~3s，读超时 3~10s
  重试 2~3 次且只在一层
  Redis Cluster 16384 slot
  线程数 CPU密集 N+1 / IO密集 N×(1+W/C)

最后一句：
  「能说出默认值，说明你真配过；
    能说出为什么改，说明你真踩过。」
```

---

→ 返回 [阅读指南](./00-阅读指南.md)