"""注册表登记：$id / 路径 / sha256 / 必填项 / 不允许 auto_send。"""
import json
import subprocess
import sys

from community_copy_lib import SCHEMA_PATH, load_json, load_schema, schema_sha256

sys.path.insert(0, str(SCHEMA_PATH.parents[2] / "tools"))

import check_registry  # noqa: E402


def test_registry_has_entry_for_schema(repo_root):
    registry = load_json(repo_root / "schemas" / "registry.json")
    ids = [e["schema_id"] for e in registry["schemas"]]
    assert "https://schemas.member-space.invalid/ops/community_copy.v1.json" in ids


def test_registry_entry_matches_schema_file(repo_root, schema):
    registry = load_json(repo_root / "schemas" / "registry.json")
    entry = [e for e in registry["schemas"] if e["path"] == "schemas/ops/community_copy.v1.json"][0]
    assert entry["schema_id"] == schema["$id"]
    assert entry["version"] == "1.0.0"
    assert entry["status"] == "draft"
    assert entry["stage"] == "v"
    assert entry["task"] == "S5-OPS-021"
    assert entry["landing"] == "review_queue"
    assert entry["auto_send"] is False
    assert entry["sha256"] == schema_sha256(repo_root / "schemas/ops/community_copy.v1.json")


def test_registering_is_not_optional(repo_root, schema):
    """未登记的 Schema 网关不加载：注册表就是准入名单，必须有这一条。"""
    registry = load_json(repo_root / "schemas" / "registry.json")
    assert schema["$id"] in {e["schema_id"] for e in registry["schemas"]}


def test_registry_check_passes(repo_root):
    assert check_registry.check() == []


def test_registry_check_cli_exit_zero(repo_root):
    proc = subprocess.run(
        [sys.executable, "tools/check_registry.py"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "注册表校验通过" in proc.stdout


def test_registry_check_detects_sha_drift(repo_root, tmp_path):
    registry = load_json(repo_root / "schemas" / "registry.json")
    tampered = json.loads(json.dumps(registry, ensure_ascii=False))
    tampered["schemas"][0]["sha256"] = "0" * 64
    p = tmp_path / "registry.json"
    p.write_text(json.dumps(tampered, ensure_ascii=False, indent=2), encoding="utf-8")
    problems = check_registry.check(p)
    assert problems and "sha256 不一致" in problems[0]


def test_registry_check_detects_missing_file(repo_root, tmp_path):
    registry = load_json(repo_root / "schemas" / "registry.json")
    tampered = json.loads(json.dumps(registry, ensure_ascii=False))
    tampered["schemas"][0]["path"] = "schemas/ops/not_there.v1.json"
    p = tmp_path / "registry.json"
    p.write_text(json.dumps(tampered, ensure_ascii=False, indent=2), encoding="utf-8")
    problems = check_registry.check(p)
    assert any("不存在" in x for x in problems)


def test_registry_check_detects_auto_send_true(repo_root, tmp_path):
    registry = load_json(repo_root / "schemas" / "registry.json")
    tampered = json.loads(json.dumps(registry, ensure_ascii=False))
    tampered["schemas"][0]["auto_send"] = True
    p = tmp_path / "registry.json"
    p.write_text(json.dumps(tampered, ensure_ascii=False, indent=2), encoding="utf-8")
    problems = check_registry.check(p)
    assert any("auto_send" in x for x in problems)


def test_registry_update_backfills_sha(repo_root, tmp_path):
    registry = load_json(repo_root / "schemas" / "registry.json")
    broken = json.loads(json.dumps(registry, ensure_ascii=False))
    broken["schemas"][0]["sha256"] = "0" * 64
    p = tmp_path / "registry.json"
    p.write_text(json.dumps(broken, ensure_ascii=False, indent=2), encoding="utf-8")
    assert check_registry.check(p)
    check_registry.update(p)
    assert check_registry.check(p) == []


def test_registry_duplicate_id_rejected(repo_root, tmp_path):
    registry = load_json(repo_root / "schemas" / "registry.json")
    dup = json.loads(json.dumps(registry, ensure_ascii=False))
    dup["schemas"] = dup["schemas"] + [json.loads(json.dumps(dup["schemas"][0], ensure_ascii=False))]
    p = tmp_path / "registry.json"
    p.write_text(json.dumps(dup, ensure_ascii=False, indent=2), encoding="utf-8")
    problems = check_registry.check(p)
    assert any("重复登记" in x for x in problems)


def test_registry_points_at_draft_2020_12(repo_root, schema):
    assert load_json(repo_root / "schemas/ops/community_copy.v1.json")["$schema"].endswith("2020-12/schema")
    assert load_schema()["$id"] == schema["$id"]
