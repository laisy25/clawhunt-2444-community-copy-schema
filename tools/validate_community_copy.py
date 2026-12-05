"""社群朋友圈文案校验 CLI。

用法：
  python tools/validate_community_copy.py --samples samples/ops
  python tools/validate_community_copy.py --file samples/ops/invalid/missing_long.json
  python tools/validate_community_copy.py --file 某份.json --with-lint
退出码：0 通过（样例模式：与期望一致）；1 不通过。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from community_copy_lib import (  # noqa: E402
    ROOT,
    lint,
    load_json,
    load_schema,
    sample_matrix,
    validate,
)


def _rel(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def run_samples(samples_dir: Path, as_json: bool) -> int:
    rows = sample_matrix(samples_dir)
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        print(f"样例矩阵：{_rel(samples_dir)}（Schema {_rel(ROOT / 'schemas/ops/community_copy.v1.json')}）")
        print(f"{'样例':<46}{'期望':<8}{'实际':<8}结论  违规")
        for r in rows:
            mark = "一致" if r["ok"] else "不一致"
            codes = ",".join(dict.fromkeys(r["codes"])) or "-"
            print(f"{r['file']:<46}{r['expect']:<8}{r['actual']:<8}{mark}  {codes}")
    ok = sum(1 for r in rows if r["ok"])
    if not as_json:
        print(f"与预期一致 {ok}/{len(rows)}")
    return 0 if ok == len(rows) else 1


def run_file(path: Path, as_json: bool, with_lint: bool) -> int:
    schema = load_schema()
    payload = load_json(path)
    violations = validate(payload, schema=schema)
    result = {
        "file": _rel(path),
        "ok": not violations,
        "violations": [v._asdict() for v in violations],
    }
    if with_lint:
        result["lint_issues"] = lint(payload)
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if violations:
            print(f"❌ {_rel(path)}：{len(violations)} 项违规")
            for v in violations:
                print(f"   - {v.path} [{v.code}] {v.message}")
        else:
            print(f"✅ {_rel(path)}：通过（可进 AI 复核队列，不得直接对外发送）")
        if with_lint:
            issues = result["lint_issues"]
            print(f"   lint 建议 {len(issues)} 条（不影响校验结论、不会被发送）")
            for i in issues:
                print(f"   · {i['field']} [{i['code']}] {i['message']}")
    return 0 if not violations else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="社群朋友圈文案校验")
    ap.add_argument("--file", help="单份 payload 的 JSON 文件")
    ap.add_argument("--samples", help="样例目录（含 manifest.json）", default=None)
    ap.add_argument("--json", action="store_true", help="机器可读输出")
    ap.add_argument("--with-lint", action="store_true", help="同时输出 lint 建议")
    args = ap.parse_args(argv)

    if args.file:
        return run_file(Path(args.file), args.json, args.with_lint)
    samples = Path(args.samples) if args.samples else ROOT / "samples" / "ops"
    return run_samples(samples, args.json)


if __name__ == "__main__":
    raise SystemExit(main())
