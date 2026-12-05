"""边界与封闭性：档位上限、条数上下限、额外字段、渠道枚举、控制字符。"""
import pytest

from community_copy_lib import validate


# ------------------------------------------------ 档位字数边界
@pytest.mark.parametrize("tier,cap", [("short", 60), ("medium", 150), ("long", 300)])
def test_tier_at_cap_passes(base_payload_factory, tier, cap):
    payload = base_payload_factory()
    payload["variants"][tier] = "字" * cap
    assert validate(payload) == [], f"{tier} 恰好 {cap} 字应通过"


@pytest.mark.parametrize("tier,cap", [("short", 60), ("medium", 150), ("long", 300)])
def test_tier_one_over_cap_fails(base_payload_factory, tier, cap):
    payload = base_payload_factory()
    payload["variants"][tier] = "字" * (cap + 1)
    violations = validate(payload)
    assert violations
    assert violations[0].path == f"variants.{tier}"
    assert violations[0].code == "maxLength"
    assert "当前 61 字" in violations[0].message or str(cap + 1) in violations[0].message


def test_empty_variant_fails(base_payload_factory):
    payload = base_payload_factory()
    payload["variants"]["short"] = ""
    assert validate(payload)


# ------------------------------------------------ reminders 条数
@pytest.mark.parametrize("n,ok", [(2, False), (3, True), (4, True), (5, False)])
def test_reminders_item_count(base_payload_factory, n, ok):
    payload = base_payload_factory()
    days = ["T-3", "T-1", "T-0", "T+1"]
    reminders = []
    for i in range(n):
        reminders.append(
            {"day": days[i] if i < 4 else "T+1", "suggested_time": "10:00", "text": f"提醒 {i}"}
        )
    payload["reminders"] = reminders
    assert (validate(payload) == []) is ok, f"{n} 条 reminders 期望 ok={ok}"


def test_reminder_text_at_cap_passes_over_cap_fails(base_payload_factory):
    payload = base_payload_factory()
    payload["reminders"][0]["text"] = "字" * 80
    assert validate(payload) == []
    payload["reminders"][0]["text"] = "字" * 81
    assert validate(payload)


def test_duplicate_day_not_caught_when_days_differ(base_payload_factory):
    """负向对照：day 各不相同就必须通过，避免唯一性规则误杀。"""
    payload = base_payload_factory()
    assert [r["day"] for r in payload["reminders"]] == ["T-3", "T-1", "T-0"]
    assert validate(payload) == []


# ------------------------------------------------ suggested_slots 条数
@pytest.mark.parametrize("n,ok", [(0, False), (1, True), (4, True), (5, False)])
def test_suggested_slots_item_count(base_payload_factory, n, ok):
    payload = base_payload_factory()
    payload["suggested_slots"] = [
        {"channel": "社群", "day": "T-1", "time": "10:00"} for _ in range(n)
    ]
    assert (validate(payload) == []) is ok, f"{n} 个时段期望 ok={ok}"


@pytest.mark.parametrize("channel", ["社群", "朋友圈"])
def test_channel_enum_accepts_known(base_payload_factory, channel):
    payload = base_payload_factory()
    payload["suggested_slots"][0]["channel"] = channel
    assert validate(payload) == []


@pytest.mark.parametrize("channel", ["视频号", "群聊", "", "community"])
def test_channel_enum_rejects_unknown(base_payload_factory, channel):
    payload = base_payload_factory()
    payload["suggested_slots"][0]["channel"] = channel
    violations = validate(payload)
    assert violations
    assert any(v.code == "enum" for v in violations)


@pytest.mark.parametrize("day", ["T-2", "T+0", "T-3 ", "t-3", "今日"])
def test_reminder_day_enum_rejects_unknown(base_payload_factory, day):
    payload = base_payload_factory()
    payload["reminders"][0]["day"] = day
    assert validate(payload)


# ------------------------------------------------ 封闭性
@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda p: p.__setitem__("auto_send", True), id="root-auto_send"),
        pytest.param(lambda p: p.__setitem__("send_at", "2026-12-20T10:00:00+08:00"), id="root-send_at"),
        pytest.param(lambda p: p["variants"].__setitem__("extra_long", "字"), id="variants-extra"),
        pytest.param(lambda p: p["reminders"][0].__setitem__("send_now", True), id="reminder-extra"),
        pytest.param(lambda p: p["suggested_slots"][0].__setitem__("scheduled", True), id="slot-extra"),
        pytest.param(lambda p: p.__setitem__("channel", "社群"), id="root-channel"),
    ],
)
def test_extra_fields_are_rejected(base_payload_factory, mutate):
    payload = base_payload_factory()
    mutate(payload)
    violations = validate(payload)
    assert violations
    assert any(v.code == "additionalProperties" for v in violations)


def test_control_characters_rejected(base_payload_factory):
    payload = base_payload_factory()
    payload["variants"]["short"] = "接龙报名\u0007"
    assert validate(payload)


def test_lint_issues_must_be_list_of_known_codes(base_payload_factory):
    payload = base_payload_factory()
    payload["lint_issues"] = [{"code": "too_long", "message": "接近上限"}]
    assert validate(payload) == []
    payload["lint_issues"] = [{"code": "made_up", "message": "未知代码"}]
    assert validate(payload)
    payload["lint_issues"] = {"code": "too_long", "message": "不是数组"}
    assert validate(payload)


def test_wrong_types_are_rejected(base_payload_factory):
    payload = base_payload_factory()
    payload["variants"] = "短中长三档不该是字符串"
    assert validate(payload)
