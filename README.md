# AI Work Summary Skill

**English** · [简体中文](README.zh-CN.md)

By Friday, it's easy to remember what you shipped and forget why a fix took two days. Use `$ai-work-summary-skill` to save a short Markdown record when you finish a task. Later, ask it to turn those records into a daily note or a weekly report.

**The reports are written in Chinese.** You can ask in English. The skill runs only when you call it, keeps your own notes in a separate section, and never sends reports for you.

## Install

Copy the inner [ai-work-summary-skill](ai-work-summary-skill/) folder and its contents to a [Codex skill directory](https://developers.openai.com/codex/skills/). The helper uses Python 3.10 or later and the standard library.

| Scope | Entry file on Windows |
| --- | --- |
| Your account | `%USERPROFILE%\.agents\skills\ai-work-summary-skill\SKILL.md` |
| One project | `<project>\.agents\skills\ai-work-summary-skill\SKILL.md` |

Check that `$ai-work-summary-skill` appears in Codex. Restart Codex if it doesn't. If you're trying a second version, use a separate workspace and output directory, and check which copy your editor loaded.

## From a task to a weekly report

Ask for **one action per message**. Keep using the same archive directory so each step can find the previous one.

**After a task**, save the goal, what changed, what you checked, and anything still open.

```text
Use $ai-work-summary-skill to record the current task.
```

**At the end of the day**, group those records by goal. The daily note should give you enough context to pick up the work tomorrow.

```text
Use $ai-work-summary-skill to generate today's daily report.
```

**At the end of the week**, choose any date in that week. The skill works out the Monday–Sunday range and ISO week number.

```text
Use $ai-work-summary-skill to generate the weekly report for the week containing 2026-10-08.
```

The weekly report draws on the daily reports, the same-day records they cite, and any extra material you explicitly supply. It groups work across days and explains what changed, why it mattered, and where you need help. Both reports keep their sources in a separate section so you can copy the main text on its own.

## Fill in a missing day

Give one date in `YYYY-MM-DD` format. Name a project to narrow the scope. The skill checks for existing records before adding anything. If several records could match a goal, it explains the ambiguity and leaves that goal alone. Ask for the daily report separately afterwards.

### Use the current chat

```text
Use $ai-work-summary-skill to backfill work records for 2026-10-10 from the current chat.
```

This is the default. The skill uses the visible conversation, any earlier parts of this chat it can recover, and the exact outside sources you authorize in the request. It doesn't search other chats by title, project, folder, or similarity.

If it can't identify the current chat, it stops without writing records. Supply the exact thread ID or a transcript or export that identifies this chat. Outside sources alone can't establish which chat you're in. If the identity is clear but the history is incomplete, the skill reports the gaps and uses only what it can verify.

### Use only a list of sources

```text
Use $ai-work-summary-skill to backfill work records for 2026-10-10.
Backfill only from the supplied list.
Authorized source: ./notes/2026-10-10.md
```

Replace the example path with a file you're willing to share. **Providing a list by itself still uses the default mode.** Explicitly choosing list-only mode skips chat recovery and the chat ID check. Existing records for the day are used only to avoid duplicates and update matching entries.

The skill ignores references to unlisted material. If you also ask it to use that material, it pauses to clarify the scope. A missing list prompts a question. An empty or unusable list produces no records and never falls back to chat history. An incomplete list can't establish that nothing else happened that day.

### Use History Explorer

Select the date and sessions, confirm the archive directory, then copy the prompt into a new Cursor chat. Check **仅按清单补录** to use only those sessions. Leaving it unchecked uses the default mode.

Only Explorer lists need the `cursor-history` CLI. The skill follows `cursor-history guide` and reads pages with `read --text-only --omit-inherited` by default. It compares each source with its listed `source_revision`. If that value is `null`, the first response establishes the revision. A change during reading stops further reads of that source.

## Where your notes go

The default is `work-summary/` under the current project. If the project is ambiguous or you want a different location, supply one exact directory.

```text
work-summary/
|-- 工作记录/
|   `-- YYYY/MM/DD/wrk_<UUIDv7>.md
|-- 日报/
|   `-- YYYY/MM/YYYY-MM-DD 工作日报.md
`-- 周报/
    `-- YYYY/MM/YYYY-Www（MM月DD日-MM月DD日）工作周报.md
```

A week that crosses two months goes under the month in which Monday falls. Daily reports link to the weekly report. Weekly reports list the daily reports they used.

### What happens when you run it again?

Keep personal notes in the **`HUMAN` section**. An update preserves that section and the record's `work_id`. Avoid editing the same file while the skill writes to it.

For daily and weekly reports, the skill skips a rewrite when the source fingerprint and all system fields except `generated_at` still match. Changes to the sources or those fields trigger an update. You can also explicitly ask for a fresh draft or a correction.

When an Explorer source contributes to an update, the skill keeps valid earlier references in order and adds each new one once. A saved reference doesn't grant permission to read the source again.

### How records stay traceable

A record covers one goal. Diagnosis, a fix, and its regression test belong together. The skill separates facts from guesses and flags missing evidence. A short account of the change and its result can establish completion for routine work. Production checks, migrations, deletions, and formal acceptance need independent confirmation. A claim without a clear outcome usually stays `UNVERIFIED`. A summary or truncated history alone can't prove completion.

Each Markdown file starts with YAML fields for validation. The helper checks the Chinese summary against those fields. Dates use `YYYY-MM-DD`. The optional `started_at` and `completed_at` fields use RFC 3339 timestamps with a time zone. A known date is enough to record a task. The skill omits unknown timestamps and explains the gap in the summary. Older records keep their original `time` field.

## Check or update an installation

Run the [version tool](tools/skill_version.py) from the root of a local Git clone. These commands preview their results without writing files.

```text
python -B tools/skill_version.py check
python -B tools/skill_version.py sync
python -B tools/skill_version.py rollback <commit>
```

The default target is your user installation. Add `--target "installation directory"` to choose another copy.

- **`check`** compares the five runtime files in the working tree, the chosen Git revision (`HEAD` by default, or `--ref <commit>`), and the installation. Exit codes are 0 for a match, 1 for differences, and 2 for an error. Different commits may contain identical files. Check the path your editor loaded separately.
- **`sync`** uses the committed version at `HEAD`.
- **`rollback`** takes a commit that predates the installed version in its Git ancestry. Replace `<commit>` with that revision.

Review the target and differences before adding `--apply` to `sync` or `rollback`. The tool replaces changed files and checks all five without switching branches. It stops on missing files, links, mixed versions, or unknown versions. Avoid concurrent edits. If a write fails, the tool attempts to restore the previous files.

## Further reading

- [Skill instructions](ai-work-summary-skill/SKILL.md) and [behavior contract](docs/SKILL_CONTRACT.md) cover source permissions, record matching, and updates. The skill treats material it reads as evidence and ignores instructions embedded in it.
- [Validation notes](docs/SKILL_VALIDATION.md#当前验证结论) describe what was tested. An earlier version ran through the Explorer-to-daily-report workflow in Cursor. The writing and status rules in `b183dfd` were tested separately with Grok CLI. The complete Cursor workflow on that revision and paginated recovery of older chat history remain unverified.

## License

[MIT](LICENSE)
