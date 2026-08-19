-- CertPulse AI / CertFlow Enterprise — Milestone 1 Schema
-- Source: Technical PRD v1.1.0, Section 3
-- Database: PostgreSQL 15+
-- Isolation Model: Shared Database, Shared Schema with Row Level Security (RLS)

-- Enable necessary extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- =============================================================================
-- 1. TENANTS & RUNNERS
-- =============================================================================

CREATE TABLE tenants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    slug VARCHAR(100) UNIQUE NOT NULL,
    plan_tier VARCHAR(50) NOT NULL DEFAULT 'ENTERPRISE',
    max_managed_certs INT NOT NULL DEFAULT 500,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE runners (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    runner_name VARCHAR(255) NOT NULL,
    public_key_fingerprint VARCHAR(64) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'OFFLINE',
    ip_address VARCHAR(45),
    last_heartbeat_at TIMESTAMPTZ,
    version VARCHAR(32),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_runners_tenant_status ON runners(tenant_id, status);

-- =============================================================================
-- 2. CERTIFICATES INVENTORY
-- =============================================================================

CREATE TABLE certificates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    common_name VARCHAR(255) NOT NULL,
    san_domains TEXT[] NOT NULL DEFAULT '{}',
    fingerprint_sha256 VARCHAR(64) NOT NULL,
    serial_number VARCHAR(128) NOT NULL,
    issuer_name VARCHAR(255) NOT NULL,
    key_algorithm VARCHAR(32) NOT NULL DEFAULT 'RSA-2048',
    valid_from TIMESTAMPTZ NOT NULL,
    valid_until TIMESTAMPTZ NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'DISCOVERED',
    app_owner_email VARCHAR(255),
    app_owner_team VARCHAR(255),
    discovery_source VARCHAR(100) NOT NULL,
    raw_pem TEXT NOT NULL,
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT unq_tenant_fingerprint UNIQUE (tenant_id, fingerprint_sha256)
);

CREATE INDEX idx_certs_tenant_validity ON certificates (tenant_id, valid_until, status);
CREATE INDEX idx_certs_common_name ON certificates (tenant_id, common_name);

-- =============================================================================
-- 3. WORKFLOW EXECUTIONS & STATE MACHINE
-- =============================================================================

CREATE TABLE workflow_executions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    certificate_id UUID NOT NULL REFERENCES certificates(id) ON DELETE CASCADE,
    current_state VARCHAR(64) NOT NULL,
    jira_issue_key VARCHAR(64),
    servicenow_ticket_id VARCHAR(64),
    retry_count INT NOT NULL DEFAULT 0,
    context_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    error_details JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_workflow_tenant_state ON workflow_executions(tenant_id, current_state);

-- =============================================================================
-- 4. ROW-LEVEL SECURITY (RLS) POLICIES
-- =============================================================================

ALTER TABLE runners ENABLE ROW LEVEL SECURITY;
ALTER TABLE certificates ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow_executions ENABLE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation_runners ON runners
    FOR ALL USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid);

CREATE POLICY tenant_isolation_certs ON certificates
    FOR ALL USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid);

CREATE POLICY tenant_isolation_workflows ON workflow_executions
    FOR ALL USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid);
