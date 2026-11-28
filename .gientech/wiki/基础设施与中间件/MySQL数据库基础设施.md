# 基础设施与中间件 · MySQL 数据库基础设施

**本文档中引用的文件**
- [第7卷/00-本卷导读.md](../../../Java/手册/第7卷-数据库/00-本卷导读.md)(L1-L40)、(L148-L203)
- [第7卷/01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L33-L68)、(L461-L580)、(L584-L722)
- [第7卷/02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L313-L408)、(L410-L583)
- [第7卷/03-数据库设计与范式.md](../../../Java/手册/第7卷-数据库/03-数据库设计与范式.md)(L320-L438)
- [第7卷/04-B+树索引原理.md](../../../Java/手册/第7卷-数据库/04-B+树索引原理.md)(L36-L92)、(L184-L416)
- [第7卷/05-索引失效与最左前缀.md](../../../Java/手册/第7卷-数据库/05-索引失效与最左前缀.md)(L19-L138)、(L166-L290)
- [第7卷/06-EXPLAIN与执行计划.md](../../../Java/手册/第7卷-数据库/06-EXPLAIN与执行计划.md)(L53-L203)、(L254-L313)
- [第7卷/07-事务与隔离级别.md](../../../Java/手册/第7卷-数据库/07-事务与隔离级别.md)(L49-L133)、(L228-L266)
- [第7卷/08-MVCC原理.md](../../../Java/手册/第7卷-数据库/08-MVCC原理.md)(L1-L272)
- [第7卷/09-锁与死锁.md](../../../Java/手册/第7卷-数据库/09-锁与死锁.md)(L31-L210)、(L394-L405)、(L892-L895)
- [第7卷/10-三大日志与两阶段提交.md](../../../Java/手册/第7卷-数据库/10-三大日志与两阶段提交.md)(L246-L315)、(L409)
- [第7卷/11-慢查询优化与分页优化.md](../../../Java/手册/第7卷-数据库/11-慢查询优化与分页优化.md)(L42-L141)、(L159-L212)
- [第7卷/12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L21-L134)、(L263-L453)、(L590-L773)、(L779-L1155)
- [第7卷/13-本卷通关与易错点总表.md](../../../Java/手册/第7卷-数据库/13-本卷通关与易错点总表.md)(L8-L10)、(L60-L80)、(L143)、(L181-L195)、(L229-L239)、(L258-L299)、(L302-L380)
- [00-阅读指南.md](../../../Java/手册/00-阅读指南.md)(L113-L117)、(L195-L206)
- [Java后端学习规划.md](../../../Java/Java后端学习规划.md)(L204-L234)、(L370-L374)
- [业务逻辑层.md](../业务逻辑层/业务逻辑层.md)(L381-L382)
- [金额与时间业务规则.md](../业务逻辑层/金额与时间业务规则.md)(L269-L270)、(L484-L486)
- [技术栈与依赖.md](../技术栈与依赖.md)(L15-L16)

> **证据边界说明**：本仓库是纯 Markdown 知识仓库，已在仓库根目录与 `Java/` 全量检索 `pom.xml`、`build.gradle`、`application.yml`、`*.properties`、`Dockerfile`、`docker-compose.yml`、启动脚本，**均不存在**（同口径检索结论见 [技术栈与依赖.md](../技术栈与依赖.md)(L15-L16)）。因此本文所述「MySQL 数据库基础设施」**不是某个正在运行服务的实例配置**，而是手册第 7 卷所定义的一套 **MySQL 8.0 基础设施认知模型与工程规范**：架构分层事实、InnoDB 组件职责、字段与表设计规范、索引与执行计划判定标准、事务/MVCC/锁的行为规则、日志与两阶段提交机制、慢查询与深分页的诊断 SOP、生产参数模板，全部可回溯到 `Java/手册/第7卷-数据库/` 下的 14 个 Markdown 文件。文中出现的 `my.cnf` 片段、`SHOW ENGINE INNODB STATUS`、`EXPLAIN`、`pt-query-digest` 等，属于**手册正文给出的通用用法示例**，不代表本仓库存在可连接的 MySQL 实例；本文不虚构任何库表、连接串、实例地址或生产数据。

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

「MySQL 数据库基础设施」是手册第 7 卷围绕**「后端 80% 的性能问题出在数据库」**这一判断建立的完整能力体系。本卷明确声明其目标不是写 CRUD，而是讲清「为什么慢」和「为什么锁」两件事，并指出**索引、事务、锁、日志**这四件事决定了代码能否「上线不炸」。来源：[00-本卷导读.md](../../../Java/手册/第7卷-数据库/00-本卷导读.md)(L3-L4)

- **该模块的驱动场景**（导读给出的 9 组「线上现象 / 常见误判 / 真实原因」对照）：接口突然变慢且 DB CPU 100%，真因是少了一个索引导致全表扫描；加了索引还是不走，真因是隐式类型转换 / 函数包裹 / 最左前缀；索引存在但 `EXPLAIN` 仍是 `ALL`，真因是优化器成本估算放弃索引；两人同时下单库存超卖，真因是数据库层没有行锁/乐观锁；同一事务两次查询结果不同，真因是快照读 vs 当前读；死锁日志看不懂，真因是加锁顺序不一致；主从延迟读不到刚写的数据，真因是半同步/并行复制没配；深分页 `LIMIT 100000,10` 巨慢，真因是要扫描并丢弃前 10 万行；数据库重启丢数据，真因是 `innodb_flush_log_at_trx_commit` 配置。来源：[00-本卷导读.md](../../../Java/手册/第7卷-数据库/00-本卷导读.md)(L10-L20)
- **技术选型基线**：全卷以 **MySQL 8.0（8.0.30+）** 为准，并对 5.7/5.6 差异作旁注。关键版本节点为：默认字符集 `latin1` → `utf8mb4`、默认排序规则 `utf8mb4_general_ci` → `utf8mb4_0900_ai_ci`、查询缓存在 8.0 移除、`.frm` 文件 → 事务性数据字典、8.0 新增索引跳跃扫描（8.0.13+）/ 真正生效的降序索引 / 隐藏索引 / 函数索引 / Hash Join（8.0.18+）/ 窗口函数 / CTE / `EXPLAIN ANALYZE` / 原子 DDL。默认存储引擎与默认隔离级别（InnoDB + RR）在 5.7/8.0 一致。来源：[00-本卷导读.md](../../../Java/手册/第7卷-数据库/00-本卷导读.md)(L158-L183)、[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L584-L600)
- **能力验收口径**：规划侧把本模块拆成三周并给出可考核标准——第 19 周「能设计一张符合规范的业务表；能解释『有索引却不走』的 6 种原因；能读懂 `EXPLAIN` 并判断是否合格」；第 20 周「能说清 MVCC 如何实现可重复读；能说清 RR 与 RC 在加锁上的差异；能独立排查一次死锁」；第 21 周「能给出一次慢查询的完整优化路径；能说清深分页为什么慢并给出 3 种解法」。第 19 周末被设为「MySQL 索引通关」节点，第 23 周末「MySQL 事务/锁/优化」通关后即可投初级/实习岗。来源：[Java后端学习规划.md](../../../Java/Java后端学习规划.md)(L204-L234)、(L370-L374)
- **模块边界**：SQL 语法基础（`SELECT`/`JOIN`/`GROUP BY`）、存储过程/触发器/游标、MySQL 安装与运维（备份、升级、监控）、NoSQL（MongoDB、HBase，Redis 在第 10 卷）、数据仓库与 OLAP（ClickHouse、Doris）均不在本模块范围内。来源：[00-本卷导读.md](../../../Java/手册/第7卷-数据库/00-本卷导读.md)(L148-L154)
- **两处需要说明的口径差异**：
  1. [00-阅读指南.md](../../../Java/手册/00-阅读指南.md)(L195-L206) 为第 7 卷列出 **11 个主题条目**（MySQL 架构与存储引擎、数据类型与表设计、SQL 进阶、索引原理、索引失效与 `EXPLAIN`、事务与隔离级别、MVCC、锁与死锁、日志系统与两阶段提交、慢查询与深分页优化、主从复制与分库分表）；实际落盘文件采用「00 导读 + 01~12 章节」的另一种切分（把「索引失效」与「EXPLAIN」拆成两章，未单独成文「SQL 进阶」）。两者是主题清单与落盘文件的映射差异。
  2. [00-本卷导读.md](../../../Java/手册/第7卷-数据库/00-本卷导读.md)(L189-L203) 的章节导航表登记了 `01`~`13` 共 13 章，加上导读本身共 14 个文件；已在 `Java/手册/第7卷-数据库/` 实际检索确认**14 个文件全部落盘**（`13-本卷通关与易错点总表.md` 共 500 行）。因此导读中的每一章导航均可解析到真实文件，本文的复制/分片/超卖/幂等内容以第 12 章为证据，「现象 → 原理 → 定位 → 修复」的汇总视图与上线检查清单以第 13 章为证据。

**本节来源**
- [第7卷/00-本卷导读.md](../../../Java/手册/第7卷-数据库/00-本卷导读.md)(L3-L20)、(L148-L203)
- [第7卷/01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L584-L600)
- [00-阅读指南.md](../../../Java/手册/00-阅读指南.md)(L113-L117)、(L195-L206)
- [Java后端学习规划.md](../../../Java/Java后端学习规划.md)(L204-L234)、(L370-L374)

## 项目结构

该模块在仓库中的落点是 `Java/手册/第7卷-数据库/` 目录下的 **14 个 Markdown 文件（`00`~`13`）**，不是 Java 包结构，也不是可执行的 SQL 工程。每个文件承担基础设施认知链上的一个环节：

```mermaid
graph TB
  ROOT["Java/手册/第7卷-数据库/"]

  ROOT --> C00["00-本卷导读.md<br/>9 组现象对照 + 版本基线 + 章节导航"]
  ROOT --> C01["01-体系结构与InnoDB存储引擎.md<br/>三层架构 + InnoDB 组件 + 生产配置模板"]
  ROOT --> C02["02-数据类型与字符集选型.md<br/>整数/金额/时间/字符串/字符集/NULL"]
  ROOT --> C03["03-数据库设计与范式.md<br/>范式与反范式 + 主键策略 + 建表清单"]
  ROOT --> C04["04-B+树索引原理.md<br/>聚簇/二级索引 + 回表 + 覆盖索引 + 页分裂"]
  ROOT --> C05["05-索引失效与最左前缀.md<br/>最左前缀本质 + 范围中断 + ICP + 失效 7 场景"]
  ROOT --> C06["06-EXPLAIN与执行计划.md<br/>12 字段 + type/key_len/rows/Extra + 6 个案例"]
  ROOT --> C07["07-事务与隔离级别.md<br/>ACID + 四种隔离级别 + 快照读/当前读 + Spring 失效"]
  ROOT --> C08["08-MVCC原理.md<br/>隐藏字段 + undo 版本链 + ReadView + 可见性算法"]
  ROOT --> C09["09-锁与死锁.md<br/>锁分类全景 + 间隙锁/临键锁 + 死锁排查"]
  ROOT --> C10["10-三大日志与两阶段提交.md<br/>redo/undo/binlog 对比 + 2PC + 崩溃恢复"]
  ROOT --> C11["11-慢查询优化与分页优化.md<br/>慢日志 + 6 大原因 + 深分页三解法 + COUNT/JOIN"]
  ROOT --> C12["12-主从复制分库分表与高频实战.md<br/>三线程模型 + 半同步 + 并行复制 + 分片 + 超卖/幂等"]
  ROOT --> C13["13-本卷通关与易错点总表.md<br/>通关题 + 易错点总表 + 检查清单 + 跨卷衔接"]
```

**图表来源**
- [第7卷/00-本卷导读.md](../../../Java/手册/第7卷-数据库/00-本卷导读.md)(L26-L40)、(L189-L203)
- 各章节标题与二级小节，来自对 14 个文件的 `## / ###` 结构检索结果

章节与「核心产出」的对应关系（导读的结构表原文口径）：

| 章节 | 主题 | 核心产出 |
|---|---|---|
| 01 | MySQL 体系结构与 InnoDB 存储引擎 | 能说清一条 SQL 从连接到返回经过哪些组件 |
| 02 | 数据类型与字符集选型 | 能给出字段设计规范，避开 `NULL`/`utf8`/`TIMESTAMP` 坑 |
| 03 | 数据库设计与范式 | 能设计一张符合规范、可扩展的业务表 |
| 04 | B+ 树索引原理 | 能说清「为什么是 B+ 树」「聚簇索引 vs 二级索引」「回表」 |
| 05 | 索引失效与最左前缀 | 能解释「有索引却不走」的 7 种原因 |
| 06 | EXPLAIN 与执行计划 | 能读懂 `EXPLAIN` 并判断是否合格 |
| 07 | 事务与隔离级别 | 能说清 ACID、四种隔离级别、脏读/不可重复读/幻读 |
| 08 | MVCC 原理 | 能说清 undo log 版本链 + ReadView 如何实现 RR |
| 09 | 锁与死锁 | 能说清记录锁/间隙锁/临键锁，能独立排查死锁 |
| 10 | 三大日志与两阶段提交 | 能说清 redo/undo/binlog 的分工与崩溃恢复 |
| 11 | 慢查询优化与分页优化 | 能给出一次慢查询的完整优化路径 |
| 12 | 主从复制、分库分表与高频实战 | 能说清复制原理、延迟成因、超卖方案 |
| 13 | 本卷通关与易错点总表 | 通关题 + 50 条坑表 + 7 组检查清单（共 56 项）做自我验收 |

