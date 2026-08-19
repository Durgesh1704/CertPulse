# src/control_plane/server.py
#
# Source: Technical PRD v1.1.0, Section 2 — Control Plane <-> Data Plane
# Communication Protocol.
#
# Milestone 5 change: incoming JobResults are no longer just printed —
# they're routed through job_result_handler, which advances the workflow
# state machine and persists the new state.

import queue
import threading
import time
from concurrent import futures

import grpc
from google.protobuf.timestamp_pb2 import Timestamp

from src.generated import runner_service_pb2 as pb2
from src.generated import runner_service_pb2_grpc as pb2_grpc
from src.control_plane.runner_registry import registry
from src.control_plane.job_result_handler import handle_job_result
from src.api.deps import SessionLocal


def _now_timestamp() -> Timestamp:
    ts = Timestamp()
    ts.GetCurrentTime()
    return ts


class RunnerControlServicer(pb2_grpc.RunnerControlServiceServicer):
    def ConnectStream(self, request_iterator, context):
        runner_id = None
        tenant_id = None
        out_queue = None

        def reader():
            """Consumes inbound RunnerMessages and reacts to them."""
            nonlocal runner_id, tenant_id, out_queue
            for msg in request_iterator:
                if runner_id is None:
                    runner_id = msg.runner_id
                    tenant_id = msg.tenant_id
                    out_queue = registry.register(runner_id, tenant_id)
                    print(f"[server] runner connected: {runner_id} (tenant={tenant_id})")

                payload_kind = msg.WhichOneof("payload")
                if payload_kind == "heartbeat":
                    hb = msg.heartbeat
                    print(
                        f"[server] heartbeat from {runner_id}: "
                        f"cpu={hb.cpu_usage_pct}% mem={hb.memory_used_bytes}B "
                        f"active_jobs={hb.active_jobs_count}"
                    )
                elif payload_kind == "job_result":
                    result = msg.job_result
                    print(
                        f"[server] job_result for job_id={result.job_id}: "
                        f"success={result.success}"
                    )
                    registry.acknowledge(result.job_id)

                    # Each gRPC call runs in its own worker thread; open a
                    # short-lived DB session here rather than sharing one
                    # across threads.
                    db = SessionLocal()
                    try:
                        handle_job_result(
                            db_session=db,
                            tenant_id=tenant_id,
                            workflow_execution_id=result.workflow_execution_id,
                            success=result.success,
                            error_message=result.error_message,
                        )
                    finally:
                        db.close()

                elif payload_kind == "reconcile_request":
                    in_flight = list(msg.reconcile_request.in_flight_job_ids)
                    print(f"[server] reconcile_request from {runner_id}: in_flight={in_flight}")
                    response = pb2.ControlMessage(
                        job_id="",
                        timestamp=_now_timestamp(),
                        reconcile_response=pb2.StreamReconcileResponse(
                            acknowledge_completed_job_ids=[],
                            retransmit_jobs=[],
                        ),
                    )
                    out_queue.put(response)

        reader_thread = threading.Thread(target=reader, daemon=True)
        reader_thread.start()

        while out_queue is None:
            time.sleep(0.05)
            if not reader_thread.is_alive():
                return

        try:
            while True:
                try:
                    control_message = out_queue.get(timeout=1.0)
                    yield control_message
                except queue.Empty:
                    if not reader_thread.is_alive():
                        break
        finally:
            if runner_id:
                registry.unregister(runner_id)
                print(f"[server] runner disconnected: {runner_id}")

    def Ping(self, request, context):
        print(f"[server] ping from {request.runner_id} v{request.runner_version}")
        return pb2.HeartbeatResponse(
            acknowledged=True,
            server_time=_now_timestamp(),
        )


def build_server(port: int = 50051):
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    pb2_grpc.add_RunnerControlServiceServicer_to_server(RunnerControlServicer(), server)
    server.add_insecure_port(f"[::]:{port}")
    return server


def serve(port: int = 50051):
    server = build_server(port)
    server.start()
    print(f"[server] listening on port {port}")
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
