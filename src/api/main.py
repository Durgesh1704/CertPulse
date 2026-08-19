# src/api/main.py
#
# CertPulse AI / CertFlow Enterprise — Control Plane API
# Run with: uvicorn src.api.main:app --reload

import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.api.v1 import certificates, workflows, ownership
from src.control_plane.server import build_server


@asynccontextmanager
async def lifespan(app: FastAPI):
    grpc_server = build_server(port=50051)
    grpc_server.start()
    print("[main] gRPC RunnerControlService started on port 50051")
    yield
    grpc_server.stop(grace=2)
    print("[main] gRPC RunnerControlService stopped")


app = FastAPI(
    title="CertPulse AI / CertFlow Enterprise — Control Plane API",
    version="0.7.0",
    lifespan=lifespan,
)

app.include_router(certificates.router)
app.include_router(workflows.router)
app.include_router(ownership.router)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}