来源：[00-本卷导读.md](../../../Java/手册/第7卷-数据库/00-本卷导读.md)(L26-L40)、(L189-L203)

**第 13 章自身的一处标题与正文数量差异**：该章第一节标题写作「通关题（30 题）」，但按 `**N.**` 编号实际排到 **38 题**（分 A~E 五组，按 01~03、04~06、07~09、10、11~12 的章节归属分组）；第四节检查清单按 4.1~4.7 分 7 组共 56 个勾选框。本文引用该章数量时以正文实际条目数为准。来源：[13-本卷通关与易错点总表.md](../../../Java/手册/第7卷-数据库/13-本卷通关与易错点总表.md)(L8-L10)、(L143)、(L302-L379)

**第 5 章与第 13 章的一处口径差异**：第 5 章正文的标题与结构均为「索引失效的 **7 大场景**」（`05-索引失效与最左前缀.md` 第 2.4 节），而第 13 章通关题第 14 题把它汇总为「索引失效的 **8 种场景**」（多出的一条是 `ORDER BY` 与索引顺序不一致）。本文的失效场景表以第 5 章正文的 7 类为准，第 13 章的 8 条作为坑表补充。来源：[05-索引失效与最左前缀.md](../../../Java/手册/第7卷-数据库/05-索引失效与最左前缀.md)(L128)、[13-本卷通关与易错点总表.md](../../../Java/手册/第7卷-数据库/13-本卷通关与易错点总表.md)(L66-L68)

学习路径按导读给出三条：路线 A 面试冲刺（索引三连 → 事务与锁三连 → 日志/慢查询/通关表）、路线 B 实战能力（结构+类型+规范 → 索引三连 → 事务与锁三连 → 日志+复制 → 慢查询实战）、路线 C 深度研究（补充官方文档与专著，并自建主从 + 压测 + 看 `performance_schema`）。来源：[00-本卷导读.md](../../../Java/手册/第7卷-数据库/00-本卷导读.md)(L44-L73)

## 核心组件

### 组件一：MySQL 三层架构（连接层 / Server 层 / 存储引擎层）

MySQL 是三层结构，**日志归属是分层的核心判据**：

| 层 | 职责 | 关键事实 |
|---|---|---|
| **连接层** | 连接管理、认证、线程调度 | 一连接一线程模型；`max_connections` 默认 151；TCP 默认 3306，本机可用 Unix Socket 更快 |
| **Server 层** | 解析器、预处理器、优化器、执行器；**`binlog` 在此层** | 8.0 已移除查询缓存；跨引擎公共能力在此层 |
| **存储引擎层** | 数据的存储与读取；**`redo log` / `undo log` 在 InnoDB 层** | 业务表 99% 用 InnoDB；MyISAM 无事务、无行锁 |

来源：[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L33-L68)、(L115-L123)、(L186-L235)、(L394-L410)、(L625-L634)、(L657-L661)

**图表来源**
- [第7卷/01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L33-L68)

### 组件二：InnoDB 引擎核心子系统

| 子系统 | 作用 | 关键约束 |
|---|---|---|
| **Buffer Pool** | 缓存数据页与索引页，最小 IO 单位是 16KB 页 | 默认 128M 不适合生产，建议物理内存 60~75% |
| **LRU（young/old 分区）** | 防止全表扫描把热数据挤出（缓冲池污染） | 新页先进 old 区，停留超过 `innodb_old_blocks_time` 且再次访问才进 young 区 |
| **Change Buffer** | 合并二级索引的随机写，降低随机 IO | **唯一索引不能用**（必须立即读页判断唯一性） |
| **Adaptive Hash Index（AHI）** | 热点等值查询的辅助哈希索引，不是主索引 | 高并发下 `btr_search_latch` 等待多时可关闭 |
| **Doublewrite Buffer** | 防 16KB 页部分写入导致的页断裂 | 代价是双倍写；生产建议保持 ON（除非存储保证原子写） |
| **redo / undo / binlog** | 持久性 / 原子性与 MVCC / 复制与归档 | 三者分工与两阶段提交见「详细组件分析」 |

来源：[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L235-L350)、(L373-L393)、(L701-L705)、(L736-L752)

### 组件三：索引体系（B+ 树 / 聚簇索引 / 二级索引）

- **为什么是 B+ 树**：哈希不支持范围与排序；二叉树/红黑树太高（1000 万行约 24 层 ≈ 24 次 IO），B+ 树 3 层 ≈ 3 次 IO；B 树数据分散在所有节点，B+ 树非叶子只存 key（更矮）、叶子间有链表（范围查询只需遍历叶子）、查询性能稳定。来源：[04-B+树索引原理.md](../../../Java/手册/第7卷-数据库/04-B+树索引原理.md)(L36-L92)
- **聚簇索引 = 主键索引 = 整张表**：叶子存完整行；没有主键则用第一个 `UNIQUE NOT NULL`，都没有则用 6 字节隐式 `row_id`。随机主键（UUID）导致页分裂，顺序自增主键几乎不分裂。来源：[04-B+树索引原理.md](../../../Java/手册/第7卷-数据库/04-B+树索引原理.md)(L184-L209)、(L303-L325)
- **二级索引 + 回表**：二级索引叶子存「索引列 + 主键」，取整行需回聚簇索引再查一次；匹配行多时产生大量随机 IO，**优化器可能因此放弃索引走全表扫描**。来源：[04-B+树索引原理.md](../../../Java/手册/第7卷-数据库/04-B+树索引原理.md)(L210-L253)
- **覆盖索引**：查询列全在索引内则免回表，`Extra: Using index`，手册给出性能提升 2~10 倍（取决于回表次数）。来源：[04-B+树索引原理.md](../../../Java/手册/第7卷-数据库/04-B+树索引原理.md)(L255-L287)

### 组件四：并发控制体系（事务 / MVCC / 锁）

- **事务与隔离级别**：MySQL 默认 `REPEATABLE READ`（Oracle、PostgreSQL 默认 `READ COMMITTED`）。来源：[07-事务与隔离级别.md](../../../Java/手册/第7卷-数据库/07-事务与隔离级别.md)(L49-L58)
- **MVCC**：由「隐藏字段（`DB_TRX_ID`、`DB_ROLL_PTR`、`DB_ROW_ID`）+ undo log 版本链 + ReadView」三部分组成；**RC 与 RR 的唯一区别是 ReadView 的生成时机**。来源：[08-MVCC原理.md](../../../Java/手册/第7卷-数据库/08-MVCC原理.md)(L3-L6)、(L52-L111)、(L197-L235)
- **锁**：InnoDB 行锁**锁的是索引记录而不是数据行**，`WHERE` 无索引会退化为锁全表所有记录；RR 下用间隙锁/临键锁阻止插入以解决幻读。来源：[09-锁与死锁.md](../../../Java/手册/第7卷-数据库/09-锁与死锁.md)(L39-L68)、(L143-L210)

### 组件五：可靠性与可观测性体系（三大日志 + 诊断命令）

`redo log`（引擎层、物理日志、循环写、持久性）/ `undo log`（引擎层、逻辑日志、原子性 + MVCC）/ `binlog`（Server 层、逻辑日志、追加写、复制 + 归档）三者由**两阶段提交**保证一致。诊断侧统一入口是 `SHOW ENGINE INNODB STATUS`、`SHOW PROCESSLIST`、`information_schema.innodb_trx` 与慢查询日志。来源：[10-三大日志与两阶段提交.md](../../../Java/手册/第7卷-数据库/10-三大日志与两阶段提交.md)(L246-L308)、[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L519-L580)

### 组件六：扩展与高可用体系（主从复制 / 分库分表）

单实例之上，手册用第 12 章补齐「容量与可用性」这一层，其判据与前五组件直接耦合：

| 子能力 | 关键结论 | 与前序组件的耦合点 |
|---|---|---|
| **主从复制** | 三线程模型：主库 `Binlog Dump` → 从库 `IO Thread`（写 relay log）→ 从库 `SQL Thread`（重放） | 依赖 `binlog`（组件五）；`binlog_format = ROW` 才安全 |
| **复制模式** | 异步（默认，可能丢）/ 半同步（等 1 个从库确认，超时降级为异步）/ 全同步（几乎不用） | 与 `sync_binlog`、`innodb_flush_log_at_trx_commit` 共同决定丢数据窗口 |
| **主从延迟** | 6 大原因：从库配置差、单线程重放、大事务、大表 DDL、**无主键表**、从库扛读压力 | 「无主键表」直接回指表设计规范第 1 条 |
| **并行复制** | 5.6 按 schema（单库无效）→ 5.7 `LOGICAL_CLOCK` → 8.0 `WRITESET`（按行写集合判冲突） | — |
| **分库分表** | 水平分库/分表、垂直分库/分表四种；分片键四原则：高基数、查询必带、不可变、分布均匀 | 全局 ID 方案与「UUID 随机写导致页分裂」同源 |
| **高频实战** | 超卖四方案（原子更新 / 悲观锁 / 乐观锁 / Redis 预扣 + 异步落库）、幂等四方案（唯一索引 / Redis 锁 / 状态机 / Token） | 直接复用组件四的 `FOR UPDATE` 与乐观锁定义 |

来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L21-L134)、(L136-L163)、(L320-L453)、(L590-L773)

**本节来源**
- [第7卷/01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L33-L68)、(L235-L410)、(L519-L580)、(L625-L705)
- [第7卷/04-B+树索引原理.md](../../../Java/手册/第7卷-数据库/04-B+树索引原理.md)(L36-L92)、(L184-L287)、(L303-L325)
- [第7卷/07-事务与隔离级别.md](../../../Java/手册/第7卷-数据库/07-事务与隔离级别.md)(L49-L58)
- [第7卷/08-MVCC原理.md](../../../Java/手册/第7卷-数据库/08-MVCC原理.md)(L3-L6)、(L52-L111)、(L197-L235)
- [第7卷/09-锁与死锁.md](../../../Java/手册/第7卷-数据库/09-锁与死锁.md)(L39-L68)、(L143-L210)
- [第7卷/10-三大日志与两阶段提交.md](../../../Java/手册/第7卷-数据库/10-三大日志与两阶段提交.md)(L246-L308)
- [第7卷/12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L21-L163)、(L320-L453)、(L590-L773)

## 架构概览

一条 SQL 从连接到返回的完整旅程，以及各子系统在链路上的介入点：

```mermaid
graph TB
  APP["应用 / 连接池"] --> CONN["连接层<br/>认证 + 一连接一线程"]
  CONN --> PARSE["Server 层 解析器"]
  PARSE --> PRE["预处理器"]
  PRE --> OPT["优化器<br/>选索引 / 成本估算"]
  OPT --> EXEC["执行器<br/>权限与逐行判断"]
  EXEC --> ENG["存储引擎层 InnoDB"]

  ENG --> BP["Buffer Pool<br/>16KB 页缓存 + LRU young/old"]
  BP --> HIT{"页在内存?"}
  HIT -->|否| DISK["磁盘读页"]
  HIT -->|是| WORK["内存中修改页"]
  DISK --> WORK

  WORK --> UNDO["undo log<br/>旧版本 + 原子性"]
  WORK --> REDO["redo log（引擎层）<br/>prepare → commit"]
  EXEC --> BINLOG["binlog（Server 层）<br/>追加写"]

  REDO --> PC["后台线程刷脏页"]
  UNDO --> PURGE["purge 线程清理"]

  UNDO -.版本链.-> MVCC["MVCC / ReadView"]
  MVCC -.快照读.-> EXEC
```

**图表来源**
- [第7卷/01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L33-L68)、(L411-L459)、(L439-L459)
- [第7卷/08-MVCC原理.md](../../../Java/手册/第7卷-数据库/08-MVCC原理.md)(L70-L111)、(L248-L272)
- [第7卷/10-三大日志与两阶段提交.md](../../../Java/手册/第7卷-数据库/10-三大日志与两阶段提交.md)(L246-L302)

一条 `UPDATE` 的写入链路与日志时序（本模块最关键的可靠性设计）：

```mermaid
sequenceDiagram
  participant C as 客户端
  participant S as Server 层
  participant I as InnoDB

  C->>S : UPDATE t_user SET age = 20 WHERE id = 1
  S->>I : 调用引擎接口取 id=1 的行
  I->>I : 查 Buffer Pool，未命中则从 ibd 读页
  I->>I : 更新 Buffer Pool 中的页（内存中改）
  I->>I : 记录 undo log（旧值，用于回滚与 MVCC）
  I->>I : 记录 redo log（新值，写入 Log Buffer）
  C->>S : COMMIT
  S->>I : prepare（redo log 写入磁盘，标记 prepare）
  S->>S : 写 binlog 并 fsync
  S->>I : commit（redo log 标记 commit）
  S-->>C : OK
  I->>I : 脏页由后台线程异步刷盘（checkpoint）
```

两阶段提交要解决的是「redo log 与 binlog 是两个独立日志系统，只写一个就崩溃必然不一致」：先写 redo 后崩 → 主库有从库没有；先写 binlog 后崩 → 从库多出主库没有的数据。崩溃恢复的判定依据是 **redo `prepare` 状态 + binlog 完整性**（每个事务以 `XID` 事件结尾）：`prepare` + binlog 完整 → 提交；`prepare` + binlog 不完整 → 回滚；`commit` → 直接提交。来源：[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L411-L437)、[10-三大日志与两阶段提交.md](../../../Java/手册/第7卷-数据库/10-三大日志与两阶段提交.md)(L262-L308)

