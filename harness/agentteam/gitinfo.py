"""The few git facts the harness needs, without a dependency.

Every function returns ``None`` instead of raising when the directory is not a
git tree: a team also has to be able to work on an extracted source tarball.

The harness -- not the model -- decides what the workspace looks like. A review
prompt that says "look at the diff" makes the model guess the range; a prompt
that carries ``git diff --stat <baseline>`` does not.
"""

from __future__ import annotations

import hashlib
import subprocess
from typing import List, Optional, Sequence


def _git(workdir, args: Sequence[str]) -> Optional[str]:
    try:
        completed = subprocess.run(
            ["git"] + list(args),
            cwd=str(workdir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError:
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout


def head(workdir) -> Optional[str]:
    """The commit the workspace is on, or None outside a git tree."""
    out = _git(workdir, ["rev-parse", "HEAD"])
    return out.strip() if out else None


def status(workdir) -> Optional[str]:
    """``git status --porcelain`` with every untracked file listed."""
    return _git(workdir, ["status", "--porcelain", "--untracked-files=all"])


def diff(workdir, against: str) -> Optional[str]:
    """Tracked changes between ``against`` and the working tree."""
    return _git(workdir, ["diff", "--no-color", against])


def diff_stat(workdir, against: str) -> Optional[str]:
    """The one-screen summary of :func:`diff`."""
    return _git(workdir, ["diff", "--stat", "--no-color", against])


def untracked(workdir) -> List[str]:
    """Paths git reports as untracked; ``diff`` alone would never show them."""
    return [line[3:] for line in (status(workdir) or "").splitlines()
            if line.startswith("?? ")]


def snapshot(workdir, baseline: Optional[str]) -> dict:
    """A comparable fingerprint of the workspace, for the read-only check.

    ``baseline`` is the commit the run started from. Diffing against it instead
    of against the index is what catches a role that commits its own work: the
    index would go back to clean, the baseline does not move.
    """
    marker = baseline or "HEAD"
    text = diff(workdir, marker)
    return {
        "head": head(workdir),
        "diff_digest": (hashlib.sha256(text.encode("utf-8")).hexdigest()
                        if text is not None else None),
        "untracked": untracked(workdir),
    }


def describe(workdir, baseline: Optional[str], limit: int = 4000) -> str:
    """The diff summary block that a gate prompt gets handed.

    Returns an empty string when there is nothing to say, so the caller can
    drop the whole section instead of printing an empty heading.
    """
    if baseline is None:
        return ""
    stat = (diff_stat(workdir, baseline) or "").strip()
    leftovers = untracked(workdir)
    if not stat and not leftovers:
        return ""
    lines = []
    if stat:
        lines.append("Tracked changes (`git diff --stat %s`):" % baseline[:12])
        lines.append("")
        lines.append(stat[:limit])
    if leftovers:
        if lines:
            lines.append("")
        lines.append("Untracked files (`git status`):")
        lines.append("")
        lines += ["  " + path for path in leftovers[:100]]
        if len(leftovers) > 100:
            lines.append("  ... and %d more" % (len(leftovers) - 100))
    return "\n".join(lines)