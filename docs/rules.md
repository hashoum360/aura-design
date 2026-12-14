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

Dimensions are in mm with one decimal place. The preview treats the two sides as equally thick and the top and bottom as equally thick. Enter finished depth including front tape. Front thickness adjusts the cutting depth. See the full perimeter pricing rule below. Add trim twice to the finished length and twice to the depth after subtracting front tape. Tape length excludes waste. Outer dimensions are capped at 100000 mm and thicknesses and trim at 1000 mm as input guards. No presets are seeded.

For a 1000 × 2000 × 600 mm fixture with 18 mm sides, 20 mm horizontal panels, 1 mm tape and 2 mm trim per end, the between-sides option yields two 964 × 600 mm horizontal panels with blanks of 968 × 603 mm. The trimmed pieces use 16.648 m of tape. Full-width assembly instead gives 1960 mm finished side length.

The alpha stores dimensions and calculated outputs together. It does not yet bind catalog materials, separate reusable parameters from project dimensions, compare versions side by side or implement the remaining back, door, hardware and lighting stages above. It is not a production cut list. Use a private copy when migrating. Restore pre-alpha backups through the matching version before upgrading a copy.

## 0.5.0-alpha.2 · optional components and board links

All new groups in /rules start blank. Fill a complete group to include it. Dimensions use tenths of a millimetre. Inputs describe one rectangular unit without internal dividers. No workshop values are preselected.

| Group | Calculation and limits |
| --- | --- |
| Applied back | Subtract the specified margin twice from height and width. The back sits outside the carcass depth. |
| Equal overlay doors | Finished height is H − 2G. Divide W − (N + 1)G by door count N. Reject nonpositive sizes and uneven tenths instead of rounding. |
| Hinges | Multiply door count by the lower count at or below the specified finished door height threshold, otherwise by the upper count. Validate against the actual hardware load rating separately. |
| Brackets | Four corners times the specified quantity per corner. |
| Lighting | Multiply clear internal width less twice the end setback by the count of horizontal runs. The result is a length, excluding wiring and power supplies. |
| Blanks | Add trim at both ends of both dimensions. Only the carcass front edges have tape compensation. |

Choose active materials in the Boards category using Board or Sheet units. Each binding checks thickness and individual blank fit. Fixed grain aligns the first dimension with stock length. Rotation is allowed only for unrestricted grain. A snapshot stores the material ID, bilingual names, price in piastres, unit, category, dimensions and grain. A changed or inactive board blocks publication until the draft is reviewed and saved. Published revisions retain their original data. Earlier schema 1 snapshots remain readable.

For the previous fixture, adding a 1 mm back margin gives a 1998 × 998 mm back. Two doors with 2 mm gaps are each 1996 × 497 mm. A threshold of 1996 mm and counts of three and four gives six hinges. Two brackets at each corner gives eight brackets. Two runs set back 10 mm per end require 1888 mm. These numbers are test data only.

Checks cover both languages, partial groups, exact hinge boundaries, invalid division, board orientation, stale drafts, immutable snapshots and earlier payloads. Pending work includes recessed or grooved backs, inset doors, alternative hinge bands, hardware and service catalog links, sheet nesting, costs and workshop verification. Individual blank fit does not establish the number of sheets required.

## 0.5.0-alpha.3 · direct cost estimate

On /rules, select boards for the calculated panels and enter kerf in mm. A blank kerf assumes zero. Bind accessories to the calculated quantities, then choose only the manufacturing services to charge. Preview before saving. Review any unpriced line. A subtotal covers only the linked items. A complete direct total covers the modeled components and selected services, excluding transport, unselected labor, overhead, tax and profit.

### How quantities are calculated

