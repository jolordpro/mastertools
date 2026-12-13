# Profile match: reproduce a baked shape by measurement (step 7)

A pattern, not a script. Each scene's hard part is different, so write a small probe for it each time,
following the steps below. Typical case: a remeshed logo body with no generator left (trap 2), where a
first guess names one tool and the measurement points to another.

## When to use it

The readout's `mesh` section shows a baked body (remesher edge lengths, no generator), or a generator whose
look can't be explained from its settings. The goal is the recipe, not a copy of the mesh.

## Steps

1. **Measure the reference one way.** Pick one measure that captures the shape, and write it down before
   building anything. For a logo face: height of the front surface against distance in from the outline
   edge (a fixed grid, the median height per ring), plus a slope histogram (each face's angle from facing
   the camera, 10° bins). Sample the surface, not only points (trap 1).
2. **State the hypothesis as settings.** For example: an Extrude with a front cap bevel of type Curve, a
   stated size, depth and segment count. Name each setting by its constant (`CAPSANDBEVELS_STARTBEVEL_TYPE`,
   ...) from the readout's `gens` section, so the decode is checkable (step 2 of the skill).
3. **Bracket it.** Build 4 to 8 variants in a new in-memory document (`c4d.documents.BaseDocument()`),
   on the reference's own outline (export it from the readout's spline data to JSON first). Vary one or two
   settings at a time: type (Chamfer, Curve, Solid), size, depth, segments, constrained or extended.
4. **Measure each variant the same way** as the reference. Same grid, same rings, same bins. A different
   measure makes the comparison meaningless.
5. **Score the gap.** Per ring: |variant height − reference height|. Report the worst ring and the mean.
   Keep the closest. Label the recipe M+T and write the gap beside it ("Curve, size S, depth D: within
   0.2 units on every ring").
6. **Prove the measure can fail.** One variant that should miss (a different bevel type, say) must score
   clearly worse. If every variant scores the same, the measure is blind; fix it before trusting the winner.

## Rules

- Never save a scene. Build in a new in-memory document, through c4dpy, no render needed.
- Write the results into the teardown's output folder, beside the readout.
- One probe per hard part. Don't grow it into a general tool until a second scene needs the same one.
- The reference measurements go in the probe's output, so the comparison can be re-run without the scene.
- Bracket on the real outline, holes and all. On the scene tested (live test, C4D 2027 + Redshift,
  November 5, 2026), the outline without holes matched within 0.9 units and missed by 3.5 once the holes
  were cut.
- The bevel's segments may be hidden under a remesh on top; read the remesh edge lengths from the `mesh`
  section before judging segment counts. Which remesher was used stays a guess (P) unless the file says.
