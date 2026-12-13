# EPLAN MCP 离线移植包 — EPLAN 安装配置指南（EPLAN_SETUP.md）

> 这份文件面向**接手部署的 AI 代理**：在一台新电脑上把本包装好、连通 EPLAN、打开演示工程并自检通过。请按章节顺序执行；每一步都给出了判定标准，未达标不要进入下一步。
>
> 验证基线：本机 Windows + **EPLAN Electric P8 2.9.4**（runtime `netfx`）+ Python 3.13.18（64 位）+ MCP SDK 1.30.0 + pythonnet 3.2.1。源码自带针对 2.9 的适配补丁，见第 7 节，升级上游代码时不要把这些补丁覆盖掉。

## 0. 包内结构

```
eplan-mcp-portable/
├── EPLAN_SETUP.md              ← 本文件（安装 / 连通 / 核对引导，先读这个）
├── check_setup.py              ← 开箱自检脚本（只读，不写工程）
├── server/
│   ├── install.py               ← 上游安装器（建 venv + 注册 Claude Code）
│   ├── requirements.txt         ← 完整依赖（含可选 AAS SDK）
│   ├── requirements-min.txt     ← 最小依赖（mcp + pythonnet，推荐先用这个）
│   ├── tools.json
│   ├── ACTION_COVERAGE.md
│   ├── TOKEN_COST.md
│   └── mcp_server/              ← MCP 服务端源码（已含 2.9 适配）
│       ├── server.py            ← 入口，默认 stdio
│       ├── eplan_connection.py   ← 连接管理 / 版本探测
│       ├── cs_json.py            ← 2.9 portable JSON 读取器（适配件）
│       ├── api/actions/          ← 各类 eplan_* 动作封装
│       ├── connection/          ← CLR 引导、进程、版本探测
│       ├── scripts/generated|results|ops/  ← 运行时生成物目录（随用随建）
│       └── build_block.py        ← +ST/3 框图复现脚本（参考件，路径为本机 scratch）
├── demo-project/
│   ├── DemoStation.elk          ← 演示工程链接文件
│   ├── DemoStation.edb/         ← 演示工程数据（三页图 + 符号库 + 表单）
│   └── 框图页预览_ST3.png        ← +ST/3 导出截图，用于肉眼对照
└── docs/
    └── 连通验证报告.md          ← 首台机器的实测记录、回读数字、已知局限
```

**包内不含**：Python 虚拟环境（`.venv`）、运行日志（`actions.jsonl`）、生成的临时 C# 脚本/JSON 结果、scratch 中间工程。这些在目标机上按需重建。

## 1. 前置条件（先确认，不要假设）

- 操作系统：**Windows 64 位**（EPLAN 是 64 位进程，Python 也必须 64 位）。
- 已安装 **EPLAN Electric P8**。本包在 2.9.4 上实测；上游宣称支持 2024–2027，但 2.9 之外的版本行为需另行验证。
- **Python 3.10+ 64 位**（实测 3.13.18；32 位解释器不可用）。
- 一个 MCP 客户端（Claude Code 或其他 host）。
- **硬约束**：MCP 服务端必须与 EPLAN **装在同一台机器**。服务端通过 pythonnet 本地加载 EPLAN DLL，脚本文件与结果文件走本地路径，不能跨机直连（跨机只能把服务端放 EPLAN 机器上再做 HTTP/隧道转发，见 `server/mcp_server/README.md` 的 Remote topology 一节）。

## 2. 主动检测本机环境（setup 的第一步，必须先做）

不要假设 EPLAN 已装好、端口已通。先运行自检脚本：

```powershell
# 在包根目录下；用任意 64 位 Python 3.10+ 解释器均可（此时 venv 还没建）
python .\check_setup.py
# 机器可读结果：
python .\check_setup.py --json
```

退出码：`0` = 无硬性阻断；`1` = 存在硬性阻断（Python 版本/位数、源码缺失、未检测到 EPLAN）。端口未监听只记为 **WARNING**（EPLAN 可能只是还没启动），不算阻断。

### 检测口径（脚本内部判定逻辑，排障时对照）

