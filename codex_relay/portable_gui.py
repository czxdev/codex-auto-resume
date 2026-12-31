"""Lightweight desktop fallback for source installations."""
import sys
from tkinter import Tk, messagebox, ttk

from .i18n import Translator
from .windows_bridge import dispatch


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "guard":
        from .cli import main as cli_main
        return cli_main()
    if "--self-test" in sys.argv:
        dispatch({"op": "guard-status"})
        return 0

    root = Tk()
    root.title("Codex Auto Resume")
    root.geometry("900x600")
    tr = Translator()
    t = tr.t
    tabs = ttk.Notebook(root)
    tabs.pack(fill="both", expand=True)
    home, resume, sessions = [ttk.Frame(tabs, padding=16) for _ in range(3)]
    for page, title in zip((home, resume, sessions), ("概览", "自动续跑", "会话")):
        tabs.add(page, text=t(title))
    ttk.Label(home, text=t("额度不足时暂停任务，额度恢复后继续。")).pack(pady=20)
    ttk.Button(home, text=t("选择会话"), command=lambda: tabs.select(resume)).pack()
    rows = ttk.Treeview(resume, columns=("host", "status"))
    rows.heading("#0", text=t("会话"))
    rows.heading("host", text=t("主机"))
    rows.heading("status", text=t("状态"))
    rows.pack(fill="both", expand=True)
    history = ttk.Treeview(sessions, columns=("cwd",))
    history.heading("#0", text=t("会话"))
    history.heading("cwd", text=t("工作目录"))
    history.pack(fill="both", expand=True)
    actions = {}

    def refresh(*_):
        if tabs.select() == str(sessions):
            history.delete(*history.get_children())
            for item in dispatch({"op": "sessions"})["threads"]:
                history.insert("", "end", text=item["title"], values=(item["cwd"],))
        elif tabs.select() == str(resume):
            data = dispatch({"op": "guard", "lang": tr.language})
            rows.delete(*rows.get_children())
            actions.clear()
            active = {(m["hostId"], m["threadId"]): m for m in data["monitors"] if m["monitoring"]}
            names = {(s["hostId"], s["id"]): s["name"] for s in data["threads"]}
            for host, thread in dict.fromkeys([*active, *names]):
                monitor = active.get((host, thread))
                status = (monitor.get("reason") or t("监控中")) if monitor else ""
                row = rows.insert("", "end", text=names.get((host, thread), thread), values=(host, status))
                actions[row] = (host, thread, bool(monitor))

    def change(stop):
        if rows.focus() not in actions:
            return
        host, thread, running = actions[rows.focus()]
        if running != stop:
            return
        args = dict(host=host, thread=thread, lang=tr.language)
        manual = None if stop else dispatch(dict(args, op="guard-check")).get("interruptedIdentity")
        label = t("停止监控") if stop else t("开始监控")
        prompt = t("是否在额度充足时自动继续这项已中断的任务？") if manual else label
        if messagebox.askyesno(label, f"{prompt}\n{host} · {thread}"):
            dispatch(dict(args, op="guard-stop" if stop else "guard-start", confirmed=True, interruptedIdentity=manual))
            refresh()

    root.report_callback_exception = lambda kind, error, trace: messagebox.showerror(t("操作失败"), str(error))
    tabs.bind("<<NotebookTabChanged>>", refresh)
    ttk.Button(resume, text=t("开始监控"), command=lambda: change(False)).pack(side="left")
    ttk.Button(resume, text=t("停止监控"), command=lambda: change(True)).pack(side="left")
    ttk.Button(resume, text=t("刷新"), command=refresh).pack(side="right")
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
