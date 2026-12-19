# -*- coding: utf-8 -*-
"""Thread-safe background job runner with bounded event log and SSE subscriber queues."""

import queue
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

_TERMINAL_STATUSES = frozenset({"completed", "failed", "cancelled"})


@dataclass
class JobRecord:
    job_id: str
    kind: str
    status: str = "queued"
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    meta: Dict[str, Any] = field(default_factory=dict)
    result: Any = None
    error: Optional[str] = None
    events: List[Dict[str, Any]] = field(default_factory=list)
    subscribers: List[queue.Queue] = field(default_factory=list)
    cancel_event: threading.Event = field(default_factory=threading.Event)

    def to_summary(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "kind": self.kind,
            "status": self.status,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "meta": self.meta,
            "result": self.result,
            "error": self.error,
            "event_count": len(self.events),
            "cancelled": self.cancel_event.is_set(),
        }


class JobManager:
    """In-memory job registry supporting real-time Server-Sent Events (SSE)."""

    def __init__(self, max_jobs: int = 80, max_events_per_job: int = 500):
        self._lock = threading.Lock()
        self._jobs: Dict[str, JobRecord] = {}
        self._order: List[str] = []
        self._max_jobs = max(10, int(max_jobs))
        self._max_events = max(50, int(max_events_per_job))

    def create_job(self, kind: str, meta: Optional[Dict[str, Any]] = None) -> str:
        job_id = uuid.uuid4().hex[:12]
        rec = JobRecord(job_id=job_id, kind=kind, meta=dict(meta or {}))
        with self._lock:
            self._jobs[job_id] = rec
            self._order.append(job_id)
            while len(self._order) > self._max_jobs:
                oldest = self._order.pop(0)
                if self._jobs.get(oldest) and self._jobs[oldest].status in _TERMINAL_STATUSES:
                    self._jobs.pop(oldest, None)
                else:
                    self._order.insert(0, oldest)
                    break
        return job_id

    def emit(self, job_id: str, event_type: str, payload: Any) -> None:
        ev = {
            "type": event_type,
            "ts": round(time.time(), 3),
            "data": payload,
        }
        with self._lock:
            rec = self._jobs.get(job_id)
            if rec is None:
                return
            rec.events.append(ev)
            if len(rec.events) > self._max_events:
                rec.events.pop(0)
            subs = list(rec.subscribers)
        for q in subs:
            try:
                q.put_nowait(ev)
            except queue.Full:
                pass

    def start_job(
        self,
        kind: str,
        target_fn: Callable[[Callable[[str, Any], None], threading.Event], Any],
        meta: Optional[Dict[str, Any]] = None,
    ) -> str:
        job_id = self.create_job(kind, meta=meta)

        def _runner() -> None:
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec is None:
                    return
                rec.status = "running"
                rec.started_at = time.time()
                cancel_event = rec.cancel_event
            self.emit(job_id, "status", {"status": "running", "kind": kind})

            def _emit_fn(event_type: str, payload: Any) -> None:
                self.emit(job_id, event_type, payload)

            try:
                result = target_fn(_emit_fn, cancel_event)
                with self._lock:
                    rec = self._jobs.get(job_id)
                    if rec is None:
                        return
                    rec.finished_at = time.time()
                    rec.result = result
                    final_status = "cancelled" if cancel_event.is_set() else "completed"
                    rec.status = final_status
                self.emit(job_id, "done", {"status": final_status, "result": result, "error": None})
            except Exception as exc:
                err_msg = str(exc) or type(exc).__name__
                with self._lock:
                    rec = self._jobs.get(job_id)
                    if rec is None:
                        return
                    rec.finished_at = time.time()
                    final_status = "cancelled" if cancel_event.is_set() else "failed"
                    rec.status = final_status
                    rec.error = err_msg
                self.emit(job_id, "done", {"status": final_status, "result": None, "error": err_msg})

        thread = threading.Thread(target=_runner, name=f"ja-job-{job_id}", daemon=True)
        thread.start()
        return job_id

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            rec = self._jobs.get(job_id)
            return rec.to_summary() if rec is not None else None

    def list_jobs(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self._lock:
            ids = list(reversed(self._order[-max(1, int(limit)):]))
            return [self._jobs[jid].to_summary() for jid in ids if jid in self._jobs]

    def cancel_job(self, job_id: str) -> bool:
        with self._lock:
            rec = self._jobs.get(job_id)
            if rec is None or rec.status in _TERMINAL_STATUSES:
                return False
            rec.cancel_event.set()
        self.emit(job_id, "status", {"status": "cancelling"})
        return True

    def subscribe(self, job_id: str) -> Tuple[Optional[List[Dict[str, Any]]], Optional[queue.Queue], bool]:
        """Return (snapshot_events, subscriber_queue, is_terminal) or (None, None, True) if missing."""
        q: queue.Queue = queue.Queue(maxsize=256)
        with self._lock:
            rec = self._jobs.get(job_id)
            if rec is None:
                return None, None, True
            snapshot = list(rec.events)
            is_done = rec.status in _TERMINAL_STATUSES
            if not is_done:
                rec.subscribers.append(q)
            return snapshot, (None if is_done else q), is_done

    def unsubscribe(self, job_id: str, q: Optional[queue.Queue]) -> None:
        if q is None:
            return
        with self._lock:
            rec = self._jobs.get(job_id)
            if rec is not None and q in rec.subscribers:
                rec.subscribers.remove(q)


def is_terminal_event(ev: Dict[str, Any]) -> bool:
    return ev.get("type") == "done"
