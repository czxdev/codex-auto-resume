# Codex Auto Resume

**Squeeze every token out of your subscription.**

睡前交给 Codex 的任务，凌晨碰到了额度上限。等你醒来，额度早就恢复了，任务却还停在原地。

**Codex Auto Resume** 帮你盯着剩余额度。快用完时暂停，恢复后回到原会话继续。你可以放心离开电脑，把下一段可用时间留给真正想完成的工作。

[下载桌面版](https://github.com/xiaodianshiuwu/codex-account-relay/releases) · [第一次使用](#第一次使用) · [安排多个任务](#安排多个任务) · [English](#english)

## 下载与安装

先安装并登录 [Codex](https://developers.openai.com/codex/cli/)。在 [Releases](https://github.com/xiaodianshiuwu/codex-account-relay/releases) 中选择文件名以 **CodexAutoResume** 开头的压缩包，完整解压。

| 系统 | 选择版本 | 如何打开 |
| --- | --- | --- |
| Windows | Windows-x64 | 双击 `CodexAutoResume.exe`，保留同目录的 `runtime` 文件夹 |
| macOS 14 及以上 | macOS-arm64 | 将 `Codex Auto Resume.app` 拖入“应用程序” |
| Linux | Linux-x64 | 按下方步骤安装，然后运行 `~/.local/bin/codex-auto-resume-gui` |

### Linux 首次设置

请先安装以下系统依赖：GTK 3、WebKitGTK 4.1 和 xdg-utils。

- Debian / Ubuntu：`sudo apt install -y libwebkit2gtk-4.1-0 xdg-utils`
- Fedora：`sudo dnf install -y gtk3 webkit2gtk4.1 xdg-utils`
- Arch Linux：`sudo pacman -S --needed gtk3 webkit2gtk-4.1 xdg-utils`

解压安装包，在该目录打开终端并运行：

| 使用场景 | 安装命令 |
| --- | --- |
| 常规安装 | `sh install.sh` |
| 同时配置 ChatGPT 本机会话续跑 | `sh install.sh --chatgpt-share` |

安装包已包含 Python。已在 Ubuntu 24.04 验证；二进制按 Ubuntu 24.04 的 glibc 构建，较旧发行版可能无法运行。

要让 ChatGPT 和自动续跑看到同一批本机会话，请先完全退出 ChatGPT，运行 `sh install.sh --chatgpt-share` 后，从应用菜单选择 **ChatGPT (Shared Codex)** 打开 ChatGPT。这个入口会先启动独立的 Codex app-server，再让 ChatGPT 复用它。

## 第一次使用

1. **打开任务。** 在 Codex 中打开要继续的会话。第一次可以选一个正在运行、你熟悉的任务。
2. **选择会话。** 打开 Codex Auto Resume，进入左侧第二项 **自动续跑**。选择本机或已连接的 SSH 主机，按标题或工作目录找到目标。
3. **开始监控。** 点击会话旁的 **开始监控**。确认主机和会话后，查看页面中的监控状态。

默认每 30 秒检查一次。短时额度剩下 5% 时，应用会尝试暂停任务。可用额度恢复到 10% 后，应用会尝试继续。你可以在开始监控前修改这两个数值并保存。周额度只作参考。

**已经手动暂停了任务？** 在 Windows 或 Linux 上，选中已中断的会话，点击 **开始监控**。看到继续任务的提示时，确认要恢复的是这项工作。

## 安排多个任务

Windows 和 Linux 提供两种续跑模式。请在开始监控前选择。

- **并行**适合互不依赖的任务。额度恢复后，每个会话各自继续。
- **队列**适合有先后顺序的工作。例如先修复失败的测试，再更新文档。选择 **队列**，为每个会话开启监控，拖动列表排序，然后点击 **启动队列**。第一项结束后才轮到下一项。已经在运行的任务会继续执行。

启动后仍可调整后面任务的顺序。要切换模式，请先停止监控并清空队列。

## 离开电脑前

- 保持电脑唤醒、网络连接和 Codex 桌面应用运行。关闭 Codex Auto Resume 的窗口后，监控仍在后台继续。
- 想亲自接手时，点击 **停止监控**。正在运行的任务会继续执行。
- 如果出现 **需要处理**，回到原会话查看是否有待确认的操作。审批仍由你决定。
- 想回顾用量时，打开 **会话**，搜索任务标题，查看输入、输出和缓存命中率。

[安装与常见问题](https://github.com/xiaodianshiuwu/codex-account-relay/blob/main/docs/PLATFORMS.md) · [安全反馈](https://github.com/xiaodianshiuwu/codex-account-relay/security) · [MIT 许可](LICENSE)

## English

**Let Codex pick up where it paused.** Choose a task, set how much quota to keep in reserve, and leave your computer awake. Codex Auto Resume pauses work when quota runs low and resumes it in the same session when quota recovers.

1. [Download a CodexAutoResume release](https://github.com/xiaodianshiuwu/codex-account-relay/releases) for Windows x64, Apple Silicon, or Linux x64. Extract the entire archive.
2. On Linux x64, install GTK 3, WebKitGTK 4.1 and xdg-utils using the command for your distribution:

   | Distribution | Command |
   | --- | --- |
   | Debian / Ubuntu | `sudo apt install libwebkit2gtk-4.1-0 xdg-utils` |
   | Fedora | `sudo dnf install gtk3 webkit2gtk4.1 xdg-utils` |
   | Arch Linux | `sudo pacman -S --needed gtk3 webkit2gtk-4.1 xdg-utils` |

   Extract the ZIP archive, open a terminal in the extracted folder, then run one of these commands:

   | Use case | Command |
   | --- | --- |
   | Routine install | `sh install.sh` |
   | Also set up ChatGPT local sessions | `sh install.sh --chatgpt-share` |

   Launch the app with `~/.local/bin/codex-auto-resume-gui`. The package includes Python. Verified on Ubuntu 24.04; built against Ubuntu 24.04 glibc, so older distributions may not run it.

   To use ChatGPT with local sessions, quit ChatGPT completely, then run `sh install.sh --chatgpt-share` in the extracted folder. After installing, reopen ChatGPT from the application menu by choosing **ChatGPT (Shared Codex)** — do not launch ChatGPT directly. The `chatgpt-share` launcher starts a standalone Codex app-server first, then connects ChatGPT to the same service so ChatGPT and Codex Auto Resume see the same local sessions. Open the target session in ChatGPT, then select it in **Auto Resume**.
3. Open the task in Codex. In **Auto Resume**, select the local or SSH host, find the session, and click **Start monitoring**.

The default thresholds pause work at 5% remaining and resume it at 10%. On Windows and Linux, choose **Parallel** for independent tasks or **Queue** to drag sessions into order and start the queue. Keep Codex open. Use **Stop monitoring** to take over at any time.
