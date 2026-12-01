"""Google Drive tools (OAuth with the user's own credentials.json).

Setup (once):
  1. console.cloud.google.com -> new project -> enable "Google Drive API"
  2. OAuth consent screen -> External -> add yourself as a test user
  3. Credentials -> OAuth client ID -> Desktop app -> download JSON
  4. Settings > "Drive credentials" -> paste the path of that JSON
  5. First Drive tool call opens the browser for consent; the token is saved
     next to the config, so it asks only once.
"""
from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any

from ..config import app_dir
from ..runtime import cfg
from .registry import I, OBJ, S, tool

SCOPES = ["https://www.googleapis.com/auth/drive"]
_service_cache: Any = None


def _service():
    global _service_cache
    if _service_cache is not None:
        return _service_cache

    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "Drive libs nei. Chalao: pip install google-api-python-client google-auth-oauthlib"
        ) from exc

    token_path = app_dir() / "drive-token.json"
    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            cred_file = (cfg().get("google_drive_credentials") or "").strip()
            if not cred_file or not Path(os.path.expandvars(cred_file)).is_file():
                raise RuntimeError(
                    "Google Drive credentials.json path set kora hoyni. "
                    "Settings > Drive credentials e nijer OAuth client JSON er path dao."
                )
            flow = InstalledAppFlow.from_client_secrets_file(os.path.expandvars(cred_file), SCOPES)
            creds = flow.run_local_server(port=0, prompt="consent")
        token_path.write_text(creds.to_json(), encoding="utf-8")

    _service_cache = build("drive", "v3", credentials=creds, cache_discovery=False)
    return _service_cache


def _fmt(f: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": f.get("id"),
        "name": f.get("name"),
        "type": f.get("mimeType"),
        "size": f.get("size"),
        "modified": f.get("modifiedTime"),
        "link": f.get("webViewLink"),
    }


@tool(
    "drive_status",
    "Check whether Google Drive is connected and show the account's storage quota.",
    OBJ({}),
)
def drive_status() -> dict[str, Any]:
    svc = _service()
    about = svc.about().get(fields="user,storageQuota").execute()
    quota = about.get("storageQuota", {})
    gb = lambda v: round(int(v) / (1024 ** 3), 2) if v else None  # noqa: E731
    return {
        "connected": True,
        "user": about.get("user", {}).get("emailAddress"),
        "limit_gb": gb(quota.get("limit")),
        "used_gb": gb(quota.get("usage")),
        "drive_used_gb": gb(quota.get("usageInDrive")),
        "trash_gb": gb(quota.get("usageInDriveTrash")),
    }


@tool(
    "drive_search",
    "Search Google Drive by file name. Read-only.",
    OBJ(
        {
            "name": S("Text in the file name"),
            "limit": I("How many results (default 20)"),
        },
        required=["name"],
    ),
)
def drive_search(name: str, limit: int = 20) -> dict[str, Any]:
    svc = _service()
    safe = name.replace("'", "\\'")
    res = (
        svc.files()
        .list(
            q=f"name contains '{safe}' and trashed = false",
            pageSize=min(limit, 100),
            fields="files(id,name,mimeType,size,modifiedTime,webViewLink)",
            orderBy="modifiedTime desc",
        )
        .execute()
    )
    return {"results": [_fmt(f) for f in res.get("files", [])]}


@tool(
    "drive_list",
    "List files in a Drive folder (or in My Drive root).",
    OBJ(
        {
            "folder_id": S("Folder id (blank = My Drive root)"),
            "limit": I("How many (default 25)"),
        }
    ),
)
def drive_list(folder_id: str = "", limit: int = 25) -> dict[str, Any]:
    svc = _service()
    parent = folder_id.strip() or "root"
    res = (
        svc.files()
        .list(
            q=f"'{parent}' in parents and trashed = false",
            pageSize=min(limit, 100),
            fields="files(id,name,mimeType,size,modifiedTime,webViewLink)",
            orderBy="folder,name",
        )
        .execute()
    )
    return {"folder": parent, "files": [_fmt(f) for f in res.get("files", [])]}


@tool(
    "drive_upload",
    "Upload a local file to Google Drive.",
    OBJ(
        {
            "local_path": S("File on this PC"),
            "folder_id": S("Target Drive folder id (blank = My Drive root)"),
        },
        required=["local_path"],
    ),
)
def drive_upload(local_path: str, folder_id: str = "") -> dict[str, Any]:
    from googleapiclient.http import MediaFileUpload  # type: ignore

    svc = _service()
    p = Path(os.path.expandvars(os.path.expanduser(local_path)))
    if not p.is_file():
        return {"error": f"file nei: {p}"}
    meta: dict[str, Any] = {"name": p.name}
    if folder_id.strip():
        meta["parents"] = [folder_id.strip()]
    media = MediaFileUpload(str(p), resumable=True)
    created = svc.files().create(body=meta, media_body=media, fields="id,name,webViewLink,size").execute()
    return {"uploaded": created.get("name"), "id": created.get("id"), "link": created.get("webViewLink")}


@tool(
    "drive_download",
    "Download a Drive file to this PC.",
    OBJ(
        {
            "file_id": S("Drive file id"),
            "dest_path": S("Where to save it (folder or full path)"),
        },
        required=["file_id", "dest_path"],
    ),
)
def drive_download(file_id: str, dest_path: str) -> dict[str, Any]:
    from googleapiclient.http import MediaIoBaseDownload  # type: ignore

    svc = _service()
    meta = svc.files().get(file_id=file_id, fields="name").execute()
    dest = Path(os.path.expandvars(os.path.expanduser(dest_path)))
    if dest.is_dir() or not dest.suffix:
        dest.mkdir(parents=True, exist_ok=True)
        dest = dest / meta["name"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    buf = io.FileIO(str(dest), "wb")
    downloader = MediaIoBaseDownload(buf, svc.files().get_media(fileId=file_id))
    done = False
    while not done:
        _, done = downloader.next_chunk()
    buf.close()
    return {"saved": str(dest), "bytes": dest.stat().st_size}


@tool(
    "drive_mkdir",
    "Create a folder in Google Drive.",
    OBJ(
        {
            "name": S("Folder name"),
            "parent_id": S("Parent folder id (blank = My Drive root)"),
        },
        required=["name"],
    ),
)
def drive_mkdir(name: str, parent_id: str = "") -> dict[str, Any]:
    svc = _service()
    meta: dict[str, Any] = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
    if parent_id.strip():
        meta["parents"] = [parent_id.strip()]
    created = svc.files().create(body=meta, fields="id,name,webViewLink").execute()
    return {"id": created.get("id"), "name": created.get("name"), "link": created.get("webViewLink")}


@tool(
    "drive_trash",
    "Move a Drive file to the Drive trash (recoverable).",
    OBJ({"file_id": S("Drive file id")}, required=["file_id"]),
    destructive=True,
)
def drive_trash(file_id: str) -> dict[str, Any]:
    svc = _service()
    svc.files().update(fileId=file_id, body={"trashed": True}).execute()
    return {"trashed": file_id, "note": "Drive trash e ache, 30 din er moddhe restore kora jabe"}


@tool(
    "drive_empty_trash",
    "Permanently delete everything in the Google Drive trash. IRREVERSIBLE.",
    OBJ({}),
    destructive=True,
)
def drive_empty_trash() -> dict[str, Any]:
    svc = _service()
    svc.files().emptyTrash().execute()
    return {"done": True, "note": "Drive trash khali kora hoyeche"}
