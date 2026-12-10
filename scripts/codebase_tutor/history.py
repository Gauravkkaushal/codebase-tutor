"""Git history intelligence: hotspots, ownership and "why is this code like this?".

Everything here is read from `git` (read-only commands) and labelled `history-observed`: it says what the history
records (commits, messages, authors, dates) — never why someone *thought* something. Shallow clones give partial
history; every result says so.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from pathlib import Path

from .snapshots import git, git_info

LABEL = "history-observed"
_PR = re.compile(r"(?:\(#|\bPR #|\bpull request #|Merge pull request #)(\d+)", re.I)
_ISSUE = re.compile(r"\b(?:fix(?:es|ed)?|close[sd]?|resolve[sd]?|refs?)\s+#(\d+)", re.I)
_BOT = re.compile(r"(\[bot\]|dependabot|renovate|github-actions|greenkeeper|snyk-bot)", re.I)


def _web_base(remote: str | None) -> str | None:
    """https://github.com/org/repo from an https or ssh remote (GitHub/GitLab/Bitbucket style); None otherwise."""
    if not remote:
        return None
    r = remote.strip()
    m = re.match(r"^git@([^:]+):(.+?)(?:\.git)?$", r) or re.match(r"^ssh://git@([^/]+)/(.+?)(?:\.git)?$", r)
    if m:
        return f"https://{m.group(1)}/{m.group(2)}"
    m = re.match(r"^https?://(?:[^@/]+@)?([^/]+)/(.+?)(?:\.git)?/?$", r)
    if m:
        return f"https://{m.group(1)}/{m.group(2)}"
    return None


def _links(subject: str, body: str, base: str | None) -> list:
    out = []
    text = f"{subject}\n{body}"
    for n in dict.fromkeys(_PR.findall(text)):
        out.append({"kind": "pull-request", "number": int(n), "url": f"{base}/pull/{n}" if base and "github" in base else None})
    for n in dict.fromkeys(_ISSUE.findall(text)):
        out.append({"kind": "issue", "number": int(n), "url": f"{base}/issues/{n}" if base and "github" in base else None})
    return out


def hotspots(root: Path, store, max_commits: int = 1000, limit: int = 20, include_bots: bool = False) -> dict:
    """Files that change often *and* are large: where bugs and the team's attention concentrate (Tornhill)."""
    root = Path(root)
    gi = git_info(root)
    if not gi.get("is_repo"):
        return {"available": False, "reason": "not a git repository", "label": LABEL}
    raw = git(root, "log", f"-n{int(max_commits)}", "--no-merges", "--relative", "--numstat", "--format=@@%H\x1f%an\x1f%at", timeout=120) or ""
    roles = {r["path"]: (r["role"], r["lines"] or 0) for r in store.q("SELECT path, role, lines FROM files")}
    stats = defaultdict(lambda: {"commits": 0, "churn": 0, "authors": defaultdict(int), "last": 0, "first": 0})
    commits = 0
    author = None
    ts = 0
    skip = False
    for ln in raw.splitlines():
        if ln.startswith("@@"):
            parts = ln[2:].split("\x1f")
            if len(parts) < 3:
                continue
            commits += 1
            author, ts = parts[1], int(parts[2] or 0)
            skip = bool(_BOT.search(author)) and not include_bots
            continue
        if skip or not ln.strip():
            continue
        cols = ln.split("\t")
        if len(cols) != 3:
            continue
        add, dele, path = cols
        if "=>" in path:  # rename: keep the new name
            path = re.sub(r"\{[^{}]*=> ([^{}]*)\}", r"\1", path).replace("//", "/")
            path = path.split(" => ")[-1]
        if path not in roles or roles[path][0] != "source":
            continue
        s = stats[path]
        s["commits"] += 1
        s["churn"] += (int(add) if add.isdigit() else 0) + (int(dele) if dele.isdigit() else 0)
        s["authors"][author] += 1
        s["last"] = max(s["last"], ts)
        s["first"] = ts if not s["first"] else min(s["first"], ts)
    rows = []
    for p, s in stats.items():
        lines = roles[p][1]
        score = s["commits"] * math.log2(lines + 2)
        top = sorted(s["authors"].items(), key=lambda kv: -kv[1])
        main_share = round(top[0][1] / s["commits"], 2) if top else 0
        rows.append({"file": p, "commits": s["commits"], "churn": s["churn"], "lines": lines, "score": round(score, 1),
                     "authors": len(s["authors"]), "main_author_share": main_share, "last_changed": s["last"],
                     "knowledge_risk": "single-owner" if len(s["authors"]) == 1 and s["commits"] >= 3 else None})
    rows.sort(key=lambda r: (-r["score"], r["file"]))
    notes = []
    if gi.get("shallow"):
        notes.append("Shallow clone: only part of the history is available; counts are lower bounds. "
                     "`git fetch --unshallow` (needs approval) gives the full picture.")
    if commits >= max_commits:
        notes.append(f"Only the latest {max_commits} commits were analysed.")
    return {"available": True, "label": LABEL, "commits_analysed": commits, "hotspots": rows[:limit],
            "method": "score = commits touching the file × log2(lines); merges and bot authors excluded",
            "notes": notes}


