# Changelog

## 11.1.0 - a team, a voice, and a live index

### Team mode
- `team_run` takes 2-5 independent jobs, gives each one its **own agent in its own
  thread**, then merges the answers into a single reply.
- Team workers run with confirmation turned off, so a parallel job can never delete or
  uninstall anything - those still go through the normal path where you are asked.

### Voice
- `speak` says a line out loud through the Windows speech engine (no extra package).
- `listen` grabs a few seconds of microphone and returns what it heard - best effort,
  Windows only, and it says so plainly when it cannot.

### The index follows you
- `index_file` adds a single file to the local document index.
- Anything that lands in a **watched folder** and is a document is indexed
  automatically, so `search_docs` already knows about it.

### Also
- 4 new tools (118 total).

## 11.0.0 - a sandbox, and it learns

### Sandbox
- `sandbox_run` executes code the model wrote in a **throwaway folder**: your real files
  are not there, the environment is scrubbed of anything named like a key or token, and
  there is a hard timeout plus capped output. On POSIX it also caps memory, CPU, file
  size and open files.
- `sandbox_check` proves the sandbox itself works.
- Honest limit: this is isolation, **not a virtual machine**. It keeps honest code honest;
  it is not a boundary for hostile code.

### It learns from its own work
- **Lessons**: every tool that fails writes one line of experience automatically
  ("disk_usage fail korechilo: path nei..."). `lesson_save` / `lesson_search` /
  `lesson_list` / `lesson_forget` manage them by hand.
- The best lessons are injected into the system prompt, so the same mistake is less
  likely next time. No training, no cloud - just a local table that grows.

### It can extend itself
- `plugin_write` writes a new tool into the plugins folder, checks the syntax and loads
  it immediately - the tool list grows without a restart.
- `plugin_reload` picks up a file you edited by hand, `plugin_template` gives a starter.

### Also
- 9 new tools (114 total).

## 10.0.0 - a bot with eyelids, and a page you can share

### The 3D bot
- The website now shows a real **3D robot head** (three.js): rounded head, antenna with a
  ball, side ears, and **eyelids that blink** - sometimes twice - and eyes that wink when
  you click it. The head turns towards your pointer and floats gently.
- If the CDN is unreachable, a matching 2D icon stays visible, so the page never looks
  broken.
- The **desktop bot** got the same face: rounded head, antenna, ears, and eyes that blink
  every few seconds (tkinter canvas, no dependency).

### The website footer
- Stable code links at the bottom: **GitHub repo**, **source folder**, **docs** and a
  direct **Download ZIP**. These do not depend on a release, so they keep working.

### Also
- `export_chat` - save the conversation as markdown (and optionally a PDF).
- 1 new tool (105 total).

## 9.2.0 - smarter sorting, health check, self upgrade

### Smart organise
- `organize_smart` asks the model to read the file names and group them into meaningful
  folders (Finance, Study, Photos, Client-A...) instead of plain extensions.
- Dry run first, and every move is written to the undo journal, so `undo_last` works.

### Health check
- `self_check` reports engines, index size, tasks, schedules, watchers, recipes, disk
  space, crash log and tool count in one go.
- `disk_report` lists free space per drive.

### Self upgrade
- `sakha --upgrade` checks GitHub, downloads the new `SakhaSetup.exe` into the app
  folder and (on Windows) starts it with `/SILENT`. Nothing installs without that command.
- On startup Sakha quietly checks once and says a newer version exists; turn it off with
  `check_updates: false`.

### Chat attachments
- New **File** button: pick any file and it is attached to the next message. Images go to
  the vision model, everything else is handed over as a path the agent can read.

### Also
- 3 new tools (104 total).

## 9.1.0 - phone bridge, usage meter, region OCR

### Talk to Sakha from your phone
- **Telegram bridge**: put a bot token (and once, your chat id) in Settings and the PC
  answers messages from your phone. Messages from other chat ids are ignored.
- `telegram_send` lets the agent push a message to your phone ("report ready").
- `telegram_status` shows whether it is configured.

### Usage meter
- Counts model calls, tool calls, approximate tokens and **which engine answered**.
- `sakha --usage` from the terminal, `usage_report` from the chat.

### Screen region OCR
- `screen_region_ask(x, y, width, height, question)` grabs only that part of the screen
  and asks the vision model about it - a table, a chart, an error box.

### Fixed
- `readers.screen_region_ask` was missing its `time` import (caught by the test suite).
- 4 new tools (101 total).

## 9.0.0 - reads your own files, and finishes big jobs

### Local document index (RAG)
- `index_folder` reads PDF, Word, Excel, PowerPoint, text and code into a local
  SQLite FTS5 index. Only new or changed files are re-read.
- `search_docs` returns the best chunks **with their file paths**, so answers can say
  where they came from. `index_stats`, `index_clear`.
- Fully offline: the text never leaves the machine, and the model only sees the
  chunks that matched.

### Deep work (planner)
- `deep_task` splits a big request into 3-6 steps, runs each one, keeps the task
  list up to date, then **verifies** the result and runs one fix step if something
  is missing.
- Nested agent turns are tracked, so a planned job does not spam the chat history.

### Smaller things
- Tray balloon notification for reminders and schedules, so a message finds you even
  with the chat window closed.
- 5 new tools (97 total).

