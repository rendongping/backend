# 第 1 章 · Maven 与依赖管理

> **一句话结论**：Maven 用坐标描述依赖、用生命周期组织构建、用继承和 `dependencyManagement` 统一版本；排查依赖问题时先看真实依赖树，不要只看 `pom.xml` 表面声明。

## 0. 前置自检

| 问题 | 答不上就去看 |
|---|---|
| `groupId`、`artifactId`、`version` 分别标识什么 | 本章第 1 节 |
| `javac` 编译和单元测试有什么关系 | 本章第 2 节 |
| 什么是可重复构建 | 本章第 5 节 |

## 1. 它解决什么问题

手工下载 jar 会遇到三个问题：依赖遗漏、版本冲突、不同机器构建结果不同。Maven 把项目结构、依赖和构建步骤写入 `pom.xml`，同一份配置应得到一致的依赖解析与构建流程。

Maven 坐标由三部分组成：

```text
groupId:artifactId:version
org.junit.jupiter:junit-jupiter:5.11.4
```

- `groupId`：组织或项目命名空间。
- `artifactId`：模块名称。
- `version`：明确版本；生产工程不要依赖 `LATEST`、`RELEASE` 或不确定的动态版本。

## 2. 核心原理

### 2.1 标准目录

```text
demo/
├─ pom.xml
└─ src/
   ├─ main/java/       生产代码
   ├─ main/resources/  生产配置
   ├─ test/java/       测试代码
   └─ test/resources/  测试配置
```

### 2.2 生命周期

```text
validate → compile → test → package → verify → install → deploy
```

执行后面的阶段时，会先执行它之前的阶段：

```bash
mvn clean package
```

`clean` 是另一个生命周期，用来删除 `target/`；`package` 会依次编译、测试并打包。

### 2.3 依赖传递与冲突

若 A 依赖 B、B 依赖 C，A 会传递得到 C。多条路径引入不同版本的 C 时，Maven 按依赖调解规则选择版本：通常优先路径更短的声明，路径深度相同时优先先声明者。`dependencyManagement` 用来集中约束版本。

查看真实结果：

```bash
mvn dependency:tree
mvn dependency:tree -Dincludes=com.example:demo
mvn help:effective-pom
```

`effective-pom` 是继承、profile 和属性展开后的配置，适合排查“我写的版本为什么没有生效”。

## 3. 正确用法

### 3.1 最小 JDK 21 工程

下面是完整 `pom.xml`，插件版本显式固定以保证可重复性：

```xml
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 https://maven.apache.org/xsd/maven-4.0.0.xsd">
  <modelVersion>4.0.0</modelVersion>
  <groupId>com.example</groupId>
  <artifactId>java-manual-labs</artifactId>
  <version>1.0.0-SNAPSHOT</version>

  <properties>
    <maven.compiler.release>21</maven.compiler.release>
    <project.build.sourceEncoding>UTF-8</project.build.sourceEncoding>
  </properties>

  <build>
    <plugins>
      <plugin>
        <groupId>org.apache.maven.plugins</groupId>
        <artifactId>maven-compiler-plugin</artifactId>
        <version>3.13.0</version>
      </plugin>
      <plugin>
        <groupId>org.apache.maven.plugins</groupId>
        <artifactId>maven-surefire-plugin</artifactId>
        <version>3.5.2</version>
      </plugin>
    </plugins>
  </build>
</project>
```

将源码放入 `src/main/java` 后执行：

```bash
mvn --version
mvn clean verify
```

`mvn --version` 同时显示 Maven 和它使用的 Java。若这里显示 JDK 8，应调整 `JAVA_HOME`，而不是只修改 IDE 的项目 SDK。

### 3.2 常用 `scope`

| scope | 编译期 | 测试期 | 运行期 | 常见用途 |
|---|---|---|---|---|
| `compile` | 有 | 有 | 有 | 默认依赖 |
| `provided` | 有 | 有 | 由运行环境提供 | Servlet API 等 |
| `runtime` | 无 | 有 | 有 | JDBC 驱动 |
| `test` | 仅测试 | 有 | 仅测试 | JUnit、Mockito |

