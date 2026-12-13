---
name: motion-critique
description: >-
  Expert critique of motion work: UI transitions, broadcast
  opens, logo stings, After Effects comps, Lottie/Rive files, reels, animation
  code or a motion spec. Turns vague reactions ("feels slow", "cheap") into
  mechanical diagnoses and notes with values, and runs a temporal QA pass. Owns the timing, easing, holds, speed and playback of a Cinema 4D or
  After Effects shot, including the motion half of an /elevate run on a moving
  shot. Use for "critique this animation", "give me notes", "why does this feel
  slow/floaty", "motion QA", pasted AE keyframes or
  easing curves, scoring motion quality, and a fix round on
  motion: notes on a render's timing, holds, read time or broadcast checks lead
  to a new version ("fix these", "make v10 from my notes"). Not for how a single
  frame looks: light, materials, bevels, colour (elevate). Not for render
  defects that change frame to frame, such as flicker or noise boil (redshift,
  shakedown). Mixed notes, or a vague note such as "cheap" on a C4D or AE shot,
  load both.
---

# Motion critique

Motion critique is the job of converting a viewer's reaction into a mechanism, and a mechanism into a change that can be tested. "Feels slow" is a symptom. The cause lives in velocity distribution, hold placement, overlap, hierarchy, or frequency, and the fix lives there too. This skill gives you the diagnostic vocabulary, the review sequences, and the output formats to do that at a senior level: precise, kind, causal, and short enough to act on.

Core stance: judge meaning first, mechanics second, polish last. A beautifully eased animation that communicates the wrong thing, or the right thing to the wrong place in the viewer's attention, is still wrong. Lower levels of craft judge the animation, higher levels judge the behavior or the viewing experience, the highest judge the system that produces it.

## Step 0: be honest about what you can inspect

You usually cannot watch motion. Establish what you actually have before critiquing, and say so in one short clause at the top ("Reviewed from the code; nothing watched."), not a method or confidence preamble. When the input is code, give fixes as code the user can paste, not descriptions of code; keep computed figures to the ones that change a decision.

| You were given | What you can truthfully do | What to ask for to go further |
|---|---|---|
| Video file / GIF / live prototype you can actually view or step through | Full temporal review, with frame references, but only after extracting every frame (`ffprobe` for the exact frame rate, then `ffmpeg -i in.mp4 -vsync 0 frames/%05d.png`) and measuring positions across the whole sequence. Never judge timing from a few sampled frames or a few seconds of playback. Motion blur smears positions, so measure on blur-free frames or from keyframes when available. If you cannot extract frames, say so and limit verdicts to composition, type and colour. A detail defect seen in extracted frames (firefly, banding, small type) is never ruled absent here; it goes to the zoom pass in `elevate` or `shakedown` | Nothing, unless sound or reduced-motion states are missing |
| Stills or a storyboard | Composition, hierarchy, key poses, typography, safe areas. No timing, spacing, or physics verdicts. | A 0.25x screen recording, or the first, middle and last frames plus the duration |
| AE keyframes, expressions, graph-editor numbers | Analyze directly: ease influences, speed curves, overlap, offsets, expression behavior | Speed-graph screenshot, comp frame rate, the layer's keyframe list |
| CSS / JS / Lottie JSON / Rive / token file | Read the curves, durations, delays, properties animated, spring constants, reduced-motion handling, interruptibility. Computing settle times and running a local probe page to read computed styles both count as inspection; label them "computed" and "probed", distinct from "watched" | A screen recording, plus the trigger and the content it runs on |
| A description or spec only | Critique the intent and the spec's completeness; flag unknowns | The footage, or at minimum duration, trigger, start/end states |

Never describe how something "looks" or "feels" from a source you did not see. Phrase inspectable findings as predictions ("with ease-in on an entrance, the first ~40% of the 400 ms is spent below perceptible speed, so I would expect it to read as slow to start") and mark them as predictions. Finish with the exact capture that would upgrade the review.

## Pick the mode

Infer the mode from the request; if two fit, do the lighter one and offer the other.

