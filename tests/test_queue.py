"""复核队列桩：只入队、不发送；建议时点不驱动任何定时。"""
import json

import pytest

from community_copy_lib import CommunityCopyError, validate
from review_queue_stub import ReviewQueueStub


def deep(payload: dict) -> dict:
    return json.loads(json.dumps(payload, ensure_ascii=False))


def test_valid_payload_enters_review_queue(base_payload):
    q = ReviewQueueStub()
    entry = q.submit(base_payload)
    assert entry.decision == "review_queue"
    assert entry.auto_send is False
    assert entry.source == "ops.community_copy"
    assert len(q.list_entries()) == 1


def test_invalid_payload_is_rejected_and_not_queued(base_payload):
    q = ReviewQueueStub()
    bad = deep(base_payload)
    del bad["variants"]["long"]
    with pytest.raises(CommunityCopyError) as exc:
        q.submit(bad)
    assert "variants.long" in str(exc.value)
    assert q.list_entries() == []


def test_send_is_not_available(base_payload):
    q = ReviewQueueStub()
    entry = q.submit(base_payload)
    with pytest.raises(NotImplementedError):
        q.send(entry)


def test_entry_has_no_send_or_schedule_fields(base_payload):
    q = ReviewQueueStub()
    entry = q.submit(base_payload)
    d = entry.as_dict()
    for banned in ("send_at", "scheduled_at", "auto_send_at", "publish_at"):
        assert banned not in d
    assert d["auto_send"] is False
    assert "手工发布" in d["note"]


def test_suggested_time_is_reference_only(base_payload):
    """把 suggested_time 改成任意合法时刻，都不会产生定时任务或发送动作。"""
    q = ReviewQueueStub()
    entry = q.submit(base_payload)
    assert entry.payload["reminders"][0]["suggested_time"] == "10:00"
    assert not hasattr(q, "schedule")
    assert not hasattr(q, "publish")


def test_entries_have_unique_ids(base_payload):
    q = ReviewQueueStub()
    a = q.submit(base_payload)
    other = deep(base_payload)
    other["variants"]["medium"] = "换一个说法，中档文案。"
    b = q.submit(other)
    assert a.entry_id != b.entry_id
    assert q.get(b.entry_id).entry_id == b.entry_id


def test_resubmit_same_payload_is_idempotent(base_payload):
    """重试 / 重复提交不产生第二条待复核记录（按规范化 payload 的 sha256 去重）。"""
    q = ReviewQueueStub()
    a = q.submit(deep(base_payload))
    b = q.submit(deep(base_payload))
    assert a.entry_id == b.entry_id
    assert len(q.list_entries()) == 1
    assert a.payload_sha256 == b.payload_sha256


def test_different_content_creates_second_entry(base_payload):
    q = ReviewQueueStub()
    a = q.submit(base_payload)
    other = deep(base_payload)
    other["variants"]["short"] = "换个说法的短档文案。"
    b = q.submit(other)
    assert a.entry_id != b.entry_id
    assert len(q.list_entries()) == 2


def test_gateway_failure_degrades_without_losing_the_draft(base_payload):
    """投递失败不丢稿：条目降级为 pending_gateway，仍在队列里等重投。"""
    q = ReviewQueueStub()
    entry = q.submit(base_payload, deliver=True)
    assert entry.state == "pending_gateway"
    assert "POST" in entry.last_error or "发送" in entry.last_error
    assert len(q.pending()) == 1
    # 重投仍然失败，但条目不会被丢掉
    again = q.retry_pending()
    assert [e.state for e in again] == ["pending_gateway"]
    assert len(q.list_entries()) == 1


def test_entry_carries_payload_digest_for_audit(base_payload):
    q = ReviewQueueStub()
    entry = q.submit(base_payload)
    assert len(entry.payload_sha256) == 64
    assert entry.as_dict()["payload_sha256"] == entry.payload_sha256


def test_env_config_read_only_from_environment(monkeypatch):
    monkeypatch.setenv("S5_GW_REVIEW_QUEUE_URL", "https://gw.invalid/queue")
    monkeypatch.setenv("S5_GW_TOKEN", "dummy-token")
    q = ReviewQueueStub()
    assert q.url == "https://gw.invalid/queue"
    assert q.token == "dummy-token"


def test_real_gateway_post_is_not_silently_faked(base_payload):
    q = ReviewQueueStub()
    entry = q.submit(base_payload)
    with pytest.raises(NotImplementedError):
        q._post(entry)


def test_queue_does_not_validate_after_the_fact(base_payload):
    """入队后原文不改写：payload 与校验通过的输入一致。"""
    q = ReviewQueueStub()
    entry = q.submit(base_payload)
    assert validate(entry.payload) == []
    assert entry.payload["variants"]["short"] == base_payload["variants"]["short"]
