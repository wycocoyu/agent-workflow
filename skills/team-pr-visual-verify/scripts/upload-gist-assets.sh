#!/usr/bin/env bash
# 一键将本地截图/视频等二进制产物通过 Git HTTPS 推送至新建的公开 GitHub Gist，
# 绕过 `gh gist create` 无法直接上传二进制文件的限制，并打印永久 Raw 链接。
#
# 用法：
#   ./upload-gist-assets.sh "PR #66 Visual Evidence" /tmp/01.png /tmp/02.png
set -euo pipefail

if [[ $# -lt 2 ]]; then
  echo "Usage: $0 <description> <file1> [file2 ...]" >&2
  exit 64
fi

DESC="$1"
shift
FILES=("$@")

for f in "${FILES[@]}"; do
  if [[ ! -f "$f" ]]; then
    echo "Error: file not found: $f" >&2
    exit 1
  fi
done

WORK_DIR="$(mktemp -d /tmp/gist-upload-XXXXXX)"
trap 'rm -rf "$WORK_DIR"' EXIT

echo "# $DESC" > "$WORK_DIR/README.md"
GIST_URL="$(gh gist create --public -d "$DESC" "$WORK_DIR/README.md")"
GIST_ID="$(basename "$GIST_URL")"
GH_USER="$(gh api user --jq .login)"

TOKEN="$(gh auth token)"
CLONE_DIR="$WORK_DIR/repo"
git clone -q "https://x-access-token:${TOKEN}@gist.github.com/${GIST_ID}.git" "$CLONE_DIR"

for f in "${FILES[@]}"; do
  cp "$f" "$CLONE_DIR/"
done

(
  cd "$CLONE_DIR"
  git add .
  git commit -q -m "chore: upload visual verification assets"
  git push -q
)

echo "Gist URL: $GIST_URL"
echo ""
echo "Markdown Raw Links:"
for f in "${FILES[@]}"; do
  NAME="$(basename "$f")"
  echo "![${NAME}](https://gist.githubusercontent.com/${GH_USER}/${GIST_ID}/raw/${NAME})"
done
