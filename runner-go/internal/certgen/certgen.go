// Package certgen implements the Hybrid Runner's local key generation
// step from PRD Section 7 (Zero-Knowledge Cryptographic Execution
// Protocol): "Local Key Generation: The Hybrid Runner generates a new
// RSA-2048 or ECDSA P-256 keypair strictly inside memory or directly
// inside HashiCorp Vault via API."
//
// ⚠️ CA SIMULATION NOTE: the PRD's real flow submits the CSR to an
// external CA (Sectigo/ADCS/ACME) and gets back a CA-signed cert. There
// is no real CA integration in this codebase yet (that's separate,
// substantial future work — real CA APIs need account credentials,
// domain validation, rate limits, etc.). This package instead
// self-signs the cert locally as a stand-in, so the rest of the
// pipeline (Vault storage, fingerprinting, JobResult reporting) can be
// built and tested end-to-end now. Every self-signed cert is clearly
// non-trust-anchored — swapping in a real CA call is a drop-in
// replacement of signCertificate(), not a redesign.
package certgen

import (
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/rsa"
	"crypto/sha256"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/hex"
	"encoding/pem"
	"fmt"
	"math/big"
	"time"
)

// Result holds everything generated for one certificate issuance.
// PrivateKeyPEM is the sensitive half — callers must write it directly
// to Vault and MUST NOT include it in anything sent back over gRPC to
// the Control Plane (see PRD Section 7's Zero-Knowledge Key Guarantee).
type Result struct {
	CertPEM           string
	PrivateKeyPEM     string
	FingerprintSHA256 string
	ValidUntil        time.Time
}

// GenerateAndSelfSign creates a keypair (RSA-2048 or ECDSA P-256,
// selected by keyAlgorithm) and a self-signed certificate for
// commonName/sanDomains. See the CA SIMULATION NOTE above — this
// stands in for a real CA issuance.
func GenerateAndSelfSign(commonName string, sanDomains []string, keyAlgorithm string) (*Result, error) {
	var privKey any
	var pubKey any
	var err error

	switch keyAlgorithm {
	case "", "RSA-2048":
		rsaKey, genErr := rsa.GenerateKey(rand.Reader, 2048)
		if genErr != nil {
			return nil, fmt.Errorf("generating RSA key: %w", genErr)
		}
		privKey = rsaKey
		pubKey = &rsaKey.PublicKey
	case "ECDSA-P256":
		ecKey, genErr := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
		if genErr != nil {
			return nil, fmt.Errorf("generating ECDSA key: %w", genErr)
		}
		privKey = ecKey
		pubKey = &ecKey.PublicKey
	default:
		return nil, fmt.Errorf("unsupported key_algorithm: %q", keyAlgorithm)
	}

	serialLimit := new(big.Int).Lsh(big.NewInt(1), 128)
	serial, err := rand.Int(rand.Reader, serialLimit)
	if err != nil {
		return nil, fmt.Errorf("generating serial number: %w", err)
	}

	validFrom := time.Now().UTC()
	validUntil := validFrom.AddDate(0, 3, 0) // 90 days, matching the PRD's Section 4.1 default

	template := &x509.Certificate{
		SerialNumber: serial,
		Subject:      pkix.Name{CommonName: commonName},
		DNSNames:     sanDomains,
		NotBefore:    validFrom,
		NotAfter:     validUntil,
		KeyUsage:     x509.KeyUsageDigitalSignature | x509.KeyUsageKeyEncipherment,
		ExtKeyUsage:  []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth},
	}

	certDER, err := x509.CreateCertificate(rand.Reader, template, template, pubKey, privKey)
	if err != nil {
		return nil, fmt.Errorf("creating certificate: %w", err)
	}

	certPEM := pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: certDER})

	privKeyDER, err := x509.MarshalPKCS8PrivateKey(privKey)
	if err != nil {
		return nil, fmt.Errorf("marshaling private key: %w", err)
	}
	privKeyPEM := pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: privKeyDER})

	fingerprint := sha256.Sum256(certDER)

	return &Result{
		CertPEM:           string(certPEM),
		PrivateKeyPEM:     string(privKeyPEM),
		FingerprintSHA256: hex.EncodeToString(fingerprint[:]),
		ValidUntil:        validUntil,
	}, nil
}
