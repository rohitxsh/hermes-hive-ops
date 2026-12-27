#!/usr/bin/env python3
"""Bring every profile copy of hermes-talk to the default profile's updated commit without pyproject.toml (2026-11-29).

`hermes -p <profile> plugins update hermes-talk` cannot publish in a profile: the re-cloned tree brings back
pyproject.toml, which collides with the default profile's hermes-talk package in the shared venv (uv lock exits 2).
Update the default profile first (`hermes plugins update hermes-talk`, in a terminal when the new pin widens tools or
hooks), then run this. The default profile owns the package and its dependencies, so each profile copy only needs the
same code: git checkout of the default's commit inside the profile copy (its ignored .env stays), pyproject.toml
removed again, and the default's catalog sidecar and install-metadata entry copied so `plugins check-updates` reports
it current. Restart the gateway afterwards. `--dry-run` lists what would move.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

H = Path.home() / ".hermes"
SRC = H / "plugins" / "hermes-talk"
sha = subprocess.run(["git", "-C", str(SRC), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
meta_src = json.loads((H / "plugins" / ".install-metadata.json").read_text())["hermes-talk"]
assert meta_src["revision"] == sha, "default profile's install metadata does not match its checkout"
dry = "--dry-run" in sys.argv
for prof in sorted((H / "profiles").iterdir()):
    dst = prof / "plugins" / "hermes-talk"
    if prof.name == "random" or not (dst / ".git").exists():
        continue
    def run(*a):
        return subprocess.run(["git", "-C", str(dst), *a], capture_output=True, text=True)
    cur = run("rev-parse", "HEAD").stdout.strip()
    if cur == sha and not (dst / "pyproject.toml").exists():
        print(f"{prof.name}: already at {sha[:8]}")
        continue
    if dry:
        print(f"{prof.name}: would move {cur[:8]} -> {sha[:8]}")
        continue
    f = run("fetch", "-q", str(SRC), sha)
    assert f.returncode == 0, f"{prof.name}: fetch failed: {f.stderr}"
    c = run("checkout", "-q", "-f", sha)
    assert c.returncode == 0, f"{prof.name}: checkout failed: {c.stderr}"
    (dst / "pyproject.toml").unlink(missing_ok=True)
    shutil.copy2(SRC / ".hermes-catalog.json", dst / ".hermes-catalog.json")
    for pyc in dst.rglob("__pycache__"):
        shutil.rmtree(pyc, ignore_errors=True)
    mp = prof / "plugins" / ".install-metadata.json"
    meta = json.loads(mp.read_text())
    meta["hermes-talk"] = meta_src
    tmp = mp.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(meta, indent=2))
    os.replace(tmp, mp)
    assert run("rev-parse", "HEAD").stdout.strip() == sha
    print(f"{prof.name}: {cur[:8]} -> {sha[:8]}, pyproject removed, .env kept: {(dst / '.env').exists()}")
