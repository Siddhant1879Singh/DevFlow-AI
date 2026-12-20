# DevFlow AI — Security Threat Model

## Trust Boundaries
1. **Browser <-> API**: Authenticated via signed JWT access tokens (`Authorization: Bearer`). Passwords hashed with PBKDF2/bcrypt via standard crypto. API keys encrypted with Fernet at rest and masked in all responses (`sk-...abcd`).
2. **Untrusted Repository Content**: Source code, READMEs, comments, commit messages, and issue descriptions are treated as untrusted data. Prompts wrap repository content in explicit delimiter tags with system instructions preventing instruction override.
3. **Agent <-> Filesystem**: All file tools enforce strict path resolution inside the task's dedicated workspace directory. Symlink escapes, `..` traversal, `.git` internal writes, and modifications outside the workspace are rejected deterministically.
4. **Agent <-> Code Execution**: Execution policies are deterministic (never decided by an LLM). Shell commands are checked against an allowlist of safe build/test/lint executables and blocked patterns (shell chaining to arbitrary binaries, network fetchers, privilege escalation, credential reads).
5. **API <-> Sandbox**: In Docker mode, containers run with `--network none`, CPU/memory/PID limits, non-root user, stripped environment variables (no LLM keys, no DB URL, no GitHub token), no Docker socket mount, and hard execution timeout.
6. **API <-> GitHub**: Least-privilege token/OAuth scope. Protected default branches cannot be pushed to or merged by the agent. PR creation requires explicit human approval.

## Non-Negotiable Mitigations
- Zero plaintext secret logging (`observability/logging.py` redacts secret keys).
- Request body size limits and rate limiting middleware on API endpoints.
- Audit log table records logins, key updates, task submissions, plan/final approvals, rejections, waivers, and PR creations.
- Critical code review findings deterministically block automatic completion unless explicitly waived with a documented reason by an authorized user.