`import` scope 只在 `dependencyManagement` 中导入 BOM，不是普通代码依赖。

### 3.3 多模块与版本管理

父工程集中管理版本，子模块按需声明依赖：

```xml
<dependencyManagement>
  <dependencies>
    <dependency>
      <groupId>org.example</groupId>
      <artifactId>common</artifactId>
      <version>1.2.0</version>
    </dependency>
  </dependencies>
</dependencyManagement>
```

`dependencyManagement` 只管理版本和配置，不会自动把依赖加入每个模块；真正需要时仍要在模块的 `dependencies` 中声明。

### 3.4 排除冲突依赖

```xml
<dependency>
  <groupId>org.example</groupId>
  <artifactId>legacy-client</artifactId>
  <version>1.0.0</version>
  <exclusions>
    <exclusion>
      <groupId>org.example</groupId>
      <artifactId>old-transport</artifactId>
    </exclusion>
  </exclusions>
</dependency>
```

排除前先通过依赖树确认引入路径；排除后运行完整构建和相关功能验证。

## 4. 版本与工具对照

| 做法 | 建议 |
|---|---|
| IDE 使用 JDK 21，终端使用旧 JDK | 统一 IDE、Maven Wrapper、`JAVA_HOME` 的版本 |
| 团队各自使用本机 Maven | 提交 Maven Wrapper，固定 Maven 版本 |
| `mvn -DskipTests package` | 编译测试代码但跳过执行 |
| `mvn -Dmaven.test.skip=true package` | 连测试编译也跳过，仅临时使用 |
| 不固定插件版本 | 固定版本，避免不同 Maven 默认插件导致差异 |

## 5. 对比与选型

| 需求 | 做法 |
|---|---|
| 单模块学习项目 | 一个 `pom.xml` + 标准目录 |
| 多服务共享依赖版本 | 父 POM 或 BOM 的 `dependencyManagement` |
| 强制团队使用一致版本 | Maven Enforcer + CI 检查 |
| 定位 ClassNotFound / NoSuchMethodError | `dependency:tree`、`effective-pom`、运行时 classpath 联合排查 |

## 6. 常见坑

1. **只改 `<version>` 不看依赖树**：真实版本可能被依赖调解或 BOM 管理。
2. **把 JDBC 驱动声明为 `provided`**：运行环境若未提供，会在运行时缺类。
3. **用 `-DskipTests` 当作长期构建方式**：它会隐藏回归，正常提交前应执行测试。
4. **把 `target/` 提交到 Git**：构建产物应忽略，源代码和 Wrapper 才需要版本管理。
5. **IDE 能运行就认定 Maven 正常**：必须在终端执行一次 `mvn clean verify`。

## 7. 自测

1. `dependencyManagement` 和 `dependencies` 的区别是什么？
2. 为什么 `mvn package` 默认会执行测试？
3. 两个模块间接引入同一库的不同版本，第一步应执行什么命令？
4. `provided` 和 `runtime` 的使用场景分别是什么？

**参考答案**：

1. 前者管理版本与配置但不直接引入依赖，后者真正声明项目所需依赖。
2. `test` 位于 `package` 之前的标准生命周期中。
3. 执行 `mvn dependency:tree`，必要时加 `-Dincludes` 过滤，先确认来源和版本。
4. `provided` 编译需要、运行环境提供；`runtime` 运行和测试需要，代码编译不直接依赖它。

## 8. 延伸阅读

- [Maven 官方指南](https://maven.apache.org/guides/index.html)
- [下一章：Git 与团队协作](02-Git与团队协作.md)
- [第 3 章：JUnit 5、Mockito 与 Spring 测试](03-JUnit5与Mockito.md)

**下一章** → [Git 与团队协作](02-Git与团队协作.md)