## 详细组件分析

### 一、MVCC 可见性判定（读不加锁的实现细节）

InnoDB 每行除业务字段外有 3 个隐藏字段：

| 隐藏字段 | 长度 | 含义 |
|---|---|---|
| `DB_TRX_ID` | 6 字节 | 最后修改这行的事务 ID（**只读事务不分配 `trx_id`**） |
| `DB_ROLL_PTR` | 7 字节 | 回滚指针，指向 undo log 中的上一个版本 |
| `DB_ROW_ID` | 6 字节 | 隐藏主键，**只有没有主键时才生成** |

来源：[08-MVCC原理.md](../../../Java/手册/第7卷-数据库/08-MVCC原理.md)(L52-L68)

`ReadView` 的四个关键字段与四步可见性算法：

| 字段 | 含义 |
|---|---|
| `m_ids` | 生成 ReadView 时**还没提交**的所有事务 ID（升序数组） |
| `m_up_limit_id` | `m_ids` 中的最小值（低水位） |
| `m_low_limit_id` | 生成 ReadView 时**下一个要分配**的事务 ID（高水位） |
| `m_creator_trx_id` | 创建该 ReadView 的事务 ID |

| 判定顺序 | 条件 | 结论 |
|---|---|---|
| ① | `trx_id == m_creator_trx_id` | 可见（自己改的） |
| ② | `trx_id < m_up_limit_id` | 可见（生成快照前已提交） |
| ③ | `trx_id >= m_low_limit_id` | 不可见（生成快照后才开启） |
| ④ | `m_up_limit_id <= trx_id < m_low_limit_id` | 在 `m_ids` 中 → 不可见；不在 → 可见 |

不可见则顺 `DB_ROLL_PTR` 取上一版本重复判定。来源：[08-MVCC原理.md](../../../Java/手册/第7卷-数据库/08-MVCC原理.md)(L113-L195)

**两个必须澄清的认知点**：
1. **RC 与 RR 的唯一区别是 ReadView 生成时机**——RC 每次 `SELECT` 生成新的，RR 只在事务第一次 `SELECT` 生成；隐藏字段、版本链、可见性算法完全相同。来源：[08-MVCC原理.md](../../../Java/手册/第7卷-数据库/08-MVCC原理.md)(L197-L235)
2. **「快照」不复制任何数据**——ReadView 只是 4 个数字/数组，数据仍实时从磁盘/内存读，读出后按 ReadView 判断可见性。因此 RR 事务开始时不会变慢，但**长事务会导致 undo log 无法清理**。来源：[08-MVCC原理.md](../../../Java/手册/第7卷-数据库/08-MVCC原理.md)(L237-L246)

**undo log 的清理条件与长事务放大效应**：purge 线程只在「没有任何 ReadView 需要该版本」时清理 undo。一个 10:00 开始且不提交的 RR 事务，会让 10:00 之后所有被修改行的旧版本都无法 purge → undo 表空间持续膨胀 → 版本链变长 → 查询变慢。观测口径是 `SHOW ENGINE INNODB STATUS` 的 `History list length` 与 `information_schema.INNODB_TRX` 最老事务。来源：[08-MVCC原理.md](../../../Java/手册/第7卷-数据库/08-MVCC原理.md)(L248-L272)、[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L681-L693)

### 二、索引失效的 7 大场景与最左前缀

联合索引 `(a, b, c)` 的排序规则是「先按 a，a 相同按 b，b 相同按 c」，因此 `a` 全局有序、`b` 只在 `a` 相同时有序、`c` 只在 `(a,b)` 相同时有序。`WHERE a=1 AND c=3` 只能用 `a` 定位，`c` 退化为 ICP 过滤。范围查询会**中断**后续列的定位能力（`a=1 AND b>2 AND c=3` 中 `c` 无法用于定位，但可通过索引条件下推 ICP 在引擎层过滤、减少回表，表现为 `Extra: Using index condition`）。来源：[05-索引失效与最左前缀.md](../../../Java/手册/第7卷-数据库/05-索引失效与最左前缀.md)(L36-L126)

| # | 失效场景 | 典型写法 | 手册给出的判据/修复 |
|---|---|---|---|
| ① | **隐式类型转换（最高频）** | `WHERE phone = 13800138000`（`phone` 为 `VARCHAR`） | 字符串列与数字比较 → 字符串列被转数字 → 索引失效；改为 `= '13800138000'` |
| ② | 函数/运算包裹列 | `WHERE DATE(created_at) = '2024-01-01'` | 改写为范围条件；或 8.0 建函数索引 |
| ③ | 前导通配符 | `WHERE name LIKE '%abc'` | 前导 `%` 无法定位 |
| ④ | 跳过最左列 | 索引 `(a,b)`，写 `WHERE b = 1` | 必须从最左列开始 |
| ⑤ | `OR` 混用（一侧无索引） | `WHERE a = 1 OR b = 2`（`b` 无索引） | 给 `b` 补索引或拆 `UNION ALL` |
| ⑥ | 优化器放弃索引 | 索引存在但 `type` 仍为 `ALL` | 成本估算认为回表代价高于全表扫描 |
| ⑦ | `!=` / `NOT IN` / `NOT EXISTS` | 否定条件 | 选择性差时优化器不走索引 |

来源：[05-索引失效与最左前缀.md](../../../Java/手册/第7卷-数据库/05-索引失效与最左前缀.md)(L23-L30)、(L128-L290)

**索引选择与代价的量化口径**：选择性 = 不重复值数 / 总行数，越接近 1 越好；前缀索引需前缀选择性接近完整列（> 0.9），且**不能用于覆盖索引、不能用于 `ORDER BY`**。8.0 提供 `INVISIBLE` 索引用于**安全删除索引**（先设不可见观察几天再删）。来源：[04-B+树索引原理.md](../../../Java/手册/第7卷-数据库/04-B+树索引原理.md)(L361-L416)、(L417-L441)

### 三、EXPLAIN 的合格判定标准

| 字段 | 合格标准 | 关键细节 |
|---|---|---|
| `type` | 单表至少 `range`，最好 `ref`/`const` | 排序：`system` > `const` > `eq_ref` > `ref` > `fulltext` > `ref_or_null` > `index_merge` > `range` > `index` > `ALL`；`ALL` 且表 > 10 万行必须处理；`index` 不一定优于 `ALL`；不建议 `index_merge`（说明联合索引没建对） |
| `key_len` | 用于反推联合索引用到第几列 | `utf8mb4` 下：`INT`=4、`BIGINT`=8、`DATE`=3、`DATETIME`=5、`CHAR(n)`=n×4、`VARCHAR(n)`=n×4+2、允许 `NULL` 再 +1 |
| `rows` / `filtered` | 预估返回 = `rows × filtered / 100` | `rows` 是采样估算值（来自 `innodb_index_stats`）；大批量导入/删除后、索引刚建好、`rows` 明显离谱时手动 `ANALYZE TABLE` |
| `Extra` | 见下表 | `Using temporary` + `Using filesort` 同时出现是最坏情况 |
| `select_type` | 识别 `DEPENDENT SUBQUERY`（相关子查询，性能杀手） | `id` 相同从上往下执行；`id` 不同越大越先执行 |

`Extra` 判定表：

| `Extra` 值 | 含义 | 评价 |
|---|---|---|
| `Using index` | 覆盖索引（不回表） | **最好** |
| `Using where` | Server 层再过滤 | 一般（正常） |
| `Using index condition` | 索引条件下推（ICP） | 好 |
| `Using temporary` | 用了临时表 | **差（必须优化）** |
| `Using filesort` | 额外排序（无法用索引顺序） | **差（必须优化）** |
| `Using join buffer` | 联表用了 join buffer | 差（关联字段没索引） |
| `Using MRR` / `Using index for group-by` / `Using index for skip scan` | 多范围读 / 索引分组 / 索引跳跃扫描（8.0.13+） | 好 |
| `Select tables optimized away` | 优化器直接从索引算出结果 | 极好 |
| `Impossible WHERE` | 条件永远为假 | 检查 SQL |

来源：[06-EXPLAIN与执行计划.md](../../../Java/手册/第7卷-数据库/06-EXPLAIN与执行计划.md)(L53-L183)

`EXPLAIN` 是估算，`EXPLAIN ANALYZE`（8.0.18+）会**真实执行**并给出 `actual time` / `rows` / `loops`，用于验证估算偏差。来源：[06-EXPLAIN与执行计划.md](../../../Java/手册/第7卷-数据库/06-EXPLAIN与执行计划.md)(L185-L211)

### 四、隔离级别与幻读的真实边界

| 隔离级别 | 脏读 | 不可重复读 | 幻读 | 实现手段 |
|---|---|---|---|---|
| READ UNCOMMITTED | 会 | 会 | 会 | 直接读最新数据 |
| READ COMMITTED | 不会 | 会 | 会 | **每次 `SELECT` 生成新 ReadView** |
| REPEATABLE READ（MySQL 默认） | 不会 | 不会 | 部分 | **事务第一次 `SELECT` 生成 ReadView** |
| SERIALIZABLE | 不会 | 不会 | 不会 | 所有 `SELECT` 加共享锁 |

MySQL 的 RR 比 SQL 标准更严格：快照读靠 MVCC 不出幻读，当前读靠间隙锁不出幻读。**唯一会幻读的场景是「快照读 + 当前读混用」**——先 `SELECT`（快照读 5 行），他人插入并提交，再 `UPDATE`（当前读，影响 6 行并把新行标记为本事务修改过），再 `SELECT` 就返回 6 行。生产规避方式是避免「先快照读、再当前读、再快照读」的混用模式。来源：[07-事务与隔离级别.md](../../../Java/手册/第7卷-数据库/07-事务与隔离级别.md)(L49-L115)

**快照读 vs 当前读**：只有普通 `SELECT` 是快照读（不加锁，读 ReadView 对应历史版本）；`SELECT ... FOR UPDATE`（排他）、`FOR SHARE`/`LOCK IN SHARE MODE`（共享）、以及隐式的 `UPDATE`/`DELETE`/`INSERT` 全部是当前读（读最新已提交版本并加锁）。来源：[07-事务与隔离级别.md](../../../Java/手册/第7卷-数据库/07-事务与隔离级别.md)(L117-L126)

### 五、锁体系与死锁

```mermaid
graph TB
  L["InnoDB 锁"] --> G["按粒度"]
  L --> M["按模式"]
  L --> T["按思想"]
  L --> O["其他"]

  G --> TL["表锁：表 S / 表 X / 意向锁 IS、IX"]
  G --> RL["行锁（锁索引记录，不是数据行）"]
  RL --> R1["记录锁 Record Lock"]
  RL --> R2["间隙锁 Gap Lock（仅 RR 生效，锁之间互相兼容）"]
  RL --> R3["临键锁 Next-Key Lock（左开右闭 (prev, current]）"]
  RL --> R4["插入意向锁 Insert Intention Lock"]

  M --> S["共享锁 S（读锁，可多持）"]
  M --> X["排他锁 X（写锁，独占）"]

  T --> P["悲观锁（FOR UPDATE，阻塞等待）"]
  T --> O2["乐观锁（应用层 version 字段 + 重试，不是数据库锁）"]

  O --> A["自增锁 AUTO-INC Lock"]
  O --> D["元数据锁 MDL"]
```

**图表来源**
- [第7卷/09-锁与死锁.md](../../../Java/手册/第7卷-数据库/09-锁与死锁.md)(L39-L68)、(L176-L210)、(L892)

三条最关键的工程结论：
1. **行锁锁在索引上**：`WHERE` 条件没走索引 → 扫全表并锁所有记录（等价表锁效果，但仍是行锁）。规范要求 **`UPDATE`/`DELETE` 的 `WHERE` 条件必须有索引**。来源：[09-锁与死锁.md](../../../Java/手册/第7卷-数据库/09-锁与死锁.md)(L143-L174)
2. **间隙锁只在 RR 生效**，间隙锁之间互相兼容，唯一作用是阻止插入；这也是「为什么 RC 没有间隙锁」的答案所在。来源：[09-锁与死锁.md](../../../Java/手册/第7卷-数据库/09-锁与死锁.md)(L190-L205)、[Java后端学习规划.md](../../../Java/Java后端学习规划.md)(L222)
3. **`NOWAIT` 与 `SKIP LOCKED`**：`NOWAIT` 拿不到锁立即报错，`SKIP LOCKED` 跳过已锁行。手册把 `FOR UPDATE SKIP LOCKED` 作为「数据库任务队列」的标准实现——多个 worker 并发抢任务时各自拿到不同行，没有锁等待。来源：[09-锁与死锁.md](../../../Java/手册/第7卷-数据库/09-锁与死锁.md)(L96-L113)、(L893)

