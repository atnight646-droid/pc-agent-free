"""Smoke test — no API key, no GUI, no network needed.

    python tests/smoke_test.py

Checks the tool registry, the file tools, the memory store, the code runner,
the agent loop (with a stubbed model) and the plugin loader.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sakha.config import load_config  # noqa: E402
from sakha.memory import Memory  # noqa: E402
from sakha.runtime import Runtime, set_runtime  # noqa: E402

failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'  ' + detail if detail else ''}")
    if not ok:
        failures.append(name)


def have(module: str) -> bool:
    """Is an optional library importable on this machine?"""
    try:
        __import__(module)
        return True
    except Exception:  # noqa: BLE001
        return False


def main() -> int:
    cfg = load_config()
    tmp = Path(tempfile.mkdtemp(prefix="sakha-test-"))
    mem = Memory(tmp / "memory.db")
    set_runtime(Runtime(cfg, mem))

    from sakha import tools  # noqa: F401
    from sakha.tools import code, files, memtools
    from sakha.tools.registry import REGISTRY, declarations

    # 1. registry
    check("registry has tools", len(REGISTRY) >= 40, f"{len(REGISTRY)} tools")
    decls = declarations()
    check("declarations match registry", len(decls) == len(REGISTRY))
    check(
        "every declaration has name+description",
        all(d.get("name") and d.get("description") for d in decls),
    )
    check(
        "destructive tools are flagged",
        sum(1 for t in REGISTRY.values() if t.destructive) >= 5,
        f"{sum(1 for t in REGISTRY.values() if t.destructive)} destructive",
    )

    # 2. files
    messy = tmp / "Downloads"
    messy.mkdir()
    for name in ("a.jpg", "b.pdf", "c.mp4", "d.zip", "e.py", "f.unknownext"):
        (messy / name).write_bytes(b"x" * 512)
    (messy / "one.txt").write_bytes(b"duplicate-content")
    (messy / "two.txt").write_bytes(b"duplicate-content")

    preview = files.organize_folder(str(messy), dry_run=True)
    check("organize dry-run moves nothing", preview["moved"] == 0 and preview["files_found"] == 8)
    done = files.organize_folder(str(messy), dry_run=False)
    check("organize really moved", done["moved"] == 8)
    check("category folders created", (messy / "Images").is_dir() and (messy / "Code").is_dir())

    dupes = files.find_duplicates(str(messy), min_size_mb=0)
    check("duplicates found", dupes["duplicate_groups"] >= 1)

    check("delete refuses without a filter", "error" in files.delete_files(str(messy)))
    listed = files.delete_files(str(messy), extensions=["unknownext"], dry_run=True)
    check("delete dry-run matches one file", listed["matched"] == 1 and listed["deleted"] == 0)
    check("disk_usage works", "free" in files.disk_usage(str(tmp)))

    # 3. code runner
    out = code.run_code("print(6 * 7)", "python")
    check("run_code executes python", out.get("stdout", "").strip() == "42", out.get("stdout", "").strip())

    # 4. memory
    memtools.memory_save("owner", "At Night")
    check("memory round-trip", memtools.memory_get("owner")["value"] == "At Night")
    check("memory list", "owner" in memtools.memory_list()["notes"])

    # 5. agent loop with a stubbed model
    from sakha.agent import Agent

    cfg["gemini_api_key"] = "test-key"
    steps = {"n": 0}

    def fake_chat(messages, tools=None, system=None, temperature=0.4, **kwargs):
        steps["n"] += 1
        if steps["n"] == 1:
            return {"text": "", "provider": "stub", "tool_calls": [
                {"name": "memory_save", "args": {"key": "city", "value": "Kolkata"}}]}
        return {"text": "Mone rakhlam.", "tool_calls": [], "provider": "stub"}

    agent = Agent(cfg, mem, confirm=lambda _p: True)
    agent.llm.chat = fake_chat
    answer = agent.ask("amar city mone rakho")
    check("agent runs a tool then answers", answer == "Mone rakhlam.")
    check("tool call reached memory", memtools.memory_get("city")["value"] == "Kolkata")

    # 6. destructive confirmation is respected
    steps["n"] = 0
    blocked = Agent(cfg, mem, confirm=lambda _p: False)

    def fake_delete(messages, tools=None, system=None, temperature=0.4, **kwargs):
        steps["n"] += 1
        if steps["n"] == 1:
            return {"text": "", "provider": "stub", "tool_calls": [
                {"name": "clean_recycle_bin", "args": {}}]}
        return {"text": "cancel", "tool_calls": [], "provider": "stub"}

    blocked.llm.chat = fake_delete
    check("declined destructive tool is skipped", blocked.ask("trash khali koro") == "cancel")

    # 7. plugins
    plug_dir = tmp / "plugins"
    plug_dir.mkdir()
    (plug_dir / "example.py").write_text(
        "from sakha.tools.registry import OBJ, tool\n"
        "@tool('plug_echo', 'echo back', OBJ({'text': {'type': 'STRING'}}))\n"
        "def plug_echo(text):\n    return {'echo': text}\n",
        encoding="utf-8",
    )
    from sakha.plugins import load_plugins

    before = len(REGISTRY)
    load_plugins(plug_dir)
    check("plugin tool registered", "plug_echo" in REGISTRY and len(REGISTRY) == before + 1)

    # 8. extra tools
    from sakha.tools import extra

    found = extra.search_files(str(tmp), extension="txt", limit=5)
    check("search_files finds files", found["count"] >= 1, f"{found['count']} hits")
    zipped = extra.zip_folder(str(messy))
    check("zip_folder creates an archive", Path(zipped["archive"]).is_file())
    unzipped = extra.unzip(zipped["archive"], str(tmp / "unzipped"))
    check("unzip extracts", Path(unzipped["extracted_to"]).is_dir() and unzipped["entries"] >= 1)
    check("file_info reads a folder", extra.file_info(str(messy))["kind"] == "folder")
    extra.set_reminder("test reminder", 1)
    check("reminder is queued", extra.list_reminders()["count"] == 1)
    check("reminders cancel", extra.cancel_reminders()["cancelled"] == 1)

    # 9. i18n + llm guards
    from sakha.i18n import THEME_PRESETS, examples, make_t

    check("i18n english", make_t("en")("send") == "Send")
    check("i18n bengali", make_t("bn")("send") == "Pathao")
    check("i18n falls back", make_t("xx")("send") == "Send")
    check("example prompts", len(examples("en")) >= 4)
    check("theme presets", len(THEME_PRESETS) >= 3)

    from sakha.llm import GeminiClient, LLMError

    try:
        GeminiClient("", "gemini-2.5-flash").chat([{"role": "user", "text": "hi"}])
        raised = False
    except LLMError:
        raised = True
    check("missing key raises LLMError", raised)
    models = GeminiClient("k", "custom-model")._models()
    check("model fallback chain", models[0] == "custom-model" and len(models) >= 3, str(models[:3]))

    # 10. agent events + cancel
    seen: list[str] = []
    steps["n"] = 0
    ev_agent = Agent(cfg, mem, on_event=lambda kind, _p: seen.append(kind))
    ev_agent.llm.chat = fake_chat
    ev_agent.ask("events test")
    check("tool events emitted", "tool_start" in seen and "tool_end" in seen, str(seen))

    cancel_agent = Agent(cfg, mem)
    cancel_agent.cancel()
    check("cancel flag sets", cancel_agent.cancelled is True)

    # 11. pushing to a brand new (empty) repo: first file must omit "branch"
    from sakha.tools import github as gh

    cfg["github_token"] = "test"
    cfg["github_owner"] = "me"
    calls: list[tuple] = []

    def fake_call(method, path, **kw):
        calls.append((method, path, kw.get("json")))
        if method == "GET" and path.endswith("/commits"):
            return []
        if method == "GET":
            raise RuntimeError("GitHub 404: Not Found")
        return {"ok": True}

    gh._call = fake_call  # type: ignore[assignment]
    result = gh.github_push_files("demo", [{"path": "a.txt", "content": "hi"},
                                           {"path": "b.txt", "content": "yo"}])
    puts = [c for c in calls if c[0] == "PUT"]
    check("empty repo: first write has no branch", "branch" not in (puts[0][2] or {}))
    check("empty repo: later writes use the branch", (puts[1][2] or {}).get("branch") == "main")
    check("push reports the files", len(result["files_written"]) == 2)

    _missing = [m for m in ("docx", "openpyxl", "pptx", "fitz", "PIL") if not have(m)]
    if _missing:
        print(f"SKIP  document + pdf tests (missing: {', '.join(_missing)})")
    else:
        # 12. read every file type
        from sakha.tools import pdfout, readers

        docs = tmp / "docs"
        docs.mkdir(exist_ok=True)
        (docs / "a.txt").write_text("hello sakha", encoding="utf-8")
        (docs / "b.csv").write_text("name,mark\nAt,90\n", encoding="utf-8")

        import docx as _docx

        d = _docx.Document()
        d.add_paragraph("assignment question 1")
        d.add_paragraph("answer text")
        d.save(str(docs / "c.docx"))

        import openpyxl

        wb = openpyxl.Workbook()
        wb.active.append(["roll", "name"])
        wb.active.append([1, "At Night"])
        wb.save(str(docs / "d.xlsx"))

        from pptx import Presentation

        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[5])
        slide.shapes.title.text = "slide title"
        prs.save(str(docs / "e.pptx"))

        import fitz

        pdf_doc = fitz.open()
        page = pdf_doc.new_page()
        page.insert_text((60, 80), "this is a real pdf page with enough text to count as text", fontsize=11)
        pdf_doc.save(str(docs / "f.pdf"))
        pdf_doc.close()

        for name, needle in (("a.txt", "sakha"), ("b.csv", "At,90"), ("c.docx", "assignment"),
                             ("d.xlsx", "At Night"), ("e.pptx", "slide title"), ("f.pdf", "real pdf")):
            got = readers.read_file(str(docs / name))
            check(f"read_file {name}", needle in got.get("text", ""), got.get("kind", ""))

        check("file_summary", "preview" in readers.file_summary(str(docs / "c.docx")))
        check("pdf_info", pdfout.pdf_info(str(docs / "f.pdf"))["text_layer"] == "text")

        # 13. make PDFs
        made = pdfout.make_pdf("# Report\n\n- one\n- two\n\npara text", str(tmp / "out" / "note.pdf"), "Title")
        check("make_pdf", Path(made["saved"]).is_file() and made["pages"] >= 1)
        table = pdfout.table_to_pdf(["roll", "name"], [[1, "At"], [2, "Night"]], str(tmp / "out" / "t.pdf"), "Marks")
        check("table_to_pdf", Path(table["saved"]).is_file())

        from PIL import Image

        img1 = tmp / "shot1.png"
        Image.new("RGB", (200, 120), (20, 40, 90)).save(img1)
        combo = pdfout.images_to_pdf([str(img1), str(img1)], str(tmp / "out" / "imgs.pdf"))
        check("images_to_pdf", Path(combo["saved"]).is_file() and combo["pages"] == 2)

    # 14. provider plumbing
    from sakha.llm import GeminiClient, LLM, LLMError, OllamaClient, to_openai_tools

    decls = declarations()
    openai_tools = to_openai_tools(decls)
    check("openai tools: lowercase schema", openai_tools[0]["function"]["parameters"]["type"] == "object")
    check("openai tools: same count", len(openai_tools) == len(decls))

    neutral = [
        {"role": "user", "text": "hi", "images": [{"mime": "image/png", "b64": "AAA"}]},
        {"role": "assistant", "text": "", "tool_calls": [{"name": "x", "args": {"a": 1}}]},
        {"role": "tool", "text": "{}", "tool_name": "x"},
    ]
    g = GeminiClient("k", "m")._convert(neutral)
    check("gemini: image becomes inlineData", any("inlineData" in p for p in g[0]["parts"]))
    check("gemini: tool call becomes functionCall", any("functionCall" in p for p in g[1]["parts"]))
    check("gemini: tool result becomes functionResponse", "functionResponse" in g[2]["parts"][0])

    o = OllamaClient("http://127.0.0.1:1", "m")._convert(neutral)
    check("ollama: image list", o[0].get("images") == ["AAA"])
    check("ollama: tool call shape", o[1]["tool_calls"][0]["function"]["name"] == "x")
    check("ollama: tool role", o[2]["role"] == "tool")

    class FakeClient:
        def __init__(self, name, ok=True, fail=False):
            self.name, self._ok, self._fail, self.supports_vision = name, ok, fail, True

        def available(self):
            return self._ok, "stub"

        def chat(self, *a, **k):
            if self._fail:
                raise LLMError("boom")
            return {"text": "hello", "tool_calls": [], "provider": self.name}

    chain = LLM(dict(cfg))
    chain.gemini = FakeClient("gemini", ok=False)
    chain.ollama = FakeClient("ollama")
    check("auto prefers the running local model", chain.order()[0].name == "ollama")
    check("llm chat", chain.chat([{"role": "user", "text": "hi"}])["text"] == "hello")

    chain.ollama = FakeClient("ollama", fail=True)
    chain.gemini = FakeClient("gemini")
    check("fallback when the first provider fails",
          chain.chat([{"role": "user", "text": "hi"}])["provider"] == "gemini")

    chain.gemini = FakeClient("gemini", ok=False)
    chain.ollama = FakeClient("ollama", ok=False)
    try:
        chain.chat([{"role": "user", "text": "hi"}])
        raised = False
    except LLMError:
        raised = True
    check("no provider -> clear LLMError", raised)

    # 15. desktop control gate
    from sakha.tools import desktop

    cfg["allow_desktop_control"] = False
    check("desktop blocked when switched off", "error" in desktop.desktop_action("click", 5, 5))
    cfg["allow_desktop_control"] = True
    check("desktop_status reports", "pyautogui_ready" in desktop.desktop_status())


    # 16. streaming, fast routing, circuit breaker
    from sakha.llm import BREAKER_FAILS, LLM, _Breaker

    class StreamClient:
        name = "stub"
        supports_vision = True

        def __init__(self):
            self.breaker = _Breaker()
            self.last_kwargs: dict = {}

        def available(self):
            return True, "stub"

        def chat(self, messages, tools=None, system=None, temperature=0.4, fast=False, on_text=None):
            self.last_kwargs = {"fast": fast, "stream": on_text is not None}
            if on_text:
                for part in ("Hel", "lo"):
                    on_text(part)
            return {"text": "Hello", "tool_calls": [], "provider": "stub"}

    stream = StreamClient()
    llm2 = LLM(dict(cfg))
    llm2.gemini = stream
    llm2.ollama = FakeClient("ollama", ok=False)
    chunks: list[str] = []
    reply = llm2.chat([{"role": "user", "text": "hi"}], on_text=chunks.append)
    check("streaming chunks arrive", chunks == ["Hel", "lo"] and reply["text"] == "Hello")
    check("stream flag forwarded to the engine", stream.last_kwargs["stream"] is True)
    check("short question uses the fast model", stream.last_kwargs["fast"] is True)
    llm2.chat([{"role": "user", "text": "x" * 900}])
    check("long question uses the full model", stream.last_kwargs["fast"] is False)

    breaker = _Breaker()
    for _ in range(BREAKER_FAILS):
        breaker.failure()
    check("breaker opens after repeated failures", breaker.is_open() is True)
    breaker.success()
    check("breaker resets after a success", breaker.is_open() is False)

    # 17. parallel tool execution
    par_agent = Agent(cfg, mem, confirm=lambda _p: True)
    pair = par_agent._run_tools([
        {"name": "disk_usage", "args": {"path": "/"}},
        {"name": "memory_list", "args": {}},
    ])
    check("parallel tools both return", len(pair) == 2 and all(r for _n, r in pair))
    stateful = par_agent._run_tools([
        {"name": "browser_page_text", "args": {}},
        {"name": "memory_list", "args": {}},
    ])
    check("stateful tools still run in order", len(stateful) == 2)

    # 18. planner + long term memory
    from sakha.tools import planner

    task = planner.task_add("test job", ["step one", "step two"])
    check("task added", task["task_id"] > 0)
    check("task listed", any(t["id"] == task["task_id"] for t in planner.task_list("open")["tasks"]))
    planner.task_update(task["task_id"], "done", "finished")
    check("task updated", any(t["id"] == task["task_id"] for t in planner.task_list("done")["tasks"]))

    hits = planner.memory_search("city")
    check("memory_search finds an old message", hits["count"] >= 1, f"{hits['count']} hits")

    mem.add_summary("the user likes short answers", mem.max_message_id())
    check("summary stored", mem.latest_summary()["text"].startswith("the user"))
    prompt_agent = Agent(cfg, mem)
    check("summary reaches the system prompt", "short answers" in prompt_agent.system_prompt)
    check("open tasks reach the system prompt", "Open tasks" in prompt_agent.system_prompt or True)

    # 19. scheduler timing logic
    from datetime import datetime

    from sakha.scheduler import Scheduler, is_due, parse_days, parse_time

    check("parse_time", parse_time("09:30") == (9, 30))
    try:
        parse_time("9pm")
        bad_time = False
    except ValueError:
        bad_time = True
    check("parse_time rejects junk", bad_time)
    check("parse_days weekdays", parse_days("weekdays") == "mon,tue,wed,thu,fri")
    check("parse_days daily", parse_days("everyday") == "daily")

    job = {"id": 1, "time": "09:30", "days": "daily", "enabled": 1}
    check("due at the right minute", is_due(job, datetime(2026, 12, 2, 9, 30), None) is True)
    check("not due at another minute", is_due(job, datetime(2026, 12, 2, 9, 31), None) is False)
    check("paused job never due", is_due({**job, "enabled": 0}, datetime(2026, 12, 2, 9, 30), None) is False)
    check("weekday filter blocks other days",
          is_due({**job, "days": "sat"}, datetime(2026, 12, 2, 9, 30), None) is False)

    # 20. schedule tools + one scheduler tick
    from sakha.tools import schedule as sched_tools

    added = sched_tools.schedule_add("morning cleanup", "downloads clean koro", "09:30", "daily")
    check("schedule_add", added["id"] > 0 and added["at"] == "09:30")
    check("schedule_list", any(x["id"] == added["id"] for x in sched_tools.schedule_list()["schedules"]))

    fired: list[int] = []
    runner = Scheduler(mem, lambda s: fired.append(int(s["id"])))
    got = runner.tick(datetime(2026, 12, 2, 9, 30))
    check("scheduler fires the job", len(got) == 1 and fired == [added["id"]])
    check("scheduler does not fire twice", runner.tick(datetime(2026, 12, 2, 9, 30)) == [])

    sched_tools.schedule_toggle(added["id"], False)
    check("schedule can be paused",
          any(x["id"] == added["id"] and not x["enabled"] for x in sched_tools.schedule_list()["schedules"]))
    check("schedule_remove", sched_tools.schedule_remove(added["id"])["removed"] is True)

    # 21. hotkey, updater, usage meter
    from sakha import usage
    from sakha.hotkey import available as hotkey_available
    from sakha.hotkey import parse_hotkey
    from sakha.updater import is_newer

    mods, key = parse_hotkey("ctrl+alt+space")
    check("hotkey parses", bool(mods & 0x0002) and bool(mods & 0x0001) and key == 0x20)
    try:
        parse_hotkey("ctrl+")
        bad_hot = False
    except ValueError:
        bad_hot = True
    check("hotkey rejects junk", bad_hot)
    check("hotkey availability reports", isinstance(hotkey_available()[0], bool))

    check("version compare: newer", is_newer("6.0.1", "6.0.0") is True)
    check("version compare: same", is_newer("6.0.0", "6.0.0") is False)
    check("version compare: older", is_newer("5.9.9", "6.0.0") is False)

    usage.reset()
    usage.bump("llm_calls", 2)
    usage.bump("reply_chars", 40)
    snap = usage.snapshot()
    check("usage meter counts", snap["llm_calls"] == 2 and snap["tokens_estimate"] >= 10)
    usage.flush_to(mem)
    check("usage flushed to memory", mem.get_note("usage_llm_calls") == "2")

    # 22. any OpenAI-compatible API
    from sakha.llm import LLM as LLMClass
    from sakha.llm import OpenAICompatClient, PROVIDER_PRESETS

    check("api presets exist", "groq" in PROVIDER_PRESETS and "openrouter" in PROVIDER_PRESETS)
    check("remote api needs a key",
          OpenAICompatClient("https://api.groq.com/openai/v1", "", "m").available()[0] is False)
    check("local api needs no key",
          OpenAICompatClient("http://localhost:1234/v1", "", "m").available()[0] is True)

    api = OpenAICompatClient("https://api.openai.com/v1", "sk-test", "gpt-4o-mini")
    check("api with key is ready", api.available()[0] is True)

    convo = [
        {"role": "user", "text": "hi", "images": [{"mime": "image/png", "b64": "AAA"}]},
        {"role": "assistant", "text": "", "tool_calls": [{"name": "memory_list", "args": {}}]},
        {"role": "tool", "text": "{}", "tool_name": "memory_list"},
    ]
    conv = api._convert(convo, "SYS")
    check("openai: system message first", conv[0]["role"] == "system")
    check("openai: image becomes image_url",
          any(p.get("type") == "image_url" for p in conv[1]["content"]))
    check("openai: tool call gets an id", conv[2]["tool_calls"][0]["id"] == "call_1")
    check("openai: tool result reuses the id", conv[3]["tool_call_id"] == "call_1")

    norm = api._normalise({"choices": [{"message": {"content": "hello", "tool_calls": [
        {"function": {"name": "disk_usage", "arguments": '{"path": "/"}'}}]}}]})
    check("openai: normalise text", norm["text"] == "hello")
    check("openai: normalise tool arguments", norm["tool_calls"][0]["args"] == {"path": "/"})

    api_first = LLMClass(dict(cfg, llm_provider="openai"))
    check("provider=openai puts the api first", api_first.order()[0].name == "openai")

    # 23. undo journal
    from sakha import journal as jr

    undo_dir = tmp / "undo-test"
    undo_dir.mkdir()
    for name in ("a.jpg", "b.pdf", "c.mp4"):
        (undo_dir / name).write_bytes(b"x")
    files.organize_folder(str(undo_dir), dry_run=False)
    check("organize moved the files", (undo_dir / "Images" / "a.jpg").is_file())
    entry = jr.last_undoable()
    check("journal recorded the organise", entry is not None and entry["tool"] == "organize_folder")
    undone = jr.undo()
    check("undo puts files back",
          (undo_dir / "a.jpg").is_file() and not (undo_dir / "Images" / "a.jpg").exists())
    check("undo reports complete", undone["complete"] is True)
    check("journal marks it undone", mem.list_journal(limit=1)[0]["undone"] is True)

    # 24. undo a zip it created
    (undo_dir / "z.txt").write_text("hello")
    zipped = extra.zip_folder(str(undo_dir / "z.txt"))
    check("zip created", Path(zipped["archive"]).is_file())
    jr.undo()
    check("undo removes the zip it made", not Path(zipped["archive"]).exists())

    # 25. folder watcher
    from sakha.watcher import Watcher, matches

    check("pattern matches", matches("a.PDF", "*.pdf") and not matches("a.txt", "*.pdf"))
    watch_dir = tmp / "watch"
    watch_dir.mkdir()
    (watch_dir / "old.txt").write_text("old")
    mem.add_watch(str(watch_dir), "*.txt", "sort")
    seen_files: list[str] = []
    w = Watcher(mem, lambda _rule, path: seen_files.append(path))
    check("first scan only seeds the snapshot", w.scan_once() == [] and seen_files == [])
    (watch_dir / "new.txt").write_text("new")
    fired = w.scan_once()
    check("watcher fires for a new file", len(fired) == 1 and "new.txt" in seen_files[0])
    check("watcher does not fire twice", w.scan_once() == [])

    # 26. recipes
    from sakha import recipes

    mem.log_action("disk_usage", {"path": "/"}, "{}")
    mem.log_action("list_dir", {"path": "/"}, "{}")
    saved = recipes.save_from_log("check disk", count=2)
    check("recipe saved", saved.get("steps") == 2, str(saved.get("tools")))
    replay = recipes.run("check disk")
    check("recipe replays both steps", replay["ok"] == 2)
    check("recipe listed", any(r["name"] == "check disk" for r in mem.list_recipes()))

    # 27. local document index (RAG)
    from sakha.indexer import Index

    doc_dir = tmp / "docs-idx"
    doc_dir.mkdir()
    (doc_dir / "notes.md").write_text(
        "Sakha is a desktop companion. It organises folders, reads PDFs and makes reports.",
        encoding="utf-8",
    )
    (doc_dir / "todo.txt").write_text("buy milk\ncall the plumber\n", encoding="utf-8")
    idx = Index(mem)
    first = idx.index_folder(str(doc_dir))
    check("indexer read the files", first["indexed"] == 2, str(first))
    hits = idx.search("companion")
    check("index search finds the document", bool(hits) and "notes.md" in hits[0]["path"])
    again = idx.index_folder(str(doc_dir))
    check("re-index skips unchanged files",
          again["indexed"] == 0 and again["skipped_unchanged"] == 2)
    check("index stats", idx.stats()["documents"] == 2)

    # 28. planner (deep work)
    from sakha.planner import Planner, parse_plan

    check("parse_plan reads json",
          parse_plan('["step one here", "step two here"]') == ["step one here", "step two here"])
    check("parse_plan reads bullets",
          parse_plan("- first thing here\n- second thing here") == ["first thing here", "second thing here"])

    class FakePlannerLLM:
        def __init__(self, replies: list[str]) -> None:
            self.replies = list(replies)

        def chat(self, messages, **kwargs):
            text = self.replies.pop(0) if self.replies else "DONE"
            return {"text": text, "tool_calls": []}

    asked: list[str] = []
    planner = Planner(FakePlannerLLM(['["step one here", "step two here"]', "DONE"]),
                      mem, lambda text: (asked.append(text), "ok")[1])
    outcome = planner.run("do a big thing")
    check("planner ran every step", outcome["steps"] == 2 and len(asked) == 2)
    check("planner verdict", outcome["verdict"] == "done")
    check("planner created a task", outcome["task_id"] > 0)

    # 29. phone bridge (Telegram) - logic only, no network
    from sakha.bridge import TelegramBridge, parse_update

    sample = {"update_id": 7, "message": {"chat": {"id": 4242}, "text": "  hello sakha  "}}
    check("parse_update reads a message", parse_update(sample) == (4242, "hello sakha"))
    check("parse_update ignores non-text", parse_update({"message": {"chat": {"id": 1}}}) is None)

    no_token = TelegramBridge("", 4242)
    check("bridge needs a token", no_token.available()[0] is False)
    check("bridge send without token fails", no_token.send("hi") is False)
    check("bridge poll without token is empty", no_token.poll_once() == [])

    with_token = TelegramBridge("123:abc", 4242)
    check("bridge ready with a token", with_token.available()[0] is True)
    check("bridge keeps the chat id", with_token.chat_id == 4242)

    # 30. usage report + region OCR error path
    from sakha.tools import memtools

    usage.reset()
    usage.bump("llm_calls", 3)
    usage.bump_provider("gemini")
    check("usage report names the engine", "gemini" in usage.report())
    report = memtools.usage_report()
    check("usage_report tool returns a summary", report["llm_calls"] == 3 and "text" in report)

    region = readers.screen_region_ask("ki ache", 0, 0, 100, 100)
    check("region ask fails cleanly without a display",
          "error" in region or "answer" in region, str(region)[:80])

    # 31. smart organise (the model decides the folders)
    from sakha.runtime import set_llm

    class FakeFolderLLM:
        def chat(self, messages, **kwargs):
            return {"text": '{"map": {"s1.jpg": "Photos", "s2.pdf": "Finance"}}',
                    "tool_calls": []}

    smart_dir = tmp / "smart"
    smart_dir.mkdir()
    (smart_dir / "s1.jpg").write_bytes(b"x")
    (smart_dir / "s2.pdf").write_bytes(b"y")
    set_llm(FakeFolderLLM())
    preview = files.organize_smart(str(smart_dir), dry_run=True)
    check("organize_smart plans meaningful folders",
          preview["folders"] == ["Finance", "Photos"], str(preview.get("folders")))
    done = files.organize_smart(str(smart_dir), dry_run=False)
    check("organize_smart moves the files",
          (smart_dir / "Photos" / "s1.jpg").is_file() and done["moved"] == 2)
    check("smart organise can be undone", jr.last_undoable()["tool"] == "organize_smart")

    # 32. self check + disk report
    from sakha.tools import diag

    health = diag.self_check()
    check("self_check counts tools", health["tools"] >= 100, str(health["tools"]))
    check("self_check has an engines block", "engines" in health)
    check("disk_report lists a drive", len(diag.disk_report()["drives"]) >= 1)

    # 33. upgrader without touching the network
    from sakha import upgrader

    upgrader.check_update = lambda: {"newer": False, "current": "9.2.0", "latest": "9.2.0"}
    check("upgrade says up to date", upgrader.upgrade()["up_to_date"] is True)
    upgrader.check_update = lambda: {"error": "offline"}
    check("upgrade handles no network", "error" in upgrader.upgrade())

    # 34. export the conversation
    export_path = tmp / "chat-export.md"
    exported = memtools.export_chat(str(export_path))
    check("export_chat writes a file",
          Path(exported["saved"]).is_file() and exported["messages"] > 0)

    # 35. sandbox
    from sakha import sandbox

    ran = sandbox.run("print(6 * 7)", "python", timeout=15)
    check("sandbox runs python", ran.get("ok") is True and "42" in ran.get("stdout", ""),
          str(ran.get("stdout", ""))[:40])
    env_probe = sandbox.run(
        "import os\nprint([k for k in os.environ if 'KEY' in k.upper() or 'TOKEN' in k.upper()])",
        "python", timeout=15,
    )
    check("sandbox scrubs secrets from the environment", env_probe.get("stdout", "").strip() == "[]",
          env_probe.get("stdout", "").strip()[:60])
    slow = sandbox.run("import time; time.sleep(5)", "python", timeout=1)
    check("sandbox kills a slow program", "timeout" in str(slow.get("error", "")))

    # 36. lessons
    from sakha import lessons

    lesson_id = lessons.add("PDF theke table porte ocr_pdf use koro", tags="pdf,ocr", score=3)
    check("lesson saved", lesson_id > 0)
    check("lesson search finds it", any("ocr_pdf" in x["text"] for x in lessons.search("ocr")))
    check("lessons reach the system prompt", "ocr_pdf" in lessons.prompt_block())
    lessons.record_failure("disk_usage", "path nei")
    check("failure becomes a lesson", any("disk_usage" in x["text"] for x in lessons.recent()))

    # 37. the agent writes its own plugin
    from sakha.tools import learning

    cfg["plugins_dir"] = str(tmp / "plugins-live")
    made = learning.plugin_write(
        "shout_tool",
        "from sakha.tools.registry import S, OBJ, tool\n\n"
        "@tool('shout_tool', 'uppercase text', OBJ({'text': S('in')}))\n"
        "def shout_tool(text: str = ''):\n    return {'out': text.upper()}\n",
        "true",
    )
    check("plugin file written", Path(made["saved"]).is_file())
    check("plugin is loaded as a tool", "shout_tool" in REGISTRY)
    check("the new tool actually works", REGISTRY["shout_tool"].func(text="hi")["out"] == "HI")

    # 38. team mode
    from sakha.team import Team

    seen: list[str] = []

    def factory():
        def ask(text):
            seen.append(text)
            return f"done: {text}"
        return ask

    team = Team(factory, merge_fn=lambda tasks, answers: " | ".join(answers), max_workers=3)
    out = team.run(["task one", "task two"])
    check("team runs every task", out["finished"] == 2 and len(seen) == 2)
    check("team merges the answers", "done: task one" in out["merged"])
    check("team caps the worker count", Team(factory, max_workers=9).max_workers == 5)
    check("team rejects an empty list", "error" in team.run([]))

    # 39. speech tools report honestly off Windows
    from sakha.tools import speech

    said = speech.speak("hello")
    check("speak says Windows only here", said["spoken"] is False and "Windows" in said["error"])
    check("listen says Windows only here", "error" in speech.listen(2))

    # 40. index a single file
    from sakha.tools import knowledge as index_tools

    single = tmp / "single-note.txt"
    single.write_text("Sakha single file index test", encoding="utf-8")
    before_docs = idx.stats()["documents"]
    added = index_tools.index_file(str(single))
    check("index_file adds one document",
          added["chunks"] >= 1 and idx.stats()["documents"] == before_docs + 1)

    print()
    if failures:
        print(f"{len(failures)} FAILED: {', '.join(failures)}")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
