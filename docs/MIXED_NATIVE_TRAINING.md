# Mixed native drafts — original synthetic onboarding

For two separate ordinary IFC sources and a guided paper/template selection, use the [ordinary synthetic exercise](ORDINARY_NATIVE_TRAINING.md).

Try the labelled workflow on a tiny original public training generator before
using any authorized office input. This is **not a customer project, an example
of installation design, a permit drawing, or professional approval**. It creates
three neutral authored rectangular occurrences (one wall and two explicitly
tagged equipment objects) in one IFC4 metre frame and a separate A3 editable DXF
stationery with six attributes, native frame/grid/label and nonprinting guide.
No private frozen operator source or output is copied. The synthetic date is
intentional, not a current issue date.

If the main app is available, open **Preparar borradores de planos IFC en el operador local** in a project and download **IFC mixto y viñeta (ZIP)**. The fixed public source-only ZIP contains the four default files, not exemplar decisions or outputs. Save and unzip locally; it does not launch the operator or authorize any scope.

For developer/admin regeneration, run on Linux from the repository root with the existing backend Python environment (activate the backend virtual environment after installing `backend/requirements.txt`; the local operator commands here do not need a hosted service):

```sh
python scripts/generate_mixed_native_training.py --out /tmp/mixed-training
```

Choose a **new** directory under an existing parent; it is private (0700) and
the four local files are private (0600). The generator will not overwrite
anything. It writes only IFC, DXF, a source index and brief, never a source
plan, confirmed recipe, generated native draft or receipt. Generated source
GUIDs are stable synthetic identities; raw writer metadata are fixed for this synthetic fixture under the pinned versions.
Verify the exact source SHA from your own run; another writer version may differ. The index records actual
generated STEP/GUID/class identities and sample stationery handle declarations,
not inferred selections. In the default index the stationery and reserved-area confirmations are **false**. The Spanish brief describes the two intended practice views; no engineering scope is chosen on your behalf.

If you are new to the typed JSON formats, use the separate guided exemplar command below first. If continuing from a source-only run, create your own inventory, declaration, reviewed template recipe and explicit selections using the [typed workflow schemas](DECLARED_IFC_NATIVE_DRAFTS.md). Do not reuse inventory, recipe or hashes from a different generated directory: different writer versions or modified source bytes can change those hashes.

## Source-only practice in the guided local portal

If the guided composer is available, use the **default** four generated
files; no exemplar JSON is needed. Open the opt-in local portal and its
mixed views composer, select the two originals, consult the Tag catalogue,
choose the combined paper layout/layers listed in SOURCE-INDEX.json, and
fill the explicit views, fields and reserved regions from the Spanish brief.
Review the candidate and confirm composition, then explicitly select the
candidate and originals for the separate mixed source plan. Review its
scope and omissions before confirming draft production. The browser smoke
uses the actual default-generated exercise and the form only, not prepared
choices. See [guided composer](MIXED_NATIVE_RECIPE_COMPOSER.md).

## Optional exemplar inputs for a guided dry run

Use a separate new directory if you also want exact fixture-specific learning
examples:

```sh
python scripts/generate_mixed_native_training.py --out /tmp/mixed-training-example --exemplars
```

This additionally writes read-only exact source/Tag inventories, one sample
explicit view declaration, a native template preview (marked UNCONFIRMED), and
an **unconfirmed** typed recipe and optional mixed-composer choices. The
recipe's template confirmation and composer choices' inventory digest are
invalid placeholders. Neither can run as a confirmed order. Review the literal
source identities, selected occurrence IDs/handles, all exclusions, template field roles,
reserved regions, exact sample values, and explicit label placement before
copying the measured confirmation into a **new** recipe. Source templates and
exemplars remain unchanged.

For the existing separate-input CLI, use your actual source inventory:

