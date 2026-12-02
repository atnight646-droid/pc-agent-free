"""Command line entry point: ``sakha`` (or ``python -m sakha``)."""
from __future__ import annotations

import argparse
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any


def _install_crash_log() -> None:
    """Write uncaught errors to a file instead of losing them in the console."""
    from sakha.config import app_dir

    log_path = app_dir() / "crash.log"

    def hook(kind, value, tb):
        try:
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
                traceback.print_exception(kind, value, tb, file=fh)
        except OSError:
            pass
        traceback.print_exception(kind, value, tb)
        print(f"\n(error ta {log_path} te likha holo. 'sakha --logs' diye dekho.)")

    sys.excepthook = hook


def _bootstrap(cfg: dict[str, Any]):
    """Import tools, wire runtime + memory. Returns (cfg, mem, tools_module)."""
    from sakha import tools  # noqa: F401  (registers every built-in tool)
    from sakha.llm import LLM
    from sakha.memory import Memory
    from sakha.plugins import load_plugins
    from sakha.runtime import Runtime, set_llm, set_runtime

    mem = Memory()
    llm = LLM(cfg)
    set_runtime(Runtime(cfg, mem, llm=llm))
    set_llm(llm)

    folder = Path(cfg.get("plugins_dir") or (Path.home() / "Sakha" / "plugins"))
    loaded = load_plugins(folder)
    if loaded:
        print(f"plugins loaded: {', '.join(loaded)}")
    return cfg, mem, tools, llm