| 检查项 | 判定方式 |
| --- | --- |
| Python | `sys.maxsize > 2**32` 且版本 ≥ 3.10 |
| 源码布局 | `server/mcp_server/server.py`、`requirements.txt`、`api/actions/{live,ops,terminals_live}.py`、`connection/versions.py`、演示工程 `.elk/.edb` 均存在 |
| EPLAN 安装 | 扫描 Platform 根目录下每个 `<版本>\Bin\`，存在 `Eplan.EplApi.RemoteClientu.dll` 才算安装；Platform 根默认 `C:\Program Files\EPLAN\Platform`，非标准路径用环境变量 `EPLAN_PLATFORM_ROOT` 覆盖 |
| 运行时 | 同目录存在 `Grpc.Net.Client.dll` → `coreclr`（2027+）；否则 `netfx`（2026 及更老，含 2.9） |
|  remoting 端口 | TCP 连接 `localhost:49152`（可用 `EPLAN_MCP_PORT` 覆盖）；EPLAN 启动后才监听 |
| Python 依赖 | 能否 `import mcp`、`import pythonnet`（装依赖前应为缺失，属正常） |

### 分支处理

- **未检测到 EPLAN**：停止后续安装，告知用户先安装 EPLAN Electric P8，不要跳过。
- **检测到多个版本**：记录每个条目的 `version / full_version / runtime / bin`；后续 `eplan_connect` 可显式指定大版本，默认自动选最新。
- **端口关闭**：先完成第 3 节依赖安装，第 4 节启动 EPLAN 后再复测。

## 3. 安装 Python 依赖

在 `server\` 目录下为服务端建**独立 venv**（不要复用系统 Python 或其他项目的环境）：

```powershell
$pkg = Split-Path -Parent $MyInvocation.MyCommand.Definition   # 包根目录，按实际路径替换
cd "$pkg\server"

# 1) 建 venv（解释器需为 64 位 Python 3.10+）
python -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip

# 2) 装最小依赖（推荐；AAS 数字孪生工具不用就不必装 basyx）
.venv\Scripts\python.exe -m pip install -r requirements-min.txt

