"""社群朋友圈文案（S5-OPS-021）校验库。

职责边界：
  1. 用 schemas/ops/community_copy.v1.json 做 JSON Schema 2020-12 校验；
  2. 对 Schema 表达不了的语义（reminders.day 互不重复的可读定位）再做一遍代码检查，
     并给出中文定位与建议；
  3. 生成 lint_issues 建议（不影响校验结论，也不会被发送）。

不负责：发送、定时、金额计算。校验通过只代表「可以进复核队列」。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable, NamedTuple

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "ops" / "community_copy.v1.json"
REGISTRY_PATH = ROOT / "schemas" / "registry.json"
SAMPLES_DIR = ROOT / "samples" / "ops"

SCHEMA_ID = "https://schemas.member-space.invalid/ops/community_copy.v1.json"
SCHEMA_VERSION = "1.0.0"

LENGTH_CAPS = {"short": 60, "medium": 150, "long": 300}
REMINDER_DAYS = ("T-3", "T-1", "T-0", "T+1")
CHANNELS = ("社群", "朋友圈")
TIME_RE = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")

# 只是静态提示，不参与校验结论
AMOUNT_RE = re.compile(r"(\d+\s*元|[¥￥]\s*\d|\d+(\.\d+)?\s*万元|折|返现|优惠价)")
FORBIDDEN_WORDS = ("保证", "稳赚", "唯一指定", "内部价", "绝对")


class CommunityCopyError(ValueError):
    """校验失败：带逐条违规明细。"""

    def __init__(self, violations: Iterable["Violation"]):
        self.violations = list(violations)
        lines = [f"{v.path}: {v.message}" for v in self.violations]
        super().__init__("文案校验未通过：\n" + "\n".join(lines))


class Violation(NamedTuple):
    path: str
    code: str
    message: str

    def __str__(self) -> str:  # 便于日志
        return f"[{self.code}] {self.path}: {self.message}"


def load_json(path: Path | str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_schema(path: Path | str | None = None) -> dict:
    return load_json(path or SCHEMA_PATH)


def load_registry(path: Path | str | None = None) -> dict:
    return load_json(path or REGISTRY_PATH)


def make_validator(schema: dict | None = None) -> Draft202012Validator:
    schema = schema if schema is not None else load_schema()
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _ptr(path_parts: Iterable[Any]) -> str:
    parts = list(path_parts)
    out = ""
    for p in parts:
        if isinstance(p, int):
            out += f"[{p}]"
        else:
            out += ("." if out else "") + str(p)
    return out or "$"


_ERROR_TEXT = {
    "required": "缺少必填字段：{extra}",
    "additionalProperties": "不允许的字段：{extra}",
    "maxLength": "超出字数上限（{limit}）：当前 {actual} 字",
    "minLength": "内容为空，至少要 1 个字",
    "pattern": "格式不合法，需匹配 {pattern}",
    "enum": "取值不在允许集合内：{extra}",
    "type": "类型错误：应为 {extra}",
    "minItems": "条数不足，至少 {limit} 条",
    "maxItems": "条数超限，最多 {limit} 条",
    "uniqueItems": "存在完全重复的条目，需去重",
    "extra": "不符合 Schema",
}


def _humanize(err, payload: Any) -> Violation:
    path = _ptr(err.absolute_path)
    code = "schema"
    if err.validator == "required":
        miss = re.findall(r"'([^']+)' is a required property", err.message)
        name = miss[0] if miss else (err.validator_value or ["?"])[0]
        msg = _ERROR_TEXT["required"].format(extra=name)
        code = "required"
        path = f"{path}.{name}" if path != "$" else name
    elif err.validator == "additionalProperties":
        extra = getattr(err, "message", "")
        names = re.findall(r"'([^']+)'", extra)
        msg = _ERROR_TEXT["additionalProperties"].format(extra="、".join(names) or extra)
        code = "additionalProperties"
        if names:
            path = f"{path}.{names[0]}" if path != "$" else names[0]
    elif err.validator == "maxLength":
        node = err.instance if isinstance(err.instance, str) else ""
        msg = _ERROR_TEXT["maxLength"].format(limit=err.validator_value, actual=len(node))
        code = "maxLength"
    elif err.validator == "pattern":
        msg = (
            "格式不合法：需为 24 小时制 HH:MM（00:00–23:59，两位补零）"
            if "0-9" in str(err.validator_value)
            else f"格式不合法：需匹配 {err.validator_value}"
        )
        code = "pattern"
    elif err.validator == "enum":
        msg = _ERROR_TEXT["enum"].format(extra=err.validator_value)
        code = "enum"
    elif err.validator == "minItems":
        msg = _ERROR_TEXT["minItems"].format(limit=err.validator_value)
        code = "minItems"
    elif err.validator == "maxItems":
        msg = _ERROR_TEXT["maxItems"].format(limit=err.validator_value)
        code = "maxItems"
    elif err.validator == "uniqueItems":
        msg = _ERROR_TEXT["uniqueItems"]
        code = "uniqueItems"
    elif err.validator == "minLength":
        msg = _ERROR_TEXT["minLength"]
        code = "minLength"
    elif err.validator == "type":
        msg = _ERROR_TEXT["type"].format(extra=err.validator_value)
        code = "type"
    else:
        msg = err.message
        # 「not/contains」组合是本 Schema 用来表达 day 唯一的手段，给出人话
        if err.validator == "not" and path.startswith("reminders"):
            msg = "reminders 中同一 day 出现了多次；每个时点只能提醒一次"
            code = "reminder_day_duplicate"
            path = "reminders"
    return Violation(path=path, code=code, message=msg)


def schema_errors(payload: Any, schema: dict | None = None) -> list[Violation]:
    """只跑 JSON Schema，不做任何额外检查。"""
    validator = make_validator(schema)
    errors = sorted(validator.iter_errors(payload), key=lambda e: list(e.absolute_path))
    return [_humanize(e, payload) for e in errors]


def duplicate_reminder_days(payload: Any) -> list[Violation]:
    """Schema 之外的独立实现：定位重复 day 的具体下标。

    Schema 用 uniqueItems（抓完全重复）+ 每个 day 的 contains/minContains 反查（抓
    同 day 不同文本）来表达「day 互不重复」；这里再用代码做一遍，便于给出下标级提示。
    """
    if not isinstance(payload, dict):
        return []
    reminders = payload.get("reminders")
    if not isinstance(reminders, list):
        return []
    seen: dict[str, int] = {}
    out: list[Violation] = []
    for idx, item in enumerate(reminders):
        if not isinstance(item, dict):
            continue
        day = item.get("day")
        if not isinstance(day, str):
            continue
        if day in seen:
            out.append(
                Violation(
                    path=f"reminders[{idx}].day",
                    code="reminder_day_duplicate",
                    message=f"day={day} 与 reminders[{seen[day]}] 重复；每个时点只能提醒一次",
                )
            )
        else:
            seen[day] = idx
    return out


def tier_order_issue(payload: Any) -> Violation | None:
    """长度档位应当 short ≤ medium ≤ long（不是硬失败，只提示员工确认）。"""
    if not isinstance(payload, dict):
        return None
    v = payload.get("variants")
    if not isinstance(v, dict):
        return None
    try:
        s, m, l = len(v["short"]), len(v["medium"]), len(v["long"])
    except (KeyError, TypeError):
        return None
    if s <= m <= l:
        return None
    return Violation(
        path="variants",
        code="tier_order",
        message=f"档位字数未递增（short {s} / medium {m} / long {l}）；三档应是同一意思的加长版",
    )


def validate(payload: Any, *, schema: dict | None = None, extra_checks: bool = True) -> list[Violation]:
    """完整校验：Schema + 代码层语义检查。空列表表示通过。"""
    violations = schema_errors(payload, schema)
    if extra_checks:
        violations.extend(duplicate_reminder_days(payload))
    # 去重：Schema 的 not 分支与代码检查会对「day 重复」各报一次，
    # 保留定位更细的那条（reminders[i].day）。
    uniq: list[Violation] = []
    seen: dict[tuple[str, str], int] = {}
    for v in violations:
        key = (v.path, v.code)
        if key in seen:
            continue
        if v.code == "reminder_day_duplicate":
            key = ("reminders", v.code)
            if key in seen:
                idx = seen[key]
                if len(v.path) > len(uniq[idx].path):
                    uniq[idx] = v
                continue
            seen[key] = len(uniq)
        else:
            seen[key] = len(uniq)
        uniq.append(v)
    return uniq


def validate_or_raise(payload: Any, *, schema: dict | None = None) -> None:
    violations = validate(payload, schema=schema)
    if violations:
        raise CommunityCopyError(violations)


def lint(payload: Any) -> list[dict]:
    """生成 lint_issues 建议：不改变校验结论、不会被发送。"""
    issues: list[dict] = []
    if not isinstance(payload, dict):
        return issues
    variants = payload.get("variants")
    if isinstance(variants, dict):
        for tier in ("short", "medium", "long"):
            text = variants.get(tier)
            if not isinstance(text, str):
                continue
            cap = LENGTH_CAPS[tier]
            if len(text) > cap * 0.9:
                issues.append(
                    {
                        "code": "too_long",
                        "field": f"variants.{tier}",
                        "message": f"{tier} 已用 {len(text)}/{cap} 字，接近上限，建议再压一压",
                    }
                )
            m = AMOUNT_RE.search(text)
            if m:
                issues.append(
                    {
                        "code": "amount_like",
                        "field": f"variants.{tier}",
                        "message": f"出现疑似金额或价格表述「{m.group(0)}」；金额不由 AI 计算，请人工核对或删除",
                    }
                )
            for w in FORBIDDEN_WORDS:
                if w in text:
                    issues.append(
                        {
                            "code": "forbidden_word",
                            "field": f"variants.{tier}",
                            "message": f"出现不宜对外的绝对化措辞「{w}」",
                        }
                    )
    order = tier_order_issue(payload)
    if order:
        issues.append({"code": "tier_order", "field": order.path, "message": order.message})
    return issues


def with_lint(payload: dict) -> dict:
    """返回填好 lint_issues 的副本（不修改入参）。"""
    out = json.loads(json.dumps(payload, ensure_ascii=False))
    issues = lint(out)
    if issues:
        out["lint_issues"] = issues
    return out


def sample_matrix(samples_dir: Path | str | None = None, schema: dict | None = None) -> list[dict]:
    """跑 samples/ops/manifest.json：逐份校验并与期望比对。"""
    samples_dir = Path(samples_dir or SAMPLES_DIR)
    manifest = load_json(samples_dir / "manifest.json")
    schema = schema if schema is not None else load_schema()
    rows = []
    for item in manifest["samples"]:
        payload = load_json(samples_dir / item["file"])
        violations = validate(payload, schema=schema)
        passed = not violations
        expected = item["expect"] == "pass"
        rows.append(
            {
                "file": item["file"],
                "expect": item["expect"],
                "actual": "pass" if passed else "fail",
                "ok": passed == expected,
                "codes": [v.code for v in violations],
                "detail": item.get("reason", ""),
            }
        )
    return rows


def load_samples(samples_dir: Path | str | None = None) -> list[tuple[str, dict]]:
    samples_dir = Path(samples_dir or SAMPLES_DIR)
    out = []
    for sub in ("valid", "invalid"):
        for p in sorted((samples_dir / sub).glob("*.json")):
            out.append((f"{sub}/{p.name}", load_json(p)))
    return out


def schema_sha256(path: Path | str | None = None) -> str:
    data = Path(path or SCHEMA_PATH).read_bytes()
    return hashlib.sha256(data).hexdigest()


def load_schema_verified(
    path: Path | str | None = None, registry_path: Path | str | None = None
) -> dict:
    """加载 Schema 前先对注册表校验 sha256：多实例部署时防止各实例加载到不同版本。

    登记缺失或哈希不一致 → RegistryMismatchError，宁可拒绝加载也不跑错版本。
    """
    path = Path(path or SCHEMA_PATH)
    registry_path = Path(registry_path or REGISTRY_PATH)
    schema = load_json(path)
    actual = schema_sha256(path)
    registry = load_json(registry_path)
    entry = next(
        (e for e in registry.get("schemas", []) if e.get("schema_id") == schema.get("$id")),
        None,
    )
    if entry is None:
        raise RegistryMismatchError(f"Schema 未登记：{schema.get('$id')}")
    if entry.get("sha256") != actual:
        raise RegistryMismatchError(
            f"Schema 哈希与登记不一致（登记 {entry.get('sha256')} / 实际 {actual}）；"
            "改完 Schema 需执行 python tools/check_registry.py --update"
        )
    if entry.get("auto_send") is not False:
        raise RegistryMismatchError("登记 auto_send 必须为 false")
    return schema


class RegistryMismatchError(RuntimeError):
    """注册表与 Schema 文件不一致。"""
