# scripts/demo_end_to_end.py
#
# Proves the gRPC protocol works end-to-end in a single process:
# starts the control-plane server, connects a runner client, dispatches
# an ExecuteJobCommand directly through the shared registry, and waits
# for the JobResult to come back.
#
# This is a Milestone 4 validation script, not how the real system will
# be wired — in production the server and runner are separate processes
# (control plane in the cloud, runner in the customer's VPC), and job
# dispatch is triggered by the workflow engine (Milestone 5+), not called
# directly like this.

import threading
import time
import uuid

from concurrent import futures
import grpc

from src.generated import runner_service_pb2 as pb2
from src.generated import runner_service_pb2_grpc as pb2_grpc
from src.control_plane.server import RunnerControlServicer
from src.control_plane.runner_registry import registry
from src.runner.client import RunnerClient
from google.protobuf.timestamp_pb2 import Timestamp


def start_server(port=50051):
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    pb2_grpc.add_RunnerControlServiceServicer_to_server(RunnerControlServicer(), server)
    server.add_insecure_port(f"[::]:{port}")
    server.start()
    return server


def main():
    print("=== Milestone 4 end-to-end demo ===\n")

    server = start_server()
    time.sleep(0.5)

    runner_id = f"runner-{uuid.uuid4().hex[:8]}"
    client = RunnerClient(runner_id=runner_id, tenant_id="11111111-1111-1111-1111-111111111111")
    client_thread = threading.Thread(target=client.run, daemon=True)
    client_thread.start()

    # Wait for the runner to actually register with the server.
    print("Waiting for runner to connect...")
    for _ in range(50):
        if registry.is_connected(runner_id):
            break
        time.sleep(0.1)
    else:
        print("FAILED: runner never connected")
        return

    print(f"Runner {runner_id} is connected. Dispatching a job...\n")

    job_id = f"job_{uuid.uuid4().hex[:12]}"
    ts = Timestamp()
    ts.GetCurrentTime()

    control_message = pb2.ControlMessage(
        job_id=job_id,
        timestamp=ts,
        execute_job=pb2.ExecuteJobCommand(
            job_id=job_id,
            workflow_execution_id="demo-workflow-1",
            action_type=pb2.JobActionType.ACTION_GENERATE_CSR,
            generate_csr=pb2.GenerateCsrPayload(
                common_name="demo.example.com",
                san_domains=["demo.example.com"],
                key_algorithm="RSA-2048",
                vault_target_path="secret/data/demo",
            ),
        ),
    )

    dispatched = registry.dispatch(runner_id, control_message)
    if not dispatched:
        print("FAILED: could not dispatch — runner not found in registry")
        return

    print(f"Dispatched job_id={job_id}. Waiting for JobResult...\n")
    time.sleep(2)

    in_flight = registry.in_flight_job_ids(runner_id)
    if job_id in in_flight:
        print(f"\nRESULT: FAILED — job_id={job_id} was never acknowledged")
    else:
        print(f"\nRESULT: SUCCESS — job_id={job_id} was dispatched and acknowledged")

    client.stop()
    server.stop(grace=1)


if __name__ == "__main__":
    main()
