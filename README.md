<div align="center">

# CodexWingman

**A lightweight Windows GUI for managing multiple AI subagents in Codex via MCP.**

在 Windows 上给不同模型起昵称，直接在 Codex 对话中点名分配任务。每个子代理可以使用自己的接口地址、API Key 和模型。

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![Windows](https://img.shields.io/badge/Windows-10%2F11_x64-0078D6?logo=windows&logoColor=white)
![Version](https://img.shields.io/badge/version-v3.0.0-informational)

**[下载 CodexWingman.exe（Windows 10/11 x64，单文件免安装）](https://github.com/hexdexb/CodexWingman/releases/latest/download/CodexWingman.exe)** · [查看全部版本](https://github.com/hexdexb/CodexWingman/releases)

![CodexWingman 管理界面，使用演示数据](docs/main.png)

[首次打开](docs/empty.png) · [添加子代理](docs/add.png) · [编辑子代理](docs/edit.png)

截图使用演示数据。CodexWingman 是独立的第三方工具，并非 OpenAI 官方产品。

</div>

## 核心功能

- 添加、编辑、删除多个 AI 子代理，每个子代理独立配置接口地址、API Key 和模型名称。
- 自动获取模型列表，并可测试连接后保存。
- 在 Codex 对话中通过中文或英文昵称点名调用子代理。
- 使用 Windows DPAPI 在本地加密保存密钥。
- 自动同步 Codex 配置，同步前自动备份。
- 每个子代理在独立的执行环境中运行，默认只读。
- 中文图形化管理界面，可打包为 Windows 单文件免安装 EXE。

## 使用场景

> 请用「代码助手」只读分析当前项目，概括主要模块和入口文件。

给不同模型分配不同角色，例如让一个子代理负责代码分析、另一个负责文档整理，在同一个 Codex 对话里按昵称点名即可，无需手动切换模型配置。

## 快速开始

1. 准备 Windows 64 位系统和可用的 Codex 桌面版或 Codex CLI。准备支持 Responses API 及流式输出的模型服务。仅提供 `/chat/completions` 的接口无法直接使用。
2. 从 [Releases](https://github.com/hexdexb/CodexWingman/releases/latest) 下载 `CodexWingman.exe`，放在固定目录双击打开。若从源码开始，请先按下方步骤构建。
3. 点击「添加子代理」，填写昵称、接口地址和 API Key。点击「获取模型」选择模型，也可手动输入模型名。
4. 点击「测试并保存」。确认首次同步后，完全退出并重新打开 Codex，再新建对话。
5. 点击卡片上的「复制指令」粘贴到 Codex，或直接点名调用。移动 EXE 后，从新位置打开并点击「重新同步」。

## 子代理配置

每个子代理包含以下配置：

| 配置项 | 说明 |
| --- | --- |
| 昵称 | 在 Codex 对话中点名调用时使用的名称，支持中文或英文 |
| 接口地址 | 支持 Responses API 的模型服务地址，远程接口需使用 HTTPS |
| API Key | 该子代理专用的密钥，本地使用 Windows DPAPI 加密保存 |
| 模型名称 | 可通过「获取模型」自动拉取列表选择，也可手动输入 |

## 在 Codex 中调用

配置同步并重启 Codex 后，在新对话中直接点名即可，例如：

```text
请用「代码助手」只读分析当前项目，概括主要模块和入口文件。
```

任务需要提供项目绝对路径及完整说明。子代理默认只读；需要修改项目时，可显式使用 `workspace-write`。

## 工作原理

```mermaid
flowchart TD
    A["用户"] --> B["Codex"]
    B --> C["CodexWingman MCP Server"]
    C --> D["根据昵称选择子代理"]
    D --> E["独立 Codex Worker"]
    E --> F["指定的第三方模型 API"]
    F --> G["返回执行结果"]
```

- `wingman/gui.py` 是桌面入口。界面组件和绘图位于 `dialogs.py`、`widgets.py` 和 `art.py`。
- `api.py` 获取模型列表并测试连接。连接测试会向选定服务发送一个简短请求，可能产生费用。
- `store.py` 管理子代理和同步。首次确认后，程序会备份并更新 Codex 的 `config.toml` 和 `AGENTS.md`。备份在 Codex 配置目录的 `codexwingman-backups` 下。
- `protection.py` 使用当前 Windows 用户的 DPAPI 加密本地密钥。
- `mcp_server.py` 通过标准输入输出提供 `codexwingman_agent` 工具，按昵称启动独立的 `codex exec` 进程。

## 从源码运行与打包

本版使用 Windows 10 x64、Python 3.13.2（含 Tk）、Pillow 13.0.0 和 PyInstaller 6.22.3 构建。使用带界面的 Windows 用户会话执行下列命令。

**一键打包**　双击根目录的 `build.cmd`。脚本在项目内创建 `.venv`，安装依赖并生成 `dist\CodexWingman.exe`。首次安装依赖需要联网。构建前请关闭正在使用同一输出路径的程序。

**手动运行**　在项目根目录打开 PowerShell，执行以下命令。若未安装 `py` 启动器，可用本机 Python 3.13 的完整路径替换第一行的 `py -3.13`。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe .\wingman\gui.py
```

**手动打包**　可在上述环境中单独执行构建命令。

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm .\wingman\CodexWingman.spec
```

## 密钥安全与隐私

- API Key 使用当前 Windows 用户的 DPAPI 在本地加密保存，请勿上传数据目录、个人配置或备份。
- 调用时任务和相关项目内容会发给所选模型服务。请只接入可信服务。
- 远程接口需使用 HTTPS，本机回环地址可用 HTTP 调试。

| 环境变量 | 用途 | 默认值 |
| --- | --- | --- |
| `CODEXWINGMAN_HOME` | 本地子代理数据 | `%USERPROFILE%\.codexwingman` |
| `CODEX_HOME` | Codex 配置目录 | `%USERPROFILE%\.codex` |
| `CODEXWINGMAN_CODEX_BIN` | 指定 Codex 可执行文件 | 自动查找 `codex.exe` |

## 测试

在完成构建的 Windows 环境中执行下列命令。测试使用临时配置目录、本地模拟服务和临时测试密钥。集成测试调用本机 Codex CLI，界面测试会短暂打开测试窗口，将截图保存到被 Git 忽略的 `screens/` 目录。

```powershell
.\.venv\Scripts\python.exe -X utf8 .\tests\release_check.py
```

可单独运行 `tests/verify.py` 检查 API、配置回滚、密钥保护及 MCP 调用，或运行 `tests/ui_check.py` 检查界面和缩放。

## 常见问题

**为什么模型服务无法使用？**
CodexWingman 需要支持 Responses API 及流式输出的模型服务，仅提供 `/chat/completions` 的接口无法直接使用。

**配置后 Codex 里找不到子代理怎么办？**
确认首次同步后，完全退出并重新打开 Codex，再新建对话。

**移动了 EXE 位置怎么办？**
从新位置打开程序，点击「重新同步」即可。

**连接测试会产生费用吗？**
连接测试会向选定服务发送一个简短请求，可能产生少量费用。

## 贡献

欢迎通过 Issues 报告问题或提出建议。提交代码前请先运行测试，并确保不包含任何真实 API Key、个人配置或本地数据。

## 许可证

[MIT](LICENSE) © 2026 CodexWingman contributors