**死锁排查路径**：`SHOW ENGINE INNODB STATUS\G` → 找 `LATEST DETECTED DEADLOCK` 段 → 看两个事务各自的 `HOLDS` 与 `WAITING` → 定位加锁顺序不一致 → 修复方式是**按固定顺序加锁（如 id 升序）+ 应用层重试**。`ALTER TABLE` 需要 MDL 写锁，会被长事务持有的 MDL 读锁挡住导致后续所有查询排队，处理顺序是先 `KILL` 长事务、设置 `lock_wait_timeout`、再用 `pt-online-schema-change`/`gh-ost` 做在线 DDL。来源：[09-锁与死锁.md](../../../Java/手册/第7卷-数据库/09-锁与死锁.md)(L394-L405)、(L894-L895)

### 六、三大日志与两阶段提交

| | redo log | undo log | binlog |
|---|---|---|---|
| **层级** | InnoDB 引擎 | InnoDB 引擎 | **Server 层** |
| **类型** | 物理日志 | 逻辑日志 | 逻辑日志（`ROW` 是行级） |
| **内容** | 「页 X 偏移 Y 改成 Z」 | 「反向操作」 | 「SQL」或「行变更」 |
| **写入方式** | **循环写** | 随机写 | **追加写** |
| **作用** | 持久性 | 原子性 + MVCC | 复制 + 归档 |
| **是否可归档** | 否 | 否 | 是 |
| **刷盘参数** | `innodb_flush_log_at_trx_commit` | — | `sync_binlog` |
| **生命周期** | checkpoint 后覆盖 | purge 后清理 | 按时间/大小清理 |

来源：[10-三大日志与两阶段提交.md](../../../Java/手册/第7卷-数据库/10-三大日志与两阶段提交.md)(L247-L258)

**两阶段提交的存在理由**：redo log 与 binlog 是两个独立日志系统，若「先写 redo 后写 binlog」中途崩溃 → 主库有从库没有、用 binlog 恢复时该事务丢失；若「先写 binlog 后写 redo」中途崩溃 → 主库没有从库多。2PC 用 `prepare → 写 binlog → commit` 三步解决，崩溃恢复判定如下：

| redo log 状态 | binlog 是否存在 | 处理 |
|---|---|---|
| `prepare` | 存在且完整 | **提交**（说明 binlog 已写完） |
| `prepare` | 不存在/不完整 | **回滚**（从库不会有） |
| `commit` | — | 提交（正常） |

binlog 完整性靠「每个事务以 `XID` 事件结尾」判断。来源：[10-三大日志与两阶段提交.md](../../../Java/手册/第7卷-数据库/10-三大日志与两阶段提交.md)(L260-L308)

### 七、字段与表设计规范（落库契约）

手册给出的 10 条字段设计规范：

```
1. 每张表必须有主键（BIGINT UNSIGNED AUTO_INCREMENT）
2. 所有字段 NOT NULL + 默认值（除确实需要 NULL 的）
3. 金额用 DECIMAL(18,2) 或 BIGINT（分）
4. 时间用 DATETIME（不用 TIMESTAMP，除非跨时区）
5. 字符集统一 utf8mb4 + utf8mb4_0900_ai_ci
6. 字符串长度按实际需要（不要一律 255）
7. 状态用 TINYINT + 注释
8. 不用 ENUM / SET
9. 大文本用 TEXT，但不要 SELECT *
10. 二进制/文件存对象存储，DB 存 URL
```

来源：[02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L568-L583)

表设计规范清单（命名 / 主键 / 字段 / 索引 / 其他五组检查项）：

| 组 | 关键检查项 |
|---|---|
| 命名 | 表名与字段名小写下划线、不用保留字；索引名 `idx_字段1_字段2` / `uk_字段` / `pk`；每张表和每个字段必须有 `COMMENT` |
| 主键 | 必须有主键；`BIGINT UNSIGNED AUTO_INCREMENT`（或雪花）；不用 UUID / 复合主键（关联表除外） |
| 字段 | 全部 `NOT NULL + DEFAULT`（除确实需要 NULL）；金额 `DECIMAL(18,2)` 或 `BIGINT`（分）；时间 `DATETIME`；状态 `TINYINT` + 注释；不用 `ENUM`/`SET`；字符串长度按需 |
| 索引 | 主键 + 唯一索引 + 业务索引 ≤ 5 个；联合索引最左列是最高频查询条件；高频查询考虑覆盖索引；外键字段建索引（逻辑外键）；逻辑删除字段加入联合索引 |
| 其他 | `ENGINE=InnoDB`；`CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci`；有 `created_at` / `updated_at`；大表有 `deleted`（逻辑删除）+ 归档策略 |

来源：[03-数据库设计与范式.md](../../../Java/手册/第7卷-数据库/03-数据库设计与范式.md)(L320-L354)

**与业务规则层的衔接**：第 7 卷是本目录之外「金额与时间」业务规则在落库侧的落点。业务规则侧结论为 `DECIMAL(p,s)` 与 `NUMERIC(p,s)` 在 MySQL 中等价且精确、可用于金额，`BIGINT` 以分为单位范围 ±9.2×10^18；`DATETIME` 存字面值不转时区，`TIMESTAMP` 存 UTC 且读写按会话时区转换、存在 2038 问题（最大 `2038-01-19 03:14:07 UTC`）。来源：[金额与时间业务规则.md](../业务逻辑层/金额与时间业务规则.md)(L269-L270)、(L484-L486)、(L583)

**NULL 的六个可验证行为**（设计规范第 2 条的依据）：

| 行为 | 结论 |
|---|---|
| 三值逻辑 | `NULL = NULL` 结果是 `NULL` 不是 `1`，必须用 `IS NULL` / `IS NOT NULL` |
| `NOT IN` 子查询含 `NULL` | **结果永远是空集**；修复：子查询加 `WHERE age IS NOT NULL` |
| `COUNT` | `COUNT(*)` 与 `COUNT(1)` 等价统计所有行，`COUNT(列)` 排除 `NULL` |
| 索引 | `NULL` 会存入索引；`IS NULL` 可以用索引，`= NULL` 不能 |
| 唯一索引 | **唯一索引允许多个 `NULL`**（因为 `NULL != NULL`）；要求「唯一且非空」必须写 `NOT NULL UNIQUE` |
| 排序/分组 | `ORDER BY` 时 `NULL` 在 `ASC` 排最前；`GROUP BY` / `DISTINCT` 把所有 `NULL` 归为一组 |

实践结论：业务字段尽量 `NOT NULL` + 默认值；**索引列、`WHERE` 常用列必须 `NOT NULL`**；只在确实需要「未知」语义时用 `NULL`（如 `deleted_at`、`finished_at`）。来源：[02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L410-L498)

**字符集与排序规则**：`utf8` 是 `utf8mb3` 别名、只支持 3 字节、**已废弃且存不了 emoji**（报 `ERROR 1366`）；统一用 `utf8mb4`，8.0 默认排序规则 `utf8mb4_0900_ai_ci`。排序规则不一致会导致 `JOIN` 报 `Illegal mix of collations` 或隐式转换不走索引。5.7 默认 `latin1` 升级 8.0 后新老表字符集混用同样导致索引失效，迁移用 `ALTER DATABASE` + 逐表 `ALTER TABLE ... CONVERT TO`，但 `CONVERT TO` **会重建表**（大表需 `pt-online-schema-change`）。来源：[02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L313-L408)

**逻辑删除与唯一索引的冲突**：唯一索引 + 逻辑删除 → 删除后无法再插入相同值。手册给出三方案并明确**方案 3 最优**——用 `deleted_at DATETIME NULL` + `UNIQUE KEY uk_email (email, deleted_at)`，利用「唯一索引允许多个 `NULL`」这一特性。来源：[03-数据库设计与范式.md](../../../Java/手册/第7卷-数据库/03-数据库设计与范式.md)(L358-L379)

### 八、主从复制与延迟的真实判据

复制链路是三个线程接力，**延迟发生在最后一段**：

```mermaid
graph LR
  M1["主库 ① 更新数据"] --> M2["主库 ② 写 binlog"]
  M2 --> M3["主库 Binlog Dump 线程<br/>读 binlog 发给从库"]
  M3 --> S1["从库 IO Thread<br/>写 relay log"]
  S1 --> S2["从库 SQL Thread<br/>重放 relay log"]
  S2 --> S3["更新从库数据"]
```

**图表来源**
- [第7卷/12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L33-L61)

- **IO 线程与 SQL 线程分离**是延迟的结构性原因：IO 线程快速拉取 binlog（此时 `Seconds_Behind_Master` 可能不涨），SQL 线程慢慢重放（延迟就发生在这里）。因此 **`Seconds_Behind_Master = 0` 不代表没延迟**（IO 线程卡住时该值也可能是 0），要看 `Relay_Log_Space`、`Read_Master_Log_Pos`、`Exec_Master_Log_Pos`，或比对 `Retrieved_Gtid_Set == Executed_Gtid_Set`。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L104-L110)、(L1042-L1044)、(L828-L837)
- **`binlog_format = ROW` 是硬性结论**：`STATEMENT` 下 `NOW()`/`RAND()`/`UUID()` 主从执行结果不同；**RC 隔离级别 + `STATEMENT` 格式 = 主从数据必然不一致**（RC 允许幻读，重放时可能影响不同行数）。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L88-L100)
- **无主键表在 `ROW` 格式下会让延迟爆炸**：主库一条 `UPDATE ... WHERE name = 'abc'` 影响 1000 行，从库重放时若无主键需 1000 次全表扫描定位。这把「每张表必须有主键」从规范条目升级为可用性前提。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L123-L134)
- **并行复制的演进**：5.6 按 schema 并行（**单库场景无效**）→ 5.7 `LOGICAL_CLOCK`（同组提交的事务可并行）→ 8.0 `WRITESET`（按行写集合判冲突，不在同组提交只要改的行不冲突就能并行）。`slave_preserve_commit_order = 1` 必须开。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L136-L163)、(L966-L974)
- **半同步的降级保护**：`rpl_semi_sync_master_timeout` 超时后**退化为异步复制**，避免从库故障拖死主库；8.0.26+ 参数改名为 `source`/`replica`。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L71-L86)

### 九、分库分表的判据与代价

| 维度 | 手册结论 |
|---|---|
| **何时分** | 单表 > 500 万行 or 单库 > 200GB or QPS > 5000 |
| **分片键四原则** | 高基数（避免倾斜）、查询必带、不可变、分布均匀 |
| **典型分片键** | 订单 `user_id`、消息 `conversation_id`、日志 `created_at`（按月）、支付流水 `merchant_id` |
| **反面教材** | 用 `order_id` 分片（「我的订单列表」扫全分片）、用 `status` 分片（只有几个值严重倾斜）、`created_at` 做 HASH（范围查询扫全分片） |
| **必然付出的代价** | 跨库 JOIN、分布式事务、全局唯一 ID、跨库分页、跨库聚合、跨库排序、扩容迁移 |
| **全局 ID 推荐** | 号段模式 / 雪花算法 / Leaf、UidGenerator（生产首选）；**UUID 不推荐**（无序导致 B+ 树插入慢） |
| **扩容** | 取模分片扩容必然全量迁移 → 用**预分片（1024 逻辑分片）**或一致性哈希（迁移量 1/N） |

来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L375-L453)、(L546-L588)、(L854-L864)、(L1008-L1017)、(L1093-L1095)

两点与前序组件直接呼应的细节：
1. **跨库分页的内存代价可量化**：`LIMIT 1000, 10` 在 ShardingSphere 下被改写为**每个分片都执行 `LIMIT 0, 1010`**，再内存归并排序取第 1001~1010 条；分片越多内存压力越大（N × 1010 条）。这与第 11 章深分页「扫描并丢弃」是同一类问题在分布式下的放大版，解法同样是限制最大页数 / 游标分页 / 二次查询法。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L522-L544)、(L1069-L1073)、[11-慢查询优化与分页优化.md](../../../Java/手册/第7卷-数据库/11-慢查询优化与分页优化.md)(L102-L121)
2. **「基因法」是分片键冲突的标准解**：`database-strategy` 用 `user_id`、`table-strategy` 用 `order_id`，把 `user_id` 低位嵌入 `order_id`，保证同一用户的订单落同一库。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L513-L520)、(L1060-L1067)
3. **分库后 `@Transactional` 会静默失效**：跨库的两次写不在同一事务，注解不再提供原子性——这是第 7 章「Spring 事务失效 8 种场景」之外的第 9 种（架构层）失效。修复是本地消息表 / Seata / TCC，手册**推荐本地消息表**（业务操作与消息写入同一本地事务 + 异步发送重试）。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L1108-L1119)、(L885-L937)

### 十、超卖与幂等：并发控制规范的落地终点

超卖四方案的取舍（手册给出 TPS 与一致性对照）：

| 方案 | 核心 SQL/机制 | TPS | 一致性 | 适用 |
|---|---|---|---|---|
| **原子更新**（最简单） | `UPDATE t_stock SET qty = qty - 1 WHERE sku_id = 100 AND qty >= 1`，影响行数 0 即库存不足 | 1000~5000 | 强 | 普通商品 |
| 悲观锁 | `SELECT ... FOR UPDATE` 后判断再更新 | ~1000（行锁串行化） | 强 | 复杂判断 |
| 乐观锁 | `WHERE version = #{version} AND qty >= 1` | 1000~3000（高并发大量重试） | 强 | 冲突少 |
| **Redis 预扣 + 异步落库** | Redis `decrement` 挡流量 + MQ 削峰 + DB 兜底 | **10 万+** | 最终 | 秒杀 |

来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L594-L691)

