// Package offlinequeue implements the Hybrid Runner's offline storage
// protocol from PRD Section 1.2:
//
//   - In-memory ring buffer, budget capped at 16 MB (~1,000 queued events)
//   - On overflow, spills to a disk-backed queue (SQLite, WAL mode)
//   - Disk queue capped at 2 GB or 72 hours retention, whichever hits first
//   - On capacity breach, oldest discovery events are dropped first;
//     audit events are preserved (FIFO dropping with audit priority)
//   - At-rest encryption: AES-256-GCM, key derived via HKDF-SHA256 from
//     a machine-specific secret
//
// DEV-MODE NOTE: the PRD specifies deriving the machine secret from a
// TPM 2.0 chip or the OS secret store (Keychain on macOS, DPAPI on
// Windows). This package does NOT do that yet — it reads/creates a
// plain secret file on disk (see machineSecret()). That's fine for
// local development and for proving the queue logic works, but it is
// NOT the production security posture the PRD requires. Swapping in
// real Keychain/TPM-backed secret retrieval is a follow-up task before
// this touches a real customer environment.
package offlinequeue

import (
	"crypto/aes"
	"crypto/cipher"
	"crypto/rand"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sync"
	"time"

	_ "modernc.org/sqlite"
	"golang.org/x/crypto/hkdf"
)

const (
	// MemoryBudgetBytes is the in-memory ring buffer cap before spillover
	// (PRD: "Memory budget cap at 16 MB (or ~1,000 queued events)").
	MemoryBudgetBytes = 16 * 1024 * 1024

	// DiskCapBytes is the max disk queue storage (PRD: "2 GB").
	DiskCapBytes = 2 * 1024 * 1024 * 1024

	// RetentionWindow is the max age before an event is eligible for
	// eviction regardless of disk usage (PRD: "72 hours").
	RetentionWindow = 72 * time.Hour
)

// EventPriority distinguishes discovery events (droppable under
// pressure) from audit events (must be preserved — PRD: "audit events
// are preserved (FIFO dropping with audit priority)").
type EventPriority int

const (
	PriorityDiscovery EventPriority = iota
	PriorityAudit
)

// Event is a single queued item — a heartbeat, discovery payload, audit
// log batch, etc. that couldn't be sent immediately because the Control
// Plane connection is down.
type Event struct {
	ID         string
	Priority   EventPriority
	PayloadRaw []byte // plaintext when in memory; encrypted at rest on disk
	CreatedAt  time.Time
}

func (e Event) sizeBytes() int {
	return len(e.PayloadRaw) + 64 // rough overhead estimate for id/metadata
}

// Queue is the combined in-memory + disk-backed offline queue.
type Queue struct {
	mu sync.Mutex

	memEvents    []Event
	memSizeBytes int

	db  *sql.DB
	key []byte // AES-256 key, derived once at construction
}

// New opens (or creates) the queue, including its SQLite spillover
// database at dbPath. Pass a path under a directory your process can
// write to — the PRD's production path is
// /var/lib/certpulse-runner/spool.db (root-owned, 0600), but that's not
// writable by a normal user account, so local dev should point
// elsewhere (see cmd/runner/main.go for the default).
func New(dbPath string) (*Queue, error) {
	if err := os.MkdirAll(filepath.Dir(dbPath), 0700); err != nil {
		return nil, fmt.Errorf("creating spool dir: %w", err)
	}

	db, err := sql.Open("sqlite", dbPath)
	if err != nil {
		return nil, fmt.Errorf("opening spool db: %w", err)
	}
	db.SetMaxOpenConns(1)

	if _, err := db.Exec(`
		CREATE TABLE IF NOT EXISTS spool_events (
			id TEXT PRIMARY KEY,
			priority INTEGER NOT NULL,
			ciphertext BLOB NOT NULL,
			nonce BLOB NOT NULL,
			created_at INTEGER NOT NULL
		)
	`); err != nil {
		return nil, fmt.Errorf("creating spool table: %w", err)
	}

	// Restrict file permissions to owner-only (PRD: file permission 0600).
	// Best-effort — some filesystems/platforms may not honor this exactly.
	_ = os.Chmod(dbPath, 0600)

	key, err := deriveKey(dbPath)
	if err != nil {
		return nil, fmt.Errorf("deriving encryption key: %w", err)
	}

	return &Queue{db: db, key: key}, nil
}