- Group trimmed blanks across parts by board ID. Sort by descending area. Place each into the first fitting free rectangle, trying the entered orientation first. Rotate only for unrestricted grain. Split the free space into two disjoint strips with kerf deducted between adjacent blanks. Open another sheet only if none fits.
- Charge whole sheets. Utilization is blank area divided by purchased area. It includes trim in the blank area. This deterministic estimate does not optimize nesting, reuse offcuts from other orders, reserve perimeter trim or account for defects.
- Hinges and brackets use pieces. Tape and lighting use linear metres. Only active items in active categories and units can be selected. Choose the correct product manually. Unit compatibility alone cannot establish its suitability.
- Optional services cover cutting per blank, edging per metre of full perimeter and one assembly set. No automatic conversion between custom units. Unselected services are excluded. Hardware and services use the stable piece, m or set code.
- Prices use integer piastres. Convert tenths of a millimetre to metres with divisor 10000. Round each line half up once before summing. The application reads rates from the catalog inside the save transaction.
- Schema 3 stores line items, snapshots, stock consumption and missing bindings in the existing JSON payload. Publication rechecks bindings. After a price change, review and save again. Published amounts stay fixed. Schema 1 and 2 previews have no historical cost estimate. Save a new draft revision to estimate using current prices.

### Verification

A fixture with four blanks on one 4000 × 1500 mm sheet at EGP 250, 16.648 m of tape at EGP 1.25/m, and four cutting charges at EGP 3 yields EGP 282.81. Changing the charge to EGP 4 gives a new preview of EGP 286.81 while the prior publication stays at EGP 282.81. These values are test data.

Local checks passed for 23 backend cases, both Chromium languages and the direct and staged database upgrades. Cases include grain rotation, kerf boundaries, shared sheets, missing bindings, unit mismatch, inactive suppliers, half-piastre rounding, service repricing, history and rejection of stale publication. Verify an actual cutting layout and supplier terms before purchasing.

## 0.5.0-alpha.4 · layout selection and pre-tax selling prices

For each board ID, compare descending area and descending longest side with two perpendicular splitting directions. Select the trial requiring the fewest whole sheets. The previous strategy remains among the candidates. Each trial respects grain and kerf. This is a heuristic estimate, without a guarantee of optimality or an executable cut diagram.

Under Expenses and selling price, enter fixed additional transport and other expenses in EGP for one wardrobe. Blank amounts are zero. Avoid duplicating costs already covered by selected services. The base equals direct cost plus both extras. Omit the method and percentage together to show cost only. Unpriced modeled components block both the combined total and selling price. Unselected services remain excluded.

- Markup uses profit divided by cost. Selling price equals base × (1 + rate / 100).
- Margin uses profit divided by sales. Selling price equals base / (1 − rate / 100). Margin must be below 100%.
- Enter nonnegative amounts and percentages with up to two decimal places. Integer piastres and basis points avoid binary floating-point errors. Round profit half up once to the nearest piastre. Tax is excluded.

Published schema 4 snapshots keep the inputs and calculated amounts together. Earlier revisions retain historical totals and layouts. Edit a draft and recalculate to use the new pricing and sheet selection.

Verified locally with 26 backend tests, both migration paths and two Chromium flows. A bilingual fixture uses EGP 250 direct cost, 30 transport and 20 expenses. At 20% markup the selling price is EGP 360. At 20% margin it is EGP 375, with EGP 75 profit. Browser checks include publication and suppression of incomplete prices.

## 0.5.0-alpha.5 · workshop layouts and customer exports

Open a published revision on /rules. Select the interface language before downloading. Documents require a signed-in account. No export sends a file to a third party.

- **Sheet layouts** opens a printable workshop page. Each sheet has a scaled drawing and numbered rows. Its coordinates and rotation come from the same winning trial as the stock charge. The origin is the upper left, including on Arabic pages. X increases to the right and Y downward. Fixed grain follows X. Numbers restart on each sheet. Match by stock ID, sheet number and piece number together.
- **Cut list CSV** uses UTF-8 with a byte order mark. Each blank has a row with position, oriented dimensions including trim, thickness, rotation, fixed grain flag and kerf. Use the stock ID to identify material. Check the physical sheet, saw allowances and actual cutting order before use. The layout is an estimate and does not encode a machine toolpath.
- **Customer quotation PDF** uses the published ID and date, wardrobe dimensions, quantity, doors, back and pre-tax EGP selling price. It deliberately omits editable internal names, supplier data, rates, costs, profit and margin. It requires a complete selling price. It does not establish delivery, payment or tax terms.

