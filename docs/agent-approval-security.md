# Agent Mode approval tokens

The approval manager uses an atomic `ApprovalStore` interface. The included
`InMemoryApprovalStore` is a process-local reference implementation, not a
production persistence service.

## What an approval is bound to

A one-use token is bound to all of the following:

- task ID;
- plan step ID;
- exact tool name;
- SHA-256 digest of canonicalized JSON arguments;
- authenticated user ID from trusted server-side authentication.

Tokens expire after a short configurable lifetime (five minutes by default),
are consumed once, and are discarded on mismatch or expiry. Pending approvals
are capacity-limited. Argument data is restricted to bounded JSON-compatible
values before hashing.

## Storage contract

- `issue` must prune expired records, enforce capacity, and insert atomically.
- `consume` must delete-and-return atomically; concurrent workers must have
  exactly one winner for a token.
- Expiry uses Unix timestamps so deadlines remain meaningful across restarts
  and workers.
- Store implementations must remain private to trusted server-side code and
  must never log raw tokens.

See [the approval storage contract](agent-approval-store-contract.md).

## Required integration boundary

- Only trusted application/backend code may call `issue_approval`, and only
  after showing the user the exact action and receiving confirmation.
- Never expose approval issuance, the approval vault, authenticated user IDs,
  or raw approval tokens to the planner/model as tools or prompt content.
- Obtain the user ID from the authenticated server session; never accept it
  from model output or a client-supplied arbitrary field.
- Show the exact destination, content, and consequences of an external action
  immediately before confirmation.
- Do not reuse a token after changing the plan, step, tool, arguments, task,
  or user.

## Current limitations

The default store remains in process memory. Restarting the process invalidates
its tokens, and multiple application workers do not share approvals. No Redis,
SQL, filesystem, or cloud persistence adapter is implemented. The repository
still has no authenticated application server or consent UI, so this work does
not make external actions production-ready. Each external tool still needs
its own validation and least-privilege policy.