def why(root: Path, path: str, start: int | None = None, end: int | None = None, limit: int = 12) -> dict:
    """Commits that shaped a file or a line range (git log -L), with messages, linked PRs/issues and blame owners."""
    root = Path(root)
    gi = git_info(root)
    if not gi.get("is_repo"):
        return {"available": False, "reason": "not a git repository", "label": LABEL}
    fmt = "--format=@@%H\x1f%an\x1f%ad\x1f%s\x1f%b\x1e"
    if start and end:
        raw = git(root, "log", f"-n{limit}", "-s", "--date=short", fmt, f"-L{int(start)},{int(end)}:{path}", timeout=120)
        scope = f"{path}:{start}-{end}"
        if raw is None:  # -L fails on files git does not know; fall back to the whole file
            raw = git(root, "log", f"-n{limit}", "--follow", "--date=short", fmt, "--", path, timeout=120)
            scope = path
    else:
        raw = git(root, "log", f"-n{limit}", "--follow", "--date=short", fmt, "--", path, timeout=120)
        scope = path
    base = _web_base(gi.get("remote"))
    commits = []
    for chunk in (raw or "").split("\x1e"):
        chunk = chunk.strip("\n")
        if "@@" not in chunk:
            continue
        chunk = chunk[chunk.index("@@") + 2:]
        parts = chunk.split("\x1f")
        if len(parts) < 4:
            continue
        h, a, d, s = parts[:4]
        body = (parts[4] if len(parts) > 4 else "").strip()
        body_lines = [b for b in body.splitlines() if b.strip() and not b.lower().startswith(("signed-off-by", "co-authored-by"))]
        commits.append({"commit": h[:12], "author": a, "date": d, "subject": s.strip(), "body": "\n".join(body_lines[:6]),
                        "links": _links(s, body, base), "commit_url": f"{base}/commit/{h}" if base and "github" in base else None})
    owners = []
    if start and end:
        bl = git(root, "blame", "--line-porcelain", f"-L{int(start)},{int(end)}", "--", path, timeout=120) or ""
        count = defaultdict(int)
        for ln in bl.splitlines():
            if ln.startswith("author "):
                count[ln[7:]] += 1
        owners = [{"author": k, "lines": v} for k, v in sorted(count.items(), key=lambda kv: -kv[1])]
    notes = []
    if gi.get("shallow"):
        notes.append("Shallow clone: older commits are missing, so the original reason may not be visible.")
    if not commits:
        notes.append("No commits found for this scope (new/untracked file, or history not available).")
    else:
        notes.append("Commit messages record what authors wrote at the time; treat them as context, not as proof of current behaviour.")
    return {"available": True, "label": LABEL, "scope": scope, "commits": commits, "line_owners": owners, "notes": notes}


def recent_activity(root: Path, days: int = 90, limit: int = 8) -> list:
    """Top-level areas with the most commits in the last `days` days — where the team is working now."""
    raw = git(Path(root), "log", f"--since={int(days)}.days", "--no-merges", "--relative", "--name-only", "--format=@@", timeout=120) or ""
    area = defaultdict(int)
    for ln in raw.splitlines():
        if ln and not ln.startswith("@@"):
            parts = ln.split("/")
            area[parts[0] if len(parts) > 1 else "(root files)"] += 1
    return [{"area": k, "file_changes": v} for k, v in sorted(area.items(), key=lambda kv: -kv[1])[:limit]]


def format_hotspots(res: dict) -> str:
    if not res.get("available"):
        return f"History not available: {res.get('reason')}"
    out = [f"Hotspots ({res['commits_analysed']} commits analysed; {res['method']}) [{LABEL}]"]
    for i, h in enumerate(res["hotspots"], 1):
        risk = "  ⚠ single owner" if h["knowledge_risk"] else ""
        out.append(f"{i:>2}. {h['file']} — {h['commits']} commits, {h['lines']} lines, {h['authors']} author(s){risk}")
    out += [f"Note: {n}" for n in res["notes"]]
    return "\n".join(out)


def format_why(res: dict) -> str:
    if not res.get("available"):
        return f"History not available: {res.get('reason')}"
    out = [f"History of {res['scope']} [{LABEL}]"]
    for c in res["commits"]:
        links = ", ".join(f"{l['kind']} #{l['number']}" + (f" {l['url']}" if l.get("url") else "") for l in c["links"])
        out.append(f"- {c['date']} {c['commit']} {c['author']}: {c['subject']}" + (f"  ({links})" if links else ""))
        for b in c["body"].splitlines()[:3]:
            out.append(f"    {b}")
    if res["line_owners"]:
        out.append("Current line owners (git blame): " + ", ".join(f"{o['author']} ({o['lines']})" for o in res["line_owners"][:5]))
    out += [f"Note: {n}" for n in res["notes"]]
    return "\n".join(out)
