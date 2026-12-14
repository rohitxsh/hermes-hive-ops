#!/usr/bin/python3
"""hermes-update-notice (the owner, 2026-10-30): tell the owner in #assistant, once, when a new stable Hermes release is out:
a headline (new version, installed version, date), a short bullet changelog for every stable release newer than the
installed one, the release link, and one small line with the local-patch risk and how to ask for the update. One
message, readable at a glance (2026-12-15): the raw GitHub notes are never pasted. No reminders: each release tag is
announced at most once (state in ~/agents/hermes-update-notice.json). No LLM; prints nothing when there is nothing new.
Usage: hermes-update-notice [--dry-run] [--preview]   (--preview prints the message even if already announced)"""
import json
import os
import re
import subprocess
import sys
import urllib.request

HOME = os.path.expanduser("~")
STATE = f"{HOME}/agents/hermes-update-notice.json"
API = "https://api.github.com/repos/NousResearch/hermes-agent/releases?per_page=30"
SRC = f"{HOME}/.hermes/hermes-agent"
MAX_BULLETS = 12   # across all the releases listed; the post stays one Discord message
BULLET_CHARS = 140


def get(url):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "hermes-update-notice"})
    return json.load(urllib.request.urlopen(req, timeout=30))


def installed():
    # The CLI is slow to start when many cron jobs fire at the same minute (over 60 s seen),
    # so retry once with a longer timeout before failing the run.
    for t in (90, 240):
        try:
            out = subprocess.run([f"{HOME}/.local/bin/hermes", "--version"], capture_output=True, text=True,
                                 timeout=t, stdin=subprocess.DEVNULL).stdout
            break
        except subprocess.TimeoutExpired:
            if t == 240:
                raise
    m = re.search(r"\bv(\d+\.\d+\.\d+)", out)
    assert m, f"can't read the installed version from: {out[:120]!r}"
    return m.group(1)


def newer(a, b):
    return tuple(map(int, a.split("."))) > tuple(map(int, b.split(".")))


def git(*args):
    return subprocess.run(["git", "-C", SRC, *args], capture_output=True, text=True, timeout=300, check=True).stdout


def patched_files():
    """Files our local patches change: everything modified or added in Hermes's git tree."""
    return {line[3:].strip() for line in git("status", "--porcelain").splitlines() if line[3:].strip().endswith(".py")}


def release_changes(have, tag, patched):
    """Which patched files the release touches. Fetches only the new tag; the working tree is not changed."""
    git("fetch", "--quiet", "--no-tags", "origin", f"refs/tags/{tag}:refs/tags/{tag}")
    return set(git("diff", "--name-only", f"v{have}", tag, "--", *sorted(patched)).split())


def risk(patched, changed, notes):
    """Short: low / medium / high risk for our local patches, from how many patched files the release touches."""
    hit = sorted(patched & changed)
    breaking = bool(re.search(r"\bbreaking\b", notes, re.I))
    level = "high" if len(hit) > 3 else "medium" if hit or breaking else "low"
    return (f"local patches: {level} risk ({len(hit)} of {len(patched)} patched files change"
            + ("; notes mention breaking changes" if breaking else "") + ")")


def clip(text, n=BULLET_CHARS):
    text = " ".join(text.split())
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def changes(body):
    """The release's changes as short plain bullets. Takes the bullet lists under change headings (Features, Fixes, …)
    when the notes have them, else the "Also in the window …: a; b; c" sentence stable roll-ups use; never the
    download tables, statistics, per-platform update steps or CI notes."""
    body = re.sub(r"<!--.*?-->", "", body or "", flags=re.S)
    out, take = [], False
    for line in body.splitlines():
        h = re.match(r"^#{2,3}\s+(.*)", line)
        if h:
            take = bool(re.search(r"feature|fix|improve|change|highlight|breaking|new|perform|security", h.group(1), re.I)) \
                and not re.search(r"updating|download|about this release|smoke", h.group(1), re.I)
            continue
        m = re.match(r"^\s*[-*]\s+(.*)", line)
        if take and m:
            t = re.sub(r"\s*\(\[`?[0-9a-f]{7,}`?\]\([^)]*\)\)", "", m.group(1))      # ([`sha`](url))
            t = re.sub(r"\s+[—-]\s+@[\w-]+(?:,\s*@[\w-]+)*\s*$", "", t)                # — @author
            t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)                            # [text](url) -> text
            t = re.sub(r"^([A-Z][\w-]*)\):\s*", lambda x: x.group(1) + ": ", t)        # "Voice): x" -> "Voice: x"
            if t.strip():
                out.append(t.strip())
    if not out:
        m = re.search(r"Also in the window[^:]*:\s*(.+?)(?:\.\s*(?:\n|$)|\n\n)", body, re.S)
        if m:
            text = " ".join(m.group(1).split())
            parts = text.split(";") if ";" in text else re.split(r",\s+(?=(?:and\s+)?[a-zA-Z`])", text)
            out = [re.sub(r"^and\s+", "", x.strip()) for x in parts if x.strip()]
    if not out:
        m = re.search(r"^>\s*(.+)$", body, re.M)
        if m and not m.group(1).startswith("[!"):
            out = [m.group(1)]
    return [clip(t[0].upper() + t[1:]) for t in out]


