"""Schema 注册表校验 CLI。

用法：
  python tools/check_registry.py            # 校验，不一致退出 1
  python tools/check_registry.py --update   # 用当前 Schema 文件回填 sha256（改完 Schema 后执行）
  python tools/check_registry.py --json     # 机器可读输出

校验项：
  1. 每条登记都能在磁盘找到文件；
  2. 文件里的 $id 与登记 schema_id 一致；
  3. 文件 sha256 与登记 sha256 一致（改 Schema 不重新登记 → 失败）；
  4. schema_id 与 (name, version) 不重复；
  5. 登记不允许出现 auto_send=true（本平台只入复核队列，不允许自动发送）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from community_copy_lib import ROOT, load_json, schema_sha256  # noqa: E402

REGISTRY = ROOT / "schemas" / "registry.json"


def check(registry_path: Path = REGISTRY) -> list[str]:
    problems: list[str] = []
    registry = load_json(registry_path)
    entries = registry.get("schemas")
    if not isinstance(entries, list) or not entries:
        return ["注册表里没有任何登记项"]

    seen_ids: set[str] = set()
    seen_name_ver: set[tuple[str, str]] = set()

    for i, e in enumerate(entries):
        where = f"schemas[{i}]"
        sid = e.get("schema_id")
        rel = e.get("path")
        if not sid or not rel:
            problems.append(f"{where}: 缺 schema_id 或 path")
            continue
        if sid in seen_ids:
            problems.append(f"{where}: schema_id 重复登记 {sid}")
        seen_ids.add(sid)
        key = (str(e.get("name")), str(e.get("version")))
        if key in seen_name_ver:
            problems.append(f"{where}: (name, version) 重复 {key}")
        seen_name_ver.add(key)

        path = ROOT / rel
        if not path.exists():
            problems.append(f"{where}: 登记的文件不存在 {rel}")
            continue
        schema = load_json(path)
        if schema.get("$id") != sid:
            problems.append(f"{where}: 文件 $id={schema.get('$id')} 与登记 schema_id={sid} 不一致")
        actual = schema_sha256(path)
        if e.get("sha256") != actual:
            problems.append(
                f"{where}: sha256 不一致（登记 {e.get('sha256')} / 实际 {actual}）；"
                f"改完 Schema 请执行 python tools/check_registry.py --update"
            )
        if e.get("auto_send") is not False:
            problems.append(f"{where}: auto_send 必须为 false（本平台只入复核队列）")
        if e.get("status") not in ("draft", "active", "deprecated"):
            problems.append(f"{where}: status 非法 {e.get('status')}")
        for required_key in ("name", "version", "stage", "module", "task", "landing", "owner"):
            if not e.get(required_key):
                problems.append(f"{where}: 缺字段 {required_key}")
    return problems


def update(registry_path: Path = REGISTRY) -> int:
    registry = load_json(registry_path)
    changed = 0
    for e in registry.get("schemas", []):
        path = ROOT / e["path"]
        if not path.exists():
            continue
        actual = schema_sha256(path)
        if e.get("sha256") != actual:
            e["sha256"] = actual
            changed += 1
    data = json.dumps(registry, ensure_ascii=False, indent=2) + "\n"
    registry_path.write_text(data, encoding="utf-8", newline="\n")
    try:
        shown = registry_path.resolve().relative_to(ROOT)
    except ValueError:
        shown = registry_path
    print(f"已回填 {changed} 条登记的 sha256 → {shown}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Schema 注册表校验")
    ap.add_argument("--update", action="store_true", help="回填 sha256")
    ap.add_argument("--json", action="store_true", help="机器可读输出")
    args = ap.parse_args(argv)

    if args.update:
        return update()

    problems = check()
    if args.json:
        print(json.dumps({"ok": not problems, "problems": problems}, ensure_ascii=False, indent=2))
    else:
        if problems:
            print(f"❌ 注册表校验未过（{len(problems)} 项）：")
            for p in problems:
                print("   - " + p)
        else:
            registry = load_json(REGISTRY)
            print(f"✅ 注册表校验通过：{len(registry['schemas'])} 条登记，$id / sha256 / 必填项一致")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
