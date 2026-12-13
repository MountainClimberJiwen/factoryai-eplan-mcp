# 第三方来源与许可声明

## mcp-server/

`mcp-server/` 是开源项目 **eplan-mcp** 的**派生副本**：以上游为基线，叠加了在 EPLAN Electric P8 2.9.4 实机验证中必须的适配改动。

- 上游地址：https://github.com/Canary-ECAD/eplan-mcp
- 基线提交：`6df8d83b3d1c4e5b5b915e7c8cec26db90fd4f2c`（基线之后上游仍有更新，本副本未跟进）
- 许可证：MIT — Copyright (c) 2025 Christian D. Lopez，原文见 `mcp-server/LICENSE`

按 MIT 条款，二次分发保留上述版权声明与许可文本。

### 相对上游的改动

| 类别 | 内容 |
|---|---|
| 2.9 兼容 | 脚本编译的目标框架与 `csc.exe` 调用参数调整 |
| 2.9 兼容 | 文件路径 8.3 短名归一化（含空格/中文路径会被脚本宿主静默忽略） |
| 2.9 兼容 | 部分 action 的 Category 双名回退（版本间命名差异） |
| 结构 | 剔除版本控制目录、CI 配置、客户端市场元数据与多语言 README；保留 `tools.json`、`ACTION_COVERAGE.md`、`TOKEN_COST.md` |
| 脚本 | 新增 `check_setup.py`（环境自检）、`mcp_server/build_block.py`（端子排框图示例，路径改为运行期解析） |

未改动的部分保持上游原样。与上游同步时请以 diff 方式合并，勿整目录覆盖——上表第 1–3 项会被冲掉。

## EPLAN 数据

仓库不含任何 EPLAN 软件自带数据（符号库、模板、演示工程 `.edb`）。`docs/images/` 下仅有截图。

## 商标

EPLAN 是 EPLAN GmbH & Co. KG 的商标。本项目为独立第三方工具，与 EPLAN 官方无隶属或背书关系；使用需自行具备相应软件许可。