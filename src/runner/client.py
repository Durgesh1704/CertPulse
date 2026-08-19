# src/runner/client.py
#
# Source: Technical PRD v1.1.0, Section 2 — Hybrid Runner side of the
# gRPC bidirectional stream.
#
# This is a Python prototype standing in for the eventual native Go/Rust
# Hybrid Runner (PRD Section 1.1). It's enough to prove the protocol:
# connects, sends heartbeats, receives ExecuteJobCommand, "executes" it
# (simulated — no real CA/Vault calls yet), and reports a JobResult back.

import queue
import threading
import time
import uuid

import grpc
from google.protobuf.timestamp_pb2 import Timestamp

from src.generated import runner_service_pb2 as pb2
from src.generated import runner_service_pb2_grpc as pb2_grpc


def _now_timestamp() -> Timestamp:
    ts = Timestamp()
    ts.GetCurrentTime()
    return ts


class RunnerClient:
    def __init__(self, runner_id: str, tenant_id: str, address: str = "localhost:50051"):
        self.runner_id = runner_id
        self.tenant_id = tenant_id
        self.address = address
        self._outbound: "queue.Queue" = queue.Queue()
        self._stop = threading.Event()

    def _outbound_generator(self):
        # First message registers this runner with the server.
        yield pb2.RunnerMessage(
            runner_id=self.runner_id,
            tenant_id=self.tenant_id,
            timestamp=_now_timestamp(),
            heartbeat=pb2.HeartbeatRequest(
                runner_id=self.runner_id,
                runner_version="0.1.0-prototype",
                cpu_usage_pct=1.0,
                memory_used_bytes=32 * 1024 * 1024,
                active_jobs_count=0,
            ),
        )
        while not self._stop.is_set():
            try:
                msg = self._outbound.get(timeout=1.0)
                yield msg
            except queue.Empty:
                continue

    def _send_heartbeat_loop(self):
        while not self._stop.is_set():
            time.sleep(5)
            self._outbound.put(
                pb2.RunnerMessage(
                    runner_id=self.runner_id,
                    tenant_id=self.tenant_id,
                    timestamp=_now_timestamp(),
                    heartbeat=pb2.HeartbeatRequest(
                        runner_id=self.runner_id,
                        runner_version="0.1.0-prototype",
                        cpu_usage_pct=1.0,
                        memory_used_bytes=32 * 1024 * 1024,
                        active_jobs_count=0,
                    ),
                )
            )

    def _handle_execute_job(self, job_id: str, command: "pb2.ExecuteJobCommand"):
        """
        Simulated job execution. Real logic (CSR generation, CA calls,
        deployment) lands in a later milestone — this just proves the
        round trip works.
        """
        print(f"[runner] executing job_id={job_id} action={command.action_type}")
        time.sleep(0.5)  # pretend work

        result = pb2.JobResult(
            job_id=job_id,
            workflow_execution_id=command.workflow_execution_id,
            success=True,
        )
        self._outbound.put(
            pb2.RunnerMessage(
                runner_id=self.runner_id,
                tenant_id=self.tenant_id,
                timestamp=_now_timestamp(),
                job_result=result,
            )
        )
        print(f"[runner] job_result sent for job_id={job_id}")

    def run(self):
        channel = grpc.insecure_channel(self.address)
        stub = pb2_grpc.RunnerControlServiceStub(channel)

        heartbeat_thread = threading.Thread(target=self._send_heartbeat_loop, daemon=True)
        heartbeat_thread.start()

        print(f"[runner] {self.runner_id} connecting to {self.address}")
        response_stream = stub.ConnectStream(self._outbound_generator())

        for control_message in response_stream:
            command_kind = control_message.WhichOneof("command")
            if command_kind == "execute_job":
                threading.Thread(
                    target=self._handle_execute_job,
                    args=(control_message.job_id, control_message.execute_job),
                    daemon=True,
                ).start()
            elif command_kind == "reconcile_response":
                print(f"[runner] reconcile_response received")
            else:
                print(f"[runner] received unhandled command kind: {command_kind}")

    def stop(self):
        self._stop.set()


if __name__ == "__main__":
    client = RunnerClient(
        runner_id=f"runner-{uuid.uuid4().hex[:8]}",
        tenant_id="11111111-1111-1111-1111-111111111111",
    )
    client.run()
