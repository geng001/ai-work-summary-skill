"""Regression tests for managed Markdown writes and report provenance."""

import json
import re
import subprocess
import sys
import tempfile
import unittest
import uuid
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import work_summary_io as io


STAMP = "2026-12-09T08:00:00+08:00"
DISPLAY = "2026-12-09 08:00:00（北京时间）"


class ManagedDocumentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "archive"
        self.frontmatter = Path(temp.name) / "frontmatter.txt"
        self.managed = Path(temp.name) / "managed.md"

    def write(self, target, frontmatter, body, sources=(), force=False):
        self.frontmatter.write_text(frontmatter, encoding="utf-8")
        self.managed.write_text(body, encoding="utf-8")
        return io.write_document(
            self.root, target, self.frontmatter, self.managed, list(sources), force_regenerate=force
        )

    def record(self, day="2026-11-30", clock=None, started_at=None, completed_at=None, status="UNVERIFIED"):
        work_id = io.make_uuid7()
        paths = io.report_paths(self.root, date.fromisoformat(day), work_id)
        frontmatter = f"""schema_version: 1
document_type: work_record
work_id: {work_id}
date: {day}
project: "样例项目"
work_type: development
source_ai: codex
source_ref: "回归样例"
status: {status}
created_at: "{STAMP}"
updated_at: "{STAMP}"
"""
        if clock:
            frontmatter += f'time: "{clock}+08:00"\n'
        if started_at:
            frontmatter += f'started_at: "{started_at}"\n'
        if completed_at:
            frontmatter += f'completed_at: "{completed_at}"\n'
        use_legacy = clock is not None and started_at is None and completed_at is None
        if started_at or completed_at:
            time_lines = self.goal_time_lines(started_at, completed_at, status)
            if clock:
                time_lines = f"- 工作时间：{clock}（北京时间）\n" + time_lines
        elif use_legacy:
            shown_clock = f"{clock}（北京时间）" if clock else "时刻未记录"
            time_lines = f"- 工作时间：{shown_clock}"
        else:
            time_lines = self.goal_time_lines(None, None, status)
        body = f"""# 检查来源时间

## 记录摘要
- 文档类型：工作记录（work_record）
- 工作类型：开发实现（development）
- 当前状态：{io.STATUS_LABELS[status]}（{status}）
- 工作日期：{day}
{time_lines}
- 创建时间：{DISPLAY}
- 更新时间：{DISPLAY}

## 实际结果
记录样例现象，结果待核实。
"""
        return Path(paths["record_path"]), frontmatter, body

    def goal_time_lines(self, started_at, completed_at, status):
        started = io.display_timestamp(started_at) if started_at else "未记录（缺少时间依据）"
        if completed_at:
            completed = io.display_timestamp(completed_at)
        elif status in {"IN_PROGRESS", "BLOCKED"}:
            completed = "尚未完成"
        else:
            completed = "未记录（缺少时间依据）"
        return f"- 开始时间：{started}\n- 完成时间：{completed}"

    def daily(self, day, records):
        paths = io.report_paths(self.root, date.fromisoformat(day), None)
        fingerprint = io.fingerprint_sources(self.root, records)
        weekly = Path(paths["weekly_path"]).relative_to(self.root).as_posix()
        ids = "\n".join(f"  - {work_id}" for work_id in fingerprint["work_ids"])
        frontmatter = f"""schema_version: 1
document_type: daily_report
date: {day}
week_id: {paths["week_id"]}
weekly_report: {json.dumps(weekly, ensure_ascii=False)}
source_work_ids:
{ids}
source_fingerprint: "{fingerprint["source_fingerprint"]}"
generated_at: "{STAMP}"
"""
        body = f"""# {day} 工作日报

## 报告摘要
- 文档类型：工作日报（daily_report）
- 报告日期：{day}
- 对应周次：{paths["week_id"]}
- 生成时间：{DISPLAY}
"""
        return Path(paths["daily_path"]), frontmatter, body

    def weekly(self, day, dailies, records):
        paths = io.report_paths(self.root, date.fromisoformat(day), None)
        fingerprint = io.fingerprint_sources(self.root, dailies + records)
        daily_paths = "\n".join(
            "  - " + json.dumps(path.relative_to(self.root).as_posix(), ensure_ascii=False)
            for path in dailies
        )
        ids = "\n".join(f"  - {work_id}" for work_id in fingerprint["work_ids"])
        frontmatter = f"""schema_version: 1
document_type: weekly_report
week_id: {paths["week_id"]}
period_start: {paths["period_start"]}
period_end: {paths["period_end"]}
source_daily:
{daily_paths}
source_work_ids:
{ids}
source_fingerprint: "{fingerprint["source_fingerprint"]}"
generated_at: "{STAMP}"
"""
        body = f"""# {paths["week_id"]} 工作周报

## 报告摘要
- 文档类型：工作周报（weekly_report）
- 对应周次：{paths["week_id"]}
- 报告周期：{paths["period_start"]} 至 {paths["period_end"]}
- 生成时间：{DISPLAY}
"""
        return Path(paths["weekly_path"]), frontmatter, body

    def write_source_day(self, day):
        record, frontmatter, body = self.record(day)
        self.assertEqual(self.write(record, frontmatter, body), "created")
        daily, frontmatter, body = self.daily(day, [record])
        self.assertEqual(self.write(daily, frontmatter, body, [record]), "created")
        return record, daily

    def test_record_create_update_and_noop_keep_identity_and_human_bytes(self):
        target, frontmatter, body = self.record(clock="07:08:09")
        self.assertEqual(self.write(target, frontmatter, body), "created")
        old_data, _, _ = io.parse_managed_document(io.read_utf8_exact(target))
        self.assertEqual(uuid.UUID(old_data["work_id"][4:]).version, 7)
        human = "\r\n人工说明保留空白  \r\n".encode()
        empty_human = f"{io.HUMAN_START}\n{io.HUMAN_END}".encode()
        populated_human = io.HUMAN_START.encode() + human + io.HUMAN_END.encode()
        target.write_bytes(target.read_bytes().replace(empty_human, populated_human))

        updated = body.replace("结果待核实", "待补本机验证")
        self.assertEqual(self.write(target, frontmatter, updated), "updated")
        new_data, _, _ = io.parse_managed_document(io.read_utf8_exact(target))
        self.assertEqual(old_data["work_id"], new_data["work_id"])
        self.assertEqual(old_data["created_at"], new_data["created_at"])
        self.assertIn(populated_human, target.read_bytes())
        content = target.read_bytes()
        self.assertEqual(self.write(target, frontmatter, updated), "unchanged")
        self.assertEqual(target.read_bytes(), content)

    def test_extra_markers_are_rejected_on_create_and_update(self):
        target, frontmatter, body = self.record()
        for marker in (io.AI_START, io.AI_END, io.HUMAN_START, io.HUMAN_END):
            with self.subTest(action="create", marker=marker):
                with self.assertRaises(io.SafetyError):
                    self.write(target, frontmatter, body + "\n" + marker)
                self.assertFalse(target.exists())
            target.unlink(missing_ok=True)

        self.assertEqual(self.write(target, frontmatter, body), "created")
        original = target.read_bytes()
        for marker in (io.AI_START, io.AI_END, io.HUMAN_START, io.HUMAN_END):
            with self.subTest(action="update", marker=marker):
                with self.assertRaises(io.SafetyError):
                    self.write(target, frontmatter, body + "\n" + marker)
                self.assertEqual(target.read_bytes(), original)
            target.write_bytes(original)

    def test_existing_illegal_marker_layouts_are_not_overwritten(self):
        target, frontmatter, body = self.record()
        self.assertEqual(self.write(target, frontmatter, body), "created")
        original = io.read_utf8_exact(target)
        variants = {
            "missing": original.replace(io.AI_END, ""),
            "nested": original.replace(io.AI_END, "").replace(io.HUMAN_END, io.HUMAN_END + io.AI_END),
            "reversed": original.replace(io.AI_START, "TEMP").replace(io.AI_END, io.AI_START).replace("TEMP", io.AI_END),
        }
        for name, broken in variants.items():
            with self.subTest(layout=name):
                target.write_bytes(broken.encode())
                with self.assertRaises(io.SafetyError):
                    self.write(target, frontmatter, body)
                self.assertEqual(target.read_bytes(), broken.encode())

    def test_record_summary_fields_are_required_and_unique(self):
        target, frontmatter, body = self.record()
        self.assertNotIn("\ntime:", frontmatter)
        self.assertEqual(self.write(target, frontmatter, body), "created")
        original = target.read_bytes()
        heading = "## 记录摘要"
        variants = {
            "missing heading": body.replace(heading, "## 旧版摘要"),
            "missing property": body.replace("- 工作类型：开发实现（development）\n", ""),
            "duplicate property": body.replace(heading, heading + "\n- 当前状态：未验证（UNVERIFIED）"),
            "conflicting type": body.replace(heading, heading + "\n- 工作类型：调研分析（research）"),
            "conflicting date": body.replace(heading, heading + "\n* **工作日期**: 2026-12-01"),
            "unsupported start": body.replace(
                "- 开始时间：未记录（缺少时间依据）",
                "- 开始时间：2026-11-30 00:00:00（北京时间）",
            ),
        }
        for name, invalid in variants.items():
            with self.subTest(summary=name):
                with self.assertRaises(io.SafetyError):
                    self.write(target, frontmatter, invalid)
                self.assertEqual(target.read_bytes(), original)
            target.write_bytes(original)

    def test_existing_source_summary_is_checked_and_pre_summary_legacy_is_supported(self):
        record, header, body = self.record()
        self.assertEqual(self.write(record, header, body), "created")
        daily, daily_header, daily_body = self.daily("2026-11-30", [record])
        original = io.read_utf8_exact(record)
        record.write_bytes(original.replace(
            "## 记录摘要", "## 记录摘要\n- 当前状态：已完成（COMPLETED）"
        ).encode())
        with self.assertRaisesRegex(io.SafetyError, "exactly one matching field: - 当前状态"):
            io.fingerprint_sources(self.root, [record])
        with self.assertRaisesRegex(io.SafetyError, "exactly one matching field: - 当前状态"):
            self.write(daily, daily_header, daily_body, [record])
        self.assertFalse(daily.exists())

        legacy_body = "# 历史工作记录\n\n## 实际结果\n保留旧记录和人工备注。"
        legacy_human = "\r\n人工追加内容\r\n"
        record.write_bytes(io.build_document(header, legacy_body, legacy_human).encode())
        daily, daily_header, daily_body = self.daily("2026-11-30", [record])
        self.assertEqual(self.write(daily, daily_header, daily_body, [record]), "created")
        self.assertEqual(self.write(record, header, body), "updated")
        self.assertEqual(io.parse_managed_document(io.read_utf8_exact(record))[2], legacy_human)

    def test_report_summary_conflicts_are_rejected(self):
        record, daily = self.write_source_day("2026-11-30")
        _, daily_header, daily_body = self.daily("2026-11-30", [record])
        old_daily = daily.read_bytes()
        conflicting = daily_body + "- 报告日期：2026-12-01\n"
        with self.subTest(document="daily"):
            with self.assertRaises(io.SafetyError):
                self.write(daily, daily_header, conflicting, [record])
            self.assertEqual(daily.read_bytes(), old_daily)
        daily.write_bytes(old_daily)
        week, header, body = self.weekly("2026-11-30", [daily], [record])
        with self.subTest(document="weekly"):
            with self.assertRaises(io.SafetyError):
                self.write(week, header, body + "- 报告周期：2026-12-01 至 2026-12-07", [daily, record])
            self.assertFalse(week.exists())

    def test_report_paths_fingerprints_and_default_noop(self):
        first_record, first_daily = self.write_source_day("2026-11-30")
        second_record, second_daily = self.write_source_day("2026-12-01")
        sources = [first_daily, second_daily, first_record, second_record]
        self.assertEqual(
            io.fingerprint_sources(self.root, sources),
            io.fingerprint_sources(self.root, list(reversed(sources))),
        )
        week, header, body = self.weekly(
            "2026-12-01", [first_daily, second_daily], [first_record, second_record]
        )
        self.assertEqual(week.parent.relative_to(self.root).as_posix(), "周报/2026/11")
        self.assertIn("2026-W49（11月30日-12月06日）", week.name)
        self.assertEqual(self.write(week, header, body, sources), "created")
        original = week.read_bytes()
        new_stamp = "2026-12-09T09:00:00+08:00"
        new_display = "2026-12-09 09:00:00（北京时间）"
        self.assertEqual(
            self.write(week, header.replace(STAMP, new_stamp), body.replace(DISPLAY, new_display), sources),
            "unchanged",
        )
        self.assertEqual(week.read_bytes(), original)
        with self.assertRaises(io.SafetyError):
            self.write(week, header, body + io.HUMAN_START, sources)
        self.assertEqual(week.read_bytes(), original)
        new_year = io.report_paths(self.root, date(2027, 1, 1), None)
        self.assertEqual((new_year["week_id"], new_year["period_start"], new_year["period_end"]),
                         ("2026-W53", "2026-12-28", "2027-01-03"))
        self.assertEqual(Path(new_year["weekly_path"]).parent.relative_to(self.root).as_posix(), "周报/2026/12")

    def test_weekly_rejects_swapped_daily_ids_and_retains_union_check(self):
        first_record, first_daily = self.write_source_day("2026-11-30")
        second_record, second_daily = self.write_source_day("2026-12-01")
        dailies = [first_daily, second_daily]
        records = [first_record, second_record]
        sources = dailies + records
        week, header, body = self.weekly("2026-11-30", dailies, records)
        week_missing, incomplete_header, _ = self.weekly("2026-11-30", dailies, [first_record])
        with self.assertRaisesRegex(io.SafetyError, "work IDs declared"):
            self.write(week_missing, incomplete_header, body, dailies + [first_record])
        self.assertFalse(week.exists())

        original_dailies = [daily.read_bytes() for daily in dailies]
        swapped_dailies = [
            content.replace(correct.stem.encode(), wrong.stem.encode())
            for content, correct, wrong in zip(original_dailies, records, reversed(records))
        ]
        for daily, content in zip(dailies, swapped_dailies):
            daily.write_bytes(content)
        _, swapped_header, _ = self.weekly("2026-11-30", dailies, records)
        with self.subTest(action="create"):
            with self.assertRaisesRegex(io.SafetyError, "2026-11-30"):
                self.write(week, swapped_header, body, sources)
            self.assertFalse(week.exists())
        week.unlink(missing_ok=True)

        for daily, content in zip(dailies, original_dailies):
            daily.write_bytes(content)
        self.assertEqual(self.write(week, header, body, sources), "created")
        original = week.read_bytes()
        for daily, content in zip(dailies, swapped_dailies):
            daily.write_bytes(content)
        with self.subTest(action="update"):
            with self.assertRaisesRegex(io.SafetyError, "2026-11-30"):
                self.write(week, swapped_header, body, sources)
            self.assertEqual(week.read_bytes(), original)

    def test_weekly_binds_only_the_selected_sources(self):
        record, daily = self.write_source_day("2026-11-30")
        self.write_source_day("2026-12-01")
        week, header, body = self.weekly("2026-11-30", [daily], [record])
        self.assertEqual(self.write(week, header, body, [daily, record]), "created")
        data, _, _ = io.parse_managed_document(io.read_utf8_exact(week))
        self.assertEqual(data["source_daily"], [daily.relative_to(self.root).as_posix()])
        self.assertEqual(data["source_work_ids"], [record.stem])

    def test_goal_times_follow_evidence_and_keep_archive_rules(self):
        cases = {
            "both": ("2026-12-09T09:15:00+08:00", "2026-12-09T11:32:00+08:00", "COMPLETED"),
            "start only": ("2026-12-09T09:15:00+08:00", None, "IN_PROGRESS"),
            "completion only": (None, "2026-12-09T11:32:00+08:00", "COMPLETED"),
            "neither while completed": (None, None, "COMPLETED"),
            "unfinished": (None, None, "IN_PROGRESS"),
        }
        for name, (started_at, completed_at, status) in cases.items():
            with self.subTest(case=name):
                target, header, body = self.record(
                    "2026-12-09", started_at=started_at, completed_at=completed_at, status=status
                )
                self.assertNotIn("\ntime:", header)
                self.assertEqual(self.write(target, header, body), "created")
                data, managed, _ = io.parse_managed_document(io.read_utf8_exact(target))
                self.assertEqual(data["status"], status)
                self.assertEqual(data.get("started_at"), started_at)
                self.assertEqual(data.get("completed_at"), completed_at)
                self.assertIn("2026/12/09", target.relative_to(self.root).as_posix())
                if status == "IN_PROGRESS" and completed_at is None:
                    self.assertIn("- 完成时间：尚未完成", managed)
                if status == "COMPLETED" and completed_at is None:
                    self.assertIn("- 完成时间：未记录（缺少时间依据）", managed)
                    self.assertNotIn("尚未完成", managed)

        cross_day, header, body = self.record(
            "2026-12-09",
            started_at="2026-12-08T23:40:00+08:00",
            completed_at="2026-12-09T00:10:00+08:00",
            status="COMPLETED",
        )
        self.assertEqual(self.write(cross_day, header, body), "created")
        self.assertIn("2026/12/09", cross_day.relative_to(self.root).as_posix())
        daily, daily_header, daily_body = self.daily("2026-12-09", [cross_day])
        self.assertEqual(self.write(daily, daily_header, daily_body, [cross_day]), "created")
        other_day, other_header, other_body = self.daily("2026-12-08", [cross_day])
        with self.assertRaisesRegex(io.SafetyError, "does not match report date"):
            self.write(other_day, other_header, other_body, [cross_day])

        reversed_record, reversed_header, reversed_body = self.record(
            "2026-12-09",
            started_at="2026-12-09T12:00:00+08:00",
            completed_at="2026-12-09T01:00:00Z",
            status="COMPLETED",
        )
        with self.assertRaisesRegex(io.SafetyError, "started_at must not be later"):
            self.write(reversed_record, reversed_header, reversed_body)
        self.assertFalse(reversed_record.exists())
        repaired, repaired_header, repaired_body = self.record(
            "2026-12-09", started_at=None, completed_at="2026-12-09T09:00:00+08:00", status="COMPLETED"
        )
        self.assertEqual(self.write(repaired, repaired_header, repaired_body), "created")

        hidden, hidden_header, hidden_body = self.record(
            started_at="2026-11-30T09:15:00+08:00", status="IN_PROGRESS"
        )
        hidden_body = hidden_body.replace("- 开始时间：2026-11-30 09:15:00（北京时间）\n", "")
        with self.assertRaisesRegex(io.SafetyError, "both goal time fields"):
            self.write(hidden, hidden_header, hidden_body)
        self.assertFalse(hidden.exists())

    def test_goal_time_updates_keep_identity_and_skip_maintenance_only_rewrites(self):
        target, header, body = self.record(status="IN_PROGRESS")
        self.assertEqual(self.write(target, header, body), "created")
        human = "\r\n人工说明保留空白  \r\n"
        empty_human = f"{io.HUMAN_START}\n{io.HUMAN_END}"
        target.write_text(io.read_utf8_exact(target).replace(empty_human, io.HUMAN_START + human + io.HUMAN_END), encoding="utf-8", newline="")
        original_data, _, _ = io.parse_managed_document(io.read_utf8_exact(target))
        supplemented, supplemented_header, supplemented_body = self.record(
            started_at="2026-11-30T09:15:00+08:00", status="COMPLETED", completed_at="2026-11-30T11:32:00+08:00"
        )
        supplemented_header = supplemented_header.replace(supplemented.stem, target.stem)
        self.assertEqual(self.write(target, supplemented_header, supplemented_body), "updated")
        updated, _, human_inner = io.parse_managed_document(io.read_utf8_exact(target))
        self.assertEqual(updated["work_id"], original_data["work_id"])
        self.assertEqual(updated["created_at"], original_data["created_at"])
        self.assertEqual(updated["started_at"], "2026-11-30T09:15:00+08:00")
        self.assertEqual(human_inner, human)

        stamped = supplemented_header.replace(
            'updated_at: "2026-12-09T08:00:00+08:00"',
            'updated_at: "2026-12-09T18:00:00+08:00"',
        )
        stamped_body = supplemented_body.replace(
            "- 更新时间：2026-12-09 08:00:00（北京时间）",
            "- 更新时间：2026-12-09 18:00:00（北京时间）",
        )
        before = target.read_bytes()
        self.assertEqual(self.write(target, stamped, stamped_body), "unchanged")
        self.assertEqual(target.read_bytes(), before)

        reopened_header = supplemented_header.replace("status: COMPLETED", "status: IN_PROGRESS")
        reopened_header = "\n".join(
            line for line in reopened_header.splitlines() if not line.startswith("completed_at:")
        ) + "\n"
        reopened_body = supplemented_body.replace(
            "- 当前状态：已完成（COMPLETED）", "- 当前状态：进行中（IN_PROGRESS）"
        ).replace(
            "- 完成时间：2026-11-30 11:32:00（北京时间）", "- 完成时间：尚未完成"
        )
        self.assertEqual(self.write(target, reopened_header, reopened_body), "updated")
        reopened, _, _ = io.parse_managed_document(io.read_utf8_exact(target))
        self.assertEqual(reopened["status"], "IN_PROGRESS")
        self.assertNotIn("completed_at", reopened)
        self.assertEqual(reopened["started_at"], "2026-11-30T09:15:00+08:00")

    def test_legacy_time_and_new_goal_times_aggregate_together(self):
        legacy, legacy_header, legacy_body = self.record(clock="08:00:00")
        current, current_header, current_body = self.record(
            started_at="2026-11-30T09:15:00+08:00",
            completed_at="2026-11-30T11:32:00+08:00",
            status="COMPLETED",
        )
        self.assertEqual(self.write(legacy, legacy_header, legacy_body), "created")
        self.assertEqual(self.write(current, current_header, current_body), "created")
        daily, daily_header, daily_body = self.daily("2026-11-30", [legacy, current])
        self.assertEqual(self.write(daily, daily_header, daily_body, [legacy, current]), "created")
        week, week_header, week_body = self.weekly("2026-11-30", [daily], [legacy, current])
        self.assertEqual(self.write(week, week_header, week_body, [daily, legacy, current]), "created")
        legacy_data, legacy_managed, _ = io.parse_managed_document(io.read_utf8_exact(legacy))
        current_data, _, _ = io.parse_managed_document(io.read_utf8_exact(current))
        self.assertEqual(legacy_data["time"], "08:00:00+08:00")
        self.assertNotIn("started_at", legacy_data)
        self.assertIn("- 工作时间：08:00:00（北京时间）", legacy_managed)
        self.assertNotIn("开始时间", legacy_managed)
        self.assertEqual(current_data["started_at"], "2026-11-30T09:15:00+08:00")
        self.assertNotIn("time", current_data)

    def test_time_conflicts_omissions_and_summary_bypass_are_rejected(self):
        for status in ("IN_PROGRESS", "BLOCKED"):
            with self.subTest(conflict=status):
                target, header, body = self.record(
                    started_at="2026-11-30T09:15:00+08:00",
                    completed_at="2026-11-30T11:32:00+08:00",
                    status=status,
                )
                body = body.replace("- 完成时间：尚未完成", "- 完成时间：2026-11-30 11:32:00（北京时间）")
                with self.assertRaisesRegex(io.SafetyError, "must not include completed_at"):
                    self.write(target, header, body)
                self.assertFalse(target.exists())

        unfinished, unfinished_header, unfinished_body = self.record(status="COMPLETED")
        self.assertEqual(self.write(unfinished, unfinished_header, unfinished_body), "created")
        claimed, claimed_header, claimed_body = self.record(
            status="UNVERIFIED", completed_at="2026-11-30T11:32:00+08:00"
        )
        self.assertEqual(self.write(claimed, claimed_header, claimed_body), "created")
        claimed_data, _, _ = io.parse_managed_document(io.read_utf8_exact(claimed))
        self.assertEqual(claimed_data["status"], "UNVERIFIED")
        self.assertEqual(claimed_data["completed_at"], "2026-11-30T11:32:00+08:00")

        target, header, body = self.record(
            status="COMPLETED",
            started_at="2026-11-30T09:15:00+08:00",
            completed_at="2026-11-30T11:32:00+08:00",
        )
        self.assertEqual(self.write(target, header, body), "created")
        human = "\r\n保留人工区\r\n"
        original = io.read_utf8_exact(target).replace(
            f"{io.HUMAN_START}\n{io.HUMAN_END}",
            io.HUMAN_START + human + io.HUMAN_END,
        )
        target.write_bytes(original.encode())
        before = target.read_bytes()
        omitted_header = "\n".join(
            line for line in header.splitlines()
            if not line.startswith(("started_at:", "completed_at:"))
        ) + "\n"
        omitted_body = body.replace(
            "- 开始时间：2026-11-30 09:15:00（北京时间）", "- 开始时间：未记录（缺少时间依据）"
        ).replace(
            "- 完成时间：2026-11-30 11:32:00（北京时间）", "- 完成时间：未记录（缺少时间依据）"
        )
        with self.assertRaisesRegex(io.SafetyError, "update omits existing started_at"):
            self.write(target, omitted_header, omitted_body)
        self.assertEqual(target.read_bytes(), before)

        corrected_header = header.replace(
            'started_at: "2026-11-30T09:15:00+08:00"',
            'started_at: "2026-11-30T09:20:00+08:00"',
        )
        corrected_body = body.replace(
            "- 开始时间：2026-11-30 09:15:00（北京时间）",
            "- 开始时间：2026-11-30 09:20:00（北京时间）",
        )
        self.assertEqual(self.write(target, corrected_header, corrected_body), "updated")
        corrected, _, human_inner = io.parse_managed_document(io.read_utf8_exact(target))
        self.assertEqual(corrected["started_at"], "2026-11-30T09:20:00+08:00")
        self.assertEqual(corrected["completed_at"], "2026-11-30T11:32:00+08:00")
        self.assertEqual(corrected["work_id"], target.stem)
        self.assertEqual(human_inner, human)

        cleared_header = "clear_time_fields:\n  - started_at\n" + "\n".join(
            line for line in corrected_header.splitlines() if not line.startswith("started_at:")
        ) + "\n"
        cleared_body = corrected_body.replace(
            "- 开始时间：2026-11-30 09:20:00（北京时间）", "- 开始时间：未记录（缺少时间依据）"
        )
        self.assertEqual(self.write(target, cleared_header, cleared_body), "updated")
        cleared_text = io.read_utf8_exact(target)
        self.assertNotIn("clear_time_fields", cleared_text)
        cleared, _, _ = io.parse_managed_document(cleared_text)
        self.assertNotIn("started_at", cleared)
        self.assertEqual(cleared["completed_at"], "2026-11-30T11:32:00+08:00")

        legacy, legacy_header, legacy_body = self.record(clock="08:00:00")
        self.assertEqual(self.write(legacy, legacy_header, legacy_body), "created")
        legacy_before = legacy.read_bytes()
        legacy_omitted = "\n".join(
            line for line in legacy_header.splitlines() if not line.startswith("time:")
        ) + "\n"
        legacy_body_omitted = legacy_body.replace(
            "- 工作时间：08:00:00（北京时间）", "- 工作时间：时刻未记录"
        )
        with self.assertRaisesRegex(io.SafetyError, "update omits existing time"):
            self.write(legacy, legacy_omitted, legacy_body_omitted)
        self.assertEqual(legacy.read_bytes(), legacy_before)

        sourced, sourced_header, sourced_body = self.record(
            "2026-12-09", started_at="2026-12-09T09:15:00+08:00", status="IN_PROGRESS"
        )
        self.assertEqual(self.write(sourced, sourced_header, sourced_body), "created")
        stripped, count = re.subn(
            r"## 记录摘要\r?\n(?:- .+\r?\n)+",
            "",
            io.read_utf8_exact(sourced),
            count=1,
        )
        self.assertEqual(count, 1)
        sourced.write_bytes(stripped.encode())
        with self.assertRaisesRegex(io.SafetyError, "记录摘要"):
            io.fingerprint_sources(self.root, [sourced])
        daily = Path(io.report_paths(self.root, date(2026, 12, 9), None)["daily_path"])
        weekly = Path(io.report_paths(self.root, date(2026, 12, 9), None)["weekly_path"])
        daily_header = f"""schema_version: 1
document_type: daily_report
date: 2026-12-09
week_id: 2026-W50
weekly_report: {json.dumps(weekly.relative_to(self.root).as_posix(), ensure_ascii=False)}
source_work_ids:
  - {sourced.stem}
source_fingerprint: "sha256:{'0' * 64}"
generated_at: "{STAMP}"
"""
        daily_body = """# 2026-12-09 工作日报

## 报告摘要
- 文档类型：工作日报（daily_report）
- 报告日期：2026-12-09
- 对应周次：2026-W50
- 生成时间：2026-12-09 08:00:00（北京时间）
"""
        with self.assertRaisesRegex(io.SafetyError, "记录摘要"):
            self.write(daily, daily_header, daily_body, [sourced])
        self.assertFalse(daily.exists())

        finished, finished_header, finished_body = self.record(
            "2026-12-09", completed_at="2026-12-09T11:32:00+08:00", status="COMPLETED"
        )
        self.assertEqual(self.write(finished, finished_header, finished_body), "created")
        stripped, count = re.subn(
            r"## 记录摘要\r?\n(?:- .+\r?\n)+", "", io.read_utf8_exact(finished), count=1
        )
        self.assertEqual(count, 1)
        finished.write_bytes(stripped.encode())
        with self.assertRaisesRegex(io.SafetyError, "记录摘要"):
            io.fingerprint_sources(self.root, [finished])

    def test_force_regenerate_rewrites_changed_report_text_only(self):
        help_text = subprocess.run(
            [sys.executable, str(Path(io.__file__).resolve()), "write-document", "--help"],
            check=True, capture_output=True, text=True, encoding="utf-8",
        ).stdout
        self.assertIn("--force-regenerate", help_text)

        record, daily = self.write_source_day("2026-11-30")
        _, header, body = self.daily("2026-11-30", [record])
        human = "\r\n人工周报说明  \r\n"
        daily.write_bytes(daily.read_bytes().replace(
            f"{io.HUMAN_START}\n{io.HUMAN_END}".encode(),
            io.HUMAN_START.encode() + human.encode() + io.HUMAN_END.encode(),
        ))
        before = daily.read_bytes()
        new_stamp = "2026-12-09T10:00:00+08:00"
        new_display = "2026-12-09 10:00:00（北京时间）"
        changed_header = header.replace(STAMP, new_stamp)
        changed_body = body.replace(DISPLAY, new_display) + "\n## 今日结论\n来源未变，但结论已重写。\n"
        bad_header = changed_header.replace(
            changed_header.split('source_fingerprint: "')[1].split('"')[0], "sha256:" + ("ab" * 32)
        )
        with self.assertRaisesRegex(io.SafetyError, "source_fingerprint"):
            self.write(daily, bad_header, changed_body, [record], force=True)
        self.assertEqual(daily.read_bytes(), before)
        with self.assertRaises(io.SafetyError):
            self.write(daily, changed_header, changed_body + io.AI_START, [record], force=True)
        self.assertEqual(daily.read_bytes(), before)
        self.assertEqual(self.write(daily, changed_header, changed_body, [record]), "unchanged")
        self.assertEqual(daily.read_bytes(), before)
        self.assertEqual(self.write(daily, changed_header, changed_body, [record], force=True), "updated")
        stored = io.read_utf8_exact(daily)
        self.assertIn("来源未变，但结论已重写。", stored)
        self.assertIn(human, stored)
        refreshed, _, _ = io.parse_managed_document(stored)
        self.assertEqual(refreshed["generated_at"], new_stamp)
        self.assertEqual(refreshed["source_fingerprint"], io.fingerprint_sources(self.root, [record])["source_fingerprint"])

        later_stamp = "2026-12-09T11:00:00+08:00"
        later_header = changed_header.replace(new_stamp, later_stamp)
        later_body = changed_body.replace(new_display, "2026-12-09 11:00:00（北京时间）")
        unchanged_bytes = daily.read_bytes()
        self.assertEqual(self.write(daily, later_header, later_body, [record], force=True), "unchanged")
        self.assertEqual(daily.read_bytes(), unchanged_bytes)

        week, week_header, week_body = self.weekly("2026-11-30", [daily], [record])
        self.assertEqual(self.write(week, week_header, week_body, [daily, record]), "created")
        week_before = week.read_bytes()
        week_header_new = week_header.replace(STAMP, new_stamp)
        week_body_new = week_body.replace(DISPLAY, new_display) + "\n## 本周结论\n周报正文已重写。\n"
        self.assertEqual(self.write(week, week_header_new, week_body_new, [daily, record]), "unchanged")
        self.assertEqual(week.read_bytes(), week_before)
        self.assertEqual(
            self.write(week, week_header_new, week_body_new, [daily, record], force=True), "updated"
        )
        self.assertIn("周报正文已重写。", io.read_utf8_exact(week))

        revised = io.read_utf8_exact(record).replace("结果待核实", "来源内容已变化")
        record.write_text(revised, encoding="utf-8", newline="\n")
        with self.assertRaisesRegex(io.SafetyError, "source_fingerprint"):
            self.write(daily, changed_header, changed_body, [record], force=True)
        _, rebound_header, rebound_body = self.daily("2026-11-30", [record])
        self.assertEqual(self.write(daily, rebound_header, rebound_body, [record], force=True), "updated")
        rebound, _, _ = io.parse_managed_document(io.read_utf8_exact(daily))
        self.assertEqual(
            rebound["source_fingerprint"],
            io.fingerprint_sources(self.root, [record])["source_fingerprint"],
        )

        wrong_path = self.root / "日报" / "wrong.md"
        with self.assertRaisesRegex(io.SafetyError, "target path"):
            self.write(wrong_path, rebound_header, rebound_body, [record], force=True)
        self.assertFalse(wrong_path.exists())

        work, work_header, work_body = self.record()
        self.assertEqual(self.write(work, work_header, work_body), "created")
        work_before = work.read_bytes()
        with self.assertRaisesRegex(io.SafetyError, "force-regenerate applies only"):
            self.write(work, work_header, work_body, force=True)
        self.assertEqual(work.read_bytes(), work_before)

    def test_maintenance_compare_ignores_only_the_summary_line(self):
        record, daily = self.write_source_day("2026-11-30")
        _, header, body = self.daily("2026-11-30", [record])
        cited = body.replace(
            "## 报告摘要",
            f"## 历史报告引用\n- 生成时间：{DISPLAY}\n\n## 报告摘要",
            1,
        )
        self.assertEqual(self.write(daily, header, cited, [record], force=True), "updated")
        before = daily.read_bytes()
        later = "2026-12-09T10:00:00+08:00"
        later_display = "2026-12-09 10:00:00（北京时间）"
        summary_only = _replace_nth(cited, f"- 生成时间：{DISPLAY}", f"- 生成时间：{later_display}", 1)
        later_header = header.replace(STAMP, later)
        self.assertEqual(self.write(daily, later_header, summary_only, [record], force=True), "unchanged")
        self.assertEqual(daily.read_bytes(), before)
        self.assertRegex(
            io.read_utf8_exact(daily),
            r"## 历史报告引用\r?\n- 生成时间：" + re.escape(DISPLAY),
        )

        moved_citation = _replace_nth(
            summary_only, f"- 生成时间：{DISPLAY}", "- 生成时间：2026-12-01 09:00:00（北京时间）", 0
        )
        self.assertEqual(self.write(daily, later_header, moved_citation, [record], force=True), "updated")
        stored = io.read_utf8_exact(daily)
        self.assertIn("- 生成时间：2026-12-01 09:00:00（北京时间）", stored)
        self.assertIn(f"- 生成时间：{later_display}", stored)

        work, work_header, work_body = self.record()
        self.assertEqual(self.write(work, work_header, work_body), "created")
        quoted = work_body.replace(
            "## 记录摘要",
            f"## 历史记录引用\n- 更新时间：{DISPLAY}\n\n## 记录摘要",
            1,
        )
        self.assertEqual(self.write(work, work_header, quoted), "updated")
        work_before = work.read_bytes()
        work_later = "2026-12-09T11:00:00+08:00"
        work_later_display = "2026-12-09 11:00:00（北京时间）"
        work_summary_only = _replace_nth(
            quoted, f"- 更新时间：{DISPLAY}", f"- 更新时间：{work_later_display}", 1
        )
        work_header_later = work_header.replace(
            f'updated_at: "{STAMP}"', f'updated_at: "{work_later}"', 1
        )
        self.assertEqual(self.write(work, work_header_later, work_summary_only), "unchanged")
        self.assertEqual(work.read_bytes(), work_before)

        work_moved = _replace_nth(
            work_summary_only, f"- 更新时间：{DISPLAY}", "- 更新时间：2026-12-01 09:00:00（北京时间）", 0
        )
        self.assertEqual(self.write(work, work_header_later, work_moved), "updated")
        self.assertRegex(
            io.read_utf8_exact(work),
            r"## 历史记录引用\r?\n- 更新时间：2026-12-01 09:00:00（北京时间）",
        )


def _replace_nth(text, old, new, nth):
    start = -1
    for _ in range(nth + 1):
        start = text.find(old, start + 1)
        if start < 0:
            raise AssertionError(f"missing occurrence {nth} of {old}")
    return text[:start] + new + text[start + len(old):]


if __name__ == "__main__":
    unittest.main()
