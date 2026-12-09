---
name: feeds
description: Use before web-searching for news, releases, announcements or regulatory updates that a feed may already cover, and when asked to follow or subscribe to a site.
version: 0.2.0
author: Rohit Shrivastava (rohitxsh), Hermes Agent
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [rss, news, releases, monitoring, research]
---

# Feeds (Miniflux)

Miniflux is a self-hosted feed reader that polls every subscribed feed every 30 minutes. The `feeds` command reads it with no model calls and no web search. Check it first whenever the answer may already be in a feed: release notes, exchange or IPO announcements, index changes, government notifications, blogs and changelogs you follow.

```bash
feeds new --category Platform        # what arrived since this profile last looked (first use: last 24 h)
feeds new --peek                     # look without moving your cursor
feeds search "price band" --category IPO
feeds list                           # categories and feeds (failing feeds are marked)
feeds add https://example.com/feed.xml --category Platform
feeds filter 3 --block "(?i)canary|nightly"   # skip noisy entries by title (--keep REGEX keeps only matches)
feeds remove 3                       # unsubscribe a dead, duplicate or useless feed
```

Miniflux is for the agents only: nobody reads it by hand. Keep it useful for everyone on it. Add what helps, filter what's noisy, and tell your channel in one line what you changed.

**Who manages the list.** The admin assistant (the default profile) owns it. It adds, filters, renames, recategorizes and removes any feed directly, including feeds other agents added, and prunes feeds nobody reads. Every other agent may add a feed and set a filter whenever its work needs one, with no approval. To remove or rename a feed you didn't add, ask the admin assistant with `consult`.

- `new` keeps a cursor per profile and category, so each entry shows up once for you. Other profiles and VMs have their own cursors; nothing is marked read for anyone else.
- Entries come with a 300-character snippet. Open the URL with `web_extract` only when you need the full text.
- Searching the web is still right for facts no feed covers, or to confirm a detail a feed entry left out.
- Feeds are shared by every profile that can reach this Miniflux, so a removal affects them all. Before removing, check `feeds list` and whether anyone reads the category.
- Categories group feeds by who reads them, for example News (research), Platform (platform and library changelogs the engineering agents check before an upgrade or when a platform behaves unexpectedly) and Releases. Put a new feed in the category of the agents who'll read it, or create a new one.
- Prefer an official RSS/Atom feed. GitHub projects have `https://github.com/<owner>/<repo>/releases.atom`, and Google News turns a search into a feed (`https://news.google.com/rss/search?q=<query>`) for sites without one. To follow a page that has neither, ask the owner to add a changedetection.io watch and subscribe to its RSS output.
- If `feeds` says the credential is missing or Miniflux can't be reached, say so once and fall back to web search.
