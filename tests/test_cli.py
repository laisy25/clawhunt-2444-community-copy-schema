"""CLI 行为：样例矩阵、单文件校验、退出码、机器可读输出。"""
import json
import subprocess
import sys


def run(repo_root, *args):
    return subprocess.run(
        [sys.executable, *args],
        cwd=repo_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_samples_cli_all_consistent(repo_root):
    proc = run(repo_root, "tools/validate_community_copy.py", "--samples", "samples/ops")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    last = proc.stdout.strip().splitlines()[-1]
    assert last == "与预期一致 10/10", last


def test_samples_cli_lists_every_row(repo_root):
    proc = run(repo_root, "tools/validate_community_copy.py", "--samples", "samples/ops")
    out = proc.stdout
    for name in (
        "valid/event_recap_medium.json",
        "valid/resource_match_digest.json",
        "valid/new_member_welcome.json",
        "valid/site_visit_notice.json",
        "valid/monthly_ops_brief.json",
        "invalid/missing_long.json",
        "invalid/reminders_day_duplicate.json",
        "invalid/suggested_time_25_00.json",
        "invalid/short_too_long.json",
        "invalid/auto_send_key.json",
    ):
        assert name in out, f"矩阵里缺 {name}"


def test_file_cli_valid_exits_zero(repo_root):
    proc = run(repo_root, "tools/validate_community_copy.py", "--file", "samples/ops/valid/new_member_welcome.json")
    assert proc.returncode == 0
    assert "通过" in proc.stdout
    assert "复核队列" in proc.stdout


def test_file_cli_invalid_exits_one_with_location(repo_root):
    proc = run(repo_root, "tools/validate_community_copy.py", "--file", "samples/ops/invalid/suggested_time_25_00.json")
    assert proc.returncode == 1
    assert "reminders[1].suggested_time" in proc.stdout
    assert "HH:MM" in proc.stdout


def test_file_cli_json_output(repo_root):
    proc = run(
        repo_root,
        "tools/validate_community_copy.py",
        "--file",
        "samples/ops/invalid/missing_long.json",
        "--json",
    )
    assert proc.returncode == 1
    data = json.loads(proc.stdout)
    assert data["ok"] is False
    assert data["violations"][0]["path"] == "variants.long"
    assert data["violations"][0]["code"] == "required"


def test_file_cli_with_lint_does_not_change_result(repo_root):
    proc = run(
        repo_root,
        "tools/validate_community_copy.py",
        "--file",
        "samples/ops/valid/event_recap_medium.json",
        "--with-lint",
        "--json",
    )
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["ok"] is True
    assert isinstance(data["lint_issues"], list)


def test_samples_cli_json_matches_manifest(repo_root):
    proc = run(repo_root, "tools/validate_community_copy.py", "--samples", "samples/ops", "--json")
    assert proc.returncode == 0
    rows = json.loads(proc.stdout)
    assert len(rows) == 10
    assert all(r["ok"] for r in rows)
    assert sum(1 for r in rows if r["expect"] == "pass") == 5
    assert sum(1 for r in rows if r["expect"] == "fail") == 5


def test_cli_rejects_nonexistent_file(repo_root):
    proc = run(repo_root, "tools/validate_community_copy.py", "--file", "samples/ops/valid/nope.json")
    assert proc.returncode != 0
