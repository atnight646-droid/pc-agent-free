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

from pc_agent.config import load_config  # noqa: E402
from pc_agent.memory import Memory  # noqa: E402
from pc_agent.runtime import Runtime, set_runtime  # noqa: E402

failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'  ' + detail if detail else ''}")
    if not ok:
        failures.append(name)


def main() -> int:
    cfg = load_config()
    tmp = Path(tempfile.mkdtemp(prefix="pcagent-test-"))
    mem = Memory(tmp / "memory.db")
    set_runtime(Runtime(cfg, mem))

    from pc_agent import tools  # noqa: F401
    from pc_agent.tools import code, files, memtools
    from pc_agent.tools.registry import REGISTRY, declarations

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
    from pc_agent.agent import Agent

    cfg["gemini_api_key"] = "test-key"
    steps = {"n": 0}

    def fake_generate(contents, tools=None, system=None, temperature=0.4):
        steps["n"] += 1
        if steps["n"] == 1:
            return {"candidates": [{"content": {"parts": [{"functionCall": {
                "name": "memory_save", "args": {"key": "city", "value": "Kolkata"}}}]}}]}
        return {"candidates": [{"content": {"parts": [{"text": "Mone rakhlam."}]}}]}

    agent = Agent(cfg, mem, confirm=lambda _p: True)
    agent.gemini.generate = fake_generate
    answer = agent.ask("amar city mone rakho")
    check("agent runs a tool then answers", answer == "Mone rakhlam.")
    check("tool call reached memory", memtools.memory_get("city")["value"] == "Kolkata")

    # 6. destructive confirmation is respected
    steps["n"] = 0
    blocked = Agent(cfg, mem, confirm=lambda _p: False)

    def fake_delete(contents, tools=None, system=None, temperature=0.4):
        steps["n"] += 1
        if steps["n"] == 1:
            return {"candidates": [{"content": {"parts": [{"functionCall": {
                "name": "clean_recycle_bin", "args": {}}}]}}]}
        return {"candidates": [{"content": {"parts": [{"text": "cancel"}]}}]}

    blocked.gemini.generate = fake_delete
    check("declined destructive tool is skipped", blocked.ask("trash khali koro") == "cancel")

    # 7. plugins
    plug_dir = tmp / "plugins"
    plug_dir.mkdir()
    (plug_dir / "example.py").write_text(
        "from pc_agent.tools.registry import OBJ, tool\n"
        "@tool('plug_echo', 'echo back', OBJ({'text': {'type': 'STRING'}}))\n"
        "def plug_echo(text):\n    return {'echo': text}\n",
        encoding="utf-8",
    )
    from pc_agent.plugins import load_plugins

    before = len(REGISTRY)
    load_plugins(plug_dir)
    check("plugin tool registered", "plug_echo" in REGISTRY and len(REGISTRY) == before + 1)

    # 8. extra tools
    from pc_agent.tools import extra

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
    from pc_agent.i18n import THEME_PRESETS, examples, make_t

    check("i18n english", make_t("en")("send") == "Send")
    check("i18n bengali", make_t("bn")("send") == "Pathao")
    check("i18n falls back", make_t("xx")("send") == "Send")
    check("example prompts", len(examples("en")) >= 4)
    check("theme presets", len(THEME_PRESETS) >= 3)

    from pc_agent.llm import Gemini, GeminiError

    try:
        Gemini("", "gemini-2.5-flash").generate([{"role": "user", "parts": [{"text": "hi"}]}])
        raised = False
    except GeminiError:
        raised = True
    check("missing key raises GeminiError", raised)
    chain = Gemini("k", "custom-model")._models()
    check("model fallback chain", chain[0] == "custom-model" and len(chain) >= 3, str(chain[:3]))

    # 10. agent events + cancel
    seen: list[str] = []
    steps["n"] = 0
    ev_agent = Agent(cfg, mem, on_event=lambda kind, _p: seen.append(kind))
    ev_agent.gemini.generate = fake_generate
    ev_agent.ask("events test")
    check("tool events emitted", "tool_start" in seen and "tool_end" in seen, str(seen))

    cancel_agent = Agent(cfg, mem)
    cancel_agent.cancel()
    check("cancel flag sets", cancel_agent.cancelled is True)

    # 11. pushing to a brand new (empty) repo: first file must omit "branch"
    from pc_agent.tools import github as gh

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

    print()
    if failures:
        print(f"{len(failures)} FAILED: {', '.join(failures)}")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
