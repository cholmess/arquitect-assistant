# Native titleblock and IFC sheet QA

Independent synthetic checks against the bridge baseline reproduced two important fail-open cases:

- The required sheet ID A01 could be true-color white. The PDF text extractor returned A01 and the bridge considered it verified, yet a 3x raster clipped to its actual word bounds consisted entirely of white pixels. The compiled path now rejects near-white geometry and text below a conservative 3:1 contrast on its fixed white PDF background. It does not recolor selected source stationery silently. Text extraction and bounds checks remain necessary, but extraction is not visibility.
- A source layout explicitly configured for display plotting and scale-to-fit still passed the nominal 1:1 paper validation. In addition, generated native DXF layouts used 5mm paper margins: ezdxf paper limits were (-5,-5) to (415,292), i.e. the physical plot origin was 5mm away from the full-paper x/y origin assumed by the PDF coordinate transform. Native output now uses zero margins/full-paper WCS and rejects incompatible source or destination margins, shifts, plot mode/scale and UCS. Existing ordinary (non-native) compilation is not changed. Sources with actual nonzero printing margins require a future explicit, independently checked translation workflow; do not relax the guard.

Further conservative checks:

- Viewports must not be off, perspective, clipped, shaded, have frozen layers or have an incorrect model center. Native content signatures carry the expected IFC model center; the compiled DXF verifies it upon reread. Native model extent must leave 0.5mm per side for stroke coverage.
- Reserved rectangle envelopes include lineweight; ambiguous full-turn/zero-angle ARC, hidden/transparent layers, malformed nonfinite placement and out-of-paper geometry fail closed. Circle is the explicit full-circle primitive.
- Common checked/reviewed/verified/authorized signature labels and V°B° are blocked in neutral stationery. Selected static labels equal to prior attribute values (or flat replacement-source values) are refused. Arbitrary static labels/geometry still require human confirmation that they contain no prior private metadata or approval; there is no automatic signature detector.
- A regression asserts that untrusted source template parsing remains in the bounded CAD worker, not the web thread. The bridge rereads only internally produced fresh drawings.

Tests include the exact white field reproduction, plot/window and paper margin variants, transparent layer, ambiguous arc, duplicate prior text, viewport flags/center, reserved stroke envelope, physical full-paper dimensions and source worker dispatch. Positive synthetic IFC sheets still preserve model geometry, source redaction, native editable attributes and paired PDF glyph placement. Native reissue source binding is a separate workstream. No actual CAD plotter, CTB, glyph overlap, visual equivalence or professional approval is established.
