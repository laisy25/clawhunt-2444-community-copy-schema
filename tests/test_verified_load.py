"""运行期加载：Schema 必须与注册表哈希一致才允许加载（多实例防版本漂移）。"""
import json
import shutil

import pytest

from community_copy_lib import (
    REGISTRY_PATH,
    SCHEMA_PATH,
    RegistryMismatchError,
    load_json,
    load_schema_verified,
)


def test_verified_load_returns_schema(repo_root):
    schema = load_schema_verified()
    assert schema["$id"].endswith("/ops/community_copy.v1.json")


def test_verified_load_rejects_tampered_registry(tmp_path, repo_root):
    registry = load_json(REGISTRY_PATH)
    registry["schemas"][0]["sha256"] = "0" * 64
    p = tmp_path / "registry.json"
    p.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")
    with pytest.raises(RegistryMismatchError) as exc:
        load_schema_verified(REGISTRY_PATH if False else SCHEMA_PATH, p)  # noqa: SIM108
    assert "哈希" in str(exc.value)


def test_verified_load_rejects_unregistered_schema(tmp_path, repo_root):
    registry = load_json(REGISTRY_PATH)
    registry["schemas"][0]["schema_id"] = "https://schemas.member-space.invalid/ops/other.v1.json"
    p = tmp_path / "registry.json"
    p.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")
    with pytest.raises(RegistryMismatchError) as exc:
        load_schema_verified(SCHEMA_PATH, p)
    assert "未登记" in str(exc.value)


def test_verified_load_rejects_auto_send_true(tmp_path):
    registry = load_json(REGISTRY_PATH)
    registry["schemas"][0]["auto_send"] = True
    p = tmp_path / "registry.json"
    p.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")
    with pytest.raises(RegistryMismatchError) as exc:
        load_schema_verified(SCHEMA_PATH, p)
    assert "auto_send" in str(exc.value)


def test_verified_load_detects_edited_schema(tmp_path):
    """改了 Schema 却没重新登记 → 拒绝加载，避免线上悄悄换约束。"""
    copy = tmp_path / "community_copy.v1.json"
    shutil.copyfile(SCHEMA_PATH, copy)
    text = copy.read_text(encoding="utf-8").replace('"maxLength": 60', '"maxLength": 59', 1)
    copy.write_text(text, encoding="utf-8", newline="\n")
    with pytest.raises(RegistryMismatchError):
        load_schema_verified(copy, REGISTRY_PATH)
