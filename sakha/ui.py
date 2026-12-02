"""The on-screen bot: floating always-on-top window + tray icon + chat panel.

Everything visual comes from the config, so everyone can make it their own::

    "bot_name": "Nova",
    "ui_language": "bn",
    "theme": {"accent": "#7c3aed", "emoji": "🦉"}
"""
from __future__ import annotations

import os
import queue
import random
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk
from typing import Any, Callable

from .config import app_dir, save_config
from .i18n import THEME_PRESETS, examples, make_t

BOT_SIZE = 92

DEFAULT_THEME: dict[str, str] = {
    "bg": "#0b1220",
    "panel": "#111a2e",
    "input": "#1e293b",
    "text": "#e2e8f0",
    "muted": "#64748b",
    "accent": "#1d4ed8",
    "accent_light": "#60a5fa",
    "bot_bg": "#0f172a",
    "emoji": "",
}

MODELS = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-flash-latest", "gemini-2.5-pro", "gemini-2.5-flash-lite"]
PROVIDERS = ["auto", "ollama", "gemini", "openai"]
LANGS = ["en", "bn"]


def _open_folder(path: Path | str) -> None:
    p = Path(path).expanduser()
    p.mkdir(parents=True, exist_ok=True)
    try:
        if os.name == "nt":
            os.startfile(str(p))  # type: ignore[attr-defined]
        elif os.name == "darwin":
            subprocess.Popen(["open", str(p)])
        else:
            subprocess.Popen(["xdg-open", str(p)])
    except Exception:  # noqa: BLE001
        pass


