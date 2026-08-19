package certgen

import (
	"crypto/sha256"
	"crypto/x509"
	"encoding/hex"
	"encoding/pem"
	"strings"
	"testing"
	"time"
)

func TestGenerateAndSelfSignRSA(t *testing.T) {
	result, err := GenerateAndSelfSign("test.example.com", []string{"test.example.com", "www.test.example.com"}, "RSA-2048")
	if err != nil {
		t.Fatalf("GenerateAndSelfSign() error: %v", err)
	}

	if !strings.Contains(result.PrivateKeyPEM, "PRIVATE KEY") {
		t.Error("PrivateKeyPEM doesn't look like a PEM private key")
	}
	if !strings.Contains(result.CertPEM, "CERTIFICATE") {
		t.Error("CertPEM doesn't look like a PEM certificate")
	}

	block, _ := pem.Decode([]byte(result.CertPEM))
	if block == nil {
		t.Fatal("failed to decode cert PEM block")
	}
	cert, err := x509.ParseCertificate(block.Bytes)
	if err != nil {
		t.Fatalf("failed to parse generated certificate: %v", err)
	}

	if cert.Subject.CommonName != "test.example.com" {
		t.Errorf("expected CommonName test.example.com, got %s", cert.Subject.CommonName)
	}
	if len(cert.DNSNames) != 2 {
		t.Errorf("expected 2 SAN entries, got %d: %v", len(cert.DNSNames), cert.DNSNames)
	}

	if len(result.FingerprintSHA256) != 64 { // hex-encoded SHA-256 = 64 chars
		t.Errorf("expected 64-char hex fingerprint, got %d chars", len(result.FingerprintSHA256))
	}

	if result.ValidUntil.Before(time.Now()) {
		t.Error("ValidUntil is in the past")
	}
}

func TestGenerateAndSelfSignECDSA(t *testing.T) {
	result, err := GenerateAndSelfSign("ecdsa-test.example.com", nil, "ECDSA-P256")
	if err != nil {
		t.Fatalf("GenerateAndSelfSign() error: %v", err)
	}

	block, _ := pem.Decode([]byte(result.CertPEM))
	if block == nil {
		t.Fatal("failed to decode cert PEM block")
	}
	cert, err := x509.ParseCertificate(block.Bytes)
	if err != nil {
		t.Fatalf("failed to parse generated certificate: %v", err)
	}
	if cert.Subject.CommonName != "ecdsa-test.example.com" {
		t.Errorf("unexpected CommonName: %s", cert.Subject.CommonName)
	}
}

func TestGenerateAndSelfSignDefaultsToRSA(t *testing.T) {
	result, err := GenerateAndSelfSign("default-test.example.com", nil, "")
	if err != nil {
		t.Fatalf("GenerateAndSelfSign() error with empty algorithm: %v", err)
	}
	if result.CertPEM == "" {
		t.Error("expected a cert to be generated with default algorithm")
	}
}

func TestGenerateAndSelfSignRejectsUnknownAlgorithm(t *testing.T) {
	_, err := GenerateAndSelfSign("bad.example.com", nil, "NOT-A-REAL-ALGORITHM")
	if err == nil {
		t.Error("expected an error for an unsupported key algorithm, got nil")
	}
}

func TestFingerprintMatchesActualCertHash(t *testing.T) {
	result, err := GenerateAndSelfSign("fingerprint-test.example.com", nil, "RSA-2048")
	if err != nil {
		t.Fatalf("GenerateAndSelfSign() error: %v", err)
	}

	block, _ := pem.Decode([]byte(result.CertPEM))
	if block == nil {
		t.Fatal("failed to decode cert PEM block")
	}

	// Recompute the fingerprint independently and confirm it matches
	// what GenerateAndSelfSign reported, rather than trusting the
	// package's own internal computation blindly.
	sum := sha256.Sum256(block.Bytes)
	expected := hex.EncodeToString(sum[:])
	if expected != result.FingerprintSHA256 {
		t.Errorf("fingerprint mismatch: package reported %s, independently computed %s", result.FingerprintSHA256, expected)
	}
}

func TestPrivateKeyNeverAppearsInCertPEM(t *testing.T) {
	// Sanity guard for the zero-knowledge guarantee: the cert PEM block
	// (the thing that's safe to send over gRPC) must never contain the
	// private key material.
	result, err := GenerateAndSelfSign("zk-test.example.com", nil, "RSA-2048")
	if err != nil {
		t.Fatalf("GenerateAndSelfSign() error: %v", err)
	}
	if strings.Contains(result.CertPEM, "PRIVATE KEY") {
		t.Fatal("CertPEM contains private key material — zero-knowledge guarantee violated")
	}
}
