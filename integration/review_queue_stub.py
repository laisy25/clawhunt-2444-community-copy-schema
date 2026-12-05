"""S5-GW 复核队列接口桩（真实网关未就绪时使用）。

对接点只有一处：把队列条目 POST 到 `{S5_GW_REVIEW_QUEUE_URL}/community-copy:submit`，
鉴权用 `S5_GW_TOKEN`（只从环境变量读，不落盘）。替换真实网关时只改 `_post`。

本桩的三个约束（也是交付说明里的承诺）：
  1. 只有通过 Schema 校验的 payload 才能入队；不通过抛 CommunityCopyError，不产生条目。
  2. 幂等：同一 payload（规范化后的 sha256）重复提交只落一条，重试不会产生两条待复核记录。
  3. 失败不丢稿：投递网关失败（未实现 / 超时 / IO 错误）时条目降级为 pending_gateway，
     仍留在队列里等重投，不静默丢弃。
  4. 没有任何发送方法：`send()` 一律抛 NotImplementedError；
     入队条目固定 decision=review_queue、auto_send=False，
     suggested_time / suggested_slots 只是给员工看的参考值，不驱动任何定时任务。
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from community_copy_lib import CommunityCopyError, validate  # noqa: E402


def payload_digest(payload: Any) -> str:
    """规范化（键排序、去空白）后取 sha256，用于幂等去重。"""
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class QueueEntry:
    entry_id: str
    decision: str
    auto_send: bool
    payload: dict
    source: str
    created_at: str
    payload_sha256: str = ""
    state: str = "queued"  # queued | pending_gateway
    last_error: str = ""
    note: str = "待员工在复核队列确认后手工发布；系统不据此自动发送"
    violations: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "entry_id": self.entry_id,
            "decision": self.decision,
            "auto_send": self.auto_send,
            "source": self.source,
            "created_at": self.created_at,
            "state": self.state,
            "payload_sha256": self.payload_sha256,
            "note": self.note,
            "payload": self.payload,
        }


class ReviewQueueStub:
    """内存队列：只入队，不发送。"""

    def __init__(self, url: str | None = None, token: str | None = None):
        self.url = url or os.environ.get("S5_GW_REVIEW_QUEUE_URL", "")
        self.token = token or os.environ.get("S5_GW_TOKEN", "")
        self._entries: list[QueueEntry] = []
        self._by_digest: dict[str, QueueEntry] = {}

    # -- 入队 -------------------------------------------------------------
    def submit(self, payload: Any, source: str = "ops.community_copy", deliver: bool = False) -> QueueEntry:
        violations = validate(payload)
        if violations:
            raise CommunityCopyError(violations)
        digest = payload_digest(payload)
        existing = self._by_digest.get(digest)
        if existing is not None:
            # 幂等：同一份内容重复提交 / 重试，返回同一条待复核记录
            return existing
        entry = QueueEntry(
            entry_id=str(uuid.uuid4()),
            decision="review_queue",
            auto_send=False,
            payload=payload,
            source=source,
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            payload_sha256=digest,
        )
        self._entries.append(entry)
        self._by_digest[digest] = entry
        if deliver:
            self._deliver(entry)
        return entry

    # -- 投递（失败降级，不丢稿） ----------------------------------------
    def _deliver(self, entry: QueueEntry) -> QueueEntry:
        try:
            self._post(entry)
            entry.state = "queued"
            entry.last_error = ""
        except (NotImplementedError, TimeoutError, OSError) as exc:
            entry.state = "pending_gateway"
            entry.last_error = str(exc)
        return entry

    def retry_pending(self) -> list[QueueEntry]:
        return [self._deliver(e) for e in self._entries if e.state == "pending_gateway"]

    # -- 读取 -------------------------------------------------------------
    def list_entries(self) -> list[QueueEntry]:
        return list(self._entries)

    def pending(self) -> list[QueueEntry]:
        return [e for e in self._entries if e.state == "pending_gateway"]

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
    sample = json.loads(
        (Path(__file__).resolve().parents[1] / "samples" / "ops" / "valid" / "resource_match_digest.json").read_text(
            encoding="utf-8"
        )
    )
    q = ReviewQueueStub()
    e = q.submit(sample)
    print("decision:", e.decision, "auto_send:", e.auto_send, "state:", e.state)
    same = q.submit(sample)
    print("幂等命中同一条:", same.entry_id == e.entry_id, "队列条数:", len(q.list_entries()))
    try:
        q.send(e)
    except NotImplementedError as exc:
        print("send() 不可用：", exc)
    return 0


if __name__ == "__main__":  # 手工试跑：python integration/review_queue_stub.py
    raise SystemExit(main())
