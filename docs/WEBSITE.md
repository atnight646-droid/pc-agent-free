# The Sakha website

One small Flask app. **Right now the page is minimal: one install button.**

The comments / reviews / likes backend is still there and still tested - it is just
not shown on the page. The full page is archived, so it can be switched back on any
time (see "Bring the full page back" below).

```
web/
  app.py                Flask backend + SQLite (comments, reviews, likes, stats)
  requirements.txt      flask, gunicorn
  static/index.html     the page (minimal: install button only)
  static/style.css      the look (same palette as the bot)
  static/app.js         copy command + install button
  static/install.ps1    the one-click installer for Windows
  install.bat           batch fallback for the same thing
  test_api.py           27 API checks, no server needed
render.yaml             deploy blueprint for Render (free plan)
```

---

## Bring the full page back (reviews, comments, likes)

The old page is kept verbatim in the repo:

```bash
cp docs/full-page.html web/static/index.html
cp docs/full-app.js    web/static/app.js
```

Nothing else is needed - the API endpoints below never went away. Restart the server
and the review/comment sections are back.

## Run it locally

```bash
pip install -r web/requirements.txt
python web/app.py                 # http://127.0.0.1:5000
python web/test_api.py            # 23 checks
```

The database file is created at `web/data/site.db`. Point it somewhere else with
`SAKHA_DB=/path/to/site.db`.

## Deploy on Render (free)

1. Push the repo (already done).
2. Render → **New → Blueprint** → pick this repo. It reads `render.yaml`.
   Or **New → Web Service** manually with:
   - Build: `pip install -r web/requirements.txt`
   - Start: `gunicorn --chdir web app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4`
   - Health check path: `/healthz`
3. Add an env var `SAKHA_ADMIN` with any secret string — that is the moderation token.

### If the deploy fails, read this first

| Render says | Cause | Fix |
|---|---|---|
| `Requested Python version (x.y.z) is not installed` | `PYTHON_VERSION` pinned to a version the platform does not have | remove that env var — `render.yaml` no longer sets it on purpose |
| `No open ports detected` / `Port scan timeout` | the start command crashed or bound to the wrong host | use the start command above exactly (`0.0.0.0:$PORT`) and check the deploy log |
| `Application failed to respond` / 502 | the app raised on import (missing package, unwritable database) | run `python web/app.py` locally; the DB now falls back to a writable folder by itself |
| build ok but the page is 404 | the service is serving the wrong root directory | set **Root Directory** empty, build command as above |
| first visit takes ~30 s | free plan sleeps after 15 min idle | expected; it wakes on the next request |
| comments disappear after a redeploy | free plan has no persistent disk | attach a disk at `/var/data` and set `SAKHA_DB=/var/data/site.db` |

### Docker path (if the native build keeps fighting you)

The repo has a `Dockerfile` that pins everything:

```
Render → New → Web Service → Runtime: Docker → Dockerfile path: ./Dockerfile
```

It installs the same requirements on `python:3.12-slim` and runs the same gunicorn
command, so a missing Python version cannot break the build.

### Verified locally

Both of these were run against this exact code before shipping:

```bash
gunicorn --chdir web app:app --check-config          # config ok
python web/test_api.py                               # 27 checks
```

**Honest note about the free plan:** the free instance has no persistent disk, so
`site.db` is wiped on every redeploy and when the service is rebuilt. Comments and
reviews are fine for a demo, but if you want them to survive, either

- attach a **disk** (paid) mounted at `/var/data` and set
  `SAKHA_DB=/var/data/site.db`, or
- move to a free Postgres (Neon / Supabase) and swap `_connect()` in `app.py` for it.

The free instance also sleeps after 15 minutes idle; the first visit after that takes
~30 seconds to wake.

## The one-click install button

The page shows:

```
powershell -c "irm https://YOUR-SITE/install.ps1 | iex"
```

`install.ps1` does five things, visibly:

1. finds Python 3.10+ (and opens the Microsoft Store if it is missing),
2. downloads the repo zip from GitHub,
3. copies it to `%LOCALAPPDATA%\Sakha` (old copy renamed, never deleted),
4. `pip install .` + `playwright install chromium`,
5. creates Desktop + Start Menu shortcuts and starts Sakha.

Uninstalling is deleting that one folder. Nothing is written anywhere else, and
nothing is uploaded.

## API

| Method | Path | What it does |
|---|---|---|
| GET | `/api/meta` | repo + zip URLs, version |
| GET | `/api/stats` | counts + average rating |
| GET | `/api/comments` | newest 50 |
| POST | `/api/comments` | `{name, text}` → new comment |
| POST | `/api/comments/<id>/like` | like once per IP |
| GET | `/api/reviews` | newest 50 |
| POST | `/api/reviews` | `{name, rating 1-5, text}` |
| POST | `/api/reviews/<id>/like` | like once per IP |
| POST | `/api/moderation?token=...` | hide/unhide a comment or review |
| GET | `/download` | redirect to the repo zip |
| GET | `/install.ps1` | the installer |
| GET | `/healthz` | Render health check |

## Safety in the backend

- HTML tags stripped, links replaced with `[link removed]`, length limits.
- 6 posts per IP per 10 minutes (in-memory), so a bot cannot flood it.
- One like per IP per item (a `likes` table with a primary key, so it is not just a
  counter you can hammer).
- Moderation needs `SAKHA_ADMIN`; without that env var the endpoint is closed.

## Customise

| Env var | Meaning |
|---|---|
| `SAKHA_DB` | sqlite path |
| `SAKHA_ZIP_URL` | where the download button points |
| `SAKHA_REPO_URL` | the GitHub link in the nav and footer |
| `SAKHA_ADMIN` | moderation token |
| `PORT` | port for `python web/app.py` |