## 8.0.0 - undo, watch, replay

### Undo (exact, not guessed)
- Every file change now records its **inverse operation** in a journal at the moment
  it runs: organise writes the move pairs, delete writes the Recycle Bin entries,
  zip writes the archive it created.
- `undo_last` reverses them, newest first: files move back to their old folder,
  deleted files come back from the Recycle Bin on Windows, a created zip is removed.
- `journal_list` shows what changed and whether it can still be undone. Anything
  that cannot be reversed is reported, never silently skipped.

### Folder watcher
- `watch_add(folder, pattern, action)` - when a new (or changed) file matches, Sakha
  does something: a plain instruction for the agent, or the built-in `sort`.
- Polling based (no extra dependency), first scan only seeds the snapshot, so turning
  a rule on never floods you with old files. `watch_list`, `watch_toggle`, `watch_remove`.

### Recipes (record once, replay)
- `recipe_save` turns your last few tool calls into a named recipe.
- `recipe_run(name, overrides)` replays it; `$path`-style placeholders get filled at
  replay time. Risky steps (delete/uninstall) are skipped unless `allow_risky`.
- `recipe_list`, `recipe_delete`.

### Also
- 10 new tools (92 total).
- Watcher runs in the background with the scheduler and hotkey; all three stop
  cleanly on quit.

## 7.0.0 - a real app, and any API you like

### Install like a normal app
- **`SakhaSetup.exe`** - download, double-click, Next, Install. No PowerShell, no
  Python, no terminal. Built automatically by GitHub Actions on every tag
  (`.github/workflows/build-installer.yml`, PyInstaller + Inno Setup).
- Installs per-user (no admin prompt), adds Start Menu + desktop shortcuts, and
  registers a real uninstaller in Apps & features.
- The website's main button now downloads that installer (`/setup`). The
  PowerShell one-liner and the ZIP are still there under "prefer the terminal".

### Bring your own API key
- New **`OpenAICompatClient`**: any service that speaks `/chat/completions` -
  OpenAI, Groq, OpenRouter, DeepSeek, Together, Mistral, LM Studio, vLLM,
  llama.cpp server. Tools, streaming and images all work.
- Presets fill the base URL and model for you; "custom" takes anything.
- `llm_provider` accepts `openai` (or `custom` / `any`), and the fallback order is
  now ollama -> gemini -> any-API in every combination.
- Settings has a new **Any API** block: preset, base URL, key, model.
- Gemini is still the free default, Ollama still needs no key at all.

## 6.0.0 - it works while you are away

### Added
- **Global hotkey**: `Ctrl+Alt+Space` opens the chat from anywhere in Windows
  (win32 `RegisterHotKey`, no extra dependency). Configurable, can be turned off.
- **Scheduled jobs**: "every morning at 09:00 clean my Downloads folder".
  `schedule_add`, `schedule_list`, `schedule_toggle`, `schedule_remove`, plus a
  background thread that fires them. A job never fires twice in the same minute,
  and it is skipped (not queued) if Sakha is busy.
- **Update checker**: `sakha --update` (and a `check_update` tool) compares your
  version with GitHub.
- **Crash log**: uncaught errors are written to `%APPDATA%\sakha\crash.log`;
  `sakha --logs` shows the last 40 lines. No more silent deaths.
- **Usage meter**: model calls, tool calls and an approximate token count per
  session, shown in `sakha --check` and stored in the local database.
- 5 new tools (82 total).

### Changed
- `sakha --check` now also reports the hotkey state, scheduled jobs and usage.
- Quitting flushes the usage counters and stops the scheduler + hotkey thread cleanly.

## 5.0.0 — speed, memory, big jobs

### Speed
- **Streaming answers** in the window and in `sakha --ask` — text appears as it is
  written instead of one lump at the end.
- One **pooled HTTP session** per engine: no TLS handshake on every call.
- **Fast model routing**: a short question (under `fast_max_chars`) goes to
  `gemini-2.5-flash-lite`; a long or image question goes to the full model.
- **Parallel tools**: independent tool calls run together in a thread pool;
  browser/desktop/Drive tools stay sequential because they hold state.
- Prompt is built from a **rolling summary + last 24 turns** instead of the whole
  history, so answers get faster the longer you use it.

### Reliability
- **Circuit breaker** per engine: three failures skip it for 60s, so the next answer
  does not wait for the same timeout again.
- Retries with **backoff + jitter**; network errors, 404 (model missing), 429 and 5xx
  are told apart and reported in plain words.
- **Instant engine switch**: header button cycles auto → ollama → gemini, or
  `sakha --provider ollama`. No restart.

### Memory and long jobs
- **Rolling summary**: every ~40 messages the older turns are compressed and stored,
  old rows pruned. Long memory, small prompt.
- `memory_search` — keyword search over the whole conversation history.
- `memory_summary` — read the long term summary.
- **Task list**: `task_add`, `task_list`, `task_update` (SQLite, survives restart);
  open tasks and remembered facts are injected into the system prompt.
- `max_tool_steps` default raised 12 → 20 for long jobs.

### Lighter
- Default local model is now `llama3.2:3b` (~2 GB, CPU friendly, no GPU needed).
- Heavy libraries stay lazy: nothing imports playwright/pymupdf/pyautogui at startup.
- 5 new tools (77 total).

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
