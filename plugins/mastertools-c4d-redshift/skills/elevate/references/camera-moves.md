# Camera moves in Cinema 4D: build and check

How to build a smooth camera move and prove it before a render. Which move a shot wants is `camera-lens.md`. Notes on timing and holds are `motion-critique`'s, when that skill is installed.

The method comes from one animated C4D shot, so it's on trial. The limits are test ranges (label T). If a check blocks a move the user likes, the user wins.

## Why moves look jerky

- Position and aim run on two separate curves, so the turn speeds up and stalls even when each curve is smooth.
- Too many keys. Each extra one is a kink.
- The move is timed to keep screen speed flat. That forces a hard brake near close objects.
- A lens change rides on top of the move and adds speed.

## Build

1. **One rig.** Position sits on one curve and the aim is tied to it: a look-ahead point on the same path, or rotation keyed on the same timing. Never two free curves.
2. **Keys only at the framings the shot needs,** usually 2 to 5. To fix a framing in mid-move, refit the curve. Don't add a key.
3. **One rise, one cruise, one settle** for each kind of motion: travel, turn, drop and zoom. No reversals and no brakes mid-move. The minimum-jerk curve (Flash and Hogan, 1985) is a good default.
4. **Pace travel by distance to the scene,** so a high move and a low move feel the same.
5. **Zoom in open space,** or as a slow creep on the end hold. Keep the lens still near geometry.
6. **Start gently and keep one direction,** unless the user asks for something else.
7. **Show the move in clay or lines first,** before any look render.

## Check before rendering

Export the camera's position, aim and focal length on every frame, then measure:

1. **Path.** Travel, turn, drop and zoom each have 0 reversals. Their rate never changes by more than 6% of its peak in one frame.
2. **Picture slide.** Project fixed scene points through each pair of frames. The sideways and up-down slide never reverses, and screen speed doesn't dip more than 15% inside the move.
3. **Prove the check.** Run it on a copy with a bad key added. If that copy passes, the check is broken.

After the render, measure screen speed on textured areas only. Flat walls read as zero.

## Three cases the checks get wrong

1. **A cut in or out on motion.** A move that starts or ends at full speed passes unseen. Compare the first and last frame's rate with the peak. Over 6% means it enters or leaves at speed. That isn't a fail: show the user and ask before easing it or booking a final render.
2. **A walk.** Check the path with the step bob and sway off. Then check the bob alone: one step rate and one height all the way.
3. **A low camera.** If travel is paced by height, set the lowest height from the scene. A fixed minimum gives a false fail when the camera crosses it.