```sh
D=/tmp/mixed-training-example
python scripts/declared_ifc_views.py inventory "$D/training-mixed.ifc" --output "$D/inventory.json"
python scripts/declared_ifc_native.py tags "$D/training-mixed.ifc" --output "$D/tags.json"
cmp "$D/inventory.json" "$D/inventory.example.json"
cmp "$D/tags.json" "$D/tags.example.json"

# Review each complete JSON in an editor, including views.example.json,
# template-preview.UNCONFIRMED.json and recipe.UNCONFIRMED.json. After review,
# Save a NEW recipe.json (not recipe.UNCONFIRMED.json), preserving the exact other values.
# Copy only the reviewed native template preview's confirmation_sha256
# replacing REPLACE_AFTER_TEMPLATE_REVIEW. Do not copy a digest for changed inputs.

python scripts/declared_ifc_native.py plan "$D/training-mixed.ifc" \
  --template "$D/training-paper.dxf" --inventory "$D/inventory.json" \
  --declaration "$D/views.example.json" --recipe "$D/recipe.json" --output "$D/plan.json"

# Review the actual independently reproduced plan and its scope/omissions/labels.
# Only after reviewing it, replace EXACT_PLAN_SHA below with its confirmation.
python scripts/declared_ifc_native.py execute "$D/training-mixed.ifc" \
  --template "$D/training-paper.dxf" --inventory "$D/inventory.json" \
  --declaration "$D/views.example.json" --recipe "$D/recipe.json" \
  --plan "$D/plan.json" --confirm EXACT_PLAN_SHA --output "$D/draft.zip"

python scripts/declared_ifc_native.py verify "$D/training-mixed.ifc" \
  --template "$D/training-paper.dxf" --inventory "$D/inventory.json" \
  --declaration "$D/views.example.json" --recipe "$D/recipe.json" \
  --plan "$D/plan.json" --confirm EXACT_PLAN_SHA --artifact "$D/draft.zip" --output "$D/receipt.json"
```

You can instead use the explicit local portal's mixed-source panel with the
same five files after template review; it maintains a separate human plan
confirmation. See [typed workflow](DECLARED_IFC_NATIVE_DRAFTS.md). If using
the optional mixed recipe composer when available, inventory the generated
template with `--include-tags --combined-layout TRAINING_A3 --combined-layer
TRAIN_FRAME --combined-layer TRAIN_TITLE --combined-layer TRAIN_GUIDE`, then
review and save a new copy of `composer-choices.UNCONFIRMED.json` replacing
its inventory digest placeholder with the actual reviewed bundle digest.
Follow the composer's separate composition review and distinct source plan
confirmation; never use the legacy source-per-discipline compiler for mixed
views.

The independent small fixture smoke expects AR architecture (8 model lines,
no Tags), EQ equipment (8 object lines plus 8 explicit AR context lines,
two authored Tags `DEMO-E01`, `DEMO-E02`), two DXFs and two PDFs, and a
received-only typed receipt. The source originals are unchanged. Inspect
the real generated layouts and label suitability; the endpoint and literal
label proof do not certify engineering, pixel/plot equivalence, line
clearance, construction, professional approval or official submission.
Measured synthetic output is not real-project eligibility, human savings,
or ROI evidence.

### Independent guided-form acceptance (synthetic, not a customer pilot)

A separate operator started from only the four source-only training files in
a fresh opt-in local browser. No prepared JSON, application API, prior output
or implementation was used for the workflow. The operator declared both
views, exact occurrences, context, two literal Tags, six title-field
bindings and the paper decisions using the visible controls, then separately
reviewed and confirmed composition and the native plan. Both DXF/PDF pairs
and the receipt were downloaded. Independent native IFC, DXF and PDF
readers confirmed all 24 line occurrences, the two editable source-bound
Tags and their visible PDF traces, exact title fields, guide exclusion and
stationery geometry, an A3 1:50 viewport, and unchanged source bytes.
No product request timed out; an invalid machine role containing spaces was
rejected and corrected without losing the rest of the form. The operator
took 212 seconds including reading, browser automation, launch, and
artifact checks; this is **not** measured human labor, production savings,
or office compatibility. No real project or professional acceptance was
tested. The source-only training generator remains the reproducible input.
