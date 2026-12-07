# Vision protocol

Pixels are /elevate's weakest evidence. Ground every note to a mark, and say when something can't be judged.

## Frame prep
- **Key frames:** send 3–5. For logo work that means approach, mid, resolve and hold; otherwise the hero frame plus one frame before and one after.
- **Size:** long edge ≤ 2576 px. Anthropic's API docs list this high-resolution tier for Claude 4.7+; other models cap near 1568 px. The claude.ai apps may downscale differently (not verified), so never rely on sub-pixel detail.
- **Crops:** add 1:1 crops (no scaling) of the main bevel or edge, the smallest type, the brightest highlight, and any large gradient.
- **Dark frames get lifted crops.** When a frame's median luma is below about 40 (0–255), every crop also gets a gamma-lifted copy (gamma about 2.2, keep the unlifted one). Make construction calls (what is raised, cut, stitched, printed, which material) on the lifted copy; judge value and mood on the unlifted one (T: in one remake study at median luma 22, the lifted crops overturned two plan calls both readers had made at normal brightness).
- **Grid:** overlay a labelled grid (columns A–D, rows 1–4) on each frame with `scripts/frame_prep.py`. Keep an unmarked copy.
- **No overlay possible** (no shell, or MCP-rendered images that can't be saved): cite cells of an imagined 4×4 grid on the raw frame (A–D left to right, 1–4 top to bottom). Lower confidence one step. If an edge or small type matters, ask for a 1:1 crop.

## Whole-frame defect sweep (before the mark)
- Cut 4x crops of every large surface in the frame, not only the mark: set pieces, floor, background rock or ice.
- Look for square or straight-edged patches of a second texture (MAT-14), texture patches bigger than the hero's details (MAT-15), seams and overlaps.
- Why: on one carved-ice logo shot (2026-10-30) the critique checked only the logos. The art director found snow squares and oversized frost by eye. A defect the user finds first is a miss.

## Zoom pass (after the whole-frame look)
- Mark suspect regions on the whole frame, crop each from the full-resolution original (`sips` or `ffmpeg`), and read the crop before ruling. This sits on top of the fixed 1:1 crops above, which are picked before looking. Suspect crops are picked after.
- A defect (firefly, banding, bevel streak, fringing, smallest type) may be called absent only after a full-resolution look at that region. A clean whole-frame read doesn't prove it.
- Why: Claude reads images downscaled (about 2,500 px on the long side at most), so detail on a 4K frame can vanish. Anthropic's crop-tool cookbook reports a large gain on a chart benchmark with on-demand crops: https://platform.claude.com/cookbook/multimodal-crop-tool (not a measure of frames; the proposed test is one review of a frame with a known firefly, with and without this pass).

## Measuring stepped edges
- Measure a stepped (aliased) edge as edge error against a 4x-supersampled render of the same frame. Place the crops by template match, not by a guessed box. Don't use edge-gradient p99: it rises with supersampling, so it scores the better render worse.

## Note grounding
- Every note cites a frame and grid cell ("F3·C2") or a crop ID.
- Before output, run a second pass: re-check each note against its mark. Drop any note whose location doesn't hold, or relabel it.
- When the readout and the pixels disagree on a parameter, trust the readout and say so.

## Not judgeable from stills (flag X; don't guess)
- Grain structure
- Banding in 8-bit previews
- Sub-pixel aliasing
- Motion blur quality
- Easing and timing (ask for the ease readout or a frame strip, then hand to `motion-critique`)
- Flicker

## When the read doesn't move (CGI ladder)
The user's complaint repeats after a round ("still looks too CGI"): work on a different layer of cause next round. Go in this order and stop at the first layer that fails:
1. **Light behaviour:** fill colour (a blue dome fill on a warm set), haze or atmosphere, lights that light nothing, a single cast, focus depth that reads miniature, fake background plates (baked bokeh dots, particle screens; LGT-26).
2. **Geometry:** primitives, repeats, missing wear and construction detail (CLY rows).
3. **Surfaces:** seams, texture scale, streaks (MAT-13 to MAT-15).
4. **Finish:** grain, lens, black level (FIN rows).

## Deep mode
1. A fresh reviewer (a helper with no sight of the earlier notes) reads the finished frames blind and writes its own findings.
2. Every finding, from both sides, is re-checked against pixels: a crop, a measure, or a frame diff. Findings that fail are dropped, not softened.
3. Each kept finding carries its origin after the ID: `[Claude]`, `[Reviewer]`, `[Both]`, or `[Pixel]` (found by a measure alone). The origin tag is separate from the evidence label; a `[Pixel]` finding still takes M beside its move's label.
4. For motion, the deep pass also reads composition across the cut, not only the stills. Tempo and transitions are `motion-critique`'s, run in the same deep pass.
5. No helper can start in this session: do a second pass yourself after a fresh re-read of the frames only, tag it `[Claude-2]`, and say the pass was not blind.

## Blind same-shot check (reimagine mode)
Brief for the helper. It sees only images: the old frame and each sketch, labelled A, B, C. Never the author's board text, slot table or reasons, which argue their own case.
1. For each sketch, answer "same shot or different shot?" in one line. **Same** means the set, viewpoint and story are the old shot's, and only the light, grade, finish or choreography changed. A relit, regraded or re-timed copy is the same shot.
2. Check each sketch against the fixed list it is given: the brief's subject in frame, brand marks as drawn (moved is fine, redrawn is not), copy, length, delivery size and safe areas, keep lines. Name any break.
3. Say whether any two sketches would fail for the same reason.
4. Return one line per sketch: `A · same|different · list ok|breaks <item> · <one-line reason>`.
The author redraws any sketch called the same, or that breaks the list, before the user sees the board. No helper can start: say the check was not blind, and do it after a fresh look at the images only.

## Confidence
- **High:** visible in both frame and readout.
- **Medium:** frame only.
- **Low:** inferred. Phrase it as a question.

Sources: SETMARK, DUAN24, ANT-VIS (see `sources.md`).
