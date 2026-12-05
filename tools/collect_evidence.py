"""跑全部测试；evidence/tests.txt 由 tools/collect_evidence.py 生成。"""
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    py = sys.executable
    print(f"python: {py}")
    print(f"repo:   {root}")

    steps = [
        ("样例矩阵（10 份虚构样例）", [py, "tools/validate_community_copy.py", "--samples", "samples/ops"]),
        ("注册表校验", [py, "tools/check_registry.py"]),
        ("单元测试", [py, "-m", "pytest"]),
    ]
    out_lines: list[str] = []
    ok = True
    for title, cmd in steps:
        print(f"\n=== {title} ===", flush=True)
        proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8")
        body = (proc.stdout or "") + (proc.stderr or "")
        print(body.strip())
        out_lines.append(f"$ {' '.join(cmd)}\n{body.strip()}\n")
        if proc.returncode != 0:
            ok = False

    evidence = root / "evidence" / "tests.txt"
    evidence.parent.mkdir(exist_ok=True)
    header = "S5-OPS-021 社群朋友圈文案 Schema · 测试与校验证据\n"
    evidence.write_text(header + "\n".join(out_lines), encoding="utf-8", newline="\n")
    print(f"\n已写入 {evidence}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
