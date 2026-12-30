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

## Reassessment: commercial licensing and office handoff (30 December 2026)

No supported converter is provisioned in the current qualification environment.
FreeCAD/FreeCADCmd are present; lookup for ODA, LibreDWG and QCAD converter
executables on PATH was negative, and the installed ezdxf 1.4.5 ODA detection
returned false. A prior isolated LibreDWG diagnostic above does not constitute
an installed/approved production converter. No additional converter or
external sample was downloaded, and there is no new conversion claim.

Primary-source checks:

- [ODA converter description](https://www.opendesign.com/guestfiles/oda_file_converter):
  graphical/CLI directory-based conversion, including optional audit/repair.
  More importantly, [ODA's licensing FAQ](https://www.opendesign.com/faq/question/what-are-oda-viewer-and-oda-file-converter)
  restricts nonmember use of the free converter to noncommercial applications.
  Do not bundle it or recommend the free download for our commercial office
  pilot. Commercial rights and integration/redistribution terms require a
  separately authorized license review; availability of an installed binary
  would not answer that question.
- [Official GNU LibreDWG mirror](https://github.com/LibreDWG/libredwg):
  GPL-3.0-or-later; the upstream reader acknowledges skipping some unknown
  advanced post-R2010 classes. Open source is not a fidelity guarantee.
  Commercial use of GPL software is not prohibited as such, but integration
  and distribution obligations need review before making it a dependency.
  The measured failures above remain sufficient to abstain here even without
  a licensing restriction.
- [FreeCAD's own DWG integration documentation](https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/FreeCAD_and_DWG_Import.md):
  FreeCAD depends on external converters; the installed FreeCAD executable is
  not an independent DWG fidelity oracle.
- [Autodesk SAVEAS commands](https://help.autodesk.com/cloudhelp/2026/ENU/AutoCAD-Core/files/GUID-E2CEA3F2-43CA-41D0-A2C6-BACF2229715A.htm)
  and [DXF options](https://help.autodesk.com/view/ACD/2026/ENU/index.html?guid=GUID-0FC24222-2C6A-4068-8ECF-DB7DDCEE6656):
  existing authorized CAD applications can supply editable exported DXF.
  The options for selected objects and proxy representations may omit
  content; older versions may not preserve custom objects. A successful
  export is not a proof of equivalent DWG or plot.

### Checklist for the CAD operator delivering one controlled revision

1. Keep the authoritative DWG and linked source files in the office's own
   controlled storage; record original filename, size, SHA-256, revision,
   authoring CAD version and layout/sheet IDs. Work on a separate copy using
   the office's licensed authoring software. Never rename an extension or
   silently repair, explode or replace the authoritative source.
2. Export a **text/ASCII-format (not binary) editable DXF, R2007–R2018**
   with compatible text encoding, and separately plot the matching PDF from
   that same controlled revision and layout. Retain native blocks/ATTRIB
   fields, layer visibility/plot flags, model coordinates/units, paper layout,
   viewports and scale. Record both derivative hashes separately. Export from
   the relevant native layout rather than assuming a screenshot or extracted
   model-space selection is a complete sheet. The exact tool intake caps still
   apply (e.g. literal closure <=1 MiB per DXF and native stationery/base
   <=15 MiB); do not split a drawing arbitrarily to evade a cap.
3. In the original authorized CAD, resolve/check xrefs, references, fonts,
   custom/dynamic objects, proxy objects, CTB/STB and paper/plot settings.
   Inspect the actual derivative by reopening it in that CAD. Compare sheet
   code/revision, literal visible attributes and definitions, reference
   coverage, unit and coordinate control dimensions, named layers, printable
   state, layout, viewport scale and *both plotted pages*. Do not use an
   exploded substitute for a required native attribute. If unsupported
   content, warnings, hidden dependencies or required repair remains, stop
   and record the precise blocker; no automatic fallback or approval.
4. Submit only the reviewed **derived DXF and matching PDF** to the supported
   intake. Document original DWG identity and transformation/tool/settings/
   operator externally alongside their derivative SHA-256s; e.g. use
   `sha256sum` (Linux) or `Get-FileHash -Algorithm SHA256` (PowerShell).
   Edivetra never decodes the original DWG, and its received-only evidence
   is bound to the supplied derivative, not a claim about the DWG's complete
   geometry, visibility, approval or current revision.
5. Review any resulting proposed change on a copy in the office CAD and
   obtain the authorized professional decision before using it in the
   authoritative DWG/replotting. No automatic DXF-to-DWG round trip.

**Decision:** no new converter adapter, no new supported extension, no
server conversion or worker cap increase. Keep export friction explicit in
the pilot and measure the actual office's export, validation, manual review
and replot time. If buyers cannot provide a suitable derivative reliably,
that is an adoption blocker rather than an excuse to advertise DWG compatibility.
A future local converter experiment needs an authorized version/executable,
independent representative office DWG plus matching source-authored reference,
isolated single-file resource/namespace controls and nonrepairing rejection of
changed or unsupported facts, including visible plot comparisons. It must be
separately scoped from ordinary DXF and must preserve the original bytes.
