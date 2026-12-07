"""AI 出题弹窗：调用 app.ai 生成练习文本，可预览后直接开始练习。"""
from __future__ import annotations

import threading
import tkinter as tk

from . import ai
from . import content as C
from . import theme as T
from . import widgets as W


class AIDialog(tk.Toplevel):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.service = ai.AIService(app.settings)
        self.result = ""
        self._busy = False
        self._alive = True
        self.title("AI 出题")
        self.configure(bg=T.BG)
        self.resizable(False, False)
        self.geometry(f"{T.px(720)}x{T.px(620)}")
        self.transient(master.winfo_toplevel())
        try:
            self.grab_set()
        except tk.TclError:
            pass
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        self._build()
        self._center(master)
        self._refresh_status()

    def _center(self, master) -> None:
        self.update_idletasks()
        top = master.winfo_toplevel()
        x = top.winfo_rootx() + (top.winfo_width() - self.winfo_width()) // 2
        y = top.winfo_rooty() + (top.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    # ------------------------------------------------------------ 界面
    def _build(self) -> None:
        tk.Frame(self, bg=T.ORANGE, height=T.px(3)).pack(fill="x")
        head = tk.Frame(self, bg=T.BG)
        head.pack(fill="x", padx=T.px(24), pady=(T.px(14), T.px(2)))
        W.label(head, "AI 出题", size=16, bold=True, color=T.TEXT, bg=T.BG).pack(side="left")
        W.Button(head, "关闭", command=self.close, kind="ghost", size="sm",
                 bg=T.BG).pack(side="right")
        W.Button(head, "AI 设置", command=self._open_settings, kind="link", size="sm",
                 bg=T.BG).pack(side="right", padx=(0, T.px(8)))
        self.status = W.label(self, "", size=8, color=T.MUTED, bg=T.BG)
        self.status.pack(anchor="w", padx=T.px(24))

        form = tk.Frame(self, bg=T.BG)
        form.pack(fill="x", padx=T.px(24), pady=(T.px(10), T.px(4)))
        self.kind = W.Segmented(form, list(ai.KINDS), value="cn_article",
                                command=lambda v: None, bg=T.BG, height=32, size=9)
        self.kind.pack(side="left")
        self.length = W.Segmented(form, list(ai.LENGTHS), value="medium",
                                  command=lambda v: None, bg=T.BG, height=32, size=9)
        self.length.pack(side="left", padx=(T.px(10), 0))

        topic_row = tk.Frame(self, bg=T.BG)
        topic_row.pack(fill="x", padx=T.px(24), pady=(T.px(10), T.px(6)))
        W.label(topic_row, "主题", size=9, color=T.MUTED, bg=T.BG).pack(side="left")
        self.topic_var = tk.StringVar()
        self.topic = tk.Entry(topic_row, textvariable=self.topic_var, bg=T.PANEL, fg=T.TEXT,
                              insertbackground=T.ORANGE, relief="flat", bd=0,
                              font=T.font(10), highlightthickness=1,
                              highlightbackground=T.BORDER, highlightcolor=T.ORANGE)
        self.topic.pack(side="left", fill="x", expand=True, padx=(T.px(8), T.px(8)),
                        ipady=T.px(5))
        self.topic.bind("<Return>", lambda e: self.generate())
        self.btn_generate = W.Button(topic_row, "生成", command=self.generate,
                                     kind="primary", size="sm", icon="✦", bg=T.BG)
        self.btn_generate.pack(side="right")

        foot = tk.Frame(self, bg=T.BG)
        foot.pack(side="bottom", fill="x", padx=T.px(24), pady=(0, T.px(16)))
        self.hint = W.label(foot, "", size=8, color=T.DIM, bg=T.BG)
        self.hint.pack(side="left")
        W.Button(foot, "关闭", command=self.close, kind="ghost", size="md",
                 bg=T.BG).pack(side="right", padx=(T.px(8), 0))
        self.btn_start = W.Button(foot, "开始练习", command=self._start,
                                  kind="primary", size="md", icon="▶", bg=T.BG)
        self.btn_start.pack(side="right")
        self.btn_start.set_enabled(False)

        wrap = tk.Frame(self, bg=T.BORDER)
        wrap.pack(fill="both", expand=True, padx=T.px(24), pady=T.px(8))
        self.preview = tk.Text(wrap, bg=T.PANEL, fg=T.TEXT, font=T.font(11), wrap="word",
                               relief="flat", bd=0, padx=T.px(14), pady=T.px(12),
                               insertbackground=T.PANEL, selectbackground=T.mix(T.PANEL, T.ORANGE, 0.3))
        self.preview.pack(fill="both", expand=True, padx=1, pady=1)
        self.preview.insert("1.0", "填一个主题（可留空），点「生成」让 AI 写一段练习文本。\n"
                                   "生成结果会显示在这里，满意后点「开始练习」。")
        self.preview.configure(state="disabled")

    def _refresh_status(self) -> None:
        if self.service.configured():
            self.status.configure(text=f"已配置 · {self.service.status_text()}",
                                  fg=T.GREEN)
        else:
            self.status.configure(text=self.service.status_text(), fg=T.GOLD)

    def _open_settings(self) -> None:
        self.close()
        self.app.show("settings")

    # ------------------------------------------------------------ 生成
    def generate(self) -> None:
        if self._busy:
            return
        if not self.service.configured():
            self._refresh_status()
            self.hint.configure(text="先到「设置 → AI 出题」填写 API Key", fg=T.GOLD)
            self.app.show("settings")
            self.close()
            return
        kind = getattr(self.kind, "value", "cn_article")
        length = getattr(self.length, "value", "medium")
        topic = self.topic_var.get().strip()
        self._busy = True
        self.btn_generate.set_enabled(False)
        self.btn_generate.configure_text("生成中…")
        self.hint.configure(text="正在请求模型，通常 3~15 秒…", fg=T.MUTED)
        self._set_preview("")

        def worker() -> None:
            try:
                text = self.service.generate(kind, topic, length)
                error = None
            except Exception as exc:  # noqa: BLE001 - 显示给用户的错误
                text, error = "", str(exc)
            if not self._alive:
                return
            try:
                self.after(0, lambda: self._done(text, error))
            except tk.TclError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _done(self, text: str, error: str | None) -> None:
        if not self.winfo_exists():
            return
        self._busy = False
        self.btn_generate.set_enabled(True)
        self.btn_generate.configure_text("生成")
        if error or not text:
            self.hint.configure(text=error or "没有生成内容", fg=T.RED)
            self._set_preview("")
            self.btn_start.set_enabled(False)
            return
        self.result = text
        self._set_preview(text)
        self.btn_start.set_enabled(True)
        self.hint.configure(text=f"生成好了，共 {len(text)} 字，满意就点「开始练习」", fg=T.GREEN)

    def _set_preview(self, text: str) -> None:
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", text)
        self.preview.configure(state="disabled")

    # ------------------------------------------------------------ 用这篇
    def _start(self) -> None:
        if not self.result:
            return
        title = self.topic_var.get().strip() or "AI 练习"
        plan = C.build_custom(self.result, f"AI · {title}")
        if not plan:
            self.hint.configure(text="这段文字不能用于练习，换一次生成试试", fg=T.RED)
            return
        self.close()
        self.app.start_practice(plan=plan)

    def close(self) -> None:
        self._alive = False
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()
