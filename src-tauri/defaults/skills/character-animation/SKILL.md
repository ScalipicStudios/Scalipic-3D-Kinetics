---
name: character-animation
description: Animate characters that have the standard skeleton of the app - combine ready movements, write poses in degrees that mean the same on everybody, time actions, act with eyes and mouth, reuse one clip on several characters, and let hands hold things. Use whenever a character with a skeleton moves.
---

# Character animation

All characters share one skeleton, so a pose or clip that works on one works on all.

## Ready movements
`animate_character` knows idle, walk, run, jump, sit, wave, talk, blink, nod, shake_head and look_around. They combine: one that moves the whole body below (idle, walk, run, jump, sit), partial ones over it, each with its own `from` and `to`, `speed` and `amount`.

| Wanted | How |
|---|---|
| Greets somebody | idle, wave from 0.5 to 2.6, a small Smile |
| Tired walk | walk with speed 0.75 and amount 0.8, keys with Head 12 and Chest 8 |
| Listens and answers | idle, nod from 0.8 to 2, talk from 2.2 |
| Guard on duty | idle with amount 0.6, look_around |

For a game keep cycles on the spot with `loop`. For a scene use `travel`, so that the steps cover ground.

## Poses of your own
Give the main moments only, usually 3 to 6 for an action: rest, the small movement the other way, the peak, the contact, settled. Good timing at 30 frames a second:

| Action | Seconds |
|---|---|
| Blink | 0.25 |
| Head turns | 0.4 to 0.6 |
| Raises a hand | 0.5 to 0.8 |
| Punch or kick, there and back | 0.6 to 0.9, the hit itself 0.1 |
| Sits down, stands up | 1.0 to 1.5 |

Angles that work, on top of standing:
- Hand to the mouth: UpperArm [45, 15, 0], LowerArm 125.
- Points ahead: UpperArm [85, 5, 0], LowerArm 5, fist with the index finger straight.
- Crossed arms rarely work, since sleeves pass through each other. Choose hands on the hips instead: UpperArm [-10, 40, -30], LowerArm 85.
- Crouches: UpperLeg 95, LowerLeg 120, Foot 25, Spine 20, Head -15.
- Looks up: Head -25, Neck -10, Look [-10, 0].

Never bend a knee or an elbow backwards. Heads turn at most 70 degrees with the neck, trunks 40.

## Eyes and mouth
- `Look` moves 2 to 4 frames before the head. The eyes then come back to the middle while the head arrives.
- `Blink` during a head turn and after a long look. Not at the same time for several characters.
- Speech: `talk` for a general impression. For given words, keys with `Mouth` for every open vowel (a 0.8, e 0.5, o 0.6, i 0.25, u 0.2) and 0 for m, b and p. The lips close completely on those.
- Feelings: joy is Smile 0.7 with the lower lids a little up, surprise is Mouth 0.35 with the lids open (Blink -0.15), sadness is Smile -0.5 with the head at 10.

## The same clip for others
```python
# Dar o mesmo andar à segunda personagem
import bpy
action = bpy.data.actions["Soldier@Walk"]
bones = next(o for o in bpy.data.objects["Farmer"].children_recursive if o.type == "ARMATURE")
bones.animation_data_create()
bones.animation_data.action = action
bones.animation_data.action_slot = action.slots[0]
```
Shift one of them by some frames, or give it another speed, or they move like machines.

## Holding things
Put a Child Of constraint on the empty of the prop, with the skeleton as target and `RightHand` as bone, place the prop in the palm, and close the hand with `RightFist` at 0.6 to 0.8. To pick up or let go, key the influence of the constraint within one frame, and key the place of the prop so that it doesn't jump.

## Check
- Feet: look from the side, close, at the frames where they touch.
- Hands: not in the hips, not in the thighs, not in equipment.
- First and last frame of a loop are the same.
- Every clip has a name that says what it is.
