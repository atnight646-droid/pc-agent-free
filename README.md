# Sakha · সখা

> *sakha* (Sanskrit/Bengali) — **a companion, a friend**.

A local, API-driven companion that lives on your own Windows PC. A small bot
floats on top of your screen all the time; click it and you get a text box.

It runs on **your own** engine: a local **Ollama** model (no key, works offline,
CPU or GPU) or **Google Gemini's free API** — or both, with automatic fallback.
Nothing is bundled, no key ever leaves your machine, and every action happens on
your PC.

Sakha can **see your screen**, **read any document** (PDF, Word, Excel, PowerPoint,
CSV, images, scans), **drive real Windows apps** with the mouse and keyboard, and
**make PDFs** from what it finds.

Everything is local: the memory database, the browser profile, the config, and
the code it writes for you.

- **Install:** clone the repo and `pip install .` &nbsp;·&nbsp; or download the ZIP and run `setup.bat` &nbsp;·&nbsp; or build `sakha.exe` with `build_exe.bat`
- **Repo:** <https://github.com/atnight646-droid/pc-agent-free> (MIT, free for everyone)
- **Make it yours:** rename it, recolour it, change its personality, add your own
  tools as plugins — see [docs/CUSTOMIZE.md](docs/CUSTOMIZE.md)
- **Website:** a one-page site with a single one-click install button (reviews and
  comments are built and archived, ready to switch back on) — see
  [docs/WEBSITE.md](docs/WEBSITE.md) (deploys on Render free)
- **What's next:** [docs/PLAN.md](docs/PLAN.md) &nbsp;·&nbsp; **changes:** [CHANGELOG.md](CHANGELOG.md)

---

## What it can do

| Area | Tools |
|---|---|
| **Files** | organise a messy folder into Images / Documents / Videos / Audio / Archives / Code / Installers, find duplicates by content hash, delete junk (`.tmp`, `.log`, old installers) with a dry-run first, search files by name/type/size, zip and unzip, show disk usage, list the biggest files |
| **Cleanup** | empty the Windows Recycle Bin, remove extra/old files by extension, age or size |
| **Apps** | list installed programs, launch any app, close a running app, **uninstall** an unwanted app — through the app's own uninstaller or `winget`, and update everything with `winget upgrade --all` |
| **Chrome** | a real Chrome window driven by Playwright — open a site, read the page text, click, type, screenshot, go back. Keeps your own logins, so Gmail / Drive / YouTube stay signed in |
| **YouTube** | search and get the top results with links and view counts |
| **Online compiler** | paste code into onecompiler.com in Chrome, press Run, read the output back |
| **Coding** | write source files, run them locally (Python, Node, Bash, PowerShell, CMD) |
| **GitHub** | create a **public** repo and push files — one command publishes the code it just wrote for you |
| **Google Drive** | list, search, upload, download, create folders, trash, empty trash, quota |
| **Everyday** | clipboard read/write, full-screen screenshots, open any file or folder, timed reminders that pop on screen |
| **Read anything** | `read_file` handles txt/code/csv, PDF, Word, Excel, PowerPoint, images; `ocr_pdf` reads scanned papers page by page with the vision model |
| **Make PDFs** | `make_pdf` (markdown to A4), `table_to_pdf` (real bordered table), `images_to_pdf` (screenshots to PDF) |
| **See the screen** | `screenshot_screen`, `look_at_image`, `screen_and_ask` — "ei window e ki ache", "ei error ta ki bolche" |
| **Drive the desktop** | `desktop_action` moves, clicks, types, hotkeys and drags inside real apps (MySQL Workbench, Excel, Settings); `focus_window` brings a window to the front |
| **Local engine** | Ollama (llama, qwen, gemma, mistral...) with tool calling — no key, no quota, offline |
| **Any API** | OpenAI, Groq, OpenRouter, DeepSeek, Together, Mistral, LM Studio, vLLM — any OpenAI-compatible endpoint. Bring the key you already have |
| **Memory** | SQLite on your PC: chat history, rolling summary, notes, action log, and `memory_search` for old conversations |
| **Big jobs** | `task_add` / `task_list` / `task_update` — a to-do list the agent works through, kept across restarts |
| **Undo** | every file change records how to reverse itself; `undo_last` moves files back or restores them from the Recycle Bin |
| **Watchers** | `watch_add` — "when a new file lands in Downloads, do this"; polling, no extra dependency |
| **Recipes** | `recipe_save` turns your last tool calls into a named recipe; `recipe_run` replays it with `$path` placeholders |
| **Own documents** | `index_folder` reads your PDF/Word/Excel/notes into a local FTS5 index; `search_docs` answers from them with file paths. Offline |
| **Deep work** | `deep_task` plans a big job in 3-6 steps, runs them, then verifies the result and fixes what is missing |
| **From your phone** | optional Telegram bridge: message the bot, the PC answers; `telegram_send` pushes a note back to your phone |
| **Usage meter** | model calls, tool calls, tokens and which engine answered (`sakha --usage`) |
| **Smart sort** | `organize_smart` groups files by meaning (Finance, Study, Photos), not just by extension — and it is undoable |
| **Self check** | `self_check` / `disk_report`: engines, index, tasks, schedules, disk, crash log in one answer |
| **Sandbox** | `sandbox_run` runs code you wrote in a throwaway folder — no secrets in the environment, timeout, capped output |
| **Learns** | every failed tool writes a lesson; the best lessons go into the system prompt, so it stops repeating mistakes |
| **Extends itself** | `plugin_write` writes a new tool, checks the syntax and loads it without a restart |
| **Team mode** | `team_run` gives 2-5 independent jobs their own agent in their own thread, then merges the answers |
| **Voice** | `speak` reads a line out loud with the Windows speech engine; `listen` grabs a few seconds of microphone |
| **Automation** | scheduled jobs (`schedule_add`), a global hotkey, reminders, and a folder-cleanup habit you never have to remember |

