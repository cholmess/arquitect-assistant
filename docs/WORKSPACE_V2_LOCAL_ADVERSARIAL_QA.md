# Independent actual local v2 migration / rollback QA

Baseline `1931bcb16d3c2fb0402f94a38cb49ceb92cc7f26`. Browser test uses synthetic v1/v2 projects and actual built SPA, real Chromium, localhost only. The production frontend build explicitly enables the optional **v1** server panel to test that v2 and stale legacy views do not activate it. No v2 server route or production deployment.

## Reproduce

```sh
cd frontend
REACT_APP_ENABLE_SERVER_WORKSPACE=true CI=true npm run build
cd ..
CHROMIUM_PATH=/path/to/chromium python scripts/smoke_workspace_v2_adversarial.py
# After both JS and Python replay prototypes are present:
python scripts/check_workspace_v2_corpus.py
```

The dual-runtime corpus script can also use `WORKSPACE_V2_PYTHON_ROOT` pointing to an independent reviewed backend checkout. It imports existing Python test fixture helpers and sends only synthetic canonical JSON into the real JS model loaded by Node. No live service requests.

## Actual browser scenarios

- V1 changes in another tab after the exact recovery backup was downloaded: activation stops and neither key is overwritten.
- Imported legacy milestone has exact repeated historical snapshots (same-millisecond reopen/re-review/resubmit), without session anchors. Activation cannot guess history. The user must explicitly keep the full backup and skip the ambiguous register; the exact v1 base and retail creation-route declaration survive.
- Stale v1 portfolio tab initially displays the opted-in remote v1 panel. Another tab activates v2; old panel unmounts, no server v2 option. This is a frontend incompatibility test, not a real remote-server mutation.
- **Actual simultaneous Web Locks**: test holds the browser's workspace lock, queues two independent candidate writes from two tabs, verifies two pending lock requests, releases. Exactly one project appears, the other tab reports conflict/read-only, all existing extensions remain exact.
- Rollback exports exact current base v1 envelope (including hash) without writing either key. Old v1 import missing newly created project is rejected; exact current v1 import preserves all v2 extensions. Independent old-v1 key write warns without merge; another tab's `localStorage.clear()` immediately marks v2 stale.
- Archive/restore retains exact extension records; archived project cannot add a dependency. Uploaded synthetic marker bytes do not appear in local/session storage, exact file SHA does. Typed delete rejects wrong name and removes only the named project's base/extension; unrelated project and extension remain byte-equivalent.
- **Actual Chromium localStorage quota exhaustion**: fill origin to its accepted limit via binary search, attempt larger v2 write. No new project visible/persisted and prior v1/v2 raw bytes unchanged. Removing the synthetic filler permits explicit retry and successful commit.
- Invalid stored v2 beside valid v1: blocks startup, offers exact unvalidated raw export, never falls back or changes v1.
- Browser with Web Locks intentionally absent: v2 remains read-only, exact export works.

The additional independent dual-runtime corpus matched 15/15 cases, including the fixed two-milestone identical-inner-hash cursor collision, same-ms reopen freshness, rehashed bad anchor, unknown/cyclic dependencies, early confirmation, missing/future/boolean legacy witness, unknown discard, unsafe metadata, reserved ID, duplicate extension and re-anchored stale submission. Valid cases compare full canonical derived objects.

No new false pass reproduced on this baseline. These are bounded synthetic local tests. Web Locks serialize cooperating same-origin current clients, not hostile extensions, old uncooperative builds, browser storage corruption, user clearing data, or exact production deployment configuration. V2 remote persistence remains disabled; hashes are not identity or professional approval.
