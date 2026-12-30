# Local historical/current mixed native **review package** (experimental)

The exact typed mixed native archive is not an ordinary direct-IFC reissue
input. Even when selected geometry on a paired sheet is unchanged, previous
DXF entities carry the previous source SHA and must not be claimed as current.
This separate review-only format makes an explicitly chosen historical
reference visible beside independently verified current artifacts. It **does
not** assemble a full current issue, update a source, authenticate project
identity, perform a reissue, retire a view, or grant permission/approval.

The existing local **Comparar revisiones de dos planes mixtos exactos**
panel can now download the exact pairing JSON used in the independently
verified comparison (`pares-revision-vistas.json`) alongside the report.
The same exact pairs, all original six records per side and each original
native ZIP/receipt are the input for the separate trusted CLI. Incomplete
pairs can be compared but are not a complete review-package scope. The
portal only hands off the comparison and pairing; it does not choose origins,
read emitted archives in this step, or execute/export the review package.
Changing originals, pairs or frame invalidates both downloads.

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

## Trusted local operator CLI (separate commands)

Use `scripts/mixed_historical_current_review.py` on a trusted Linux host with
the existing offline workers. Specify each of the sixteen named input files
(two sets of original source, inventory, declaration, template, recipe,
plan, archive, receipt) and the pairing/request files explicitly. Even
byte-identical copied templates must be distinct regular files; aliases,
symlinks, hardlinks, non-regular files and ascending parent segments are
refused. The comparison family and original-input aggregate limits are
preflighted before *any* file read, in addition to the aggregate operation
limit. The exact source/template basenames must match the original plans.
No file locations are taken from JSON. Each command needs current explicit
`--authorize-original-read`; a previous confirmation is not file permission.

Example with the exact synthetic A/B bundle directory layout produced by
`verify_office_floor_revision.py` and a separately authored request file
containing explicit origin choices. The optional `request` command creates
that exact v1 JSON without requiring hand-authored hashes. It reads only
the five explicitly named pairing/archive/receipt files, enforces their
individual and combined bounds, and requires one explicit origin for
every pair in the supplied pairing order. Nothing is selected by default.
This is raw pinning and pairing syntax/order validation only: no source,
archive, receipt, pairing coverage, eligibility, signer or approval
verification. The separate plan performs the independent original replay.
Use the actual downloaded pairing bytes, not a manually reconstructed copy.

```bash
ROOT=/trusted/new-AB-QA
timeout -k 5s 900s python scripts/mixed_historical_current_review.py request \
  --pairing "$ROOT/pairing.json" \
  --prior-archive "$ROOT/prior/native-demo.zip" \
  --prior-receipt "$ROOT/prior/native-demo-receipt.json" \
  --current-archive "$ROOT/current/native-demo.zip" \
  --current-receipt "$ROOT/current/native-demo-receipt.json" \
  --origin AR AR HISTORICAL --origin EL EL CURRENT --origin EQ EQ HISTORICAL \
  --authorize-original-read --output /trusted/explicit-request.json
```

The origins above are only the explicit fictional example, not advice for
real projects. Inspect the unconfirmed request before using it in a
separate plan command:

```bash
ROOT=/trusted/new-AB-QA
ARGS=()
for side in prior current; do
  ARGS+=(--"$side"-source "$ROOT/$side/demo-patio-floor.ifc"
         --"$side"-inventory "$ROOT/$side/inventory.json"
         --"$side"-declaration "$ROOT/$side/declaration.json"
         --"$side"-template "$ROOT/$side/demo-patio-paper.dxf"
         --"$side"-recipe "$ROOT/$side/recipe.json"
         --"$side"-plan "$ROOT/$side/plan.json"
         --"$side"-archive "$ROOT/$side/native-demo.zip"
         --"$side"-receipt "$ROOT/$side/native-demo-receipt.json")
done
ARGS+=(--pairing "$ROOT/pairing.json" --request /trusted/explicit-request.json
       --authorize-original-read)
timeout -k 5s 900s python scripts/mixed_historical_current_review.py plan \
  "${ARGS[@]}" --output /trusted/new-review-plan.json
```

