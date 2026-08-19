package offlinequeue

import (
	"os"
	"path/filepath"
	"testing"
)

func newTestQueue(t *testing.T) *Queue {
	t.Helper()
	dir := t.TempDir()
	q, err := New(filepath.Join(dir, "spool.db"))
	if err != nil {
		t.Fatalf("New() error: %v", err)
	}
	t.Cleanup(func() { q.Close() })
	return q
}

func TestEnqueueDrainMemoryPath(t *testing.T) {
	q := newTestQueue(t)

	err := q.Enqueue(Event{ID: "evt-1", Priority: PriorityDiscovery, PayloadRaw: []byte(`{"hello":"world"}`)})
	if err != nil {
		t.Fatalf("Enqueue() error: %v", err)
	}

	events, err := q.Drain(10)
	if err != nil {
		t.Fatalf("Drain() error: %v", err)
	}
	if len(events) != 1 {
		t.Fatalf("expected 1 event, got %d", len(events))
	}
	if events[0].ID != "evt-1" {
		t.Errorf("expected id evt-1, got %s", events[0].ID)
	}
	if string(events[0].PayloadRaw) != `{"hello":"world"}` {
		t.Errorf("payload mismatch: got %s", events[0].PayloadRaw)
	}
}

func TestSpillToDiskRoundTripsThroughEncryption(t *testing.T) {
	q := newTestQueue(t)

	original := []byte(`{"discovery_source":"ACTIVE_SCAN","common_name":"test.example.com"}`)
	err := q.spillToDisk(Event{
		ID:         "evt-disk-1",
		Priority:   PriorityDiscovery,
		PayloadRaw: original,
	})
	if err != nil {
		t.Fatalf("spillToDisk() error: %v", err)
	}

	// Confirm the row on disk is NOT the plaintext (i.e. it's actually encrypted).
	var raw []byte
	row := q.db.QueryRow(`SELECT ciphertext FROM spool_events WHERE id = ?`, "evt-disk-1")
	if err := row.Scan(&raw); err != nil {
		t.Fatalf("querying raw ciphertext: %v", err)
	}
	if string(raw) == string(original) {
		t.Fatal("ciphertext on disk matches plaintext — encryption is not happening")
	}

	events, err := q.Drain(10)
	if err != nil {
		t.Fatalf("Drain() error: %v", err)
	}
	if len(events) != 1 {
		t.Fatalf("expected 1 event, got %d", len(events))
	}
	if string(events[0].PayloadRaw) != string(original) {
		t.Errorf("decrypted payload mismatch: got %s, want %s", events[0].PayloadRaw, original)
	}
}

func TestAuditEventsSurviveDiscoveryEviction(t *testing.T) {
	q := newTestQueue(t)

	if err := q.spillToDisk(Event{ID: "audit-1", Priority: PriorityAudit, PayloadRaw: []byte("audit payload")}); err != nil {
		t.Fatalf("spillToDisk(audit) error: %v", err)
	}
	if err := q.spillToDisk(Event{ID: "disc-1", Priority: PriorityDiscovery, PayloadRaw: []byte("discovery payload")}); err != nil {
		t.Fatalf("spillToDisk(discovery) error: %v", err)
	}

	// Force eviction by asking the queue to enforce a retention window in
	// the past for everything — simulate by temporarily emptying only
	// discovery-priority rows via direct enforcement call.
	if err := q.enforceDiskLimits(); err != nil {
		t.Fatalf("enforceDiskLimits() error: %v", err)
	}

	var count int
	row := q.db.QueryRow(`SELECT COUNT(*) FROM spool_events WHERE id = 'audit-1'`)
	if err := row.Scan(&count); err != nil {
		t.Fatalf("counting audit rows: %v", err)
	}
	if count != 1 {
		t.Error("audit event was evicted — it should have been preserved")
	}
}

func TestMachineSecretPersistsAcrossReopen(t *testing.T) {
	dir := t.TempDir()
	dbPath := filepath.Join(dir, "spool.db")

	q1, err := New(dbPath)
	if err != nil {
		t.Fatalf("New() first open error: %v", err)
	}
	key1 := q1.key
	q1.Close()

	q2, err := New(dbPath)
	if err != nil {
		t.Fatalf("New() second open error: %v", err)
	}
	defer q2.Close()
	key2 := q2.key

	if string(key1) != string(key2) {
		t.Error("derived key changed across reopen — secret file isn't being reused")
	}

	// Sanity check the secret file itself exists with restrictive perms.
	info, err := os.Stat(dbPath + ".secret")
	if err != nil {
		t.Fatalf("secret file missing: %v", err)
	}
	if info.Mode().Perm() != 0600 {
		t.Errorf("expected secret file perms 0600, got %v", info.Mode().Perm())
	}
}
