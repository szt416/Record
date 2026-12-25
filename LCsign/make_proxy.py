#!/usr/bin/env python3
"""生成国内代理版源: 把 GitHub 直链换成 gh-proxy 镜像。
用法: python3 make_proxy.py source.json source-proxy.json
"""
import json
import sys

PROXY = "https://gh-proxy.com/"


def rewrite(obj):
    if isinstance(obj, dict):
        return {k: rewrite(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [rewrite(v) for v in obj]
    if isinstance(obj, str) and (
        obj.startswith("https://github.com/") and "/releases/download/" in obj
        or obj.startswith("https://raw.githubusercontent.com/")
    ):
        return PROXY + obj
    return obj


def main():
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as f:
        data = json.load(f)
    data = rewrite(data)
    data["name"] = data.get("name", "") + "（代理）"
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"wrote {dst}")


if __name__ == "__main__":
    main()
