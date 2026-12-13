# eplan-mcp 安装与 2.9 连通验证报告

## 结论
`Canary-ECAD/eplan-mcp` 已在本机装好并与 **EPLAN Electric P8 2.9.4** 完成最小闭环验证：
连接 → Ping → 打开工程 → 回读焦点工程 → 读取页面/器件对象模型，全部成功。
旧的 `eplan-automate` skill 目录未删除、未改动。

## 部署位置
- 源码：`eplan-mcp\python\mcp_server\`
- 独立虚拟环境：`eplan-mcp\python\.venv\`（Python 3.13.18, 64 位）
- 入口：`mcp_server\server.py`，默认 stdio 传输
- 依赖：`mcp 1.30.0`、`pythonnet 3.2.1`（`basyx-python-sdk` 未装，AAS 工具被自动禁用，不影响主链路）

## 环境探测（自动识别）
- 检测到版本：`2.9`，full_version `2.9.4`，runtime `netfx`
- Bin：`C:\Program Files\EPLAN\Platform\2.9.4\Bin`
- 远程端口：`49152`（localhost），服务端版本 `2.9.4.14642`

## 验证结果（实测）

| 步骤 | 工具/动作 | 结果 |
| --- | --- | --- |
| 枚举本机 EPLAN | `detect_installed_versions` | 识别出 2.9.4 / netfx |
| 加载 API | pythonnet + RemoteClient DLL | 成功 |
| 连接 | `connect()` localhost:49152 | `success: true` |
| 心跳 | `ping()` | `alive: true`，EPLAN responding |
| 脚本通道探针 | `ExecuteScript` 运行 `[Start]` 脚本 | 结果文件回读 `ran: true` |
| 打开工程 | `ProjectOpen /OpenMode:Exclusive` | 成功，`verified: true` |
| 回读焦点工程 | `selectionset /TYPE:PROJECT` | 返回 Smoke-Copy.elk 绝对路径 |
| 读页面 | `live_query_pages(limit=20)` | matched 300 页，回读 20，含页面类型 |
| 读器件 | `live_query_functions(limit=20)` | matched 2871，回读 20，含设备位号 |
| MCP 握手 | `initialize` + `tools/list` | 握手成功，发布 **272 个工具**（full 模式） |
| **写动作（放置 PLC 点）** | `live_place_plc_point` → 符号落地 + FunctionDefinition + 位号/地址 | **成功**，回读 matched 1（见下） |

### 写动作实测（scratch 副本 SmokeWrite）
- 目标页 `&EFA2/1`，符号 `SPECIAL/PLCCP` variant 0，坐标 (120, 80)，类别 DI。
- 落地器件：`=+SMOKE-A1:DI a.0`，FunctionDefinition `PLCTerminal 1/2`，PLC 地址 `I0.0`，符号地址 `I0.0`，连接点 `DI a.0`。
- 回读 `live_query_functions(contains="SMOKE")` matched 1；`live_plc_io_list(contains="SMOKE")` 返回该点，地址/连接点/页面/模块均一致，写入库内并可被只读链路读回。
- 测试工程：`%TEMP%\eplan_mcp_scratch\SmokeWrite.elk`（由自带示例 `ESS_Sample_Project` 克隆的 scratch 副本）。
- **落盘状态（注意）**：该 SMOKE 点验证时处于 EPLAN 打开的内存工程中；2.9 的 DataModel `Project` 对象没有 `Save/Write` 方法，注册表中也未封装工程保存动作，远程通道本轮**未执行保存**，`.edb` 内 `.eod/.eox` 数据文件时间戳仍为模板原始值。要把该点保留到磁盘，需在 EPLAN GUI 中对 SmokeWrite 执行保存（Ctrl+S）后再关闭；否则关闭工程后该点不保留。

### 为 2.9 做的适配改动（源码）
- `cs_json.py`：新增 portable JSON 读取器 `JNode`（2.9 脚本编译器编译期不引用 Newtonsoft.Linq，写动作入参解析不能用 `JObject/JArray`）；结果写出仍走 `_McpJson`。
- `api/actions/ops.py`：新增 `_portable_ops_source`，2.9 portable 分支机械替换 Linq JSON 类型为 `JNode`，读取器锚点插入到 `[Start]` 方法前（class 体内）；`SetFunctionDefinition` 构造函数匹配改为「首参 Project、次参枚举 Category、后两参 Int16」。
- `api/actions/live.py`：`ResolveProject` 增加 8.3 短路径/长路径归一化（P/Invoke `GetLongPathName`，去 `.elk` 后缀后比较）；路径分隔符用 `(char)92` 规避普通三引号串的反斜杠转义。
- `api/actions/terminals_live.py`：`MakeFunctionDefinition` 同步同一套 ctor 匹配规则（该侧放置端子时同样依赖该构造函数）；回读/建排定义的分类判定新增 `FnCategory` 助手，先读 `FunctionCategory`、空则回退 2.9 实际成员名 `Category`（旧名取不到会导致端子被误判为非端子、排为空）。

### 2.9 上 FunctionDefinition 构造函数的实测结论
- 2.9 的类别枚举是嵌套类型 `Eplan.EplApi.DataModel.Function+Enums+Category`（成员含 `PLCTerminal`），**不是** 顶层 `FunctionCategory`；旧代码按参数名 `FunctionCategory` 匹配会漏掉正确构造函数。
- 可用的 4 参构造函数：`(Project prj, Function.Enums.Category category, Int16 group, Int16 id)`。另有一个首参为 `FunctionDefinitionLibrary` 的同名 4 参重载，以及一个 `MultiLangString` 组名/名称重载，匹配时必须按首参类型区分。

## 测试工程
- 来源：自带示例 `ESS_Sample_Project` 克隆副本
- 路径：`eplan-smoke\eplan-workspace\Smoke-Copy\Smoke-Copy.elk`
- 打开模式：Exclusive；页面与器件计数来自该副本。

## 演示工程 DemoStation（本轮搭建并落盘）

### 工程内容（一条小型输送/装配工位的 PLC 控制样图）
基于干净基础模板 `IEC_bas001.zw9` 新建，未沿用 300 页杂物的示例克隆。三张图页（单线图，4 mm 栅格）：

- `+ST/1` PLC 回路：PLC 主机 `=+ST-A1`，电源脚 `L+` / `M`；4 路数字量输入、4 路数字量输出，每路带中文功能文本。
- `+ST/2` 端子排：`=+ST-X1`，8 个端子 `1–8`，排定义文本「现场端子排 X1」。
- `+ST/3` 端子排框图（按参考样图复刻）：箱体标识 `VF4`，箱内件号 `T072-20`；上排 3 端子 L / N / PE，下排 6 端子 L / L / L / N / N / N；出线电位 `L20`、`N20`，右侧标注线径 `2.5mm²`；对应排 `=+ST-X2`，9 个端子。

| PLC 通道 | 地址 | 现场器件 | 功能文本 |
| --- | --- | --- | --- |
| DI a.1 | I0.1 | `=+ST-B1` 接近开关 | 物料到位 |
| DI a.2 | I0.2 | `=+ST-S1` 常开按钮 | 启动按钮 常开 |
| DI a.3 | I0.3 | `=+ST-S2` 常闭按钮 | 停止按钮 常闭 |
| DI a.4 | I0.4 | `=+ST-B2` 接近开关 | 光电保护 |
| DO a.1 | Q0.1 | `=+ST-Y1` 电磁阀线圈 | 推料电磁阀 |
| DO a.2 | Q0.2 | `=+ST-K1` 线圈 | 输送电机接触器 |
| DO a.3 | Q0.3 | `=+ST-H1` 灯 | 运行指示灯 |
| DO a.4 | Q0.4 | `=+ST-H2` 灯 | 报警指示灯 |

### 回读校验（重开持久化副本后实测）
- 页面：`+ST/1`、`+ST/2`，均 `CircuitSingleLine`，matched 2。
- PLC IO：8 点，地址 I0.1–I0.4 / Q0.1–Q0.4 与上表一致，中文文本均在。
- 端子排：`=+ST-X1`，8 端子 1–8，排定义挂在 `+ST/2`；`definitionsWithoutTerminals` 为空。
- 连接：`+ST/1`、`+ST/2` 共 14 条 Connection。
- 功能文本：27 个图元回读，PLC 点与现场器件文本齐全；电源脚、单独端子文本为空（正常）。

### 端子排框图页 +ST/3（第二轮复刻）
- 图元清单：1 个箱体矩形（`SPECIAL/PANP`，左上 (100,228)、右下 (300,164)）；9 个端子符号（`IEC_symbol/X2_1` variant 0，竖向引脚）；9 条引线；13 个自由文本（VF4、T072-20、L/N/PE、下排 LLL/NNN、L20、N20、2.5mm²）。
- 批量动作 33 项全部 success、failed 0、无重叠；页面 `placementCount = 33`。
- 排 `=+ST-X2`，端子 `1–9`，排定义文本「电源端子排 VF4」，未挂件号（`T072-20` 仅作箱内自由文本；未知件号 `AddArticleReference` 会抛错）。
- 重开持久化校验副本后回读：`+ST/3` 33/33 图元；`=+ST-X2` 9 端子；`=+ST-X1` 仍 8 端子；`+ST/1` 18、`+ST/2` 9。
- 磁盘核对：交付副本 `.edb` 内可检索到 `T072-20`、`VF4`、`L20`、`N20`、`2.5mm²` 字符串。
- 与参考图的差异：参考图出线 `L20`/`N20` 带向下箭头，当前批量 `line` 动作未暴露 `StartArrow/EndArrow`，引线无箭头；端子符号自带位号后缀 `-X2 1 … -X2 9`（EPLAN 常规表现）；箱内上下排之间未画内部跳线。

### 落盘方式（2.9 实测结论）
- DataModel `Project` 对象无 `Save/Write/Flush` 方法；动作注册表与运行时 `FindAction` 均无主工程保存动作（已解析到的只有 ProjectCopy / ProjectExport / ProjectClose / ProjectNew）。
- 可行落盘途径：`ProjectManager.CopyProject(srcElk, dstElk, CopyMode.All)`（枚举：`All=0`、`WithoutEvaluation=1`、`OnlyProjecthead=2`、`OnlyLogic=3`、`Snapshot=32768`）。实测 `All` 会把**当前内存中的未保存改动一并序列化**到副本，而非只复制磁盘旧状态；重开副本后上述图元、文本、端子、连接全部仍在。
- 落盘判据：交付副本 `Function.eod` 50 654 字节、`Connection.eod` 13 720 字节、`Page.eod` 4 536 字节、`Instance.eod` 408 285 字节（模板原始对应文件为 1 字节/旧时间戳）。

### 成品交付路径
- `new-chat\EPLAN_DemoStation\DemoStation.elk`（配套 `DemoStation.edb\`），已清除复制时带入的 `.lck` 锁文件；同目录 `框图页预览_ST3.png` 为 `+ST/3` 的导出截图。
- 打开方式：EPLAN 中「打开工程」选择该 `.elk`；副本内符号库、表单、图层等随 `CopyMode.All` 一并拷入。
- scratch 中间副本：`%TEMP%\eplan_mcp_scratch\DemoStation_Persist.elk`（临时目录，可被系统清理，不作为交付依据）。

### 已知局限（展示前知悉）
- 两列符号均为竖向（引脚朝上/下），列与列之间**没有横向自动走线**；14 条连接为竖向/符号内部及端子侧连接。横向 `place_connected` 对齐在 2.9 未实测成立。
- 功能文本以未设语言键的 `??_??@中文;` 形式存储，EPLAN 界面正常显示中文；未改写为规范的 `zh_CN@...;` 多语言格式。
- 物料号、PLC 模块/机架/槽位、PROFINET 站名、数据类型等属性多为空；IO 列表无独立 PLC box 模块对象。
- scratch 内原始 `DemoStation`（内存改动未落盘）与旧 `SmokeWrite` 仍处于打开状态；交付以 `EPLAN_DemoStation` 目录为准。

## 兼容性说明（2.9 vs 仓库目标版本）
- 仓库脚本主机主推 2026 / 2027；README 称 2025 及更老默认拒绝。**本机 2.9.4 实测脚本通道（ExecuteScript + [Start]）可用**，原因：
  - `cs_json.py` 已为 2.9 提供 portable JSON 写入（不走 Newtonsoft）；
  - `versions.py` 把 2.9 识别为 `netfx`，加载 `*u.dll`。
- 仍需留意的风险点：
  - 少数依赖 2026+ 新增 API 或 Roslyn 内编译的工具（`eplan_live_*` 之外的脚本主机高级特性）在 2.9 上可能编译失败；本次验证了连接、工程打开、只读查询，以及一个 PLC 连接点放置写动作。
  - 其余写操作（放置普通器件/柜体、改批量属性、导出/报告、端子排生成）尚未在 2.9 上逐一验证；执行前建议先用 scratch 副本。
  - 远程通道无鉴权，仅应连 localhost 或受信内网。

## 手动注册到 MCP 客户端（待执行）
仓库自带 `python\install.py` 会自动注册到 Claude Code；本机当前未检测到 `claude` CLI，因此未自动注册。stdio 启动命令：

```
"<venv>\Scripts\python.exe" "<mcp_server>\server.py"
```

环境变量可选：
- `EPLAN_MCP_MODE=full|discovery`（默认 full）
- `MCP_TRANSPORT=stdio|streamable-http`（默认 stdio）
- `EPLAN_MCP_ACTION_TIMEOUT`（动作超时秒，默认 600）
- `EPLAN_MCP_ENABLE_TOOLS`（放行默认关闭的写/UI 工具）

## 当前默认关闭的工具（stderr 提示）
`eplan_addin_build`、`eplan_addin_deploy`、`eplan_addin_update`、`eplan_scratch_symbols_create`、`eplan_ui_dismiss_watch_start`、`eplan_ui_drive` —— 需显式列入 `EPLAN_MCP_ENABLE_TOOLS` 才发布。
