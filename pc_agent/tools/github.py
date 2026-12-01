"""GitHub tools: create public repos and push files, using the user's own token."""
from __future__ import annotations

import base64
from typing import Any

import requests

from ..runtime import cfg
from .registry import ARR, B, I, OBJ, S, tool

API = "https://api.github.com"


def _headers() -> dict[str, str]:
    token = (cfg().get("github_token") or "").strip()
    if not token:
        raise RuntimeError(
            "GitHub token set kora hoyni. Settings > GitHub token e nijer token dao "
            "(github.com/settings/tokens, scope: repo)."
        )
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "pc-agent",
    }


def _call(method: str, path: str, **kw: Any) -> Any:
    resp = requests.request(method, f"{API}{path}", headers=_headers(), timeout=60, **kw)
    if resp.status_code >= 400:
        try:
            detail = resp.json().get("message", resp.text)
        except ValueError:
            detail = resp.text
        raise RuntimeError(f"GitHub {resp.status_code}: {detail[:400]}")
    if resp.status_code == 204 or not resp.content:
        return {}
    return resp.json()


def _owner() -> str:
    owner = (cfg().get("github_owner") or "").strip()
    if owner:
        return owner
    return _call("GET", "/user")["login"]


@tool(
    "github_whoami",
    "Check which GitHub account the saved token belongs to.",
    OBJ({}),
)
def github_whoami() -> dict[str, Any]:
    me = _call("GET", "/user")
    return {"login": me.get("login"), "name": me.get("name"), "public_repos": me.get("public_repos")}


@tool(
    "github_create_repo",
    "Create a new GitHub repository for the user. "
    "Set private=false for a public repo that everyone can see and clone.",
    OBJ(
        {
            "name": S("Repository name, e.g. my-tool"),
            "description": S("Short description"),
            "private": B("true = private, false = public (default false)"),
            "auto_init": B("create with an empty README (default true)"),
        },
        required=["name"],
    ),
)
def github_create_repo(name: str, description: str = "", private: bool = False, auto_init: bool = True) -> dict[str, Any]:
    payload = {"name": name, "description": description, "private": private, "auto_init": auto_init}
    repo = _call("POST", "/user/repos", json=payload)
    return {
        "created": repo.get("full_name"),
        "url": repo.get("html_url"),
        "clone_url": repo.get("clone_url"),
        "private": repo.get("private"),
        "default_branch": repo.get("default_branch"),
    }


@tool(
    "github_push_files",
    "Create or update files in a repo (one commit). Give the file list as "
    "[{path, content}] — content is the full text of the file.",
    OBJ(
        {
            "repo": S("Repo name or owner/name"),
            "files": ARR(
                "Files to write",
                OBJ(
                    {"path": S("Path inside the repo, e.g. main.py"), "content": S("Full file text")},
                    required=["path", "content"],
                ),
            ),
            "message": S("Commit message"),
            "branch": S("Branch (default main)"),
        },
        required=["repo", "files"],
    ),
)
def github_push_files(repo: str, files: list[dict[str, str]], message: str = "update from pc-agent", branch: str = "main") -> dict[str, Any]:
    full = repo if "/" in repo else f"{_owner()}/{repo}"

    # A brand new repo has no commits and no branch yet: the first file must be
    # written without a "branch" field, which is what creates the default branch.
    empty = False
    try:
        commits = _call("GET", f"/repos/{full}/commits", params={"per_page": 1})
        empty = not commits
    except RuntimeError as exc:
        if "409" in str(exc) or "empty" in str(exc).lower():
            empty = True

    written: list[str] = []
    for item in files:
        path = str(item.get("path", "")).lstrip("/")
        content = str(item.get("content", ""))
        if not path:
            continue
        sha = None
        if not empty:
            try:
                existing = _call("GET", f"/repos/{full}/contents/{path}", params={"ref": branch})
                if isinstance(existing, dict):
                    sha = existing.get("sha")
            except RuntimeError:
                sha = None
        body: dict[str, Any] = {
            "message": message,
            "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        }
        if not empty:
            body["branch"] = branch
        if sha:
            body["sha"] = sha
        try:
            _call("PUT", f"/repos/{full}/contents/{path}", json=body)
        except RuntimeError:
            if "branch" in body:
                body.pop("branch", None)
                _call("PUT", f"/repos/{full}/contents/{path}", json=body)
            else:
                raise
        empty = False
        written.append(path)
    return {"repo": full, "branch": branch, "files_written": written, "url": f"https://github.com/{full}"}


@tool(
    "github_list_repos",
    "List the user's GitHub repositories, newest first.",
    OBJ({"limit": I("How many (default 20)")}),
)
def github_list_repos(limit: int = 20) -> dict[str, Any]:
    repos = _call("GET", "/user/repos", params={"per_page": min(limit, 100), "sort": "updated"})
    return {
        "repos": [
            {"name": r["full_name"], "private": r["private"], "url": r["html_url"], "updated": r["updated_at"]}
            for r in repos[:limit]
        ]
    }


@tool(
    "publish_code",
    "One shot: create a public repo (if it does not exist) and push the given files. "
    "Perfect for 'write me a program and put it on GitHub'.",
    OBJ(
        {
            "repo": S("Repo name, e.g. my-tool"),
            "files": ARR(
                "Files to push",
                OBJ(
                    {"path": S("Path inside repo"), "content": S("Full file text")},
                    required=["path", "content"],
                ),
            ),
            "description": S("Repo description"),
            "message": S("Commit message"),
        },
        required=["repo", "files"],
    ),
)
def publish_code(repo: str, files: list[dict[str, str]], description: str = "", message: str = "add code from pc-agent") -> dict[str, Any]:
    created = None
    try:
        created = github_create_repo(repo, description=description, private=False, auto_init=True)
    except RuntimeError as exc:
        if "already exists" not in str(exc):
            raise
    pushed = github_push_files(repo, files, message=message)
    return {"created": created, "pushed": pushed}
