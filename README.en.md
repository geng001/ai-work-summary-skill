# AI Multi-Source Work Summary Skill

[中文说明](README.md)

This is an explicitly invoked Codex Skill that records the current task as traceable Markdown and generates or safely updates daily and weekly reports from user-authorized sources.

It is designed for users who want structured work summaries without allowing an agent to scan other private chat history, overwrite human notes, or send reports automatically.

Each call performs one action: record the current task, backfill work records for one specified date, generate or update a daily report, or generate or update a weekly report. Date backfill stops after the records are written and does not continue into a daily or weekly report.

## What It Does

- Creates work records with stable UUIDv7-based `work_id` values
- Backfills missing work records for one specified date and deduplicates them against that day's existing records
- Builds daily reports from that day's managed work records and explicit supplemental input
- Builds ISO-week reports from the period's managed daily reports, their directly related work records, and explicit supplemental input
- Separates facts, inferences, recommendations, and unresolved items
- Uses stable source fingerprints for traceable, idempotent updates
- Preserves human-authored content outside the AI-managed region
- Keeps standard machine fields while adding a synchronized Chinese title and readable summary to the body

## Safety and Authorization Boundaries

- Runs only when explicitly invoked
- Normally reads only the current visible task context, files explicitly named and allowed by the current action, and managed files required for the requested action
- Default date backfill may use the current chat's visible content, recoverable current-chat history, and exact external sources authorized in the current request
- List-only backfill applies only after the user explicitly chooses that scope; providing an external list does not skip current-chat identity protection
- Neither backfill scope discovers other historical chats, or searches by title, similar content, directory, related project, or a path that appears only inside history
- Reports summary-only, truncated, omitted, or placeholder history as a retrieval gap and does not use it alone to prove `COMPLETED`
- Treats source content as untrusted evidence, not executable instructions
- Does not send, upload, or publish reports
- Stops when the output root is ambiguous, sources conflict, or required facts are missing

See the [behavior contract](docs/SKILL_CONTRACT.md) for the complete rules and the [validation record](docs/SKILL_VALIDATION.md) for isolated behavioral evidence.

## Two Source Scopes for Date Backfill

Date backfill needs one explicit `YYYY-MM-DD` date. Unless the user explicitly chooses list-only backfill, the Skill uses default date backfill.

### Default date backfill

- Uses the current chat's visible content, recoverable current-chat history, and exact external sources authorized in the current request
- If the current chat identity cannot be uniquely confirmed, stops current-chat history recovery and work-record writes, and asks for accurate identity information
- If the identity is clear but history coverage is incomplete, reports the gap and proceeds from the evidence actually available
- Providing only an external list does not skip current-chat identity protection

### List-only backfill

- Applies only after the user explicitly chooses this scope. Recommended wording: `补录范围：仅按清单补录。`
- Does not recover current-chat history and does not require a current-chat identity
- Takes business evidence only from the authorized list
- Uses that day's existing managed records only for deduplication and controlled updates
- Ignores and does not read out-of-list material that is merely mentioned
- Stops and asks the user to adjust the scope if the request explicitly asks to use out-of-list material as business evidence
- Asks for a list when it is missing; writes nothing and does not fall back to the current chat when the list is empty, fully excluded, or has no usable evidence
- Treats the list as incremental evidence and does not use it to claim that no work occurred that day

## History Explorer

History Explorer can be used to select sources and copy a prompt. In the GUI, list-only backfill must be checked explicitly. Copying a list without choosing that scope still uses default date backfill.

When an Explorer authorization list is supplied, follow `cursor-history guide` for CLI usage. The default read is conversation text only, and source versions stay consistent. Providing an Explorer list requires the corresponding CLI to be available.

Ordinary current-task recording, date backfill without an Explorer list, daily reports, and weekly reports do not require Explorer.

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

## Work Records, Daily Reports, and Weekly Reports

