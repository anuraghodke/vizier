# Shot methods

How to move things that strokes placed by hand don't handle well: turns in depth, layered art, big foliage, vehicles, smoke. Learned on the car and monkey shots (December 2026). Everything here is general; the scripts for those two shots are in `reference/` for people to read, and are off limits during a job like the rest of that folder.

The code needs SciPy: `uv pip install -e ".[shots]"`.

## Choose by how much the pose changes

| What changes between the keys | Method |
|---|---|
| Nothing but position (the drawing slides across the screen) | Move the key's own pixels |
| The pose barely changes (idle, rumble, sway, rustle) | [Bend the artist's own layer](#bend-the-artists-own-layer) |
| A soft or jointed body changes pose | Strokes (the normal workflow), or a [jointed body](#jointed-body) |
| A rigid object turns, or moves toward or away from the viewer | [3D rig](#3d-rig-for-a-rigid-object) |
| Smoke, fire, dust | [Its own layer](#smoke-and-fire) |

One shot often uses several: the car shot bends the first two keys for the engine rev, then switches to the rig for the drive.

Bending is not blending. It takes **one** drawing, part by part, and moves it. It never mixes two drawings, so the rule "never average two drawings" still holds.

## Bend the artist's own layer

Best when the art arrives in layers. `vizier-kit layers art.psd` writes each one as a full-canvas PNG, with an index and a contact sheet. Ask for the layered file when parts overlap: cutting an overlapped branch or leaf out of a flat drawing leaves holes and shredded edges.

- **Give each part its own spring.** Draw a center line from root to tip. The root barely turns, the tip swings furthest and follows late. Long parts swing slower than short ones; vary the speeds slightly so they don't move in step.
- **Drive it with a cause.** A weight arriving, sitting and leaving, at the point of contact. Parts between the contact and the root carry the load too, so a branch sags all the way back to the trunk.
- **A branching plant is a tree of joints.** Each joint turns everything beyond it. Blend between nearby joints so the art doesn't tear.
- **Leaves ride their branch as small rigid pieces** and flutter with the branch's speed, not on a timer.
- **Decide what is stuck to what.** Parts attached to a trunk along their length (vines, coconuts) take exactly the trunk's movement: no separate shake, no stretch. Ask when it isn't obvious.
- **End where you began.** Ease every spring to rest over the last frames, so the last frame is the drawing itself and the loop has no seam.
- Warp from the untouched source every frame. Never warp a warped frame.

## 3D rig for a rigid object

For turns beyond about 30 degrees. On a synthetic car, moving matched points in 2D was off by a median 5.5% of the car's width at 45 degrees and 43.6% at 90; the rig stayed near 1%. At 20 degrees it was 1.4% against 1.0%, so the rig isn't worth the work there.

1. **Name the view of each key first:** front or rear, left or right side showing, with the evidence. A rear view of a rough car is easily misread as a front view, and everything after that is wrong.
2. **Mark named points** in each key on gridded views (front wheel center, windshield corner). The same name in two keys is a match. Leave hidden points out; never guess them.
3. **Solve for everything together** with `scipy.optimize.least_squares` and a robust loss: one shape shared by all keys, one perspective camera if it is fixed, and a ground position and heading per key. Use left/right symmetry, which is what lets keys showing opposite sides help each other. Fix the object's length, since a drawing can't give real size. Start from a rough heading; a random start often lands on a wrong answer.
4. **Test it** by hiding one point at a time and predicting it, and by drawing the rig over every key. One large error is usually a wrong match. Large errors everywhere mean the model is wrong or the drawing cheats perspective, so treat that key as a loose hint.
5. **Move it** along a smooth ground path through the keys. Keep the nose heading separate from the travel direction so it can drift. Artists change an object's size and place between keys, so correct both at each key and blend the correction between them.
6. **Redraw it in the artist's style** from sampled colors, line width and grain, hiding lines by depth. At the keys themselves, use the artist's drawing.

## Jointed body

Mark the joints in each key. Between keys, turn and lengthen each bone instead of sliding the joints in straight lines, which shrinks the limbs midway. Lift the body and tuck the feet in the middle of a bound, and let the tail lag. When the body holds a branch, move its joints with that branch.

If the artist's own poses read better than the smooth version, hold them instead and let the surroundings do the moving. Both are valid, so offer the choice.

## Smoke and fire

Draw separate puffs or flames that grow and drift, on their own layer, never as part of the object. Smoke in front of the action should stay slightly see-through, and can hide a hard transition.

## Timing

Timing is the artist's choice. Keep the number of in-betweens, the holds, the spacing and the strength of each effect as named settings at the top of the script.

- Even spacing looks casual. For a snappy move use fewer drawings, uneven spacing and a clear hold before and after.
- Retime an approved motion by remapping its frames, so the poses don't change.
- If something jumps further than its own length between frames, cover it with a smear or smoke.
- Reactions need room after the cause: leaves keep rustling once the character is gone.

## Output traps

- **Color profiles.** Some exports are tagged Display P3 and others sRGB, so the same paint has different numbers. Convert before comparing or mixing them.
- **White turns faintly green in an MP4.** With ffmpeg, scale with `flags=bicubic+accurate_rnd+full_chroma_int+full_chroma_inp` and check a decoded frame.
- **Look at the frames.** On both shots every serious defect was found by looking, not by a score.