Schema 5 stores placements inside stock lines. Only fully board-linked schema 5 revisions expose workshop files. Re-save and publish a draft to generate new layouts for older designs after checking current prices. Eligible older selling-price snapshots can still generate quotations. No legacy revision is rewritten.

Local verification covered 29 backend tests, both migration paths and two Chromium language flows. Tests checked boundaries, kerf separation, orientation, missing data, login, downloaded CSV and PDF files, redaction, and preservation of published prices after repricing. Sample Arabic and English PDF pages were visually reviewed.

## 0.5.0-alpha.6 · interior layout and 2D/3D preview

On /rules choose equal bays, shelves per bay and optional inset drawers. Preview recalculates the design. The 2D button shows the front elevation. The 3D button and angle slider rotate a dimensioned panel model. Toggle overlay doors or pull out the lowest drawers with doors hidden. Colors illustrate parts, independent of product finishes. The pull distance is illustrative. Browser rendering uses local CSS and JavaScript without an external viewer.

- The clear width of each bay is (outer width − (bay count + 1) × side thickness) / bay count. Division must be exact at 0.1 mm. Dividers run between the horizontals. Their thickness equals the sides. Shelf and face thickness equals the top panel. Each shelf spans one bay. Equal opening heights above the drawer stack distribute any remaining tenths from the top.
- Enter the face height, face gap, side height, box depth, wall thickness, applied bottom thickness and runner clearance per side. Faces are inset. The same gap applies at the sides, between faces and at the stack ends. The box fits behind the face. Full-depth sides flank two ends, and the base covers the outer box footprint. One slide set per drawer must be priced before quoting. This design excludes handles and individual hinge or runner clearance simulation.
- Trim applies to all blanks. Thickness compensation applies to dividers and shelves and all four face edges. Lighting runs repeat in each bay. Link stock for every new part type before generating workshop files. Pricing, diagrams, CSV and customer quantities derive from the saved configuration.
- One bay and no shelves or drawers remain the default. Bays share one layout. Limits are 12 bays, 24 shelves and 12 drawers per bay, with at most 360 shelf and drawer parts in total. Verify spans, hardware clearances and construction against supplier specifications before fabrication.

Schema 6 adds interior dimensions without changing the SQLite schema or recalculating existing revisions. Local verification passed 32 backend tests, both upgrade paths and two Chromium flows. A two-bay fixture with four shelves, two drawers and two overlay doors generated 23 blanks. Both quotation languages were inspected. Further work includes independent bay layouts, finish selection and physical clearance checks.

## 0.5.0-alpha.7 · mixed interiors and finishes

![Two bays with a hanging rail on the left and shelves and drawers on the right](mixed-bays.png)

The /rules editor numbers bays left to right in both languages. Blank counts inherit global values. Enter zero to remove shelves or drawers from a bay. Each bay has its own opening heights. Clear widths remain equal. All drawers share one box specification. Recheck hardware and board bindings when removing an entire component type.

Enter a rail centre distance measured down from the underside of the top panel to place a clothes rail in a bay. Supply a common diameter and a deduction per end. The rail must fit inside the top opening. One rail uses the clear bay width less both deductions, charged in metres, plus one set of supports. If either price is missing the selling price is withheld. Rail quantities are separate from sheet blanks. Verify bracket fit, hanging space, door movement and load rating in the workshop.

Body and front palettes are independent. Matte, satin and grain treatments are illustrative. Changing these settings does not change catalog selections, prices or cutting grain constraints. Preview or save to refresh. Published schema 7 revisions retain per-bay overrides, calculated openings and finish choices. Earlier uniform revisions keep their original layout. Customer quotations use summed shelf and drawer counts and include the number of rails.

Verification covered 35 backend tests, both database upgrade paths and two Chromium language flows. A 473 mm opening with two 5 mm deductions requires a 463 mm rail. The sample shown above has one rail, two shelves, two drawers and two overlay doors hidden for the interior view. It produced 21 sheet blanks. Both quotation languages were visually inspected.

## 0.5.0-alpha.8 · adjustable bay widths and shelf heights

![Front elevation with a movable divider and shelf handles](adjust-bays.png)

