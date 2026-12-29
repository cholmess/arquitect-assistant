# Optional server workspace: independent adversarial QA

The original b1a42a8 prototype reproduced six fail-open behaviors:

- An omitted baseline template row could be stored and exported, even though the reviewed browser's deterministic replay would refuse it.
- Replacing the database path with a different valid empty SQLite file caused the running store to accept version zero again.
- A symlink ancestor above the immediate private leaf directory was accepted.
- Foreign browser Origin and an encoded alias of the canonical workspace path were accepted with a valid bearer.
- Strict JSON accepted exponential float overflow as infinity.
- Authorized streaming requests had no wall-clock body-read bound, permitting indefinite slot occupation.

The backend remains **off and unmounted by default**. The QA patch adds deterministic Python replay against seed data generated from the actual reviewed JavaScript model (parity generator/test), ancestor and regular/hardlink ownership checks, database device/inode pinning for the running service, safe rollback-journal sidecar checks/no WAL, strict JSON depth/float validation, canonical ASCII path/no query and same-origin HTTPS browser checks, narrow header policy, and a 45s authorized streaming timeout. Bad canonical credentials never load configuration. Unauthorized/misconfigured responses remain generic; valid authorization plus storage corruption returns a generic storage error. Tests exercise stale/corrupt/replaced DB, sidecar symlink, concurrent CAS and no partial write, token encoding, cross-workspace and read-only rights, duplicate headers/keys, origin and proxy scheme, body timeout/gate recovery, and the actual JS fixture/seed parity.

Important boundaries: a permissive inherited CORS middleware may still answer preflight, but the actual request rejects a foreign Origin; nonbrowser clients can spoof or omit Origin, so bearer authorization is still the authority. The application trusts its correctly configured ASGI TLS scheme; the router cannot independently authenticate a proxy. Trusted host/forwarded-header configuration, logging redaction, vault/token rotation, CSRF/CORS deployment review, host-level permissions, recovery/retention and encryption remain operator obligations. Inode pinning does not protect against a compromised service account/root, arbitrary rewriting of SQLite or intentional backup restoration across restarts. Replay proves consistency of a declared history, not identity, actual source evidence or approval; a coherently fabricated history still passes as explicitly self-reported metadata. No source file upload or storage is added.
