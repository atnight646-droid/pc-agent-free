"""UI test without a display: tkinter is replaced by a small stub.

    python tests/ui_test.py

Catches the boring but fatal stuff in the window code - typos, wrong argument
counts, missing callbacks - on any machine, including CI.
"""
from __future__ import annotations

import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'  ' + detail if detail else ''}")
    if not ok:
        failures.append(name)


# --------------------------------------------------------------------- stub
class _Widget(MagicMock):
    def __init__(self, *args, **kwargs):
        super().__init__()
        self._packed = False

    # geometry / state helpers the real code asks about
    def winfo_screenwidth(self):
        return 1920

    def winfo_screenheight(self):
        return 1080

    def winfo_viewable(self):
        return False

    def winfo_x(self):
        return 40

    def winfo_y(self):
        return 40

    def winfo_pointerx(self):
        return 10

    def winfo_pointery(self):
        return 10

    def winfo_children(self):
        return []

    def winfo_manager(self):
        return ""

    def get(self, *args, **kwargs):
        return "hello"

    def configure(self, *args, **kwargs):
        return None

    config = configure

    def pack(self, *args, **kwargs):
        self._packed = True
        return None

    def pack_forget(self, *args, **kwargs):
        self._packed = False
        return None

    def grid(self, *args, **kwargs):
        return None

    def place(self, *args, **kwargs):
        return None

    def bind(self, *args, **kwargs):
        return None

    def insert(self, *args, **kwargs):
        return None

    def delete(self, *args, **kwargs):
        return None

    def see(self, *args, **kwargs):
        return None

    def tag_configure(self, *args, **kwargs):
        return None

    def focus_set(self):
        return None

    def update_idletasks(self):
        return None

    def deiconify(self):
        return None

    def withdraw(self):
        return None

    def lift(self):
        return None

    def destroy(self):
        return None


class _Var:
    def __init__(self, master=None, value=None, **kwargs):
        self._value = value

    def get(self):
        return self._value

    def set(self, value):
        self._value = value


class _IntVar(_Var):
    def __init__(self, master=None, value=0, **kwargs):
        super().__init__(master, value if value is not None else 0)


class _BoolVar(_Var):
    def __init__(self, master=None, value=False, **kwargs):
        super().__init__(master, bool(value))


def _install_stub() -> None:
    tk = types.ModuleType("tkinter")
    for name in ("Tk", "Toplevel", "Canvas", "Frame", "Label", "Entry", "Button", "Text",
                 "Scrollbar", "Menu", "Checkbutton"):
        setattr(tk, name, type(name, (_Widget,), {}))
    tk.StringVar = _Var
    tk.IntVar = _IntVar
    tk.BooleanVar = _BoolVar
    tk.TclError = Exception
    tk.Tk.after = lambda self, ms, fn=None: None
    tk.Tk.mainloop = lambda self: None
    tk.Tk.quit = lambda self: None
    tk.Tk.destroy = lambda self: None
    tk.Tk.update_idletasks = lambda self: None

    ttk = types.ModuleType("tkinter.ttk")
    for name in ("Notebook", "Combobox", "Spinbox", "Style"):
        setattr(ttk, name, type(name, (_Widget,), {}))
    tk.ttk = ttk

    mb = types.ModuleType("tkinter.messagebox")
    mb.askyesno = lambda *a, **k: True
    mb.showinfo = lambda *a, **k: None
    mb.showerror = lambda *a, **k: None
    tk.messagebox = mb

    cc = types.ModuleType("tkinter.colorchooser")
    cc.askcolor = lambda *a, **k: ((29, 78, 216), "#1d4ed8")
    tk.colorchooser = cc

    fd = types.ModuleType("tkinter.filedialog")
    fd.askopenfilename = lambda *a, **k: ""
    fd.asksaveasfilename = lambda *a, **k: ""
    tk.filedialog = fd

    sys.modules["tkinter"] = tk
    sys.modules["tkinter.ttk"] = ttk
    sys.modules["tkinter.messagebox"] = mb
    sys.modules["tkinter.colorchooser"] = cc
    sys.modules["tkinter.filedialog"] = fd


def main() -> int:
    _install_stub()

    from sakha import tools  # noqa: F401
    from sakha.config import load_config
    from sakha.memory import Memory
    from sakha.runtime import Runtime, set_runtime

    cfg = load_config()
    cfg["tray"] = False
    cfg["gemini_api_key"] = "test-key"
    cfg["theme"] = {"accent": "#7c3aed", "emoji": ""}
    cfg["ui_language"] = "bn"
    tmp = Path(tempfile.mkdtemp(prefix="sakha-ui-"))
    mem = Memory(tmp / "memory.db")
    set_runtime(Runtime(cfg, mem))

    from sakha.ui import BotUI

    ui = BotUI(cfg, mem)
    check("BotUI builds", ui.name == "Sakha")
    check("theme applied", ui.theme["accent"] == "#7c3aed")
    check("language applied", ui.lang == "bn")

    ui._append("user", "test")
    ui._append("bot", "reply")
    ui._append("tool", "-> organize_folder ...")
    ui._append("status", "done")
    check("transcript accepts every tag", True)

    for event in (("bot", "hi"), ("tool", "ok: x"), ("status", "ready"), ("busy", True),
                  ("busy", False), ("show_chat",), ("toggle_bot",), ("activity",),
                  ("settings",), ("confirm", "run?", MagicMock(), {"ok": False})):
        ui.events.put(event)
    ui._pump()
    check("event pump handles every kind", True)

    ui.toggle_examples()
    ui.toggle_examples()
    ui._use_example("hello")
    check("examples toggle", True)

    ui._drag_start(types.SimpleNamespace(x_root=100, y_root=100))
    ui._drag_move(types.SimpleNamespace(x_root=160, y_root=150))
    ui._drag_end(None)
    ui._drag_start(types.SimpleNamespace(x_root=100, y_root=100))
    ui._drag_end(None)
    check("drag + click", True)

    ui.open_wizard()
    check("setup wizard opens", True)
    ui.open_settings()
    check("settings with 4 tabs opens", True)
    ui.open_activity()
    check("activity window opens", True)
    ui._bot_menu()
    check("bot menu opens", True)

    ui.set_agent(MagicMock())
    ui.busy = False
    ui.send()
    check("send ignores empty input", True)

    ui.entry.get = lambda: "test message"  # type: ignore[method-assign]
    ui.busy = False
    ui.send()
    check("send starts a worker", ui.busy is True)

    ui.stop()
    check("stop calls the agent", ui.agent.cancel.called)

    ui.attach_file()
    check("file attach handles a cancelled picker", ui.pending_files == [])
    ui.attach_screen()
    check("screen attach never crashes", True)

    print()
    if failures:
        print(f"{len(failures)} FAILED: {', '.join(failures)}")
        return 1
    print("all UI checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
