# Changelog

## 2.0.0 — advanced + friendlier

### Added
- **Setup wizard** on first run: paste the Gemini key, test it, start.
- **Live tool feed** in the chat window — every tool call is shown as it happens.
- **Stop** button and `Esc` to cancel a running request.
- **Example chips** — eight ready prompts you can tap.
- **Activity window** — the last 40 tool calls with arguments and results.
- **Tabbed settings**: Keys / Behaviour / Look / Advanced, with a colour picker,
  four theme presets, language switch, "open config folder", "clear chat history".
- **Bengali UI** option (`ui_language: "bn"`) for the app's own labels.
- 15 new tools (58 total):
  `search_files`, `file_info`, `zip_folder`, `unzip`, `open_path`,
  `clipboard_get`, `clipboard_set`, `screenshot_screen`,
  `set_reminder`, `list_reminders`, `cancel_reminders`,
  `winget_search`, `winget_install`, `winget_uninstall`, `winget_upgrade_all`.
- `build_exe.bat` — build a single `pc-agent.exe` with PyInstaller.
- `docs/PLAN.md` roadmap, `tests/ui_test.py` (headless UI test).

### Changed
- Gemini calls **retry with exponential backoff** and **fall back through models**
  when the free tier rate-limits you (429) or a model is unavailable (404).
- `Agent` emits `tool_start` / `tool_end` events and supports `cancel()`.
- `pc-agent --check` now lists exactly what is missing.
- The chat window is wider, resizable and remembers nothing yet (see v2.1).

### Fixed
- `pc-agent --check` crashed with `NameError: app_dir` (v1.1.0 regression).
- Destructive confirmation dialog could open behind a hidden chat window.

## 1.1.0 — installable and customizable

- `pip install pc-agent` with the `pc-agent` command, `python -m pc_agent`,
  `pyproject.toml`, MIT licence, CI on Python 3.10–3.12.
- Plugin system: drop a `.py` file in the plugins folder to add tools.
- Persona, bot name and full colour theme in the config / settings.
- `docs/CUSTOMIZE.md`, `examples/plugins/hello_tool.py`, `tests/smoke_test.py`.
- `publish.py` / `publish.bat` to publish the project to your own GitHub repo.

## 1.0.0 — first release

- Floating always-on-top bot + tray icon + chat window.
- 43 tools: files, cleanup, apps, Chrome/Playwright, YouTube, online compiler,
  local code runner, GitHub, Google Drive, local SQLite memory.
- Confirmation dialog for every destructive action, dry-run first.
- Keys stored locally in `%APPDATA%\pc-agent\config.json`.
