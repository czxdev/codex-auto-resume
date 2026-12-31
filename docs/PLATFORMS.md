# 安装与常见问题

在 [Releases](https://github.com/xiaodianshiuwu/codex-account-relay/releases) 下载 Codex Auto Resume。初次运行前，先确认 Codex 已登录，能正常打开目标会话。

## 如何启动？

- **Windows x64**　完整解压后双击 `CodexAutoResume.exe`。窗口空白时请检查 [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)。
- **macOS 14+，Apple Silicon**　将 `Codex Auto Resume.app` 移至“应用程序”。当前构建未经 Apple 公证，请确认下载来源。
- **Linux x64**
  - 请先安装以下系统依赖：GTK 3、WebKitGTK 4.1 和 xdg-utils。

    | 发行版 | 命令 |
    | --- | --- |
    | Debian / Ubuntu | `sudo apt install -y libwebkit2gtk-4.1-0 xdg-utils` |
    | Fedora | `sudo dnf install -y gtk3 webkit2gtk4.1 xdg-utils` |
    | Arch Linux | `sudo pacman -S --needed gtk3 webkit2gtk-4.1 xdg-utils` |

  - 再安装独立的 Codex CLI。解压安装包，在该目录打开终端并运行：

    | 使用场景 | 安装命令 |
    | --- | --- |
    | 常规安装 | `sh install.sh` |
    | 同时配置 ChatGPT 本机会话续跑 | `sh install.sh --chatgpt-share` |

    安装包已包含 Python。安装后运行 `~/.local/bin/codex-auto-resume-gui`。已在 Ubuntu 24.04 验证；二进制按 Ubuntu 24.04 的 glibc 构建，较旧发行版可能无法运行。

  - 要让 ChatGPT 和自动续跑看到同一批本机会话，请先完全退出 ChatGPT，运行 `sh install.sh --chatgpt-share` 后，从应用菜单选择 **ChatGPT (Shared Codex)** 打开 ChatGPT。这个入口会先启动独立的 Codex app-server，再让 ChatGPT 复用它。

## Linux 上看不到本机会话？

确认使用了 **ChatGPT (Shared Codex)**。安装程序会添加 `chatgpt-share.desktop`，通过 `~/.local/bin/chatgpt-share` 提前启动 Codex app-server 并让 ChatGPT 复用它。若菜单里暂时找不到该入口，可直接运行启动器。若 ChatGPT 的启动命令不同，请将启动器中的 `CHATGPT_BIN` 设为实际路径。

## 如何继续远程任务？

在 Codex 中连接 SSH 主机，打开目标会话。确认电脑可以直接登录该主机，然后在 **自动续跑** 的主机列表选择它并刷新。请保持网络和远程连接可用。

## 额度恢复后任务还在等待？

检查当前剩余额度是否达到恢复阈值。使用队列时，请确认已启动队列，并查看排在前面的任务。若原会话需要审批，回到 Codex 完成确认。更改监控设置后，停止并重新开始监控即可应用新设置。