def main(argv: list[str] | None = None) -> int:
    _install_crash_log()

    from sakha import __version__
    from sakha.config import app_dir, load_config, save_config

    parser = argparse.ArgumentParser(
        prog="sakha",
        description="Local Gemini-powered desktop assistant with an on-screen bot.",
    )
    parser.add_argument("--version", action="version", version=f"sakha {__version__}")
    parser.add_argument("--config", action="store_true", help="print the config file path and exit")
    parser.add_argument("--set", nargs=2, metavar=("KEY", "VALUE"), action="append",
                        help="set a config value, e.g. --set gemini_api_key AIza...")
    parser.add_argument("--tools", action="store_true", help="list every registered tool and exit")
    parser.add_argument("--ask", metavar="TEXT", help="ask one question in the terminal, no window")
    parser.add_argument("--provider", choices=["auto", "ollama", "gemini"],
                        help="switch engine instantly and save it")
    parser.add_argument("--update", action="store_true", help="check GitHub for a newer version")
    parser.add_argument("--usage", action="store_true", help="show the usage meter and exit")
    parser.add_argument("--upgrade", action="store_true",
                        help="download the latest installer (and run it on Windows)")
    parser.add_argument("--logs", action="store_true", help="show the last lines of the crash log")
    parser.add_argument("--no-stream", action="store_true", help="print the answer only when it is done")
    parser.add_argument("--check", action="store_true", help="check the setup and exit")
    args = parser.parse_args(argv)

    cfg = load_config()

    if args.config:
        print(app_dir() / "config.json")
        return 0

    if args.set:
        for key, value in args.set:
            cfg[key] = value
        save_config(cfg)
        print(f"saved to {app_dir() / 'config.json'}")

    if args.tools:
        from sakha import tools  # noqa: F401

        from sakha.tools.registry import REGISTRY

        for name in sorted(REGISTRY):
            print(f"{name:26s} {'DESTRUCTIVE' if REGISTRY[name].destructive else ''}")
        print(f"\n{len(REGISTRY)} tools")
        return 0

    if args.provider:
        cfg["llm_provider"] = args.provider
        save_config(cfg)
        print(f"engine = {args.provider}")

    if args.update:
        from sakha.updater import summary as update_summary

        print(update_summary())
        return 0

    if args.usage:
        from sakha import usage

        print(usage.report())
        return 0

    if args.upgrade:
        from sakha.upgrader import upgrade

        result = upgrade(auto_install=True)
        for key, value in result.items():
            print(f"{key}: {value}")
        return 0

    if args.logs:
        log_path = app_dir() / "crash.log"
        if not log_path.exists():
            print("kono crash log nei - sob thik ache")
            return 0
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-40:]
        print("\n".join(lines))
        return 0

    if args.check:
        return _check(cfg)

    if args.ask:
        cfg, mem, _, llm = _bootstrap(cfg)
        from sakha.agent import Agent

        agent = Agent(cfg, mem, notify=lambda m: print(f"  [{m}]"), confirm=_terminal_confirm, llm=llm)

        def on_text(chunk: str) -> None:
            sys.stdout.write(chunk)
            sys.stdout.flush()

        try:
            answer = agent.ask(args.ask, on_text=None if args.no_stream else on_text)
            if args.no_stream:
                print(answer)
            else:
                print()
        except Exception as exc:  # noqa: BLE001
            print(f"error: {exc}")
            return 1
        return 0

    # ---- normal GUI start ----
    cfg, mem, _, llm = _bootstrap(cfg)
    from sakha.agent import Agent
    from sakha.runtime import set_notifier
    from sakha.ui import BotUI

    ui = BotUI(cfg, mem, on_quit=mem.close)

    def _event(kind: str, payload: dict[str, Any]) -> None:
        if kind == "tool_start":
            ui.events.put(("tool", f"-> {payload.get('name')} ..."))
        elif kind == "tool_end":
            mark = "ok" if payload.get("ok") else ("declined" if payload.get("declined") else "failed")
            ui.events.put(("tool", f"{mark}: {payload.get('name')}"))

    agent = Agent(
        cfg,
        mem,
        notify=lambda m: ui.events.put(("status", m)),
        confirm=ui.ask_confirm,
        on_event=_event,
        llm=llm,
    )
    ui.set_agent(agent)
    set_notifier(lambda msg: _notify(msg))

    def _notify(msg: str) -> None:
        """Chat line plus a tray balloon, so a reminder finds you when the chat is closed."""
        ui.events.put(("bot", msg))
        try:
            ui.toast(msg[:180])
        except Exception:  # noqa: BLE001
            pass

    try:
        from sakha.runtime import set_ask

        set_ask(agent.ask)
    except Exception:  # noqa: BLE001
        pass

    # ---- is there a newer version? (once, in the background) ----
    if cfg.get("check_updates", True):
        def _update_notice() -> None:
            try:
                from sakha.upgrader import notice

                text = notice()
                if text:
                    ui.events.put(("bot", text))
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=_update_notice, daemon=True).start()

    # ---- scheduled jobs ----
    scheduler = None
    if cfg.get("scheduler_enabled", True):
        from sakha.scheduler import Scheduler

        def _on_fire(schedule: dict[str, Any]) -> None:
            ui.events.put(("status", f"scheduled: {schedule['title']}"))

            def run_job() -> None:
                if ui.busy:
                    ui.events.put(("bot", f"[schedule] {schedule['title']} skip holo - ekhon busy chilo"))
                    return
                ui.busy = True
                ui.events.put(("busy", True))
                try:
                    answer = agent.ask(schedule["prompt"])
                except Exception as exc:  # noqa: BLE001
                    answer = f"[schedule error] {exc}"
                finally:
                    ui.events.put(("busy", False))
                ui.events.put(("bot", f"[scheduled: {schedule['title']}]\n{answer}"))

            threading.Thread(target=run_job, daemon=True).start()

        scheduler = Scheduler(mem, _on_fire)
        scheduler.start()

    # ---- global hotkey ----
    hotkey_listener = None
    if cfg.get("hotkey_enabled", True):
        from sakha.hotkey import HotkeyListener

        hotkey_listener = HotkeyListener(cfg.get("hotkey") or "ctrl+alt+space",
                                         lambda: ui.events.put(("show_chat",)))
        if not hotkey_listener.start():
            ui.events.put(("status", f"hotkey nei: {hotkey_listener.error}"))

    # ---- folder watchers ----
    watcher = None
    if cfg.get("watcher_enabled", True):
        from pathlib import Path as _Path

        from sakha.watcher import Watcher

        def _on_new_file(rule: dict[str, Any], path: str) -> None:
            name = _Path(path).name
            # a document that lands in a watched folder goes into the local index
            if _Path(path).suffix.lower() in {'.pdf', '.docx', '.xlsx', '.pptx', '.txt', '.md', '.csv'}:
                def index_job() -> None:
                    try:
                        from sakha.indexer import get_index

                        get_index().add_file(_Path(path))
                    except Exception:  # noqa: BLE001
                        pass

                threading.Thread(target=index_job, daemon=True).start()
            ui.events.put(("status", f"watcher: {name}"))
            action = str(rule.get("action") or "").strip()

            if action.lower() == "sort":
                def sort_job() -> None:
                    try:
                        from sakha.tools.files import organize_folder

                        organize_folder(str(_Path(path).parent), dry_run=False)
                        ui.events.put(("bot", f"[watcher] {name} ke sajiye felechi"))
                    except Exception as exc:  # noqa: BLE001
                        ui.events.put(("bot", f"[watcher error] {exc}"))

                threading.Thread(target=sort_job, daemon=True).start()
                return

            prompt = f"{action}\n\nNotun file esheche: {path}"

            def job() -> None:
                if ui.busy:
                    ui.events.put(("bot", f"[watcher] {name} skip - busy chilo"))
                    return
                ui.busy = True
                ui.events.put(("busy", True))
                try:
                    answer = agent.ask(prompt)
                except Exception as exc:  # noqa: BLE001
                    answer = f"[watcher error] {exc}"
                finally:
                    ui.events.put(("busy", False))
                ui.events.put(("bot", f"[watcher: {name}]\n{answer}"))

            threading.Thread(target=job, daemon=True).start()

        watcher = Watcher(mem, _on_new_file)
        watcher.start()

    # ---- phone bridge (Telegram) ----
    bridge = None
    if cfg.get("bridge_enabled") and cfg.get("telegram_token"):
        from sakha.bridge import TelegramBridge

        def _from_phone(text: str) -> str:
            if ui.busy:
                return "Ekhon ekta kaj cholche, ektu pore pathao."
            ui.busy = True
            ui.events.put(("busy", True))
            try:
                answer = agent.ask(text)
            except Exception as exc:  # noqa: BLE001
                answer = f"[error] {exc}"
            finally:
                ui.events.put(("busy", False))
            ui.events.put(("bot", f"[phone] {text}\n{answer}"))
            return answer

        bridge = TelegramBridge(cfg.get("telegram_token"), cfg.get("telegram_chat_id"),
                                 _from_phone)
        if not bridge.start():
            ui.events.put(("status", f"telegram: {bridge.last_error}"))

    def _cleanup() -> None:
        if scheduler is not None:
            scheduler.stop()
        if watcher is not None:
            watcher.stop()
        if bridge is not None:
            bridge.stop()
        if hotkey_listener is not None:
            hotkey_listener.stop()
        try:
            from sakha import usage

            usage.flush_to(mem)
        except Exception:  # noqa: BLE001
            pass
        try:
            from sakha.tools import browser

            browser.browser_close()
        except Exception:  # noqa: BLE001
            pass

    original_quit = ui.quit

    def quit_and_cleanup() -> None:
        _cleanup()
        original_quit()

    ui.quit = quit_and_cleanup  # type: ignore[method-assign]

    if not cfg.get("gemini_api_key"):
        ui.show_chat()  # the setup wizard opens by itself

    ui.run()
    return 0


