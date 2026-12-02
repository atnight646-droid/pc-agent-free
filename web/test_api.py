"""API tests for the Sakha website - no server, no network.

    python web/test_api.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

WEB = Path(__file__).resolve().parent
sys.path.insert(0, str(WEB))

os.environ["SAKHA_DB"] = str(Path(tempfile.mkdtemp(prefix="sakha-site-")) / "test.db")
os.environ["SAKHA_ADMIN"] = "test-token"

import app as webapp  # noqa: E402

failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'  ' + detail if detail else ''}")
    if not ok:
        failures.append(name)


def main() -> int:
    app = webapp.app
    app.config.update(TESTING=True)
    client = app.test_client()

    # page + meta
    page = client.get("/")
    check("landing page served", page.status_code == 200 and b"Sakha" in page.data)
    check("page has the install button", b"install-btn" in page.data)
    check("page has no review form", b"review-form" not in page.data)
    check("page has no comment form", b"comment-form" not in page.data)
    check("page loads app.js", b"app.js" in page.data)
    check("page loads the 3D bot", b"bot3d" in page.data)
    check("footer links to the repo", b"github.com/atnight646-droid/pc-agent-free" in page.data)
    check("footer offers a stable ZIP link", b"archive/refs/heads/main.zip" in page.data)
    check("healthz", client.get("/healthz").get_json()["ok"] is True)
    meta = client.get("/api/meta").get_json()
    check("meta has repo", "github.com" in meta["repo"])
    ps1 = client.get("/install.ps1")
    check("installer served as text", ps1.status_code == 200 and b"python" in ps1.data.lower())

    # comments
    empty = client.get("/api/comments").get_json()
    check("comments start empty", empty["count"] == 0)

    made = client.post("/api/comments", json={"name": "At Night", "text": "Darun kaj kore!"})
    check("comment created", made.status_code == 201)
    comment = made.get_json()["comment"]
    check("comment has an id", comment["id"] > 0 and comment["likes"] == 0)

    short = client.post("/api/comments", json={"name": "x", "text": "a"})
    check("too short comment rejected", short.status_code == 400)

    nasty = client.post("/api/comments", json={"name": "<b>evil</b>", "text": "<script>x</script> hello http://spam.example"})
    body = nasty.get_json()["comment"]
    check("html stripped", "<script>" not in body["text"] and "<b>" not in body["name"])
    check("links neutralised", "spam.example" not in body["text"])

    # likes
    first = client.post(f"/api/comments/{comment['id']}/like").get_json()
    check("like counted", first["counted"] is True and first["likes"] == 1)
    second = client.post(f"/api/comments/{comment['id']}/like").get_json()
    check("same ip cannot like twice", second["counted"] is False and second["likes"] == 1)
    missing = client.post("/api/comments/9999/like")
    check("like on missing comment 404", missing.status_code == 404)

    # reviews
    bad = client.post("/api/reviews", json={"name": "x", "rating": 9, "text": "nope"})
    check("rating outside 1-5 rejected", bad.status_code == 400)

    review = client.post("/api/reviews", json={"name": "Rina", "rating": 5, "text": "PDF banano ta darun"}).get_json()["review"]
    check("review created", review["rating"] == 5 and review["id"] > 0)
    check("review like works", client.post(f"/api/reviews/{review['id']}/like").get_json()["likes"] == 1)

    listed = client.get("/api/reviews").get_json()
    check("review listed newest first", listed["reviews"][0]["id"] == review["id"])

    stats = client.get("/api/stats").get_json()
    check("stats count reviews", stats["reviews"] == 1)
    check("stats average rating", stats["average_rating"] == 5.0)
    check("stats count comments", stats["comments"] == 2)

    # moderation
    check("moderation needs a token", client.post("/api/moderation", json={"kind": "comments", "id": comment["id"]}).status_code == 403)
    hidden = client.post("/api/moderation?token=test-token",
                         json={"kind": "comments", "id": comment["id"], "hidden": True})
    check("moderation hides a comment", hidden.status_code == 200)
    after = client.get("/api/comments").get_json()
    check("hidden comment is gone from the list",
          all(c["id"] != comment["id"] for c in after["comments"]))

    print()
    if failures:
        print(f"{len(failures)} FAILED: {', '.join(failures)}")
        return 1
    print("all site checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
