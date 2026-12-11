---
name: seo-geo-quick-audit
description: Quick technical SEO and GEO (AI-answer visibility) audit of a small website. Reads robots.txt and tells, crawler by crawler, whether search and AI crawlers (Googlebot, Bingbot, GPTBot, OAI-SearchBot, ClaudeBot, Claude-SearchBot, PerplexityBot, CCBot and others) may fetch the site; checks title, meta description, canonical, h1, lang, image alt, JSON-LD types and parse errors, sitemap and llms.txt. Use for audit offers, pre-launch checks and proposal proof-of-work.
argument-hint: "<url> [more page urls on the same site]"
---

# SEO + GEO quick audit

Script: `${CLAUDE_SKILL_DIR}/scripts/audit.mjs` (Node 18+, no dependencies).

## Steps

1. Pick 3 to 6 pages that matter for the business: home, a main product or service page, contact, about.
2. Run:
   ```bash
   node "${CLAUDE_SKILL_DIR}/scripts/audit.mjs" https://example.com/ https://example.com/contact \
     --out work/audit.json --md work/audit.md
   ```
3. Read `audit.md`, then open robots.txt yourself (it is in `audit.json` under `site.robots.body`) and read the comments in it. The best findings come from intent: a "block AI" plugin that also blocks a search crawler is a different story from a deliberate opt-out.
4. Write the client report from `audit.md`. Every claim in the report must point to a measured value in `audit.json`. Quote the measurement date.
5. Before sending, re-check any crawler you mention against the vendor's own documentation page. Crawler names change; the list in the script was last reviewed in Dec 2026.

## Rules

- Do not promise rankings or AI citations. Say what is blocked, missing or broken, and what fixing it allows.
- "Not checked by this script" stays in the report: speed, content, links, Google Business Profile.
- If a page failed to load, say so. Do not fill in values from memory or from another tool without saying where they came from.
