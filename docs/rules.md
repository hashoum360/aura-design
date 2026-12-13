# v0.5 proposal for configurable manufacturing and assembly rules

## First outcome

An operator chooses a wardrobe construction preset, enters finished dimensions and previews parts, hardware and service quantities with an explanation in Arabic or English. A saved preview must reproduce its inputs and rule revision after catalog changes. Keep Aura Design independent. Exclude nesting, selling prices and quotation PDFs from this milestone.

## Data and execution

1. Add rule_sets with stable IDs and bilingual names. Store immutable rule_revisions with a unique set and revision number, author, timestamp, schema version and validated JSON parameters. Keep drafts editable. Publish in one transaction after validation. Roll back by selecting an earlier published revision.
2. Use typed fields, enumerated methods and bounded numeric values. Represent dimensions as integer tenths of a millimetre internally, preserving existing millimetre fields. Reference materials, units, services and categories by their stable IDs or codes. Reject new bindings to inactive entries. Snapshot the resolved names, dimensions, identifiers and selected revision for each saved preview.
3. Evaluate a fixed sequence of pure functions. Resolve carcass joints and panel thicknesses, then back placement and grooves, openings and clearances, door and hinge bands, corner fasteners, edge tape by side, lighting channels and cutting allowances. Keep finished sizes distinct from blank sizes. Do not evaluate user-provided code.
4. Return quantity, unit, finished and blank dimensions, grain constraint, rule identifier and a bilingual explanation per line. Reject negative or zero parts, impossible clearances, overlapping bands, missing thresholds, incompatible units and incomplete settings. Never silently substitute an unavailable material.

## Review example

For a test fixture only, put the top and bottom between two 18 mm sides in a 1000 mm outer width. Each horizontal panel finishes at 964 mm before edge compensation. With full-width top and bottom the expected width is 1000 mm. Switching the preset must update the explanation and leave the saved prior preview unchanged. These values are test inputs, not workshop defaults.

## Delivery gates

- Confirm with the workshop how joints overlap, how back panels are seated, where clearances apply, whether dimensions include edge thickness, and which hinge tables, corner counts, lighting allowances and cutting tolerances to use. Record units and rounding per field.
- Implement schema migration and evaluator first. Test both joint orientations, exact threshold boundaries, mixed thicknesses, grain direction, invalid inputs, transaction rollback and repeated migration from v0.4.1. Verify unchanged price histories and backup recovery.
- Add an Arabic/English rules editor and a comparison preview. Proposed permissions let editors draft, admins publish and viewers inspect. Test both directions with Playwright, including invalid draft retention, permission denials, revision switching and historical replay.
- Compare outputs against workshop-approved hand calculations before enabling a preset. Keep all proposed values unset until confirmed.

## Implemented in 0.5.0-alpha.1

Open /rules from either catalog. Editors and admins can preview a single rectangular carcass and save named drafts. Admins publish the last saved draft. Viewers see published snapshots only. Changing a published design requires editing the draft and publishing another revision. A 409 means another save or publication changed the draft. Reopen it before retrying.

Dimensions are in mm with one decimal place. The preview treats the two sides as equally thick and the top and bottom as equally thick. Enter finished depth including front tape. Each of the four panels has one taped front edge if tape thickness is positive. Zero disables tape. Add trim twice to the finished length and twice to the depth after subtracting front tape. Tape length excludes waste. Outer dimensions are capped at 100000 mm and thicknesses and trim at 1000 mm as input guards. No presets are seeded.

For a 1000 × 2000 × 600 mm fixture with 18 mm sides, 20 mm horizontal panels, 1 mm tape and 2 mm trim per end, the between-sides option yields two 964 × 600 mm horizontal panels with blanks of 968 × 603 mm. The four front edges use 5928 mm of tape. Full-width assembly instead gives 1960 mm finished side length.

The alpha stores dimensions and calculated outputs together. It does not yet bind catalog materials, separate reusable parameters from project dimensions, compare versions side by side or implement the remaining back, door, hardware and lighting stages above. It is not a production cut list. Use a private copy when migrating. Restore pre-alpha backups through the matching version before upgrading a copy.