Review the actual saved plan, all origin decisions, historical abstention
reasons, and per-member source/plan/archive/receipt pins. For a compact
local console review without opening raw JSON, explicitly read only the
saved plan:

```bash
python scripts/mixed_historical_current_review.py inspect-plan \
  --review-plan /trusted/new-review-plan.json --authorize-original-read
```

This prints the exact raw plan SHA-256, declared counts, origin pairs,
scope/historical reasons, selected counts, context/presentation changes,
sheet revisions, and member hashes. It checks canonical JSON, self-digest
and basic structural consistency, not original-source or artifact
eligibility. It does not contact workers, read paths embedded in the plan,
write any files, or authenticate the document. A declared blocked plan
prints no confirmation. An unblocked plan displays the *declared* token
only; independent original replay still occurs in export and verify. For the synthetic
Patio example, the request decisions are separately declared in exact
pairing order: AR HISTORICAL, EL CURRENT, EQ HISTORICAL. A blocked plan is
only a diagnostic; it does not print a confirmation, and cannot export.

Only after explicit documentary plan review, enter the exact displayed
confirmation SHA-256 in a **separate** command (the placeholder is not a
valid token; there is no automatic plan-to-confirm step):

```bash
timeout -k 5s 900s python scripts/mixed_historical_current_review.py export \
  "${ARGS[@]}" --review-plan /trusted/new-review-plan.json \
  --confirm REVIEWED_EXACT_SHA256 --output /trusted/new-review.zip
```

Independently re-read the exported review package against both original
source bundles and the exact reviewed plan, with the same explicit token:

```bash
timeout -k 5s 900s python scripts/mixed_historical_current_review.py verify \
  "${ARGS[@]}" --review-plan /trusted/new-review-plan.json \
  --confirm REVIEWED_EXACT_SHA256 --review-package /trusted/new-review.zip \
  --output /trusted/new-review-receipt.json
```

Each command runs with a bounded 3 GiB parent address space, 90 CPU seconds
and unchanged isolated worker limits. The recommended external Linux timeout
bounds the sequential multi-worker operation; large or unsupported inputs
may still abstain. Run in a new private trusted directory; no automatic
retry. Each output path must be absent; private 0600 atomic publication,
with original source and artifact files read only. An interrupted process
cannot publish a partial result; a forced kill may leave a private staging
file in the trusted destination directory. No remote service, paid
dependency, submission, issue or professional approval.

Actual local synthetic Patio CLI witness: separate plan 9.53s, confirmed
export 9.10s and independent verify 8.99s produced exactly the earlier core
plan, package and receipt bytes. Changed EL historical plan blocked (9.45s);
attempted export refused, stale receipt request and missing read permission
produced no output. All 18 named original inputs remained byte-identical.
## Manual project receipt handoff (received only)

Keep the exact review ZIP, review receipt JSON, comparison, confirmed review plan,
original typed bundles, native ZIPs and origin receipts in your authorized local
folder. In an existing project checklist choose the intended requirement and
revision, then **Inspeccionar recibo JSON** and select only the exact
`mixed-native-historical-current-review-receipt/v1` JSON (not the review ZIP or
an origin native receipt). The receipt inspector checks the exact canonical raw
self-digest, declared scope, original pin consistency, the paired CURRENT and
HISTORICAL member list, counts, and possible stored ZIP length. It does **not**
open any source, archive, native artifact, comparison or plan, independently
verify historical eligibility, or authenticate source or project revision.

The selected target is not encoded or authenticated by that receipt. Explicitly
check **Declaro que este recibo corresponde al proyecto, requisito y revisión
elegidos** after contrasting your files, then choose **Adjuntar como recibido**.
A changed selection, project, requirement or revision needs a fresh declaration.
The dossier retains only receipt file metadata and exact SHA-256 and adds a
received-evidence event. It does not mark applicability, review, approval or
submission automatically. V1 and local V2 share this received-only behavior;
no historical member is relabeled as actual current source bytes, and no full
current issue is claimed.
