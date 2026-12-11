# Windows workspace backend — implementation gate

## Current behavior

The descriptor-anchored workspace backend currently supports POSIX systems that
provide both `O_DIRECTORY` and `O_NOFOLLOW`. On Windows, construction fails
closed with a clear `RuntimeError`. Do not remove this guard or fall back to
ordinary path-based reads/writes after a one-time symlink check: that creates a
time-of-check/time-of-use race.

## Required Windows design

A Windows backend must use native handles and reparse-point-aware operations,
not just `Path.resolve()` or `Path.is_symlink()` checks.

Before enabling it, implementation must demonstrate all of the following:

1. Open and pin the configured workspace root as a directory handle.
2. Reject reparse points at every path component, including junctions and
   mount-point reparse tags, not only symbolic links.
3. Resolve child operations relative to already-open directory handles where
   Windows APIs permit; do not validate a path and then reopen it by an
   untrusted absolute path.
4. Open read targets without following reparse points, then inspect the opened
   handle's file type and attributes before reading.
5. Create files atomically with create-new semantics; never overwrite existing
   files or follow a reparse point.
6. Keep handles alive for each operation, close them on every success/error
   path, and make workspace close idempotent and thread-safe.
7. Preserve the current path restrictions, blocked names, UTF-8 behavior,
   16 KiB file cap, 200-entry listing cap, and no-shell policy.
8. Fail closed on unsupported Windows versions/filesystems or API errors.

## Required Windows tests

Run on a real Windows GitHub Actions runner and cover:

- ordinary file create/read/list;
- traversal and absolute path rejection;
- symbolic links, directory symlinks, junctions, and other reparse points;
- reparse-point replacement races during path traversal;
- create-new behavior and preservation of existing files;
- non-regular file rejection;
- byte limits, invalid UTF-8, and concurrent close/operation behavior;
- handle cleanup after exceptions.

A test that only asserts Windows currently raises the POSIX-support error is a
platform contract test, not evidence of a Windows backend.

## Release gate

Do not advertise Windows workspace support until the native backend is
implemented, reviewed, and the full Windows test matrix passes. Until then,
Agent Mode must report this workspace capability as unavailable on Windows
rather than silently using a weaker fallback.
