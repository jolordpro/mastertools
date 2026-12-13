---
id: motion-sliding-to-a-stop-is-a-quadratic-ease-out
title: Anything sliding to a stop under friction (a block on a floor, a card on a table) moves on an exact quadratic ease-out; Bezier handles at (1/3, 2/3) and (2/3, 1)
domain: motion
tags: [easing, ease-out, quadratic, friction, slide, block, table, physics, bezier handles, deceleration]
applies_to: Any keyframe tool with cubic Bezier easing (maths only); After Effects: out influence 33.3% at speed 2·travel/T, in influence 33.3% at speed 0
status: U
confidence: medium
decay: slow
read: 2026-12-08
recheck_by: 2029-12-08
sources: [src:own-derivation]
feeds: [motion-critique]
conflicts: none
---
Sliding friction brakes at a near-constant rate, so speed falls in a straight line to zero and distance follows d(1 - (1 - t/T)^2). That curve is a quadratic ease-out. A cubic Bezier with handles at (1/3 of time, 2/3 of travel) and (2/3 of time, full travel, flat) traces it exactly: with those handles the time coordinate equals the curve parameter s, and the value coordinate works out to 1 - (1 - s)^2.

Cubic or expo ease-outs look like the object was caught, not slowed by the surface.

**Use it:** our own physics, not a source. A fast, light object also loses speed to air drag, which grows with speed, so a hard push brakes harder early; slow slides fit the quadratic best.
