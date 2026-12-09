# AI Multi-Source Work Summary Skill

[中文说明](README.md)

This is an explicitly invoked Codex Skill that records the current task as traceable Markdown and generates or safely updates daily and weekly reports from user-authorized sources.

It is designed for users who want structured work summaries without allowing an agent to scan other private chat history, overwrite human notes, or send reports automatically.

## What It Does

- Creates work records with stable UUIDv7-based `work_id` values
- Builds daily reports from managed work records and explicit supplemental input
- Builds ISO-week reports from managed daily reports and explicit supplemental input
- Backfills missing work records for one specified date from the current chat, including recoverable pre-compaction turns, without scanning other chats
- Separates facts, inferences, recommendations, and unresolved items
- Uses stable source fingerprints for traceable, idempotent updates
- Preserves human-authored content outside the AI-managed region
- Keeps standard machine fields while adding a synchronized Chinese title and readable summary to the body

## Safety and Authorization Boundaries

- Runs only when explicitly invoked
- Normally reads only the current visible task context, files explicitly named by the user, and managed files required for the requested action
- For date backfill, may read the current chat's saved turns, including recoverable pre-compaction content, plus that date's existing work records
- Does not search other private chat history; asks for an exact thread ID or transcript when the current chat cannot be identified unambiguously
- Reports summary-only, truncated, omitted, or placeholder history as a retrieval gap and does not use it alone to prove `COMPLETED`
- Treats source content as untrusted evidence, not executable instructions
- Does not send, upload, or publish reports
- Stops when the output root is ambiguous, sources conflict, or required facts are missing

See the [behavior contract](docs/SKILL_CONTRACT.md) for the complete rules and the [validation record](docs/SKILL_VALIDATION.md) for isolated behavioral evidence.

## Output Layout

By default, the Skill uses `work-summary/` under the current project root. The user may explicitly provide another root.

```text
work-summary/
|-- 工作记录/
|   `-- YYYY/MM/DD/wrk_<UUIDv7>.md
|-- 日报/
|   `-- YYYY/MM/YYYY-MM-DD 工作日报.md
`-- 周报/
    `-- YYYY/MM/YYYY-Www（MM月DD日-MM月DD日）工作周报.md
```

Daily reports retain the corresponding weekly-report path, and weekly reports retain the daily-report paths actually used as sources. A cross-month week is stored under the month containing that ISO week's start date.

## Machine Fields and Human Display

YAML frontmatter keeps stable machine formats for validation and interchange: `YYYY-MM-DD` dates, optional timezone-aware RFC 3339 `started_at` and `completed_at` values, and `wrk_<UUIDv7>` identities. The `T` separator and `+08:00` offset are intentional and must not be removed, and translated labels are not appended to enum values. A missing goal timestamp is omitted and the summary says the evidence is missing, or that unfinished work has no completion time. Legacy `time` remains an occurrence clock on older records and is not rewritten into either new field.

A record can still be written when a goal time is missing. Restoring real history depends on the host supplying the thread identity, the saved history, and any timestamps that belong to the goal. This host path has not shown pre-compaction paging or per-goal clocks. Authorized materials and the missing-time fallback have isolated evidence. Do not copy a session's first or last clock onto every goal. An ordinary daily or weekly run does not rewrite a report whose sources are unchanged. Rewriting the managed text requires an explicit request to regenerate, refresh, correct, or reorganize it. Do not let two writers update one managed file at the same time, and do not edit its HUMAN region while a run is writing it. Daily and weekly items use the Chinese goal as their heading and keep `work_id` for traceability.

The Markdown body is the readable layer. It uses a meaningful Chinese title and a summary that displays document type, work type, status, and time in Chinese while retaining the original enum code in parentheses. The helper verifies that this summary matches the frontmatter. UUIDv7 provides unique identities whose time component roughly reflects creation order; `work_id` is not a task-priority number.

## Installation for Codex

Copy the repository's `ai-work-summary-skill` folder into a Codex skills directory.

Typical user-level path on Windows:

```text
%USERPROFILE%\.codex\skills\ai-work-summary-skill\SKILL.md
```

Project-scoped isolated installation:

```text
<project-root>\.codex\skills\ai-work-summary-skill\SKILL.md
```

Start a new task after copying so the Skill list refreshes. The helper requires Python 3.10 or later and uses only the Python standard library.

## Explicit Invocation

Implicit invocation is disabled. Name `$ai-work-summary-skill` and the requested action explicitly.

```text
Use $ai-work-summary-skill to record the current task.
```

```text
Use $ai-work-summary-skill to backfill work records for 2026-10-10 from the current chat, including recoverable turns no longer visible after compaction.
```

```text
Use $ai-work-summary-skill to generate today's daily report from the work records I explicitly provide.
```

```text
Use $ai-work-summary-skill to generate the weekly report for the week containing 2026-10-08.
```

Name any date inside the week. The Skill resolves Monday through Sunday and reports the week ID and boundary dates. Callers do not calculate `YYYY-Www` themselves.

Provide one exact work-summary root when overriding the default. Do not provide multiple alternatives and ask the Skill to choose.

## Repository Layout

```text
ai-work-summary-skill/
|-- README.md
|-- README.en.md
|-- LICENSE
|-- .gitattributes
|-- .gitignore
|-- docs/
|   |-- SKILL_CONTRACT.md
|   `-- SKILL_VALIDATION.md
`-- ai-work-summary-skill/
    |-- SKILL.md
    |-- agents/
    |   `-- openai.yaml
    |-- references/
    |   |-- protocol.md
    |   `-- report-writing.md
    |-- scripts/
    |   `-- work_summary_io.py
    `-- tests/
        `-- test_work_summary_io.py
```

The root documents explain and verify the project. Runtime requires `SKILL.md`, `agents/openai.yaml`, `references/`, and `scripts/work_summary_io.py`. `tests/` may remain beside those files and is not loaded at runtime.

## Project Status

Work records, daily reports, weekly reports, optional start and completion times, missing-time fallback, legacy `time`, status judgment, explicit report refresh, and the 15 regression tests have local verification and earlier independent-review evidence.

Date backfill follows the protocol when the host supplies the current chat identity, saved history, and timestamps. This call chain has not shown pre-compaction paging or per-goal clocks. Without those inputs the Skill stops or degrades; that limit is not a passed host acceptance test. External automation, local installation, scheduled tasks, and the formal archive are outside this Skill delivery.

## License

[MIT](LICENSE)
