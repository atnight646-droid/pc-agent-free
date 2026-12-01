"""The on-screen bot: floating always-on-top window + tray icon + chat panel."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any, Callable

from .config import save_config

BOT_SIZE = 92
BOT_BG = "#0f172a"


class BotUI:
    """Owns the tkinter root, the floating bot and the chat window."""

    def __init__(self, cfg: dict[str, Any], memory: Any, on_quit: Callable[[], None] | None = None) -> None:
        self.cfg = cfg
        self.memory = memory
        self.on_quit = on_quit
        self.agent = None
        self.events: "queue.Queue[tuple]" = queue.Queue()
        self.busy = False
        self._drag = {"x": 0, "y": 0, "moved": False}
        self.icon = None

        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("PC Agent")
        self._build_bot()
        self._build_chat()
        self.root.after(120, self._pump)

        if cfg.get("tray", True):
            threading.Thread(target=self._run_tray, daemon=True).start()

    # ---------------------------------------------------------------- bot
    def _build_bot(self) -> None:
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        pos = self.cfg.get("bot_pos") or f"+{sw - 150}+{sh - 260}"
        self.bot = tk.Toplevel(self.root)
        self.bot.overrideredirect(True)
        self.bot.attributes("-topmost", True)
        self.bot.configure(bg=BOT_BG)
        self.bot.geometry(f"{BOT_SIZE}x{BOT_SIZE}{pos}")

        canvas = tk.Canvas(self.bot, width=BOT_SIZE, height=BOT_SIZE, bg=BOT_BG, highlightthickness=0)
        canvas.pack()
        canvas.create_oval(6, 6, BOT_SIZE - 6, BOT_SIZE - 6, fill="#1d4ed8", outline="#60a5fa", width=2)
        canvas.create_oval(28, 28, 40, 40, fill="white", outline="")
        canvas.create_oval(52, 28, 64, 40, fill="white", outline="")
        canvas.create_arc(28, 40, 64, 66, start=200, extent=140, style="arc", outline="white", width=3)
        self._bot_canvas = canvas

        for widget in (self.bot, canvas):
            widget.bind("<ButtonPress-1>", self._drag_start)
            widget.bind("<B1-Motion>", self._drag_move)
            widget.bind("<ButtonRelease-1>", self._drag_end)
            widget.bind("<Button-3>", lambda _e: self._bot_menu())

        self.bot_tip = tk.Label(
            self.bot,
            text="PC Agent",
            bg=BOT_BG,
            fg="#93c5fd",
            font=("Segoe UI", 7),
        )
        self.bot_tip.place(relx=0.5, rely=0.93, anchor="s")

    def _drag_start(self, event) -> None:
        self._drag = {"x": event.x_root - self.bot.winfo_x(), "y": event.y_root - self.bot.winfo_y(), "moved": False}

    def _drag_move(self, event) -> None:
        nx, ny = event.x_root - self._drag["x"], event.y_root - self._drag["y"]
        self.bot.geometry(f"+{nx}+{ny}")
        self._drag["moved"] = True

    def _drag_end(self, event) -> None:
        if self._drag["moved"]:
            self.cfg["bot_pos"] = f"+{self.bot.winfo_x()}+{self.bot.winfo_y()}"
            try:
                save_config(self.cfg)
            except OSError:
                pass
        else:
            self.toggle_chat()

    def _bot_menu(self) -> None:
        menu = tk.Menu(self.bot, tearoff=0)
        menu.add_command(label="Chat kholo", command=self.show_chat)
        menu.add_command(label="Bot lukao", command=self.bot.withdraw)
        menu.add_command(label="Settings", command=self.open_settings)
        menu.add_separator()
        menu.add_command(label="Bondho koro", command=self.quit)
        menu.tk_popup(self.bot.winfo_pointerx(), self.bot.winfo_pointery())

    # --------------------------------------------------------------- chat
    def _build_chat(self) -> None:
        self.chat = tk.Toplevel(self.root)
        self.chat.title("PC Agent")
        self.chat.geometry("480x640")
        self.chat.attributes("-topmost", True)
        self.chat.protocol("WM_DELETE_WINDOW", self.chat.withdraw)
        self.chat.configure(bg="#0b1220")

        header = tk.Frame(self.chat, bg="#0b1220")
        header.pack(fill="x", padx=10, pady=(10, 4))
        tk.Label(
            header, text="PC Agent", bg="#0b1220", fg="#e2e8f0", font=("Segoe UI", 12, "bold")
        ).pack(side="left")
        tk.Button(
            header, text="Settings", command=self.open_settings, bg="#1e293b", fg="#e2e8f0",
            relief="flat", padx=8, pady=2, cursor="hand2",
        ).pack(side="right")

        body = tk.Frame(self.chat, bg="#0b1220")
        body.pack(fill="both", expand=True, padx=10)
        self.transcript = tk.Text(
            body, wrap="word", bg="#111a2e", fg="#e2e8f0", insertbackground="#e2e8f0",
            relief="flat", padx=10, pady=8, font=("Segoe UI", 10),
        )
        scroll = tk.Scrollbar(body, command=self.transcript.yview)
        self.transcript.configure(yscrollcommand=scroll.set, state="disabled")
        self.transcript.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.transcript.tag_configure("user", foreground="#60a5fa", spacing1=6, spacing3=2)
        self.transcript.tag_configure("bot", foreground="#e2e8f0", spacing1=6, spacing3=6)
        self.transcript.tag_configure("status", foreground="#94a3b8", font=("Segoe UI", 8, "italic"))

        self.status = tk.Label(self.chat, text="ready", bg="#0b1220", fg="#64748b", anchor="w",
                               font=("Segoe UI", 8))
        self.status.pack(fill="x", padx=12)

        entry_row = tk.Frame(self.chat, bg="#0b1220")
        entry_row.pack(fill="x", padx=10, pady=10)
        self.entry = tk.Entry(entry_row, bg="#1e293b", fg="#e2e8f0", insertbackground="#e2e8f0",
                              relief="flat", font=("Segoe UI", 10))
        self.entry.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 8))
        self.entry.bind("<Return>", lambda _e: self.send())
        self.send_btn = tk.Button(entry_row, text="Send", command=self.send, bg="#2563eb",
                                  fg="white", relief="flat", padx=16, pady=6, cursor="hand2")
        self.send_btn.pack(side="right")

        self.chat.withdraw()
        self._append("bot", "Namaskar! Ami tomar PC Agent. File organise, junk clean, app remove, "
                            "Chrome + YouTube, code likhe GitHub e dewa - shob korte pari. Ki kori?")

    # ------------------------------------------------------------- helpers
    def _append(self, tag: str, text: str) -> None:
        self.transcript.configure(state="normal")
        prefix = {"user": "Tumi: ", "bot": "Bot: ", "status": ""}.get(tag, "")
        self.transcript.insert("end", prefix + text + "\n", tag)
        self.transcript.configure(state="disabled")
        self.transcript.see("end")

    def toggle_chat(self) -> None:
        if self.chat.winfo_viewable():
            self.chat.withdraw()
        else:
            self.show_chat()

    def show_chat(self) -> None:
        self.chat.deiconify()
        self.chat.lift()
        self.entry.focus_set()

    def set_agent(self, agent: Any) -> None:
        self.agent = agent

    # ---------------------------------------------------------------- send
    def send(self) -> None:
        text = self.entry.get().strip()
        if not text or self.busy or self.agent is None:
            return
        self.entry.delete(0, "end")
        self._append("user", text)
        self.busy = True
        self.send_btn.configure(state="disabled")
        self.status.configure(text="bhabchi...")

        def worker() -> None:
            try:
                reply = self.agent.ask(text)
            except Exception as exc:  # noqa: BLE001
                reply = f"[error] {exc}"
            finally:
                self.events.put(("busy", False))
            self.events.put(("bot", reply))

        threading.Thread(target=worker, daemon=True).start()

    # ----------------------------------------------------------- event loop
    def _pump(self) -> None:
        try:
            while True:
                ev = self.events.get_nowait()
                kind = ev[0]
                if kind == "bot":
                    self._append("bot", ev[1])
                elif kind == "status":
                    self.status.configure(text=ev[1])
                elif kind == "busy":
                    self.busy = bool(ev[1])
                    self.send_btn.configure(state="normal" if not ev[1] else "disabled")
                    if not ev[1]:
                        self.status.configure(text="ready")
                elif kind == "confirm":
                    _, prompt, done, box = ev
                    box["ok"] = messagebox.askyesno("PC Agent - confirm", prompt, parent=self.root)
                    done.set()
                elif kind == "show_chat":
                    self.show_chat()
                elif kind == "toggle_bot":
                    if self.bot.winfo_viewable():
                        self.bot.withdraw()
                    else:
                        self.bot.deiconify()
                elif kind == "settings":
                    self.open_settings()
                elif kind == "quit":
                    self.quit()
        except queue.Empty:
            pass
        self.root.after(120, self._pump)

    # ------------------------------------------------------------- confirm
    def ask_confirm(self, prompt: str) -> bool:
        done = threading.Event()
        box: dict[str, bool] = {"ok": False}
        self.events.put(("confirm", prompt, done, box))
        done.wait(timeout=300)
        return box.get("ok", False)

    # -------------------------------------------------------------- tray
    def _run_tray(self) -> None:
        try:
            import pystray
            from PIL import Image, ImageDraw
        except ImportError:
            return
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((2, 2, 62, 62), fill=(29, 78, 216, 255))
        d.ellipse((18, 20, 30, 32), fill="white")
        d.ellipse((36, 20, 48, 32), fill="white")
        d.arc((18, 30, 48, 52), start=20, end=160, fill="white", width=4)
        menu = pystray.Menu(
            pystray.MenuItem("Chat kholo", lambda: self.events.put(("show_chat",)), default=True),
            pystray.MenuItem("Bot dekhao / lukao", lambda: self.events.put(("toggle_bot",))),
            pystray.MenuItem("Settings", lambda: self.events.put(("settings",))),
            pystray.MenuItem("Bondho koro", lambda: self.events.put(("quit",))),
        )
        self.icon = pystray.Icon("pc-agent", img, "PC Agent", menu)
        try:
            self.icon.run()
        except Exception:  # noqa: BLE001
            pass

    # ---------------------------------------------------------- settings
    def open_settings(self) -> None:
        win = tk.Toplevel(self.chat)
        win.title("PC Agent - Settings")
        win.geometry("560x460")
        win.attributes("-topmost", True)
        win.configure(bg="#0b1220")

        fields = [
            ("gemini_api_key", "Gemini API key (free: aistudio.google.com/apikey)", True),
            ("gemini_model", "Gemini model", False),
            ("github_token", "GitHub token (scope: repo)", True),
            ("github_owner", "GitHub username (optional)", False),
            ("google_drive_credentials", "Drive credentials.json path (optional)", False),
            ("workspace_dir", "Workspace folder for generated code", False),
        ]
        entries: dict[str, tk.Entry] = {}
        for row, (key, label, secret) in enumerate(fields):
            tk.Label(win, text=label, bg="#0b1220", fg="#cbd5e1", anchor="w",
                     font=("Segoe UI", 9)).grid(row=row * 2, column=0, sticky="w", padx=14, pady=(10, 0))
            ent = tk.Entry(win, bg="#1e293b", fg="#e2e8f0", insertbackground="#e2e8f0", relief="flat",
                           show="*" if secret else "")
            ent.insert(0, str(self.cfg.get(key, "")))
            ent.grid(row=row * 2 + 1, column=0, sticky="ew", padx=14, ipady=5)
            entries[key] = ent
        win.columnconfigure(0, weight=1)

        def save() -> None:
            for key, ent in entries.items():
                self.cfg[key] = ent.get().strip()
            save_config(self.cfg)
            if self.agent is not None:
                from .llm import Gemini

                self.agent.gemini = Gemini(self.cfg["gemini_api_key"], self.cfg.get("gemini_model") or "gemini-2.5-flash")
            messagebox.showinfo("PC Agent", "Save hoye geche.", parent=win)
            win.destroy()

        def test_key() -> None:
            from .llm import Gemini

            try:
                reply = Gemini(entries["gemini_api_key"].get().strip(),
                               entries["gemini_model"].get().strip() or "gemini-2.5-flash").ping()
                messagebox.showinfo("PC Agent", f"Key kaj korche. Reply: {reply[:80]}", parent=win)
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("PC Agent", f"Key test fail:\n{exc}", parent=win)

        btns = tk.Frame(win, bg="#0b1220")
        btns.grid(row=len(fields) * 2, column=0, sticky="ew", padx=14, pady=16)
        tk.Button(btns, text="Save", command=save, bg="#2563eb", fg="white", relief="flat",
                  padx=16, pady=6, cursor="hand2").pack(side="right")
        tk.Button(btns, text="Test key", command=test_key, bg="#1e293b", fg="#e2e8f0", relief="flat",
                  padx=12, pady=6, cursor="hand2").pack(side="right", padx=8)
        tk.Label(win, text="Key shudhu tomar PC te thake, kono server e jay na.", bg="#0b1220",
                 fg="#64748b", font=("Segoe UI", 8)).grid(row=len(fields) * 2 + 1, column=0,
                                                          sticky="w", padx=14, pady=(0, 10))

    # ---------------------------------------------------------------- quit
    def quit(self) -> None:
        try:
            if self.icon is not None:
                self.icon.stop()
        except Exception:  # noqa: BLE001
            pass
        try:
            if self.on_quit:
                self.on_quit()
        except Exception:  # noqa: BLE001
            pass
        self.root.quit()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()
