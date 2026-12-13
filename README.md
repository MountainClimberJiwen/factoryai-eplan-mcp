# factoryai-eplan-mcp

面向 **EPLAN Electric P8** 的 AI 自动化工具集：一个本地 MCP 服务器（AI 直连正在运行的 EPLAN 并执行动作）+ 一个 Skill（教 AI 按正确流程生成、编译、执行、校验 EPLAN 作业）。

本仓库用于在任意一台 Windows 机器上**从零复现**这套环境。

## 仓库结构

```
factoryai-eplan-mcp/
├── README.md                  # 本文件：定位与快速开始
├── LICENSE                    # 本仓库自有部分（skill / docs）
├── THIRD_PARTY_NOTICES.md     # 第三方来源与许可声明
├── .gitignore
├── docs/
│   ├── SETUP.md               # 安装与自检清单（推荐先读，可逐步执行）
│   └── WRITE-PERSISTENCE.md   # 写盘与保存能力：MCP 能改到什么程度、怎么落盘
├── skill/                     # AI Skill：eplan-automate
│   ├── SKILL.md
│   ├── agents/openai.yaml
│   ├── references/            # 作业规范、执行说明、集成笔记、示例 spec
│   └── scripts/               # 探测 / 生成 add-in / 编译 / 执行 / 测试
└── mcp-server/                # MCP 服务器源码（上游 MIT 项目原样收录）
    ├── python/                # 本地 MCP 服务端（连接并操控正在运行的 EPLAN）
    │   ├── install.py         # 一键建 venv + 装依赖 + 注册到 Claude Code
    │   └── mcp_server/        # server.py 与各 action 实现
    ├── dotnet/                # script host / C# 侧组件
    ├── docs/                  # 上游原始文档
    └── LICENSE                # 上游 MIT 许可证（必须保留）
```

## 两条能力线，别混用

| | 用途 | 入口 |
|---|---|---|
| **MCP 服务器** | 对**已打开**的 EPLAN 工程做动作：连实例、开/关工程、导出、报表、脚本、读写对象 | `mcp-server/python/install.py` |
| **Skill（eplan-automate）** | 让 AI 生成结构化 JSON spec → 编译 C# add-in → 通过 EPLAN action 框架执行 → 校验状态文件 | `skill/SKILL.md` |

MCP 适合"交互式、边看边改"；Skill 适合"离线生成、一次成批落地、可回读校验"。两者可以同时在用。

## 快速开始（三步）

1. **装 MCP 服务端**（64 位 Python 3.10+）

   ```powershell
   python mcp-server\python\install.py
   ```

   脚本会自建 `mcp-server\python\.venv`、安装依赖，并把 `eplan` 注册到 Claude Code（user 级）。
   没有装 Claude Code 时，脚本会打印手动注册命令，命令固定为：
   `& "<仓库>\mcp-server\python\.venv\Scripts\python.exe" "<仓库>\mcp-server\python\mcp_server\server.py"`

2. **在 EPLAN 里放开远程访问**

   文件 → 设置… → 工作站 → 接口 → 远程访问 → 勾选「允许通过 Remote Client 远程访问」。
   不勾这一项，MCP 一定连不上。

3. **加载 Skill** 并验证连通

   把 `skill/` 目录放进 AI 客户端的 skill 目录（如 `~/.codex/skills/eplan-automate` 或 Claude Code 的 skills 目录），
   然后启动 EPLAN、打开任意工程，对 AI 说 `connect to eplan`。

详细步骤、逐项自检命令与常见故障见 **[docs/SETUP.md](docs/SETUP.md)**。

## 版本与兼容性（必读）

- 上游 MCP 与 Skill 的目标是 **EPLAN Electric P8 2022–2026**（含 2026/2027 文档口径），并假设 API 程序集随安装提供。
- **本仓库收录的是上游原始代码，不含针对 EPLAN 2.9 的适配补丁。**
  在 2.9.4 上曾实测需要额外改动（脚本编译目标框架、8.3 短路径归一化、部分 action 的 Category 双名回退等），这些补丁在另一台机器上，未并入本仓库；在 2.9 环境部署时按 `docs/SETUP.md` 的"2.9 适配提示"逐条核对。
- 不同 EPLAN 版本的 API 程序集**不能混用**。探测脚本会打印实际版本与 `Bin` 路径，先看输出再编译。

## 关于隐私与可移植性

本仓库在发布前做过统一清理，**不含**：个人姓名、邮箱、账号名、本机绝对路径（`C:\Users\<某人>\...`）、机器名、内网 IP 与端口、安装日志、试用/授权相关文件、以及任何本地生成的作业产物（`_demo_job`、`*.status.json` 等）。

文档中的路径一律使用占位写法（`<仓库>`、`C:\Projects\EPLAN`、`C:\Users\<user>`），按实际环境替换即可。

## 许可

- 本仓库自有内容（`skill/`、`docs/`、README）：见 [LICENSE](LICENSE)。
- `mcp-server/`：第三方 MIT 项目，版权归原作者，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与 `mcp-server/LICENSE`。二次分发请保留原始版权声明。