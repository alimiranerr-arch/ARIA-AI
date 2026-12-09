# Google identity registry boundary

`aria/auth/google_identity_store.py` is a local SQLite prototype for resolving
verified Google identities into internal ARIA user IDs.

- The stable key is the provider plus Google's `sub` claim.
- Email is stored as verified profile data, but is not unique and is never
  used to merge two accounts.
- Creating a new ARIA account requires the caller to explicitly pass
  `allow_signup=True`; the default denies signup.
- An existing provider subject resolves to its original internal user ID.

This is not a production identity service. It has no account recovery, explicit
linking/unlinking workflow, multi-instance database, consent UX, or deployment
hardening. Do not enable public signup or real user data collection until those
controls, privacy disclosures, and adult/legal review are complete.
