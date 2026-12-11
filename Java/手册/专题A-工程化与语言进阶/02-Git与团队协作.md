# 第 2 章 · Git 与团队协作

> **一句话结论**：Git 的日常主线是“小步提交、分支隔离、评审后合并、公共历史用 `revert` 回退”；`reset` 和 `rebase` 会改写本地提交位置或历史，使用前必须确认影响范围。

## 0. 前置自检

| 问题 | 答不上就去看 |
|---|---|
| 工作区和版本库有什么区别 | 本章第 1 节 |
| 为什么提交应该小而完整 | 本章第 3 节 |
| 公共分支上的提交能否随意改写 | 本章第 4、6 节 |

## 1. 它解决什么问题

多人同时修改代码时，需要回答：谁改了什么、为什么改、哪一版可以发布、出错如何恢复。Git 用提交快照、分支和远程仓库保存这些上下文。

```text
工作区 → git add → 暂存区 → git commit → 本地版本库 → git push → 远程版本库
```

暂存区让你把一组相关修改组织成一次提交，而不是把目录中所有变化一次性提交。

## 2. 核心原理

### 2.1 分支与提交

分支是指向提交的可移动指针。`HEAD` 表示当前检出位置：

```bash
git status
git log --oneline --graph --decorate -10
git switch -c feature/order-limit
```

`git switch` 用于切换或创建分支，`git restore` 用于恢复文件，语义比混用 `checkout` 更清楚。

### 2.2 Merge 与 Rebase

- `merge` 保留两条开发线并生成合并提交，历史直接反映协作过程。
- `rebase` 把本地提交重新放到目标分支最新提交之后，形成较线性的历史，同时产生新提交。

只整理尚未推送、且没有别人基于它工作的本地提交。公共分支不要为了“看起来整齐”而强制改写。

### 2.3 Reset 与 Revert

| 命令 | 作用 | 常见场景 |
|---|---|---|
| `git restore --staged file` | 从暂存区移出，保留工作区修改 | 暂存错了文件 |
| `git reset --soft HEAD~1` | 撤销最近一次本地提交，保留暂存内容 | 重做本地提交 |
| `git reset --hard` | 丢弃当前分支未提交修改 | 高风险，先确认状态 |
| `git revert <commit>` | 新增一个反向提交 | 回退已经共享的历史 |

## 3. 正确用法

### 3.1 标准功能分支流程

```bash
git switch main
git pull --ff-only
git switch -c feature/order-limit

git status
git add src/ tests/
git commit -m "feat: 限制订单分页大小"
git push -u origin feature/order-limit
```

完成评审和自动化检查后，再按团队策略合并。提交信息说明行为和目的，一次提交尽量只做一件事。

### 3.2 解决冲突

```bash
git fetch origin
git merge origin/main
git status
```

打开冲突文件，理解双方意图后编辑并删除 `<<<<<<<`、`=======`、`>>>>>>>` 标记：

```bash
git add <resolved-file>
git commit
```

若正在 rebase，则使用 `git rebase --continue`。放弃当前操作可分别使用 `git merge --abort` 或 `git rebase --abort`。

### 3.3 `.gitignore`

```gitignore
target/
.idea/
.vscode/
*.iml
*.log
.env
```

`.gitignore` 只阻止未跟踪文件被默认加入；已经被跟踪的文件需要先从索引移除，并评估文件内容是否包含应轮换的凭据。

### 3.4 安全恢复

```bash
git status
git diff
git diff --staged
git reflog
```

`reflog` 能帮助找回本地分支移动前的位置，但它不是远程备份，也有过期策略。

## 4. 版本对照

| 旧命令 | 更明确的现代命令 |
|---|---|
| `git checkout feature` | `git switch feature` |
| `git checkout -b feature` | `git switch -c feature` |
| `git checkout -- file` | `git restore file` |
| `git checkout HEAD -- file` | `git restore --source=HEAD --staged --worktree file` |

旧命令仍然常见，阅读历史教程时应理解其含义。

## 5. 对比与选型

| 场景 | 建议 |
|---|---|
| 同步公共分支到自己的功能分支 | 按团队约定 merge 或 rebase，未推送时可用 rebase |
| 撤销已经推送的错误提交 | `git revert` |
| 修改尚未共享的最近提交 | `git commit --amend` |
| 发布临时紧急修复 | 从发布点创建 hotfix 分支，验证后合并并同步回主线 |
| 大文件长期存储 | 评估 Git LFS 或制品仓库，不直接反复提交二进制大文件 |

## 6. 常见坑

1. **在公共历史上强推**：可能删除他人的工作依据；必须遵守团队保护分支规则。
2. **解决冲突只删标记不验证**：合并后仍需构建和测试。
3. **把密钥提交后再仅用新提交删除**：历史仍可能保留，应清理历史并轮换凭据。
4. **不看 `git status` 就执行 `reset --hard`**：未提交修改可能无法恢复。
5. **提交包含 IDE 文件和构建产物**：增加无意义冲突，应完善 `.gitignore`。

## 7. 自测

1. 为什么已经推送的错误提交通常选择 `revert`？
2. `merge` 和 `rebase` 对提交历史分别有什么影响？
3. 文件已经被 Git 跟踪后加入 `.gitignore`，为什么仍然会出现修改？
4. 冲突解决完成后为什么还要运行测试？

**参考答案**：

1. `revert` 新增反向提交，不改写别人已经获取的历史。
2. `merge` 保留分支汇合关系；`rebase` 重写本地提交到目标分支之后。
3. `.gitignore` 主要影响未跟踪文件，已跟踪文件仍会被检查变化。
4. 文本不冲突不代表语义兼容，双方修改可能组合出错误行为。

## 8. 延伸阅读

- [Pro Git 中文版](https://git-scm.com/book/zh/v2)
- [上一章：Maven 与依赖管理](01-Maven与依赖管理.md)
- [下一章：JUnit 5、Mockito 与 Spring 测试](03-JUnit5与Mockito.md)

**下一章** → [JUnit 5、Mockito 与 Spring 测试](03-JUnit5与Mockito.md)
