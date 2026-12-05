"""四条验收标准逐条对应用例 + 10 份样例矩阵。

AC1 缺少 long 档位的样例校验失败
AC2 reminders 中 day 重复的样例校验失败（uniqueItems 或自定义检查）
AC3 suggested_time 为 25:00 的样例校验失败
AC4 5 份合法样例全部通过、5 份非法样例全部失败
"""
import copy
import json
import re

import pytest

from community_copy_lib import (
    LENGTH_CAPS,
    duplicate_reminder_days,
    load_json,
    sample_matrix,
    schema_errors,
    validate,
)


def _sample(samples_dir, rel):
    return load_json(samples_dir / rel)


# ---------------------------------------------------------------- AC1
def test_ac1_missing_long_sample_fails(samples_dir, schema):
    payload = _sample(samples_dir, "invalid/missing_long.json")
    violations = validate(payload, schema=schema)
    assert violations, "缺 long 的样例必须校验失败"
    assert violations[0].path == "variants.long"
    assert violations[0].code == "required"


def test_ac1_test_missing_long_is_rejected_pure_schema(samples_dir, schema):
    """只用 JSON Schema（不加代码检查）也必须拦下缺档位。"""
    payload = _sample(samples_dir, "invalid/missing_long.json")
    codes = {v.code for v in schema_errors(payload, schema)}
    assert "required" in codes


@pytest.mark.parametrize("tier", ["short", "medium", "long"])
def test_ac1_each_tier_is_required(samples_dir, base_payload_factory, tier):
    payload = base_payload_factory()
    del payload["variants"][tier]
    assert validate(payload), f"缺 {tier} 档位应校验失败"


# ---------------------------------------------------------------- AC2
def test_ac2_duplicate_day_sample_fails(samples_dir, schema):
    payload = _sample(samples_dir, "invalid/reminders_day_duplicate.json")
    violations = validate(payload, schema=schema)
    assert violations, "day 重复的样例必须校验失败"
    assert any(v.code == "reminder_day_duplicate" for v in violations)
    hit = [v for v in violations if v.code == "reminder_day_duplicate"][0]
    assert hit.path == "reminders[2].day", f"应定位到重复的下标，实际 {hit.path}"


def test_ac2_duplicate_day_is_caught_by_schema_alone(samples_dir, schema):
    """两条 day 相同、文本不同 —— uniqueItems 抓不到，靠每个 day 的 contains/minContains 反查。"""
    payload = _sample(samples_dir, "invalid/reminders_day_duplicate.json")
    assert payload["reminders"][1]["text"] != payload["reminders"][2]["text"]
    codes = [v.code for v in schema_errors(payload, schema)]
    assert "reminder_day_duplicate" in codes, f"纯 Schema 层未拦下，实际 {codes}"


def test_ac2_duplicate_day_is_caught_by_code_check(base_payload_factory):
    """代码层独立实现（不依赖 Schema 的 not/contains），用于给出下标级提示。"""
    payload = base_payload_factory()
    payload["reminders"][2]["day"] = payload["reminders"][1]["day"]
    hits = duplicate_reminder_days(payload)
    assert [h.path for h in hits] == ["reminders[2].day"]


def test_ac2_identical_items_hit_unique_items(base_payload_factory):
    payload = base_payload_factory()
    payload["reminders"][2] = copy.deepcopy(payload["reminders"][1])
    codes = {v.code for v in validate(payload)}
    assert "reminder_day_duplicate" in codes or "uniqueItems" in codes


# ---------------------------------------------------------------- AC3
def test_ac3_suggested_time_2500_sample_fails(samples_dir, schema):
    payload = _sample(samples_dir, "invalid/suggested_time_25_00.json")
    assert payload["reminders"][1]["suggested_time"] == "25:00"
    violations = validate(payload, schema=schema)
    assert violations, "25:00 必须校验失败"
    hit = violations[0]
    assert hit.path == "reminders[1].suggested_time"
    assert hit.code == "pattern"
    assert "HH:MM" in hit.message


@pytest.mark.parametrize("value", ["25:00", "24:00", "9:30", "12:60", "23:5", "2330"])
def test_ac3_out_of_range_times_rejected(base_payload_factory, value):
    payload = base_payload_factory()
    payload["reminders"][0]["suggested_time"] = value
    assert validate(payload), f"{value} 应被拒绝"


