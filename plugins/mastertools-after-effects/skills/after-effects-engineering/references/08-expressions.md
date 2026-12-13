# 08 — Expressions (the third engine)

> Expressions are **not** scripts. They live on a property, re-evaluate **every frame**, and run in a different
> language engine than ExtendScript. Conflating the two is a classic bug. This file covers the engine truth, the
> common rigs, and per-frame cost. (Writing/clearing expressions *from a script* — backups, engine-match, escaping
> — is in `04-extendscript-rigor.md` §6.)

---

## §1 — TWO ENGINES, STATE WHICH ONE

- **Default engine = JavaScript (based on ECMAScript 2018; the Legacy ExtendScript engine is ECMAScript 3 — Adobe
  help, https://helpx.adobe.com/after-effects/desktop/work-with-expressions/expression-basics/legacy-and-extend-script-engine.html, accessed 2026-12-09)** since AE 16 / 2019. `const`/`let`, arrow functions, template
  literals, `Math` helpers, etc. are all fine here — the **opposite** of script (ES3) code.
- **Legacy ExtendScript engine** is opt-in per project (File ▸ Project Settings ▸ Expressions, or
  `app.project.expressionEngine` → `"javascript-1.0"` vs `"extendscript"`).
- **Always state which engine an expression targets**, and flag anything that behaves differently between them.
  Default to the **JS engine** and say so.

**Differences that bite when switching engines:**
- **Implicit return:** in the JS engine, the expression's value is the last evaluated statement; an `if/else`
  that doesn't assign to a single trailing value can behave unexpectedly — prefer assigning to a `var result`
  and putting it on the last line.
- **`$.…` / `system` / ExtendScript globals** are Legacy-engine features — don't use them in JS-engine
  expressions, **except three `$` members that Adobe lists as working in the JavaScript engine: `$.build`,
  `$.engineName` and `$.global`** (`$.engineName` is *not* supported in Legacy; same Adobe help page, accessed
  2026-12-09). The rest of `$` and `system` stay Legacy-only.
- **Number/string formatting** and some `Math`/`Date` edge behavior differ; test both if the project might flip
  engines.
- **Performance:** the JS engine is generally faster and is where Adobe invests; recommend it unless the project
  is pinned to Legacy for compatibility.

---

## §2 — THE SCRIPT vs EXPRESSION LINE

| | Script (`.jsx`) | Expression |
|---|---|---|
| Language | ExtendScript **ES3** | **Modern JS** (default) / Legacy ExtendScript |
| When it runs | on demand, once | **every frame**, live on a property |
| What it touches | the whole project/DOM (`app.project`) | its own property + referenced layers/comps/footage |
| Cost model | one-time | **per-frame × every frame rendered** |

Use a **script** to *set up* a rig (add controls, write expressions, build layers); use an **expression** to make
a value *react live*. A script that writes an expression must write syntax matching the **target engine** (`04`
§6).

---

## §3 — COMMON RIGS (JS engine unless noted)

- **Loop / cycle:** `loopOut("cycle")` / `loopOut("pingpong")` / `loopOut("offset")` / `loopOut("continue")`;
  `loopIn(...)` for the head.
- **Ease / remap:** `ease(t, tMin, tMax, vMin, vMax)` and `linear(...)` to map one range to another (e.g., a
  slider 0–100 → 0–360°). `clamp(v, min, max)` to bound.
- **Inertia / overshoot / bounce:** sample the last keyframe velocity (`velocityAtTime`) past the final key and
  decay it with a damped sine — the standard "inertial bounce" rig (Dan Ebberts / motionscript.com is the
  authority).
- **Wiggle:** `wiggle(freq, amp)` for organic motion; `temporalWiggle`/`seedRandom(idx, true)` for per-layer
  determinism. Mind the cost (§4).
- **Time / counters:** `Math.round(time * fps)`; build counters/timecode by formatting `time` or a slider; pad
  with a small helper. On 26.0+ you can read a property's *displayed* text via `Property.valueText` from a script
  for readouts (verify live).
- **Spatial / 3D:** `toComp`, `toWorld`, `fromWorld`, `lookAt(fromPoint, atPoint)` for camera/orientation rigs;
  dot/cross products for facing/lighting math.
- **Data / text:** `thisComp.layer("Data").text.sourceText` + parsing; `comp("X")` / `footage("data.json")
  .sourceData` (JSON) for data-driven graphics — "if you're typing a score into a graphic by hand, you're doing
  it wrong." CSV/TSV `dataValue` index order and other measured behaviour: §5.
- **Control rigs:** drive expressions from **slider/checkbox/angle/color** Expression Controls effects so the
  artist edits controls, not code. *"Every magic number in an expression is a future bug"* — expose it as a
  control or a comment.

---

## §4 — PER-FRAME COST (warn about this)

Expressions run every frame, so cost compounds:
- **`sampleImage`** (reads pixels) is expensive — avoid in hot paths.
- **`valueAtTime` / `velocityAtTime` chains** re-evaluate the referenced property's whole expression at another
  time — a chain across many layers multiplies fast.
- **Large `wiggle` networks** and deep cross-comp reference chains (`comp()`/`footage()` resolved every frame)
  add up.
- Prefer **baking** to keyframes (`Animation ▸ Convert Expression to Keyframes`) when a rig is final and the
  expression is costly, or move heavy logic into a one-time **script** that writes the result.

When delivering an expression, name the engine, comment any non-obvious math, expose magic numbers as controls,
and flag any construct whose behavior differs between the JS and Legacy engines. Authoritative reference:
motionscript.com (Dan Ebberts) and Adobe's Expression Language Reference — verify any newer expression API per
the freshness protocol (`00` §0).

---

## §5 — LIVE-TESTED IN THE JAVASCRIPT ENGINE (After Effects (Beta) 27.1.0.63)

Each line below was measured in After Effects (Beta) 27.1.0.63 with the JavaScript expression engine on 2026-12-10. None of it is a claim about After Effects 2026 (26.x), release 27.0 or the Legacy ExtendScript engine; re-test before relying on it outside 27.1.0.63.

- **CSV / TSV `dataValue([a, b])` is `[column, row]`, zero-indexed, header row not counted.** In a 3 x 3 CSV, `[0, 1]` returned column 1 of data row 2 and `[1, 0]` column 2 of data row 1; a TSV gave the same. An index past the last row or column errors "Invalid node index". The row-first reading of Adobe's example does not hold (live test, After Effects (Beta) 27.1.0.63, JavaScript engine, 2026-12-10).
- **`setKerning`, `setKerningType` and `setTsume` return a TextStyle and chain:** `.setTsume(50).setFontSize(77)` reached 77 with no error. The expression `tsume` getter reads 50 after `setTsume(50)` (a 0 to 100 scale; the scripting `TextDocument.tsume` reads 0.5 for the same text), and `setTsume(0.5)` read back 0. `setKerningType("manual")` throws (live test, After Effects (Beta) 27.1.0.63, JavaScript engine, 2026-12-10).
- **`setJustification()` can sit anywhere in a style chain.** Before `setFontSize`, before `setText`, or between them, it applied in all five orders tried, with no error (live test, After Effects (Beta) 27.1.0.63, JavaScript engine, 2026-12-10).
- **`sourceText.style` follows the current time.** With font size keyframed 40 at 0 s and 90 at 2 s, `sourceText.style.fontSize` read 90 at 3 s, the same as `getStyleAt(0, time)` and not `getStyleAt(0, 0)` (40) (live test, After Effects (Beta) 27.1.0.63, JavaScript engine, 2026-12-10).
- **`cam.zoom` works without `.cameraOption`.** `cam.zoom`, `cam.cameraOption.zoom` and `thisComp.activeCamera.zoom` all returned the camera's Zoom value (live test, After Effects (Beta) 27.1.0.63, JavaScript engine, 2026-12-10).
- **`thisComp.layer(thisLayer, -1)` is the layer above, `+1` the layer below** (live test, After Effects (Beta) 27.1.0.63, JavaScript engine, 2026-12-10).
- **`sourceRectAtTime(t)` takes layer time, not comp time.** On a text layer with startTime 4, `sourceRectAtTime(5.5)` measured the text shown at comp 9.5. Inferred from this result, not tested: on a layer whose startTime is not 0, pass `time - thisLayer.startTime` to measure at the current comp time (live test, After Effects (Beta) 27.1.0.63, JavaScript engine, 2026-12-10).
- **`hexToRgb` needs a string.** `hexToRgb(sourceText)` errors "Bad argument"; `hexToRgb(sourceText.value)`, `sourceText.value.toString()` and `sourceText.toString()` all work (live test, After Effects (Beta) 27.1.0.63, JavaScript engine, 2026-12-10).
- **A Point Control does not destructure directly.** `const [a, b] = effect("Point Control")("Point")` throws "TypeError: effect is not iterable". Reading `.value` first is the likely fix, untested (live test, After Effects (Beta) 27.1.0.63, JavaScript engine, 2026-12-10).
- **Array math works element by element:** `value + [10, 0]`, `[3, 4] * 2` and `value - [10, 20]` all behave as expected; `10 / [1, 2]` errors "second argument to div() must be a scalar" (divide an array by a number, never a number by an array) (live test, After Effects (Beta) 27.1.0.63, JavaScript engine, 2026-12-10).
- **Effect lookups by match name work.** `effect("ADBE Gaussian Blur 2")("ADBE Gaussian Blur 2-0001")` read the same Blurriness as the display-name form, as did `thisLayer("Effects")(...)` and `thisComp.layer(...)("Effects")(...)`; a bare `("Effects")(...)` with no layer before it errors (live test, After Effects (Beta) 27.1.0.63, JavaScript engine, 2026-12-10).
- **`lookAt` sign for art drawn pointing +X.** Controls: with no offset, `lookAt(from, at)` aims the layer's +Z axis at the target and the reversed order `lookAt(at, from)` aims it away. For +X art, `lookAt(from, at)` needs Y Rotation -90, and `lookAt(at, from)` needs +90 (live test, After Effects (Beta) 27.1.0.63, JavaScript engine, 2026-12-10).
