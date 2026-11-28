#!/usr/bin/env bash
set -euo pipefail

# 本地一键部署脚本
# 用法：./deploy.sh "提交说明"
# 作用：构建 MkDocs 站点并推送到 rendongping.github.io 仓库的 main 分支

TARGET_REPO="git@github.com:rendongping/rendongping.github.io.git"
TARGET_BRANCH="main"
DOMAIN="backend.rendongping.com"
COMMIT_MSG="${1:-deploy: update site from backend}"

ROOT_DIR="$(pwd)"
SITE_DIR="$ROOT_DIR/site"
DEPLOY_DIR="$ROOT_DIR/.deploy"

echo "==> 开始构建站点..."
mkdocs build --strict

echo "==> 准备目标仓库..."
if [ -d "$DEPLOY_DIR/.git" ]; then
  cd "$DEPLOY_DIR"
  git fetch origin "$TARGET_BRANCH"
  git reset --hard "origin/$TARGET_BRANCH" || git checkout --orphan "$TARGET_BRANCH"
else
  rm -rf "$DEPLOY_DIR"
  git clone --single-branch --branch "$TARGET_BRANCH" "$TARGET_REPO" "$DEPLOY_DIR" || \
    git clone "$TARGET_REPO" "$DEPLOY_DIR"
  cd "$DEPLOY_DIR"
fi

# 清理旧文件，保留 .git
echo "==> 清理旧站点文件..."
find . -mindepth 1 -maxdepth 1 -not -name '.git' -exec rm -rf {} +

# 复制新构建的站点
echo "==> 复制新站点文件..."
cp -r "$SITE_DIR/"* .

# 写入自定义域名
echo "$DOMAIN" > CNAME

echo "==> 提交并推送..."
git add -A
git commit -m "$COMMIT_MSG" || echo "没有变更需要提交"
git push origin "$TARGET_BRANCH"

echo "==> 部署完成：$DOMAIN"
