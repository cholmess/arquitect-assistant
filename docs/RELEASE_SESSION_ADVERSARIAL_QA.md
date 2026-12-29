# Independent transient handoff adversarial QA

Baseline `8bd9843`. Reproduced three fail-open behaviors directly against the baseline (the three focused adversarial frontend tests failed before correction):

1. A project-scoped release session lived above the project route and accepted a late handoff after that project had been archived in local storage.
2. A pending evidence file hash committed to persisted project metadata even after navigation unmounted the workspace.
3. A delayed file selected in one dossier was attributed to a replacement dossier with the same project ID/item/revision but a different creation timestamp.

The correction scopes transient handoff to the validated selected active dossier. For persisted v1, provider-level storage checks run synchronously before/after every ticket operation, and a global storage listener spans all release routes. Ordinary monotonic same-project history/metadata edits retain exact selected files and update the project name. Selection/identity divergence, archive/restore transitions (including quick archive followed by restore), delete, corrupt/missing storage, or conflict close or invalidate the session. The provider fails closed on external historical writes for a deliberate memory-only scope. The workspace UI additionally disables starting project handoff while persistence is off or conflicted, because navigating away would discard unsaved component-local changes; it warns explicitly and guards workflow links. Manual and synthetic tools remain available. Manual and synthetic tools remain usable without a project session. No automatic proof of relationship between selected source files and a current checklist revision is asserted.

The dossier attachment callback now requires the exact expected current dossier and project identity, a mounted active workspace, and successful strict persistence (or deliberate conflict-free memory-only mode). The receipt dialog retains its original target item and dossier basis, so a same-revision scope change cannot silently reassign the receipt. The project dashboard key includes creation timestamp. Files remain metadata-only in the dossier; receipt inspection still neither approves nor verifies original artifacts.

Additive v2 provider mode receives an exact observed raw v2 key from the replay-validated workspace controller. It uses that raw value, not historical v1 storage, for synchronous ticket checks. A same-tab controller may refresh only the valid selected project with monotonic history and exact current v2 raw; external v2 change invalidates, old v1 historical changes cannot silently alter v2 scope. The provider is not itself a v2 verifier or storage controller. Existing v1 project sessions invalidate on activation of v2. No server v2 endpoint enabled.

## Actual local Chromium smoke

```sh
cd frontend
CI=true npm run build
cd ..
CHROMIUM_PATH=/path/to/chromium python scripts/smoke_release_session_adversarial.py
```

Uses real built SPA, real FastAPI main/issue-gate worker and bundled synthetic files, localhost only. Passed:

- Exact actual backend gate JSON SHA retained across a legitimate same-project name edit in a different tab while the first tab is off the workspace route.
- Delayed actual second gate response (backend actually returns 200) cannot publish after another tab archives the source project; restoration does not revive the session.
- Actual browser SHA computation paused after digest: leaving the project route before release cannot append evidence metadata to persisted dossier.
- Explicit memory opt-out blocks project-scoped handoff; manual workflow stays available, and external historical writes never create scope.

Focused frontend tests cover exact receipt scope change, same-ID project replacement, unmount, stale ticket, ordinary metadata append, archive/restore, memory opt-out, v2 raw refresh and invalidation. No authenticated professional identity, real source-document approval, production deployment, or concurrency claim for uncooperative older clients.
