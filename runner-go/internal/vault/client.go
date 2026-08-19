// Package vault wraps the HashiCorp Vault API client for the two
// operations the Hybrid Runner needs, per PRD Section 7:
//
//   - "Key Storage: The Runner writes the private key directly into
//     the customer's HashiCorp Vault instance over local TLS."
//   - "Control Plane Notification: ...saves the full certificate chain
//     into Vault, and sends ONLY the public certificate PEM and SHA256
//     fingerprint back to the Cloud Control Plane."
//
// This is the enforcement point for the Zero-Knowledge Key Guarantee:
// anything written via WriteSecret stays local to Vault. Callers in
// internal/client must never put the values passed here into a
// RunnerMessage sent back over gRPC.
//
// ⚠️ DEV-MODE ASSUMPTIONS: uses Vault's KV v2 engine at the default
// "secret/" mount (what `vault server -dev` auto-configures) and reads
// VAULT_ADDR / VAULT_TOKEN from the environment via the SDK's default
// config loading. Production would need a real auth method (AppRole,
// Kubernetes, etc.) instead of a static root/dev token — see
// MILESTONE8.md.
package vault

import (
	"context"
	"fmt"

	vaultapi "github.com/hashicorp/vault/api"
)

type Client struct {
	api *vaultapi.Client
}

// NewClient builds a Vault client using the standard VAULT_ADDR /
// VAULT_TOKEN environment variables (see vaultapi.DefaultConfig).
func NewClient() (*Client, error) {
	config := vaultapi.DefaultConfig()
	apiClient, err := vaultapi.NewClient(config)
	if err != nil {
		return nil, fmt.Errorf("creating vault client: %w", err)
	}
	return &Client{api: apiClient}, nil
}

// WriteSecret writes data to the KV v2 engine at secret/data/<path>.
// Used for both the private-key-only write and the full-chain write
// described in PRD Section 7.
func (c *Client) WriteSecret(ctx context.Context, path string, data map[string]interface{}) error {
	_, err := c.api.KVv2("secret").Put(ctx, path, data)
	if err != nil {
		return fmt.Errorf("writing secret to vault path %q: %w", path, err)
	}
	return nil
}

// ReadSecret reads back data from secret/data/<path>. Mainly useful
// for tests and manual verification, not part of the normal issuance
// flow.
func (c *Client) ReadSecret(ctx context.Context, path string) (map[string]interface{}, error) {
	secret, err := c.api.KVv2("secret").Get(ctx, path)
	if err != nil {
		return nil, fmt.Errorf("reading secret from vault path %q: %w", path, err)
	}
	return secret.Data, nil
}
