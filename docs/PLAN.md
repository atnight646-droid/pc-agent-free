# Roadmap

Where PC Agent is, what just landed, and what comes next. Priorities are set by
"does a normal person feel the difference in the first five minutes".

## Shipped — v2.0 (advanced + friendlier)

**Friendliness**
- First-run **setup wizard**: paste the Gemini key, test it, done.
- **Live tool feed** in the chat (`-> organize_folder ...` / `ok: organize_folder`) so
  you can see what the bot is doing instead of a spinner.
- **Stop button** (and `Esc`) to cancel a running request.
- **Example chips**: eight ready-made prompts, one tap to fill the box.
- **Activity window**: the last 40 actions with their arguments and results.
- **Tabbed settings** — Keys / Behaviour / Look / Advanced, colour picker, four theme
  presets, "Open config folder", "Clear chat history".
- **Window language** toggle (English / Bengali) for the app's own labels.
- Setup check that tells you exactly what is missing: `pc-agent --check`.

**Robustness**
- Gemini calls now **retry with backoff** and **fall back through models**
  (`2.5-flash → 2.0-flash → flash-latest → 2.5-pro`) — the free tier's 429s stop
  killing your request.
- Clear errors for a bad key (400/403) vs an unavailable model (404) vs quota (429).
- 58 tools, every destructive one behind a Yes/No dialog.

**New tools**
- `search_files`, `file_info`, `zip_folder`, `unzip`, `open_path`
- `clipboard_get`, `clipboard_set`, `screenshot_screen`
- `set_reminder`, `list_reminders`, `cancel_reminders`
- `winget_search`, `winget_install`, `winget_uninstall`, `winget_upgrade_all`

**Packaging**
- `build_exe.bat` — one command to a single `.exe` for people without Python.
- 50 automated checks (`tests/smoke_test.py` + `tests/ui_test.py`) run on CI for
  Python 3.10/3.11/3.12.

---

## v2.1 — the polish pass (small, high impact)

| Item | Why | Effort |
|---|---|---|
| Streaming replies (`streamGenerateContent`) | text appears as it is written instead of one lump | M |
| Global hotkey (Ctrl+Alt+Space) | open the chat without hunting for the bot | S |
| Tray balloon notifications for reminders | reminders should find you when the chat is closed | S |
| Update checker (`pc-agent --update`) | tell the user a newer release exists | S |
| "Undo last file action" | reverse the last organise/delete from the action log | M |
| Remember window position + size | small comfort, big perceived quality | S |
| Screenshot → attach to the conversation | "what is wrong with this window?" | M |

## v2.2 — do things while you are away

| Item | Why | Effort |
|---|---|---|
| **Scheduled jobs** ("every morning 9am clean Downloads") | turns a chat toy into a tool | M |
| **File watchers** ("when a file lands in Downloads, sort it") | the most requested kind of automation | M |
| **Saved recipes**: record a multi-step task, replay it with one word | power without prompting | M |
| **Cost / token meter** | free tier has limits; show what is used | S |
| **Voice input** (whisper.cpp local, optional) | hands-free, still private | L |
| **Multi-language replies per chat** (reply in the language you typed) | already mostly works; make it explicit | S |

## v3.0 — the big one

| Item | Why | Effort |
|---|---|---|
| **Local document index (RAG)** over chosen folders | "where is that invoice from March?" | L |
| **Local models** (Ollama / llama.cpp backend) | no key, no quota, fully offline | L |
| **Plugin marketplace**: `pc-agent plugin add <git-url>` | the community extends it without forking | M |
| **Phone bridge** (Telegram bot as a remote control) | talk to the PC from the phone | M |
| **Multi-agent**: a planner that splits work across specialised agents | long tasks (research → code → publish) | L |
| **Signed releases + auto-update** | people trust a binary that updates itself | M |
| **Accessibility pass**: screen-reader labels, keyboard-only flow | usable by everyone | M |

---

## How to pick something up

1. Read [CUSTOMIZE.md](CUSTOMIZE.md) — most ideas are a plugin, not a fork.
2. Run the tests: `python tests/smoke_test.py && python tests/ui_test.py`.
3. Keep destructive tools behind `destructive=True` and keep the dry-run habit.
4. One tool = one small function with a good description; the model reads the
   description, so write it for a human.

## Not planned

- Anything that hides what it does (silent deletes, background uploads).
- Bundling API keys or proxying them through someone else's server.
- Bypassing app licences, DRM or paywalls.
