# Exact-source space membership worklist (experimental, local)

Before attempting a large specialty draft, an operator may need to understand
which authored spaces actually carry the model's elements. The existing
storey catalog reports aggregate counts per level, not the individual space
identities, their explicit direct membership or reasons why other elements
cannot be safely attributed to a level. This is an inspection step, not a
new drawing scope or a replacement for the existing geometry validation.

```bash
python scripts/space_membership_worklist.py local-source.ifc \
  --source-sha256 <sha256-of-exact-source> --output new-worklist.json
```

* The local bounded worker independently parses the supplied STEP source,
  validates its exact hash and lexical STEP population, and applies the
  existing dedicated IFC catalog/aggregate ancestry policy. Same 96 MiB
  source, 10,000 element and relationship limits; additional 2,000 spaces,
  20,000 unresolved relationship references and 2 MiB report cap. Worker
  resource limits 3 GiB virtual memory, 45 s CPU/50 s wall; exclusive existing
  IFC kernel slot. No source persistence or network.
* CLI accepts bounded regular input files only (no symlinks/FIFOs), writes
  a new private 0600 output exclusively, without replacing existing paths.
* Every authored space, even empty or unbound, has its own STEP/GUID,
  literal name/long name, unique identity flag and explicit ancestry outcome.
  Direct eligible members carry STEP/GUID/class, exact containment
  relationship and declaration of whether an IFC Representation exists.
  Storey-direct elements are separate, never attributed to a room.
  Nested spaces retain their own direct members; their parents do not
  silently inherit them. The terminal storey lists exact space references.
* Every nonopening element is accounted exactly once in an eligible space,
  directly on a valid storey, or unresolved with actual source containment
  declarations and a reason. The model-scope counters include duplicate
  declarations and distinguish a single missing target from no declaration.
  Duplicate or ambiguous relationships, GUIDs,
  cycles and unsupported ancestry do not become guessed memberships.
  The inherited dedicated unit policy may refuse otherwise readable IFC;
  this deliberately does not expand the geometry service eligibility scope.
* Report SHA is a deterministic self-digest; the original source is needed
  to reproduce it. Representation presence is not geometry validity,
  printed visibility, system/discipline identification or completeness.
  No authored room is inferred from name, elevation, proximity or geometry.
  No source authentication, engineering validation, professional approval,
  automatic selection, document generation, or carry-forward.

## Exact-source holdouts

Only aggregate metrics are committed. Original licensed bytes are not
redistributed. The independent inverse-relationship oracle in
`scripts/benchmark_space_membership.py` checks all source memberships and
space ancestry paths against actual STEP/GUID relationships, separately from
the extraction worker, and independently checks unresolved containment
declarations. It does not validate geometry.

* buildingSMART International BSI (2020) Medical-Dental Test Files,
  [pinned source directory](https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/9246c02f479e39f928ce11545f89c9b53023a932/IFC%202.3.0.1%20%28IFC%202x3%29/Medical-Dental%20Clinic),
  **CC BY 4.0**, electrical model (redacted real-building/simulated
  consultant data), 6,800,204 bytes, SHA in aggregate. 266 authored spaces,
  256 populated; all 2,118 nonopening elements independently accounted:
  2,089 space members, 29 direct-storey. Level 2 has 922 space-contained
  plus 14 direct-storey elements. Largest space has 63 members.
  This gives an operator actionable evidence of authored room distribution
  before the existing full-level 936-element draft. It is not a measured
  time saving or proof that a room-only future draft is appropriate.
* OpeningDesign Aalseth Residence, entire project team, **CC BY-SA 4.0**,
  [license/attribution](https://github.com/OpeningDesign/Aalseth_Residence/blob/master/README.md),
  [version A](https://github.com/OpeningDesign/Aalseth_Residence/tree/b39c36248d0c167eaf014ea25ca3af12ad074e17)
  / [version B](https://github.com/OpeningDesign/Aalseth_Residence/tree/70e393fddbe19b5e1679150c99327367d3f7b48c).
  Both have zero authored IfcSpace; 471 nonopening elements each have no
  direct containment declaration. A: 581 eligible direct-storey members,
  B: 650. No room assignment generated. Scope can be materially incomplete
  even when source geometry exists. These are not reports of missing
  physical objects, creation/deletion or independent ground truth.

See `scripts/benchmark_results/space_membership_worklist.json` for exact
hashes, bounds, independent verification counts and timings. No stage
requires product deployment, cap raise, private source publication or
automatic acceptance.
