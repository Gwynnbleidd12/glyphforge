# LIDLESS — Game Design

A short first-person horror game drawn entirely in characters. Built on glyphforge.

**One line:** Your light shows you the way, and shows you to the Eye.

- Play time: 10-15 minutes. Platform: Windows. Language: Turkish and English (little text).
- Folder: `games/lidless/`. The game imports glyphforge; glyphforge never imports the game.

---

## 1. The one question
Does turning the lantern off feel tense? The prototype exists only to answer this. If the answer is no, change the rule before adding content.

## 2. Core loop
Look with the lantern → remember the way → sense the Eye → go dark → move from memory → light up again.

| | Lantern on | Lantern off |
|---|---|---|
| Player sees | walls, floor, objects nearby | only what gives off its own light, such as the Eye |
| The Eye notices from | far (start: 9 cells) | very near (start: 1.5 cells) |

Goal: find three seals, open the gate, leave. The prototype has one seal and one exit.

## 3. Rules
- **Light:** `F` toggles it instantly. No fuel in the prototype; add it only if players leave the lantern on all the time.
- **Sound:** walking is silent. Running (`Shift`) makes noise that draws the Eye to where it was heard, not to where the player is now.
- **Sight:** the Eye needs a clear line. Walls block it. Its view is a cone that follows its gaze.
- **Fairness:** the Eye never catches the player without warning. Its pupil narrows and its light sharpens for at least 0.6 s before it hunts.
- **Caught:** the screen fills with the Eye, then the level restarts within 2 seconds.

## 4. The Eye
Body reused from Vigil, drawn as a billboard that gives off red light.

| State | Behavior | Leaves when |
|---|---|---|
| patrol | drifts between waypoints, looks around | sees light or hears noise → suspicious |
| suspicious | stops, stares at the source, pupil narrows | confirmed → hunt; nothing for 3 s → patrol |
| hunt | moves toward the player, slightly faster than walking, slower than running | loses sight → search |
| search | checks the last known place and nearby corners | sees the player → hunt; 8 s → patrol |

It finds its way on the grid (BFS). It does not cheat: it only knows what it saw or heard.

## 5. Look
See `docs/look/dungeon_a.png`, `dungeon_b.png`, `dungeon_c.png` and `dungeon_look.py`.
- Only characters are colored; the background is one color everywhere.
- Wall outlines and corners use dense, bright glyphs. Floors are sparse and dim. This is what keeps the space readable.
- Warm light = the player. Red = the Eye. Nothing else in the game is red.
- Darkness means empty cells, not dim ones.

## 6. World
- 2.5D grid raycaster at cell resolution. One floor height, no stairs, no looking up or down.
- Levels are text files: `#` wall, `.` floor, `P` player, `E` Eye, `S` seal, `X` exit, digits = Eye waypoints in order.
- The loader rejects a map if the seal or the exit cannot be reached.

## 7. Controls and comfort
`WASD` move, mouse turn, `Shift` run, `F` lantern, `Esc` release mouse / pause.
Settings: mouse sensitivity, walking sway off, reduced flashing, field of view.

## 8. Tuning
All feel values live in `games/lidless/tuning.py` and update with hot reload: speeds, notice distances, warning time, light radius, falloff, sway.

## 9. Milestones
1. **Prototype:** one map, one seal, no menu. Uses the engine's existing heartbeat (faster as the Eye gets closer) and drone (panned toward the Eye); no new sounds. Play it, then decide.
2. **Slice:** one finished level with its own sounds (footsteps, doors, seal, the Eye's hum).
3. **Content:** three levels, each teaching one idea without text; title and pause screen.
4. **Release:** Windows build, itch.io page, trailer made from recorded play.

**Not in this game:** combat, inventory, open world, dialogue, procedural levels, multiplayer.

**Idea kept for later:** a second creature that cannot be told apart from the wall texture while it stands still.
