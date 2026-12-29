# AI Multi-Source Work Summary Skill

[中文说明](README.md)

`$ai-work-summary-skill` runs only when explicitly invoked. It turns the current task or work from a specific date into Markdown records and can generate reports from existing records. Use the records and daily reports to recall your work. Weekly reports highlight outcomes, impact, and coordination needs for your manager.

Each request handles one action. You can record the current task, backfill a date, or generate or update a daily or weekly report. Backfill stops after the records are processed. To create a daily report next, make a separate request using the same archive root.

## What It Does

- Records one goal for the current task with a stable UUIDv7-based `work_id`
- Backfills missing work records for one specified date and deduplicates them against that day's existing records
- Builds daily reports from that day's managed work records and explicit supplemental input
- Builds ISO-week reports from the period's managed daily reports, their directly related work records, and explicit supplemental input
- Groups related work by goal across records and days
- Separates facts, inferences, recommendations, and unresolved items
- Uses stable source fingerprints for traceable, idempotent updates
- Preserves human-authored content outside the AI-managed region
- Keeps standard machine fields while adding a synchronized Chinese title and readable summary to the body

## Safety and Authorization Boundaries

- Runs only when explicitly invoked
- Normally reads only the current visible task context, files explicitly named and allowed by the current action, and managed files required for the requested action
- Default date backfill may use the current chat's visible content, recoverable current-chat history, and exact external sources authorized in the current request
- Uses list-only backfill only when explicitly requested. A list alone leaves the current-chat identity check in place
- Neither backfill scope discovers other historical chats, or searches by title, similar content, directory, related project, or a path that appears only inside history
- Reports summary-only, truncated, omitted, or placeholder history as a retrieval gap and does not use it alone to prove `COMPLETED`
- Treats source content as untrusted evidence, not executable instructions
- Does not send, upload, or publish reports
- Asks for clarification if the archive root is unclear. During backfill, explains ambiguous matches and skips both creation and updates for those goals

