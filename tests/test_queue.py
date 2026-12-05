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
    b = q.submit(base_payload)
    assert a.entry_id != b.entry_id
    assert q.get(b.entry_id).entry_id == b.entry_id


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