118 tools ship in the box, and you can add more without touching the source.

### Built to be friendly

- **Setup wizard** on first run — paste your free key, press *Test & save*, done.
- **You can see it working:** every tool call appears in the chat
  (`-> organize_folder ...` then `ok: organize_folder`).
- **Stop** button (`Esc`) cancels a request mid-way.
- **Example chips** — eight ready prompts, one tap to try.
- **Activity window** — exactly what the bot did, with arguments and results.
- **English or Bengali** window labels, four colour presets, your own bot name.
- **Fast by design:** answers stream in as they are written, one pooled connection per
  engine, a short question goes to the lite model, independent tools run in parallel.
- **Fast engine switch:** one click in the header (or `sakha --provider ollama`) swaps
  between local and cloud instantly — no restart.
- **Never stuck:** retries with backoff + jitter, a circuit breaker skips an engine that
  keeps failing for 60s, and the other engine answers instead.
- **Long memory:** old turns are folded into a rolling summary, so it remembers weeks of
  conversation without a huge prompt. `memory_search` digs through the whole history.
- **Big jobs:** `task_add` / `task_list` / `task_update` keep a multi-step job on track
  even across a restart. Up to 20 tool steps per question.
- **Light:** no GPU needed, works on any CPU; a 3B local model runs on 8 GB RAM, and the
  heavy libraries (browser, PDF, desktop) load only when a tool needs them.
- **Works while you are away:** `Ctrl+Alt+Space` opens the chat from anywhere in Windows,
  and scheduled jobs ("every morning 09:00 clean Downloads") run on their own.
- **A face you will like:** the website shows a 3D robot head with blinking eyelids, and
  the desktop bot has the same face with eyes that blink every few seconds.
- **Answers from your own files:** index a folder once, then ask questions about those
  documents — offline, with the file path as the source.
- **Nothing dies silently:** uncaught errors go to `crash.log` (`sakha --logs`), and
  `sakha --update` tells you when a newer version is on GitHub.
- **Sees your screen:** one button attaches a screenshot to your question.
- **Works on any PC:** CPU or GPU, Ollama or cloud — nothing assumes NVIDIA.

---

## Install

### Local engine first (no key at all)

```bash
# 1. install Ollama: https://ollama.com  (Windows installer, CPU or GPU)
ollama pull llama3.2:3b       # ~2 GB, runs on 8 GB RAM, CPU only is fine
# better answers with more RAM:   ollama pull qwen2.5:7b
# vision:  ollama pull llava   (or qwen2.5vl)

# 2. tell Sakha to use it
sakha --set llm_provider ollama
sakha --check                 # shows whether Ollama is reachable
```

`llm_provider: "auto"` (the default) uses Ollama when it is running and falls back
to Gemini otherwise, so you can keep both.

### Option A — the installer (easiest, no terminal at all)