class BotUI:
    """Owns the tkinter root, the floating bot and the chat window."""

    def __init__(self, cfg: dict[str, Any], memory: Any, on_quit: Callable[[], None] | None = None) -> None:
        self.cfg = cfg
        self.memory = memory
        self.on_quit = on_quit
        self.agent = None
        self.events: "queue.Queue[tuple]" = queue.Queue()
        self.busy = False
        self.pending_images: list[dict[str, str]] = []
        self.pending_files: list[str] = []
        self._streaming = False
        self._streamed = ""
        self._drag = {"x": 0, "y": 0, "moved": False}
        self.icon = None

        self.lang: str = str(cfg.get("ui_language") or "en")
        self.t = make_t(self.lang)
        self.name: str = str(cfg.get("bot_name") or "Sakha")
        self.theme: dict[str, str] = {**DEFAULT_THEME, **dict(cfg.get("theme") or {})}

        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(self.name)
        self._build_bot()
        self._build_chat()
        self.root.after(120, self._pump)

        if cfg.get("tray", True):
            threading.Thread(target=self._run_tray, daemon=True).start()

        if not cfg.get("gemini_api_key"):
            self.root.after(500, self.open_wizard)

    # ---------------------------------------------------------------- bot
    def _build_bot(self) -> None:
        t = self.theme
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        pos = self.cfg.get("bot_pos") or f"+{sw - 150}+{sh - 260}"
        self.bot = tk.Toplevel(self.root)
        self.bot.overrideredirect(True)
        self.bot.attributes("-topmost", True)
        self.bot.configure(bg=t["bot_bg"])
        self.bot.geometry(f"{BOT_SIZE}x{BOT_SIZE}{pos}")

        canvas = tk.Canvas(self.bot, width=BOT_SIZE, height=BOT_SIZE, bg=t["bot_bg"], highlightthickness=0)
        canvas.pack()
        self._bot_canvas = canvas
        self._eye_ids: list[int] = []
        self._eye_boxes: list[tuple[float, float, float, float]] = []

        if t.get("emoji"):
            canvas.create_oval(4, 4, BOT_SIZE - 4, BOT_SIZE - 4, fill=t["accent"],
                               outline=t["accent_light"], width=2)
            canvas.create_text(BOT_SIZE / 2, BOT_SIZE / 2 - 4, text=t["emoji"],
                               font=("Segoe UI Emoji", 30))
        else:
            self._draw_robot_head()

        for widget in (self.bot, canvas):
            widget.bind("<ButtonPress-1>", self._drag_start)
            widget.bind("<B1-Motion>", self._drag_move)
            widget.bind("<ButtonRelease-1>", self._drag_end)
            widget.bind("<Button-3>", lambda _e: self._bot_menu())

        self.bot_tip = tk.Label(self.bot, text=self.name, bg=t["bot_bg"], fg=t["accent_light"],
                                font=("Segoe UI", 7))
        self.bot_tip.place(relx=0.5, rely=0.93, anchor="s")

    def _round_rect(self, x0: float, y0: float, x1: float, y1: float, r: float, **kwargs):
        """tkinter has no rounded rectangle; a smoothed polygon looks like one."""
        pts = [
            x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r,
            x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
            x0, y1, x0, y1 - r, x0, y0 + r, x0, y0,
        ]
        return self._bot_canvas.create_polygon(pts, smooth=True, **kwargs)

    def _draw_robot_head(self) -> None:
        """The same robot head as the icon: rounded head, antenna, ears, two eyes."""
        c = self._bot_canvas
        t = self.theme
        s = BOT_SIZE

        c.create_oval(4, 4, s - 4, s - 4, fill=t["bot_bg"], outline=t["accent_light"], width=2)
        # antenna
        c.create_line(s / 2, 16, s / 2, 26, fill="white", width=2)
        c.create_oval(s / 2 - 4, 9, s / 2 + 4, 17, fill="white", outline="")
        # ears
        c.create_oval(9, 40, 18, 62, fill="white", outline="")
        c.create_oval(s - 18, 40, s - 9, 62, fill="white", outline="")
        # head
        self._round_rect(15, 24, s - 15, s - 14, 16, fill=t["accent"], outline="white", width=3)
        # eyes (kept so they can blink)
        for cx in (s / 2 - 13, s / 2 + 13):
            box = (cx - 5.5, 44.0, cx + 5.5, 62.0)
            eye = self._round_rect(box[0], box[1], box[2], box[3], 5, fill="#eef5ff", outline="")
            self._eye_ids.append(eye)
            self._eye_boxes.append(box)

        self.root.after(2200, self._blink)

    def _blink(self) -> None:
        """Close the eyes for a moment, then open them again."""
        try:
            for eye in self._eye_ids:
                x0, y0, x1, y1 = self._bot_canvas.coords(eye)
                mid = (y0 + y1) / 2
                self._bot_canvas.coords(eye, x0, mid - 2, x1, mid + 2)
            self.root.after(130, self._open_eyes)
        except Exception:  # noqa: BLE001 - the bot is decoration, never fatal
            pass

    def _open_eyes(self) -> None:
        try:
            for eye, box in zip(self._eye_ids, self._eye_boxes):
                self._bot_canvas.coords(eye, *box)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.root.after(random.randint(2600, 6500), self._blink)
        except Exception:  # noqa: BLE001
            pass

    def _drag_start(self, event) -> None:
        self._drag = {"x": event.x_root - self.bot.winfo_x(), "y": event.y_root - self.bot.winfo_y(), "moved": False}

    def _drag_move(self, event) -> None:
        self.bot.geometry(f"+{event.x_root - self._drag['x']}+{event.y_root - self._drag['y']}")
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
        menu.add_command(label=self.t("open_chat"), command=self.show_chat)
        menu.add_command(label=self.t("activity"), command=self.open_activity)
        menu.add_command(label=self.t("help"), command=self.toggle_examples)
        menu.add_command(label=self.t("settings"), command=self.open_settings)
        menu.add_separator()
        menu.add_command(label="Hide bot", command=self.bot.withdraw)
        menu.add_command(label="Quit", command=self.quit)
        menu.tk_popup(self.bot.winfo_pointerx(), self.bot.winfo_pointery())

    # --------------------------------------------------------------- chat
    def _build_chat(self) -> None:
        t = self.theme
        self.chat = tk.Toplevel(self.root)
        self.chat.title(self.name)
        self.chat.geometry("520x680")
        self.chat.attributes("-topmost", True)
        self.chat.protocol("WM_DELETE_WINDOW", self.chat.withdraw)
        self.chat.configure(bg=t["bg"])

        header = tk.Frame(self.chat, bg=t["bg"])
        header.pack(fill="x", padx=10, pady=(10, 4))
        tk.Label(header, text=self.name, bg=t["bg"], fg=t["text"],
                 font=("Segoe UI", 12, "bold")).pack(side="left")
        for label, command in (
            (self.t("settings"), self.open_settings),
            (self.t("activity"), self.open_activity),
            (self.t("help"), self.toggle_examples),
        ):
            tk.Button(header, text=label, command=command, bg=t["input"], fg=t["text"], relief="flat",
                      padx=8, pady=2, cursor="hand2").pack(side="right", padx=(6, 0))

        self.engine_btn = tk.Button(header, text=str(self.cfg.get("llm_provider") or "auto"),
                                    command=self.cycle_engine, bg=t["panel"], fg=t["accent_light"],
                                    relief="flat", padx=8, pady=2, cursor="hand2")
        self.engine_btn.pack(side="right", padx=(6, 0))

        body = tk.Frame(self.chat, bg=t["bg"])
        body.pack(fill="both", expand=True, padx=10)
        self.transcript = tk.Text(body, wrap="word", bg=t["panel"], fg=t["text"], insertbackground=t["text"],
                                  relief="flat", padx=10, pady=8, font=("Segoe UI", 10))
        scroll = tk.Scrollbar(body, command=self.transcript.yview)
        self.transcript.configure(yscrollcommand=scroll.set, state="disabled")
        self.transcript.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.transcript.tag_configure("user", foreground=t["accent_light"], spacing1=6, spacing3=2)
        self.transcript.tag_configure("bot", foreground=t["text"], spacing1=6, spacing3=6)
        self.transcript.tag_configure("tool", foreground=t["muted"], font=("Consolas", 8), spacing1=2)
        self.transcript.tag_configure("status", foreground=t["muted"], font=("Segoe UI", 8, "italic"))

        # example prompt chips (hidden until "Examples" is pressed)
        self.chips = tk.Frame(self.chat, bg=t["bg"])
        self.chips_label = tk.Label(self.chips, text=self.t("examples_title"), bg=t["bg"], fg=t["muted"],
                                    font=("Segoe UI", 8), anchor="w")
        self.chips_label.pack(fill="x", pady=(4, 2))
        self._fill_chips()

        self.status = tk.Label(self.chat, text=self.t("ready"), bg=t["bg"], fg=t["muted"], anchor="w",
                               font=("Segoe UI", 8))
        self.status.pack(fill="x", padx=12)

        entry_row = tk.Frame(self.chat, bg=t["bg"])
        entry_row.pack(fill="x", padx=10, pady=10)
        self.entry = tk.Entry(entry_row, bg=t["input"], fg=t["text"], insertbackground=t["text"],
                              relief="flat", font=("Segoe UI", 10))
        self.entry.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 8))
        self.entry.bind("<Return>", lambda _e: self.send())
        self.entry.bind("<Escape>", lambda _e: self.stop())
        self.send_btn = tk.Button(entry_row, text=self.t("send"), command=self.send, bg=t["accent"],
                                  fg="white", relief="flat", padx=14, pady=6, cursor="hand2")
        self.send_btn.pack(side="right")
        self.stop_btn = tk.Button(entry_row, text=self.t("stop"), command=self.stop, bg=t["input"],
                                  fg=t["text"], relief="flat", padx=10, pady=6, cursor="hand2",
                                  state="disabled")
        self.stop_btn.pack(side="right", padx=(0, 6))
        self.screen_btn = tk.Button(entry_row, text=self.t("f_screen"), command=self.attach_screen,
                                    bg=t["input"], fg=t["text"], relief="flat", padx=8, pady=6,
                                    cursor="hand2")
        self.screen_btn.pack(side="right", padx=(0, 6))
        self.file_btn = tk.Button(entry_row, text="File", command=self.attach_file,
                                  bg=t["input"], fg=t["text"], relief="flat", padx=8, pady=6,
                                  cursor="hand2")
        self.file_btn.pack(side="right", padx=(0, 6))

        self.chat.withdraw()
        self._append("bot", self.t("welcome", name=self.name))

    def _fill_chips(self) -> None:
        t = self.theme
        for child in self.chips.winfo_children()[1:]:
            child.destroy()
        for i, text in enumerate(examples(self.lang)):
            btn = tk.Button(
                self.chips, text=text, anchor="w", justify="left", wraplength=430,
                bg=t["panel"], fg=t["text"], relief="flat", padx=8, pady=3, cursor="hand2",
                font=("Segoe UI", 8), command=lambda value=text: self._use_example(value),
            )
            btn.pack(fill="x", pady=1)

    def _use_example(self, text: str) -> None:
        self.entry.delete(0, "end")
        self.entry.insert(0, text)
        self.toggle_examples()
        self.entry.focus_set()

    def toggle_examples(self) -> None:
        if self.chips.winfo_manager():
            self.chips.pack_forget()
        else:
            self.chips.pack(fill="x", padx=10, before=self.status)

    # ------------------------------------------------------------- helpers
    def cycle_engine(self) -> None:
        """Switch engine instantly: auto -> ollama -> gemini -> auto."""
        order = ["auto", "ollama", "gemini"]
        current = (self.cfg.get("llm_provider") or "auto").lower()
        nxt = order[(order.index(current) + 1) % len(order)] if current in order else "auto"
        self.cfg["llm_provider"] = nxt
        try:
            save_config(self.cfg)
        except OSError:
            pass
        if self.agent is not None:
            try:
                self.agent.reload_llm()
            except Exception:  # noqa: BLE001
                pass
        try:
            self.engine_btn.configure(text=nxt)
        except Exception:  # noqa: BLE001
            pass
        self.status.configure(text=f"engine: {nxt}")

    def _append_chunk(self, text: str) -> None:
        """Streamed text from the model, appended as it arrives."""
        self.transcript.configure(state="normal")
        if not self._streaming:
            self.transcript.insert("end", f"{self.name}: ", "bot")
            self._streaming = True
            self._streamed = ""
        self.transcript.insert("end", text, "bot")
        self._streamed += text
        self.transcript.configure(state="disabled")
        self.transcript.see("end")

    def _append(self, tag: str, text: str) -> None:
        self.transcript.configure(state="normal")
        if tag == "tool":
            self.transcript.insert("end", "  " + text + "\n", tag)
        elif tag == "status":
            self.transcript.insert("end", text + "\n", tag)
        else:
            prefix = f"{self.t('you')}: " if tag == "user" else f"{self.name}: "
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
        images = self.pending_images
        files = self.pending_files
        self.pending_images = []
        self.pending_files = []
        outgoing = text
        if files:
            outgoing = "File path: " + ", ".join(files) + "\n\n" + text
        note = ""
        if images:
            note += "  [screenshot]"
        if files:
            note += "  [" + ", ".join(Path(f).name for f in files) + "]"
        self._append("user", text + note)
        self.busy = True
        self.send_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.status.configure(text=self.t("thinking"))

        def on_text(chunk: str) -> None:
            self.events.put(("chunk", chunk))

        def worker() -> None:
            try:
                reply = self.agent.ask(outgoing, images=images, on_text=on_text)
            except Exception as exc:  # noqa: BLE001
                reply = f"[error] {exc}"
            finally:
                self.events.put(("busy", False))
            self.events.put(("bot", reply))

        threading.Thread(target=worker, daemon=True).start()

    def stop(self) -> None:
        if not self.busy or self.agent is None:
            return
        self.agent.cancel()
        self.status.configure(text=self.t("stopping"))

    def toast(self, message: str, title: str = "") -> None:
        """Show a Windows/tray notification (falls back to a no-op)."""
        if self.icon is None:
            return
        try:
            self.icon.notify(message, title or self.name)
        except Exception:  # noqa: BLE001 - notification support varies by platform
            pass

    def attach_file(self) -> None:
        """Attach a file to the next message: images go to the vision model, the rest
        are handed to the agent as a path it can read."""
        try:
            path = filedialog.askopenfilename(title="Sakha - file attach koro")
        except Exception:  # noqa: BLE001
            return
        if not path:
            return
        suffix = Path(path).suffix.lower()
        if suffix in ("(.png)", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"):
            try:
                from .llm import image_part

                self.pending_images = [image_part(path)]
                self.status.configure(text=f"chhobi attach: {Path(path).name}")
                return
            except Exception:  # noqa: BLE001
                pass
        self.pending_files.append(path)
        self.status.configure(text=f"file attach: {Path(path).name}")

    def attach_screen(self) -> None:
        try:
            from .llm import image_part
            from .tools.extra import screenshot_screen

            shot = screenshot_screen("")
            if "error" in shot:
                self.status.configure(text=self.t("screen_fail", error=shot["error"]))
                return
            self.pending_images = [image_part(shot["saved"])]
            self.status.configure(text=self.t("screen_attached"))
        except Exception as exc:  # noqa: BLE001
            self.status.configure(text=self.t("screen_fail", error=str(exc)[:80]))

    # ----------------------------------------------------------- event loop
    def _pump(self) -> None:
        try:
            while True:
                ev = self.events.get_nowait()
                kind = ev[0]
                if kind == "bot":
                    if self._streaming:
                        self.transcript.configure(state="normal")
                        self.transcript.insert("end", "\n", "bot")
                        self.transcript.configure(state="disabled")
                        self.transcript.see("end")
                        if ev[1].strip() and ev[1].strip() != self._streamed.strip() and not self._streamed.strip():
                            self._append("bot", ev[1])
                        self._streaming = False
                        self._streamed = ""
                    else:
                        self._append("bot", ev[1])
                elif kind == "chunk":
                    self._append_chunk(ev[1])
                elif kind == "tool":
                    self._append("tool", ev[1])
                elif kind == "status":
                    self.status.configure(text=ev[1])
                elif kind == "busy":
                    self.busy = bool(ev[1])
                    self.send_btn.configure(state="disabled" if ev[1] else "normal")
                    self.stop_btn.configure(state="normal" if ev[1] else "disabled")
                    if not ev[1]:
                        self.status.configure(text=self.t("ready"))
                elif kind == "confirm":
                    _, prompt, done, box = ev
                    box["ok"] = messagebox.askyesno(
                        self.t("confirm_title", name=self.name),
                        prompt + "\n\n" + self.t("confirm_note"),
                        parent=self.root,
                    )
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
                elif kind == "activity":
                    self.open_activity()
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

        def hex_rgb(value: str) -> tuple[int, int, int]:
            v = value.lstrip("#")
            if len(v) != 6:
                return (29, 78, 216)
            return tuple(int(v[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]

        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((2, 2, 62, 62), fill=(*hex_rgb(self.theme["accent"]), 255))
        d.ellipse((18, 20, 30, 32), fill="white")
        d.ellipse((36, 20, 48, 32), fill="white")
        d.arc((18, 30, 48, 52), start=20, end=160, fill="white", width=4)

        menu = pystray.Menu(
            pystray.MenuItem("Open chat", lambda: self.events.put(("show_chat",)), default=True),
            pystray.MenuItem("Show / hide bot", lambda: self.events.put(("toggle_bot",))),
            pystray.MenuItem("Activity", lambda: self.events.put(("activity",))),
            pystray.MenuItem("Settings", lambda: self.events.put(("settings",))),
            pystray.MenuItem("Quit", lambda: self.events.put(("quit",))),
        )
        self.icon = pystray.Icon("sakha", img, self.name, menu)
        try:
            self.icon.run()
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------- setup wizard
    def open_wizard(self) -> None:
        t, th = self.t, self.theme
        win = tk.Toplevel(self.chat)
        win.title(t("wiz_title", name=self.name))
        win.geometry("540x430")
        win.attributes("-topmost", True)
        win.configure(bg=th["bg"])

        tk.Label(win, text=t("wiz_title", name=self.name), bg=th["bg"], fg=th["text"],
                 font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=18, pady=(18, 6))
        tk.Label(win, text=t("wiz_body"), bg=th["bg"], fg=th["muted"], justify="left",
                 font=("Segoe UI", 9), wraplength=480).pack(anchor="w", padx=18)

        tk.Label(win, text=t("f_gemini_key"), bg=th["bg"], fg=th["text"], font=("Segoe UI", 9),
                 anchor="w").pack(fill="x", padx=18, pady=(14, 0))
        key_entry = tk.Entry(win, bg=th["input"], fg=th["text"], insertbackground=th["text"],
                             relief="flat", show="*")
        key_entry.pack(fill="x", padx=18, ipady=6)

        tk.Label(win, text=t("f_model"), bg=th["bg"], fg=th["text"], font=("Segoe UI", 9),
                 anchor="w").pack(fill="x", padx=18, pady=(10, 0))
        model_var = tk.StringVar(value=str(self.cfg.get("gemini_model") or MODELS[0]))
        ttk.Combobox(win, textvariable=model_var, values=MODELS).pack(fill="x", padx=18)

        status = tk.Label(win, text="", bg=th["bg"], fg=th["muted"], font=("Segoe UI", 8))
        status.pack(anchor="w", padx=18, pady=6)

        def finish() -> None:
            key = key_entry.get().strip()
            if not key:
                status.configure(text="key dao")
                return
            status.configure(text="testing...")
            win.update_idletasks()
            from .llm import Gemini

            try:
                reply = Gemini(key, model_var.get().strip() or MODELS[0]).ping()
            except Exception as exc:  # noqa: BLE001
                status.configure(text=str(exc)[:160])
                return
            self.cfg["gemini_api_key"] = key
            self.cfg["gemini_model"] = model_var.get().strip() or MODELS[0]
            save_config(self.cfg)
            if self.agent is not None:
                from .llm import Gemini as G

                self.agent.gemini = G(key, self.cfg["gemini_model"], on_retry=self.agent.notify)
            messagebox.showinfo(self.name, t("key_ok", reply=reply[:60]), parent=win)
            win.destroy()

        btns = tk.Frame(win, bg=th["bg"])
        btns.pack(fill="x", padx=18, pady=10)
        tk.Button(btns, text=t("wiz_go"), command=finish, bg=th["accent"], fg="white", relief="flat",
                  padx=16, pady=6, cursor="hand2").pack(side="right")
        tk.Button(btns, text=t("wiz_skip"), command=win.destroy, bg=th["input"], fg=th["text"],
                  relief="flat", padx=12, pady=6, cursor="hand2").pack(side="right", padx=8)

    # ---------------------------------------------------------- settings
    def open_settings(self) -> None:
        t, th = self.t, self.theme
        win = tk.Toplevel(self.chat)
        win.title(f"{self.name} - {t('settings')}")
        win.geometry("620x560")
        win.attributes("-topmost", True)
        win.configure(bg=th["bg"])

        style = ttk.Style(win)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TNotebook", background=th["bg"], borderwidth=0)
        style.configure("TNotebook.Tab", background=th["input"], foreground=th["text"], padding=(12, 5))
        style.map("TNotebook.Tab", background=[("selected", th["accent"])],
                  foreground=[("selected", "white")])

        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=12, pady=12)

        def page() -> tk.Frame:
            frame = tk.Frame(nb, bg=th["bg"])
            frame.columnconfigure(0, weight=1)
            return frame

        def field(parent: tk.Frame, row: int, key: str, label: str, secret: bool = False) -> tk.Entry:
            tk.Label(parent, text=label, bg=th["bg"], fg=th["text"], anchor="w",
                     font=("Segoe UI", 9)).grid(row=row, column=0, sticky="w", padx=10, pady=(8, 0))
            ent = tk.Entry(parent, bg=th["input"], fg=th["text"], insertbackground=th["text"],
                           relief="flat", show="*" if secret else "")
            ent.insert(0, str(self.cfg.get(key, "")))
            ent.grid(row=row + 1, column=0, sticky="ew", padx=10, ipady=5)
            entries[key] = ent
            return ent

        entries: dict[str, tk.Entry] = {}

        # --- Keys
        keys_tab = page()
        tk.Label(keys_tab, text=t("f_provider"), bg=th["bg"], fg=th["text"], anchor="w",
                 font=("Segoe UI", 9)).grid(row=0, column=0, sticky="w", padx=10, pady=(8, 0))
        provider_var = tk.StringVar(value=str(self.cfg.get("llm_provider") or "auto"))
        ttk.Combobox(keys_tab, textvariable=provider_var, values=PROVIDERS).grid(
            row=1, column=0, sticky="ew", padx=10)
        field(keys_tab, 2, "ollama_url", t("f_ollama_url"))
        field(keys_tab, 4, "ollama_model", t("f_ollama_model"))
        field(keys_tab, 6, "gemini_api_key", t("f_gemini_key"), secret=True)
        tk.Label(keys_tab, text=t("f_model"), bg=th["bg"], fg=th["text"], anchor="w",
                 font=("Segoe UI", 9)).grid(row=8, column=0, sticky="w", padx=10, pady=(8, 0))
        model_var = tk.StringVar(value=str(self.cfg.get("gemini_model") or MODELS[0]))
        ttk.Combobox(keys_tab, textvariable=model_var, values=MODELS).grid(row=9, column=0, sticky="ew", padx=10)
        field(keys_tab, 10, "github_token", t("f_github"), secret=True)
        field(keys_tab, 12, "github_owner", t("f_github_owner"))
        field(keys_tab, 14, "google_drive_credentials", t("f_drive"))

        # --- any OpenAI-compatible API
        from .llm import PROVIDER_PRESETS

        tk.Label(keys_tab, text=t("f_any_api"), bg=th["bg"], fg=th["accent_light"], anchor="w",
                 font=("Segoe UI", 9, "bold")).grid(row=16, column=0, sticky="w", padx=10, pady=(14, 0))
        preset_var = tk.StringVar(value=str(self.cfg.get("api_preset") or "custom"))
        preset_box = ttk.Combobox(keys_tab, textvariable=preset_var, values=list(PROVIDER_PRESETS),
                                  state="readonly")
        preset_box.grid(row=17, column=0, sticky="ew", padx=10)
        field(keys_tab, 18, "openai_base_url", t("f_api_base"))
        field(keys_tab, 20, "openai_api_key", t("f_api_key"), secret=True)
        field(keys_tab, 22, "openai_model", t("f_api_model"))

        def apply_api_preset(_event=None) -> None:
            preset = PROVIDER_PRESETS.get(preset_var.get()) or {}
            if preset.get("base"):
                entries["openai_base_url"].delete(0, "end")
                entries["openai_base_url"].insert(0, preset["base"])
            if preset.get("model"):
                entries["openai_model"].delete(0, "end")
                entries["openai_model"].insert(0, preset["model"])
            if preset_var.get() != "custom":
                provider_var.set("openai")

        preset_box.bind("<<ComboboxSelected>>", apply_api_preset)

        tk.Label(keys_tab, text=t("provider_note") + "  " + t("key_note"), bg=th["bg"], fg=th["muted"],
                 font=("Segoe UI", 8), wraplength=520, justify="left").grid(
            row=24, column=0, sticky="w", padx=10, pady=8)
        nb.add(keys_tab, text=t("tab_keys"))

        # --- Behaviour
        beh_tab = page()
        tk.Label(beh_tab, text=t("f_persona"), bg=th["bg"], fg=th["text"], anchor="w",
                 font=("Segoe UI", 9)).grid(row=0, column=0, sticky="w", padx=10, pady=(8, 0))
        persona = tk.Text(beh_tab, height=5, bg=th["input"], fg=th["text"], insertbackground=th["text"],
                          relief="flat", wrap="word", font=("Segoe UI", 9))
        persona.insert("1.0", str(self.cfg.get("persona", "")))
        persona.grid(row=1, column=0, sticky="ew", padx=10)

        confirm_var = tk.BooleanVar(value=bool(self.cfg.get("confirm_destructive", True)))
        tk.Checkbutton(beh_tab, text=t("f_confirm"), variable=confirm_var, bg=th["bg"], fg=th["text"],
                       selectcolor=th["input"], activebackground=th["bg"], activeforeground=th["text"],
                       anchor="w").grid(row=2, column=0, sticky="w", padx=10, pady=(10, 0))
        tray_var = tk.BooleanVar(value=bool(self.cfg.get("tray", True)))
        tk.Checkbutton(beh_tab, text=t("f_tray"), variable=tray_var, bg=th["bg"], fg=th["text"],
                       selectcolor=th["input"], activebackground=th["bg"], activeforeground=th["text"],
                       anchor="w").grid(row=3, column=0, sticky="w", padx=10)

        tk.Label(beh_tab, text=t("f_steps"), bg=th["bg"], fg=th["text"], anchor="w",
                 font=("Segoe UI", 9)).grid(row=4, column=0, sticky="w", padx=10, pady=(8, 0))
        steps_var = tk.IntVar(value=int(self.cfg.get("max_tool_steps") or 12))
        ttk.Spinbox(beh_tab, from_=1, to=40, textvariable=steps_var).grid(row=5, column=0, sticky="w", padx=10)

        tk.Label(beh_tab, text=t("f_lang"), bg=th["bg"], fg=th["text"], anchor="w",
                 font=("Segoe UI", 9)).grid(row=6, column=0, sticky="w", padx=10, pady=(8, 0))
        lang_var = tk.StringVar(value=self.lang)
        ttk.Combobox(beh_tab, textvariable=lang_var, values=LANGS, width=8).grid(row=7, column=0,
                                                                                sticky="w", padx=10)

        desktop_var = tk.BooleanVar(value=bool(self.cfg.get("allow_desktop_control", True)))
        tk.Checkbutton(beh_tab, text=t("f_allow_desktop"), variable=desktop_var, bg=th["bg"],
                       fg=th["text"], selectcolor=th["input"], activebackground=th["bg"],
                       activeforeground=th["text"], anchor="w").grid(row=8, column=0, sticky="w",
                                                                     padx=10, pady=(10, 0))
        click_confirm_var = tk.BooleanVar(value=bool(self.cfg.get("desktop_confirm", False)))
        tk.Checkbutton(beh_tab, text=t("f_desktop_confirm"), variable=click_confirm_var, bg=th["bg"],
                       fg=th["text"], selectcolor=th["input"], activebackground=th["bg"],
                       activeforeground=th["text"], anchor="w").grid(row=9, column=0, sticky="w", padx=10)
        nb.add(beh_tab, text=t("tab_behaviour"))

        # --- Look
        look_tab = page()
        field(look_tab, 0, "bot_name", t("f_name"))

        tk.Label(look_tab, text=t("f_accent"), bg=th["bg"], fg=th["text"], anchor="w",
                 font=("Segoe UI", 9)).grid(row=2, column=0, sticky="w", padx=10, pady=(8, 0))
        accent_row = tk.Frame(look_tab, bg=th["bg"])
        accent_row.grid(row=3, column=0, sticky="ew", padx=10)
        accent_row.columnconfigure(0, weight=1)
        accent_entry = tk.Entry(accent_row, bg=th["input"], fg=th["text"], insertbackground=th["text"],
                                relief="flat")
        accent_entry.insert(0, self.theme["accent"])
        accent_entry.grid(row=0, column=0, sticky="ew", ipady=5)
        entries["accent"] = accent_entry

        def pick_colour() -> None:
            chosen = colorchooser.askcolor(color=accent_entry.get() or "#1d4ed8", parent=win)
            if chosen and chosen[1]:
                accent_entry.delete(0, "end")
                accent_entry.insert(0, chosen[1])

        tk.Button(accent_row, text="...", command=pick_colour, bg=th["input"], fg=th["text"],
                  relief="flat", padx=8).grid(row=0, column=1, padx=(6, 0))

        tk.Label(look_tab, text=t("f_emoji"), bg=th["bg"], fg=th["text"], anchor="w",
                 font=("Segoe UI", 9)).grid(row=4, column=0, sticky="w", padx=10, pady=(8, 0))
        emoji_entry = tk.Entry(look_tab, bg=th["input"], fg=th["text"], insertbackground=th["text"],
                               relief="flat")
        emoji_entry.insert(0, str(self.theme.get("emoji", "")))
        emoji_entry.grid(row=5, column=0, sticky="ew", padx=10, ipady=5)

        tk.Label(look_tab, text=t("preset"), bg=th["bg"], fg=th["text"], anchor="w",
                 font=("Segoe UI", 9)).grid(row=6, column=0, sticky="w", padx=10, pady=(10, 4))
        preset_row = tk.Frame(look_tab, bg=th["bg"])
        preset_row.grid(row=7, column=0, sticky="w", padx=10)

        chosen_preset: dict[str, str] = {}

        def apply_preset(name: str) -> None:
            chosen_preset.clear()
            chosen_preset.update(THEME_PRESETS[name])
            entries["accent"].delete(0, "end")
            entries["accent"].insert(0, THEME_PRESETS[name]["accent"])

        for name in THEME_PRESETS:
            tk.Button(preset_row, text=name, command=lambda n=name: apply_preset(n), bg=th["input"],
                      fg=th["text"], relief="flat", padx=10, pady=3, cursor="hand2").pack(side="left", padx=3)
        nb.add(look_tab, text=t("tab_look"))

        # --- Advanced
        adv_tab = page()
        field(adv_tab, 0, "workspace_dir", t("f_workspace"))
        field(adv_tab, 2, "plugins_dir", t("f_plugins"))
        field(adv_tab, 4, "browser_profile_dir", t("f_profile"))
        field(adv_tab, 6, "browser_channel", t("f_channel"))

        row_btns = tk.Frame(adv_tab, bg=th["bg"])
        row_btns.grid(row=8, column=0, sticky="w", padx=10, pady=10)
        tk.Button(row_btns, text=t("open_config"), command=lambda: _open_folder(app_dir()),
                  bg=th["input"], fg=th["text"], relief="flat", padx=10, pady=4,
                  cursor="hand2").pack(side="left", padx=(0, 6))
        tk.Button(row_btns, text=t("open_plugins"),
                  command=lambda: _open_folder(entries["plugins_dir"].get() or (Path.home() / "Sakha" / "plugins")),
                  bg=th["input"], fg=th["text"], relief="flat", padx=10, pady=4,
                  cursor="hand2").pack(side="left", padx=6)

        def clear_chat() -> None:
            self.memory.clear_messages()
            self.transcript.configure(state="normal")
            self.transcript.delete("1.0", "end")
            self.transcript.configure(state="disabled")
            self._append("status", t("chat_cleared"))

        tk.Button(adv_tab, text=t("clear_chat"), command=clear_chat, bg=th["input"], fg=th["text"],
                  relief="flat", padx=10, pady=4, cursor="hand2").grid(row=9, column=0, sticky="w", padx=10)
        nb.add(adv_tab, text=t("tab_advanced"))

        # --- footer buttons
        def save() -> None:
            for key, ent in entries.items():
                if key == "accent":
                    continue
                self.cfg[key] = ent.get().strip()
            self.cfg["gemini_model"] = model_var.get().strip() or MODELS[0]
            self.cfg["persona"] = persona.get("1.0", "end").strip()
            self.cfg["confirm_destructive"] = bool(confirm_var.get())
            self.cfg["tray"] = bool(tray_var.get())
            self.cfg["llm_provider"] = provider_var.get().strip() or "auto"
            self.cfg["api_preset"] = preset_var.get().strip() or "custom"
            self.cfg["openai_label"] = preset_var.get().strip() or "openai"
            self.cfg["allow_desktop_control"] = bool(desktop_var.get())
            self.cfg["desktop_confirm"] = bool(click_confirm_var.get())
            try:
                self.cfg["max_tool_steps"] = int(steps_var.get())
            except (tk.TclError, ValueError):
                self.cfg["max_tool_steps"] = 12
            self.cfg["ui_language"] = lang_var.get().strip() or "en"
            theme = dict(self.cfg.get("theme") or {})
            theme.update(chosen_preset)
            accent = entries["accent"].get().strip()
            if accent.startswith("#") and len(accent) == 7:
                theme["accent"] = accent
            theme["emoji"] = emoji_entry.get().strip()
            self.cfg["theme"] = theme
            save_config(self.cfg)
            if self.agent is not None:
                self.agent.reload_llm()
            messagebox.showinfo(self.name, t("saved"), parent=win)
            win.destroy()

        def test_key() -> None:
            from .llm import LLM

            probe = dict(self.cfg)
            probe.update({
                "gemini_api_key": entries["gemini_api_key"].get().strip(),
                "gemini_model": model_var.get().strip() or MODELS[0],
                "ollama_url": entries["ollama_url"].get().strip(),
                "ollama_model": entries["ollama_model"].get().strip(),
                "llm_provider": provider_var.get().strip() or "auto",
            })
            try:
                client = LLM(probe)
                reply = client.ping()
                status = client.status()
                detail = f"{reply[:50]}\ngemini: {status['gemini']['detail']}\nollama: {status['ollama']['detail']}"
                messagebox.showinfo(self.name, t("key_ok", reply=detail), parent=win)
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror(self.name, t("key_fail", error=str(exc)[:400]), parent=win)

        footer = tk.Frame(win, bg=th["bg"])
        footer.pack(fill="x", padx=12, pady=(0, 12))
        tk.Button(footer, text=t("save"), command=save, bg=th["accent"], fg="white", relief="flat",
                  padx=16, pady=6, cursor="hand2").pack(side="right")
        tk.Button(footer, text=t("test_key"), command=test_key, bg=th["input"], fg=th["text"],
                  relief="flat", padx=12, pady=6, cursor="hand2").pack(side="right", padx=8)
        tk.Button(footer, text=t("cancel"), command=win.destroy, bg=th["input"], fg=th["text"],
                  relief="flat", padx=12, pady=6, cursor="hand2").pack(side="left")

    # ---------------------------------------------------------- activity
    def open_activity(self) -> None:
        t, th = self.t, self.theme
        win = tk.Toplevel(self.chat)
        win.title(f"{self.name} - {t('act_title')}")
        win.geometry("560x420")
        win.attributes("-topmost", True)
        win.configure(bg=th["bg"])

        box = tk.Text(win, bg=th["panel"], fg=th["text"], relief="flat", wrap="word",
                      padx=10, pady=8, font=("Consolas", 9))
        box.pack(fill="both", expand=True, padx=10, pady=10)

        actions = self.memory.recent_actions(40)
        if not actions:
            box.insert("1.0", t("act_empty"))
        else:
            for a in actions:
                box.insert("end", f"{a['at']}  {a['tool']}\n")
                box.insert("end", f"    {str(a['args'])[:160]}\n")
                box.insert("end", f"    -> {str(a['result'])[:220]}\n\n")
        box.configure(state="disabled")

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