def nice_date(iso):
    try:
        import datetime
        return datetime.date.fromisoformat(iso[:10]).strftime("%-d %b %Y") if os.name != "nt" else iso[:10]
    except ValueError:
        return iso[:10]


def message(have, rels, risk_line):
    """rels: stable releases newer than the installed one, newest first."""
    top = rels[0]
    lines = [f"@nohere 🆕 **Hermes {top['tag_name']} is available** · installed v{have} · released {nice_date(top.get('published_at') or '')}"]
    budget = MAX_BULLETS
    for i, r in enumerate(rels[:3]):
        items = changes(r.get("body"))
        share = max(3, budget // (len(rels[:3]) - i))
        shown, budget = items[:share], budget - min(len(items), share)
        prs = re.search(r"\*\*([\d,]+) merged PRs\*\*", r.get("body") or "")
        head = (f"**What changed in {r['tag_name']}**" + (f" · {prs.group(1)} merged PRs" if prs else "")
                + (f" · [notes](<{r['html_url']}>)" if i else ""))
        lines += ["", head] + [f"- {t}" for t in shown]
        if len(items) > len(shown):
            lines.append(f"- …and {len(items) - len(shown)} more in the release notes")
        if not items:
            lines.append("- See the release notes: no summary was published.")
    lines += ["", f"**Release notes:** <{top['html_url']}>",
              f"-# {risk_line[0].upper() + risk_line[1:]} · to update, tell the assistant \"update Hermes\" · the only notice for {top['tag_name']}"]
    return "\n".join(lines)


def main():
    dry, preview = "--dry-run" in sys.argv, "--preview" in sys.argv
    have = installed()
    stable = [r for r in get(API) if not r.get("prerelease") and not r.get("draft")
              and re.fullmatch(r"v\d+\.\d+\.\d+", r.get("tag_name") or "")]
    rels = sorted((r for r in stable if newer(r["tag_name"].lstrip("v"), have)),
                  key=lambda r: tuple(map(int, r["tag_name"].lstrip("v").split("."))), reverse=True)
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    if not rels or (state.get("announced") == rels[0]["tag_name"] and not preview):
        if dry:
            print(f"nothing to post: installed v{have}, latest {rels[0]['tag_name'] if rels else 'v' + have}, "
                  f"already announced: {state.get('announced')}")
        return
    tag = rels[0]["tag_name"]
    try:
        patched = patched_files()
        risk_line = risk(patched, release_changes(have, tag, patched), " ".join(r.get("body") or "" for r in rels))
    except Exception as e:  # noqa: BLE001 - the notice still goes out, just without the estimate
        risk_line = f"local patches: risk not estimated ({type(e).__name__})"
    print(message(have, rels, risk_line))
    if not dry and not preview:
        state["announced"] = tag
        tmp = STATE + ".tmp"
        json.dump(state, open(tmp, "w"))
        os.replace(tmp, STATE)


if __name__ == "__main__":
    assert newer("0.23.0", "0.22.5") and not newer("0.22.5", "0.22.5") and newer("0.22.10", "0.22.9")
    assert risk({"a.py"}, {"b.py"}, "").startswith("local patches: low risk")
    assert risk({"a.py", "b.py"}, {"b.py"}, "").startswith("local patches: medium risk")
    assert risk(set("abcde"), set("abcde"), "").startswith("local patches: high risk")
    assert "breaking" in risk({"a.py"}, set(), "BREAKING: x")
    roll = ("# T\n\n> Patch release.\n\n<!-- X -->\n## About this release\n\nStats **146 merged PRs**.\n\nAlso in the window, "
            "undocumented here on purpose: composer autocomplete, like the CLI; model lists that refresh; plugin auto-update on by default.\n\n"
            "## Updating\n\n- CLI: `hermes update`.\n")
    assert changes(roll) == ["Composer autocomplete, like the CLI", "Model lists that refresh", "Plugin auto-update on by default"], changes(roll)
    lists = ("## ✨ Features\n\n- Voice): faster start ([`1f8241fb`](https://x/y))\n- Add [a plugin](https://x) — @someone\n"
             "## Downloads\n\n- DMG\n## 🐛 Bug Fixes\n- fix crash on resume\n")
    assert changes(lists) == ["Voice: faster start", "Add a plugin", "Fix crash on resume"], changes(lists)
    msg = message("1.0.2", [{"tag_name": "v1.0.4", "published_at": "2026-12-14T00:00:00Z", "html_url": "https://x/v1.0.4", "body": roll},
                            {"tag_name": "v1.0.3", "published_at": "2026-12-12T00:00:00Z", "html_url": "https://x/v1.0.3", "body": lists}],
                  "local patches: low risk (0 of 3 patched files change)")
    assert msg.startswith("@nohere 🆕 **Hermes v1.0.4 is available** · installed v1.0.2") and "**What changed in v1.0.3**" in msg
    assert "146 merged PRs" in msg and "<https://x/v1.0.4>" in msg and "hermes update`" not in msg and len(msg) < 1900, len(msg)
    try:
        main()
    except (OSError, TimeoutError) as e:  # GitHub unreachable: stay quiet, the next run checks again
        print(f"hermes-update-notice: GitHub not reachable ({e}); will retry", file=sys.stderr)
    except Exception as e:  # noqa: BLE001 - one line for the issue list, then fail the job
        print(f"hermes-update-notice failed: {type(e).__name__}: {e}")
        sys.exit(1)