方案四的四条关键设计中，**「数据库 SQL 兜底」是安全底线**：Redis 扣了但 DB 没扣（MQ 丢失、消费失败）会造成超卖，因此消费端仍要用 `WHERE qty >= 1` 的原子更新，失败则回滚 Redis。手册把「只用 Redis 不用 DB 兜底」列为坑十一。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L677-L682)、(L1121-L1128)

幂等四方案及其数据库侧要点：

| 方案 | 数据库侧要点 | 手册标注的坑 |
|---|---|---|
| **唯一索引** | `UNIQUE KEY uk_request_id (request_id)`；**优势是数据库保证、最可靠** | 坑十三：必须捕获 `DuplicateKeyException` 并返回已有结果，否则 500 |
| Redis 分布式锁 | 锁 value 要能区分请求，释放用 Lua 保证原子（防误删） | 坑十二：`setIfAbsent` 不设过期 → Redis 无限增长 |
| **状态机** | `UPDATE ... SET status='PAID' WHERE id=100 AND status='CREATED'`，影响行数 0 即幂等返回；**天然幂等、不需额外存储** | — |
| Token 机制 | 一次性 token，`Redis DEL` 返回 1 才继续 | — |

来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L693-L773)、(L1130-L1151)

**注意**：唯一索引防重的前提是「唯一索引对 `NULL` 放行多个」这一语义必须被规避——`request_id` 必须 `NOT NULL UNIQUE`，否则幂等失效（回指字段规范第 2 条）。来源：[02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L410-L498)、[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L697-L705)

## 配置参数详解

### 生产配置模板（8C16G，SSD）

手册第 1 章给出的 `my.cnf` 模板（**手册正文示例，非本仓库配置文件；本仓库不存在任何 `my.cnf`**）：

```ini
[mysqld]
# 内存
innodb_buffer_pool_size = 10G          # 60~75% 物理内存
innodb_buffer_pool_instances = 8        # 每实例 1G 以上
innodb_log_buffer_size = 64M

# 日志
innodb_log_file_size = 1G               # 越大写性能越好，但恢复慢
innodb_log_files_in_group = 2
innodb_flush_log_at_trx_commit = 1      # 1=最安全，2=性能好但可能丢 1s
sync_binlog = 1                         # 1=最安全

# IO
innodb_io_capacity = 2000               # SSD
innodb_io_capacity_max = 4000
innodb_flush_neighbors = 0              # SSD 关闭邻页刷新
innodb_read_io_threads = 8
innodb_write_io_threads = 8

# 并发
innodb_thread_concurrency = 0           # 0=不限制
innodb_purge_threads = 4
innodb_page_cleaners = 4

# 连接
max_connections = 500
wait_timeout = 600
interactive_timeout = 600

# 字符集
character_set_server = utf8mb4
collation_server = utf8mb4_0900_ai_ci

# 慢查询
slow_query_log = 1
long_query_time = 1
log_queries_not_using_indexes = 0       # 生产建议关（日志太多）
```

来源：[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L463-L503)

### 关键参数说明表

| 参数 | 默认 | 建议 | 说明 |
|---|---|---|---|
| `innodb_buffer_pool_size` | 128M | 物理内存 60~75% | **最重要**；默认值会让所有查询走磁盘、QPS 极低 |
| `innodb_log_file_size` | 48M | 1~2G | 越大写越快、恢复越慢；太小会频繁 checkpoint 导致刷脏页跟不上、写性能骤降（`innodb_log_waits` 增长） |
| `innodb_flush_log_at_trx_commit` | 1 | 1（金融）/ 2（一般） | `0`=每秒刷一次（丢 1 秒）；`1`=每次提交 fsync（不丢）；`2`=每次提交写 OS 缓存、每秒 fsync（MySQL 崩溃不丢，OS/断电丢 1 秒） |
| `sync_binlog` | 1 | 1 | 1=每次提交 fsync binlog |
| `innodb_io_capacity` | 200 | SSD 2000+ | 刷脏页速率 |
| `innodb_flush_neighbors` | 0（8.0） | 0 | SSD 关，HDD 开 |
| `innodb_doublewrite` | ON | ON | 防页断裂；关闭后断电可能导致数据损坏无法恢复 |
| `max_connections` | 151 | 按需（模板 500） | 连接数 ≈ `CPU 核数 × 2 + 磁盘数`，靠**连接池限流**而不是靠数据库扛 |
| `innodb_lock_wait_timeout` | 50 | 5~10 | 锁等待超时（秒） |
| `innodb_adaptive_hash_index` | ON | 高并发瓶颈时 OFF | 症状是 `SHOW ENGINE INNODB STATUS` 里 `btr_search_latch` 等待多 |
| `innodb_stats_persistent_sample_pages` | 20 | 按需 | 控制统计信息采样页数 |
| `optimizer_switch`（`index_condition_pushdown`） | on | on | ICP 开关 |

来源：[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L505-L517)、(L639-L705)、[05-索引失效与最左前缀.md](../../../Java/手册/第7卷-数据库/05-索引失效与最左前缀.md)(L122-L126)、[06-EXPLAIN与执行计划.md](../../../Java/手册/第7卷-数据库/06-EXPLAIN与执行计划.md)(L140-L146)

### 参数生效方式

| 类型 | 生效方式 | 手册示例 |
|---|---|---|
| 动态参数 | `SET GLOBAL` 立即生效，重启失效 | `innodb_buffer_pool_size`（8.0 支持在线调整） |
| 8.0.30+ 转动态 | 同上 | `innodb_log_file_size` |
| 静态参数 | 改 `my.cnf` + 重启 | — |
| 永久生效 | 改 `my.cnf` 或 `SET PERSIST`（8.0，写入 `mysqld-auto.cnf`） | `SET PERSIST innodb_buffer_pool_size = 10737418240;` |

来源：[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L707-L722)

### 日志与慢查询侧配置

| 项 | 配置 | 说明 |
|---|---|---|
| 慢查询日志 | `slow_query_log = 1`、`slow_query_log_file = /var/log/mysql/slow.log`、`long_query_time = 1`（建议 0.5~1）、`log_queries_not_using_indexes = 0` | 手册建议生产关闭「未走索引也记录」，日志量过大 |
| binlog 与恢复 | 第 10 章第 3.1 节「生产环境日志配置」 | 手册另有 `binlog` 格式、PITR 时间点恢复、`binlog2sql` 闪回、redo/binlog 增长监控、双 1 性能优化、大事务拆分等小节 |
| 隔离级别 | `SELECT @@transaction_isolation;`（8.0）/ `@@tx_isolation`（5.7 及以前）；`SET SESSION/GLOBAL TRANSACTION ISOLATION LEVEL ...` | 默认 `REPEATABLE-READ` |
| 字符集 | `character_set_server = utf8mb4`、`collation_server = utf8mb4_0900_ai_ci`；JDBC 侧 `characterEncoding=utf8mb4&connectionCollation=utf8mb4_0900_ai_ci` | 全库统一，避免 `JOIN` 排序规则不一致 |

来源：[11-慢查询优化与分页优化.md](../../../Java/手册/第7卷-数据库/11-慢查询优化与分页优化.md)(L43-L62)、[10-三大日志与两阶段提交.md](../../../Java/手册/第7卷-数据库/10-三大日志与两阶段提交.md)(L409)、(L426-L552)、[07-事务与隔离级别.md](../../../Java/手册/第7卷-数据库/07-事务与隔离级别.md)(L60-L72)、[02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L356-L375)

### 主从复制侧配置（手册第 12 章示例）

手册给出主从两端的 `my.cnf` 模板（同样为**手册正文示例，本仓库不存在这些配置文件**）：

| 端 | 参数 | 值 | 作用 |
|---|---|---|---|
| 主库 | `server-id` | 1 | 实例唯一标识 |
| 主库 | `log_bin` | `/var/log/mysql/binlog` | 开启 binlog |
| 主库 | `binlog_format` / `binlog_row_image` | `ROW` / `FULL` | 保证主从一致（见「详细组件分析·八」） |
| 主库 | `sync_binlog` / `innodb_flush_log_at_trx_commit` | 1 / 1 | 与第 1 章双 1 一致 |
| 主库 | `gtid_mode` / `enforce_gtid_consistency` | ON / ON | GTID 复制前提 |
| 从库 | `server-id` | 2 | 与主库不同 |
| 从库 | `relay_log` | `/var/log/mysql/relaylog` | 中继日志 |
| 从库 | `read_only` / `super_read_only` | ON / ON | 防从库被误写导致不一致（坑一） |
| 从库 | `slave_parallel_type` / `slave_parallel_workers` | `LOGICAL_CLOCK` / 8 | 并行复制，建议 worker = CPU 核数 |
| 从库 | `slave_preserve_commit_order` | 1 | **必须开**，保证提交顺序 |
| 半同步 | `rpl_semi_sync_master_enabled` / `_timeout` | 1 / 1000 | 超时后退化为异步（降级保护） |

来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L779-L808)、(L71-L86)、(L1034-L1040)

8.0 并行复制若要启用 `WRITESET` 依赖追踪，另需 `binlog_transaction_dependency_tracking = WRITESET` 并把 `slave_parallel_workers` 提到 16。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L148-L156)

## 使用示例

以下 SQL 均取自手册正文示例，用于说明规范如何落地，**不指向任何真实库表**。

### 规范建表示例（订单表）

