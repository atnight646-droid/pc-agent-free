# PC Agent

A local, API-driven assistant that lives on your own Windows PC. A small bot
floats on top of your screen all the time; click it and you get a text box.
It uses **Google Gemini's free API** and your **own** API keys — nothing is
bundled and no key ever leaves your machine.

Everything runs locally: the memory database, the browser profile, the config,
and the code it writes for you.

---

## What it can do

| Area | Tools |
|---|---|
| **Files** | organise a messy folder into Images / Documents / Videos / Audio / Archives / Code / Installers, find duplicates by content hash, delete junk (`.tmp`, `.log`, old installers) with a dry-run first, show disk usage, list the biggest files |
| **Cleanup** | empty the Windows Recycle Bin, remove extra/old files by extension, age or size |
| **Apps** | list installed programs (from the registry), launch any app, close a running app, **uninstall** an unwanted app |
| **Chrome** | real Chrome window controlled with Playwright — open a site, read the page text, click, type, screenshot, go back. Keeps your own logins, so Gmail / Drive / YouTube stay signed in |
| **YouTube** | `youtube_search` returns the top results with links and view counts |
| **Online compiler** | paste code into onecompiler.com in Chrome, press Run, read the output back |
| **Coding** | write source files, run them locally (Python, Node, Bash, PowerShell, CMD) |
| **GitHub** | create a **public** repo and push files — one command publishes the code it just wrote for you |
| **Google Drive** | list, search, upload, download, create folders, trash, empty trash, quota |
| **Memory** | SQLite database on your PC: chat history, long-term notes, action log |

---

## Install (Windows 10 / 11)

1. Install **Python 3.11+** from <https://python.org> — tick **"Add python.exe to PATH"**.
2. Clone or download this repo, then double-click **`setup.bat`** (once).
3. Double-click **`run.bat`**.

The bot appears in the bottom-right corner and a tray icon appears next to the clock.
The Settings window opens on first run.

### Keys you must supply yourself

The app never ships a key. Open **Settings** (from the bot's right-click menu or the
tray) and fill in:

| Field | Where to get it (free) |
|---|---|
| **Gemini API key** | <https://aistudio.google.com/apikey> → *Create API key*. The free tier is enough for normal use. |
| **GitHub token** | <https://github.com/settings/tokens> → *Fine-grained token* or classic token with the **`repo`** scope. Needed only for repo/publish tools. |
| **Drive credentials.json** | Google Cloud Console → new project → enable **Google Drive API** → OAuth consent screen (External, add yourself as test user) → Credentials → **OAuth client ID → Desktop app** → download JSON → paste its path here. Needed only for Drive tools. |
| **Workspace folder** | Where generated code is saved. Default `C:\Users\<you>\PC-Agent`. |

Press **Test key** in Settings to confirm the Gemini key works.

---

## Publish this project to your own GitHub repo

Repo creation needs a token with the **`repo`** scope — that has to be *your* token,
not one bundled here.

1. <https://github.com/settings/tokens> → *Generate new token (classic)* → tick **`repo`**.
2. Put it in **Settings → GitHub token** (or set the `GITHUB_TOKEN` environment variable).
3. Run `publish.bat` (or `python publish.py`).

It creates a **public** repo called `pc-agent` (or `python publish.py other-name`) and
pushes every file. Running it again updates the same repo.

---

## Using it

- **Click the bot** → chat window opens.
- **Drag the bot** anywhere; its position is remembered.
- **Right-click the bot** or the tray icon → show/hide, settings, quit.
- Type in Bengali, Banglish, Hindi or English — it replies in the same language.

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

## Safety

- Anything destructive (delete, uninstall, close apps, empty trash) asks for a
  **Yes / No** confirmation in a dialog before it runs, and the agent is told to
  do a **dry run** first and show you the list.
- Deleting files moves them to the Recycle Bin when `send2trash` is installed.
- Keys live in `%APPDATA%\pc-agent\config.json` and are git-ignored. Never commit them.
- The agent only reaches the network through the APIs you configured
  (Gemini, GitHub, Google Drive).

---

## Where things are stored

| What | Path |
|---|---|
| Config + keys | `%APPDATA%\pc-agent\config.json` |
| Memory (chat, notes, action log) | `%APPDATA%\pc-agent\memory.db` |
| Chrome profile used by the bot | `%APPDATA%\pc-agent\browser-profile\` |
| Screenshots | `%APPDATA%\pc-agent\screenshots\` |
| Drive OAuth token | `%APPDATA%\pc-agent\drive-token.json` |

---

## Project layout

```
main.py                     entry point
publish.py                  one-step publisher to your own GitHub repo
pc_agent/
  config.py                 local config + secrets
  memory.py                 SQLite memory
  llm.py                    Gemini REST client
  agent.py                  function-calling loop + confirmations
  runtime.py                shared config/memory holder
  ui.py                     floating bot, chat window, tray icon, settings
  tools/
    registry.py             tool decorator + schema helpers
    files.py                organise / duplicates / delete / disk
    apps.py                 list / launch / close / uninstall
    browser.py              Playwright Chrome + YouTube + online compiler
    code.py                 run_code, write_code_file, read_file_text
    github.py               create repo, push files, publish_code
    drive.py                Google Drive
    memtools.py             remember / recall / action log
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

---

## License

MIT — free for everyone. See [LICENSE](LICENSE).
