# Accounts

Layer: Access

Sign-up, login, recovery and tokens, in [`accounts.py`](../../backend/unsum/api/accounts.py), with the cryptography in [`security.py`](../../backend/unsum/security.py).

- Passwords and recovery codes are stored as Argon2 hashes. Sessions and tokens are long random strings, stored as SHA-256.
- A session lives in an HTTP-only cookie. An API token can read and never write.
- Recovery ends every session and every token, because whoever got in may have made one.

**Talks to:** [storage](storage.md), and the [guard](guard.md) for the visitor's address.

**How it fails:** ten wrong passwords in 15 minutes stop further tries, by email and by address. Unknown emails take
as long to refuse as wrong passwords. Losing both password and code loses the account, which is the cost of
[having no email](decisions/no-email.md).