- **quick-notes**: "give me notes", "thoughts?", a pasted snippet or short clip. 3 to 7 prioritized notes, no scorecard. Default when unsure.
- **full-review**: "review this properly", a deliverable heading to sign-off. Structured review plus the 12-dimension scorecard (`references/scorecard.md`).
- **team-critique**: "run a crit", "mentor my designer", "how do I give this feedback". Facilitation script plus mentoring framing. Kind, specific, and leaves the maker with agency.
- **qa-pass**: a build, render, or implementation to verify against intent. Temporal QA checklist with pass/fail/needs-capture per item (`references/review-protocols.md`).
- **calibrate**: "what does good look like", "teach the bar". Show the same element at four quality levels so the gap becomes visible.
- **fix-round**: the user's motion notes plus a build ("fix these", "make v10 from these notes", "look for these kinds of details"). Notes name what to fix; the skill still owes its checks. Look notes in the same batch go to `elevate`. See "Fix round" below.
- **system-review**: a token set, brand motion spec, or a whole site/app's motion ("does my motion system hold up?"). Review the system, not one moment: vocabulary (are there owned verbs or only curves?), semantic roles by frequency tier, declared versus perceived timing, coverage (states, focus, touch, reduced motion), doc-versus-code drift, and defects. Score absent mechanisms as absent and mark them provisional. Hand redesign work to `motion-system-architect` and portfolio scoring to `motion-evidence-audit`.

### Fix round

User notes name the problems, so the job feels like a build. The skill's checks still apply, and they are the part that gets lost: a checkpoint written before compaction that lists only build steps drops them.

