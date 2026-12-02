# Changelog

## 4.0.0 — it can see, read and act

### Added
- **Ollama engine** (local, no key, CPU or GPU) next to Gemini, with `auto` mode:
  local model first, cloud as fallback. Retries, timeouts and clear errors so a dead
  engine never freezes the app.
- **Vision**: `look_at_image`, `screen_and_ask` and a **Screen** button in the chat
  that attaches a screenshot to your next question.
- **Read any document**: `read_file` for PDF / Word / Excel / PowerPoint / CSV / code,
  `ocr_pdf` for scanned pages, `file_summary` for a quick overview.
- **Make PDFs**: `make_pdf` (markdown to A4), `table_to_pdf` (bordered table),
  `images_to_pdf` (screenshots to PDF), `pdf_info`. Unicode font auto-picked so
  Bengali/Hindi text renders.
- **Desktop control**: `desktop_action` (move/click/double/right/drag/scroll/type/
  hotkey/press/wait), `list_windows`, `focus_window`, `screen_size`, `desktop_status`.
  Non-ASCII typing goes through the clipboard, so Bengali input works in any app.
- Settings: provider picker, Ollama address + model, desktop-control switches.
- 14 new tools (72 total).

### Changed
- `Agent` is provider agnostic: a neutral message format, so adding a third engine
  means one class in `llm.py`.
- `sakha --check` now reports Ollama reachability, the active provider order and every
  optional library.
- Requires `pymupdf`, `python-docx`, `openpyxl`, `python-pptx`, `pyautogui`.

## 3.0.0 — new name: Sakha

- The project is now **Sakha** (সখা, "companion") — package `sakha`, command
  `sakha`, config in `%APPDATA%\sakha`, workspace `~/Sakha`, repo `sakha`.
- Everything from 2.0.0 comes along unchanged: 58 tools, setup wizard, live tool
  feed, Stop button, activity log, tabbed settings, Bengali UI, model fallback.
- `github_push_files` now works on a **brand new empty repo** (the first file is
  written without a branch so the default branch gets created).
- `publish.py` asks for the token interactively and prints the target URL.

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
- `build_exe.bat` — build a single `sakha.exe` with PyInstaller.
- `docs/PLAN.md` roadmap, `tests/ui_test.py` (headless UI test).

### Changed
- Gemini calls **retry with exponential backoff** and **fall back through models**
  when the free tier rate-limits you (429) or a model is unavailable (404).
- `Agent` emits `tool_start` / `tool_end` events and supports `cancel()`.
- `sakha --check` now lists exactly what is missing.
- The chat window is wider, resizable and remembers nothing yet (see v2.1).

### Fixed
- `sakha --check` crashed with `NameError: app_dir` (v1.1.0 regression).
- Destructive confirmation dialog could open behind a hidden chat window.

## 1.1.0 — installable and customizable

- `pip install sakha` with the `sakha` command, `python -m sakha`,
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
- Keys stored locally in `%APPDATA%\sakha\config.json`.