def _terminal_confirm(prompt: str) -> bool:
    print("\n--- confirmation needed ---")
    print(prompt)
    return input("chalao? [y/N] ").strip().lower() in {"y", "yes", "h", "haan"}


def _check(cfg: dict[str, Any]) -> int:
    from sakha import __version__
    from sakha.config import app_dir

    print(f"sakha {__version__}")
    ok = True

    print(f"  python      : {sys.version.split()[0]}")
    print(f"  config      : {app_dir() / 'config.json'}")
    print(f"  workspace   : {cfg.get('workspace_dir')}")

    print(f"  gemini key  : {'set' if cfg.get('gemini_api_key') else 'not set (optional if Ollama works)'}")
    print(f"  provider    : {cfg.get('llm_provider') or 'auto'}")
    print(f"  fast mode   : {'on' if cfg.get('fast_mode', True) else 'off'} (lite model under {cfg.get('fast_max_chars')} chars)")
    try:
        from sakha.hotkey import available as hotkey_available

        hot_ok, hot_why = hotkey_available()
        print(f"  hotkey      : {cfg.get('hotkey') or 'ctrl+alt+space'} "
              f"({'ok' if hot_ok else hot_why})")
    except Exception as exc:  # noqa: BLE001
        print(f"  hotkey      : FAIL {exc}")

    try:
        from sakha import usage

        used = usage.snapshot()
        print(f"  usage       : {used['llm_calls']} model calls, {used['tool_calls']} tool calls, "
              f"~{used['tokens_estimate']} tokens (ei session)")
    except Exception:  # noqa: BLE001
        pass

    try:
        from sakha.memory import Memory

        probe_mem = Memory()
        jobs = probe_mem.list_schedules()
        print(f"  schedules   : {len(jobs)} ta job" + (f" (prothom: {jobs[0]['time']} {jobs[0]['title']})" if jobs else ""))
        probe_mem.close()
    except Exception as exc:  # noqa: BLE001
        print(f"  schedules   : FAIL {exc}")
    try:
        from sakha.memory import Memory

        probe_mem = Memory()
        print(f"  memory      : {probe_mem.count_messages()} messages, "
              f"{'summary ok' if probe_mem.latest_summary() else 'no summary yet'}")
        probe_mem.close()
    except Exception as exc:  # noqa: BLE001
        print(f"  memory      : FAIL {exc}")

    try:
        from sakha.llm import LLM

        probe = LLM(cfg)
        status = probe.status()
        print(f"  ollama      : {status['ollama']['detail']}")
        print(f"  gemini      : {status['gemini']['detail']}")
        print(f"  order       : {' -> '.join(status['active_order'])}")
        if not status["gemini"]["ready"] and not status["ollama"]["ready"]:
            ok = False
    except Exception as exc:  # noqa: BLE001
        print(f"  provider    : FAIL {exc}")
        ok = False

    for label, module, hint in (
        ("pymupdf     ", "fitz", "pip install pymupdf"),
        ("docx        ", "docx", "pip install python-docx"),
        ("openpyxl    ", "openpyxl", "pip install openpyxl"),
        ("pptx        ", "pptx", "pip install python-pptx"),
        ("pyautogui   ", "pyautogui", "pip install pyautogui"),
    ):
        try:
            __import__(module)
            print(f"  {label}: ok")
        except Exception:  # noqa: BLE001
            print(f"  {label}: not installed ({hint})")

    try:
        import tkinter  # noqa: F401

        print("  tkinter     : ok")
    except ImportError:
        print("  tkinter     : MISSING (Linux: sudo apt install python3-tk)")
        ok = False

    try:
        import playwright  # noqa: F401

        print("  playwright  : ok")
    except ImportError:
        print("  playwright  : MISSING (pip install playwright && playwright install chromium)")
        ok = False

    try:
        import pystray  # noqa: F401
        from PIL import Image  # noqa: F401

        print("  tray icon   : ok")
    except ImportError:
        print("  tray icon   : MISSING (pip install pystray Pillow) - bot still works without it")

    try:
        import googleapiclient  # noqa: F401

        print("  google drive: ok")
    except ImportError:
        print("  google drive: not installed (pip install 'sakha[drive]') - optional")

    print(f"  github token: {'set' if cfg.get('github_token') else 'not set (optional)'}")
    print(f"  plugins dir : {cfg.get('plugins_dir')}")

    print("\nREADY" if ok else "\nSETUP INCOMPLETE")
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        raise SystemExit(1)
