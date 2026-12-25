# 山楂条的源

自用 AltStore / SideStore / LiveContainer / Feather 软件源，应用 IPA 均来自各开源项目自己的 GitHub Releases，由 [AltGen](https://github.com/bebound/AltGen) 自动生成，GitHub Actions 每 6 小时更新一次。应用配置与图标参考 [AltGallery](https://github.com/bebound/AltGallery)（MIT）。

## 添加源

在 SideStore / AltStore / LiveContainer / Feather 里添加软件源，粘贴：

```text
https://raw.githubusercontent.com/szt416/Record/main/AltSource/source.json
```

GitHub 直连慢的话用代理版（下载走 gh-proxy 镜像）：

```text
https://raw.githubusercontent.com/szt416/Record/main/AltSource/source-proxy.json
```

## 已收录

AltStore、SideStore、LiveContainer+SideStore、Feather、StikDebug、Aidoku、PiliPlus、EhPanda、Kazumi、UTM

## 加 / 删应用

每个应用一个目录 `apps/<名字>/config.toml`：写明原仓库 `repo`、bundleId、图标截图，以及 `asset_pattern`（正则，匹配 Release 里哪个附件是 IPA）。

- 加应用：新建目录放一份 config.toml，push 后 Actions 自动生成并合并进 `source.json`
- 删应用：删掉整个目录和它的 `apps.json`，再跑一次更新
- 本地手动更新：`pip install altgen && ./update.sh`（或 `./update.sh <名字>` 只更新一个）

`source.json` / `source-proxy.json` / `apps/*/apps.json` 都是生成文件，不要手改。
