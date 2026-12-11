# Claude Code "never guess" starter for client work

Two Claude Code skills and one `CLAUDE.md` template for freelancers who deliver data and website jobs with Claude Code. Free, MIT licensed.

The idea behind all of it: **never guess, flag it.** Uncertain values are left blank and listed with the reason, and every output is checked a second way before it goes to a client.

## What's inside

| Path | What it does |
|---|---|
| `templates/CLAUDE.client-delivery.md` | Drop-in `CLAUDE.md` for any client job: folder layout, quality bar, never-guess rules, delivery checklist |
| `skills/pdf-to-excel-with-checks/` | PDF tables to Excel with a Data sheet, an Exceptions sheet and a Reconciliation sheet; real dates; a self-check |
| `skills/seo-geo-quick-audit/` | robots.txt AI-crawler table (GPTBot, OAI-SearchBot, ClaudeBot, PerplexityBot...), meta tags, JSON-LD, sitemap |

## Install

In Claude Code:

```
/plugin install never-guess-starter --marketplace shortloopstudioks-sys/claude-code-never-guess-starter
```

Or by hand:

1. As a plugin: `claude plugin install` from this repository, or copy `skills/` into your project's `.claude/skills/`.
2. Copy `templates/CLAUDE.client-delivery.md` to your project as `CLAUDE.md` and fill in the client details.
3. Python 3.10+ for the PDF skill (`pip install pdfplumber openpyxl`), Node 18+ for the audit skill.
4. Ask Claude Code: "convert invoices/*.pdf to Excel with checks" or "run a quick SEO/GEO audit of example.com".

## The full kit

This starter is part of the **Small-Studio Kit for Claude Code** ($29): 3 templates, 6 skills (adds price list updates, an independent evaluator with a pass bar, a client hand-off pack and a proposal writer), 10 slash commands, a reviewer subagent and 3 safety hooks (path guard, secret redaction, require tests), all with tests.
https://shortloop-studio-demos.netlify.app/claude-studio-kit/

Made by Shortloop Studio, Tirana. Not affiliated with Anthropic; "Claude" and "Claude Code" are Anthropic's names.
