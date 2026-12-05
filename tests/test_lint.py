"""lint 建议：只提示、不改结论、不发送；AI 不计算金额，金额类文本交人工核对。"""
import copy

from community_copy_lib import lint, validate, with_lint


def test_lint_flags_amount_like_text(base_payload):
    payload = copy.deepcopy(base_payload)
    payload["variants"]["medium"] = "报名费 200 元，现场收取。"
    issues = lint(payload)
    assert any(i["code"] == "amount_like" for i in issues)
    # 关键：lint 不改变校验结论
    assert validate(payload) == []


def test_lint_flags_forbidden_word(base_payload):
    payload = copy.deepcopy(base_payload)
    payload["variants"]["short"] = "保证对接到合适资源。"
    assert any(i["code"] == "forbidden_word" for i in lint(payload))


def test_lint_flags_tier_order(base_payload):
    payload = copy.deepcopy(base_payload)
    payload["variants"]["short"] = "字" * 50
    payload["variants"]["medium"] = "字" * 10
    assert any(i["code"] == "tier_order" for i in lint(payload))


def test_lint_clean_payload_has_no_issues(base_payload):
    assert lint(base_payload) == []


def test_with_lint_does_not_mutate_input(base_payload):
    original = copy.deepcopy(base_payload)
    base_payload["variants"]["medium"] = "报名费 200 元。"
    original["variants"]["medium"] = "报名费 200 元。"
    out = with_lint(base_payload)
    assert out["lint_issues"]
    assert "lint_issues" not in base_payload
    assert out["variants"] == original["variants"]


def test_lint_issues_do_not_break_validation(base_payload):
    out = with_lint(base_payload)
    out["variants"]["long"] = "报名费 200 元，现场收取；名额有限。"
    out["lint_issues"] = [{"code": "amount_like", "field": "variants.long", "message": "人工核对"}]
    assert validate(out) == []


def test_lint_field_paths_are_prefixed(base_payload):
    payload = copy.deepcopy(base_payload)
    payload["variants"]["long"] = "名额有限，返现活动进行中。"
    for issue in lint(payload):
        assert issue["field"].startswith("variants") or issue["field"] == "variants"
        assert issue["code"] in {"too_long", "too_short", "tier_order", "amount_like", "forbidden_word", "tone"}
        assert issue["message"]
