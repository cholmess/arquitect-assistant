# DWG interoperability: bounded falsification, not product support

**Decision:** keep office-native DXF + matching plotted PDF intake as the
supported narrow workflow. Do not automatically convert or edit DWG, and do
not market native visual fidelity or release-ready CAD from this experiment.

## Tool availability and isolated build

The installed FreeCAD Draft `importDWG.py` is a wrapper requiring external
ODA File Converter, LibreDWG or QCAD conversion. None of those executables
was installed; ezdxf is a DXF reader, not an independent DWG decoder. No paid
license, proprietary converter, unverified downloaded executable or system
installation was used.

Built [GNU LibreDWG 0.14](https://www.gnu.org/software/libredwg/) from versioned
[official HTTPS source](https://ftp.gnu.org/gnu/libredwg/libredwg-0.14.tar.gz),
21,755,478 bytes, SHA-256
`cb6ee0b078c6d9e0f09d66f1feac33ba6342df88ae544e9f9335fab475218351`.
The upstream GPL-3.0-or-later source and resulting executables stayed in an
isolated temporary work directory. The hash also matches the published
Homebrew formula; no distribution or license compatibility conclusion is
made. Build used 3 GiB virtual memory limit, 240-second wall timeout, 2 build
jobs, no global install. Conversion subprocesses capped at 20 CPU seconds,
30s wall, 2 GiB address space and 20 MiB output file limit. No remote service.

```sh
# In a separate, verified extracted GNU release source directory:
./configure --disable-bindings --disable-docs --disable-python --disable-Werror --disable-shared CFLAGS='-O0 -g0'
make -j2 -C src
make -j2 -C programs dwgread dwg2dxf dxf2dwg
# From this repository, using ezdxf already installed:
timeout -k 2s 100s python scripts/benchmark_dwg_interop.py /path/to/libredwg-0.14/programs
```

No converter code, binary or source/derivative CAD is committed. This is an
optional offline diagnostic, not a production dependency or service.

## Original synthetic paper-space and literal-field specimen

Self-authored synthetic R2000 DXF with two named paper layouts, two named
blocks, visible literal ATTRIBs, one hidden attribute definition, Spanish text,
a nonprinting layer, line/circle/polyline primitives and four viewport
records. Original fixture independent ezdxf audit: 0 errors, 0 fixes. The
same LibreDWG build encoded to DWG, decoded the DWG to JSON and converted to
a separate DXF. Both input files remained byte-identical. This is a same-tool
round trip, not native CAD-generated production validation.

One observed final run: original DXF
`3f06a4234214c4540db22ef9d93f92bc194a9ad719166eab2a1cfde27dbe8aa6`,
DWG `be3c9ecbeed2b7cbcbb5d0ac77efd1e7fa0f831e66b49574a7c8fdc581d878d3`,
output DXF `abd2ad227a9e6c49254f9eca747b30db79ac472a81a569d20e7f363189047814`.
Generated fixture bytes vary between runs due to CAD metadata. Both encode and
convert exited 0; warning/error text lines: encode 160 warnings, 1 error;
convert 11 warnings; native JSON decode 0 warnings. Independent DXF parser
reported duplicate handles and orphan ENDBLK, then 12 audit fixes (0 remaining
errors). It was not saved or repaired on disk. Even on the in-memory audited
copy, sampled facts differed:

| Sampled type | Exact original vs converted |
|---|---:|
| Named blocks, layout names | 2/2, 4/4 |
| Geometry primitives, text records | 4/4, 3/3 |
| Inserts, actual attached ATTRIB values/coordinates/flags | 3/3, 8/8 |
| Attribute definitions | 4/5 |
| Layers | 4/5 |
| Viewports | 0/4 |
| Paper settings (sample fields) | 3/3 |

Concrete changed facts: hidden ATTDEF `INTERNAL` flag 1 became 0;
`NO_PLOT` layer plot flag 0 became 1; all four viewport layers became empty
instead of `VIEWPORTS`; the two secondary viewport status values 2 became 1.
These are potentially consequential print/documentary changes despite process
success and matching literal attributes. No rendering or certified CAD reopen.

## Exact licensed public DWG holdout (not architectural)

Mechanical rack drawing from project [rxdtxd/rack3u](https://github.com/rxdtxd/rack3u),
README explicitly licenses CC BY-SA 3.0 and states the workflow is FreeCAD
DXF export followed by DraftSight editing and DWG export. Attribution to the
project author(s), source repository. Exact Git blobs:

- README `42487d6d29f0922322c9dd221588566ea71f2106`.
- [`rack3u.dwg`](https://github.com/rxdtxd/rack3u/blob/master/rack3u.dwg),
  `b407ed4a6b1318810849b83ea1cdda532006eeab`, 48,505 bytes, SHA-256
  `3d657b9cbebb4d3484005c4a83c4f89889c163b3a18370dbeeef06a7054867ff`.
- [`rack3u.dxf`](https://github.com/rxdtxd/rack3u/blob/master/rack3u.dxf),
  `8d4ffb32e19ae547e1ea5f9e2f8804a3be9256c0`, 79,004 bytes, SHA-256
  `e0de5e35d630296d125df85042dfe8592e26e8e46f6a4da49695367619be12a9`.

The reference DXF is not same-revision truth: author explicitly edited before
DWG export, and the supplied reference is AC1009 whereas derivative was AC1015.
Original DWG and reference bytes unchanged. Converted separate DXF SHA-256
`208e8ee6f39c1ff3276c5aa33d1bfaa873c3af04c1a5201bc99c855ccb40c69d`.
Native decode and conversion exit 0, zero warning/error lines (0.019s each in
final run); independent raw DXF parse against the same-library separately
extracted DWG JSON by handle matched these selected facts, tolerance 1e-7 in
raw coordinate units:

| Fact subset | Matched / sampled |
|---|---:|
| LWPOLYLINE vertex XY, bulges and closure | 294/294 |
| CIRCLE center/radius | 120/120 |
| LINE endpoints | 8/8 |
| INSERT block name and transform | 11/11 |
| Block names | 13/13 |
| Layer names | 4/4 |
| Layout name, selected paper settings | 2/2 |
| Viewport center, dimensions, view center/height and flag | 2/2 |

454/454 sampled facts, not exhaustive object or visual parity. Same-library
native decoder cannot detect its own common omissions; no independent native
DWG engine here. This specimen contains **zero** TEXT/MTEXT/ATTRIB/ATTDEF and
cannot validate office title blocks. Independent audit still performed four
repairs: three invalid dictionary keys (APPDATA, DWGPROPS, CANNOSCALE) and an
invalid-owner DICTIONARYVAR. The upstream reference DXF had no fixes. No
repaired DXF written. No public or derivative documents republished.

Reproduce with legally acquired exact pinned files only:

```sh
timeout -k 2s 90s python scripts/benchmark_dwg_interop.py /path/to/programs \
  --rack-dwg /private/local/rack3u.dwg --rack-reference-dxf /private/local/rack3u.dxf
```

## Pilot requirement

The office retains its native DWG. On the office's licensed CAD application,
export the exact controlled revision/selected layouts as editable DXF plus
matching plotted PDF, with xrefs resolved under the office's own workflow and
fonts/plot settings confirmed there. Record source/derivative hashes separately
and review literal attribute identity, layer printability, layout/viewport
scale and actual plotted contents. Any unsupported feature or stale/unclear
export stays manual. Do not substitute a converted DWG for the authoritative
source. To reconsider native DWG support, require independently licensed
representative office inputs, exact authoring application re-open and print
comparison, declared version/entity coverage, error/repair abstention and
license/security review. A mechanically successful conversion is inadequate.
