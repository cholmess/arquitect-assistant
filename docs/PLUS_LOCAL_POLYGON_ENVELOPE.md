# Experimental explicit local polygon envelope

Separate pure helper `app.core.plus_polygon_envelope.evaluate_polygon_envelope(site)`.
It does not change the existing rectangle scenario, route, or rules. The operator
must supply **both** parcel and proposed footprint; neither is drawn, guessed,
optimized, transformed, georeferenced or obtained from imagery.

Exact eight input fields:

- `parcel_vertices_m` and `footprint_vertices_m`: each an open ring of 3–100
  explicit `[x,y]` local metre vertices, each coordinate on a 1 mm grid and
  in ±10,000 m, no repeated closure/vertices/holes/multiple rings, simple
  positive-area polygon, robust minimum clearance at least approximately 1 mm
  (numerical threshold).
- `setback_m`: explicitly declared uniform Euclidean distance, 0–10,000 m,
  exactly on the millimetre grid.
- `max_coverage_ratio`: 0–1; `max_floor_area_ratio`: 0–1000.
- `floors`: integer 1–200; `floor_height_m`: 0.001–1000 m;
  `max_height_m`: 0–10,000 m.

Malformed inputs raise ValueError. Impossible valid inputs return `blocked`
with explicit reasons, proposed outline for inspection, and **no accepted
footprint or GFA**. Every floor is assumed to have the identical declared
footprint; no omitted area or zoning exemption is assumed.

Geometry uses the existing Shapely/GEOS dependency (observed local Shapely
2.2.0). Source coordinates are converted to integer millimetres without
rounding; area is exact shoelace arithmetic, with twice-mm² exact strings in
`exact_twice_area_mm2`; numeric square metres are display representations.
Coverage, FAR and height are independently tested in Decimal. Source rings
are canonicalized in orientation and starting vertex; this preserves geometry.

Uniform inset is a conservative **approximation**, not a maximal legal envelope.
Negative round buffer uses 16 segments per quadrant and radius inflated by
sec(pi/64), plus a small strict numerical margin. The actual serialized
inset is reconstructed and must lie within the supplied polygon with boundary
distance exceeding the declared setback plus 0.01 mm margin. The unchanged
proposed footprint independently must lie inside parcel and conservative inset
with strict clearance. A valid proposal close to the true setback may be
conservatively blocked. Split/holed, empty, degenerate or unverified insets
abstain; no largest component selection or automatic repair.
Output inset cap 10,000 vertices. No cadastral inference or normative rules.

Output schema `plus-local-polygon-envelope/v1`: status; exact and display
areas; proposed and accepted GFA/footprint area separately; limit values;
declared floors/height; canonical assumptions; `polygons` parcel,
proposed_footprint, conservative_envelope (nullable), accepted_footprint
(nullable); declared precision and limitations.

Tests cover positive true concave and convex nonrectangles (including reflex
corner independent distance), split inset, 100-vertex rings, exact
half-mm² area, orientation and translation, 200 deterministic randomized
rectangle/nonrectangular scenarios, invalid grids, self-intersection, holes/
multipolygon inputs, clearance, and exact ratio/height violations. No real
site or professional design case is asserted.
