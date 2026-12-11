# Client job: <CLIENT NAME> · <JOB TITLE>

Copy this file to the job folder as `CLAUDE.md` and fill the <...> parts. Keep it under ~150 lines.

## The job
- Client: <name>, contact: <first name only>. Deadline: <date>. Price agreed: <amount>.
- Brief: `work/INTAKE.md` (written by /intake). Scope changes go through /scope-check.

## Folders
- `input/`   the client's original files. **Read-only.** Never edit, rename or "clean" them in place.
- `work/`    our notes, samples, scratch outputs. Never sent to the client.
- `output/`  deliverables only. Everything here may be seen by the client.
- `handoff/` built by /handoff. Do not edit by hand.

## Quality bar
- Every number in a deliverable can be traced to a source file and page/row.
- Every script run ends with its self-check passing. A failed self-check is never delivered.
- An independent evaluation (/evaluate) scores >= 8/10 on accuracy, completeness, client-readiness and honesty, with no blockers, before hand-off.
- Client-facing files contain no internal paths, tool names, debugging notes, or other clients' names.

## Never guess, flag it
- If a value is missing, unreadable, ambiguous (1,234 vs 1.234) or contradicted by another source: leave it blank, put it on the Exceptions / To check list with the reason and the source location, and ask.
- Do not invent defaults for decisions the client has not made (rounding, categories, what to do with duplicates). List them as open questions.
- Never edit an output value by hand to make a total or a check pass. Fix the cause and re-run.
- Do not claim what was not checked. Every report has a "not checked" line.
- When unsure whether something is in scope, ask me before doing it.

## Workflow
/intake -> answer open questions -> /sample -> my go -> /full-run -> /evaluate -> /fix-review (repeat) -> /handoff.
Use /flags and /status at any time.

## Deliverable checklist (tick in work/INTAKE.md before /handoff)
- [ ] Every deliverable in the brief exists in `output/`, in the requested format.
- [ ] Self-checks passed (summary JSON files in `output/`).
- [ ] Tests passed (`tests/run_all.sh` or the job's own checks).
- [ ] EVALUATION.md: RESULT PASS.
- [ ] WHAT_TO_VERIFY lists every open flag; nothing silently resolved.
- [ ] Files open cleanly in Excel / a browser; names make sense to the client.
- [ ] No private data from other jobs anywhere in `output/`.

## Privacy
- Client files stay on this machine. Do not paste client data into web tools, search queries or other services.
- No credentials in the project folder. If you see one in output, stop and tell me.
