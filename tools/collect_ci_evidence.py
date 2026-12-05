"""抓取 GitHub Actions 运行证据 → evidence/ci-run.txt（UTF-8/LF）。

需要本机已 `gh auth login`；不是常规测试的一部分，只在补证据时手工跑：
  python tools/collect_ci_evidence.py 47552167000
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = sys.argv[1:] or ["47551878591", "47552167000"]

out = ["S5-OPS-021 社群朋友圈文案 Schema · GitHub Actions 运行证据", ""]
for run_id in RUNS:
    view = subprocess.run(
        ["gh", "run", "view", run_id, "--json", "conclusion,status,headSha,createdAt,url,workflowName,displayTitle"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    out.append(f"run {run_id}")
    out.append((view.stdout or view.stderr).strip())
    log = subprocess.run(
        ["gh", "run", "view", run_id, "--log"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    for line in (log.stdout or log.stderr or "").splitlines():
        if any(k in line for k in ("样例矩阵", "与预期一致", "注册表校验通过", "passed", "Process completed")):
            out.append(line)
    out.append("")

text = "\n".join(out)
(ROOT / "evidence" / "ci-run.txt").write_text(text, encoding="utf-8", newline="\n")
print(f"已写入 evidence/ci-run.txt（{len(text)} 字符）")
