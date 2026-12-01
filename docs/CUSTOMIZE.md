# Make it yours

PC Agent is meant to be edited. Nothing here needs a rebuild — most changes are
one key in `%APPDATA%\pc-agent\config.json` (or **Settings** in the app).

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

1. Make a file in the plugins folder (`C:\Users\<you>\PC-Agent\plugins`, or whatever
   `plugins_dir` says). Say `my_tool.py`:

```python
from pc_agent.tools.registry import S, tool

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

Edit `SYSTEM_PROMPT` in [`pc_agent/agent.py`](../pc_agent/agent.py). It is plain
text: tell it which tools to prefer, which folders matter, what language to use.
The persona field is the no-code way to do the same thing.

---

## 5. Swap the model or the provider

- **Another Gemini model:** `"gemini_model": "gemini-2.0-flash"` (or any model your
  key can reach). Free tier models work fine.
- **Another provider:** everything goes through one class — `Gemini.generate()`
  in [`pc_agent/llm.py`](../pc_agent/llm.py). It takes `contents`, `tools` and
  `system`, and returns the raw JSON reply. Implement the same shape for OpenAI,
  Groq, Ollama or anything else, and point `Agent` at it. No other file changes.

---

## 6. Add your own tool to the built-in set

Same decorator as a plugin, but put the file in `pc_agent/tools/` and import it in
`pc_agent/tools/__init__.py`. Use that when you want the tool to ship with the app.

---

## 7. Tune the safety dials

| Key | Default | Meaning |
|---|---|---|
| `confirm_destructive` | `true` | Ask Yes/No before delete / uninstall / trash |
| `max_tool_steps` | `12` | How many tool calls one question may chain |
| `tray` | `true` | Show the tray icon |
| `browser_channel` | `"chrome"` | Use installed Chrome; `""` uses the bundled Chromium |
| `browser_profile_dir` | app dir | Where the automation Chrome profile lives |

---

## 8. Run it your way

```bash
pc-agent                          # start the bot (installed command)
python -m pc_agent                # same, without installing
pc-agent --check                  # verify the setup
pc-agent --tools                  # list every tool (including plugins)
pc-agent --ask "downloads folder organise koro"    # one question, terminal only
pc-agent --set bot_name Nova      # change a config value
pc-agent --config                 # print the config file path
```
