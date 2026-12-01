"""Chrome control with Playwright.

A single persistent Chrome window is reused for every call, using a profile
folder inside the app dir, so the user's own logins stay available.
Playwright's sync API is bound to the thread that created it, so the browser
lives in thread-local state (the agent worker thread).
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

from ..config import app_dir
from ..runtime import cfg
from .registry import B, I, OBJ, S, tool

_state = threading.local()


def _ensure():
    st = _state
    if getattr(st, "ctx", None) is not None:
        return st
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "Playwright install kora nei. Chalao: pip install playwright  &&  playwright install chromium"
        ) from exc

    c = cfg()
    st.pw = sync_playwright().start()
    profile = c.get("browser_profile_dir") or str(app_dir() / "browser-profile")
    Path(profile).mkdir(parents=True, exist_ok=True)
    common: dict[str, Any] = {
        "user_data_dir": profile,
        "headless": False,
        "viewport": None,
        "args": ["--start-maximized", "--disable-blink-features=AutomationControlled"],
    }
    channel = c.get("browser_channel") or "chrome"
    try:
        st.ctx = st.pw.chromium.launch_persistent_context(channel=channel, **common)
    except Exception:  # noqa: BLE001 - Chrome missing, fall back to bundled Chromium
        st.ctx = st.pw.chromium.launch_persistent_context(**common)
    st.ctx.set_default_timeout(45000)
    st.page = st.ctx.pages[0] if st.ctx.pages else st.ctx.new_page()
    return st


def _page():
    st = _ensure()
    page = st.page
    try:
        if page.is_closed():
            raise RuntimeError("closed")
    except Exception:  # noqa: BLE001
        page = st.ctx.new_page()
        st.page = page
    return page


def _text(page, limit: int = 4000) -> str:
    try:
        return page.inner_text("body")[:limit]
    except Exception:  # noqa: BLE001
        return ""


# ------------------------------------------------------------------ open
@tool(
    "browser_open",
    "Open a URL in the controlled Chrome window and return the page title and text. "
    "This Chrome keeps the user's logins, so Gmail/Drive/YouTube stay signed in.",
    OBJ(
        {
            "url": S("URL or bare domain, e.g. youtube.com"),
            "max_chars": I("How much page text to return (default 3000)"),
        },
        required=["url"],
    ),
)
def browser_open(url: str, max_chars: int = 3000) -> dict[str, Any]:
    page = _page()
    if not url.startswith(("http://", "https://", "file://")):
        url = "https://" + url
    page.goto(url, wait_until="domcontentloaded")
    try:
        page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:  # noqa: BLE001
        pass
    return {"url": page.url, "title": page.title(), "text": _text(page, max_chars)}


@tool(
    "browser_youtube_search",
    "Search YouTube in Chrome and return the top results (title, link, views/age).",
    OBJ(
        {
            "query": S("What to search on YouTube"),
            "limit": I("How many results (default 8)"),
        },
        required=["query"],
    ),
)
def browser_youtube_search(query: str, limit: int = 8) -> dict[str, Any]:
    page = _page()
    page.goto("https://www.youtube.com/results?search_query=" + quote_plus(query), wait_until="domcontentloaded")
    page.wait_for_selector("ytd-video-renderer", timeout=25000)
    items = page.eval_on_selector_all(
        "ytd-video-renderer",
        """(els) => els.map(e => {
            const a = e.querySelector('a#video-title');
            const meta = e.querySelector('#metadata-line');
            return {
                title: a ? a.textContent.trim() : '',
                url: a ? a.href : '',
                meta: meta ? meta.innerText.replace(/\\n/g, ' | ') : ''
            };
        })""",
    )
    return {"query": query, "results": items[: max(1, limit)]}


@tool(
    "browser_page_text",
    "Return the visible text of the page that is open in the controlled Chrome.",
    OBJ({"max_chars": I("How much text (default 6000)")}),
)
def browser_page_text(max_chars: int = 6000) -> dict[str, Any]:
    page = _page()
    return {"url": page.url, "title": page.title(), "text": _text(page, max_chars)}


@tool(
    "browser_click",
    "Click something in the controlled Chrome, by visible text or by CSS selector.",
    OBJ(
        {
            "text": S("Visible text to click (optional)"),
            "selector": S("CSS selector to click (optional)"),
        }
    ),
)
def browser_click(text: str = "", selector: str = "") -> dict[str, Any]:
    page = _page()
    if selector:
        page.click(selector, timeout=20000)
        return {"clicked": selector, "url": page.url}
    if text:
        page.get_by_text(text, exact=False).first.click(timeout=20000)
        return {"clicked_text": text, "url": page.url}
    return {"error": "text ba selector — ekta dao"}


@tool(
    "browser_type",
    "Type text into a field in Chrome (by CSS selector, placeholder or label).",
    OBJ(
        {
            "text": S("Text to type"),
            "selector": S("CSS selector of the field (optional)"),
            "placeholder": S("Field placeholder text (optional)"),
            "press_enter": B("press Enter after typing (default false)"),
        },
        required=["text"],
    ),
)
def browser_type(text: str, selector: str = "", placeholder: str = "", press_enter: bool = False) -> dict[str, Any]:
    page = _page()
    if selector:
        page.fill(selector, text, timeout=20000)
    elif placeholder:
        page.get_by_placeholder(placeholder).first.fill(text, timeout=20000)
    else:
        page.keyboard.type(text)
    if press_enter:
        page.keyboard.press("Enter")
        page.wait_for_timeout(1500)
    return {"typed": text[:80], "url": page.url}


@tool(
    "browser_screenshot",
    "Take a screenshot of the controlled Chrome window and save it on this PC.",
    OBJ({"path": S("Where to save the PNG (optional)")}),
)
def browser_screenshot(path: str = "") -> dict[str, Any]:
    page = _page()
    if not path:
        shots = app_dir() / "screenshots"
        shots.mkdir(parents=True, exist_ok=True)
        path = str(shots / f"shot-{time.strftime('%Y%m%d-%H%M%S')}.png")
    page.screenshot(path=path, full_page=False)
    return {"saved": path, "url": page.url}


@tool(
    "browser_back",
    "Go back one page in the controlled Chrome.",
    OBJ({}),
)
def browser_back() -> dict[str, Any]:
    page = _page()
    page.go_back()
    return {"url": page.url, "title": page.title()}


@tool(
    "browser_close",
    "Close the controlled Chrome window and free it.",
    OBJ({}),
)
def browser_close() -> dict[str, Any]:
    st = _state
    try:
        if getattr(st, "ctx", None) is not None:
            st.ctx.close()
        if getattr(st, "pw", None) is not None:
            st.pw.stop()
    except Exception as exc:  # noqa: BLE001
        return {"closed": False, "error": str(exc)}
    finally:
        st.ctx = None
        st.pw = None
        st.page = None
    return {"closed": True}


# --------------------------------------------------- online compiler (best effort)
_ONECOMPILER = {
    "python": "python",
    "py": "python",
    "javascript": "javascript",
    "js": "javascript",
    "node": "javascript",
    "typescript": "typescript",
    "java": "java",
    "c": "c",
    "cpp": "cpp",
    "c++": "cpp",
    "csharp": "csharp",
    "c#": "csharp",
    "go": "go",
    "rust": "rust",
    "php": "php",
    "ruby": "ruby",
    "sql": "sql",
    "html": "html",
}


@tool(
    "run_on_online_compiler",
    "Paste code into the online compiler onecompiler.com in Chrome, press Run and "
    "return the output shown on the page. Best effort: online editors change their "
    "layout, so if the output is empty, use browser_page_text to read the page.",
    OBJ(
        {
            "code": S("The full source code to run"),
            "language": S("Language, e.g. python, javascript, java, cpp"),
        },
        required=["code", "language"],
    ),
)
def run_on_online_compiler(code: str, language: str) -> dict[str, Any]:
    lang = _ONECOMPILER.get(language.strip().lower(), "python")
    page = _page()
    page.goto(f"https://onecompiler.com/{lang}", wait_until="domcontentloaded")
    page.wait_for_timeout(3500)

    editor_clicked = False
    for sel in (".monaco-editor", ".ace_editor", "textarea", "div[contenteditable='true']"):
        try:
            page.locator(sel).first.click(timeout=6000)
            editor_clicked = True
            break
        except Exception:  # noqa: BLE001
            continue
    if not editor_clicked:
        return {"error": "editor e click korte parlam na", "url": page.url, "page_text": _text(page, 1500)}

    page.keyboard.press("Control+A")
    page.keyboard.press("Delete")
    page.keyboard.insert_text(code)
    page.wait_for_timeout(600)

    ran = False
    for sel in ("button:has-text('Run')", "#run-button", "button.run-btn", "[data-testid='run']"):
        try:
            page.click(sel, timeout=5000)
            ran = True
            break
        except Exception:  # noqa: BLE001
            continue

    page.wait_for_timeout(5000)
    output = ""
    for sel in ("#output", ".output", "[class*='output']", "[id*='output']"):
        try:
            output = page.locator(sel).first.inner_text(timeout=4000)
            if output.strip():
                break
        except Exception:  # noqa: BLE001
            continue

    return {
        "site": f"onecompiler.com/{lang}",
        "language": lang,
        "run_pressed": ran,
        "output": output.strip()[:4000],
        "page_text": "" if output.strip() else _text(page, 2500),
        "url": page.url,
    }
