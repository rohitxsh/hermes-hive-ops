#!/usr/bin/python3
"""Local Hermes patch (2026-12-05): a worker's `kanban_schedule` without a reason parks the card with nothing that can
ever wake it (no person, PR or SCHEDULED_UNTIL to watch), and Hermes then refuses a second schedule, so an admin has
to re-park it by hand (three times on one board on 5 Dec). This makes `reason` required: the tool schema lists it as
required with guidance, and the handler refuses an empty reason with a message that says what to write, so the agent
corrects it in the same turn. The admin CLI (`hermes kanban schedule`) is unchanged.
2026-12-10: the description now opens with the required reason, because a deferred tool shows agents only its
first sentence and they kept calling it without one.
2026-12-24: a filler reason ("placeholder", "tbd", ...) is refused too (two cards parked with nothing to wake them). Idempotent; `--check` only reports. Re-run after `hermes update`."""
import shutil
import sys
from pathlib import Path

ROOT = Path.home() / ".hermes/hermes-agent"
TAG = ".bak-2026-12-05-schedule-reason"
MARK = "local patch (2026-12-05): kanban_schedule needs a reason"

EDITS = [
    (ROOT / "tools/kanban_tools.py",
     '    reason = _redact(raw_reason.strip()) if raw_reason and raw_reason.strip() else None\n'
     '    until = args.get("until")\n',
     '    reason = _redact(raw_reason.strip()) if raw_reason and raw_reason.strip() else None\n'
     f'    # {MARK}: a park without one has nothing that wakes it\n'
     '    _check(bool(reason), "reason is required: say what wakes this card, e.g. \\"waiting on <person> for <what>\\", '
     '\\"Waiting for PR #<n> to merge\\", \\"Waiting for the automatic GitHub Actions checks for PR #<n>\\" or '
     'SCHEDULED_UNTIL=<ISO time with offset>; call kanban_schedule again with it")\n'
     '    until = args.get("until")\n'),
    (ROOT / "tools/kanban_tools.py",
     '    until = args.get("until")\n'
     '    _check(until is None or isinstance(until, str), "until must be a string")\n',
     '    until = args.get("until")\n'
     '    # local patch (2026-12-24): a filler reason wakes nothing either\n'
     '    _check(reason.strip(" .<>[]()").lower() not in {"", "placeholder", "tbd", "todo", "reason", "test", "n/a", "none"}, '
     '"reason is a filler word: nothing would wake this card; call kanban_schedule again with the real wait")\n'
     '    _check(until is None or isinstance(until, str), "until must be a string")\n'),
    (ROOT / "tools/kanban_tools_schemas.py",
     '        "reason": _prop("string", (\n'
     '            "Optional reason or machine-readable wake-up marker recorded on "\n'
     '            "the completed run and scheduled event."\n'
     '        )),\n'
     '        "until": _prop("string", (\n'
     '            "Optional ISO8601 wake deadline, e.g. 2026-10-14T09:30:00+03:00; "\n'
     '            "a stamp without an offset is in the configured Hermes timezone."\n'
     '        )),\n'
     '    },\n'
     '    [],\n'
     ')\n',
     '        "reason": _prop("string", (\n'
     f'            "Required ({MARK}): what wakes this card, e.g. \'waiting on <person> for <what>\', "\n'
     '            "\'Waiting for PR #<n> to merge\' or SCHEDULED_UNTIL=<ISO8601>. Recorded on "\n'
     '            "the completed run and scheduled event."\n'
     '        )),\n'
     '        "until": _prop("string", (\n'
     '            "Optional ISO8601 wake deadline, e.g. 2026-10-14T09:30:00+03:00; "\n'
     '            "a stamp without an offset is in the configured Hermes timezone."\n'
     '        )),\n'
     '    },\n'
     '    ["reason"],\n'
     ')\n'),
    (ROOT / "tools/kanban_tools_schemas.py",
     '"Park your task as \'scheduled\' while it waits for a time or external event. This ends the current run and makes the "' + "\n",
     '"Park your task with a required reason saying what wakes it (a time or an event). This ends the current run and "' + "\n        " + '"makes the "' + "\n"),
]


def main(check):
    rc = 0
    for path, old, new in EDITS:
        s = path.read_text()
        if new in s:  # each edit checks its own text (2026-12-10: a second edit to one file)
            print(f"ok (already patched): {path.name}")
            continue
        if s.count(old) != 1:
            print(f"FAIL: {path.name}: anchor not found once (Hermes changed?); patch not applied", file=sys.stderr)
            rc = 1
            continue
        if check:
            print(f"needs patch: {path.name}")
            rc = 1
            continue
        bak = path.with_name(path.name + TAG)
        if not bak.exists():
            shutil.copy2(path, bak)
        path.write_text(s.replace(old, new))
        compile(path.read_text(), str(path), "exec")
        print(f"patched: {path.name}")
    return rc


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
