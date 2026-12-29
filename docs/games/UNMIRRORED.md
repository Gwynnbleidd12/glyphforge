# UNMIRRORED — Game Design (working title)

A third-person action roguelite about a vampire knight, drawn in characters. Built on glyphforge.
**Replaces `STRIKETHROUGH.md`.** The blade and the living landscape stay; the hero, the goal and the rules around them are new.

**One line:** You have until dawn to reach the castle and kill the one who made you.

- One run: 15-20 minutes. Platform: Windows. Mouse and keyboard, gamepad.
- Folder: `games/unmirrored/`. It imports glyphforge, never LIDLESS.
- Everything is original: hero, castle, enemies, names and music. Do not use names, characters, music or designs from existing vampire games, also not in store text.

---

## 1. The one question
Is swinging the blade fun with one enemy on one shore? If not, nothing else matters.

## 2. The knight
A knight who swore to kill the lord of the castle, failed, and was raised by him. He wakes in the lake every night.
Look: closed helm with one burning red slit, broken golden crown, dark plate with swept shoulder spikes, high split collar, torn burgundy cape, a long blade with a red line of characters burning in it. He never speaks and never takes the helm off.

## 3. What being a vampire means in play
| Rule | In play |
|---|---|
| **No reflection** | The lake mirrors everything except him. So do other vampires go missing from it. Some villagers and guards are vampires in disguise: near water the player can tell. Some things exist **only** in the reflection: a door, a path, an enemy. |
| **Blood** | A staggered enemy can be drained (`E`, about 1 s, unprotected). It heals and takes the enemy's glyph for the blade. This is the only healing. |
| **Mist** | The dodge. He breaks into loose characters, moves, and gathers again. Untouchable while scattered, costs stamina. |
| **Dawn** | The clock. A red line grows on the horizon. In the last minutes sunlight reaches open ground and burns; shade is safe. |
| **Thirst** | Without blood for about 90 s the slit in the helm dims and the last slot of the blade goes dark until he drinks. |

## 4. The blade
Five slots. Each attack plays the next slot, left to right, then starts again. A pause of 0.8 s resets to the first.

| Glyph | Strike |
|---|---|
| `/` | fast cut, small step forward |
| `-` | long thrust, narrow |
| `*` | burst around him, slow start |
| `=` | guard: blocks from the front for a moment, then shoves |
| `~` | wave along the ground or water |
| `#` | heavy blow, staggers, long recovery |

Order matters: after a blocked `=` the next strike is stronger; after `-` the next starts closer; two of the same in a row are faster but weaker; the fifth slot hits hardest.
The five glyphs burn in the blade itself, so the build can be read on the model. A strike is drawn with its own glyph.
Taking a glyph means choosing a slot; the old one is destroyed. No inventory, no numbers.

## 5. Combat feel
- Mist dodge (`Space`), lock-on (`Tab`), drain (`E`). Attacks and dodges cost stamina.
- Every enemy attack is announced by its body for at least 0.35 s.
- Hit-stop 50-90 ms, a small camera push, enemies shed characters where they are hit. Input during recovery is buffered for 150 ms.

## 6. Enemies
| Enemy | Teaches | Glyph |
|---|---|---|
| The Drowned | rings on the water give it away | `~` |
| Thrall | timing: one slow swipe | `/` or `-` |
| Gate guard | breaking a guard with `#`, or getting behind | `=` |
| Bell-bearer | must be stopped before the bell wakes the area | `*` |
| Mirror hound | seen only in the reflection; strike where the water says it is | `#` |
| **The Maker** | the lord of the castle. Copies the player's blade and uses it in reverse order | ends the run |

## 7. A run is one night
1. **The shore:** wake in the lake, first fight, first glyph.
2. **The land:** one open area, about 120 x 120 m, with the castle always in sight. The seed places a chapel, standing stones, a village and a wood. Each holds a fight and a glyph. Three seals lie in three of them.
3. **The gate:** opens with the seals. The player may go early with a weak blade or late with little night left.
4. **The castle:** three rooms and the Maker. Short, indoors, no way back.

On death the run is over. The lost blade is carved into a standing stone at the shore, struck through. That stone is the only record kept.

## 8. Look
Targets: `docs/look/vampire_look.png` (play camera), `vampire_portrait.png` (the knight), `vampire_look.mp4`. All made by `vampire_look.py`, a working shader study.
1. **Every material has its own characters:** stone `d b p q M W #`, leaves `o e S Q 8 &`, wood `| l H N`, water `, - ~`, armor and cloth `= x z X % #`.
2. Several letters per brightness step, chosen by world position and pinned to surfaces. They must not swim when the camera moves.
3. **Grass is not on the grid:** tens of thousands of strokes at free angles, moved by gusts, pushed aside by bodies.
4. **Water is a mirror first.** Ring crests use `( ) / \ ~` by slope. The knight makes rings but no reflection.
5. Two cell sizes: world 6x10, figures 4x7. HUD on its own large grid.
6. **Red means blood and danger:** castle windows, the blade's line, the helm slit, dawn. Nothing harmless is bright red. Everything else is night blue, moonlight and grass.
7. The castle is the compass: visible from everywhere, more windows lit as dawn comes closer.

One background color everywhere; only characters and strokes carry color.
**Rendering:** GPU cell pass, fine cell pass for figures, glyph pass with depth, instanced grass and flowers, mirrored grass on water, post. Game logic stays on the CPU at 60 Hz and never reads from the GPU.
**Speed plan, in this order:** measure on the laptop; bounding volumes and fewer march steps; bake static things into distance textures or meshes; reflections at half resolution; fewer blades far away. The study has a fixed list of shapes; the real world needs a chunked list so the shader only sees what is near.

## 9. Milestones
1. **The shore, live:** the study's scene in a real window; walk around as the knight with cape, rings and the missing reflection. 60 fps on the target laptop at a chosen quality.
2. **The blade:** mist dodge, lock-on, five slots with `/ - * =`, drain, one Drowned that respawns.
3. **The land:** the area from chunks, four places, seals, dawn clock, Thrall and Gate guard.
4. **The castle:** Bell-bearer, Mirror hound, three rooms, the Maker.
5. **Release:** seeds, balance, music, Windows build.

**Not in this game:** side-scrolling, inventory, skill tree, dialogue trees, towns, several maps, online play, permanent upgrades.