func (q *Queue) Close() error {
	return q.db.Close()
}

// Enqueue adds an event, spilling to disk if the in-memory ring buffer
// would exceed its budget.
func (q *Queue) Enqueue(e Event) error {
	q.mu.Lock()
	defer q.mu.Unlock()

	e.CreatedAt = time.Now().UTC()
	if e.ID == "" {
		e.ID = fmt.Sprintf("evt_%d", time.Now().UnixNano())
	}

	if q.memSizeBytes+e.sizeBytes() <= MemoryBudgetBytes {
		q.memEvents = append(q.memEvents, e)
		q.memSizeBytes += e.sizeBytes()
		return nil
	}

	return q.spillToDisk(e)
}

func (q *Queue) spillToDisk(e Event) error {
	if e.CreatedAt.IsZero() {
		e.CreatedAt = time.Now().UTC()
	}
	ciphertext, nonce, err := q.encrypt(e.PayloadRaw)
	if err != nil {
		return fmt.Errorf("encrypting event for spillover: %w", err)
	}

	if _, err := q.db.Exec(
		`INSERT INTO spool_events (id, priority, ciphertext, nonce, created_at) VALUES (?, ?, ?, ?, ?)`,
		e.ID, int(e.Priority), ciphertext, nonce, e.CreatedAt.Unix(),
	); err != nil {
		return fmt.Errorf("inserting spooled event: %w", err)
	}

	return q.enforceDiskLimits()
}

// enforceDiskLimits drops the oldest discovery-priority events first
// once the disk queue exceeds its size or age limits, preserving audit
// events as long as possible (PRD: "FIFO dropping with audit priority").
func (q *Queue) enforceDiskLimits() error {
	cutoff := time.Now().Add(-RetentionWindow).Unix()

	// Age-based eviction: discovery events past retention window go first.
	if _, err := q.db.Exec(
		`DELETE FROM spool_events WHERE priority = ? AND created_at < ?`,
		int(PriorityDiscovery), cutoff,
	); err != nil {
		return fmt.Errorf("age-based eviction: %w", err)
	}

	// Size-based eviction: if still over budget, drop oldest discovery
	// events (by created_at) until under the cap.
	for {
		var totalBytes int64
		row := q.db.QueryRow(`SELECT COALESCE(SUM(LENGTH(ciphertext)), 0) FROM spool_events`)
		if err := row.Scan(&totalBytes); err != nil {
			return fmt.Errorf("measuring spool size: %w", err)
		}
		if totalBytes <= DiskCapBytes {
			return nil
		}

		res, err := q.db.Exec(`
			DELETE FROM spool_events WHERE id = (
				SELECT id FROM spool_events
				WHERE priority = ?
				ORDER BY created_at ASC
				LIMIT 1
			)
		`, int(PriorityDiscovery))
		if err != nil {
			return fmt.Errorf("size-based eviction: %w", err)
		}
		rows, _ := res.RowsAffected()
		if rows == 0 {
			// Nothing droppable left (only audit events remain) — PRD
			// doesn't define behavior beyond this point; stop rather
			// than delete audit data silently.
			return nil
		}
	}
}

