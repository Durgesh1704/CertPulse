// Package client implements the Hybrid Runner side of the gRPC
// bidirectional stream (PRD Section 2).
//
// Milestone 8 change: executeJob now performs real local key
// generation (internal/certgen) and Vault storage (internal/vault) for
// ACTION_ISSUE_CERT jobs, implementing PRD Section 7's Zero-Knowledge
// Cryptographic Execution Protocol. Other action types still simulate,
// same as before.
package client

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"fmt"
	"io"
	"log"
	"time"

	"google.golang.org/grpc"
	"google.golang.org/grpc/credentials/insecure"
	"google.golang.org/protobuf/types/known/timestamppb"

	pb "certpulse-runner/proto/runnerpb"
	"certpulse-runner/internal/certgen"
	"certpulse-runner/internal/vault"
)

// Runner holds the connection state for one Hybrid Runner instance.
type Runner struct {
	RunnerID string
	TenantID string
	Address  string

	// VaultClient is optional. If nil, ACTION_ISSUE_CERT jobs fall back
	// to the old fully-simulated behavior (no real key generation, no
	// Vault write) and log a loud warning — better to be obviously
	// fake than to silently skip the zero-knowledge storage step.
	VaultClient *vault.Client

	conn   *grpc.ClientConn
	client pb.RunnerControlServiceClient
}

// New creates a Runner with a random ID if runnerID is empty.
func New(runnerID, tenantID, address string, vaultClient *vault.Client) *Runner {
	if runnerID == "" {
		runnerID = "runner-" + randomHex(4)
	}
	return &Runner{RunnerID: runnerID, TenantID: tenantID, Address: address, VaultClient: vaultClient}
}

func randomHex(n int) string {
	b := make([]byte, n)
	_, _ = rand.Read(b)
	return hex.EncodeToString(b)
}

// Run connects and blocks, processing the bidirectional stream until
// ctx is canceled or the connection drops.
//
// NOTE: same offline-queue gap as Milestone 6 — a dropped connection
// still loses messages rather than buffering them via
// internal/offlinequeue. Not addressed in this milestone either.
func (r *Runner) Run(ctx context.Context) error {
	conn, err := grpc.NewClient(r.Address, grpc.WithTransportCredentials(insecure.NewCredentials()))
	if err != nil {
		return fmt.Errorf("dialing control plane: %w", err)
	}
	defer conn.Close()
	r.conn = conn
	r.client = pb.NewRunnerControlServiceClient(conn)

	stream, err := r.client.ConnectStream(ctx)
	if err != nil {
		return fmt.Errorf("opening ConnectStream: %w", err)
	}

	if err := stream.Send(r.heartbeatMessage()); err != nil {
		return fmt.Errorf("sending initial heartbeat: %w", err)
	}
	log.Printf("[runner] %s connecting to %s", r.RunnerID, r.Address)

	errCh := make(chan error, 2)

	go func() {
		ticker := time.NewTicker(5 * time.Second)
		defer ticker.Stop()
		for {
			select {
			case <-ctx.Done():
				return
			case <-ticker.C:
				if err := stream.Send(r.heartbeatMessage()); err != nil {
					errCh <- fmt.Errorf("heartbeat send: %w", err)
					return
				}
			}
		}
	}()

	go func() {
		for {
			msg, err := stream.Recv()
			if err == io.EOF {
				errCh <- nil
				return
			}
			if err != nil {
				errCh <- fmt.Errorf("stream recv: %w", err)
				return
			}
			r.handleControlMessage(stream, msg)
		}
	}()

	return <-errCh
}

func (r *Runner) heartbeatMessage() *pb.RunnerMessage {
	return &pb.RunnerMessage{
		RunnerId:  r.RunnerID,
		TenantId:  r.TenantID,
		Timestamp: timestamppb.Now(),
		Payload: &pb.RunnerMessage_Heartbeat{
			Heartbeat: &pb.HeartbeatRequest{
				RunnerId:        r.RunnerID,
				RunnerVersion:   "0.2.0-go-vault",
				CpuUsagePct:     1.0,
				MemoryUsedBytes: 32 * 1024 * 1024,
				ActiveJobsCount: 0,
			},
		},
	}
}

func (r *Runner) handleControlMessage(stream pb.RunnerControlService_ConnectStreamClient, msg *pb.ControlMessage) {
	switch cmd := msg.Command.(type) {
	case *pb.ControlMessage_ExecuteJob:
		go r.executeJob(stream, cmd.ExecuteJob)
	case *pb.ControlMessage_ReconcileResponse:
		log.Printf("[runner] reconcile_response received")
	default:
		log.Printf("[runner] received unhandled command kind")
	}
}