In /rules, enter clear widths in mm from left to right. Sides and dividers occupy (bay count + 1) × side thickness. If all widths are filled they must exactly match the remaining space. If some are blank they share the remainder, assigning leftover tenths to earlier blank bays. Leaving all widths blank retains the earlier exact equal-width rule. A 1000 mm cabinet with two bays and 18 mm panels has 946 mm clear. Setting the first bay to 400 leaves 546 for the second.

For each shelf, enter the clear opening immediately above it in mm, top down. Separate values with commas or Arabic commas. The final opening uses the remaining height after shelf thicknesses and the drawer stack. Leave the field blank for even spacing. No gap may be zero and the clothes rail must fit in the first opening.

Preview a draft, select 2D and hide overlay doors. Drag the green grips, or focus one and use an arrow key for 1 mm or Shift + arrow for 10 mm. A divider changes the two adjacent widths. A shelf changes its two adjacent openings. Dropping submits a preview, without saving or publishing. Preview edited fields before dragging. Correct invalid combinations in the form and save the draft to retain the changes. Published revisions remain read-only.

Schema 8 retains each width and opening. Panels of identical type and size share a row and retain per-piece bay numbers in the layout, workshop and final CSV column. Blank bay cells indicate shared carcass parts. Each material binding must fit every size of the part. Overlay doors remain evenly divided across the whole cabinet, independently of interior divisions. Check door and drawer interference before production.

Local validation passed 38 backend checks, both migration paths and Chromium in Arabic and English. Browser coverage includes dragging both handle types, saving, publishing and checking 21 workshop blanks. Calculations cover asymmetric shelf and drawer sizes, rail clearance, material fit, trim, destination numbering and rejection of inconsistent dimensions.

## 0.5.0-alpha.9 · door systems and drawer access

![Both sliding panels stacked on the right](sliding.png)

Choose a door system on /rules. The original equal-leaf setting retains the earlier calculation without intrusion checks. Leave its door inputs empty for a fully open unit. New modes require thickness and a positive gap smaller than the side thickness.

- **Hinged by bay** supports open, left, right or paired leaves. Select the hinge side as viewed from the front. Vertical seams sit over divider centres. The perimeter and each seam use one gap. In a pair, both leaves must divide exactly to 0.1 mm. Complete the hinge count thresholds. Each affected drawer bay requires a measured open hardware intrusion including safety allowance. The check conservatively treats that intrusion as present along the whole hinge side. It flags intrusion equal to or greater than the smaller of slide clearance and face gap.
- **Two sliding leaves** uses the full cabinet front. Enter side gap, overlap, total height deduction and separation between panels from the hardware specification. Leaf width is (outer width − twice side gap + overlap) / 2. Height deduction is split between top and bottom. Move the preview slider to stack the leaves at either end. Bind the combined top and bottom track length in metres and two roller sets. The check assumes full travel and flags drawers that cannot clear either end stack, including edge contact.

A conflict lists affected bays, allows correction and draft saving, and suppresses selling price and publication. Check actual stops, handles, drawer travel, hinge positions, hardware loads and manufacturer dimensions before fabrication. These static envelope tests do not simulate hardware motion or replace workshop verification.

Schema 9 preserves door settings, geometry, access results and left/right assignments. Hinged leaf blanks identify their bay. Sliding blanks span the front. Existing publications retain their prior payload. Customer PDFs include the new system type.

Local checks passed 44 backend tests, two upgrade paths and two Chromium flows. Coverage includes asymmetric door layouts, paired-leaf sizing, hinge and sliding clearance boundaries, server-side publication denial, roller and track pricing, opening the stacked preview, cut counts, and one-page Arabic and English quotes.

## Full perimeter tape in alpha.12

Each cut part contributes 2 × (trimmed length + trimmed width) × quantity. Both dimensions come from the blank less two trim allowances. Include backs, doors, internal parts and drawer components. Exclude saw kerf, offcuts and waste. This changes costing without changing cutting dimensions.

