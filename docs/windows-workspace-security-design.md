# Native Windows workspace backend — security design

## Status

Design only. The current `aria/agent_workspace.py` intentionally refuses to initialize on Windows. Do not remove that fail-closed behavior until a native backend has been implemented and exercised on Windows CI.

## Why a simple pathlib port is not acceptable

The POSIX implementation anchors traversal to an open directory descriptor and opens every component relative to its parent with `O_NOFOLLOW`. Windows path-string checks followed by ordinary `open()` calls do not provide an equivalent guarantee: junctions, symbolic links, mount points, and other reparse points can redirect traversal, and checking a path before opening it creates a time-of-check/time-of-use race.

Checking `Path.is_symlink()`, resolving a path, or comparing a final pathname is not by itself a security boundary. A backend that merely adds Windows-specific path checks would weaken the existing contract and must not be shipped as secure.

## Required implementation properties

A native backend must:

1. Pin the configured workspace root using a Windows handle opened with directory semantics and reparse-point handling.
2. Reject reparse points for the root and every traversed component, including junctions and mount points; do not follow them during inspection.
3. Anchor child access to already-open directory handles (handle-relative opens), rather than repeatedly trusting reconstructed absolute path strings.
4. Verify object type and file identity from the opened handle, not only from pre-open path metadata.
5. Prevent path traversal, alternate data stream syntax, device paths, reserved device names, trailing-dot/space aliases, and blocked sensitive directories.
6. Bound file size, path length, list count, and operation time; use exclusive creation and atomic replacement with same-directory temporary files.
7. Preserve the existing SHA-256 compare-before-replace behavior and fail on stale content.
8. Close handles reliably and handle concurrent cancellation without reporting a partial write as success.
9. Keep the POSIX implementation unchanged; select the backend by platform behind a small common interface.
10. Fail closed when a Windows API or filesystem does not provide the required guarantees.

## Implementation approach

Use Windows handle APIs through a narrowly scoped adapter. Prefer a documented handle-relative operation where available. If the required relative-open behavior needs lower-level NT APIs, isolate that code, document supported Windows versions/filesystems, and obtain a security review before enabling it by default. Do not silently fall back to path-based `pathlib` operations.

## Acceptance criteria (to be tested at the end)

- Windows CI exercises normal read/list/create/replace flows.
- Reject traversal, UNC/device paths, alternate data streams, reserved names, symlink/junction/mount-point escapes, and blocked directories.
- Adversarial tests attempt component replacement between validation and open.
- Replacement rejects stale hashes and preserves the old file after any failed write.
- Handles are closed on every success and failure path.
- POSIX regression tests remain unchanged and pass.
- Unsupported filesystem behavior is explicit and fail-closed.

Until these criteria are met, Windows workspace file operations remain unavailable. This is an intentional safety boundary, not a completed Windows feature.
