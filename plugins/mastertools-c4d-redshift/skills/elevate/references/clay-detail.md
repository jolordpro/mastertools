# Clay detail: sets that earn depth of field (Oct 2026)

Read when: a clay or geometry-stage frame is on the table, or a playbook names a CLY move. Clay is judged before any
material or light (geometry-first rule), so these moves land at clay, not at look stage.

Calibration: one project's clay mock-ups, round 3 → 3c. The art director on round 3: "not complex or sophisticated
or detailed enough scenes". On round 3c: "i love the detail you put into the first and last frames". Those frames were
a row of six locker stalls up a 24 mm lens, and a seating bowl of 14 raked tiers cut into 24 sections by aisles.
Mapping "first and last" to those two frames is Claude's reading of the board order.

| ID | If you see | Try | Why | Lbl | Src | Rung | → |
|---|---|---|---|---|---|---|---|
| CLY-01 | Hero object on a floor, nothing behind it | Build the whole place: the room, the row, the bowl. Put the hero inside a repeat of its own unit | DOF and camera moves need depth to work on; an empty backdrop blurs to nothing | A | AD note 2026-10-27 | C→S | — |
| CLY-02 | Repeated units read as clones | Vary the repeats: mirror every other one, turn some, leave some empty, change the dressing | Real spaces are used and uneven | A | AD note 2026-10-28 | C→S | — |
| CLY-03 | Proportions feel toy-like or vague | Model at real dimensions: rink 61 x 26 m with 8.5 m corners, stall pitch 120 cm, seat tread 85 cm and rise 40 cm | Scale cues (rows, posts, seams) only sell when their counts and pitch are right | D | NHL rink spec; measured refs | FIX | — |
| CLY-04 | Smooth slabs where a real thing has construction | Give each surface its build: board gaps, seat backs and pans per tier, cap rails, glass stanchions every 150 cm, fillets on every edge | Clay shows form through small shadows; construction lines are the detail the eye reads | A | — | C→S | — |
| CLY-05 | Cloth hangs as a flat sheet | Drape folds that grow toward the hem and are absent at the hold points; sleeves fold less than the body | A hung garment folds under gravity below its support | P | — | C→S | — |
| CLY-06 | Wrong shape found only after a GPU render (a round rink, a camera inside a wall) | Check shape and framing in a CPU preview first, with the real cameras | Cheap previews catch topology and framing errors before GPU time | P | project run r3c | FIX | — |
| CLY-07 | Sealed geometry leaks light (gaps between sections, open aisle tops) | Close every opening the set implies: aisle stairs that run up to the back wall, dividers between neighbouring walls | Leaks read as bright slivers in clay and break the set | P | project run r3b | FIX | — |
| CLY-08 | Foreground is empty in a close shot | Leave real objects a hand's width from the lens (glove, tape roll, puck, stick) and let them fall fully soft | Peering past near objects gives the frame planes (pairs with CAM-03) | A | AD note 2026-10-27 | C→S | RS |
| CLY-09 | Edge-on frames show thin plates or gaps behind the logo | Run the hero mass well behind the backplate face (here 48 deep, 22 behind); extrude backplate and rim deep | Turning shots expose every side wall; depth that isn't there shows as a gap | T | TD-1105 §2 | FIX | — |
| CLY-10 | A rebuild "looks close" but no one can say how close | Measure it: depth section along fixed cut lines and a height-vs-distance-from-edge profile, compared with the reference build | Turns "reads the same" into a number that can fail (here: 0.9-unit mean gap) | T | TD-1105 §10 | FIX | — |
| CLY-11 | Off-frame shots read darker than the rest of the clay set | A/B the same frame with the overhead part (ceiling, rig, canopy) hidden before blaming the light or the set. Hide off-frame overhead parts in clay | Overhead geometry shades a dome light's sky and darkens shots that don't show it | T | one project's clay A/B | FIX | — |
| CLY-12 | A floating part (ring, panel, plate) reads as resting on the surface below it | Give the float a dark ground or a shadow, then check it from every view. Dome-only clay cannot prove a float | A dome with no ground shadow shows no gap | T | one project's clay round | FIX | — |
