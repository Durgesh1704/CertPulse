// cmd/runner is the entrypoint for the Go Hybrid Runner binary.
package main

import (
	"context"
	"log"
	"os"
	"os/signal"
	"path/filepath"
	"syscall"

	"certpulse-runner/internal/client"
	"certpulse-runner/internal/offlinequeue"
	"certpulse-runner/internal/vault"
)

func main() {
	tenantID := envOrDefault("CERTPULSE_TENANT_ID", "11111111-1111-1111-1111-111111111111")
	address := envOrDefault("CERTPULSE_CONTROL_PLANE_ADDR", "localhost:50051")

	homeDir, _ := os.UserHomeDir()
	defaultSpoolPath := filepath.Join(homeDir, ".certpulse-runner", "spool.db")
	spoolPath := envOrDefault("CERTPULSE_SPOOL_PATH", defaultSpoolPath)

	queue, err := offlinequeue.New(spoolPath)
	if err != nil {
		log.Fatalf("failed to open offline queue: %v", err)
	}
	defer queue.Close()
	log.Printf("[runner] offline queue ready at %s", spoolPath)

	// Vault is optional for this milestone — if VAULT_ADDR isn't set,
	// the runner still works but ACTION_ISSUE_CERT jobs will generate
	// keys and then loudly warn that they weren't persisted anywhere
	// (see client.executeIssueCert). Set VAULT_ADDR/VAULT_TOKEN (e.g.
	// from `vault server -dev`) to get the real zero-knowledge flow.
	var vaultClient *vault.Client
	if os.Getenv("VAULT_ADDR") != "" {
		vaultClient, err = vault.NewClient()
		if err != nil {
			log.Fatalf("failed to create vault client: %v", err)
		}
		log.Printf("[runner] vault client configured for %s", os.Getenv("VAULT_ADDR"))
	} else {
		log.Printf("[runner] VAULT_ADDR not set — running WITHOUT vault storage (see warning on issue_cert jobs)")
	}

	r := client.New("", tenantID, address, vaultClient)

	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()

	sigCh := make(chan os.Signal, 1)
	signal.Notify(sigCh, syscall.SIGINT, syscall.SIGTERM)
	go func() {
		<-sigCh
		log.Println("[runner] shutting down")
		cancel()
	}()

	if err := r.Run(ctx); err != nil {
		log.Fatalf("[runner] exited with error: %v", err)
	}
}

func envOrDefault(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}
