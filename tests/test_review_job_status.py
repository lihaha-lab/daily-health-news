import pytest

from condenseit.web import digest_job


@pytest.mark.parametrize("blocked", [False, True])
def test_review_access_block_is_not_reported_as_completed(monkeypatch, blocked):
    class Store:
        def get_setting(self, _key, _default):
            return "1"

    review = {
        "count": 0,
        "target": 100,
        "date": "2026-10-13",
        "status": "blocked" if blocked else "partial",
        "blocked_reason": "Search service requested verification" if blocked else None,
    }
    monkeypatch.setattr(digest_job, "run_review_queue", lambda _: review)
    job = digest_job.DigestJobManager(store=Store())
    job._run(dry_run=False, skip_deploy=True)
    snapshot = job.snapshot()
    assert snapshot["state"] == ("failed" if blocked else "completed")
    assert snapshot["stats"] == review
    assert snapshot["error"] == review["blocked_reason"]
    assert snapshot["post"]["delivery"]["status"] == "skipped"
    if blocked:
        assert "interrupted" in snapshot["message"]
