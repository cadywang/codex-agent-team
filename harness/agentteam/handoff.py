"""Turn one finished stage into something the next stage can actually read.

The original harness told the coding stage "a plan already exists" and then
passed it one line: ``previous stages: research=pass``. The plan itself sat in
the run directory, outside the target repository, with no path in the prompt --
so every downstream stage silently re-derived it. This module is the single
place that decides how a stage is handed on, so the rule cannot drift between
roles.

Borrowed from spec-kit and BMAD: the artefact, not the transcript, is the
handoff. A stage writes a file; the next stage is shown that file.
"""

from __future__ import annotations

import json
import pathlib
from dataclasses import dataclass
from typing import List, Optional, Sequence

from . import verdict as verdicts

# Budgets are in characters, not tokens: the point is to stop one runaway
# message from crowding out the task, not to model a tokeniser.
MAX_PLAN_CHARS = 9000
MAX_ARTIFACT_CHARS = 6000
MAX_TOTAL_CHARS = 18000

# The stage whose output is the foundation of everything after it.
PLAN_ROLE = "research"


@dataclass(frozen=True)
class Artifact:
    """What one finished stage leaves behind for the next one."""

    role: str
    status: str
    payload: Optional[dict]
    text: str

    @property
    def empty(self) -> bool:
        return not self.text.strip()

    @property
    def kind(self) -> str:
        return "json" if self.payload is not None else "text"


def build(role: str, status: str, message: str) -> Artifact:
    """Parse a final message into an artifact, keeping the text as it was."""
    text = (message or "").strip()
    return Artifact(role=role, status=status, payload=_first_object(text), text=text)


def save(directory, artifact: Artifact) -> Optional[pathlib.Path]:
    """Write the artifact next to the stage's other evidence.

    A structured message is stored twice on purpose: ``artifact.json`` for a
    machine that wants the plan, ``artifact.md`` for the human reading the run
    afterwards.
    """
    if artifact.empty:
        return None
    directory = pathlib.Path(directory)
    if artifact.payload is not None:
        target = directory / "artifact.json"
        body = json.dumps(artifact.payload, indent=2, ensure_ascii=False)
    else:
        target = directory / "artifact.md"
        body = artifact.text
    target.write_text(body + "\n", encoding="utf-8", newline="\n")
    return target


def load(directory, role: str, status: str = "") -> Optional[Artifact]:
    """Read back a saved artifact, for ``--resume`` and for the self-tests."""
    directory = pathlib.Path(directory)
    structured = directory / "artifact.json"
    if structured.is_file():
        try:
            payload = json.loads(structured.read_text(encoding="utf-8"))
        except ValueError:
            payload = None
        if isinstance(payload, dict):
            return Artifact(role=role, status=status, payload=payload,
                            text=json.dumps(payload, indent=2, ensure_ascii=False))
    prose = directory / "artifact.md"
    if prose.is_file():
        return Artifact(role=role, status=status, payload=None,
                        text=prose.read_text(encoding="utf-8"))
    return None


def render(artifacts: Sequence[Artifact], reserved: str = "") -> str:
    """Render the handoff block, or "" when there is nothing to hand over.

    ``reserved`` is text the caller is going to add anyway (the failure note
    for the debug stage); it is charged against the total budget so a stage
    cannot end up with a prompt that is all history and no instruction.
    """
    usable = [item for item in artifacts if not item.empty]
    if not usable:
        return ""

    budget = MAX_TOTAL_CHARS - len(reserved)
    ordered = ([item for item in usable if item.role == PLAN_ROLE]
               + [item for item in usable if item.role != PLAN_ROLE])

    blocks: List[str] = []
    for artifact in ordered:
        cap = MAX_PLAN_CHARS if artifact.role == PLAN_ROLE else MAX_ARTIFACT_CHARS
        allowed = min(cap, budget)
        if allowed < 200:
            blocks.append("### %s (%s)\n"
                          "(omitted: the handoff budget is exhausted)\n"
                          % (artifact.role, artifact.status))
            budget -= len(blocks[-1])
            continue
        block = _block(artifact, allowed)
        blocks.append(block)
        budget -= len(block)
    return "\n".join(blocks)


def _block(artifact: Artifact, limit: int) -> str:
    if artifact.role == PLAN_ROLE and artifact.payload is not None:
        body = _render_plan(artifact.payload)
    elif artifact.payload is not None and "verdict" in artifact.payload:
        body = _render_verdict(artifact.payload)
    else:
        body = artifact.text
    body = _trim(body, limit)
    return "### %s (%s)\n%s\n" % (artifact.role, artifact.status, body)


def _render_plan(payload: dict) -> str:
    """A plan as prose: a model reads a numbered list better than raw JSON."""
    lines = []
    goal = str(payload.get("goal") or "").strip()
    if goal:
        lines.append("goal: %s" % goal)
    paths = payload.get("relevant_paths")
    if isinstance(paths, list) and paths:
        lines.append("paths: %s" % ", ".join(str(path) for path in paths))
    steps = payload.get("steps")
    if isinstance(steps, list) and steps:
        lines.append("")
        for index, step in enumerate(steps, 1):
            if not isinstance(step, dict):
                continue
            action = str(step.get("action") or "").strip()
            rationale = str(step.get("rationale") or "").strip()
            line = "%d. %s" % (index, action)
            if rationale:
                line += "  (%s)" % rationale
            lines.append(line)
    risks = payload.get("risks")
    if isinstance(risks, list) and risks:
        lines += ["", "risks:"] + ["- %s" % str(risk) for risk in risks]
    verification = str(payload.get("verification") or "").strip()
    if verification:
        lines += ["", "verification: %s" % verification]
    return "\n".join(lines) if lines else json.dumps(payload, indent=2, ensure_ascii=False)


def _render_verdict(payload: dict) -> str:
    lines = ["verdict: %s" % payload.get("verdict", "?")]
    summary = str(payload.get("summary") or "").strip()
    if summary:
        lines.append("summary: %s" % summary)
    detail = verdicts.describe(payload)
    if detail:
        lines += ["", detail]
    checks = payload.get("checks")
    if isinstance(checks, list) and checks:
        lines += ["", "checks:"] + ["- %s" % str(check) for check in checks]
    return "\n".join(lines)


def _trim(text: str, limit: int) -> str:
    """Cut on a line boundary so a truncated block still reads as prose."""
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    newline = cut.rfind("\n")
    if newline > limit // 2:
        cut = cut[:newline]
    return cut.rstrip() + "\n... (truncated by the harness)"


def _first_object(text: str) -> Optional[dict]:
    """The first JSON object embedded anywhere in the message, if any.

    Models wrap their JSON in fences and occasionally in a sentence, so a plain
    ``json.loads`` is not enough. Same scan as ``verdict._objects``, stopping
    at the first hit.
    """
    start = text.find("{")
    decoder = json.JSONDecoder()
    while start >= 0:
        try:
            value, end = decoder.raw_decode(text, start)
        except ValueError:
            start = text.find("{", start + 1)
            continue
        if isinstance(value, dict):
            return value
        start = text.find("{", end)
    return None