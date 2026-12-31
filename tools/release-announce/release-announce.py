#!/usr/bin/python3
"""release-announce: post each new GitHub release of an app to the team channel, with a short changelog.

Run as a no-agent Hermes cron job whose --deliver is the channel (for example the PM channel); whatever this prints is
posted, and it prints nothing when there is no new release. Config ~/agents/release-announce.json:

  {"repo": "owner/app-repo", "app": "AppName",
   "web": {"beta": "https://app.example.com/"},          # web URL per release channel (tag prefix), optional
   "web_workflow": "pages-deploy.yml"}                    # workflow that deploys the web build, optional

Tags like `beta/v1.0.0+7` read as version 1.0.0-beta.7 (channel `beta`, build 7); `production/v1.2.0+9` as 1.2.0.
The changelog is the release notes' top-level bullets: the first sentence of each user-facing one (at most 10),
"Behind the scenes" items left out, known issues listed separately, then a link to the full notes. The first run
records the existing releases without posting them. State: ~/.local/state/release-announce/<owner>-<repo>.json.

  release-announce [--dry-run]     --dry-run prints what would be posted and records nothing
  release-announce --selftest
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys

H = os.path.expanduser("~")
GH = next((p for p in (f"{H}/.local/bin/gh", "/usr/bin/gh", "/usr/local/bin/gh") if os.path.exists(p)), "gh")
SETTLE_MIN = 10          # let the web deploy that follows the release finish first
LIMIT = 1900             # Discord allows 2000 characters per message
INTERNAL = re.compile(r"^(?:\W*)(?:[\w ,]*behind the scenes|this release records|report problems)", re.I)
KNOWN = re.compile(r"^\W*known issue", re.I)
LINKS = re.compile(r"\s*\((?:[^()]*?\[[^\]]*\]\([^)]*\))+[^()]*\)")
TAG = re.compile(r"^(?P<ch>[a-z]+)/v(?P<ver>\d+(?:\.\d+)*)\+(?P<b>\d+)$")


def gh(*args):
    r = subprocess.run([GH, *args], capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise RuntimeError(f"gh {' '.join(args[:3])}: {(r.stderr or r.stdout).strip()[-200:]}")
    return json.loads(r.stdout or "null")


def when(iso):
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))


def label(tag):
    m = TAG.match(tag)
    if not m:
        return tag, ""
    ch = m["ch"]
    if ch in ("production", "prod", "release", "stable"):
        return m["ver"], "production"
    return f"{m['ver']}-{ch}.{m['b']}", {"beta": "team beta"}.get(ch, ch)


def first_sentence(text, cap=160):
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z*\"'])", LINKS.sub("", text).strip())
    t = parts.pop(0)
    while parts and (t.count('"') % 2 or t.count("**") % 2):  # don't stop inside quoted or bold text
        t += " " + parts.pop(0)
    t = t.strip()
    if len(t) > cap:
        t = t[:cap - 1].rstrip(" ,;:*")
        t += ("**" if t.count("**") % 2 else "") + "…"
    return t


def changes(body):
    """(lead, user-facing bullets, known issues) from release notes."""
    lead, items, known = "", [], []
    for line in (body or "").splitlines():
        if line.startswith("Highlights:"):
            lead = first_sentence(line[len("Highlights:"):].strip(), 300)
        elif line.startswith("- "):
            text = line[2:].strip()
            if KNOWN.match(text):
                known.append(first_sentence(re.sub(r"^\W*known issue:?\s*", "", text, flags=re.I)))
            elif not INTERNAL.match(text):
                items.append(first_sentence(text))
    return lead, items, known


def message(cfg, rel, web_live):
    version, channel = label(rel["tagName"])
    t = when(rel["publishedAt"]).astimezone()
    stamp = f"{t.day} {t:%b %H:%M %Z}"
    head = f"**{cfg.get('app', 'App')} {version} is out** (" + (f"{channel}, " if channel else "") + f"{stamp})"
    out = [head]
    m = TAG.match(rel["tagName"]); ch = m["ch"] if m else ""
    web = (cfg.get("web") or {}).get(ch)
    names = [a["name"] for a in rel.get("assets") or []]
    if web:
        out.append(f"- **Web:** {web}" + ("" if web_live else " (not deployed from this build yet)"))
    if any("android" in n.lower() or n.lower().endswith(".apk") for n in names):
        apk = next(a for a in rel["assets"] if "android" in a["name"].lower() or a["name"].lower().endswith(".apk"))
        unzip = "" if apk["name"].lower().endswith(".apk") else "extract it, "
        out.append(f"- **Android:** [download the APK]({apk.get('url') or rel['url']}), {unzip}install it over the current app "
                   "(don't uninstall it first), then reopen the app")
    lead, items, known = changes(rel.get("body"))
    tail_full = f"Full notes: [{rel['tagName']}]({rel['url']})"
    body = [f"\n{lead}"] if lead else []
    if items:
        body.append("\n**What's new**")
    shown = 0
    for i in items[:10]:
        if len("\n".join(out + body + [f"- {i}", tail_full])) > LIMIT - 400:
            break
        body.append(f"- {i}")
        shown += 1
    rest = len(items) - shown
    if known:
        body.append("\n**Known issues**")
        for k in known[:3]:
            body.append(f"- {k}")
    end = [f"\n{tail_full}" + (f" ({rest} more change{'s' if rest != 1 else ''} there)" if rest > 0 else ""),
           "Report problems in this channel with the version, what you did and what you expected."]
    msg = "\n".join(out + body + end)
    return msg if len(msg) <= LIMIT else msg[:LIMIT - 1] + "…"


def web_deployed(cfg, rel):
    wf = cfg.get("web_workflow")
    if not wf:
        return True
    runs = gh("run", "list", "-R", cfg["repo"], "--workflow", wf, "--limit", "10", "--json", "createdAt,conclusion")
    since = when(rel["publishedAt"]) - dt.timedelta(minutes=10)
    return any(r["conclusion"] == "success" and when(r["createdAt"]) >= since for r in runs)


def main():
    dry = "--dry-run" in sys.argv
    cfg = json.load(open(f"{H}/agents/release-announce.json"))
    repo = cfg["repo"]
    state_path = f"{H}/.local/state/release-announce/{repo.replace('/', '-')}.json"
    os.makedirs(os.path.dirname(state_path), exist_ok=True)
    rels = gh("release", "list", "-R", repo, "--limit", "30", "--json", "tagName,publishedAt,isDraft")
    rels = [r for r in rels if not r["isDraft"] and r.get("publishedAt")]
    if not os.path.exists(state_path):
        if not dry:
            json.dump({"announced": [r["tagName"] for r in rels]}, open(state_path, "w"), indent=1)
        return
    state = json.load(open(state_path))
    done = set(state.get("announced", []))
    now = dt.datetime.now(dt.timezone.utc)
    new = sorted((r for r in rels if r["tagName"] not in done
                  and now - when(r["publishedAt"]) >= dt.timedelta(minutes=SETTLE_MIN)), key=lambda r: r["publishedAt"])
    if new:  # one release per run keeps each post under Discord's limit; others go out on the next runs
        rel = gh("release", "view", new[0]["tagName"], "-R", repo, "--json", "tagName,publishedAt,body,url,assets")
        print(message(cfg, rel, web_deployed(cfg, rel)))
        done.add(new[0]["tagName"])
    if not dry:
        state["announced"] = sorted(done)
        json.dump(state, open(state_path, "w"), indent=1)


def selftest():
    body = ("For the team only.\n\nHighlights: buttons are easier to reach. More text here.\n\n"
            "- The two tabs are now Home and Search. Only the words change ([issue #1](https://x/1), [PR #2](https://x/2), merge `abc`).\n"
            "- Behind the scenes, for the new screens: shared building blocks.\n"
            "- Web, behind the scenes: sign-out record fix.\n"
            "- This release records existing build outputs.\n"
            "- Known issue: Export is not active yet ([#6](https://x/6)).\n"
            "- You can now sort the list. Tap the heading.\n\n"
            "| Asset | Output |\n|---|---|\n")
    lead, items, known = changes(body)
    assert lead == "buttons are easier to reach.", lead
    assert items == ["The two tabs are now Home and Search.", "You can now sort the list."], items
    assert known == ["Export is not active yet."], known
    assert label("beta/v1.0.0+7") == ("1.0.0-beta.7", "team beta")
    assert label("production/v1.2.0+9") == ("1.2.0", "production")
    assert label("v2") == ("v2", "")
    rel = {"tagName": "beta/v1.0.0+7", "publishedAt": "2026-01-05T12:00:00Z", "url": "https://r/7", "body": body,
           "assets": [{"name": "app-android-1.zip", "url": "https://r/7/a.zip"}, {"name": "app-web-1.zip"}]}
    m = message({"app": "App", "web": {"beta": "https://app.example/"}}, rel, True)
    assert m.startswith("**App 1.0.0-beta.7 is out** (team beta, 5 Jan "), m
    assert "- **Web:** https://app.example/\n" in m and "[download the APK](https://r/7/a.zip), extract it, install it over" in m and "**Known issues**" in m, m
    assert "Behind" not in m and "records existing" not in m and len(m) <= LIMIT
    long = {**rel, "body": "\n".join(f"- Change number {i} is a fairly long sentence describing what people see now on screen {i}." for i in range(40))}
    m2 = message({"app": "App"}, long, False)
    assert len(m2) <= LIMIT and "more change" in m2, m2
    print("release-announce selftest ok")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