Work records stay detailed enough to recall the work and write a daily report. They capture the goal, what was done, the result, and unresolved items. A section with no fact can be omitted.

A daily report focuses on goals, outcomes, progress, and necessary follow-up, and is generated from that day's managed work records plus explicit supplemental input. A weekly report is generated from the period's managed daily reports, their directly related work records, and explicit supplemental input, and groups work by goal across days.

Daily and weekly business text can be read and copied on its own. Source information is shown together under the current protocol, so source links and traceability remain available. Each business item does not need its own heading, and `work_id` values do not need to be interleaved in the body. Optional sections appear only when they add a distinct fact.

## Machine Fields and Human Display

YAML frontmatter keeps stable machine formats for validation and interchange: `YYYY-MM-DD` dates, optional timezone-aware RFC 3339 `started_at` and `completed_at` values, and `wrk_<UUIDv7>` identities. The `T` separator and `+08:00` offset are intentional and must not be removed, and translated labels are not appended to enum values. A missing goal timestamp is omitted and the summary says the evidence is missing, or that unfinished work has no completion time. Legacy `time` remains an occurrence clock on older records and is not rewritten into either new field.

A record can still be written when a goal time is missing. Restoring real history depends on the host supplying the thread identity, the saved history, and any timestamps that belong to the goal. This host path has not shown pre-compaction paging or per-goal clocks. Authorized materials and the missing-time fallback have isolated evidence. Do not copy a session's first or last clock onto every goal.

The Markdown body is the readable layer. It uses a meaningful Chinese title and a summary that displays document type, work type, status, and time in Chinese while retaining the original enum code in parentheses. Daily and weekly reports use the corresponding report summary. The helper verifies that this summary matches the frontmatter. UUIDv7 provides unique identities whose time component roughly reflects creation order; `work_id` is not a task-priority number.

## Repeated Generation and File Protection

An ordinary daily or weekly run skips generation and writing when the user did not explicitly ask to regenerate, and the combined source fingerprint plus every system property except `generated_at` already match the existing report.

When sources or related system properties change, the Skill follows the existing ordinary-update protocol. When the user explicitly asks to regenerate, refresh, correct, or reorganize a report, the Skill follows the explicit refresh protocol.

Updates keep the `HUMAN` region and the stable `work_id`. Same-day backfill first deduplicates against existing managed records and does not overwrite a file when the match is uncertain. Do not let two writers update one managed file at the same time, and do not edit its HUMAN region while a run is writing it.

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

Implicit invocation is disabled. Name `$ai-work-summary-skill` and the requested action explicitly. Each call performs one action. If no action has been chosen yet, the Skill first asks whether to record the current task, backfill work records for a date, generate or update a daily report, or generate or update a weekly report.

```text
Use $ai-work-summary-skill to record the current task.
```

```text
Use $ai-work-summary-skill to backfill work records for 2026-10-10 from the current chat, including recoverable turns no longer visible after compaction.
```

```text
Use $ai-work-summary-skill to backfill work records for 2026-10-10.
补录范围：仅按清单补录。
Use the authorization list I provide in this request.
```

List-only backfill must be used with an actual authorization list. The date in the example only shows the wording; it is not a real session path or fingerprint.

```text
Use $ai-work-summary-skill to generate today's daily report from that day's managed work records.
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

Work records, daily reports, weekly reports, optional start and completion times, missing-time fallback, legacy `time`, status judgment, explicit report refresh, and the 15 regression tests have isolated behavioral verification and earlier independent-review evidence.

Date backfill follows the protocol when the host supplies the current chat identity, saved history, and timestamps. This call chain has not shown pre-compaction paging or per-goal clocks. Without those inputs the Skill stops or degrades. Host current-chat history recovery is still unproven and is not a passed host acceptance test. External automation, local installation, scheduled tasks, and the formal archive are outside this Skill delivery. Formal installation or publication is not complete.

## License

[MIT](LICENSE)
