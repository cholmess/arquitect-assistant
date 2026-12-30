# Local cross-source authored room-assignment check

This experimental read-only tool compares an operator's explicit expected
architecture-to-specialty room pairing with the unique direct authored
containment of selected specialty occurrences in their exact original IFC.
It is not an IFC geometry worker, location check, coordinate transform,
design review, compliance check, completeness assertion, or approval.

## Explicit input contract

Use two distinct ordinary IFC files, at most 16 MiB each. Obtain their
metadata-only membership worklists with the existing
`app.core.space_membership_worklist.read(filename, bytes, sha256)` local
worker (see [worklist contract](IFC_SPACE_MEMBERSHIP_WORKLIST.md)). Pin the
exact filename, byte count, source SHA-256 and `worklist_sha256` in a JSON
declaration with these exact keys:

- `schema: "cross-source-authored-room-check/v1"`
- `sources`: exactly `architecture` and `specialty`, each with
  `name`, `bytes`, `sha256`, `worklist_sha256`.
- `room_pairs`: 1–100 operator-declared one-to-one pairs. Each has
  `pair_id`, `architecture_room`, `specialty_room`; both room identity
  objects contain exactly `step_id`, `guid`, `type: "IfcSpace"` copied
  from the exact source-local worklist. Both need unique valid GUIDs and
  unique explicit ancestry to a guarded storey. Never select by name.
- `requirements`: 1–100 rows, each with `requirement_id`,
  `specialty_occurrence` (exact `step_id`, `guid`, `type`), and
  `expected_pair_id` (literal reference to an explicit room pair).

Do not infer or auto-populate the correspondence between rooms. The
operator decides which architecture and specialty room identities should
correspond and which exact occurrences are expected there.

Use the local check with explicitly chosen original paths:

```sh
python scripts/authored_room_assignment_check.py \
  --declaration check.json --architecture arch.ifc --specialty elec.ifc
```

The tool rereads both exact inputs using the existing bounded membership
worker and checks the expected worklist hashes; it does not accept
caller-supplied worklist contents. The script prints a deterministic
canonical JSON witness, with no writes to source or destination files.
Its exit 0 is a completed documentary check, not approval. Invalid
declarations, changed source hashes, ambiguous/stale room pair identities,
missing/cyclic/competing room ancestry or incomplete worklists are refused.

## Result semantics

| Row status | Exact meaning |
|---|---|
| `authored_room_matches_declared_pair` | Selected occurrence has unique direct authored membership in the explicitly expected specialty room. |
| `authored_room_differs_from_declared_pair` | Selected occurrence has unique direct authored membership in a different exact specialty room. An AR counterpart is reported only if explicitly mapped. |
| `no_direct_room_observed` | Unique authored direct **storey** target, not room membership or a physical-location conclusion. |
| `authored_membership_unverified` | Missing, ambiguous, unsupported or otherwise unresolved authored containment; no inferred target. |
| `occurrence_identity_unverified` | No exact selected STEP/GUID/class identity or a non-unique occurrence GUID; no inferred target. |

The report retains the literal declaration raw-byte hash, separate canonical
room-pair and requirement hashes, exact source/worklist pins, mapped room
and ancestry evidence, each selected occurrence's unique authored
relationship or unresolved declaration evidence, counts and a deterministic
report digest. The status is always `human_documentary_review_required`.
It creates no change proposals and never mutates the originals.

Validation uses wholly fictional same-name independently authored AR/EL
rooms, exact known direct memberships, a storey-only occurrence, duplicate
GUID, missing relationship, competing relations, conflicting and cyclic
ancestry, altered pins, forged partial worklist, stale identities and
explicitly unmapped observed room. No physical positioning or inferred
room alignment is tested or claimed.
