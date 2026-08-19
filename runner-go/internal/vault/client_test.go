package vault

import (
	"context"
	"os"
	"testing"
)

// TestWriteAndReadSecretRoundTrip is a real integration test against a
// live Vault instance — it needs VAULT_ADDR and VAULT_TOKEN set (e.g.
// from `vault server -dev`). It skips itself gracefully if those
// aren't set, so `go test ./...` doesn't fail in environments without
// Vault running (like CI, or this package's own author's sandbox,
// which has no network access at all — see MILESTONE8.md's testing
// status note).
func TestWriteAndReadSecretRoundTrip(t *testing.T) {
	if os.Getenv("VAULT_ADDR") == "" || os.Getenv("VAULT_TOKEN") == "" {
		t.Skip("VAULT_ADDR / VAULT_TOKEN not set — skipping live Vault integration test")
	}

	client, err := NewClient()
	if err != nil {
		t.Fatalf("NewClient() error: %v", err)
	}

	ctx := context.Background()
	path := "certpulse-test/roundtrip"
	data := map[string]interface{}{
		"cert_pem": "-----BEGIN CERTIFICATE-----\nTESTDATA\n-----END CERTIFICATE-----",
	}

	if err := client.WriteSecret(ctx, path, data); err != nil {
		t.Fatalf("WriteSecret() error: %v", err)
	}

	got, err := client.ReadSecret(ctx, path)
	if err != nil {
		t.Fatalf("ReadSecret() error: %v", err)
	}

	if got["cert_pem"] != data["cert_pem"] {
		t.Errorf("round-trip mismatch: wrote %v, read %v", data["cert_pem"], got["cert_pem"])
	}
}