#    或装完整依赖（含 basyx-python-sdk，用于 aas_* 工具）：
#    .venv\Scripts\python.exe -m pip install -r requirements.txt
```

安装后用同一解释器复验：

```powershell
.venv\Scripts\python.exe -c "import mcp, pythonnet; print('deps ok')"
```

- 若 `basyx-python-sdk` 在目标环境装不上：用 `requirements-min.txt` 即可，`aas_*` 工具会被自动禁用，不影响电气主链路。
- 上游 `install.py` 会复用/升级这个 venv 并尝试注册到 Claude Code；本机未检测到 `claude` CLI 时它只装依赖、不注册，注册手动做（第 5 节）。

## 4. 启动 EPLAN 并连通

1. **先启动 EPLAN Electric P8**，等主界面完全就绪（不要在启动画面阶段连接）。
2. 由 MCP 客户端拉起服务端，或手动跑 `server.py`（stdio 模式下手动跑会等待客户端输入，属正常）。
3. 按顺序调用连接类工具：

| 顺序 | 工具 | 作用 / 判据 |
| --- | --- | --- |
| 1 | `eplan_versions` | 只读磁盘列出本机 EPLAN，不加载 DLL；结果应与 `check_setup.py` 一致 |
| 2 | `eplan_connect` | 连接 EPLAN。2.9 机器传 `version="2.9"`；多版本时显式指定，避免自动选到最新版。返回 `success: true` |
| 3 | `eplan_ping` | 确认实例在响应，返回 `alive: true` |
| 4 | `eplan_status` | 核对当前连接的 host/port/目标版本 |

- localhost 端口可自动探测；远程/异常情况显式传 `host`、`port`。
- **安全**：EPLAN remoting 通道**无鉴权**，只允许连 `localhost` 或受信内网，不要暴露到公网。
- DLL 一经加载进服务端进程，切换 EPLAN 版本需要**重启服务端进程**；连错版本时不要在同进程反复重连。

## 5. 注册到 MCP 客户端

stdio 模式的客户端配置（把路径换成目标机上包内 venv 的 `python.exe` 与 `server.py` 绝对路径）：

```json
{
  "mcpServers": {
    "eplan": {
      "command": "C:\\path\\to\\eplan-mcp-portable\\server\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\eplan-mcp-portable\\server\\mcp_server\\server.py"],
      "env": {
        "EPLAN_MCP_MODE": "discovery"
      }
    }
  }
}
```

无 `claude` CLI 时的等价手动命令：

```powershell
claude mcp add eplan -s user -- "C:\path\to\server\.venv\Scripts\python.exe" "C:\path\to\server\mcp_server\server.py"
```

### 常用环境变量

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `EPLAN_MCP_MODE` | `full` | `full` 全量发布工具；`discovery` 只发布核心工具，其余走元工具按需加载（省 token） |
| `MCP_TRANSPORT` | `stdio` | `http` 时配合 `MCP_HOST`（默认 `127.0.0.1`）、`MCP_PORT`（默认 `8321`） |
| `EPLAN_MCP_SCRATCH` | `%TEMP%\eplan_mcp_scratch` | 临时克隆工程/生成物根目录，可被清空 |
| `EPLAN_MCP_ACTION_TIMEOUT` | 600 | 单个动作超时秒数 |
| `EPLAN_MCP_JSON_MODE` | `auto` | `auto` 按版本选；2.9 必须走 `portable` 写入器，必要时显式设 `portable` |
| `EPLAN_PLATFORM_ROOT` | `C:\Program Files\EPLAN\Platform` | 非标准安装路径覆盖 |
| `EPLAN_MCP_ENABLE_TOOLS` | 空 | 逗号分隔放行默认关闭的写/UI 工具（见下） |

### 默认关闭的工具（需显式放行）

`eplan_ui_drive`、`eplan_ui_dismiss_watch_start`、`eplan_addin_build`、`eplan_addin_deploy`、`eplan_addin_update`、`eplan_scratch_symbols_create`。在 `EPLAN_MCP_ENABLE_TOOLS` 中列出工具名（或 `all`）才会注册；它们的清理工具始终开启。演示与只读核查不需要放行这些。

## 6. 打开演示工程并核对

工程位置：`demo-project\DemoStation.elk`（与 `DemoStation.edb\` 同目录）。在 EPLAN 中「打开工程」选择该 `.elk`，或用工程打开类工具打开。

### 应见内容（回读判据）

| 页面 | 内容 | 回读基准 |
| --- | --- | --- |
| `+ST/1` | PLC 回路：主机 `=+ST-A1`，电源 `L+/M`，4 路 DI（I0.1–I0.4）、4 路 DO（Q0.1–Q0.4） | 18 个图元 |
| `+ST/2` | 现场端子排 `=+ST-X1`，端子 1–8 | 9 个图元；排内 8 端子 |
| `+ST/3` | 端子排框图：箱体 `VF4`、件号 `T072-20`；上排 L/N/PE，下排 L/L/L/N/N/N；出线 `L20`/`N20`；线径 `2.5mm²`；排 `=+ST-X2` 端子 1–9 | 33 个图元；排内 9 端子 |

肉眼对照 `框图页预览_ST3.png`。回读工具：页面读取、端子排列表（`api/actions/schematic.py`、`terminals_live.py` 封装；MCP 工具名以客户端工具列表为准）。

说明：`ProjectInfo.xml` 里保留了制作机器上的工程绝对路径元数据；在新机器打开后，经一次保存/另存即会刷新，不影响首次打开。若打开时报锁文件占用，删除 `.edb` 内残留的 `*.lck` 再试。

## 7. 本包已内置的 2.9 适配（升级上游时不要回退）

下列文件携带了在 2.9.4 上实测通过的机械适配。若以后用上游新版源码覆盖，必须先核对这些改动是否保留：

| 文件 | 适配内容 |
| --- | --- |
| `mcp_server\cs_json.py` | portable JSON 读取器 `JNode`：2.9 脚本编译器编译期不引用 Newtonsoft.Linq，写动作入参解析不能用 `JObject/JArray`；结果写出仍走原通道 |
| `api\actions\ops.py` | `_portable_ops_source`：2.9 portable 分支把 Linq JSON 类型机械替换为 `JNode`；`SetFunctionDefinition` 构造函数匹配改为「首参 Project、次参枚举 Category、后两参 Int16」 |
| `api\actions\live.py` | `ResolveProject` 做 8.3 短路径/长路径归一化（P/Invoke `GetLongPathName`，去 `.elk` 后缀比较）；路径分隔符规避转义 |
| `api\actions\terminals_live.py` | `MakeFunctionDefinition` 同一套 ctor 匹配；排定义分类判定 `FnCategory` 双名回退：先读 `FunctionCategory`，取不到再用 2.9 实际成员名 `Category`（否则端子被误判为非端子、排读空） |

2.9 上的两个已知 API 事实（排障参考）：

- 类别枚举是嵌套类型 `Function+Enums+Category`（成员含 `PLCTerminal`），不是顶层 `FunctionCategory`。
- DataModel `Project` 对象**没有** `Save/Write/Flush` 方法，动作注册表也没有主工程保存动作；落盘只能走第 8 节的复制途径。

## 8. 日常使用纪律与写动作注意事项

- **写动作先在 scratch 副本上做**，不要直接在交付工程上试错。scratch 根由 `EPLAN_MCP_SCRATCH` 指定。
- **落盘途径（2.9 实测唯一可行）**：`ProjectManager.CopyProject(srcElk, dstElk, CopyMode.All)`。枚举值：`All=0`、`WithoutEvaluation=1`、`OnlyProjecthead=2`、`OnlyLogic=3`、`Snapshot=32768`。`All` 会把当前内存中未保存的改动一并序列化进副本；复制后**重开副本回读**，确认图元/文本/端子/连接仍在，再作为交付件。
- 运行时目录：`scripts\generated\`（临时 C#）、`scripts\results\`（临时 JSON）、`scripts\ops\`；`logs\actions.jsonl` 是动作审计轨迹，含真实路径，不要随意外发。
- 演示工程的已知局限（详见 `docs\连通验证报告.md`）：
  - 列与列之间没有横向自动走线；
  - 中文文本以未设语言键的 `??_??@中文;` 形式存储，界面显示正常，但不是规范的 `zh_CN@...;` 多语言格式；
  - 物料号、PLC 模块/槽位、PROFINET 站名、数据类型等属性多为空；框图件号 `T072-20` 是自由文本，未挂正式物料号；
  - 框图出线 `L20`/`N20` 参考图带向下箭头，当前画线封装未暴露箭头端点，引线无箭头。

## 9. 排障清单

| 现象 | 检查 | 处理 |
| --- | --- | --- |
| `eplan_connect` 连不上 49152 | EPLAN 是否已启动；端口是否被占；目标版本 DLL 是否在 `Bin` 目录 | 先启动 EPLAN 等主界面就绪；`eplan_versions` 核对安装；确认 `EPLAN_PLATFORM_ROOT` |
| 脚本报编译错误、找不到 Newtonsoft 类型 | 是否误走 newtonsoft JSON 写入器 | 设 `EPLAN_MCP_JSON_MODE=portable`；2.9 不要用 Linq JSON 类型 |
| 端子排读空 / 端子被误判 | 是否覆盖了 `terminals_live.py` 的 Category 双名回退 | 恢复第 7 节适配件 |
| 提示「无法打开 Microsoft Access 数据库 / 32 位 Office」 | Office 数据库驱动位数与 64 位 EPLAN 不匹配 | 不阻断只读链路；需要写库/物料管理时装 64 位 Access 驱动 |
| 工程打不开 / 报占用 | `.elk` 与 `.edb` 是否同目录；是否有残留 `.lck` | 同目录放置；删除 `*.lck` 后重开 |
| `import mcp / pythonnet` 失败 | venv 解释器是否装错；是否用了系统 Python | 在包内 `.venv` 解释器下重装依赖 |
| 连到了错误的 EPLAN 版本 | DLL 已加载进当前进程 | 重启服务端进程，再 `eplan_connect(version=...)` |
| 动作超时 | 大工程/导出类动作 | 调大 `EPLAN_MCP_ACTION_TIMEOUT` |

## 10. 材料来源与复现

- 上游仓库：`Canary-ECAD/eplan-mcp`；本包为离线拷贝，服务端源码以 `server/mcp_server/` 为准，动作清单见 `server/mcp_server/README.md` 与 `server/ACTION_COVERAGE.md`。
- 演示工程由干净基础模板 `IEC_bas001.zw9` 搭建；`server/mcp_server/build_block.py` 记录了 `+ST/3` 框图的坐标、标签与动作清单（其中工程路径为本机 scratch，复现时改成目标机路径）。
- 首台机器的连通过程、回读数字、落盘判据与未决问题：`docs/连通验证报告.md`。