```sql
CREATE TABLE `t_order` (
  `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  `order_no`      CHAR(32)        NOT NULL                COMMENT '订单号（业务唯一）',
  `user_id`       BIGINT UNSIGNED NOT NULL                COMMENT '用户 ID',
  `total_amount`  DECIMAL(18,2)   NOT NULL DEFAULT 0.00   COMMENT '订单总额（元）',
  `pay_amount`    DECIMAL(18,2)   NOT NULL DEFAULT 0.00   COMMENT '实付金额（元）',
  `status`        TINYINT         NOT NULL DEFAULT 0      COMMENT '0-待支付 1-已支付 2-已发货 3-已完成 4-已取消',
  `pay_type`      TINYINT         NOT NULL DEFAULT 0      COMMENT '0-未支付 1-支付宝 2-微信 3-银行卡',
  `remark`        VARCHAR(500)    NOT NULL DEFAULT ''     COMMENT '备注',
  `ext`           JSON            NULL                    COMMENT '扩展字段',
  `paid_at`       DATETIME        NULL                    COMMENT '支付时间（未支付为 NULL）',
  `created_at`    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at`    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  `deleted`       TINYINT         NOT NULL DEFAULT 0      COMMENT '逻辑删除 0-正常 1-删除',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_order_no` (`order_no`),
  KEY `idx_user_created` (`user_id`, `created_at`),
  KEY `idx_status_created` (`status`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='订单表';
```

该示例逐条对应「主键 `BIGINT UNSIGNED`、状态 `TINYINT` + 注释、金额 `DECIMAL(18,2)`、时间 `DATETIME`、变长用 `VARCHAR(500)` 而非一律 255、扩展字段用 `JSON`、业务唯一号用定长 `CHAR(32)`、逻辑删除字段、索引命名 `uk_` / `idx_字段1_字段2`、表与字段全部带 `COMMENT`、`InnoDB` + `utf8mb4_0900_ai_ci`」。来源：[02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L585-L612)

### 覆盖索引（消除回表）

```sql
-- 列表页常用查询
SELECT id, name, avatar FROM t_user WHERE status = 1 LIMIT 20;

-- 建覆盖索引（InnoDB 二级索引自动包含主键 id，所以 id 不用显式加）
KEY idx_status_name_avatar (status, name, avatar)
```

来源：[04-B+树索引原理.md](../../../Java/手册/第7卷-数据库/04-B+树索引原理.md)(L277-L286)

### 前缀索引选择性测算

```sql
SELECT
  COUNT(DISTINCT LEFT(email, 10)) / COUNT(*) AS sel_10,
  COUNT(DISTINCT LEFT(email, 15)) / COUNT(*) AS sel_15,
  COUNT(DISTINCT LEFT(email, 20)) / COUNT(*) AS sel_20,
  COUNT(DISTINCT email) / COUNT(*) AS sel_full
FROM t_user;
-- 目标：前缀选择性接近完整列（> 0.9）
```

来源：[04-B+树索引原理.md](../../../Java/手册/第7卷-数据库/04-B+树索引原理.md)(L376-L388)

### 8.0 索引运维能力

```sql
-- 函数索引：让 WHERE LOWER(name) = 'bob' 走索引（表达式必须完全一致）
ALTER TABLE t_user ADD KEY idx_lower_name ((LOWER(name)));

-- 不可见索引：安全删除索引——先设不可见，观察几天没影响再删
ALTER TABLE t_user ALTER INDEX idx_name INVISIBLE;
ALTER TABLE t_user ALTER INDEX idx_name VISIBLE;
```

来源：[04-B+树索引原理.md](../../../Java/手册/第7卷-数据库/04-B+树索引原理.md)(L390-L415)

### 数据库任务队列（并发抢任务）

```sql
SELECT * FROM t_task
WHERE status = 'PENDING'
ORDER BY id
LIMIT 1
FOR UPDATE SKIP LOCKED;
```

来源：[09-锁与死锁.md](../../../Java/手册/第7卷-数据库/09-锁与死锁.md)(L102-L113)

### 树形结构递归查询（8.0 CTE）

```sql
WITH RECURSIVE tree AS (
  SELECT id, parent_id, name, 0 AS level FROM category WHERE id = 1
  UNION ALL
  SELECT c.id, c.parent_id, c.name, t.level + 1
  FROM category c JOIN tree t ON c.parent_id = t.id
)
SELECT * FROM tree;
```

树形结构四种方案的取舍：邻接表（插入快、查子树递归慢，适合层级浅）、路径枚举（`LIKE 'x/y/%'`，移动要改所有子孙）、嵌套集（读多写少）、闭包表（通用）。来源：[03-数据库设计与范式.md](../../../Java/手册/第7卷-数据库/03-数据库设计与范式.md)(L419-L438)

### JSON 字段的适用边界

| 适用 | 不适用 |
|---|---|
| 扩展属性（不确定的字段） | 需要频繁查询/排序的字段 |
| 配置 | 需要强约束的字段 |
| 日志/埋点 | 需要 JOIN 的字段 |

结论：**核心字段用列，扩展字段用 JSON**；需要索引时用 8.0.17+ 生成列 + 索引。来源：[02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L500-L534)

### 防超卖的数据库兜底写法

```sql
UPDATE t_stock SET qty = qty - 1
WHERE sku_id = 100 AND qty >= 1;
-- 影响行数 = 0 → 库存不足
```

```java
int affected = stockMapper.deduct(skuId, qty);
if (affected == 0) {
    throw new BizException("库存不足");
}
```

该写法把「判断 + 扣减」压进一条 SQL 由数据库原子完成，是手册中所有高级方案（含 Redis 预扣）在消费端仍要保留的兜底。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L596-L609)、(L657-L682)

### 唯一索引幂等（必须处理异常）

```sql
CREATE TABLE t_order (
  id BIGINT PRIMARY KEY,
  request_id VARCHAR(64) NOT NULL,
  UNIQUE KEY uk_request_id (request_id)
);
```

```java
try {
    orderMapper.insert(order);
} catch (DuplicateKeyException e) {
    // 已存在，返回已有结果
    return orderMapper.selectByRequestId(requestId);
}
```

来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L699-L714)、(L1139-L1151)

### 状态机幂等（无需额外存储）

```sql
-- 订单状态：CREATED → PAID → SHIPPED → COMPLETED
UPDATE t_order SET status = 'PAID'
WHERE id = 100 AND status = 'CREATED';
-- 影响行数 = 0 → 状态不对，幂等返回
```

来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L749-L756)

### 分库分表后的查询合规对照

```java
// ✅ 带分片键（走单分片）
SELECT * FROM t_order WHERE user_id = 100 AND id = 1001;

// ❌ 不带分片键（扫所有分片）
SELECT * FROM t_order WHERE id = 1001;

// ❌ 跨分片 JOIN
SELECT * FROM t_order o JOIN t_user u ON o.user_id = u.id;

// ✅ 冗余字段避免 JOIN（表里已有 user_name 冗余字段）
SELECT * FROM t_order WHERE user_id = 100;
```

来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L866-L883)

### 本地消息表（跨库最终一致，手册推荐方案）

```sql
CREATE TABLE t_local_message (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  biz_id VARCHAR(64) NOT NULL,
  topic VARCHAR(64) NOT NULL,
  payload TEXT NOT NULL,
  status TINYINT NOT NULL,   -- 0=待发送 1=已发送 2=已消费
  retry_count INT DEFAULT 0,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uk_biz (biz_id)
);
```

核心思想：**业务操作和消息写入在同一个本地事务**，再由定时任务异步发送 + 重试保证消息一定发出。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L895-L937)

### 分批归档（避免大事务拖垮主从）

```sql
-- ① 建归档表（结构相同）
CREATE TABLE t_order_archive LIKE t_order;
-- ② 分批迁移，重复直到影响行数 = 0
INSERT INTO t_order_archive
SELECT * FROM t_order WHERE created_at < '2023-01-01' LIMIT 10000;
-- ③ 分批删除
DELETE FROM t_order WHERE created_at < '2023-01-01' LIMIT 10000;

-- 用分区表更简单（秒级）
ALTER TABLE t_order DROP PARTITION p2022;
```

手册明确警告：**不要一次删 100 万行**（大事务、binlog 暴涨、主从延迟）。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L939-L962)、(L1050-L1058)

## 监控与异常处理

### 统一诊断命令入口

```sql
-- 当前连接
SHOW PROCESSLIST;
SELECT * FROM information_schema.PROCESSLIST WHERE COMMAND != 'Sleep';

-- 正在执行的慢 SQL
SELECT * FROM information_schema.PROCESSLIST
WHERE TIME > 5 AND COMMAND != 'Sleep' ORDER BY TIME DESC;

-- InnoDB 状态（锁、事务、IO）
SHOW ENGINE INNODB STATUS\G

-- 状态变量
SHOW GLOBAL STATUS LIKE 'Innodb_buffer_pool%';
SHOW GLOBAL STATUS LIKE 'Threads%';
SHOW GLOBAL STATUS LIKE 'Com_%';

-- 表信息与索引
SHOW TABLE STATUS LIKE 't_user'\G
SHOW INDEX FROM t_user;

-- 长事务清单
SELECT trx_id, trx_state, trx_started,
       TIMESTAMPDIFF(SECOND, trx_started, NOW()) AS duration_sec,
       trx_mysql_thread_id, trx_query
FROM information_schema.innodb_trx
ORDER BY trx_started;

-- 字符集与排序规则体检
SHOW VARIABLES LIKE 'character_set%';
SELECT TABLE_NAME, TABLE_COLLATION FROM information_schema.TABLES WHERE TABLE_SCHEMA='db';
```

来源：[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L519-L544)、(L687-L693)、[02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L377-L387)

### `SHOW ENGINE INNODB STATUS` 的四个必看指标

| 指标位置 | 指标 | 阈值/判据 | 含义 |
|---|---|---|---|
| TRANSACTIONS | `History list length` | **> 10000** | 有长事务或大量未 purge 的 undo → 表空间膨胀、查询变慢 |
| TRANSACTIONS | `ACTIVE xxx sec` | **> 60 秒要警惕** | 事务持续时间 |
| BUFFER POOL AND MEMORY | `Buffer pool hit rate` | 应接近 `1000 / 1000` | 缓冲池命中率 |
| （AHI 相关） | `btr_search_latch` 等待 | 等待多 | AHI 在高并发下成为瓶颈，考虑关闭 |

来源：[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L546-L580)、(L701-L705)

### 现象 → 根因 → 处置映射（第 1 章十大坑）

| 异常现象 | 根因（配置/用法） | 处置 |
|---|---|---|
| QPS 极低、所有查询走磁盘 | `innodb_buffer_pool_size` 用默认 128M | 调到物理内存 60~75% |
| 应用报 `Communications link failure` | 连接池 `maxLifetime` 大于 `wait_timeout`，拿到服务端已关闭的连接 | `maxLifetime` < `wait_timeout`（手册示例 `wait_timeout=600`、`maxLifetime=540000`）；另需检查 `max_connections` 是否打满、网络/防火墙空闲断开 |
| 线程爆炸、上下文切换开销大于实际工作 | 盲目把 `max_connections` 调很大 | 连接数 ≈ `CPU 核数 × 2 + 磁盘数`，靠连接池限流 |
| 崩溃后表损坏、需 `REPAIR TABLE`；事务「失效」 | 业务表用 MyISAM（无事务、无行锁） | 全部改 InnoDB |
| 重启/断电丢最近 1 秒事务 | `innodb_flush_log_at_trx_commit=0` | 金融场景必须 `=1`；一般业务可 `=2` |
| 写性能骤降、`innodb_log_waits` 增长 | `innodb_log_file_size` 太小 → 频繁 checkpoint、刷脏页跟不上 | 调到 1~2G（8.0 支持在线修改） |
| undo 表空间膨胀、查询变慢 | 忽略 `History list length`，长事务导致 undo 无法 purge | 监控该指标并用 `information_schema.innodb_trx` 排查长事务 |
| 断电页断裂、数据损坏无法恢复 | `innodb_doublewrite=OFF` | 保持 ON（除非存储保证原子写） |
| `btr_search_latch` 等待多 | AHI 高并发瓶颈 | `innodb_adaptive_hash_index=OFF` |
| 改了参数「没生效」 | 混淆动态/静态参数 | 动态用 `SET GLOBAL`（重启失效），永久用 `my.cnf` 或 `SET PERSIST` |

来源：[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L637-L722)、(L742-L753)

### 应用层事务失效的 8 种场景（与数据库侧的交界）

| 场景 | 原因 | 修复要点 |
|---|---|---|
| 方法非 `public` | CGLIB/JDK 代理无法拦截 | 改为 `public` |
| 同类内部调用 | `this.method()` 不走代理 | 注入自身或 `AopContext.currentProxy()` 后调用 |
| 异常被 `catch` 吞掉 | 没有异常抛出，Spring 认为成功 | 让异常传播 |
| 抛的是**检查异常** | 默认只回滚 `RuntimeException` 和 `Error` | `@Transactional(rollbackFor = Exception.class)` |
| 类没被 Spring 管理 | 不是 Bean，没有代理 | 交给容器管理 |
| 数据库引擎不支持事务 | MyISAM | 改 InnoDB |
| 多线程调用 | 事务绑定在 `ThreadLocal`，新线程是新事务 | 避免跨线程传播事务 |
| `@Transactional` 标在接口上但用 CGLIB | 取决于配置 | 统一到实现类 |

来源：[07-事务与隔离级别.md](../../../Java/手册/第7卷-数据库/07-事务与隔离级别.md)(L228-L257)

### 索引与执行计划侧的异常信号

| 信号 | 判定 | 必做动作 |
|---|---|---|
| `type = ALL` | 全表扫描 | 表 > 10 万行必须处理：加索引或修 SQL |
| `key = NULL` 但索引存在 | 优化器成本估算放弃索引 | 检查区分度与回表代价，考虑覆盖索引/联合索引 |
| `rows` 远大于实际返回 | 索引区分度低 | 联合索引 / 覆盖索引 |
| `Extra = Using filesort` | 排序没走索引 | 把排序列紧跟 `WHERE` 等值列之后加入联合索引，且排序方向一致 |
| `Extra = Using temporary` | `GROUP BY` / `DISTINCT` / `UNION` 需要临时表 | 重写 SQL 或调整索引 |
| 无 `Using index` | 发生回表 | 考虑覆盖索引 |
| `index_merge` | 单个索引不够用 | 通常说明联合索引没建对 |
| `DEPENDENT SUBQUERY` | 相关子查询 | 手册标注为性能杀手，需改写 |

来源：[06-EXPLAIN与执行计划.md](../../../Java/手册/第7卷-数据库/06-EXPLAIN与执行计划.md)(L68-L74)、(L148-L183)、(L256-L274)、(L303-L310)、[11-慢查询优化与分页优化.md](../../../Java/手册/第7卷-数据库/11-慢查询优化与分页优化.md)(L91-L100)

### 主从与分片侧的观测点

| 观测项 | 手段 | 判据 |
|---|---|---|
| 复制是否在跑 | `SHOW SLAVE STATUS\G`（8.0 为 `SHOW REPLICA STATUS`） | `Slave_IO_Running: Yes` 且 `Slave_SQL_Running: Yes`，`Last_IO_Error` / `Last_SQL_Error` 为空 |
| 延迟是否真为 0 | 同上 | **不能只看 `Seconds_Behind_Master`**；需 `Retrieved_Gtid_Set == Executed_Gtid_Set` |
| 精确延迟 | `pt-heartbeat`（主库定时写时间戳、从库读出比对） | 比 `Seconds_Behind_Master` 准确 |
| 并行复制是否卡住 | `SHOW SLAVE STATUS\G` | 看 `Slave_SQL_Running_State` 是否为 `Waiting for dependent transaction to commit` |
| 从库是否被误写 | `read_only` / `super_read_only` | 必须 ON |
| 分库分表实施前置评估 | 行数 / 容量 / QPS | 单表 > 500 万行 or 单库 > 200GB or QPS > 5000 才考虑分 |

来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L158-L163)、(L828-L852)、(L1034-L1044)、(L854-L864)

### 第 13 章收敛的监控告警与上线前必查清单

第 13 章把前 12 章分散的观测要求收敛为两张可直接抄用的清单（原文为勾选框列表，此处保留全部条目）。

| 类别 | 条目 |
|---|---|
| **监控告警（8 项）** | 慢查询数量（> 阈值告警）、DB CPU / 内存 / 磁盘 IO、连接数使用率（> 80% 告警）、主从延迟（`pt-heartbeat`）、死锁次数（`SHOW ENGINE INNODB STATUS`）、Buffer Pool 命中率（< 99% 告警）、磁盘空间（< 20% 告警）、大事务监控（`information_schema.INNODB_TRX`） |
| **上线前必查（6 项）** | 新增 SQL 都跑过 `EXPLAIN` 且 `type ≥ range`、新增索引在生产数据量下估算过耗时、大表 DDL 用 `gh-ost` / `pt-osc`、变更脚本有回滚方案、数据变更前有备份、灰度发布并观察慢查询和错误率 |

这两张表与本文「统一诊断命令入口」及 SOP 一~十一是同一批观测项的两种组织方式：清单回答「该盯什么」，SOP 回答「盯到异常之后怎么查」。

同一章的第 4.5 节另给出 10 条生产配置检查项，其中三条与第 1 章的配置模板存在**数值口径差异**，需注意：

| 参数 | 第 1 章生产配置模板 | 第 13 章检查清单 | 说明 |
|---|---|---|---|
| `innodb_buffer_pool_size` | 物理内存 60~75%（模板取 10G / 16G） | 物理内存 50%~70% | 区间重叠，第 1 章偏上限、第 13 章偏保守；本文正文沿用第 1 章口径 |
| `innodb_log_file_size` | 1~2G | 1~4GB | 第 13 章放宽上限，与「越大写越快、恢复越慢」的权衡一致 |
| `binlog_expire_logs_seconds` | 第 1 章模板未列 | ≥ 7 天 | 第 13 章新增项，与 PITR 恢复窗口直接相关 |

其余 7 条（双 1、`binlog_format = ROW`、`max_connections` 考虑连接池总数、`slow_query_log = ON` + `long_query_time = 1`、从库 `read_only` + `super_read_only`、`slave_parallel_workers` = CPU 核数）与本文「配置参数详解」各表完全一致。来源：[13-本卷通关与易错点总表.md](../../../Java/手册/第7卷-数据库/13-本卷通关与易错点总表.md)(L348-L379)、[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L463-L517)

### 第 13 章索引类坑表对本文失效场景表的补充

第 13 章坑表「索引类」共 10 条，其中第 1、2、3、4、6 条分别对应本文「索引失效 7 大场景」的 ②①③④⑥；第 5 条（`ORDER BY` 与索引方向不一致）正是第 13 章比第 5 章多出的那一条；第 7~10 条则是**索引治理**维度的新增项，本文前述章节未覆盖：

| # | 坑 | 后果 | 正解 |
|---|---|---|---|
| 7 | 索引过多 | 写入变慢、空间浪费 | 定期用 `sys.schema_unused_indexes` 清理 |
| 8 | 冗余索引 `(a)` 与 `(a,b)` 并存 | 浪费 | 删 `(a)` |
| 9 | 大字段（`TEXT`）直接建索引 | 索引膨胀 | 前缀索引 `INDEX(col(20))` |
| 10 | 忘记给 `JOIN` 关联列建索引 | 被驱动表全表扫 | 关联列必须有索引 |

其中 `sys.schema_unused_indexes` 与本文「8.0 索引运维能力」小节的 `INVISIBLE` 索引配合使用，构成「找出没用过的索引 → 设为不可见观察 → 再删除」的完整下线流程。来源：[13-本卷通关与易错点总表.md](../../../Java/手册/第7卷-数据库/13-本卷通关与易错点总表.md)(L181-L195)、[04-B+树索引原理.md](../../../Java/手册/第7卷-数据库/04-B+树索引原理.md)(L390-L415)

## 性能考虑

### 写性能

- **顺序主键 vs 随机主键**：向已满的页插入会触发页分裂（移动约 50% 页数据、产生空间碎片、可能级联分裂父节点）。UUID 随机写频繁触发页分裂，自增主键只在末尾追加几乎不分裂——这是「自增主键快」的底层原因，也是主键越小二级索引越小的原因。来源：[04-B+树索引原理.md](../../../Java/手册/第7卷-数据库/04-B+树索引原理.md)(L303-L325)、[02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L568-L583)
- **Change Buffer 只对二级索引有效**：二级索引插入随机、易产生随机 IO，可延迟合并；唯一索引必须立即读页判断唯一性，无法延迟。来源：[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L736-L751)
- **索引数量上限**：表设计规范限定「主键 + 唯一索引 + 业务索引 ≤ 5 个」，索引是有代价的。来源：[03-数据库设计与范式.md](../../../Java/手册/第7卷-数据库/03-数据库设计与范式.md)(L342-L347)、[04-B+树索引原理.md](../../../Java/手册/第7卷-数据库/04-B+树索引原理.md)(L523-L539)

### 读性能

- **`VARCHAR(255)` 一律化的隐性代价**：内存临时表、排序缓冲、索引体积都会膨胀；`utf8mb4` 下索引前缀长度还受 3072 字节限制。来源：[02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L568-L583)
- **`TEXT` 的四条代价**：`TEXT` 行外存储（`DYNAMIC` 行格式，20 字节指针 + 溢出页）、`SELECT *` 会读溢出页、大 `TEXT` 排序用磁盘临时表（极慢）、不能直接建索引（需前缀索引）。建议 < 2000 字符用 `VARCHAR`，查询不要 `SELECT *`，超大内容存对象存储只留 URL。来源：[02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L301-L311)
- **`COUNT` / `ORDER BY` / `JOIN` / 批量操作**：第 11 章分别设有 `COUNT` 优化、`ORDER BY` 优化、`JOIN` 优化、批量操作优化四节，并配套索引优化清单。来源：[11-慢查询优化与分页优化.md](../../../Java/手册/第7卷-数据库/11-慢查询优化与分页优化.md)(L228-L436)

### 深分页：三种解法与选型

`SELECT * FROM t_order ORDER BY id LIMIT 100000, 10` 慢在执行过程本身：按 id 顺序扫描索引 → 读取前 100000 行 → **丢弃这 100000 行** → 返回第 100001~100010 行；`EXPLAIN` 表现为 `rows = 100010`，若 `SELECT *` 需要回表则要回表 10 万次。来源：[11-慢查询优化与分页优化.md](../../../Java/手册/第7卷-数据库/11-慢查询优化与分页优化.md)(L102-L121)

| 解法 | 做法 | 手册定位 |
|---|---|---|
| ① 延迟关联（**推荐**） | 子查询 `SELECT id ... LIMIT 100000, 10` 走覆盖索引不回表，外层再用主键 `JOIN` 回表 10 次 | 手册标注为推荐方案 |
| ② 游标分页 | 用 `WHERE id > last_id LIMIT 10` 记住上一页位置 | 手册标注为**最优**（代价是不支持跳页） |
| ③ 覆盖索引 + 子查询 | 子查询只取覆盖索引中的列 | 与 ① 同族变体 |

手册另有「三种解法对比」表（第 2.7 节）与深分页实战代码（第 3.2 节）。来源：[11-慢查询优化与分页优化.md](../../../Java/手册/第7卷-数据库/11-慢查询优化与分页优化.md)(L123-L227)、(L462-L517)

延迟关联示例：

```sql
-- 慢（要回表 10 万次）
SELECT * FROM t_order ORDER BY id LIMIT 100000, 10;

-- 快（子查询只在索引上扫描，不回表）
SELECT o.* FROM t_order o
INNER JOIN (
    SELECT id FROM t_order ORDER BY id LIMIT 100000, 10
) t ON o.id = t.id;
```

来源：[11-慢查询优化与分页优化.md](../../../Java/手册/第7卷-数据库/11-慢查询优化与分页优化.md)(L127-L136)

### 慢查询分析与优化闭环

分析工具两条路径：MySQL 自带 `mysqldumpslow -s t -t 10 <slow.log>`（按总耗时排序取前 10），或 Percona Toolkit 的 `pt-query-digest`。报告关注三点：**`Response time` 占比**（优化 top 1 常能解决 60% 的问题）、**`Calls`**（调用次数多的小 SQL 也值得优化）、**`R/Call`**（单次平均耗时）。来源：[11-慢查询优化与分页优化.md](../../../Java/手册/第7卷-数据库/11-慢查询优化与分页优化.md)(L64-L89)

慢查询六大原因与对应手法：

| 原因 | 表现 | 优化 |
|---|---|---|
| 没索引 / 索引失效 | `type = ALL`，`rows` 巨大 | 加索引 / 修 SQL |
| 索引区分度低 | `type = ref` 但 `rows` 大 | 联合索引 / 覆盖索引 |
| 回表次数多 | `Extra` 无 `Using index` | 覆盖索引 |
| 排序 / 临时表 | `Using filesort` / `Using temporary` | 索引排序 / 重写 SQL |
| 深分页 | `LIMIT 100000, 10` | 延迟关联 / 游标 |
| 数据量大 / 架构问题 | 单表千万级 | 分区 / 分库分表 / 归档 |

来源：[11-慢查询优化与分页优化.md](../../../Java/手册/第7卷-数据库/11-慢查询优化与分页优化.md)(L91-L100)

### 统计信息对性能的影响

`rows` 来自 `mysql.innodb_index_stats` 的**采样**估算，不精确。需要手动 `ANALYZE TABLE` 的三种时机：大批量导入/删除后、索引刚建好、`rows` 明显离谱时。采样精度由 `innodb_stats_persistent_sample_pages`（默认 20）控制。来源：[06-EXPLAIN与执行计划.md](../../../Java/手册/第7卷-数据库/06-EXPLAIN与执行计划.md)(L115-L146)、[Java后端学习规划.md](../../../Java/Java后端学习规划.md)(L228)

### 容量与架构层演进路径

单实例扛不住时的判断顺序与手段，手册第 12 章给出了明确阈值与路径：

| 现象 | 手段 | 手册判据 |
|---|---|---|
| 读多写少，主库扛不住读 | **主从复制 + 读写分离** | 读写分离方案：双数据源 / `AbstractRoutingDataSource` / **ShardingSphere-JDBC（侵入性低）** / MyCat、ProxySQL |
| 主库故障服务不可用 | 主从切换（MHA / MGR） | MGR 单主模式只有主节点可写，从节点可读但有延迟（坑十四） |
| 单表数据量过亿查询变慢 | **水平分表**（单库写入不是瓶颈时） | 单表 > 500 万行即进入评估 |
| 单库写入达到瓶颈 | **水平分库** | 单库 > 200GB or QPS > 5000 |
| 业务耦合高需独立扩展 | **垂直分库**（按业务拆库） | 团队自治 |
| 表有大字段很少查询 | **垂直分表**（拆列到附表） | `TEXT`/`BLOB` 拆出主表 |
| 历史数据堆积 | 归档 / 分区表 | 分批迁删，或 `ALTER TABLE ... DROP PARTITION` 秒级 |

实施七步：评估 → 选分片键 → 选分片数（预留扩容空间，如 1024 逻辑分片）→ 选中间件 → 数据迁移（双写 → 迁移 → 校验 → 切读 → 停旧）→ 处理跨库问题 → 压测 + 灰度。大表 DDL 的安全操作在第 3 章第 3.3 节，配合 `pt-online-schema-change` / `gh-ost`。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L21-L27)、(L332-L373)、(L854-L864)、(L990-L1007)、(L1153-L1155)、[11-慢查询优化与分页优化.md](../../../Java/手册/第7卷-数据库/11-慢查询优化与分页优化.md)(L100)、[03-数据库设计与范式.md](../../../Java/手册/第7卷-数据库/03-数据库设计与范式.md)(L471-L520)、(L565-L595)、[Java后端学习规划.md](../../../Java/Java后端学习规划.md)(L231)

## 故障排除指南

### SOP 一：慢 SQL 标准诊断流程

```
① 拿到慢 SQL（慢查询日志 / APM / 用户反馈）
        ↓
② EXPLAIN 看 type / key / rows / Extra
        ↓
③ 判断问题类型：
   ├─ type = ALL            → 没索引，或索引失效（看第 5 章）
   ├─ key = NULL 但有索引   → 优化器放弃（成本问题）
   ├─ rows 远大于实际返回   → 索引区分度低
   ├─ Extra = Using filesort → 排序没走索引
   ├─ Extra = Using temporary → GROUP BY / DISTINCT / UNION 需要临时表
   └─ 没有 Using index      → 回表了，考虑覆盖索引
        ↓
④ 优化：加/改索引 → 重写 SQL → 分页优化
        ↓
⑤ 再 EXPLAIN 验证 + EXPLAIN ANALYZE 看实测
```

来源：[06-EXPLAIN与执行计划.md](../../../Java/手册/第7卷-数据库/06-EXPLAIN与执行计划.md)(L256-L274)

手册配套 6 个可复现案例：`ALL` → `ref`（建 `(user_id, status)` 联合索引，`rows` 从 1000000 降到 8）、消除 `Using filesort`（把排序列紧跟等值列之后）、消除 `Using temporary`、覆盖索引消除回表、索引条件下推 ICP、`IN` 与 `EXISTS` 的选择。来源：[06-EXPLAIN与执行计划.md](../../../Java/手册/第7卷-数据库/06-EXPLAIN与执行计划.md)(L276-L374)

### SOP 二：`Communications link failure`

按手册给出的顺序排查：连接池 `maxLifetime` 是否大于 `wait_timeout` → `max_connections` 是否打满 → 网络/防火墙是否空闲断开。来源：[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L753)

### SOP 三：锁等待与死锁

```sql
-- ① 看锁等待与最近死锁
SHOW ENGINE INNODB STATUS\G   -- 找 "LATEST DETECTED DEADLOCK" 段，比对 HOLDS / WAITING

-- ② 看长事务（锁的持有者常常就是长事务）
SELECT trx_id, trx_state, trx_started,
       TIMESTAMPDIFF(SECOND, trx_started, NOW()) AS duration_sec,
       trx_mysql_thread_id, trx_query
FROM information_schema.innodb_trx
ORDER BY trx_started;

-- ③ 看谁在活跃执行
SELECT * FROM information_schema.PROCESSLIST WHERE COMMAND != 'Sleep';
```

修复原则：**按固定顺序加锁（如 id 升序）+ 应用层重试**；冲突多用悲观锁 `FOR UPDATE`（库存、余额），冲突少用乐观锁 `version` 字段 + 重试（商品信息），死锁只有悲观锁会产生。`innodb_lock_wait_timeout` 建议 5~10 秒。来源：[09-锁与死锁.md](../../../Java/手册/第7卷-数据库/09-锁与死锁.md)(L394-L405)、(L892-L894)、[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L517)、(L687-L693)

### SOP 四：DDL 卡住 / 全库排队

成因：`ALTER TABLE` 需要 MDL 写锁，而长事务持有 MDL 读锁，DDL 排队会连带后续**所有查询**排队。处理顺序：先 `KILL` 长事务 → 设置 `lock_wait_timeout` → 用 `pt-online-schema-change` / `gh-ost` 做在线 DDL。来源：[09-锁与死锁.md](../../../Java/手册/第7卷-数据库/09-锁与死锁.md)(L895)、[03-数据库设计与范式.md](../../../Java/手册/第7卷-数据库/03-数据库设计与范式.md)(L565-L595)

### SOP 五：`History list length` 持续增长

含义：有长事务或大量未 purge 的 undo，会导致 undo 表空间膨胀、查询变慢（版本链过长）。定位用 `information_schema.innodb_trx ORDER BY trx_started` 找最老事务；根因常是「RR 事务开始不提交，其 ReadView 使所有后续修改的旧版本无法 purge」。来源：[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L681-L693)、[08-MVCC原理.md](../../../Java/手册/第7卷-数据库/08-MVCC原理.md)(L248-L272)

### SOP 六：「有索引却不走」的六步排查

按第 5 章的 7 大场景顺序核对：① 字符串列与数字比较（隐式类型转换，最高频）→ ② 列被函数/运算包裹 → ③ `LIKE '%xxx'` 前导通配符 → ④ 联合索引跳过最左列 / 范围中断 → ⑤ `OR` 一侧无索引 → ⑥ 优化器成本估算放弃（回表代价过高）→ ⑦ `!=` / `NOT IN` / `NOT EXISTS`。同时用 `key_len` 反推联合索引实际用到了第几列，判断后续列是否「白建」。来源：[05-索引失效与最左前缀.md](../../../Java/手册/第7卷-数据库/05-索引失效与最左前缀.md)(L23-L30)、(L128-L290)、[06-EXPLAIN与执行计划.md](../../../Java/手册/第7卷-数据库/06-EXPLAIN与执行计划.md)(L76-L113)、(L232-L253)

### SOP 七：数据可靠性事故（重启丢数据 / 主从不一致）

- **重启丢数据**：核对 `innodb_flush_log_at_trx_commit`（`0` 丢 1 秒；`1` 不丢；`2` 仅 OS/断电时丢 1 秒）与 `sync_binlog`。来源：[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L663-L673)
- **崩溃后数据是否一致**：靠 2PC 的崩溃恢复判定表（`prepare` + binlog 完整 → 提交；`prepare` + binlog 不完整 → 回滚），binlog 完整性看 `XID` 事件。来源：[10-三大日志与两阶段提交.md](../../../Java/手册/第7卷-数据库/10-三大日志与两阶段提交.md)(L294-L308)
- **误删恢复**：手册第 10 章第 3.2 节给出用 binlog 做时间点恢复（PITR），第 3.3 节给出用 `binlog2sql` 做闪回。来源：[10-三大日志与两阶段提交.md](../../../Java/手册/第7卷-数据库/10-三大日志与两阶段提交.md)(L452-L489)
- **主从延迟读不到刚写的数据**：导读层给出的真因是「半同步/并行复制没配」，第 12 章给出四种应对——① 写后强制读主库（同一事务内读）；② 标记「刚写过」的 key，短时间内（如 2 秒）读主库；③ GTID 校验（写时记录 `@@GLOBAL.gtid_executed`，读前检查从库是否已执行到）；④ 半同步复制缩短延迟窗口。来源：[00-本卷导读.md](../../../Java/手册/第7卷-数据库/00-本卷导读.md)(L18)、[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L263-L318)

### SOP 八：`JOIN` 不走索引 / 排序结果不一致

排查排序规则一致性：表 A `utf8mb4_general_ci` 与表 B `utf8mb4_0900_ai_ci` 混用会报 `Illegal mix of collations` 或隐式转换不走索引；5.7 老库默认 `latin1` 与 8.0 新建表 `utf8mb4` 混用同样失效。修复是全库统一排序规则，迁移用 `ALTER DATABASE` + 逐表 `CONVERT TO`，并注意 `CONVERT TO` 会重建表。来源：[02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L345-L408)

### SOP 九：`NOT IN` 返回空集

若子查询列含 `NULL`，`age NOT IN (1, 2, NULL)` 等价于 `age != 1 AND age != 2 AND age != NULL`，最后一项为 `NULL` → 整个表达式 `NULL` → **结果永远是空集**。修复：子查询加 `WHERE age IS NOT NULL`。来源：[02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L426-L440)

### SOP 十：主从延迟定位

```sql
-- ① 基本状态（先看两个 Running 是否 Yes、两个 Error 是否为空）
SHOW SLAVE STATUS\G     -- 8.0 推荐 SHOW REPLICA STATUS

-- ② 精确延迟：pt-heartbeat（主库 --update --daemonize，从库 --monitor）
```

按 6 大原因逐项排除：从库配置是否弱于主库 → 是否未开并行复制 → 是否有大事务 → 是否有大表 DDL → **是否存在无主键表** → 从库是否还在扛读压力。注意 `Seconds_Behind_Master = 0` 可能是 IO 线程卡住造成的假象，需比对 `Retrieved_Gtid_Set` 与 `Executed_Gtid_Set`。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L102-L134)、(L839-L852)、(L1042-L1058)

### SOP 十一：分库分表与高并发写入侧的典型故障

| 故障现象 | 根因 | 修复 |
|---|---|---|
| 某分片数据量远超其他 | 分片键选错（如用 `status`）或存在热点 | 换高基数分片键；或用基因法把 `user_id` 低位嵌入 `order_id` |
| 「我的订单列表」扫所有分片 | 用 `order_id` 分片但业务按 `user_id` 查 | 改用 `user_id` 分片 / 基因法 |
| 主键冲突 | 分库后各库自增都从 1 开始 | 雪花 / 号段；或 `auto_increment_offset` + `auto_increment_increment` 设不同起始与步长 |
| 跨库分页内存爆炸 | 100 分片 × 每页 1000 条 = 10 万条内存排序 | 限制最大页数 / 游标分页 / 二次查询法 |
| `@Transactional` 静默失效 | 两次写落在不同库 | 本地消息表 / Seata / TCC |
| 分库后复杂 SQL 无法执行 | 跨库 JOIN + 聚合 | 应用层组装 / 宽表 / ES |
| 扩容需全量迁移 | 取模分片 | 预分片（1024 逻辑分片）或一致性哈希 |
| 秒杀超卖 | 只用 Redis 扣减、DB 无兜底 | DB 侧仍用 `WHERE qty >= 1`，失败回滚 Redis |
| 幂等 key 永不过期导致 Redis 膨胀 | `setIfAbsent` 未设 TTL | 设置合理过期时间（如 24 小时） |
| 幂等接口偶发 500 | 唯一索引冲突未捕获 | 捕获 `DuplicateKeyException` 返回已有结果 |
| 从库被误写导致主从不一致 | 未设 `read_only` / `super_read_only` | 从库两端参数均设 ON |

来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L1034-L1155)、(L795-L808)

## 总结

- **该模块的本质是一套判据体系，不是一份配置文件**。它的价值在于把「慢」和「锁」两类线上现象各自拆成可枚举、可验证的原因集合：慢 → 三层架构 + 索引 + 执行计划 + 日志刷盘；锁 → 隔离级别 + MVCC + 锁算法 + 加锁顺序。来源：[00-本卷导读.md](../../../Java/手册/第7卷-数据库/00-本卷导读.md)(L3-L20)
- **三条贯穿全卷的因果主线**：① 一切围绕 16KB 页——Buffer Pool、页分裂、回表随机 IO、`VARCHAR` 长度膨胀、双写缓冲、B+ 树高度，都是页这一物理单位的推论；② 行锁锁索引而非数据行——它同时解释了「`UPDATE` 必须带索引条件」「间隙锁范围」「优化器放弃索引」；③ ReadView 生成时机是 RC/RR 的唯一差异——它同时解释了可重复读、undo 无法 purge、`History list length` 膨胀。来源：[01-体系结构与InnoDB存储引擎.md](../../../Java/手册/第7卷-数据库/01-体系结构与InnoDB存储引擎.md)(L288-L335)、[09-锁与死锁.md](../../../Java/手册/第7卷-数据库/09-锁与死锁.md)(L143-L174)、[08-MVCC原理.md](../../../Java/手册/第7卷-数据库/08-MVCC原理.md)(L197-L272)
- **规范条目密度高且可直接执行**：字段设计 10 条 + 表设计五组清单 + 索引数量上限 + 字符集统一 + `UPDATE/DELETE` 必须带索引条件，这些是把上述原理固化为上线前检查表的最小集合。来源：[02-数据类型与字符集选型.md](../../../Java/手册/第7卷-数据库/02-数据类型与字符集选型.md)(L568-L583)、[03-数据库设计与范式.md](../../../Java/手册/第7卷-数据库/03-数据库设计与范式.md)(L320-L354)
- **单实例之上的扩展层同样有硬判据**：第 12 章把「何时分库分表」（单表 > 500 万行 / 单库 > 200GB / QPS > 5000）、`binlog_format = ROW`、从库 `super_read_only`、`slave_preserve_commit_order = 1`、每张表必须有主键、超卖必须有 DB 侧 `WHERE qty >= 1` 兜底这些原本容易被当作经验之谈的条目，全部收敛为可核对的上线检查项；其中「无主键表在 `ROW` 格式下让从库延迟爆炸」把表设计规范与可用性直接挂钩，是本卷内耦合最强的一条因果。来源：[12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L88-L134)、(L375-L453)、(L677-L682)、(L795-L808)
- **完成度与下一步**：第 7 卷 `00`~`13` 共 14 个文件已全部落盘，本目录可引用的正文覆盖「体系结构 → 类型与规范 → 索引 → 执行计划 → 事务/MVCC/锁 → 日志 → 慢查询与深分页 → 复制与分片 → 通关自测」完整链路（本文的组件六、详细分析八~十、SOP 十~十一基于第 12 章；汇总视图与检查清单基于第 13 章）。第 13 章第三节给出本卷与其他卷的衔接映射，其中三个方向的目标卷已在仓库落盘、可直接交叉引用：**第 5 卷（并发编程，16 个文件）**——`synchronized`/`ReentrantLock` 对应行锁表锁、`CAS` 对应乐观锁 `version`、`AQS` 队列对应锁等待队列、四条件死锁与 InnoDB 死锁一致、`ThreadLocal` 对应连接的线程绑定、线程池对应连接池，手册的关键类比是「`SELECT ... FOR UPDATE` ≈ `lock.lock()`，`COMMIT` ≈ `lock.unlock()`，**锁的持有时间 = 事务时长**」；**第 6 卷（JVM 与性能，10 个文件）**——`jstack` 对应 `SHOW PROCESSLIST`、`jmap`/`MAT` 对应 `information_schema.INNODB_TRX`，排查思路同为「现象 → 指标 → 定位 → 修复」；**第 8 卷（持久层 JDBC/MyBatis，已落盘 `00`~`03`）**——连接池配置直接影响 DB 压力、`@Transactional` 的 AOP 代理原理、批量操作、`fetchSize` 流式查询、`#{}` 与 `${}`。唯一尚无落盘目录的是第 10 卷（缓存与中间件：Cache-Aside、缓存穿透/击穿/雪崩作为 DB 兜底、Redis 分布式锁与 DB 行锁对比、MQ 削峰异步落库），因此本文「Redis 预扣 + DB 兜底」一侧目前只能引用数据库侧证据。据此，下一步优先级最高的是把本文 SOP 一~十一与 [业务逻辑层.md](../业务逻辑层/业务逻辑层.md) 中「持久层映射与事务传播」的落库部分、以及第 8 卷连接池章节做一次交叉索引，使「应用层事务语义 → 连接池 → 数据库层锁与日志」形成一条可追溯链路。

来源：[13-本卷通关与易错点总表.md](../../../Java/手册/第7卷-数据库/13-本卷通关与易错点总表.md)(L258-L299)；已在 `Java/手册/` 实际检索确认第 5 卷 16 个文件、第 6 卷 10 个文件、第 8 卷 4 个文件存在，第 10 卷目录不存在

**本节来源**
- [第7卷/00-本卷导读.md](../../../Java/手册/第7卷-数据库/00-本卷导读.md)(L3-L20)、(L189-L203)
- [第7卷/09-锁与死锁.md](../../../Java/手册/第7卷-数据库/09-锁与死锁.md)(L143-L174)
- [第7卷/08-MVCC原理.md](../../../Java/手册/第7卷-数据库/08-MVCC原理.md)(L197-L272)
- [第7卷/12-主从复制分库分表与高频实战.md](../../../Java/手册/第7卷-数据库/12-主从复制分库分表与高频实战.md)(L88-L134)、(L375-L453)、(L1034-L1155)
- [Java后端学习规划.md](../../../Java/Java后端学习规划.md)(L227-L234)
- [业务逻辑层.md](../业务逻辑层/业务逻辑层.md)(L381-L382)
