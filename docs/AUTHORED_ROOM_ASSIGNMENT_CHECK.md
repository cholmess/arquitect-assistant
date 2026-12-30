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

## Fictional author-issued correction and reread

The focused repeat test simulates a separate author issuing a corrected
specialty IFC. In the known fixture, selected fixture STEP 38
(`IfcLightFixture`) initially belongs to the different authored room STEP
37 through relationship STEP 49. The fixture author explicitly moves
that occurrence from relationship STEP 49's member list into the existing
expected room STEP 35's relationship STEP 43. Both relationship identities
and the selected occurrence's GUID/STEP/class remain unchanged.

The test reparses the genuine revised IFC: all 46 STEP entity identities
are preserved and **only STEP 43 and STEP 49 records differ**; all other
entity records, including geometry/placement declarations, are identical
in this fixture. This is record-level containment evidence, not a
general guarantee of physical placement or rendering/geometry equivalence.
The checker writes neither version, makes no proposal, and never performs
the correction. The original source bytes and report remain intact.

- Before: one declared match, one different authored room, one direct
  storey/no-direct-room observation, one ambiguous-GUID abstention.
- Applying the old declaration to the revised IFC fails exact SHA-256/byte
  admission, with no automatic reuse or adoption.
- After a fresh operator-declared exact source/worklist pin and explicit
  reconfirmation of the same room pairs and occurrence identities: two
  declared matches, with the other three selected result rows identical
  (the original match and both abstentions). Report/declaration digests
  change, mapping/requirement and architecture pins do not. Both reports
  reproduce exactly against their own original bytes and remain
  `human_documentary_review_required`.

In one exact synthetic replay, the before report SHA-256 was
`420223956f2f04d76917d57cef01fccb9f1c48b90cd7815ec46076b1045a7596`,
and the corrected report SHA-256 was
`af6d0b43db3aee6022f7b4d7bfeccc5978384046258da40f8aff1f4075b99511`.
Separate fixture authoring may serialize IFC member lists in a different
order; the replay claim is deterministic for each exact pinned input and
declaration, not cross-serialization equivalence or authenticated authorship.