1. Download **`SakhaSetup.exe`** from
   [Releases](https://github.com/atnight646-droid/pc-agent-free/releases/latest)
   (or press the button on the website).
2. Double-click it → Next → Install.
3. Sakha opens. Paste any API key you have, or use a local model.

It installs per user (no admin prompt), adds Start Menu and desktop shortcuts, and
shows up in *Apps & features* so you can uninstall it normally. The exe is built by
GitHub Actions on every release (`installer/sakha.spec` + `installer/sakha.iss`).

### Option B — pip from the repo (any OS, Python 3.10+)

```bash
git clone https://github.com/atnight646-droid/pc-agent-free.git
cd pc-agent-free
pip install .
playwright install chromium     # one-time browser download
sakha                            # start the bot
```

With Google Drive support:

```bash
pip install ".[drive]"
```

(Not on PyPI yet — install from the repo or the ZIP.)

### Option C — ZIP (Windows, no Python knowledge needed)

1. Download and extract the ZIP.
2. Install **Python 3.11+** from <https://python.org> — tick **"Add python.exe to PATH"**.
3. Double-click **`setup.bat`** (once).
4. Double-click **`run.bat`**.

### Option D — build the exe yourself

```
build_exe.bat
```

Builds `dist\sakha.exe` with PyInstaller. The exe still needs Playwright's
Chromium for the browser tools (`python -m playwright install chromium`), or an
installed Google Chrome with `"browser_channel": "chrome"`.

Either way the bot appears in the bottom-right corner, a tray icon appears next to
the clock, and the Settings window opens on first run.

### Keys you must supply yourself

The app never ships a key. Open **Settings** (bot right-click menu or the tray) and fill in:

| Field | Where to get it (free) |
|---|---|
| **Gemini API key** | <https://aistudio.google.com/apikey> → *Create API key*. The free tier is enough for normal use. |
| **GitHub token** | <https://github.com/settings/tokens> → classic token with the **`repo`** scope. Needed only for repo/publish tools. |
| **Drive credentials.json** | Google Cloud Console → new project → enable **Google Drive API** → OAuth consent screen (External, add yourself as a test user) → Credentials → **OAuth client ID → Desktop app** → download JSON → paste its path here. Needed only for Drive tools. |
| **Workspace folder** | Where generated code is saved. Default `C:\Users\<you>\Sakha`. |

Press **Test key** in Settings to confirm the Gemini key works.
Check the whole setup any time with `sakha --check`.

---

## Using it

- **Click the bot** → chat window opens.
- **Drag the bot** anywhere; its position is remembered.
- **Right-click the bot** or the tray icon → chat, activity, examples, settings, quit.
- **Examples** button → tap a ready-made prompt, edit it, send.
- **Stop** (or `Esc`) → cancel the running request.
- Type in Bengali, Banglish, Hindi or English — it replies in the same language.

The first run opens a wizard: paste your Gemini key, press **Test & save**. Nothing
else is required to start using it.

Try:

```
Downloads folder ta organise koro, age preview dekhao
C:\Users\me\Downloads e duplicate file ache kina dekho
ei folder er purono .tmp .log file gulo delete koro (age list dekhao)
YouTube e "python asyncio tutorial" search koro, top 5 dao
ekta python script likho ja folder er sob image rename kore, tarpor public github repo te de
amar PC te kono bekar app ache? list koro
```

---

## Make it yours

Full guide: **[docs/CUSTOMIZE.md](docs/CUSTOMIZE.md)**. The short version:

```json
{
  "bot_name": "Nova",
  "persona": "Tumi amar Bangla assistant. Sob uttor choto rakho, max 3 line.",
  "theme": { "accent": "#7c3aed", "emoji": "🦉" }
}
```

Add your own tools by dropping a `.py` file into the plugins folder
(`~/Sakha/plugins`):

```python
from sakha.tools.registry import S, tool

@tool("open_my_project", "Open my project folder in VS Code.",
      {"type": "OBJECT", "properties": {}})
def open_my_project():
    import subprocess
    subprocess.Popen(["code", r"D:\work\main-project"])
    return {"opened": "D:/work/main-project"}
```

Restart, and the agent can call it. A working example lives in
[`examples/plugins/hello_tool.py`](examples/plugins/hello_tool.py).

---

## Command line

```bash
sakha                                   # start the floating bot
python -m sakha                         # same, without installing
sakha --check                           # is everything set up?
sakha --tools                           # list every tool (plugins included)
sakha --ask "downloads organise koro"   # one question, terminal only
sakha --provider ollama                 # switch engine instantly
sakha --update                          # is there a newer version?
sakha --usage                           # model calls, tokens, per engine
sakha --upgrade                         # download (and run) the latest installer
sakha --logs                            # last lines of the crash log
sakha --set bot_name Nova               # change a config value
sakha --config                          # print the config file path
```

---

## Website (one-click install)

`web/` is a small Flask site around the app:

```bash
pip install -r web/requirements.txt
python web/app.py            # http://127.0.0.1:5000
python web/test_api.py       # 27 checks
```

- **The page is just an install button** — one click copies
  `powershell -c "irm <site>/install.ps1 | iex"`, which installs Sakha, its packages
  and a desktop shortcut on Windows.
- The comments / reviews / likes API is still there and tested; the full page is
  archived in `docs/full-page.html` + `docs/full-app.js` and comes back with two
  `cp` commands.
- Moderation endpoint (`SAKHA_ADMIN` token), HTML stripped, links neutralised,
  6 posts per IP per 10 minutes.
- Deploy: Render reads `render.yaml` (`New → Blueprint`). Full guide in
  [docs/WEBSITE.md](docs/WEBSITE.md).
- The footer carries **stable** links: GitHub repo, source folder, docs and a direct
  **Download ZIP** — none of them depend on a release.

---

## Safety

- Anything destructive (delete, uninstall, close apps, empty trash) asks for a
  **Yes / No** confirmation before it runs, and the agent is told to do a
  **dry run** first and show you the list.
- Deleting files moves them to the Recycle Bin when `send2trash` is installed.
- Keys live in `%APPDATA%\sakha\config.json` and are git-ignored. Never commit them.
- The agent only reaches the network through the APIs you configured
  (Gemini, GitHub, Google Drive).

---

## Publish this project to your own GitHub repo

Repo creation needs a token with the **`repo`** scope — that has to be *your* token.

1. <https://github.com/settings/tokens> → *Generate new token (classic)* → tick **`repo`**.
2. Put it in **Settings → GitHub token** (or set the `GITHUB_TOKEN` environment variable).
3. Run `publish.bat` (or `python publish.py`).

It creates a **public** repo called `sakha` (or `python publish.py other-name`)
and pushes every file. Running it again updates the same repo.

---

## Where things are stored

| What | Path |
|---|---|
| Config + keys | `%APPDATA%\sakha\config.json` |
| Memory (chat, notes, action log) | `%APPDATA%\sakha\memory.db` |
| Chrome profile used by the bot | `%APPDATA%\sakha\browser-profile\` |
| Screenshots | `%APPDATA%\sakha\screenshots\` |
| Drive OAuth token | `%APPDATA%\sakha\drive-token.json` |
| Your plugin tools | `~\Sakha\plugins\` |

---

## Project layout

```
main.py                     thin wrapper -> sakha.cli
publish.py                  one-step publisher to your own GitHub repo
build_exe.bat               build a single sakha.exe with PyInstaller
pyproject.toml              pip packaging + `sakha` command
sakha/
  cli.py                    argument parsing, startup, --check
  config.py                 local config + secrets
  memory.py                 SQLite memory
  llm.py                    Ollama + Gemini, streaming, breaker, fast model, retries
  agent.py                  function-calling loop, events, cancel, confirmations
  i18n.py                   window labels (English / Bengali), theme presets
  plugins.py                loads your own tools from a folder
  runtime.py                shared config/memory/notifier holder
  ui.py                     floating bot, chat, tray, wizard, tabbed settings
  tools/
    registry.py             tool decorator + schema helpers
    files.py                organise / duplicates / delete / disk
    apps.py                 list / launch / close / uninstall / winget
    browser.py              Playwright Chrome + YouTube + online compiler
    code.py                 run_code, write_code_file, read_file_text
    extra.py                search, zip, clipboard, screenshots, reminders
    readers.py              read PDF/Word/Excel/PowerPoint/images, OCR, vision
    pdfout.py               make_pdf, table_to_pdf, images_to_pdf
    desktop.py              mouse, keyboard, windows (pyautogui + win32)
    planner.py              tasks + memory_search (long jobs, long memory)
    github.py               create repo, push files, publish_code
    drive.py                Google Drive
    memtools.py             remember / recall / action log
web/                        the website: landing page, comments, reviews, installer
render.yaml                 Render blueprint for the website
examples/plugins/           ready-made plugin examples
docs/CUSTOMIZE.md           rename, recolour, persona, plugins, new model
docs/PLAN.md                roadmap: what is next and why
tests/smoke_test.py         80 checks, no API key needed
tests/ui_test.py            14 checks, headless UI test
```

Run the tests any time:

```bash
python tests/smoke_test.py
python tests/ui_test.py
```

---

## Troubleshooting

- **"Playwright install kora nei"** → run `python -m playwright install chromium`.
- **Chrome does not open** → install Google Chrome, or set `"browser_channel": ""` in
  `config.json` to use the bundled Chromium instead.
- **Gemini 404 on model** → put `gemini-2.0-flash` or `gemini-2.5-flash` in the
  *Gemini model* field.
- **Uninstall does nothing** → many uninstallers open their own window; look at the
  screen and finish it there. Microsoft Store apps need *Settings → Apps*.
- **Drive error** → the `credentials.json` path is wrong or the Drive API is not
  enabled for that Google Cloud project.
- **Ollama says "model nei"** → `ollama pull <model>` with exactly the name in Settings.
- **Desktop clicks do nothing** → some apps must run elevated; start Sakha as admin.
  Turn on *Ask before every click* if you want a safety net.
- **Bengali text missing in a PDF** → install a Unicode font (Windows has Nirmala UI)
  or set `pdf_font` to a .ttf path.
- **No tray icon (Linux)** → `sudo apt install python3-tk` for tkinter; the bot works
  without the tray.

---

## License

MIT — free for everyone, change it however you like. See [LICENSE](LICENSE).
