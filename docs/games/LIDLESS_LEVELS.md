# LIDLESS — Levels 4 to 8

Extends `LIDLESS.md`. Levels 1-3 exist (v0.8.0) and stay as they are.
Target: about 30 minutes for a first playthrough of all eight levels.

## Rule for every level
One new idea per level, never just a bigger map.
1. **Meet it safely:** the first room shows the idea where the player cannot be caught.
2. **Use it:** one room that cannot be passed without it.
3. **Combine it:** the last part mixes it with something already learned.

No tutorial text. If two players in a row do not understand an idea, change the room, not the text.
Each level needs a landmark that can be recognized in the dark (a sound, a light or a shape), so moving from memory stays fair.

---

## Level 4 — The Lamps
**New:** wall lamps that never move. Standing in lamp light makes the player visible even with the lantern off. `E` puts a lamp out for good, which makes a faint sound.
**Decision:** a lamp shows part of the map for free, but the Eye sees everything in it. Keep it or kill it?
**Combine:** the seal stands between two lamps on a patrol route.

## Level 5 — The Stones
**New:** the player can carry up to three stones. Right mouse throws one; the Eye goes to where it lands.
**Decision:** each stone buys a few seconds. Stones can be picked up again, but only from where they fell.
**Combine:** a stone can put out a distant lamp.

## Level 6 — The Still One
**New enemy.** It is drawn with the same glyphs as the wall, so it cannot be told apart while it stands still. The Eye is absent for the first half.
- It moves **only when it is not lit** by the lantern or a lamp. Light freezes it.
- It moves one step at a time, with a dry scraping sound from its direction.
- It is slower than walking and cannot open the distance quickly; the danger is not knowing where it is.
- **Warning:** when it is within two cells, the glyphs around it tremble once before it takes the player.

**Why it matters:** until now darkness was safety. Now darkness has a price too.

## Level 7 — Both
**New:** no new rule. The Eye punishes light; the Still One punishes darkness.
**Decision:** short flashes. Light long enough to freeze one, not long enough to wake the other.
**Fairness:** they never guard the same corridor from both ends. There is always a side room to wait in.

## Level 8 — Lidless
**New:** the lantern breaks at the start and does not come back. The only light is the Eye's own red light.
**Decision:** stay close enough to see by it, and always behind its gaze. The enemy is now the lamp.
**Combine:** three seals. After the third, the Eye stops blinking and hunts all the way to the gate: a short chase through corridors the player already knows.
**Ending:** the gate closes, full darkness, a few seconds of silence, one blink. Title.

---

## Shared systems to add
| System | Used in |
|---|---|
| Static lights with line of sight, included in rendering and in what enemies can see | 4, 5, 6, 7 |
| Interact (`E`) | 4 |
| Throwable items, landing noise | 5 |
| Still One: behavior, wall-matched drawing, sounds | 6, 7 |
| Per-level flags (lantern available, enemies, items) in the map file header | all |

## Checkpoints
Levels with more than one seal save at each seal. Being caught never costs more than about two minutes.

## Tests for every level
- Can be finished with scripted input, without being caught.
- Every seal, item and exit can be reached; the start is not in any enemy's view.
- Finishing a recording gives the same result on replay.
- Frame budget holds at the most expensive spot of the level.
