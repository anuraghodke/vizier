# Animation Style Guide - Vizier

## Target Animation Style: Classic Cel Animation with Dynamic Camera Work

### Core Philosophy
Vizier is designed to assist with **old-school cel animation** techniques, specifically targeting the eccentric, boundary-pushing style exemplified by films like **"The Thief and the Cobbler"** (Richard Williams).

This style combines traditional hand-drawn animation with:
- Complex camera movements in 2D space
- Sophisticated perspective systems
- Motion that obeys believable physics
- Dynamic architectural environments

---

## Reference: The Thief and the Cobbler Techniques

### 1. Dynamic Tracking Shots
- **What it is**: Entire environments drawn to simulate camera movement through 3D space
- **In Vizier**: In-betweens should respect spatial relationships and keep perspective shifts consistent
- **Example**: A character walking through a corridor - the in-betweens show gradual perspective changes, not just position changes

### 2. Simulated Dolly and Crane Shots
- **What it is**: Meticulous frame-by-frame perspective animation to emulate:
  - Dolly-ins (camera moving toward subject)
  - Crane rises (camera moving vertically)
  - Circular tracking shots (camera orbiting subject)
- **In Vizier**: In-betweens account for scale changes and perspective distortion as the "camera" moves

### 3. Extreme Rotations
- **What it is**: Full 360° motion around architectural structures
- **In Vizier**: Rotating objects and environments keep proper vanishing-point transitions, and rotation is drawn as rotation: parts travel on arcs around a pivot and foreshorten as they turn

### 4. Complex Perspective Systems
- **Multiple Vanishing Points**: 2-, 3-, even 5-point perspective in complex scenes
- **Moving Vanishing Points**: Unlike static backgrounds, vanishing points shift frame-by-frame
- **Depth and Parallax**: True parallax where every object is redrawn at new depths
- **In Vizier**: This is the hardest part - in-betweens must preserve perspective consistency

---

## Critical Requirement: Objects Move, They Don't Fade

### The Problem with Naive Interpolation

**BAD Example** (Simple Crossfade):
```
Frame 1: Red ball (left side)
Frame 3: Blue ball (right side)

Naive interpolation:
Frame 2: Semi-transparent red ball (left) + Semi-transparent blue ball (right)
         → Ghosting effect, no motion
```

**GOOD Example**:
```
Frame 1: Red ball (left side, x=10)
Frame 3: Blue ball (right side, x=90)

Frame 2: Purple ball (around the middle, on its arc)
         → One solid ball that has MOVED and is partway through its color change
```

An in-between must:
1. **Track parts spatially** - the same part exists in both keys; find it in each
2. **Place each part deliberately** on its own path:
   - Position (along an arc, with chosen spacing)
   - Rotation and foreshortening
   - Scale (depth changes)
   - Color (when the keys differ)
3. **Keep continuity** - one object changing, never two overlapping ghosts
4. **Never average two drawings** - every line is a decision about where that part is at this moment

---

## What a Good In-Between Looks Like

A frame passes if:
1. **No ghosting**: nothing is doubled or semi-transparent
2. **Clear paths**: parts move along arcs, they don't teleport or slide in straight lines
3. **Gradual change**: color, scale and rotation progress smoothly across the sequence
4. **Natural spacing**: slow-in/slow-out where the motion calls for it
5. **Correct occlusion**: what is behind is drawn behind
6. **Style preserved**: it looks drawn by the same artist, with the same line weight and texture
7. **No jitter**: parts that don't move are identical to the nearest key

Harder goals:
1. **Perspective-aware**: vanishing points stay consistent
2. **Overlapping action**: loose parts lag the mass that drives them
3. **Squash/stretch**: volume is preserved in deformations

---

## Recommendations for Artists

### For Best Results:
1. **Use clear keys**: distinct start and end states
2. **Add breakdown keys** for:
   - Extreme rotations (add 90°, 180°, 270° frames)
   - Arc motion (add the apex)
   - Squash/stretch (add the compressed state)
3. **Describe the intent**: "ball bounces" vs "ball moves"
4. **Name a target style** if some frames are rough and others are finished

### Example
```
Goal: Animate a ball bouncing across the screen

Keys:
  1. Ball at left (round)
  2. Ball at apex (slightly stretched upward)
  3. Ball at mid-ground (squashed on impact)
  4. Ball at right (round)

Instruction to Vizier:
  "Four bouncy in-betweens between each key"

Result:
  - Keys 1-2: Rising arc with stretch
  - Keys 2-3: Falling arc
  - Keys 3-4: Squash on impact, then rising again
```

---

## References

### Films for Inspiration
- **The Thief and the Cobbler** (Richard Williams) - Dynamic camera work
- **Akira** (1988) - Complex perspective and motion
- **Paprika** (2006) - Extreme camera movements
- **Redline** (2009) - High-speed motion with style preservation

### Technical Resources
- **The Animator's Survival Kit** (Richard Williams) - Timing and spacing
- **Disney's 12 Principles of Animation** - Squash/stretch, arc motion, etc.
- **Perspective for Comic Book Artists** - Multiple vanishing points
