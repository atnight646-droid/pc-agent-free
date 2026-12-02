# Make it yours

Sakha is meant to be edited. Nothing here needs a rebuild — most changes are
one key in `%APPDATA%\sakha\config.json` (or **Settings** in the app).

---

## 1. Rename the bot and change its look

```json
{
  "bot_name": "Nova",
  "ui_language": "bn",
  "theme": {
    "accent": "#7c3aed",
    "accent_light": "#c4b5fd",
    "bg": "#12081f",
    "panel": "#1d1030",
    "input": "#2a1745",
    "text": "#f5f3ff",
    "muted": "#8b7aa8",
    "bot_bg": "#12081f",
    "emoji": "🦉"
  }
}
```

| Key | What it does |
|---|---|
| `bot_name` | Name on the chat window, tray tooltip and bot label |
| `ui_language` | `en` or `bn` — the language of the app's own buttons and labels |
| `theme.accent` | Main colour (bot circle, Send button) |
| `theme.accent_light` | Outline + your own messages |
| `theme.bg` / `theme.panel` / `theme.input` | Window, transcript and text box colours |
| `theme.text` / `theme.muted` | Text and hint colours |
| `theme.emoji` | Draw an emoji inside the bot instead of the drawn face |

Any missing key falls back to the default dark theme. Restart the app to see it.
In the app, **Settings → Look** gives you four ready presets (Midnight, Violet,
Forest, Sunset), a colour picker and the emoji field.

---

## 2. Change how it talks (persona)

**Settings → Persona**, or in the config:

```json
"persona": "Tumi amar Bangla assistant. Sob uttor choto rakho, max 3 line. Amake 'boss' bolo. Kono emoji na."
```

The persona is appended to the system prompt and outranks the default style rules.
It is applied the moment you press **Save** — no restart needed.

---

## 3. Add your own tools (plugins)

1. Make a file in the plugins folder (`C:\Users\<you>\Sakha\plugins`, or whatever
   `plugins_dir` says). Say `my_tool.py`:

```python
from sakha.tools.registry import S, tool

@tool(
    "open_my_project",
    "Open my main project folder in VS Code.",
    {"type": "OBJECT", "properties": {}},
)
def open_my_project():
    import subprocess
    subprocess.Popen(["code", r"D:\work\main-project"])
    return {"opened": "D:/work/main-project"}
```

2. Restart the app. The console prints `plugins loaded: open_my_project`, and the
   agent can now call it whenever you ask in plain language.

Rules for a plugin:

- The file is a normal Python module; anything you can `import`, you can use.
- Decorate with `@tool(name, description, parameters, destructive=False)`.
- Return a dict (or a string) — that is what the model sees.
- Set `destructive=True` if it deletes, uninstalls or overwrites; the app will ask
  the user for a Yes/No before running it.
- A broken plugin is reported and skipped; the app still starts.

Schema helpers you can import: `S` (string), `I` (integer), `N` (number),
`B` (boolean), `ARR` (array), `OBJ` (object).

A full working example lives in [`examples/plugins/hello_tool.py`](../examples/plugins/hello_tool.py).

---

## 4. Change the rules the agent follows

Edit `SYSTEM_PROMPT` in [`sakha/agent.py`](../sakha/agent.py). It is plain
text: tell it which tools to prefer, which folders matter, what language to use.
The persona field is the no-code way to do the same thing.

---

## 5. Choose the engine (local or cloud)

```json
{
  "llm_provider": "auto",
  "ollama_url": "http://localhost:11434",
  "ollama_model": "qwen2.5:7b",
  "gemini_model": "gemini-2.5-flash"
}
```

| `llm_provider` | Behaviour |
|---|---|
| `"auto"` (default) | local Ollama if it is running, otherwise Gemini |
| `"ollama"` | local first, Gemini only if Ollama fails |
| `"gemini"` | cloud first, Ollama as a fallback |

Local engine setup:

```bash
# install from https://ollama.com (CPU or GPU - it picks automatically)
ollama pull qwen2.5:7b      # ~4.7 GB, good tool calling, 8 GB RAM+
ollama pull llama3.2:3b     # ~2 GB, lighter
ollama pull llava           # vision (or qwen2.5vl) for screenshots and scans
sakha --check               # shows ollama reachable / model present / order
```

**Adding a third engine** is one class: copy `OllamaClient` in
[`sakha/llm.py`](../sakha/llm.py), implement `available()` and `chat()`, and return
`{"text": ..., "tool_calls": [{"name": ..., "args": {...}}]}`. Register it in
`LLM.order()`. Nothing else in the app changes.

## 5a. Speed settings

```json
{
  "fast_mode": true,
  "fast_max_chars": 400,
  "gemini_fast_model": "gemini-2.5-flash-lite",
  "max_tool_steps": 20,
  "light_mode": false
}
```

