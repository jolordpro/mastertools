# Teardown traps

Each one cost a round in a real teardown. The fix is the line after the dash. Source, unless marked: live
tests during one teardown of a finished logo scene, C4D 2027 + Redshift, November 5 and 6, 2026.

## Geometry
1. **Point sampling misses big flat faces.** Reading only a mesh's points gives empty depth profiles where one
   polygon spans the cut. The first profile run read zeros. Sample along polygon edges densely (the readout
   steps every 1.5 units) or sample surfaces.
2. **Baked meshes hide their recipe.** A remeshed body has no generator left. Measure slopes, profiles and edge
   lengths, then reproduce the shape (`profile-match.md`) instead of naming a tool. A "Volume Builder" guess
   was wrong; a Curve cap bevel matched within 0.2 units.
3. **Half-size values.** A Rectangle spline's "radius" is half its width; notes copied from it carried half-size
   numbers. Re-read sizes from the generator cache, not the spline's fields.
4. **Generators read before the cache is built return nothing.** Run `ExecutePasses` at the frame being
   measured before reading caches or world matrices.

## Lights
5. **Two lights at one spot are usually light linking.** Read each light's exclusion mode and list before calling
   it a doubled light. Energy alone hides it: one copy lights the set, the other only the hero.
6. **Light-linking lists hold objects, not names.** A rebuilt hero under a new null falls outside the lists and
   takes the set's lights. One rebuild lost about a third of its colour saturation this way; it was misread
   as a material problem.
7. **Energy is intensity × 2^EV only when Normalize is off.** Read the Normalize switch before comparing lights.
8. **Solos don't add up if something else emits.** Emissive materials are in every solo. Render one frame with
   every light off and subtract it (N − 1) times before comparing the sum to the full render (`solo_sum.py`
   does this). The denoiser isn't linear either, so `light_solo.py` switches it off in memory. Bloom, flare and
   streak post effects aren't linear either: if a sum fails on a scene that uses them, switch them off too.
   Still open: on the scene tested, the sum missed by 8.3% (median pixel 23%) with the none frame black,
   denoise off, post effects off and the intensity clamp off. Pixels lit by one light were 16% brighter in
   the full render than in that light's solo. Cause not found. Treat a solo sum miss under 10% as
   "unexplained", not as a missing light.

## Materials and textures
9. **A texture that fails to load may be unwired.** Check the node graph before calling it a defect. On the
   scene tested, a fabric material carried a PSD that failed to load in C4D 2027 but fed nothing.
10. **Duplicate parameter names.** Three Redshift parameters are all called "Denoising". Read and report by ID.

## Running headless
11. **Third-party video posts.** A plug-in post effect (Magic Bullet Looks, for one) may be missing on the
   render machine or change the image. The probes drop video posts whose names are in `DROP_POSTS` (default
   "Magic Bullet") from the in-memory copy and log what they dropped.
12. **c4dpy and unusual paths.** c4dpy can fail to start a script from a folder whose path holds unusual
   characters (live test, C4D 2026, October 2026, on a path holding a non-ASCII symbol). Copy the `scripts/`
   folder to a plain path and run it from there. Data files (scenes, textures) stay where they are: pass
   absolute paths.
13. **`c4d.utils.MatrixToHPB` returns a Vector, not a list.** The first motion section crashed iterating it.
   Read `.x .y .z`.
14. **c4dpy turns `sys.exit(n)` into 1.** End normally on success; use `os._exit(n)` for a named failure code.
15. **The scene's save path.** A delivered scene's output path points at someone else's folders. Probes switch
   off saving in memory (`RDATA_SAVEIMAGE` off) and write their own PNG and `.f32` files into `OUT`.

## Reading the result
16. **Single-scene numbers are M, never rules.** Upgrade a pattern only when a second scene shows it.
17. **Readout frame matters.** Lights, caches and the hero's matrix are read at `FRAME` (default: the frame
   where the hero is most square to camera, found from the motion pass). State the frame in every table.

18–19. (Retired: they applied to a render-queue wrapper these scripts no longer use.)

20. **Every light off is not dark.** With no light on, Redshift's "Default Light" switch (render settings,
    ID 5022, on in the scene tested) lights the frame. The tested scene's "none" frame came out fully lit
    (mean 0.19, brighter than any solo) and the solo sum missed by 442%. `light_solo.py` keeps one
    zero-intensity light on for that frame; `solo_sum.py` prints a note when the none frame is brighter than
    the dimmest solo.
