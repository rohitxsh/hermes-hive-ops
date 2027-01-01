# supabase-keepalive

Supabase [pauses a Free-plan project](https://supabase.com/docs/guides/platform/free-project-pausing) after about a week
of little database activity. This runs a constant `SELECT 1` per project a few times a day, with no model, no extra key
and no data read: it uses the Supabase connector the profile already has (`tools/mcp-setup`). Two failures in a row post
one message. Supabase says a few requests a day are enough but guarantees it only on a paid plan, so move to one before
real users depend on the project, then remove the job.

Set it up in a profile whose connector can see the project, for example `acme-devops`:

    P=~/.hermes/profiles/acme-devops
    echo '{"alert_to": "<channel id>", "projects": {"<project ref>": "Acme Production"}}' > $P/supabase-keepalive.json
    printf '#!/usr/bin/env python3\nimport runpy, sys\nsys.argv[0] = "%s"\nrunpy.run_path(sys.argv[0], run_name="__main__")\n' \
      ~/agents/src/supabase-keepalive/supabase-keepalive > $P/scripts/supabase-keepalive.py
    hermes -p acme-devops cron create "0 5,13,21 * * *" --name "supabase keep-alive" --script supabase-keepalive.py \
      --no-agent --deliver local

Another project is one more line under `projects`. A project that is used every day doesn't need this.