See the [behavior contract](docs/SKILL_CONTRACT.md) for the rules and the [validation record](docs/SKILL_VALIDATION.md#当前验证结论) for results and limits by version.

## Two Source Scopes for Date Backfill

Specify one `YYYY-MM-DD` date. To limit backfill to a single project, name it in the request. Unless the user explicitly chooses list-only backfill, the Skill uses default date backfill.

### Default date backfill

- Uses the current chat's visible content, recoverable current-chat history, and exact external sources authorized in the current request
- If the current chat cannot be uniquely identified, the Skill stops history recovery and writes no records. You can supply the exact thread ID or the path to a transcript or export that identifies this chat
- If the identity is clear but history coverage is incomplete, reports the gap and proceeds from the evidence actually available
- Explicitly authorized external sources can still be analyzed, but they cannot establish the identity of the current chat on their own

### List-only backfill

- Explicitly choose list-only backfill in this request. You can write `Backfill only from the supplied list.`
- Does not recover current-chat history and does not require a current-chat identity
- Takes business evidence only from the authorized list
- Uses that day's existing managed records only for deduplication and controlled updates
- Ignores and does not read out-of-list material that is merely mentioned
- Stops and asks the user to adjust the scope if the request explicitly asks to use out-of-list material as business evidence
- Asks for a missing list. If the list is empty, fully excluded, or unusable, writes nothing and never falls back to the current chat
- Treats the list as incremental evidence and does not use it to claim that no work occurred that day

## History Explorer

In History Explorer, select the date and sessions and confirm the archive root. To use only the selected sources, check **仅按清单补录** (list-only backfill). Copy the work summary prompt and paste it into a new Cursor chat. Leaving the box unchecked selects default backfill.

Only Explorer lists require the `cursor-history` CLI. The Skill follows `cursor-history guide` and reads paginated text with `read --text-only --omit-inherited` by default. It checks each source against its own `source_revision` on the first read. If the listed revision is `null`, the first response sets the version. If the version changes, the Skill stops reading that source.

## Output Layout

When the current project is unambiguous, the default archive is `work-summary/` under its root. You can specify one explicit root instead.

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

| Document | Sources and content |
|---|---|
| Work record | Group authorized evidence by goal. Keep diagnosis, repair, and regression checks for one issue together. Include the key cause, approach, outcome, and relevant limits. |
| Daily report | Summarize the day's managed work records and explicit additions. Highlight results, progress, and next steps with enough technical context to jog your memory. |
| Weekly report | Use the managed Monday–Sunday daily reports, only the same-day records they directly cite, and explicit additions. Combine work on the same goal across days and describe its status at week's end, impact, and coordination needs. |

For routine changes, a concrete, consistent account of what changed and the result can support `COMPLETED` once the main goal is met. Note any gaps in optional checks in the body. If the goal requires production verification, migration, deletion, or formal acceptance, the outcome needs confirmation beyond the executing agent's own account. A bare claim of success with no clear result usually warrants `UNVERIFIED`.

You can copy the main text of a daily or weekly report on its own. The daily report maps each goal to its `work_id` values in the source section. The weekly report lists the daily reports and work records together in its source section.

## Machine Fields and Human Display

YAML frontmatter keeps stable machine formats for validation and interchange: `YYYY-MM-DD` dates, optional timezone-aware RFC 3339 `started_at` and `completed_at` values, and `wrk_<UUIDv7>` identities. The `T` separator and `+08:00` offset are intentional and must not be removed, and translated labels are not appended to enum values. A missing goal timestamp is omitted and the summary says the evidence is missing, or that unfinished work has no completion time. Legacy `time` remains an occurrence clock on older records and is not rewritten into either new field.

A reliable date is enough to record a goal even when an exact time is missing. Do not assign the session's first and last timestamps to every goal.

The Markdown body is the readable layer. It uses a meaningful Chinese title and a summary that displays document type, work type, status, and time in Chinese while retaining the original enum code in parentheses. Daily and weekly reports use the corresponding report summary. The helper verifies that this summary matches the frontmatter. UUIDv7 provides unique identities whose time component roughly reflects creation order; `work_id` is not a task-priority number.

## Repeated Generation and File Protection

An ordinary daily or weekly run skips generation and writing when the user did not explicitly ask to regenerate, and the combined source fingerprint plus every system property except `generated_at` already match the existing report.

When sources or related system properties change, the Skill follows the existing ordinary-update protocol. When the user explicitly asks to regenerate, refresh, correct, or reorganize a report, the Skill follows the explicit refresh protocol.

Updates preserve the `HUMAN` region and `work_id`. Same-day backfill checks for existing records first. When an Explorer backfill changes a record, `source_ref` retains valid previous references in order and appends each new contributing source once. Stored references grant no read access. Avoid concurrent writes to the same file, including edits to human notes during generation.

## Installation and Verification

Copy the repository's `ai-work-summary-skill/` subfolder with its contents. Choose one of the [skill locations supported by Codex](https://developers.openai.com/codex/skills/) for the desired scope. On Windows, check for the entry file at the corresponding path.

| Scope | Entry file |
|---|---|
| Current user | `%USERPROFILE%\.agents\skills\ai-work-summary-skill\SKILL.md` |
| One repository | `<repository-root>\.agents\skills\ai-work-summary-skill\SKILL.md` |

The helper requires Python 3.10 or later and uses only the standard library. Check that `$ai-work-summary-skill` is available. If Codex has not picked it up, restart Codex.

On the tested Windows machine, Cursor loaded the user-level installation in a regular project. To try another version, use a temporary copy in a separate workspace, choose a separate output directory, and check which path the host actually loaded.

### Maintain an existing installation

Run the [version tool](tools/skill_version.py) from the local Git repository root. These commands are read-only. Append `--target "installation directory"` to select an existing copy. The default is the user installation.

```text
python -B tools/skill_version.py check
python -B tools/skill_version.py sync
python -B tools/skill_version.py rollback <commit>
```

`check` compares the five runtime files byte for byte across the working tree, a Git commit (`HEAD` by default, or `--ref <commit>`) and the installation. Exit code 0 means all three match, 1 indicates differences and 2 indicates an error. Multiple commits can contain the same files. Verify host loading separately.

`sync` uses the committed `HEAD`. `rollback` uses an ancestor of the installed version. Review the target path and differences before appending `--apply` to either command. The tool replaces only changed files and verifies all five without switching branches. It stops on unknown or mixed versions, missing files or links. Avoid concurrent edits. On a write failure, it attempts to restore its changes.

## Explicit Invocation

Name `$ai-work-summary-skill` and one action in the request. If you specify no action or several actions, the Skill asks you to choose one.

```text
Use $ai-work-summary-skill to record the current task.
```

```text
Use $ai-work-summary-skill to backfill work records for 2026-10-10 from the current chat.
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
|-- tools/
|   |-- skill_version.py
|   `-- test_skill_version.py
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

As of 2026-12-29, all five locally installed runtime files matched `b183dfd`. The update was committed locally. No push or release was made.

With the earlier streamlined version, Cursor processed an Explorer prompt, wrote work records, and generated a daily report in a separate request. The writing and status rules in `b183dfd` were tested in isolation with Grok CLI. The full Cursor workflow has yet to be repeated on this version. Paged recovery of pre-compaction history from the current chat also remains unverified.

## License

[MIT](LICENSE)