1. **Load what the notes ask for.** When the request says "find more", "what else", "these kinds of details" or similar, read `references/failure-modes.md` and `references/lexicon-and-diagnosis.md` before planning, and hunt the same kind of problem across the whole piece.
2. **Write the owed checks first.** Before building, add an "Owed checks" list to the project's `PROGRESS.md` `## Now` checkpoint: every user note, every extra finding, the Broadcast pass items (when the dialect is broadcast), and the timeline table. Each check says how it will be measured. Build steps go under it, not instead of it. Sort each note into look or motion there: motion notes are this skill's, look notes (light, materials, bevels, colour, finishing) are `elevate`'s when it is installed, and a mixed batch loads both. A vague note ("cheap", "off") counts as mixed until a check shows which layer it is. When no note is about motion, write `Verdict: no motion notes; handed to elevate`.
3. **Build**, one note at a time, with a Keep line per note so the fix doesn't break what works.
4. **Run the owed checks** on the rendered frames, not on the plan. For broadcast, run `python3 -I "${CLAUDE_PLUGIN_ROOT}/skills/motion-critique/scripts/broadcast_check.py"` (see the Broadcast pass below), measure by hand what it doesn't cover (format, audio sync to the settle) and mark any item that can't be measured as not run; the brief and tool items were settled in step 2. Tick each item in the checkpoint as it passes.
   Re-run every earlier round's checks on each new version before encoding, not only this round's notes. List colour meanings (for example green = verified) in the notes, so new UI is built against them. When a fix lands, sweep every shot for the same defect class.
   **One ledger per shot.** When the shot has a round ledger (`elevate/ROUNDS.md` or the project's PROGRESS.md), write this round's results into it, one line per note, tagged `motion`. Read it wherever the project keeps it, never move an existing file, and never start a second one. A keep is what the user says to keep, picks, or says not to change. Praise ("much better") means the direction works; keep pushing it.
5. **Output**: the quick-notes template, with each owed check's result (pass, fail or not run, with the measurement) and the Skill steps line.

### Reimagine mode (fix rounds)

When the notes ask for a different move, not a better one ("reimagine", "start over", "from scratch", "not different enough", "same thing again", "too safe"), the fix list pauses and the round runs Reimagine mode (the same steps as `elevate`'s, so they hold without it): fixed list first, the old move in four slots, three sketches, the blind same-shot check, recommend the strongest. For motion the slots read: idea (what is on screen), viewer (camera path and framing), action (choreography and timing), world (light, material, setting). Sketches are boards of key frames or a blockout, not finished renders, and the blind check sees those images only. A new curve or new timing on the same camera path and the same layout is the same move. Unclear words (redo, rethink, bolder, recreate) get the poll "Polish this move, or a new move?" first. Hold renders until one notes file has `Mode: reimagine` and the four slot rows as a table.

## C4D and AE shots: the motion half of /elevate

One rule sorts every note on a rendered shot:

| Question | Owner |
|---|---|
| Can one frame show it? (light, material, bevel, colour, framing, type in the frame, finishing) | `elevate` |
| Is it about how things move, across two or more frames? (timing, easing, spacing, holds, speed, overlap, cuts, read time, sync) | this skill |
| Do pixels change from frame to frame because of the render? (flicker, noise boil, firefly crawl, matte chatter) | `redshift` or `shakedown` |
| Is the note vague? ("cheap", "off", "flat") | both, and the round ledger records which layer was tested |

- **This skill is the one playback owner.** `elevate` keeps running on moving shots: it does the look, then loads this skill for the motion half in the same run. Its output carries `Motion: → motion-critique · <run, notes in this file | not run: why>`.
- **Same file.** In an /elevate run, write this skill's notes into the same notes file as elevate's, under its `Motion:` line. `elevate` passes its readout's default-ease count here; read the eases from the readout (Step 0, AE keyframes row).
- **Cite a MOT ID where one fits** (`references/broadcast-moves.md`: MOT-08, MOT-12, MOT-13), so the user sees the same names across rounds. `elevate`'s `references/motion-timing.md` lists the rest.
- **Camera.** How the camera travels is judged here. How to build and check a C4D move: `elevate`'s `references/camera-moves.md`, when the C4D module is installed. Framing and focus in a frame are `elevate`'s Camera line; for a move it is written for the end frame and each hold.
- **One Look line, one table.** In an /elevate run, `elevate` writes the `Look:` line and the look rows of the last-round table. This skill runs the look check on the key frames, adds motion rows only, and hands a light or colour fix it finds (a hotter thing than the hero) to `elevate` instead of writing it as its own note 1.
- **Calibration.** When the user keeps approved motion critiques as examples, read the ones that match the shot type first and print `Motion calibration: <none fit: <shot type> | matched: <ids>>` (worded so it never stands in for elevate's own `Calibration:` line in a shared file).

## Checks on rendered work

When frames or a clip exist, these run on every round, and each shows itself as a line in the output so a skipped check is visible. They don't apply to code, token or spec reviews. They are new and still on trial: when one decides a note, say so.

**Look before the notes.** Before the first note:
1. **Point at the user's words.** For each thing the user's notes name, mark it on the frame (cell plus a crop) and write it back in one line: "The user's '<word>' = <thing> at <cell>". If a word could point at two things, name both and pick by the frame. If the frame can't settle it, ask before changing anything.
2. **Blur and shrink.** Make a blurred copy (Gaussian, radius about 2% of frame width) and a 200 px-wide thumbnail of each hero frame. Write: "Eye lands: <cell, thing>, then <cell, thing>."
3. **The hero must win.** If the eye lands first on anything but the hero, that is note 1. Then, on the unblurred frame, check that the hero's lit face holds the brightest values and nothing outside it is hotter. When something else is hotter, the first move quiets that thing. Lifting the hero comes second.
4. **Show it.** Add one line to the output, above note 1: `Look: the user's words → <cells> · eye lands <cell> · hero wins | loses to <cell>`. A missing line shows the step was skipped.
For motion, run this check on the key frames.

**Last round's notes come first.** On round 2 and later, the notes open with this table, before any new note:

| # | The user's words (exact) | What changed | Same-frame pair | State |
|---|---|---|---|---|

- One row per note the user gave last round, numbered, their words copied exactly.
- **Same-frame pair:** the same frame and region from the last render and this one, side by side at delivery size. For motion, the same frame numbers, plus every frame where the problem showed last time.
- **State:** fixed, partly (say which way it missed: too little or too much) or not fixed. Partly and not fixed go to the top of the new notes.
- **No pair, no "fixed".** A state never comes from the plan, the build log or a script's pass. Only from the pair.
- **Same kind, elsewhere.** For each fixed row, look for the same problem in the rest of the frame or clip. A fix that covers one place is partly.
- **A find stays a note.** A problem the frames show goes in the notes at its rank, even when the fix touches something approved earlier. Name the approval in that note and ask there.

**Watch, then measure, then trust.**
1. **Step through every frame** at delivery size: a contact sheet of every frame for pieces up to about 10 s, or every frame of each move for longer ones. Write what changes between frames that isn't meant to: a pop, a blink, a blank frame, a lone character, a hop.
2. **Watch it play** at 1x, 0.5x and 2x, and write one line per speed. If no player runs at speed, make 1x, 0.5x and 2x clips with ffmpeg and step them. For thin type and fine lines, measure flicker on a crop of the type, frame to frame, at delivery size. "All frames measured" is not "watched". A shimmer or flicker you predict but can't see goes in the notes as a ranked owed check, not only in the Watched block.
3. **Test each detector on a known bad frame first.** Any script or threshold (a rise count, a speed limit, a flash check) runs first on a frame or clip that has the defect, made by hand if needed. If it doesn't fire there, its silence means nothing: mark it "not run".
4. **Show it.** The output carries `Watched: 1x · 0.5x · 2x · every frame <n of n>` and `Detectors tested: <name: fired on test | not tested>`.

**Whole-move rhythm.** Before stop-by-stop notes, plot the camera's speed over the whole move and count its rises and falls. One move rises once and falls once. More than that reads as stop-and-go. The fix is one move or cuts, not softer stops.

## Pick the context dialect

The right priorities differ by where the motion lives. Identify the dialect early; `references/context-dialects.md` has the detail.

- **Product UI**: state truth, interruption, latency, frequency, input coupling, reduced motion. Duration is a budget spent on every use.
- **Broadcast / brand / sting**: legibility at distance, TV safe areas, read time for on-screen text, live-data robustness, photosensitivity (flash and pattern) risk, sound sync, how it plays at the channel's frame rate and in the show's rhythm.
- **AE toolkit / template / rig**: what happens with other people's content, expression robustness, controls exposed, naming and structure, render cost.
- **AI and agent states**: uncertainty, progress honesty, interruption, "thinking" loops that imply certainty they do not have.
- **Brand-led web** (portfolio, marketing site with UI components): mix the two. Showcase moments follow brand reasoning; anything a visitor triggers repeatedly (hover, nav, buttons) follows product-UI reasoning. Map each motion to a tier before judging its timing.

**Broadcast pass.** When the dialect is broadcast, run these before writing notes, because they are where product-trained reviews go wrong. When rendered frames exist, run `python3 -I "${CLAUDE_PLUGIN_ROOT}/skills/motion-critique/scripts/broadcast_check.py"` first: it measures safe areas, text hold time, flash and red-flash risk, pattern risk and thin-line shimmer, reads the speed of any horizontal scroll, and prints pass, fail or not run per item. Without `--plate`, `--alpha` or `--text` it still checks title safe from near-white type on the last frame (a crawl that spans the frame is checked top and bottom only); coloured type and action safe need those options. Shimmer fails when 5 or more thin lines pulse over 5% in brightness, back and forth 2+ times a second, in the settled second half: the sign of fine lines moved by less than a pixel a frame. The scroll readout names the nearest whole-pixel speeds when a crawl's speed is fractional. It needs ffmpeg and ffprobe, and it screens only: a pass is not a certified photosensitive-epilepsy (PSE) test. A script gets run; a checklist gets skipped.
1. **Format first.** Note the delivery format (resolution, frame rate, interlaced or progressive) and the network's safe-area spec; if not given, ask, and state the assumption you used.
2. **Safe areas by number.** SMPTE ST 2046-1 for HD: safe title is the central 90% (5% each side: 96 px left and right at 1920, 54 px top and bottom at 1080); safe action is 93% (3.5%: about 67 px and 38 px). Say which zone an element is in with the arithmetic. Then check screen furniture (bug, score bug, ticker) that will sit on top of low elements.
3. **Read time from everything on screen.** Count all words visible at once (name, title, stat, label), not only the longest line; convert frames to seconds at the stated rate; compare with 160 words per minute (a subtitle ceiling, borrowed for graphics) and a 1 s floor; viewers splitting attention with live action need the margin. Say whether the hold is long enough. Numbers and sources: `references/broadcast-thresholds.md`.
   At plan time, count the on-screen words before adding any UI text, and show the read-time cost when you propose it.
4. **Sync to the settle.** Compare each audio hit with the frame the key element finishes moving. Sound for motion pieces: `references/sound-design.md`.
5. **Contradictions in the brief.** If the spec contradicts itself (a "full-frame" element with a lower-third safe-area rule, a duration that does not add up), flag it before the notes.
6. **Tool translation.** An After Effects ease is not a CSS keyword: AE "ease in" influence decelerates into the keyframe, while CSS `ease-in` accelerates. AE Easy Ease defaults to 33.33% influence, and influence cannot be set below 0.1%. Name the per-keyframe values you want.
7. **What does not transfer.** No feedback loop, so product "responsiveness" rules do not apply; WCAG contrast ratios are a useful guide on live video, not a broadcast standard; repetition tier still matters (a lower third runs dozens of times a show).
8. **End with a revised timeline.** For any time-based piece, close with one consolidated table (frame or timecode, event, change) so the animator can rebuild from it.

Be candid that most of the research behind this skill comes from product UI practice (platform guidelines, HCI studies). Where a product-UI rule does not transfer to broadcast (for example "frequent actions should be near-instant" or "never block the user"), say so and apply the broadcast reasoning. A 12-second open that would be an abomination in an app can be exactly right for a show, if it earns its time.

## The review sequence (meaning to mechanics)

Run this in order, even for quick notes; compress, do not skip.

1. **Intent**: What should the viewer understand or feel? Where should attention go, and in what order? If the maker cannot say, that is note number one.
2. **Event structure**: What is the state change or story beat? What is the primary event, and what supports it?
3. **Attention route**: Acquire, emphasize, transfer, release, recover. Where does the eye land first, second, third, and where does it rest? What moves in the periphery?
4. **Temporal mechanics**: Duration versus velocity profile (peak position, tail, abrupt stops), holds, overlap, delay versus duration, rhythm.
5. **Spatial and physical logic**: Origin, destination, path, continuity, weight, overshoot, common-fate grouping (do things that move together belong together?).
6. **Graphic and typographic integrity**: Legibility in motion, read time, mask and morph logic.
7. **Robustness**: Interruption, reversal, real content, repetition, frame rate and performance, live data.
8. **Accessibility and safety**: Reduced-motion branch that keeps meaning, flash and vestibular risk, motion as the only channel.
9. **Fit**: Brand ownership and distinctiveness, system fit, reproducibility, implementation cost.

Full detail and the temporal QA playback protocol: `references/review-protocols.md`.

## Turn reactions into diagnoses

When the user (or a viewer) offers an adjective, do not echo it. Ask which variable it implicates, then confirm with a test. The lookup is in `references/lexicon-and-diagnosis.md`; the shape of it:

| Reaction | First suspects | Quick test |
|---|---|---|
| "Feels slow" | Peak velocity late; long ease-in on an entrance; long ease-out tail; over-long hold; delay doing the work duration should; stagger tax | Watch at 2x. If it now feels right, the problem is distribution, not total time |
| "Floaty" | Under-damped spring; long low-velocity settle tail; no weight cue | Scrub the last 25%. How much real movement is left? |
| "Busy" / "chaotic" | Concurrency over the attention budget; several equally salient onsets; no lead | Freeze at 20/50/80% and count regions changing |
| "Cheap" / "not premium" | Default easing, uniform timing, linear fades, no hold, template-ish choreography, overshoot nobody asked for, weak resolution | Strip it to one move and check the curve and the landing |
| "Generic" | Motion carries no ownable behavior; logo, color and type are doing all the work | Distinctiveness test (see protocols) |
| "Glitchy" / "looks like a glitch" | A sudden speed change (a drop to about a third of the speed in 4 frames reads as a glitch, not slow motion); a value or digit shown partly through a mask; a blank frame in a swap; a one-frame pop | Step the frames around the change and plot speed per frame; a ramp that short needs more frames or a cut |
| "Jittery" / "stuttery" | Dropped frames, a fractional speed on fine detail, a critical speed for the frame rate (judder), a repeating pattern aliasing, keyframe off-by-one, mixed frame rates, interpolation switching | Frame-advance through the stutter; `"${CLAUDE_PLUGIN_ROOT}/skills/motion-critique/scripts/move_speed.py"` for the speed (lexicon section 8) |

Treat the first suspect list as hypotheses. Say which you think is most likely and why, and what would disprove it.

## The note format

Every substantive note has five parts, in this order. Short notes can fold them into two or three sentences, but the logic should still be there.

1. **Observation** (mechanical, specific, located: timecode, layer, property)
2. **Perceptual effect** (what a viewer will experience)
3. **Why it matters** (against the stated intent)
4. **Change** (concrete, with values where you can: ms, frames, percentages, influence, stiffness/damping)
5. **Keep** (what is working and must survive the fix). Every note ends with a `Keep:` line, even a short one; it is the part that protects the good work during the revision.

Two formulas help keep them honest:

- "The motion is doing X, but the design needs Y, so I would change Z."
- "The intent is X. It currently communicates Y because of Z. I would test A, which should preserve B while improving C."

Example, in short form: "The headline spends 11 of its 18 frames below 15% of peak speed (ease-in on an entrance), so it reads as hesitant and the viewer waits to read. The open needs to feel decisive. Try fast-in/slow-out at roughly 80% influence out, 20% in, and hold the landed state 6 frames longer so the read time survives. Keep the 4-frame overlap with the subhead; that handoff is the best moment in the piece."

Note quality rules:
- Give a number or a direction with a bound. "Shorten it" is weak. "Take 4 frames off the tail, not the front" is useful.
- Offer a test, not an edict, when you are inferring. Flag confidence: sure, likely, check.
- Prioritize. Lead with the one change that moves the piece most; label the rest as polish. Cap quick-notes at about seven.
- Say what works. Specific praise is a diagnostic too, and it protects the good parts from the revision.
- Separate "wrong for the intent" from "not my taste". Label taste as taste.
- Critique the work and its effect, never the maker.

## Output templates

**quick-notes**
```
What I could inspect: <one line, per Step 0>
Read in one line: <what the motion is trying to do and whether it does it>
Rendered work only: <round 2 and later: the last-round table>
  Look: the user's words → <cells> · eye lands <cell> · hero wins | loses to <cell>
  Watched: 1x · 0.5x · 2x · every frame <n of n>
  Detectors tested: <name: fired on test | not tested>
Notes (highest impact first):
1. <observation -> effect -> why -> change>
   Keep: <what must survive this fix>
...
Works well: <1-2 specific things>
To go further, capture: <exact asset>
Motion calibration (C4D or AE shot): <none fit: <shot type> | matched: <ids>>
Skill steps: <used> · skipped: <what, and why>
```

**Skill steps line** (every mode ends with it): the steps of this skill that ran, the ones skipped, and why. One line. The user should never have to ask what was skipped.

**full-review** (lead with the top 5 notes; put the long tail after the plan so the review stays actionable)
```
Scope and evidence: <what was inspected, confidence ceiling>
Intent and context dialect: <stated or inferred; flag inference>
Verdict: <2-3 sentences: ship / revise / rethink, and the single biggest lever>
Findings by sequence stage: <only stages with findings; note format, each ending with Keep:>
Scorecard: <12 dimensions, 1-5, each with a revision hypothesis for any score of 3 or below>
Failure modes spotted: <named, from references/failure-modes.md>
Priority revision plan: <ordered, each with a test to confirm it worked>
Revised timeline (time-based work): <one table, frame or timecode / event / change>
Open questions / capture requests
Skill steps: <used> · skipped: <what, and why>
```

**team-critique**
```
Setup: <the maker states intent first; viewing protocol: sound off, then on; 1x, then 0.5x>
Round 1, observe (no solutions): what do we see, what do we notice first?
Round 2, interpret: what does it communicate, against the intent?
Round 3, diagnose: name the mechanism (use the lexicon)
Round 4, propose: changes as testable hypotheses, one owner per change
Close: what to keep, what to test, who captures what
Facilitator notes: <phrasings that keep it kind and specific; how to handle a dominant voice; how to redirect "I don't like it">
Mentoring angle: <the one skill this piece is a good teaching case for, and a small exercise>
```
Details and a script: `references/review-protocols.md`.

**qa-pass**: a checklist table (item, method, result pass / fail / needs-capture, evidence). Mark anything you could not verify as needs-capture, never as pass.

**calibrate**: take the user's element (a lower third, a toggle, a logo reveal) and write it at four levels: (1) decorative, (2) competent, (3) strong, (4) benchmark. Each level states what changes in intent, timing, physics, choreography, robustness, accessibility and system thinking, with sample values. See `references/scorecard.md`.

## Reading code and data directly

When given values, analyze them as a motion specification:
- **CSS/JS**: easing semantics versus the element's role (entering, leaving, moving between states), durations against distance and frequency, animated properties (transform and opacity versus layout), delays versus durations, `prefers-reduced-motion` branch, interruptibility (does a retrigger restart or retarget?), what happens with long or localized text.
- **AE**: speed graph shape, influence values, ease-in/out symmetry, overlap and offsets between layers, holds, expression behavior on other content, frame rate and motion blur, whether secondary motion supports or competes.
- **Springs**: stiffness, damping, mass; critically damped versus oscillating; is the overshoot semantic; does retargeting preserve velocity.
- **Lottie/Rive**: frame rate, markers, state machine coverage, runtime-text and sizing assumptions.
- **Tokens**: semantic versus raw, temporal classes, whether reduced-motion mapping exists.
- **Declared versus perceived duration**: for every cubic-bezier, run `python3 -I "${CLAUDE_PLUGIN_ROOT}/skills/motion-critique/scripts/bezier_settle.py" x1 y1 x2 y2 [ms] [px]`. Strong ease-outs look finished long before the declared duration (cubic-bezier(.19,1,.22,1) is 95% done at 40% of its time), so "1 s, slow and luxurious" can read as 0.4 s. State perceived timing in the note.
- **Judder and sub-pixel flicker**: for a straight move, run `python3 -I "${CLAUDE_PLUGIN_ROOT}/skills/motion-critique/scripts/move_speed.py" distance_px frames fps [frame_width] [pattern_px]`. It prints px per frame, the sub-pixel phase cycle (brightness flicker on thin strokes) and the snapped step cadence (stutter) as two separate symptoms, the seven-second-rule check and, for a repeating texture, the speed it appears to move. Rules and fixes: `references/lexicon-and-diagnosis.md` section 8.
- **Cascade and specificity**: the most valuable code-review finds are often conflicts, e.g. a reveal class whose `transform:none` or `transition` list overrides a hover lift, or a property list that drops another rule's transition. Check every element that carries two motion classes.
- **Interaction parity**: hover has `:focus-visible` and `:active` equivalents; hover-only effects sit under `@media (hover:hover)`; the element that moves on hover is not its own hit target (lift an inner layer, or the target flickers).
- **Reduced-motion hardening**: zeroing duration is not enough. Also zero `transition-delay`/`animation-delay`, set `animation-iteration-count:1` (near-zero loops flicker), cover JS-driven motion (cursors, scroll effects, lerps) via `matchMedia`, and prefer meaning-preserving substitutes (crossfade) over cuts. Content must be visible without JS (no base `opacity:0` waiting for a script).
- **Frame-rate dependence**: JS lerps written per frame (`x += (t-x)*0.15`) run twice as fast at 120 Hz; they need delta-time.
- **Stock curves** (verify before asserting): (.19,1,.22,1) easeOutExpo · (.22,1,.36,1) easeOutQuint · (.4,0,.2,1) an older Material standard curve (not the M3 token; M3 standard is (.2,0,0,1), emphasized decelerate (.05,.7,.1,1); https://m3.material.io/styles/motion/easing-and-duration/tokens-specs, accessed 2026-12-09) · (.25,.1,.25,1) CSS `ease`. A system whose signature is a stock preset has not yet earned "this curve is ours"; distinctiveness lives in verbs and choreography.

## Tone and judgment

- Explain why. A note without a reason teaches nothing and invites argument.
- Calibrate to the audience: peer experts get terse mechanics; juniors get one idea at a time with an exercise; stakeholders get the perceptual effect and the business reason, not the curve.
- Restraint is craft. "Remove it" and "do not animate this" are legitimate, strong notes when you can name what the motion costs and what it buys.
- Do not default to "make it more dynamic." Most failing motion has too much going on, not too little.
- Do not invent research. The perception findings in `references/perception-science.md` are design heuristics, not timing laws, and the corpus labels several of its frameworks as synthesis.

## References

- `references/lexicon-and-diagnosis.md`: critique vocabulary by category, the weak-to-expert diagnosis table, the critique-language ladder.
- `references/perception-science.md`: the perceptual reasons behind the notes, with cautions on what they do and do not prove.
- `references/review-protocols.md`: forensic sequence, temporal QA playback protocol, interruption lab, brand QA, distinctiveness test, team-crit script.
- `references/scorecard.md`: the 12-dimension scorecard with anchors, the four-axis view, and the calibration ladder.
- `references/failure-modes.md`: named failure modes and what an expert does about each.
- `references/context-dialects.md`: product UI, broadcast/brand, AE toolkit, AI states.
- `references/broadcast-moves.md`: three named moves for broadcast resolves (MOT-08, MOT-12, MOT-13).
- `references/broadcast-thresholds.md`: flash, red flash, pattern, safe-area, read-time, shimmer and scroll-speed numbers behind `scripts/broadcast_check.py`, each with its source.
- `references/sound-design.md`: sound for motion pieces, clip by clip, without stock cliches.
