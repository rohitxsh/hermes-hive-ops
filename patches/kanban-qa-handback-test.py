# offline test for kanban-qa-handback-apply.py on a temp board; run from ~/.hermes/hermes-agent with Hermes's venv python.
# --module PATH loads that kanban_db.py instead (a staged candidate, or the backup to see the unpatched refusal).
import importlib.util, sys, tempfile
from pathlib import Path
sys.path.insert(0, ".")
from hermes_cli import kanban_db as kb, kanban_db_connect as kbc
if sys.argv[1:2] == ["--module"]:
    spec = importlib.util.spec_from_file_location("hermes_cli.kanban_db", sys.argv[2])
    kb = importlib.util.module_from_spec(spec)
    sys.modules["hermes_cli.kanban_db"] = kb
    spec.loader.exec_module(kb)

conn = kbc.connect(Path(tempfile.mkdtemp()) / "kanban.db")


def status(tid):
    return tuple(conn.execute("select status, assignee from tasks where id=?", (tid,)).fetchone())


def handoff(title):
    """builder implements, reviewer claims the review from `review`"""
    tid = kb.create_task(conn, title=title, assignee="builder")
    run = kb.claim_task(conn, tid, claimer="builder:1")
    assert kb.request_review(conn, tid, summary="ready", reviewer="reviewer", expected_run_id=run.current_run_id)
    return tid, kb.claim_review_task(conn, tid, claimer="reviewer:1")


# 1. reviewer parks on a CI wait, wakes as `ready`, then returns the card: the failing path
tid, review = handoff("woken reviewer")
assert kb.schedule_task(conn, tid, reason="waiting for hosted CI", expected_run_id=review.current_run_id)
assert kb.unblock_task(conn, tid) and status(tid) == ("ready", "reviewer")  # the wake loses the review phase
woken = kb.claim_task(conn, tid, claimer="reviewer:2")
assert kb.latest_run(conn, tid).profile == "reviewer"
assert kb.request_changes(conn, tid, reason="refresh on main", expected_run_id=woken.current_run_id) == (True, "builder")
assert status(tid) == ("ready", "builder")

# 2. the implementer's own ready run can't use it (also the reverse-provenance case)
mine = kb.claim_task(conn, tid, claimer="builder:2")
assert kb.request_changes(conn, tid, reason="x", expected_run_id=mine.current_run_id) == (False, "active run was not claimed from review")

# 3. once changes_requested closed the handoff, a reviewer reassigned by hand can't return it again
tid, review = handoff("closed handoff")
assert kb.request_changes(conn, tid, reason="fix", expected_run_id=review.current_run_id) == (True, "builder")
assert kb.assign_task(conn, tid, "reviewer")
again = kb.claim_task(conn, tid, claimer="reviewer:2")
assert kb.request_changes(conn, tid, reason="x", expected_run_id=again.current_run_id)[0] is False

# 4. no review handoff at all
tid = kb.create_task(conn, title="no handoff", assignee="reviewer")
run = kb.claim_task(conn, tid, claimer="reviewer:1")
assert kb.request_changes(conn, tid, reason="x", expected_run_id=run.current_run_id)[0] is False

# 5. a stale run id is still refused, and the native review-claimed return is unchanged
tid, review = handoff("native")
assert kb.request_changes(conn, tid, reason="x", expected_run_id=review.current_run_id + 999) == (False, "run_id mismatch")
assert kb.request_changes(conn, tid, reason="fix", expected_run_id=review.current_run_id) == (True, "builder")

# 6. block-loop accounting untouched: the second same-kind block still goes to triage
tid = kb.create_task(conn, title="loop", assignee="builder")
r = kb.claim_task(conn, tid, claimer="builder:1")
assert kb.block_task(conn, tid, reason="stuck", expected_run_id=r.current_run_id) and kb.unblock_task(conn, tid)
r = kb.claim_task(conn, tid, claimer="builder:2")
assert kb.block_task(conn, tid, reason="stuck", expected_run_id=r.current_run_id) and status(tid)[0] == "triage"
print("kanban-qa-handback test ok")
