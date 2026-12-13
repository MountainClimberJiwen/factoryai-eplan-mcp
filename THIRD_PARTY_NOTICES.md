# 第三方来源与许可声明

## mcp-server/

本仓库 `mcp-server/` 目录收录的是开源项目 **eplan-mcp** 的源码副本，用于离线部署与版本固化。

- 上游地址：https://github.com/Canary-ECAD/eplan-mcp
- 收录时的上游提交：`6df8d83b3d1c4e5b5b915e7c8cec26db90fd4f2c`
- 许可证：MIT
- 版权：Copyright (c) 2025 Christian D. Lopez

原文许可证见 `mcp-server/LICENSE`，未做任何修改。按 MIT 条款，二次分发需保留该版权声明与许可文本。

本地收录时的改动仅限于**非功能性的仓库整理**：

- 剔除版本控制目录、CI 配置与客户端市场元数据（`.git/`、`.github/`、`.devin/`、`.claude-plugin/`）
- 未修改任何服务端代码逻辑

如需与上游同步，直接 `git pull` 上游对应目录覆盖即可。

## 本仓库自有内容

`skill/`、`docs/`、根目录文档为本项目自有内容，许可见根目录 `LICENSE`。

## 商标

EPLAN 是 EPLAN GmbH & Co. KG 的商标。本项目为独立第三方工具，与 EPLAN 官方无隶属或背书关系；使用需自行具备相应软件许可。