A positive edge thickness or either metre binding enables tape. Select the tape material in direct costs. Select edge banding labour only for a separate service charge. Both rows use the same length, rounded only when calculating each line amount. Zero thickness and neither binding retain the untaped option. Saved results without a perimeter marker retain their original lengths and prices until the draft is recalculated. Published revisions are immutable.

## Published documents in alpha.13

Save the design and publish with an admin account. Documents are generated from the saved revision. Customer fields, pricing inputs and the configured PNG logo are captured in the snapshot. No SQL schema change is required.

- Customer quotation requires a complete sale price. Public fields are optional and printed verbatim as escaped text, up to 180 characters each. Use the specifications field for customer-approved material names and colours. Internal names and rates stay out of this PDF. Handwritten approval and date lines are provided.
- Tax is optional, from 0 to 100 percent with two decimal places. Apply it to the rounded pre-tax price and round half up to piastres. Unset means a pre-tax quotation. Confirm the applicable rate before sending.
- The production order requires linked boards and saved placements. It includes blank and finished dimensions, edge lengths when available, selected hardware and services, and sheet maps. Check unresolved items and verify grain, clearances, hardware, drilling and cut sequence manually. Coordinates on sheet maps start at the top left. This is not a machine program.
- Front, interior, side and plan views each fit their own frame. Use labelled millimetres, never measure paper. Side and plan show carcass dimensions, excluding applied back and doors. Bays count from physical left. Colours are illustrative. Legacy results retain original prices and may lack drawing details.
- The cost PDF is restricted to admins. Existing authenticated studio access to cost figures is unchanged. Keep staff accounts and backups private. Customer fields are stored in the local database. Only share the quotation externally. Profit is after entered costs and before tax. Unused area includes reusable remnants and kerf, without a second waste charge.

## Optional product photo in alpha.14

Editors and admins may attach one JPEG to a draft. The server decodes and rotates it, strips original metadata, and stores a recompressed copy up to 1600 pixels on its longest side in the existing JSON snapshot. Previews return signed image bytes to the form. No original file, public media URL or schema migration is needed. Revisions and backups include the picture, so allow for database growth. Removing a draft photo does not erase published copies. The customer PDF preserves the aspect ratio and keeps the dimensional drawings. Workshop and cost PDFs exclude the attachment.

Regression coverage includes invalid content, oversized input, camera orientation, preview persistence, replacement, deletion and immutable publication. Both browser languages exercise the file input and quotation download.

## Design codes and customer copies in alpha.15

- The first save records the Cairo calendar date, current language and unique draft ID. The product and customer portions follow edits, with the original date and D number retained. If only one product name is given, it fills both languages. A missing customer is labelled Unassigned. Published snapshots preserve their own code and revision number.
- Older records display a derived code using the last stored draft update or publication date. Opening a record does not write changes. The first subsequent save of a legacy draft retains the previous update date. No SQL migration is required.
- Copying a saved draft or published revision pre-fills dimensions, interior, hardware and material selections, kerf, finishes and company details. The new form has no draft identity, generation, product name, customer details, photo, free-text specifications, delivery or payment terms, expenses, tax or profit settings. No record is created until Save. Preview and save use current catalog rates. Check unavailable items before committing.
- Only writers may copy. The server rejects copy submissions targeting an existing draft. Existing optimistic generation checks protect ordinary edits. Customer codes are restricted to writers in the studio and excluded from printed output.

### Alpha.16 catalog and service quantities

Startup seeds bilingual starter_items separately from priced rows, matching existing names in either language. First pricing links the real record without creating a fictitious zero rate. Unit additions cover holes, trips, floors, visits and percentages. Service rate history records the calculation basis.

Selectable services use a fixed charge, manual quantity, or design quantities such as panel count, linked sheets, doors, drawers, hinges, lighting length, full panel perimeter or single-face panel area. Perimeter is independent of tape selection. Use manual quantities for partial finishes or multiple coats. Percentage rates apply to purchased sheets and additional materials only. Missing sheet links for sheet-based work, incomplete material costs for percentages and missing manual quantities block calculation. Saved estimates retain their service breakdown.

Local verification covered 55 automated tests, Arabic and English Chromium flows, and migrations from both legacy fixtures. Browser coverage includes first pricing and a two-drawer service calculation.
