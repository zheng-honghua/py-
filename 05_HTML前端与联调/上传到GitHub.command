#!/bin/bash
# 双击运行。把此成员目录提交到小组 GitHub 仓库的 main 分支。
set -euo pipefail

ROLE_DIR='05_HTML前端与联调'
REMOTE='https://github.com/zheng-honghua/py-.git'
REPO='zheng-honghua/py-'
BRANCH='main'

fail() { printf '\n错误：%s\n' "$*" >&2; exit 1; }

if [[ ${1-} == '--help' ]]; then
  printf '用法：双击或运行 ./上传到GitHub.command\n目标：%s 的 %s 分支\n提交目录：%s\n' "$REMOTE" "$BRANCH" "$ROLE_DIR"
  exit 0
fi
[[ $# == 0 ]] || fail '用 --help 查看用法。'

# Finder 启动的终端可能没有 Homebrew 的目录。
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
export GH_HOST=github.com
# 避免从另一个 Git 工作区运行时继承它的索引或工作树。
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE
source_dir="$(cd -P -- "$(dirname -- "$0")" && pwd)"
cache="$source_dir/.github-upload"
worktree="$cache/worktree"
lock="$cache/run.lock"

git --version >/dev/null || fail '请先安装 Git（macOS 可运行 xcode-select --install）。'
command -v rsync >/dev/null || fail '需要 rsync，请在 macOS 或已安装 rsync 的 Bash 环境中运行。'
if ! command -v gh >/dev/null; then
  command -v brew >/dev/null || fail '请先安装 GitHub CLI：https://cli.github.com/'
  printf '正在通过 Homebrew 安装 GitHub CLI…\n'
  HOMEBREW_NO_AUTO_UPDATE=1 brew install gh
fi

if ! gh auth status --hostname github.com >/dev/null 2>&1; then
  printf '请在浏览器中授权你的 GitHub 账号。\n'
  gh auth login --hostname github.com --web --git-protocol https
fi
identity="$(gh api --hostname github.com user --jq '[.login, .id] | @tsv')"
IFS=$'\t' read -r login account_id <<< "$identity"
[[ -n "$login" && "$account_id" =~ ^[0-9]+$ ]] || fail '无法读取当前 GitHub 账号。'
can_push="$(gh api --hostname github.com "repos/$REPO" --jq '.permissions.push // false')"
[[ "$can_push" == true ]] || fail "账号 $login 对 $REPO 没有写权限。请接受仓库邀请或切换到有权限的账号。"
printf '账号 %s 将提交 %s 到 %s 的 %s 分支。\n' "$login" "$ROLE_DIR" "$REPO" "$BRANCH"

mkdir -p -- "$cache"
mkdir -- "$lock" 2>/dev/null || fail "检测到此目录已有上传进程。如上次异常终止，请在确认进程退出后移除 $lock。"
trap 'rmdir -- "$lock"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if [[ ! -d "$worktree/.git" ]]; then
  git init --quiet "$worktree"
  git -C "$worktree" remote add origin "$REMOTE"
fi

repo_git() { git -C "$worktree" "$@"; }
github_git() {
  GIT_TERMINAL_PROMPT=0 repo_git -c credential.helper= \
    -c credential.https://github.com.helper= \
    -c 'credential.https://github.com.helper=!gh auth git-credential' "$@"
}

[[ "$(repo_git remote get-url --all origin)" == "$REMOTE" &&
   "$(repo_git remote get-url --push --all origin)" == "$REMOTE" ]] ||
  fail "本地上传工作区的 origin 与预期仓库不同：$worktree"
[[ -z "$(repo_git status --porcelain --untracked-files=all)" ]] ||
  fail "本地上传工作区有未提交改动，请保留后再运行：$worktree"

# 并发提交不同成员的目录时，拉取最新 main 后重试普通推送。
last_base=''
for attempt in 1 2 3 4 5; do
  github_git fetch --quiet origin "+refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
  base="$(repo_git rev-parse "refs/remotes/origin/$BRANCH")"
  if [[ -n "$last_base" ]]; then
    [[ "$last_base" != "$base" ]] ||
      fail '远端分支未变化，请查看上面的推送错误或确认 main 分支允许直接推送。'
    repo_git merge-base --is-ancestor "$last_base" "$base" ||
      fail '远端分支的历史已改写，请核对后再运行。'
    repo_git diff --quiet "$last_base" "$base" -- "$ROLE_DIR" ||
      fail '远端有同一成员目录的新改动，请核对文件后再运行。'
    printf 'main 已更新，正在基于新版本重试 (%s/5)…\n' "$attempt"
  fi

  repo_git checkout --quiet --detach "$base"
  target="$worktree/$ROLE_DIR"
  [[ ! -L "$target" ]] || fail '远端成员目录是符号链接，无法安全复制。'
  mkdir -p -- "$target"
  # 不使用 --delete，保留远端同目录中本地没有的文件。
  rsync -ac --safe-links \
    --exclude='.github-upload' --exclude='.git' --exclude='.DS_Store' \
    --exclude='__pycache__' --exclude='.venv' --exclude='.env' --exclude='.env.*' \
    --exclude='*.pem' --exclude='*.key' --exclude='id_ed25519' --exclude='id_rsa' \
    "$source_dir/" "$target/"
  repo_git add -A -- "$ROLE_DIR"
  if repo_git diff --cached --quiet -- "$ROLE_DIR"; then
    printf '此目录没有待提交的变化。仓库：https://github.com/%s/tree/%s\n' "$REPO" "$BRANCH"
    exit 0
  fi
  repo_git -c "user.name=$login" -c "user.email=$account_id+$login@users.noreply.github.com" \
    commit -m "提交 $ROLE_DIR"
  repo_git update-ref refs/heads/last-upload HEAD
  if github_git push origin "HEAD:refs/heads/$BRANCH"; then
    commit="$(repo_git rev-parse HEAD)"
    printf '上传成功。提交链接：https://github.com/%s/commit/%s\n' "$REPO" "$commit"
    exit 0
  fi
  last_base="$base"
done
fail "连续五次推送未完成。本地提交已保存在 $worktree 的 last-upload 分支。"
