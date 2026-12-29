# Standalone full documentary contract reissue (local prototype)

The existing standalone `draft-contract/v1` compiler produces full initial
ZIPs and selective **delta ZIPs**. The existing IFC anchor `issue_assembly`
and native-template `project_reissue` formats are different and do not
assemble these standalone contract ZIPs. This explicit local experiment
creates the full current documentary package while preserving old unchanged
artifacts verbatim, with their visible previous revisions and origins.

Use unchanged initial generated ZIP or this exact full **v2** archive as predecessor,
current standalone contract JSON, and actual existing `/contract/regenerate`
delta ZIP for declared current revision. No source-bound/hybrid contract,
CAD template, arbitrary imported plans, inferred design, or underlying IFC
generation is admitted by this prototype.

```sh
python scripts/contract_full_reissue.py preview previous.zip current-contract.json delta.zip --output preview.json
# Read exact preview and explicitly decide any removed scope.
python scripts/contract_full_reissue.py export previous.zip current-contract.json delta.zip \
  --confirm <confirmation_sha256_from_preview> --output full-current.zip
```

If a prior sheet is absent from the current explicit contract, preview flags
`retired_review_required`; `can_export` is false until the operator supplies
a JSON array **exactly** matching reviewed sheet identities, e.g.
`[["L2","otra"]]`, by `--retire reviewed-removed.json` in both new preview
and export. Prior/delta artifacts and contract bytes remain unchanged.
No prior files deleted; retired sheets absent only from the explicitly
confirmed new full current archive. Unknown or incomplete retirement,
different prior/delta exact ZIP SHA, changed current contract/frame or stale
confirmation require new explicit preview. This is not an issued or
professional-approved package.

## Independent exact compiler replay and boundaries

- Bounded exact ZIP inventory: ordinary contiguous local records and
  central directory, exact CRC and bounded DEFLATE exhaustion; fixed safe
  names only, no duplicate/case-aliased, hidden, ZIP64, encrypted, symlink
  or extraneous entries. Existing 48 MiB/120 MiB expanded/72-sheet
  envelope, 2 MiB contract cap, max eight distinct active origin contracts.
- Independently reproduce prior initial contract/review and current delta
  manifest, operation/content signatures and file hashes. A rehashed CAD
  or PDF edit does not pass exact compiler replay.
- A known compiler serialization has narrowly nondeterministic metadata:
  DXF generation-clock date/time and valid generated UUIDv4 fingerprint/version GUID **header fields**; fixed TDU template values remain exact. Exactly two ezdxf timestamp dictionary entries retain their writer version and require valid UTC time. Unordered unique DXF
  `CLASSES` registry records (sort exact records, do not modify any).
  PDF final generated 16-byte trailer IDs can be hex or escaped literal
  bytes; normalize just those IDs. All other generated DXF/PDF bytes
  must compare exactly to independently regenerated expected artifacts.
  Actual supplied DXF and PDF also reopen independently without PDF repair/encryption. These exclusions never alter output bytes; they only permit replay
  comparison. This is conservative and compiler-version-specific;
  unfamiliar serialization, extra metadata, changed geometry/text/layers
  or other altered bytes abstain. No general CAD/PDF equivalence claimed.
- New full v2 archives contain current contract **and exact immediate baseline contract**, exact current assembly
  review+confirmation and manifest with prior/delta ZIP hashes, per-sheet
  signatures, artifact hashes, origin contract SHA/revision and explicit
  retired list. On later reopening, independently recompute the baseline-to-current sheet diff, exact action/retirement declarations and confirmation. Known prior revision labels (active origins and immediate baselines) cannot be reused for a new issue; explicitly use a new label to revert content. This is not a complete historical revision ledger. Full v1 prototype archives lacking baseline evidence are refused; supply original standalone initial package/rebuild a new issue, no silent migration. Active origin contract snapshots are retained only for
  active sheets, permitting repeat A→B→C without relabeling old bytes;
  verify each historical sheet against its actual origin contract and
  equal current content signature. Origin snapshots are authored
  contracts previously supplied, not external source files. More than
  eight active origins requires a fresh explicit full compiler package.
- Final package readback exact; existing core and API limits unchanged.
  Linux local CLI resource bounds (CPU/address-space), nonblocking regular inputs, no new network endpoint, no persistence of intermediate artifacts, exclusive private 0600 user-requested output only. No identity/authorship/professional approval,
  physical model truth, engineering design, CAD print or construction
  compliance inferred. Replay is not a signed previous issue: historical
  predecessor/delta references in a supplied full archive remain declared
  hashes; immediate baseline contract and active sheet replay verify declared actions and actual bytes against supplied contracts, not historical authenticity or authority. No original previous/delta archive is embedded or authenticated.

## Synthetic two-level all-ten-discipline full archive proof

Using actual existing declared compiler, one synthetic project, all ten
disciplines on two levels. Actual full current B ZIP: 20 sheets; 36 exact
retained prior artifact bytes + 4 exact supplied delta artifacts. C base
architecture change L1 only: 20 sheets; 20 exact unchanged L2 bytes +
20 exact delta artifacts. D explicit L2/otra retirement: 19 sheets,
38 exact preserved bytes, no regenerated drawing, prior archive intact.
Every full active sheet independently checked against actual origin
contract for DXF XDATA/layer/point/text and PDF path endpoint/label
evidence, not just matching file hashes. Legacy origin revisions preserved
2→3→3 active origin contracts. Full archive bytes (actual in-memory
outputs) independently match exact reference overlay; never persisted
these generated test drawings. Human timing/revenue/engineering not measured.

`python scripts/benchmark_full_contract_reissue.py` reproduces aggregate
`scripts/benchmark_results/full_contract_reissue_synthetic.json`.
Tests include real compiler packages, repeated full reissue and reviewed
retirement, stale confirmation/current delta mismatch, exact exclusive
output from separate CLI processes, rehashed changed DXF/PDF/false approval
refused and strict ZIP inventory. Further independent QA and owner workflow
validation before considering a product API/GUI.
