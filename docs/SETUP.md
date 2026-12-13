# 安装与自检清单（EPLAN AI 工具集）

写给"要在一台新 Windows 机器上把这套东西跑起来"的人和 AI。
按顺序执行，每步都有可验证的输出；**不要跳步**，尤其是第 1 步的探测结果决定了后面所有编译参数。

占位约定：

- `<仓库>` = 本仓库根目录，例如 `D:\factoryai-eplan-mcp`
- `<user>` = 当前 Windows 用户名
- `C:\Projects\EPLAN` = 建议的作业目录（任意可写路径都行，但**不要用生产工程的唯一副本**）

---

## 0. 前提确认

| 项 | 要求 | 怎么查 |
|---|---|---|
| 操作系统 | Windows 10/11 x64 | `[Environment]::Is64BitOperatingSystem` 应为 `True` |
| EPLAN | Electric P8 已安装且**能正常启动到有工程界面** | 手动启动一次，确认没有停在许可/更新对话框 |
| Python | 64 位 3.10+，且位数必须与 EPLAN 进程一致 | `python -c "import sys;print(sys.version, sys.maxsize>2**32)"` |
| 客户端 | Claude Code / Codex / 任意支持 MCP 的 AI 客户端 | — |

许可没搞定之前不要往下走：API 侧的一切调用都会失败，且报错信息不会告诉你"其实是没许可"。

---

## 1. 探测本机 EPLAN（最先做）

```powershell
powershell -ExecutionPolicy Bypass -File "<仓库>\skill\scripts\probe_eplan.ps1" -AsJson
```

关注输出里的四项，记下来，后面编译要用：

- EPLAN 主版本（如 2.9 / 2024 / 2026）
- `Electric P8` 可执行文件路径
- Platform `Bin` 目录（API 程序集 dll 所在）
- `csc.exe` 路径与目标框架（.NET Framework 4.x）

如果脚本报"找不到 API 程序集"，通常是装的是精简版或者 32/64 位装错，先修 EPLAN 安装，不要在脚本里绕。

---

## 2. 安装 MCP 服务端

```powershell
cd "<仓库>\mcp-server\python"
python install.py
```

脚本做三件事：建 `python\.venv` → 安装 `mcp_server\requirements.txt` → 用 `claude mcp add eplan -s user` 注册。

**没有 Claude Code 时**（Codex、Claude Desktop、自研客户端）跳过自动注册，改用标准 MCP 配置：

```json
{
  "mcpServers": {
    "eplan": {
      "command": "<仓库>\\mcp-server\\python\\.venv\\Scripts\\python.exe",
      "args": ["<仓库>\\mcp-server\\python\\mcp_server\\server.py"]
    }
  }
}
```

可选环境变量：`EPLAN_MCP_MODE=discovery` 只暴露发现类工具（首次摸环境时更好用，工具列表短、AI 不容易乱调）。

验证依赖装好了：

```powershell
& "<仓库>\mcp-server\python\.venv\Scripts\python.exe" -c "import mcp, zmq; print('deps ok')"
```

---

## 3. 在 EPLAN 里打开远程访问

**文件 → 设置… → 工作站 → 接口 → 远程访问 → 勾选「允许通过 Remote Client 远程访问」**

这是硬前提。没勾时客户端会连超时，而不是给明确错误。

---

## 4. 连通验证

1. 启动 EPLAN（可以先不开工程）
2. 在客户端里让 AI 执行连接 + 状态查询（服务器提供 `connect` 与版本/状态类工具）
3. 期望结果：返回 EPLAN 版本号与 `Bin` 路径，且能列出当前已打开工程

五条判定，全过才算通：

- [ ] 连接返回成功，版本号与第 1 步探测一致
- [ ] 能列出工程列表（哪怕为空）
- [ ] 打开一个**副本**工程后能读到页数与页名
- [ ] 关闭工程不报错

---

## 5. 安装 Skill

把 `skill/` 整个目录放到客户端能识别的 skills 根目录下，目录名建议 `eplan-automate`：

```powershell
Copy-Item "<仓库>\skill" "<skills根>\eplan-automate" -Recurse
```

`skill/scripts/` 里的脚本都按**相对路径**工作，从 skill 目录下执行即可，不要改死绝对路径。

最小冒烟测试（不碰 EPLAN，只验证工具链能编译）：

```powershell
cd "<skills根>\eplan-automate"
python -m pytest scripts\test_eplan_job.py -q
```

---

## 6. 第一次真实作业（建议顺序）

1. 复制一份工程到 `C:\Projects\EPLAN`（**只改副本**）
2. 用 `references/example-schematic.json` 当模板，写自己的 spec
3. 生成 add-in → 编译 → 执行 → 读 `*.status.json` 校验
4. 比对 EPLAN 界面里的页/器件数量与状态文件是否一致

每步的判定标准见 `skill/references/execution.md`；对象级规范见 `skill/references/specification.md`。

---

## 7. EPLAN 2.9 适配提示

上游默认面向 2022+。若本机是 2.9.x，编译或执行阶段大概率会撞到下面几点（本仓库**不含**这些补丁，需要按现场情况处理）：

- **目标框架**：生成项目要显式指向 4.x 目标框架，且 `csproj` 的引用路径写成 8.3 短名形式更稳（含空格/中文的路径会被静默忽略）
- **路径归一化**：传给 EPLAN 的文件路径必须是无空格、无中文、8.3 可解析的形式；建议统一走 `C:\Projects\EPLAN`
- **action 分类名**：部分 action 在不同版本里 Category 命名不同，取不到时做双名回退再报错
- **脚本编译**：2.9 的脚本宿主对 `csc.exe` 参数更挑，编译失败先看 `bin` 目录有没有产物，而不是只看退出码

---

## 8. 故障排查

| 现象 | 先查什么 |
|---|---|
| 连接超时 | 第 3 步的远程访问勾了吗；EPLAN 是否真的在前台运行；防火墙是否拦了本地回环 |
| `connect` 成功但动作全失败 | 工程是不是只读/被别的会话占用；许可是否只有 viewer 级 |
| 编译报"找不到程序集" | API dll 路径是不是取自**另一个**版本的安装目录；混版必炸 |
| 编译成功、执行无声无息 | 看状态文件与 `bin` 产物时间戳；确认 action 名称在本版本存在 |
| 脚本里路径"失效"但文件确实在 | 8.3 短路径/长路径问题，改成 8.3 形式重试 |
| AI 说改了但界面没变 | 见 `docs/WRITE-PERSISTENCE.md`：内存与磁盘是两件事 |

---

## 9. 交付验收清单

- [ ] 探测输出四项已存档（版本 / exe / Bin / csc）
- [ ] `install.py` 或手动注册完成，客户端能看到 `eplan` 服务器
- [ ] 远程访问已勾选
- [ ] 连接 + 列工程 + 开副本 + 读页 + 关工程 五动作全过
- [ ] Skill 冒烟测试通过
- [ ] 一份副本工程上完成"生成 → 编译 → 执行 → 校验"闭环
- [ ] 明确知道本机版本是否需要 2.9 补丁，并记录现状