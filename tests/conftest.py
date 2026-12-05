import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for sub in ("tools", "integration"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

from community_copy_lib import load_json, load_schema  # noqa: E402

SAMPLES = ROOT / "samples" / "ops"


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def schema() -> dict:
    return load_schema()


@pytest.fixture(scope="session")
def samples_dir() -> Path:
    return SAMPLES


@pytest.fixture
def base_payload() -> dict:
    """一份最小的合法 payload（每次给副本，测试可以随意改）。"""
    return _base()


def _base() -> dict:
    return copy.deepcopy(
        {
            "variants": {
                "short": "本周六三层办对接会，群里接龙报名。",
                "medium": "本周六上午在空间三层办产业对接会，按行业分组坐，群里接龙报名，名额有限。",
                "long": "本周六上午在空间三层办产业对接会，按行业分组坐，每组留二十分钟集中交流。群里接龙报名，名额有限，报名后如果来不了请提前一天说一声。",
            },
            "reminders": [
                {"day": "T-3", "suggested_time": "10:00", "text": "在社群发报名接龙，写清时间与地点。"},
                {"day": "T-1", "suggested_time": "16:00", "text": "确认到场名单，把分组名单发到群里。"},
                {"day": "T-0", "suggested_time": "08:45", "text": "当天早上发入场提示与签到位置。"},
            ],
            "suggested_slots": [
                {"channel": "社群", "day": "T-1", "time": "20:00"},
                {"channel": "朋友圈", "day": "T-0", "time": "09:10"},
            ],
        }
    )


@pytest.fixture
def base_payload_factory():
    """同一份合法 payload 的工厂：需要多份副本时用。"""
    return _base


@pytest.fixture
def write_json(tmp_path):
    def _write(name: str, payload) -> Path:
        p = tmp_path / name
        p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return p

    return _write
