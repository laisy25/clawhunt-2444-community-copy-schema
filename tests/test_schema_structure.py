"""Schema 结构本身的自检：档位上限、条数、时间格式、对象封闭、字段说明齐全。"""
import re

import pytest

from community_copy_lib import LENGTH_CAPS, REMINDER_DAYS, TIME_RE, validate

TIME_PATTERN = "^([01][0-9]|2[0-3]):[0-5][0-9]$"


def _walk_objects(node, path="$"):
    """产出所有「声明了 type=object 且有 properties」的子 Schema。"""
    if isinstance(node, dict):
        if node.get("type") == "object" and "properties" in node:
            yield path, node
        for key, value in node.items():
            if key in ("properties",):
                for name, sub in value.items():
                    yield from _walk_objects(sub, f"{path}.{name}")
            elif key in ("items", "additionalProperties", "not", "contains", "if", "then", "allOf", "anyOf", "oneOf", "$defs"):
                if isinstance(value, dict):
                    yield from _walk_objects(value, f"{path}.{key}")
                elif isinstance(value, list):
                    for i, sub in enumerate(value):
                        yield from _walk_objects(sub, f"{path}.{key}[{i}]")
    elif isinstance(node, list):
        for i, sub in enumerate(node):
            yield from _walk_objects(sub, f"{path}[{i}]")


def test_schema_declares_draft_2020_12(schema):
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["$id"].endswith("/ops/community_copy.v1.json")


def test_root_required_and_closed(schema):
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"variants", "reminders", "suggested_slots"}
    assert "lint_issues" in schema["properties"]
    assert "lint_issues" not in schema["required"]


def test_every_object_is_closed(schema):
    """对象均 additionalProperties=false：任何层级的额外字段都必须被拒绝。"""
    found = list(_walk_objects(schema))
    assert len(found) >= 5, f"只找到 {len(found)} 个对象子 Schema，可能遍历写错了"
    for path, node in found:
        assert node.get("additionalProperties") is False, f"{path} 未封闭"


def test_every_property_has_description(schema):
    """字段说明直接写进 Schema：每个属性都要有 description。"""
    for path, node in _walk_objects(schema):
        for name, sub in node["properties"].items():
            assert isinstance(sub.get("description"), str) and sub["description"].strip(), (
                f"{path}.{name} 缺 description"
            )


def test_variants_length_caps(schema):
    variants = schema["properties"]["variants"]
    assert variants["additionalProperties"] is False
    assert set(variants["required"]) == {"short", "medium", "long"}
    for tier, cap in LENGTH_CAPS.items():
        assert variants["properties"][tier]["maxLength"] == cap, tier
    assert LENGTH_CAPS == {"short": 60, "medium": 150, "long": 300}


def test_reminders_bounds_and_item_rules(schema):
    reminders = schema["properties"]["reminders"]
    assert reminders["minItems"] == 3 and reminders["maxItems"] == 4
    assert reminders["uniqueItems"] is True
    item = reminders["items"]
    assert item["additionalProperties"] is False
    assert set(item["required"]) == {"day", "suggested_time", "text"}
    assert item["properties"]["day"]["enum"] == list(REMINDER_DAYS)
    assert item["properties"]["suggested_time"]["pattern"] == TIME_PATTERN
    assert item["properties"]["text"]["maxLength"] == 80


def test_reminders_unique_day_is_encoded_in_schema(schema):
    """AC2 的纯 Schema 表达：四组 not(contains, minContains=2)，即同一 day 至多一次。"""
    all_of = schema["properties"]["reminders"]["allOf"]
    assert len(all_of) == 4
    covered = set()
    for branch in all_of:
        contains = branch["not"]["contains"]
        assert branch["not"]["minContains"] == 2
        day = contains["properties"]["day"]
        assert "const" in day or "enum" in day
        covered.add(day.get("const") or day.get("enum")[0])
    assert covered == set(REMINDER_DAYS)


def test_suggested_slots_bounds_and_item_rules(schema):
    slots = schema["properties"]["suggested_slots"]
    assert slots["minItems"] == 1 and slots["maxItems"] == 4
    item = slots["items"]
    assert item["additionalProperties"] is False
    assert set(item["required"]) == {"channel", "day", "time"}
    assert item["properties"]["channel"]["enum"] == ["社群", "朋友圈"]
    assert item["properties"]["day"]["enum"] == list(REMINDER_DAYS)
    assert item["properties"]["time"]["pattern"] == TIME_PATTERN


def test_lint_issues_optional_and_closed(schema):
    lint = schema["properties"]["lint_issues"]
    assert lint["maxItems"] == 20
    assert lint["items"]["additionalProperties"] is False
    assert set(lint["items"]["required"]) == {"code", "message"}


@pytest.mark.parametrize("value", ["00:00", "09:30", "23:59", "12:00"])
def test_time_pattern_accepts_valid(value):
    assert TIME_RE.match(value)


@pytest.mark.parametrize("value", ["25:00", "24:00", "9:30", "12:60", "0930", "23:5", "", "12:00:00"])
def test_time_pattern_rejects_invalid(value):
    assert not re.match(TIME_PATTERN, value)


def test_no_auto_send_field_and_policy_stated(schema):
    """建议时点只能给人看：Schema 里没有发送字段，且字段说明写明不得自动发送。"""
    names = set(schema["properties"])
    for banned in ("auto_send", "send_at", "scheduled_at", "publish_at", "send_now"):
        assert banned not in names, f"顶层不该出现 {banned}"
    assert schema["x-send-policy"]["auto_send"] is False
    assert schema["x-send-policy"]["landing"] == "review_queue"

    reminder_time = schema["properties"]["reminders"]["items"]["properties"]["suggested_time"]["description"]
    slots = schema["properties"]["suggested_slots"]["description"]
    for text in (reminder_time, slots):
        assert "参考" in text
        assert "不得" in text and "自动发送" in text


def test_no_amount_field(schema):
    """AI 不计算金额：Schema 不承载金额字段。"""
    assert not any("amount" in k or "price" in k or "金额" in k for k in schema["properties"])
    assert "不计算金额" in schema["x-amount-policy"]


def test_root_description_states_review_queue(schema):
    desc = schema["description"]
    assert "复核队列" in desc
    assert "不得直接对外发送" in desc


def test_valid_base_payload_passes(schema, base_payload):
    assert validate(base_payload, schema=schema) == []
