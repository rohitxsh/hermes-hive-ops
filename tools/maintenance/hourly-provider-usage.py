#!/usr/bin/env python3
"""Hourly account usage report; uses existing read-only quota readers, no LLM."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import math
import re
import subprocess
import shutil
import json
import os
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path.home() / "agents/src/quota"))
import quota_lib as q


def reset_summary(value, now):
    try:
        reset = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if reset.tzinfo is None:
            return "reset unavailable"
        remaining = (reset - now).total_seconds()
    except (TypeError, ValueError, OverflowError):
        return "reset unavailable"
    stamp = reset.astimezone().strftime("%d %b %Y, %H:%M %Z")
    if remaining <= 0:
        return f"reset {stamp} (time passed; awaiting provider refresh)"
    minutes = math.ceil(remaining / 60)
    days, minutes = divmod(minutes, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    return f"resets {stamp} ({days}d {hours}h {minutes}m remaining)"


def metric(windows, label, now):
    if windows is None:
        return "unavailable"
    window = next((w for w in windows if w.get("label") == label), None)
    if window is None:
        return "not reported by provider"
    try:
        used = float(window["used"])
        if not math.isfinite(used) or not 0 <= used <= 100:
            return "unavailable"
    except (KeyError, TypeError, ValueError):
        return "unavailable"
    return f"{used:g}% used · {reset_summary(window.get('resets_at'), now)}"


def fetch(provider):
    try:
        return q.usage(provider, fresh=True)
    except Exception:
        # Never include raw errors: upstream exceptions may contain credentials.
        return None


ACTIONS_MULTIPLIER = {"actions_linux": 1, "actions_windows": 2, "actions_macos": 10}  # GitHub's included-minute rates


PLAN_MINUTES = {"free": 2000, "team": 3000, "enterprise": 50000}  # GitHub's included private-repo minutes


def gh_json(*args, timeout=60):
    gh = shutil.which("gh") or os.path.expanduser("~/.local/bin/gh")
    r = subprocess.run([gh, "api", *args], capture_output=True, text=True, timeout=timeout)
    return json.loads(r.stdout or "null")


def actions_line():
    """GitHub-hosted Actions minutes for GITHUB_BILLING_ORG this month against the org plan's included minutes
    (GITHUB_ACTIONS_INCLUDED_MINUTES overrides). Hosted jobs stop starting once they are used up."""
    org = os.environ.get("GITHUB_BILLING_ORG")
    if not org:
        return None
    try:
        items = (gh_json(f"organizations/{org}/settings/billing/usage/summary") or {}).get("usageItems") or []
        plan = ((gh_json(f"orgs/{org}") or {}).get("plan") or {}).get("name", "free")
    except (OSError, ValueError, subprocess.SubprocessError):
        return f"- **GitHub Actions ({org}):** unavailable"
    used = sum(float(i.get("grossQuantity") or 0) * ACTIONS_MULTIPLIER[i.get("sku")]
               for i in items if i.get("sku") in ACTIONS_MULTIPLIER)
    try:
        included = float(os.environ.get("GITHUB_ACTIONS_INCLUDED_MINUTES") or PLAN_MINUTES.get(plan, 2000))
    except ValueError:
        included = float(PLAN_MINUTES.get(plan, 2000))
    pct = used / included * 100 if included else 0
    line = (f"- **GitHub Actions ({org}, {plan} plan):** {used:.0f} of {included:.0f} included minutes used this month "
            f"({pct:.0f}%)")
    if pct >= 100:
        line += ". ⚠️ Used up: GitHub-hosted jobs won't start until next month; jobs on other runners keep going."
    elif pct >= 80:
        line += ". ⚠️ Nearly used up: move jobs to other runners or slow CI down before it stops."
    return line


BLACKSMITH_FREE = 3000  # free x64 2-vCPU minutes per org per month (docs.blacksmith.sh/blacksmith-runners/pricing)
BLACKSMITH_RATE = 0.004  # USD per x64 2-vCPU minute after the free minutes (list price; the billing page is exact)
BLACKSMITH_CACHE = Path.home() / ".hermes/cache/blacksmith-usage.json"


def blacksmith_minutes(job):
    """Billed 2-vCPU-equivalent minutes for one job on a blacksmith-* runner, else 0: the run time rounded up to a
    whole minute, times vCPUs/2, times 0.625 on ARM."""
    label = next((l for l in job.get("labels") or [] if l.startswith("blacksmith-")), None)
    if not label or not job.get("started_at") or not job.get("completed_at"):
        return 0.0
    secs = (datetime.fromisoformat(job["completed_at"].replace("Z", "+00:00"))
            - datetime.fromisoformat(job["started_at"].replace("Z", "+00:00"))).total_seconds()
    m = re.search(r"(\d+)vcpu", label)
    rate = (int(m.group(1)) / 2 if m else 1) * (0.625 if "arm" in label else 1)
    return math.ceil(max(secs, 0) / 60) * rate


def blacksmith_line(now, max_new=400):
    """Blacksmith runner minutes this month for BLACKSMITH_REPOS (comma list of owner/repo), counted from the jobs'
    GitHub records. Finished runs are cached, so each report only reads new runs."""
    repos = [r.strip() for r in os.environ.get("BLACKSMITH_REPOS", "").split(",") if r.strip()]
    if not repos:
        return None
    month = now.strftime("%Y-%m")
    try:
        cache = json.loads(BLACKSMITH_CACHE.read_text())
    except (OSError, ValueError):
        cache = {}
    if cache.get("month") != month:
        cache = {"month": month, "runs": {}}
    done, todo = cache["runs"], []
    try:
        for repo in repos:
            pages = gh_json("--paginate", "--slurp",
                            f"repos/{repo}/actions/runs?per_page=100&created=>={month}-01", timeout=120) or []
            for page in pages:
                for run in page.get("workflow_runs") or []:
                    key = f"{repo}#{run['id']}#{run.get('run_attempt', 1)}"
                    if key not in done:
                        todo.append((key, repo, run))
    except (OSError, ValueError, subprocess.SubprocessError):
        return "- **Blacksmith:** unavailable"

    def jobs(item):
        key, repo, run = item
        try:
            data = gh_json("--paginate", "--slurp", f"repos/{repo}/actions/runs/{run['id']}/jobs?filter=all&per_page=100")
            return key, run.get("status") == "completed", sum(blacksmith_minutes(j) for p in data or [] for j in p["jobs"])
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            return key, False, 0.0   # one unreadable run must not sink the whole report; it is retried next time

    live, partial = 0.0, len(todo) > max_new
    with ThreadPoolExecutor(max_workers=8) as pool:
        for key, finished, minutes in pool.map(lambda i: jobs(i), todo[:max_new]):
            if finished:
                done[key] = minutes
            else:
                live += minutes
    BLACKSMITH_CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = BLACKSMITH_CACHE.with_suffix(".tmp"); tmp.write_text(json.dumps(cache)); tmp.replace(BLACKSMITH_CACHE)
    used = sum(done.values()) + live
    pct = used / BLACKSMITH_FREE * 100
    line = (f"- **Blacksmith:** about {used:.0f} of {BLACKSMITH_FREE} free minutes used this month ({pct:.0f}%; "
            "2-vCPU minutes, a 4-vCPU minute counts as 2)")
    if partial:
        line += f", still counting {len(todo) - max_new} older runs"
    if used > BLACKSMITH_FREE:  # paid usage is expected (card and spend limit on file): report it, no warning
        line += f"; about {used - BLACKSMITH_FREE:.0f} paid minutes, roughly ${(used - BLACKSMITH_FREE) * BLACKSMITH_RATE:.2f}"
    return line


MODEL_NAMES = {"fable": "Fable/Mythos"}  # the provider bills Mythos 5.2 under the Fable weekly limit


def model_windows(windows):
    """(title, label) for each model-scoped window (separate per-model limits, e.g. Fable weekly)."""
    out = []
    for w in windows or []:
        model = w.get("model")
        if model and w.get("label"):
            period = w["label"].split()[-1] if " " in w["label"] else w["label"]
            out.append((f"{MODEL_NAMES.get(model, model.title())} {period}", w["label"]))
    return out


def main():
    with ThreadPoolExecutor(max_workers=2) as pool:
        codex = pool.submit(fetch, "openai-codex")
        claude = pool.submit(fetch, "claude")
        readings = [("Codex", codex.result()), ("Claude", claude.result())]
    now = datetime.now(timezone.utc)
    stamp = now.astimezone().strftime("%d %b %Y, %H:%M %Z")
    # USAGE_POST_SILENT=1: Discord "@silent" message (visible, no push or sound; needs the team-notification patch).
    # It shares the heading line: alone on line 1, cron would read it as [SILENT] and post nothing.
    print(("@silent " if os.environ.get("USAGE_POST_SILENT") == "1" else "") + f"**Account usage — {stamp}**")
    for name, windows in readings:
        labels = [("weekly", "weekly")] if name == "Codex" else [("5h", "5-hour"), ("weekly", "weekly")]
        has = {w.get("label") for w in windows or []}
        if name == "Codex" and "weekly" not in has and "limit" in has:  # a used-up account reports one "limit" window
            labels = [("limit", "limit")]
        for title, label in labels:
            print(f"- **{name} {title}:** {metric(windows, label, now)}")
        for title, label in model_windows(windows):  # e.g. Fable weekly: Mythos's separate weekly limit
            print(f"- **{name} {title}:** {metric(windows, label, now)}")
    for extra in (actions_line(), blacksmith_line(now)):
        if extra:
            print(extra)
    full = [name for name, windows in readings
            if any((w.get("used") or 0) >= 100 for w in windows or [] if not w.get("model"))]
    if full:  # a reset can sometimes be claimed on the provider's account page before the scheduled one
        print(f"- ⚠️ **{' and '.join(full)} at 100%:** check whether a limit reset is available for the account.")
    for name, windows in readings:
        for title, label in model_windows(windows):
            w = next(x for x in windows if x.get("label") == label)
            if (w.get("used") or 0) >= 100:
                print(f"- ⚠️ **{name} {title} at 100%:** only that model waits for its reset; other {name} models "
                      "keep running.")


def selftest():
    ws = [{"label": "5-hour", "used": 10}, {"label": "weekly", "used": 56},
          {"label": "Fable weekly", "used": 100, "model": "fable"}]
    assert model_windows(ws) == [("Fable/Mythos weekly", "Fable weekly")]
    assert model_windows([{"label": "weekly", "used": 5}]) == [] and model_windows(None) == []
    assert model_windows([{"label": "Opus weekly", "used": 1, "model": "opus"}]) == [("Opus weekly", "Opus weekly")]
    j = {"labels": ["blacksmith-4vcpu-ubuntu-2404"], "started_at": "2026-12-01T00:00:00Z",
         "completed_at": "2026-12-01T00:01:05Z"}
    assert blacksmith_minutes(j) == 4.0  # 65 s -> 2 min, 4 vCPU -> x2
    assert blacksmith_minutes({**j, "labels": ["ubuntu-latest"]}) == 0.0
    assert blacksmith_minutes({**j, "labels": ["blacksmith-2vcpu-ubuntu-2404-arm"]}) == 1.25
    assert blacksmith_minutes({**j, "completed_at": None}) == 0.0
    print("selftest ok")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
