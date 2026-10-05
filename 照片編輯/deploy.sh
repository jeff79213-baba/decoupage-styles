#!/usr/bin/env bash
# 照片編輯：一鍵 commit + 部署到 Firebase Hosting，並驗證線上版本
#
# 用法：
#   bash deploy.sh                          # 自動產生 commit 訊息
#   bash deploy.sh "fix: 修正某某問題"      # 自訂 commit 訊息
#
set -euo pipefail
cd "$(dirname "$0")"

SITE="photo-edit-sk"                 # firebase.json 的 hosting.site
HOST="https://${SITE}.web.app"
MSG="${1:-}"

say(){ printf '\n\033[1;36m▶ %s\033[0m\n' "$1"; }
ok(){  printf '\033[1;32m✔ %s\033[0m\n' "$1"; }
die(){ printf '\033[1;31m✘ %s\033[0m\n' "$1" >&2; exit 1; }

hash_stdin(){
  if   command -v sha256sum >/dev/null 2>&1; then sha256sum | cut -d' ' -f1
  elif command -v shasum    >/dev/null 2>&1; then shasum -a 256 | cut -d' ' -f1
  else md5sum | cut -d' ' -f1; fi
}

command -v git >/dev/null 2>&1 || die "找不到 git"
command -v firebase >/dev/null 2>&1 || die "找不到 firebase CLI（npm i -g firebase-tools）"

# 只納入本專案的成品檔，排除部署產物（.firebase/）與工具暫存（.freebuff/）
REQUIRED=(index.html manifest.json firebase.json deploy.sh 網址.txt)
PATHS=()
for p in "${REQUIRED[@]}"; do if [ -e "$p" ]; then PATHS+=("$p"); fi; done
if [ -d icons ]; then PATHS+=("icons"); fi

say "1/3 檢查並提交變更"
if [ "$(git status --porcelain -- "${PATHS[@]}")" != "" ]; then
  git add -- "${PATHS[@]}"
  if [ -n "$MSG" ]; then
    git commit -m "$MSG"
  else
    git commit -m "chore(照片編輯): 更新並部署 $(date '+%Y-%m-%d %H:%M')"
  fi
  ok "已提交"
else
  ok "無需提交的變更，直接部署"
fi

say "2/3 部署到 Firebase Hosting"
firebase deploy --only hosting
ok "部署完成"

say "3/3 驗證線上版本"
if command -v curl >/dev/null 2>&1; then
  LOCAL_HASH="$(hash_stdin < index.html)"
  LIVE_HASH="$(curl -fsS "${HOST}/index.html?cb=$(date +%s)" | hash_stdin)"
  if [ "$LOCAL_HASH" = "$LIVE_HASH" ]; then
    ok "線上 index.html 與本機一致（sha256 ${LOCAL_HASH}）"
  else
    die "線上與本機不一致！local=${LOCAL_HASH} live=${LIVE_HASH}（可能 CDN 尚在 Propagate，稍後重跑本步驟即可）"
  fi
else
  printf '（略過驗證：環境沒有 curl）\n'
fi

printf '\n\033[1;32m全部完成 🎉\033[0m  %s\n' "$HOST"
