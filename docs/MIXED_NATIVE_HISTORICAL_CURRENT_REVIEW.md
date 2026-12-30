# Local historical/current mixed native **review package** (experimental)

The exact typed mixed native archive is not an ordinary direct-IFC reissue
input. Even when selected geometry on a paired sheet is unchanged, previous
DXF entities carry the previous source SHA and must not be claimed as current.
This separate review-only format makes an explicitly chosen historical
reference visible beside independently verified current artifacts. It **does
not** assemble a full current issue, update a source, authenticate project
identity, perform a reissue, retire a view, or grant permission/approval.

## Bounded pure local contract

`app.core.mixed_historical_current_review` has three operations:
`plan(prior,current,pairing_raw,request_raw)` (read-only);
`export(prior,current,pairing_raw,request_raw,plan_raw,confirmation)`;
`verify_review(prior,current,pairing_raw,request_raw,plan_raw,confirmation,archive)`.
The last returns an independent verification receipt. This is a trusted
local core prototype, not a web/remote/API/portal route or a storage service.
Run with the existing bounded native worker environment and an outer local
resource/time guard; no new capacity guarantee.

Each prior/current bundle is the existing six exact byte records of
`mixed_plan_revision` (`source,inventory,declaration,template,recipe,plan`,
and their explicit `source_name,template_name`) plus exact original `archive`
and independently generated `receipt` bytes. The original pairing v1 is
supplied separately with prior/current plan byte identities. Input caps use
the existing combined 64 MiB comparator limit plus 2×48 MiB native archives,
2×128 KiB receipts and a 32 KiB request cap; per-input caps remain unchanged.
The plan cap is 512 KiB; manifest cap 768 KiB; stored output ZIP cap 48 MiB
(including overhead). No cap raised.

Request `mixed-native-historical-current-review-request/v1` contains exact
`pairing_raw,prior_archive_raw,current_archive_raw,prior_receipt_raw,
current_receipt_raw` each `{bytes,sha256}`, and ordered `decisions`. Every
decision is exactly `{prior_view_id,current_view_id,origin}` where origin is
`CURRENT` or `HISTORICAL`. v1 requires **complete** one-to-one pairing of every
prior and current view and exactly one explicit origin choice per pair, in
pairing order. No unpaired additions or retirement hidden in output. No
implicit fallback from historical to current.

Before offering a plan, the native verifier independently replays each
exact source/plan and actual archive and requires supplied receipt bytes
equal to its verified receipt. The existing mixed comparator independently
replays both typed plans and declared pairings; no fuzzy matching or presumed
alignment. A historical reference choice requires comparable selected scope,
all selected occurrences emitted and same observed exact GUID/class
endpoint multiset, literal label evidence identical (including anchor and
height), equal presentation/titleblock/metadata/paths, complete equal ordered
context pairing and recursively equal relevant context observations. Any
unsupported/unequal context or cycle conservatively blocks historical
eligibility. No omitted/missing/one-sided occurrence qualifies. This is
partial selected evidence, **not** whole-sheet or outside-scope equivalence.
An explicitly chosen CURRENT may be used for a changed or scope-abstained
pair only from its independently verified current original bundle. Scope
abstention remains visible as such; never inferred historical compatibility.

Plan `mixed-native-historical-current-review-plan/v1` shows origin choices,
eligibility/reasons, selected counts, scope/context/presentation observations,
comparison hash and original input pins. Any incompatible historical choice
blocks the entire proposed package: no planned origins or copy members.
Otherwise each planned member has explicit origin and original native ZIP
path, byte count/hash, exact original source, plan, archive and receipt pins.
No automatic selection. Only an exact unblocked plan and confirmation
digest accepted by the subsequent export operation can produce bytes.

Export recomputes **all** exact inputs and plan first. It copies pairs
byte-for-byte, as `historical/views/...` or `current/views/...`, adding only
a `review-manifest.json` of schema
`mixed-native-historical-current-review-package/v1` with full exact review
plan and digest. No raw IFC/template/original whole archive added. Exact
original artifact XDATA and PDF bytes stay untouched. Strict deterministic
stored ZIP, regular members only, original sizes and CRC, contiguous local
records, bounded central directory, no hidden/trailing/duplicate/extra,
encrypted or compressed parts. Export reads back the actual package.

`verify_review` independently replays both supplied original source bundles,
archives/receipts, comparison and confirmed plan again, then re-reads every
actual review member and exact manifest against selected originals and
reproduces the deterministic review ZIP envelope byte-for-byte. A stale
or rehashed altered choice, member, manifest or original receipt is not
accepted. Verification receipt
`mixed-native-historical-current-review-receipt/v1` contains original origin
pins and selected member pin list, explicit false current-issue/reissue/
source-replacement/retirement/authentication/approval/submission flags.
It cannot authenticate an external signer or confirm a real project revision.

## Actual fictional Patio Norte A/B witness

Use the original exact synthetic A/B verified archives and plan bundles from
`verify_office_floor_revision.py`. Explicit choices: AR and EQ HISTORICAL,
EL CURRENT. No actual site, functional design or engineering claims.

One local experiment produced ready plan (8.80 s), confirmed exact export
(8.84 s), independent source/receipt/comparison and package replay (8.96 s).
The package contained exactly six original artifact members:
four prior A artifacts explicitly HISTORICAL, and two current B artifacts
explicitly CURRENT. All original member bytes and per-origin source/plan/
archive/receipt hashes matched. No historical member was promoted to B.
Stored ZIP was 184,249 bytes; verification receipt 9,094 bytes. Choosing
changed EL HISTORICAL instead yielded explicit endpoint, label and
presentation reasons, zero planned members, and export refusal.
Total including the negative replay: 36.05 s; minimum observed available
host memory 3,314 MiB. No prior/current issue or professional approval.
