# factoryai-eplan-mcp

> **FactoryAI** · 下一代电气自动化设备开发平台 ｜ <https://factoryai.ltd/> ｜ ljwscu@gmail.com

面向 **EPLAN Electric P8** 的 AI 自动化工具集：一个本地 MCP 服务器（AI 直连正在运行的 EPLAN 并执行动作）+ 一个 Skill（教 AI 按正确流程生成、编译、执行、校验 EPLAN 作业）。

本仓库用于在任意一台 Windows 机器上**从零复现**这套环境，源码已按 EPLAN 2.9 实机验证的形态固化。

## 仓库结构

```
factoryai-eplan-mcp/
├── README.md
├── LICENSE                    # 本仓库自有部分（skill / docs）
├── THIRD_PARTY_NOTICES.md     # 第三方来源与许可（mcp-server 为上游派生）
├── .gitignore
├── docs/
│   ├── EPLAN_SETUP.md         # ★ 主手册：安装、配置、人机协同、排障（先读这个）
│   ├── SETUP.md               # 速查版自检清单（可逐步执行）
│   ├── WRITE-PERSISTENCE.md   # 写盘与保存能力：改内存≠落盘，怎么配合
│   ├── VERIFY-REPORT-2.9.md   # 2.9 实机连通验证记录
│   └── images/                # 演示工程页面截图
├── skill/                     # AI Skill：eplan-automate
│   ├── SKILL.md
│   ├── agents/openai.yaml
│   ├── references/            # 作业规范、执行说明、集成笔记、示例 spec
│   └── scripts/               # 探测 / 生成 add-in / 编译 / 执行 / 测试
└── mcp-server/                # MCP 服务器源码（上游 MIT 派生 + 2.9 适配）
    ├── mcp_server/            # server.py 与各 action 实现
    ├── install.py             # 建 venv + 装依赖 + 注册到 Claude Code
    ├── check_setup.py         # 环境自检（版本/程序集/依赖/连通）
    ├── requirements-min.txt
    ├── tools.json             # 工具清单
    └── LICENSE                # 上游 MIT 许可证（必须保留）
```

## 两条能力线，别混用

| | 用途 | 入口 |
|---|---|---|
| **MCP 服务器** | 对**已打开**的 EPLAN 工程做动作：连实例、开/关工程、导出、报表、脚本、读写对象 | `mcp-server/install.py` |
| **Skill（eplan-automate）** | 让 AI 生成结构化 JSON spec → 编译 C# add-in → 通过 EPLAN action 框架执行 → 校验状态文件 | `skill/SKILL.md` |

MCP 适合"交互式、边看边改"；Skill 适合"离线生成、一次成批落地、可回读校验"。两者可同时使用。

## 快速开始（三步）

1. **装 MCP 服务端**（64 位 Python 3.10+）

   ```powershell
   python mcp-server\check_setup.py     # 先自检：EPLAN 版本 / API 程序集 / 依赖
   python mcp-server\install.py         # 再安装并注册
   ```

   `install.py` 会自建 `mcp-server\.venv`、安装依赖，并把 `eplan` 注册到 Claude Code（user 级）。
   没有 Claude Code 时改用标准 MCP 配置：

   ```json
   { "mcpServers": { "eplan": {
       "command": "<仓库>\\mcp-server\\.venv\\Scripts\\python.exe",
       "args": ["<仓库>\\mcp-server\\mcp_server\\server.py"] } } }
   ```

2. **在 EPLAN 里放开远程访问**

   文件 → 设置… → 工作站 → 接口 → 远程访问 → 勾选「允许通过 Remote Client 远程访问」。
   不勾这一项，MCP 一定连不上。

3. **加载 Skill 并验证连通**

   把 `skill/` 放进客户端的 skills 目录（目录名建议 `eplan-automate`），启动 EPLAN，对 AI 说 `connect to eplan`。

完整步骤、人机协同约定与故障排查见 **[docs/EPLAN_SETUP.md](docs/EPLAN_SETUP.md)**；逐项勾选版见 **[docs/SETUP.md](docs/SETUP.md)**。

## 版本与兼容性

- 本仓库 `mcp-server/` 是上游 MIT 项目的**派生版本**，已在 **EPLAN Electric P8 2.9.4** 上实测打通（连接、读工程、建页、放置图元、端子排框图、关工程）。基线来自上游 `Canary-ECAD/eplan-mcp`，具体适配点见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
- 2.9 上打到过的主要坑：目标框架与 `csc.exe` 参数、含空格/中文路径需 8.3 归一化、部分 action 的 Category 双名回退。源码中已处理，不要再"优化"掉。
- 不同 EPLAN 版本的 API 程序集**不能混用**。先跑 `check_setup.py`，看清实际版本与 `Bin` 路径再动手。
- 演示工程（`DemoStation`）未随仓库发布：其 `.edb` 内含 EPLAN 符号库副本、体积大且属软件自带数据。截图见 `docs/images/`，需要工程可按 `docs/EPLAN_SETUP.md` 自行复现。

## 关于隐私与可移植性

发布前做过统一清理，**不含**：个人姓名、邮箱、账号名、本机绝对路径、机器名、内网 IP 与端口、安装日志、授权/试用文件，以及本地生成的作业产物（`*.status.json`、`_demo_job` 等）。文档中路径一律用占位写法（`<仓库>`、`C:\Projects\EPLAN`、`C:\Users\<user>`）。

## 许可

- `skill/`、`docs/`、README：[LICENSE](LICENSE)
- `mcp-server/`：MIT 派生物，保留上游版权声明，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与 `mcp-server/LICENSE`
- EPLAN 是 EPLAN GmbH & Co. KG 的商标；本项目与官方无隶属关系，使用需自备软件许可