@pytest.mark.parametrize("value", ["00:00", "09:30", "23:59"])
def test_ac3_boundary_times_accepted(base_payload_factory, value):
    payload = base_payload_factory()
    payload["reminders"][0]["suggested_time"] = value
    assert validate(payload) == []


# ---------------------------------------------------------------- AC4
def test_ac4_exactly_five_valid_and_five_invalid_on_disk(samples_dir):
    valid = sorted((samples_dir / "valid").glob("*.json"))
    invalid = sorted((samples_dir / "invalid").glob("*.json"))
    assert len(valid) == 5, [p.name for p in valid]
    assert len(invalid) == 5, [p.name for p in invalid]


def test_ac4_five_valid_samples_all_pass(samples_dir, schema):
    rows = [r for r in sample_matrix(samples_dir, schema) if r["expect"] == "pass"]
    assert len(rows) == 5
    for r in rows:
        assert r["actual"] == "pass", f"{r['file']} 应通过，违规 {r['codes']}"


def test_ac4_five_invalid_samples_all_fail(samples_dir, schema):
    rows = [r for r in sample_matrix(samples_dir, schema) if r["expect"] == "fail"]
    assert len(rows) == 5
    for r in rows:
        assert r["actual"] == "fail", f"{r['file']} 应失败"


def test_ac4_invalid_samples_fail_for_the_documented_reason(samples_dir, schema):
    expected = {
        "invalid/missing_long.json": "required",
        "invalid/reminders_day_duplicate.json": "reminder_day_duplicate",
        "invalid/suggested_time_25_00.json": "pattern",
        "invalid/short_too_long.json": "maxLength",
        "invalid/auto_send_key.json": "additionalProperties",
    }
    rows = {r["file"]: r for r in sample_matrix(samples_dir, schema)}
    for rel, code in expected.items():
        assert code in rows[rel]["codes"], f"{rel} 期望 {code}，实际 {rows[rel]['codes']}"


def test_ac4_matrix_all_consistent(samples_dir, schema):
    rows = sample_matrix(samples_dir, schema)
    assert all(r["ok"] for r in rows), [r for r in rows if not r["ok"]]
    assert len(rows) == 10


# ------------------------------------------------------- 样例全部虚构
@pytest.mark.parametrize("rel", [
    "valid/event_recap_medium.json",
    "valid/resource_match_digest.json",
    "valid/new_member_welcome.json",
    "valid/site_visit_notice.json",
    "valid/monthly_ops_brief.json",
    "invalid/missing_long.json",
    "invalid/reminders_day_duplicate.json",
    "invalid/suggested_time_25_00.json",
    "invalid/short_too_long.json",
    "invalid/auto_send_key.json",
])
def test_samples_are_fictional(samples_dir, rel):
    """样例只用虚构内容：不出现手机号、邮箱、网址、真实企业名。"""
    raw = (samples_dir / rel).read_text(encoding="utf-8")
    text = "".join(
        v for v in json.loads(raw).get("variants", {}).values() if isinstance(v, str)
    )
    assert "@" not in text, "不应出现邮箱"
    assert "http" not in text.lower(), "不应出现网址"
    assert not re.search(r"1[3-9]\d{9}", text), "不应出现手机号"
    assert not re.search(r"[A-Za-z0-9]{6,}@", text)
    for banned in ("有限公司", "集团股份", "银行股份"):
        assert banned not in text, f"不应出现真实企业名片段：{banned}"


def test_manifest_lists_every_sample_once(samples_dir):
    manifest = load_json(samples_dir / "manifest.json")
    listed = [s["file"] for s in manifest["samples"]]
    assert len(listed) == 10
    assert len(set(listed)) == 10
    on_disk = {f"valid/{p.name}" for p in (samples_dir / "valid").glob("*.json")}
    on_disk |= {f"invalid/{p.name}" for p in (samples_dir / "invalid").glob("*.json")}
    assert set(listed) == on_disk
    assert manifest["schema_id"].endswith("/ops/community_copy.v1.json")
    assert manifest["schema"] == "schemas/ops/community_copy.v1.json"


def test_length_caps_are_the_documented_ones():
    assert LENGTH_CAPS == {"short": 60, "medium": 150, "long": 300}
