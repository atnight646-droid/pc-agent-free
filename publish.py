"""Publish this project to your own GitHub repo, with your own token.

Usage:
    python publish.py                # publishes to a public repo called "pc-agent"
    python publish.py my-repo-name   # or any other name

The token is read from the PC Agent settings (%APPDATA%\\pc-agent\\config.json).
Put it there once (Settings -> GitHub token) or set the GITHUB_TOKEN env var.
Nothing is uploaded anywhere except github.com.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKIP_DIRS = {".git", "__pycache__", "browser-profile", "screenshots", ".venv", "venv", ".idea", ".vscode"}
SKIP_NAMES = {"config.json", "memory.db", "drive-token.json", "credentials.json", "token.json"}

DESCRIPTION = (
    "Local Gemini-powered desktop assistant for Windows: floating bot, Chrome control, "
    "file cleanup, app manager, Google Drive and GitHub tools"
)


def collect_files() -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if path.name in SKIP_NAMES or path.suffix == ".pyc":
            continue
        out.append({"path": rel.as_posix(), "content": path.read_text(encoding="utf-8", errors="replace")})
    return out


class _DummyMemory:
    def log_action(self, *args, **kwargs) -> None:  # pragma: no cover
        pass


def main() -> int:
    sys.path.insert(0, str(ROOT))
    from pc_agent.config import load_config
    from pc_agent.runtime import Runtime, set_runtime
    from pc_agent.tools import github as gh

    repo = sys.argv[1] if len(sys.argv) > 1 else "pc-agent"
    cfg = load_config()
    if os.environ.get("GITHUB_TOKEN"):
        cfg["github_token"] = os.environ["GITHUB_TOKEN"]
    if not cfg.get("github_token"):
        print("GitHub token nei - ekhoni dite paro (kothao save hobe na jodi na bolo).")
        print("Token banao: github.com/settings/tokens -> Generate new token (classic) -> scope: repo")
        try:
            import getpass

            token = getpass.getpass("GitHub token (type koro, screen e dekhbe na): ").strip()
        except (EOFError, KeyboardInterrupt):
            token = ""
        if not token:
            print("\nToken chara repo banano jabe na. Abar chesta koro: python publish.py")
            return 1
        cfg["github_token"] = token
        if input("Token ta config e save kore rakhbo? [y/N] ").strip().lower() in {"y", "yes"}:
            from pc_agent.config import save_config

            save_config(cfg)
            print("Save hoye geche - porer bar ar dite hobe na.")

    set_runtime(Runtime(cfg, _DummyMemory()))

    who = gh.github_whoami()
    print(f"Logged in as {who['login']}")
    print(f"Target     : https://github.com/{who['login']}/{repo}")

    try:
        created = gh.github_create_repo(repo, description=DESCRIPTION, private=False, auto_init=True)
        print(f"Repo banano holo: {created['url']}  (public={not created['private']})")
    except RuntimeError as exc:
        if "already exists" in str(exc).lower() or "name already exists" in str(exc).lower():
            print(f"Repo '{repo}' age thekei ache, okhanei push korchi.")
        else:
            raise

    files = collect_files()
    print(f"{len(files)} ta file push hocche...")
    result = gh.github_push_files(repo, files, message="PC Agent 2.0.0")
    print("Done:", result["url"])
    print("Branch:", result["branch"], "| files:", len(result["files_written"]))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"\nFail holo: {exc}")
        raise SystemExit(1)