func (r *Runner) executeJob(stream pb.RunnerControlService_ConnectStreamClient, cmd *pb.ExecuteJobCommand) {
	log.Printf("[runner] executing job_id=%s action=%s", cmd.JobId, cmd.ActionType)

	var result *pb.JobResult

	switch cmd.ActionType {
	case pb.JobActionType_ACTION_ISSUE_CERT:
		result = r.executeIssueCert(cmd)
	default:
		// GENERATE_CSR / DEPLOY_CERT still simulate, same as Milestone 4/5.
		time.Sleep(500 * time.Millisecond)
		result = &pb.JobResult{
			JobId:               cmd.JobId,
			WorkflowExecutionId: cmd.WorkflowExecutionId,
			Success:             true,
		}
	}

	msg := &pb.RunnerMessage{
		RunnerId:  r.RunnerID,
		TenantId:  r.TenantID,
		Timestamp: timestamppb.Now(),
		Payload:   &pb.RunnerMessage_JobResult{JobResult: result},
	}

	if err := stream.Send(msg); err != nil {
		log.Printf("[runner] failed to send job_result for job_id=%s: %v", cmd.JobId, err)
		return
	}
	log.Printf("[runner] job_result sent for job_id=%s (success=%v)", cmd.JobId, result.Success)
}

// executeIssueCert implements PRD Section 7's zero-knowledge flow:
// generate the keypair locally, write the private key AND the full
// chain to Vault, and return ONLY the public cert PEM + fingerprint in
// the JobResult — the private key is never assigned to any field that
// goes into a RunnerMessage.
func (r *Runner) executeIssueCert(cmd *pb.ExecuteJobCommand) *pb.JobResult {
	issuePayload := cmd.GetIssueCert()
	if issuePayload == nil {
		return &pb.JobResult{
			JobId:               cmd.JobId,
			WorkflowExecutionId: cmd.WorkflowExecutionId,
			Success:             false,
			ErrorCode:           "MISSING_PAYLOAD",
			ErrorMessage:        "ACTION_ISSUE_CERT job had no issue_cert payload",
		}
	}

	// PRD doesn't carry common_name/SAN on IssueCertPayload directly
	// (those live on GenerateCsrPayload) — for this milestone, derive
	// them from the vault path as a stand-in until CSR generation and
	// issuance are properly chained together as separate jobs.
	commonName := issuePayload.CaCredentialsVaultPath
	if commonName == "" {
		commonName = "unknown." + r.TenantID + ".certpulse.local"
	}

	certResult, err := certgen.GenerateAndSelfSign(commonName, nil, "RSA-2048")
	if err != nil {
		return &pb.JobResult{
			JobId:               cmd.JobId,
			WorkflowExecutionId: cmd.WorkflowExecutionId,
			Success:             false,
			ErrorCode:           "KEYGEN_FAILED",
			ErrorMessage:        err.Error(),
		}
	}

	vaultPath := issuePayload.CaCredentialsVaultPath
	if vaultPath == "" {
		vaultPath = "certpulse/" + cmd.WorkflowExecutionId
	}

	if r.VaultClient == nil {
		log.Printf(
			"[runner] WARNING: no Vault client configured — private key for job_id=%s was generated "+
				"but NOT persisted to Vault. This is fine for a quick local test but breaks the PRD's "+
				"zero-knowledge storage requirement. Set VAULT_ADDR/VAULT_TOKEN and restart to fix.",
			cmd.JobId,
		)
	} else {
		ctx := context.Background()
		if err := r.VaultClient.WriteSecret(ctx, vaultPath, map[string]interface{}{
			"private_key_pem": certResult.PrivateKeyPEM,
			"cert_pem":        certResult.CertPEM,
			"issuer_chain_pem": certResult.CertPEM, // self-signed stand-in: cert IS its own "chain" for now
		}); err != nil {
			return &pb.JobResult{
				JobId:               cmd.JobId,
				WorkflowExecutionId: cmd.WorkflowExecutionId,
				Success:             false,
				ErrorCode:           "VAULT_WRITE_FAILED",
				ErrorMessage:        err.Error(),
			}
		}
		log.Printf("[runner] private key + cert chain written to vault path=%s (private key NOT sent over gRPC)", vaultPath)
	}

	return &pb.JobResult{
		JobId:               cmd.JobId,
		WorkflowExecutionId: cmd.WorkflowExecutionId,
		Success:             true,
		TypedOutput: &pb.JobResult_IssueCertResult{
			IssueCertResult: &pb.IssueCertResult{
				CertPem:           certResult.CertPEM,
				IssuerChainPem:    certResult.CertPEM,
				FingerprintSha256: certResult.FingerprintSHA256,
				ValidUntil:        timestamppb.New(certResult.ValidUntil),
			},
		},
	}
}