| Key | What it does |
|---|---|
| `fast_mode` | short questions go to the lite model (much faster, slightly dumber) |
| `fast_max_chars` | how short a question must be to count as "short" |
| `gemini_fast_model` | which model handles those short questions |
| `max_tool_steps` | how many tool calls one question may chain (bigger = long jobs) |
| `light_mode` | skip the tray icon and other extras on a slow PC |

**Long memory** happens by itself: every ~40 messages the older turns are summarised
and pruned. Tune it in `sakha/agent.py` (`SUMMARISE_AFTER`, `KEEP_AFTER_SUMMARY`,
`HISTORY_TURNS`). The agent can also search the whole history with `memory_search`.

**Big jobs** use the task list: `task_add`, `task_list`, `task_update`. They live in
SQLite, so a job survives a restart, and open tasks are put in the system prompt.

## 5d. Any API key (OpenAI, Groq, OpenRouter, DeepSeek, LM Studio...)

Sakha does not lock you to one provider. Anything that speaks the OpenAI
`/chat/completions` API works — tools, streaming and images included.

```json
{
  "llm_provider": "openai",
  "api_preset": "groq",
  "openai_base_url": "https://api.groq.com/openai/v1",
  "openai_api_key": "gsk_...",
  "openai_model": "llama-3.3-70b-versatile"
}
```

Ready-made presets (Settings → Keys → *Any API* fills the URL and model for you):

| Preset | Base URL | Model |
|---|---|---|
| `openai` | `https://api.openai.com/v1` | `gpt-4o-mini` |
| `groq` | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile` |
| `openrouter` | `https://openrouter.ai/api/v1` | `google/gemini-2.0-flash-001` |
| `deepseek` | `https://api.deepseek.com/v1` | `deepseek-chat` |
| `together` | `https://api.together.xyz/v1` | `meta-llama/Llama-3.3-70B-Instruct-Turbo` |
| `mistral` | `https://api.mistral.ai/v1` | `mistral-small-latest` |
| `lmstudio` | `http://localhost:1234/v1` | `local-model` (no key needed) |
| `custom` | anything you type | anything you type |

- A key is required for a remote URL; a `localhost` / `127.0.0.1` URL works without one.
- `llm_provider` accepts `openai` (or `custom` / `any`). The fallback order then
  becomes any-API → Gemini → Ollama, so one dead provider never stops you.
- The three engines can all be configured at once; `auto` picks whatever is ready,
  preferring the local one.

## 5b. Desktop control

```json
{
  "allow_desktop_control": true,
  "desktop_confirm": false
}
```

- `allow_desktop_control` — the master switch for `desktop_action` and the window tools.
- `desktop_confirm` — ask for a Yes/No before every click (slower, safer).
- `pyautogui`'s fail-safe is on: slam the mouse into the top-left corner to abort.
- Apps that run as administrator need Sakha started as administrator too.
- Bengali/Hindi typing is pasted through the clipboard, so it works in any app.

---

## 6. Add your own tool to the built-in set

Same decorator as a plugin, but put the file in `sakha/tools/` and import it in
`sakha/tools/__init__.py`. Use that when you want the tool to ship with the app.

---

## 7. Tune the safety dials

| Key | Default | Meaning |
|---|---|---|
| `confirm_destructive` | `true` | Ask Yes/No before delete / uninstall / trash |
| `max_tool_steps` | `20` | How many tool calls one question may chain |
| `tray` | `true` | Show the tray icon |
| `hotkey` | `"ctrl+alt+space"` | Global shortcut that opens the chat |
| `hotkey_enabled` | `true` | Turn the global shortcut off |
| `scheduler_enabled` | `true` | Run scheduled jobs in the background |
| `browser_channel` | `"chrome"` | Use installed Chrome; `""` uses the bundled Chromium |
| `browser_profile_dir` | app dir | Where the automation Chrome profile lives |

---

## 7b. Hotkey and scheduled jobs

```json
{
  "hotkey": "ctrl+alt+space",
  "hotkey_enabled": true,
  "scheduler_enabled": true
}
```

The hotkey works anywhere in Windows (win32 `RegisterHotKey`, no extra package).
Any combination works: `ctrl+shift+s`, `alt+f9`, `win+space`. If another app already
owns it, Sakha says so in the status bar and carries on.

Scheduled jobs are just prompts with a time:

```
"Every morning at 09:00 clean my Downloads folder"
"Friday 18:00 e amar kajer report ta PDF kore de"
```

The agent creates them with `schedule_add`; `schedule_list` shows them, and
`schedule_toggle` pauses one. They live in SQLite, so they survive a restart.
A job fires once per minute at most, is skipped (not queued) while Sakha is busy,
and does not run at all if the PC is off at that minute.

---

## 8. Run it your way
```bash
sakha                          # start the bot (installed command)
python -m sakha                # same, without installing
sakha --check                  # verify the setup
sakha --tools                  # list every tool (including plugins)
sakha --ask "downloads folder organise koro"    # one question, terminal only
sakha --set bot_name Nova      # change a config value
sakha --config                 # print the config file path
```
