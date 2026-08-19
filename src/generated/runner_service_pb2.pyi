import datetime

from google.protobuf import timestamp_pb2 as _timestamp_pb2
from google.protobuf.internal import containers as _containers
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class JobActionType(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ACTION_UNSPECIFIED: _ClassVar[JobActionType]
    ACTION_GENERATE_CSR: _ClassVar[JobActionType]
    ACTION_ISSUE_CERT: _ClassVar[JobActionType]
    ACTION_DEPLOY_CERT: _ClassVar[JobActionType]
ACTION_UNSPECIFIED: JobActionType
ACTION_GENERATE_CSR: JobActionType
ACTION_ISSUE_CERT: JobActionType
ACTION_DEPLOY_CERT: JobActionType

class RunnerMessage(_message.Message):
    __slots__ = ("runner_id", "tenant_id", "timestamp", "heartbeat", "job_result", "discovery_data", "audit_batch", "reconcile_request")
    RUNNER_ID_FIELD_NUMBER: _ClassVar[int]
    TENANT_ID_FIELD_NUMBER: _ClassVar[int]
    TIMESTAMP_FIELD_NUMBER: _ClassVar[int]
    HEARTBEAT_FIELD_NUMBER: _ClassVar[int]
    JOB_RESULT_FIELD_NUMBER: _ClassVar[int]
    DISCOVERY_DATA_FIELD_NUMBER: _ClassVar[int]
    AUDIT_BATCH_FIELD_NUMBER: _ClassVar[int]
    RECONCILE_REQUEST_FIELD_NUMBER: _ClassVar[int]
    runner_id: str
    tenant_id: str
    timestamp: _timestamp_pb2.Timestamp
    heartbeat: HeartbeatRequest
    job_result: JobResult
    discovery_data: DiscoveryPayload
    audit_batch: AuditLogBatch
    reconcile_request: StreamReconcileRequest
    def __init__(self, runner_id: _Optional[str] = ..., tenant_id: _Optional[str] = ..., timestamp: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ..., heartbeat: _Optional[_Union[HeartbeatRequest, _Mapping]] = ..., job_result: _Optional[_Union[JobResult, _Mapping]] = ..., discovery_data: _Optional[_Union[DiscoveryPayload, _Mapping]] = ..., audit_batch: _Optional[_Union[AuditLogBatch, _Mapping]] = ..., reconcile_request: _Optional[_Union[StreamReconcileRequest, _Mapping]] = ...) -> None: ...

class ControlMessage(_message.Message):
    __slots__ = ("job_id", "timestamp", "execute_job", "cancel_job", "config_scanner", "reconcile_response")
    JOB_ID_FIELD_NUMBER: _ClassVar[int]
    TIMESTAMP_FIELD_NUMBER: _ClassVar[int]
    EXECUTE_JOB_FIELD_NUMBER: _ClassVar[int]
    CANCEL_JOB_FIELD_NUMBER: _ClassVar[int]
    CONFIG_SCANNER_FIELD_NUMBER: _ClassVar[int]
    RECONCILE_RESPONSE_FIELD_NUMBER: _ClassVar[int]
    job_id: str
    timestamp: _timestamp_pb2.Timestamp
    execute_job: ExecuteJobCommand
    cancel_job: CancelJobCommand
    config_scanner: ConfigureScannerCommand
    reconcile_response: StreamReconcileResponse
    def __init__(self, job_id: _Optional[str] = ..., timestamp: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ..., execute_job: _Optional[_Union[ExecuteJobCommand, _Mapping]] = ..., cancel_job: _Optional[_Union[CancelJobCommand, _Mapping]] = ..., config_scanner: _Optional[_Union[ConfigureScannerCommand, _Mapping]] = ..., reconcile_response: _Optional[_Union[StreamReconcileResponse, _Mapping]] = ...) -> None: ...

class ExecuteJobCommand(_message.Message):
    __slots__ = ("job_id", "workflow_execution_id", "action_type", "generate_csr", "issue_cert", "deploy_cert")
    JOB_ID_FIELD_NUMBER: _ClassVar[int]
    WORKFLOW_EXECUTION_ID_FIELD_NUMBER: _ClassVar[int]
    ACTION_TYPE_FIELD_NUMBER: _ClassVar[int]
    GENERATE_CSR_FIELD_NUMBER: _ClassVar[int]
    ISSUE_CERT_FIELD_NUMBER: _ClassVar[int]
    DEPLOY_CERT_FIELD_NUMBER: _ClassVar[int]
    job_id: str
    workflow_execution_id: str
    action_type: JobActionType
    generate_csr: GenerateCsrPayload
    issue_cert: IssueCertPayload
    deploy_cert: DeployCertPayload
    def __init__(self, job_id: _Optional[str] = ..., workflow_execution_id: _Optional[str] = ..., action_type: _Optional[_Union[JobActionType, str]] = ..., generate_csr: _Optional[_Union[GenerateCsrPayload, _Mapping]] = ..., issue_cert: _Optional[_Union[IssueCertPayload, _Mapping]] = ..., deploy_cert: _Optional[_Union[DeployCertPayload, _Mapping]] = ...) -> None: ...

class GenerateCsrPayload(_message.Message):
    __slots__ = ("common_name", "san_domains", "key_algorithm", "vault_target_path")
    COMMON_NAME_FIELD_NUMBER: _ClassVar[int]
    SAN_DOMAINS_FIELD_NUMBER: _ClassVar[int]
    KEY_ALGORITHM_FIELD_NUMBER: _ClassVar[int]
    VAULT_TARGET_PATH_FIELD_NUMBER: _ClassVar[int]
    common_name: str
    san_domains: _containers.RepeatedScalarFieldContainer[str]
    key_algorithm: str
    vault_target_path: str
    def __init__(self, common_name: _Optional[str] = ..., san_domains: _Optional[_Iterable[str]] = ..., key_algorithm: _Optional[str] = ..., vault_target_path: _Optional[str] = ...) -> None: ...

class IssueCertPayload(_message.Message):
    __slots__ = ("csr_pem", "ca_provider", "ca_endpoint_url", "ca_credentials_vault_path")
    CSR_PEM_FIELD_NUMBER: _ClassVar[int]
    CA_PROVIDER_FIELD_NUMBER: _ClassVar[int]
    CA_ENDPOINT_URL_FIELD_NUMBER: _ClassVar[int]
    CA_CREDENTIALS_VAULT_PATH_FIELD_NUMBER: _ClassVar[int]
    csr_pem: str
    ca_provider: str
    ca_endpoint_url: str
    ca_credentials_vault_path: str
    def __init__(self, csr_pem: _Optional[str] = ..., ca_provider: _Optional[str] = ..., ca_endpoint_url: _Optional[str] = ..., ca_credentials_vault_path: _Optional[str] = ...) -> None: ...

class DeployCertPayload(_message.Message):
    __slots__ = ("cert_pem", "issuer_chain_pem", "target_host", "target_port", "deployment_mechanism", "reload_command")
    CERT_PEM_FIELD_NUMBER: _ClassVar[int]
    ISSUER_CHAIN_PEM_FIELD_NUMBER: _ClassVar[int]
    TARGET_HOST_FIELD_NUMBER: _ClassVar[int]
    TARGET_PORT_FIELD_NUMBER: _ClassVar[int]
    DEPLOYMENT_MECHANISM_FIELD_NUMBER: _ClassVar[int]
    RELOAD_COMMAND_FIELD_NUMBER: _ClassVar[int]
    cert_pem: str
    issuer_chain_pem: str
    target_host: str
    target_port: int
    deployment_mechanism: str
    reload_command: str
    def __init__(self, cert_pem: _Optional[str] = ..., issuer_chain_pem: _Optional[str] = ..., target_host: _Optional[str] = ..., target_port: _Optional[int] = ..., deployment_mechanism: _Optional[str] = ..., reload_command: _Optional[str] = ...) -> None: ...

class JobResult(_message.Message):
    __slots__ = ("job_id", "workflow_execution_id", "success", "error_code", "error_message", "generate_csr_result", "issue_cert_result", "deploy_cert_result")
    JOB_ID_FIELD_NUMBER: _ClassVar[int]
    WORKFLOW_EXECUTION_ID_FIELD_NUMBER: _ClassVar[int]
    SUCCESS_FIELD_NUMBER: _ClassVar[int]
    ERROR_CODE_FIELD_NUMBER: _ClassVar[int]
    ERROR_MESSAGE_FIELD_NUMBER: _ClassVar[int]
    GENERATE_CSR_RESULT_FIELD_NUMBER: _ClassVar[int]
    ISSUE_CERT_RESULT_FIELD_NUMBER: _ClassVar[int]
    DEPLOY_CERT_RESULT_FIELD_NUMBER: _ClassVar[int]
    job_id: str
    workflow_execution_id: str
    success: bool
    error_code: str
    error_message: str
    generate_csr_result: GenerateCsrResult
    issue_cert_result: IssueCertResult
    deploy_cert_result: DeployCertResult
    def __init__(self, job_id: _Optional[str] = ..., workflow_execution_id: _Optional[str] = ..., success: _Optional[bool] = ..., error_code: _Optional[str] = ..., error_message: _Optional[str] = ..., generate_csr_result: _Optional[_Union[GenerateCsrResult, _Mapping]] = ..., issue_cert_result: _Optional[_Union[IssueCertResult, _Mapping]] = ..., deploy_cert_result: _Optional[_Union[DeployCertResult, _Mapping]] = ...) -> None: ...

class GenerateCsrResult(_message.Message):
    __slots__ = ("csr_pem", "vault_secret_version")
    CSR_PEM_FIELD_NUMBER: _ClassVar[int]
    VAULT_SECRET_VERSION_FIELD_NUMBER: _ClassVar[int]
    csr_pem: str
    vault_secret_version: str
    def __init__(self, csr_pem: _Optional[str] = ..., vault_secret_version: _Optional[str] = ...) -> None: ...

class IssueCertResult(_message.Message):
    __slots__ = ("cert_pem", "issuer_chain_pem", "fingerprint_sha256", "valid_until")
    CERT_PEM_FIELD_NUMBER: _ClassVar[int]
    ISSUER_CHAIN_PEM_FIELD_NUMBER: _ClassVar[int]
    FINGERPRINT_SHA256_FIELD_NUMBER: _ClassVar[int]
    VALID_UNTIL_FIELD_NUMBER: _ClassVar[int]
    cert_pem: str
    issuer_chain_pem: str
    fingerprint_sha256: str
    valid_until: _timestamp_pb2.Timestamp
    def __init__(self, cert_pem: _Optional[str] = ..., issuer_chain_pem: _Optional[str] = ..., fingerprint_sha256: _Optional[str] = ..., valid_until: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...

class DeployCertResult(_message.Message):
    __slots__ = ("target_host", "reload_successful", "tls_handshake_status_code", "deployment_duration_ms")
    TARGET_HOST_FIELD_NUMBER: _ClassVar[int]
    RELOAD_SUCCESSFUL_FIELD_NUMBER: _ClassVar[int]
    TLS_HANDSHAKE_STATUS_CODE_FIELD_NUMBER: _ClassVar[int]
    DEPLOYMENT_DURATION_MS_FIELD_NUMBER: _ClassVar[int]
    target_host: str
    reload_successful: bool
    tls_handshake_status_code: int
    deployment_duration_ms: int
    def __init__(self, target_host: _Optional[str] = ..., reload_successful: _Optional[bool] = ..., tls_handshake_status_code: _Optional[int] = ..., deployment_duration_ms: _Optional[int] = ...) -> None: ...

class CancelJobCommand(_message.Message):
    __slots__ = ("job_id", "reason")
    JOB_ID_FIELD_NUMBER: _ClassVar[int]
    REASON_FIELD_NUMBER: _ClassVar[int]
    job_id: str
    reason: str
    def __init__(self, job_id: _Optional[str] = ..., reason: _Optional[str] = ...) -> None: ...

class ConfigureScannerCommand(_message.Message):
    __slots__ = ("scanner_config_json",)
    SCANNER_CONFIG_JSON_FIELD_NUMBER: _ClassVar[int]
    scanner_config_json: str
    def __init__(self, scanner_config_json: _Optional[str] = ...) -> None: ...

class DiscoveryPayload(_message.Message):
    __slots__ = ("common_name", "san_domains", "raw_pem", "discovery_source")
    COMMON_NAME_FIELD_NUMBER: _ClassVar[int]
    SAN_DOMAINS_FIELD_NUMBER: _ClassVar[int]
    RAW_PEM_FIELD_NUMBER: _ClassVar[int]
    DISCOVERY_SOURCE_FIELD_NUMBER: _ClassVar[int]
    common_name: str
    san_domains: _containers.RepeatedScalarFieldContainer[str]
    raw_pem: str
    discovery_source: str
    def __init__(self, common_name: _Optional[str] = ..., san_domains: _Optional[_Iterable[str]] = ..., raw_pem: _Optional[str] = ..., discovery_source: _Optional[str] = ...) -> None: ...

class AuditLogBatch(_message.Message):
    __slots__ = ("log_entries_json",)
    LOG_ENTRIES_JSON_FIELD_NUMBER: _ClassVar[int]
    log_entries_json: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, log_entries_json: _Optional[_Iterable[str]] = ...) -> None: ...

class StreamReconcileRequest(_message.Message):
    __slots__ = ("in_flight_job_ids",)
    IN_FLIGHT_JOB_IDS_FIELD_NUMBER: _ClassVar[int]
    in_flight_job_ids: _containers.RepeatedScalarFieldContainer[str]
    def __init__(self, in_flight_job_ids: _Optional[_Iterable[str]] = ...) -> None: ...

class StreamReconcileResponse(_message.Message):
    __slots__ = ("acknowledge_completed_job_ids", "retransmit_jobs")
    ACKNOWLEDGE_COMPLETED_JOB_IDS_FIELD_NUMBER: _ClassVar[int]
    RETRANSMIT_JOBS_FIELD_NUMBER: _ClassVar[int]
    acknowledge_completed_job_ids: _containers.RepeatedScalarFieldContainer[str]
    retransmit_jobs: _containers.RepeatedCompositeFieldContainer[ExecuteJobCommand]
    def __init__(self, acknowledge_completed_job_ids: _Optional[_Iterable[str]] = ..., retransmit_jobs: _Optional[_Iterable[_Union[ExecuteJobCommand, _Mapping]]] = ...) -> None: ...

class HeartbeatRequest(_message.Message):
    __slots__ = ("runner_id", "runner_version", "cpu_usage_pct", "memory_used_bytes", "active_jobs_count")
    RUNNER_ID_FIELD_NUMBER: _ClassVar[int]
    RUNNER_VERSION_FIELD_NUMBER: _ClassVar[int]
    CPU_USAGE_PCT_FIELD_NUMBER: _ClassVar[int]
    MEMORY_USED_BYTES_FIELD_NUMBER: _ClassVar[int]
    ACTIVE_JOBS_COUNT_FIELD_NUMBER: _ClassVar[int]
    runner_id: str
    runner_version: str
    cpu_usage_pct: float
    memory_used_bytes: int
    active_jobs_count: int
    def __init__(self, runner_id: _Optional[str] = ..., runner_version: _Optional[str] = ..., cpu_usage_pct: _Optional[float] = ..., memory_used_bytes: _Optional[int] = ..., active_jobs_count: _Optional[int] = ...) -> None: ...

class HeartbeatResponse(_message.Message):
    __slots__ = ("acknowledged", "server_time")
    ACKNOWLEDGED_FIELD_NUMBER: _ClassVar[int]
    SERVER_TIME_FIELD_NUMBER: _ClassVar[int]
    acknowledged: bool
    server_time: _timestamp_pb2.Timestamp
    def __init__(self, acknowledged: _Optional[bool] = ..., server_time: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...
