"""S5-GW 复核队列接口桩（真实网关未就绪时使用）。

对接点只有一处：把队列条目 POST 到 `{S5_GW_REVIEW_QUEUE_URL}/community-copy:submit`，
鉴权用 `S5_GW_TOKEN`（只从环境变量读，不落盘）。替换真实网关时只改 `_post`。

本桩的两个硬约束（也是交付说明里的承诺）：
  1. 只有通过 Schema 校验的 payload 才能入队；不通过抛 CommunityCopyError，不产生条目。
  2. 没有任何发送方法：`send()` 一律抛 NotImplementedError；
     入队条目固定 decision=review_queue、auto_send=False，
     suggested_time / suggested_slots 只是给员工看的参考值，不驱动任何定时任务。
"""
from __future__ import annotations

import os
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from community_copy_lib import CommunityCopyError, validate  # noqa: E402


@dataclass
class QueueEntry:
    entry_id: str
    decision: str
    auto_send: bool
    payload: dict
    source: str
    created_at: str
    note: str = "待员工在复核队列确认后手工发布；系统不据此自动发送"
    violations: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "entry_id": self.entry_id,
            "decision": self.decision,
            "auto_send": self.auto_send,
            "source": self.source,
            "created_at": self.created_at,
            "note": self.note,
            "payload": self.payload,
        }


class ReviewQueueStub:
    """内存队列：只入队，不发送。"""

    def __init__(self, url: str | None = None, token: str | None = None):
        self.url = url or os.environ.get("S5_GW_REVIEW_QUEUE_URL", "")
        self.token = token or os.environ.get("S5_GW_TOKEN", "")
        self._entries: list[QueueEntry] = []

    # -- 入队 -------------------------------------------------------------
    def submit(self, payload: Any, source: str = "ops.community_copy") -> QueueEntry:
        violations = validate(payload)
        if violations:
            raise CommunityCopyError(violations)
        entry = QueueEntry(
            entry_id=str(uuid.uuid4()),
            decision="review_queue",
            auto_send=False,
            payload=payload,
            source=source,
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        self._entries.append(entry)
        return entry

    # -- 读取 -------------------------------------------------------------
    def list_entries(self) -> list[QueueEntry]:
        return list(self._entries)

    def get(self, entry_id: str) -> QueueEntry:
        for e in self._entries:
            if e.entry_id == entry_id:
                return e
        raise KeyError(entry_id)

    # -- 发送：故意不存在 ------------------------------------------------
    def send(self, entry: QueueEntry) -> None:  # pragma: no cover - 只用于证明不可用
        raise NotImplementedError(
            "复核队列桩不提供发送能力：校验通过只进队列，由员工确认后手工发布"
        )

    def _post(self, entry: QueueEntry) -> dict:  # pragma: no cover - 真实网关替换点
        raise NotImplementedError(
            "替换真实网关时实现：POST " + (self.url or "{S5_GW_REVIEW_QUEUE_URL}") + "/community-copy:submit"
        )


def main() -> int:  # pragma: no cover - 手工试跑入口
    import json

    sample = json.loads(
        (Path(__file__).resolve().parents[1] / "samples" / "ops" / "valid" / "resource_match_digest.json").read_text(
            encoding="utf-8"
        )
    )
    q = ReviewQueueStub()
    e = q.submit(sample)
    print("decision:", e.decision, "auto_send:", e.auto_send)
    try:
        q.send(e)
    except NotImplementedError as exc:
        print("send() 不可用：", exc)
    return 0


if __name__ == "__main__":  # 手工试跑：python integration/review_queue_stub.py
    raise SystemExit(main())
