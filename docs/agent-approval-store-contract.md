# Agent Mode approval store contract

ARIA supports two approval-store implementations behind
`aria.agent_approval_store.ApprovalStore`.

## Implementations

- `InMemoryApprovalStore`: process-local, thread-safe reference backend.
  Tokens are lost on process restart and are not shared across workers.
- `SQLiteApprovalStore`: durable single-host backend using SQLite transactions.
  It can be shared by multiple processes on the same host when they use the
  same local database file. It is not a multi-host/distributed store.

## Atomic operations

- `issue` prunes expired records, enforces the pending-record capacity, and
  inserts within a single write transaction.
- `consume` uses a write transaction to delete-and-return a token. Concurrent
  consumers across processes have exactly one winner.
- Expiry values are Unix timestamps and are checked again by the manager.
- SQLite stores only a SHA-256 hash of the opaque token, not the raw token.
- Approval payloads use a fixed typed record and JSON serialization; no pickle
  or executable deserialization is used.
- SQLite connections are short-lived and closed after each operation.

## Deployment boundaries

SQLite is appropriate only when all app workers share one host and a local
filesystem with SQLite locking semantics. Do not place this database on an
unverified network filesystem or assume it coordinates multiple hosts. A
multi-host deployment needs a transactional shared database or Redis adapter
with equivalent atomic capacity and consume behavior.

The database contains sensitive approval metadata. Keep it in a private
server-side directory, restrict filesystem permissions, back it up securely,
and never expose it to the model, browser storage, URLs, logs, or analytics.
The adapter attempts restrictive POSIX file permissions; Windows deployments
must rely on correctly configured NTFS ACLs.

## Still not implemented

No authenticated application server, consent UI, CSRF/session layer, audit
service, Redis adapter, or multi-host database adapter exists in this repo.
External actions are not production-ready merely because the SQLite backend
exists. Store errors must fail closed and prevent action execution.
