# src/control_plane/runner_registry.py
#
# Tracks which runners are currently connected (i.e. have an open
# ConnectStream) and lets other code dispatch ControlMessages to them.
#
# Milestone 5 change: runners now register with their tenant_id, so the
# workflow layer can find "a connected runner belonging to tenant X"
# instead of needing to know a specific runner_id in advance.
#
# This is intentionally in-memory and single-process — it proves the
# integration works. A later milestone will back this with Redis (per
# the PRD's mention of a Redis Event Bus) so dispatch works across
# multiple control-plane server processes.

import queue
import threading
import time
from dataclasses import dataclass, field


@dataclass
class DispatchedJob:
    job_id: str
    runner_id: str
    dispatched_at: float = field(default_factory=time.time)
    acknowledged: bool = False


class RunnerRegistry:
    def __init__(self):
        self._lock = threading.Lock()
        self._queues: dict[str, "queue.Queue"] = {}
        self._tenant_by_runner: dict[str, str] = {}
        self._dispatched_unacknowledged: dict[str, DispatchedJob] = {}

    def register(self, runner_id: str, tenant_id: str) -> "queue.Queue":
        with self._lock:
            q = queue.Queue()
            self._queues[runner_id] = q
            self._tenant_by_runner[runner_id] = tenant_id
            return q

    def unregister(self, runner_id: str) -> None:
        with self._lock:
            self._queues.pop(runner_id, None)
            self._tenant_by_runner.pop(runner_id, None)

    def is_connected(self, runner_id: str) -> bool:
        with self._lock:
            return runner_id in self._queues

    def find_connected_runner_for_tenant(self, tenant_id: str) -> str | None:
        with self._lock:
            for runner_id, t in self._tenant_by_runner.items():
                if t == tenant_id:
                    return runner_id
            return None

    def dispatch(self, runner_id: str, control_message) -> bool:
        """
        Push a ControlMessage onto the runner's outbound queue.
        Returns False if the runner isn't currently connected.
        """
        with self._lock:
            q = self._queues.get(runner_id)
        if q is None:
            return False
        q.put(control_message)
        self._dispatched_unacknowledged[control_message.job_id] = DispatchedJob(
            job_id=control_message.job_id, runner_id=runner_id
        )
        return True

    def acknowledge(self, job_id: str) -> None:
        with self._lock:
            job = self._dispatched_unacknowledged.get(job_id)
            if job:
                job.acknowledged = True

    def in_flight_job_ids(self, runner_id: str) -> list[str]:
        with self._lock:
            return [
                j.job_id
                for j in self._dispatched_unacknowledged.values()
                if j.runner_id == runner_id and not j.acknowledged
            ]


# Module-level singleton — shared by the gRPC server (running in a
# background thread inside the FastAPI process, see src/api/main.py) and
# the REST API layer (src/api/v1/workflows.py).
registry = RunnerRegistry()
