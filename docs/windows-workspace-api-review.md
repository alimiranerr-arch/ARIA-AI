# Windows workspace backend — API feasibility review

## Decision

Do not implement or enable a Windows backend using ordinary `CreateFileW`
calls on joined absolute paths plus a prior `Path.is_symlink()` check. That
pattern does not establish a race-resistant boundary for every path component.

The POSIX backend remains the only enabled implementation. Windows continues
to fail closed until the handle-relative design below is proven on supported
Windows filesystems and runners.

## What the documented APIs establish

### Win32 CreateFile

Microsoft documents `FILE_FLAG_OPEN_REPARSE_POINT` as opening the reparse-point
object rather than applying normal reparse processing to that opened object.
The flag is useful for inspecting a final component, but this fact alone does
not establish that every intermediate component in a multi-component path was
not traversed through a reparse point.

A directory handle opened with `FILE_FLAG_BACKUP_SEMANTICS` is possible, and
handle-based inspection can identify reparse-point attributes. This still
does not solve safe traversal if child paths are later reopened by absolute
path.

### Native NtCreateFile

Microsoft documents `RootDirectory` as a directory handle and says that
`ObjectName` is resolved relative to it. It also documents
`FILE_OPEN_REPARSE_POINT` and the `FILE_CREATE` create disposition.

However, the public documentation does not by itself prove the complete
security contract required here for every user-mode/filesystem combination.
In particular, the design must separately prove that intermediate reparse
points cannot redirect traversal, and that the initial trusted root handle is
established without following an untrusted ancestor.

Do not assume that a flag combination is safe merely because each flag exists.
Use only combinations whose behavior is documented and validated on the
supported Windows versions/filesystems. If that proof is unavailable, keep the
backend disabled.

## Candidate implementation boundary

A future native backend may be evaluated around:

1. Establishing a trusted root directory handle and inspecting the opened
   handle, not trusting a path string alone.
2. Opening one path component at a time relative to the current directory
   handle, retaining the handle chain during each operation.
3. Opening components in a mode that permits inspection of the object itself,
   rejecting every reparse point (including junctions and mount points).
4. Verifying the final handle is a regular disk file before reading.
5. Creating a final leaf with an exclusive create disposition relative to the
   verified parent handle.
6. Closing all handles reliably and preserving the existing byte/path limits.

This is a research boundary, not a claim that the implementation is complete.
A native API wrapper must correctly define Windows structures, NTSTATUS
handling, handle ownership, and supported filesystem behavior. Avoid
hand-written ctypes declarations until they have focused ABI tests.

## Mandatory proof before release

- Test root initialization with reparse points in every ancestor position.
- Test each component type: ordinary directory, symbolic link, junction,
  mount point, and unknown reparse tag.
- Test replacement races while walking components.
- Test final-leaf reparse points and exclusive creation races.
- Test NTFS and any additional filesystem explicitly claimed as supported.
- Verify file type and reparse status using the opened handle.
- Verify every failure path closes all handles.
- Run the full test matrix on actual Windows runners.

## References

- Microsoft Learn, CreateFileW:
  https://learn.microsoft.com/en-us/windows/desktop/api/fileapi/nf-fileapi-createfilew
- Microsoft Learn, NtCreateFile (user mode):
  https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntcreatefile
- Microsoft Learn, Reparse Point Operations:
  https://learn.microsoft.com/en-us/windows/win32/fileio/reparse-point-operations

The references explain API behavior; they are not a substitute for the
security tests above.
