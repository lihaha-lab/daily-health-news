"""Background digest runs triggered from the web UI."""

import json
import logging
import threading
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from condenseit.publishers.delivery import publish_digest
from condenseit.services.digest_runner import execute_digest
from condenseit.services.health_review_queue import run_review_queue

logger = logging.getLogger(__name__)


class _ListHandler(logging.Handler):
    """Captures log records emitted during a digest run into a list."""

    def __init__(self) -> None:
        super().__init__()
        self._lines: list[str] = []
        self.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        )

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._lines.append(self.format(record))
        except Exception as exc:
            logger.debug("Log record formatting failed: %s", exc)

    def get_text(self) -> str:
        return "\n".join(self._lines)


@dataclass
class DigestJobSnapshot:
    state: str = "idle"
    message: str = ""
    started_at: str | None = None
    finished_at: str | None = None
    stats: dict[str, Any] | None = None
    post: dict[str, Any] | None = None
    post_display: str = ""
    digest_id: int | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class DigestJobManager:
    """Single-flight background digest runner."""

    def __init__(
        self,
        config_path: str | None = None,
        store: Any | None = None,
        manual_review_only: bool = False,
    ) -> None:
        self._config_path = config_path
        self._store = store
        self._manual_review_only = manual_review_only
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._snapshot = DigestJobSnapshot()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self._snapshot.to_dict()

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._snapshot.state == "running"

    def start(
        self,
        *,
        dry_run: bool = False,
        skip_deploy: bool = False,
    ) -> tuple[bool, str]:
        with self._lock:
            if self._snapshot.state == "running":
                return False, "A digest is already running."
            self._snapshot = DigestJobSnapshot(
                state="running",
                message="Running...",
                started_at=_now_iso(),
            )
            self._thread = threading.Thread(
                target=self._run,
                kwargs={
                    "dry_run": dry_run,
                    "skip_deploy": skip_deploy,
                },
                name="condenseit-digest",
                daemon=True,
            )
            self._thread.start()
        return True, "Digest started."

    def _run(
        self,
        *,
        dry_run: bool,
        skip_deploy: bool,
    ) -> None:
        handler = _ListHandler()
        root_logger = logging.getLogger("condenseit")
        root_logger.addHandler(handler)
        digest_id: int | None = None

        try:
            if dry_run and self._manual_review_only:
                raise ValueError(
                    "Manual review mode does not run a digest, including dry runs"
                )
            if not dry_run and (
                self._manual_review_only
                or (
                    self._store is not None
                    and callable(getattr(self._store, "get_setting", None))
                    and self._store.get_setting("review_mode_enabled", "0") == "1"
                )
            ):
                review = run_review_queue(self._config_path)
                blocked = review.get("status") == "blocked"
                review_message = (
                    f"Review queue: {review['count']}/{review['target']} "
                    f"candidates for {review['date']}; no digest published"
                )
                if blocked:
                    review_message += (
                        "; collection interrupted: search verification required"
                    )
                with self._lock:
                    self._snapshot = DigestJobSnapshot(
                        state="failed" if blocked else "completed",
                        message=review_message,
                        started_at=self._snapshot.started_at,
                        finished_at=_now_iso(),
                        stats=review,
                        error=review.get("blocked_reason") if blocked else None,
                        post={
                            "delivery": {
                                "status": "skipped",
                                "reason": "human review mode",
                            }
                        },
                    )
                return
            result = execute_digest(
                self._config_path,
                dry_run=dry_run,
                skip_deploy=skip_deploy,
            )
            stats = result["stats"]
            articles = stats.get("articles_count", 0)
            slim_stats = {k: v for k, v in stats.items() if k != "digest_items"}
            digest_id = result.get("digest_id")
            post = result.get("post") or {}
            delivery: dict[str, Any] = {"status": "skipped", "reason": "dry run"}
            if not dry_run and self._store is not None:
                has_content = any(
                    stats.get(key, 0) > 0
                    for key in ("articles_count", "videos_count", "changes_count")
                )
                if not has_content:
                    delivery = {
                        "status": "skipped",
                        "reason": "No eligible content; delivery skipped",
                    }
                else:
                    digest = self._store.latest_digest()
                    if digest and digest.get("markdown"):
                        try:
                            digest_stats = json.loads(digest.get("stats_json") or "{}")
                        except json.JSONDecodeError:
                            digest_stats = {}
                        digest_items = (
                            digest_stats.get("digest_items", [])
                            if isinstance(digest_stats, dict)
                            else []
                        )
                        delivery = publish_digest(
                            digest["markdown"],
                            articles=(
                                digest_items if isinstance(digest_items, list) else []
                            ),
                            published_at=digest.get("created_at"),
                        )
                    else:
                        delivery = {
                            "status": "failed",
                            "reason": "digest content not found",
                        }
            post["delivery"] = delivery
            delivery_states = [
                item.get("status")
                for item in delivery.values()
                if isinstance(item, dict)
            ]
            sent_count = delivery_states.count("sent")
            if sent_count:
                delivery_message = f"; delivered to {sent_count} channel(s)"
            elif not any(
                stats.get(key, 0) > 0
                for key in ("articles_count", "videos_count", "changes_count")
            ):
                delivery_message = "; no eligible content, nothing sent"
            elif "failed" in delivery_states:
                delivery_message = "; delivery failed (see channel status)"
            else:
                delivery_message = "; no delivery channel configured"
            with self._lock:
                self._snapshot = DigestJobSnapshot(
                    state="completed",
                    message=(
                        f"Done: {articles} articles in "
                        f"{stats.get('processing_time', '?')}{delivery_message}"
                    ),
                    started_at=self._snapshot.started_at,
                    finished_at=_now_iso(),
                    stats=slim_stats,
                    post=post,
                    digest_id=digest_id,
                )
        except Exception as exc:
            logger.exception("Digest job failed")
            with self._lock:
                self._snapshot = DigestJobSnapshot(
                    state="failed",
                    message="Digest failed.",
                    started_at=self._snapshot.started_at,
                    finished_at=_now_iso(),
                    error=str(exc),
                )
        finally:
            root_logger.removeHandler(handler)
            log_text = handler.get_text()
            if self._store is not None and log_text:
                try:
                    self._store.save_run_log(digest_id, log_text)
                except Exception:
                    logger.warning("Failed to persist run log", exc_info=True)

    def dismiss(self) -> None:
        """Clear completed/failed state back to idle."""
        with self._lock:
            if self._snapshot.state == "running":
                return
            self._snapshot = DigestJobSnapshot()


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
