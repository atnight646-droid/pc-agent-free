"""Team mode tool: run several independent jobs at once, then merge the answers."""
from __future__ import annotations

from typing import Any

from ..runtime import cfg, llm, memory
from ..team import Team
from .registry import ARR, B, I, OBJ, S, tool

MERGE_SYSTEM = (
    "You merge the results of several parallel assistant jobs into one short answer for "
    "the user. Keep every concrete fact, drop the repetition, use the user's language."
)


def _make_agent():
    """A fresh agent per worker: own conversation, own cancel flag, no confirmations."""
    from ..agent import Agent

    return Agent(cfg(), memory(), notify=lambda _m: None, confirm=lambda _p: False, llm=llm()).ask


def _merge(tasks: list[str], answers: list[str]) -> str:
    body = "\n\n".join(f"TASK: {t}\nRESULT: {a}" for t, a in zip(tasks, answers))
    try:
        reply = llm().chat(
            [{"role": "user", "text": body}],
            system=MERGE_SYSTEM,
            temperature=0.2,
        )
        return (reply.get("text") or "").strip()
    except Exception:  # noqa: BLE001 - fall back to a plain list
        return "\n".join(f"- {t}: {a}" for t, a in zip(tasks, answers))


@tool(
    "team_run",
    "Give several independent jobs at once and they run in parallel, then get merged into "
    "one answer. Good for 'check these 3 folders', 'write 3 files', 'compare 4 things'. "
    "Team workers cannot delete or uninstall anything.",
    OBJ(
        {
            "tasks": ARR("The separate jobs, 2-3 of them, each one clear on its own"),
            "merge": B("merge the answers into one reply (default true)"),
            "workers": I("How many at once (default 3, max 5)"),
        },
        required=["tasks"],
    ),
)
def team_run(tasks: list[str], merge: bool = True, workers: int = 3) -> dict[str, Any]:
    team = Team(_make_agent, merge_fn=_merge, max_workers=workers)
    result = team.run(tasks, merge=merge)
    if not result.get("merged") and result.get("results"):
        result["merged"] = "\n".join(
            f"- {r['task']}: {r['answer']}" for r in result["results"]
        )
    return result