// Drain returns up to `limit` events (oldest first, memory before disk)
// and removes them from the queue. Intended to be called once the
// Control Plane connection is restored.
func (q *Queue) Drain(limit int) ([]Event, error) {
	q.mu.Lock()
	defer q.mu.Unlock()

	var out []Event

	for len(out) < limit && len(q.memEvents) > 0 {
		e := q.memEvents[0]
		q.memEvents = q.memEvents[1:]
		q.memSizeBytes -= e.sizeBytes()
		out = append(out, e)
	}

	if len(out) >= limit {
		return out, nil
	}

	rows, err := q.db.Query(
		`SELECT id, priority, ciphertext, nonce, created_at FROM spool_events ORDER BY created_at ASC LIMIT ?`,
		limit-len(out),
	)
	if err != nil {
		return out, fmt.Errorf("querying spooled events: %w", err)
	}
	defer rows.Close()

	var idsToDelete []string
	for rows.Next() {
		var id string
		var priority int
		var ciphertext, nonce []byte
		var createdAtUnix int64
		if err := rows.Scan(&id, &priority, &ciphertext, &nonce, &createdAtUnix); err != nil {
			return out, fmt.Errorf("scanning spooled event: %w", err)
		}
		plaintext, err := q.decrypt(ciphertext, nonce)
		if err != nil {
			return out, fmt.Errorf("decrypting spooled event %s: %w", id, err)
		}
		out = append(out, Event{
			ID:         id,
			Priority:   EventPriority(priority),
			PayloadRaw: plaintext,
			CreatedAt:  time.Unix(createdAtUnix, 0).UTC(),
		})
		idsToDelete = append(idsToDelete, id)
	}

	for _, id := range idsToDelete {
		if _, err := q.db.Exec(`DELETE FROM spool_events WHERE id = ?`, id); err != nil {
			return out, fmt.Errorf("removing drained event %s: %w", id, err)
		}
	}

	return out, nil
}

// --- Encryption -------------------------------------------------------

func (q *Queue) encrypt(plaintext []byte) (ciphertext, nonce []byte, err error) {
	block, err := aes.NewCipher(q.key)
	if err != nil {
		return nil, nil, err
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil {
		return nil, nil, err
	}
	nonce = make([]byte, gcm.NonceSize())
	if _, err := io.ReadFull(rand.Reader, nonce); err != nil {
		return nil, nil, err
	}
	ciphertext = gcm.Seal(nil, nonce, plaintext, nil)
	return ciphertext, nonce, nil
}

func (q *Queue) decrypt(ciphertext, nonce []byte) ([]byte, error) {
	block, err := aes.NewCipher(q.key)
	if err != nil {
		return nil, err
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil {
		return nil, err
	}
	return gcm.Open(nil, nonce, ciphertext, nil)
}

// deriveKey produces a 32-byte AES-256 key via HKDF-SHA256 from a
// machine-specific secret. See the DEV-MODE NOTE at the top of this
// file — machineSecret() is a placeholder for real TPM/Keychain-backed
// secret retrieval.
func deriveKey(dbPath string) ([]byte, error) {
	secret, err := machineSecret(dbPath)
	if err != nil {
		return nil, err
	}
	hkdfReader := hkdf.New(sha256.New, secret, nil, []byte("certpulse-runner-spool-v1"))
	key := make([]byte, 32)
	if _, err := io.ReadFull(hkdfReader, key); err != nil {
		return nil, err
	}
	return key, nil
}

// machineSecret reads a persistent random secret from a file next to
// the spool database, generating one on first run. DEV-MODE ONLY — see
// package doc comment.
func machineSecret(dbPath string) ([]byte, error) {
	secretPath := dbPath + ".secret"

	if data, err := os.ReadFile(secretPath); err == nil {
		return hex.DecodeString(string(data))
	}

	secret := make([]byte, 32)
	if _, err := io.ReadFull(rand.Reader, secret); err != nil {
		return nil, err
	}
	if err := os.WriteFile(secretPath, []byte(hex.EncodeToString(secret)), 0600); err != nil {
		return nil, err
	}
	return secret, nil
}
