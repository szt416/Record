#!/usr/bin/env bash
# 重新生成每个应用的 apps.json，再合并成 source.json（+ 国内代理版 source-proxy.json）
# 用法: ./update.sh            全部应用
#       ./update.sh <AppName>  只更新一个应用后合并
# 需要 altgen: pip install altgen  或  uvx altgen（自动探测）
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

if command -v altgen >/dev/null 2>&1; then
  ALTGEN=(altgen)
elif command -v uvx >/dev/null 2>&1; then
  ALTGEN=(uvx altgen)
else
  echo "Error: 需要 altgen，先运行 pip install altgen" >&2
  exit 1
fi

target="${1:-}"
failed=()
for app_dir in apps/*/; do
  [ -f "$app_dir/config.toml" ] || continue
  name="${app_dir%/}"; name="${name#apps/}"
  if [ -n "$target" ] && [ "$name" != "$target" ]; then continue; fi
  echo "==> $name"
  # 单个应用失败不拖垮整个源: 保留它上次生成的 apps.json 继续合并
  if ! (cd "$app_dir" && "${ALTGEN[@]}" -c config.toml); then
    echo "!! $name 生成失败, 保留旧 apps.json" >&2
    failed+=("$name")
  fi
done
[ ${#failed[@]} -gt 0 ] && echo "失败的应用: ${failed[*]}" >&2

inputs=()
for app_dir in apps/*/; do
  [ -f "$app_dir/apps.json" ] && inputs+=("$app_dir/apps.json")
done
echo "==> 合并 ${#inputs[@]} 个应用到 source.json"
"${ALTGEN[@]}" merge -c merge.toml "${inputs[@]}"
python3 make_proxy.py source.json source-proxy.json
echo "==> 完成: source.json / source-proxy.json"
