# Slitherin: Game Mechanics

Reference guide for gameplay rules, scoring, items, spawn pacing, and presets in **Slitherin v0.3.0**.

## Grid & Movement

- **Arena size:** `22 × 16` tiles (fixed grid logic with 60 FPS interpolated visuals).
- **Starting length:** `4` segments; **minimum length:** `3` segments (never shrinks below `3`).
- **Input buffering:** up to `3` directional inputs can be queued ahead of the next tick. Direct 180° reversals are rejected.
- **Coyote grace:** `85 ms` window before a lethal wall, obstacle, or self-collision resolves, allowing last-moment turns (disabled when holding a Shield, in Zen, or for self-collisions in Tail Bite).

## Game Modes

| Key | Mode | Edges | Obstacles | Game Over | Notes |
| --- | --- | --- | --- | --- | --- |
| `1` | **Blitz** | Loops across edges | None | Yes | `1.22×` base speed, `5` regular edibles, `5.25 s` combo window, faster Golden/special spawns. |
| `2` | **Chaos** | Loops across edges | 1 portal pair + sparse walls | Yes (walls) | Non-lethal tail bite, starts with extra special & cursed items, allows up to `2` specials + `2` cursed at once, walls spawn every `4` regular edibles (capped at `10%`). |
| `3` | **Classic** | Solid walls | None | Yes | Standard walled arena with gradual speed ramp. |
| `4` | **Gauntlet** | Solid walls | Growing walls | Yes | Spawns a wall every `2` regular edibles eaten (capped at 20% of tiles; checked for food reachability). |
| `5` | **Portals** | Solid walls | 2 portal pairs | Yes | Teleport pairs spawn at least `8` tiles apart (Manhattan distance). |
| `6` | **Tail Bite** | Solid walls | None | Yes (walls) | Biting your own body cuts off the tail at the bite point and deducts score proportionally. |
| `7` | **Wrap** | Loops across edges | None | Yes | Exiting one side enters seamlessly on the opposite side. |
| `8` | **Zen** | Loops across edges | None | No | Up to `4` regular edibles on screen; gentle speed ramp; no Cursed spawns. |

High scores are tracked independently per mode.

### Tail Bite Rules

- **Non-lethal self-collision:** running into your own body (when not phased by **Ghost**) severs the tail from the bite point onward rather than ending the run, keeping at least `3` segments.
- **Proportional score penalty:** `round(score × (segments_lost / length_before_bite))` points are deducted (minimum `1` when `score > 0`, clamped at `0`), and active combo resets to `x1`.
- **Wall & Shield behavior:** arena walls remain lethal; holding a **Shield** still saves you from walls without being wasted on self-bites.

## Speed Presets & Ramp

Speed is measured in tiles per second and ramps as you eat regular edibles or Golden Stars (`+0.11` tiles/s per item, or `+0.045` in Zen):

| Preset | Base Speed | Max Speed Bonus | Top Speed |
| --- | --- | --- | --- |
| **Chill** | `5.5` t/s | `+2.8` t/s | `8.3` t/s |
| **Normal** | `7.5` t/s | `+5.8` t/s | `13.3` t/s |
| **Fast** | `11.0` t/s | `+7.5` t/s | `18.5` t/s |

When **Chrono** is active, movement speed is multiplied by `0.62` (minimum floor `3.5` t/s).

## Combo System

- Eating a regular edible, Golden Star, power-up, or Shrink Tonic resets the combo timer to `4.2 s`.
- Eating again before the timer expires increments the combo multiplier up to `x5`.
- Letting the timer expire resets combo to `x1`.
- Eating a **Cursed** edible immediately resets combo to `x1` (unless purified by a Shield).

## Regular Edibles

Multiple regular edibles can be active at once: up to `3` on standard boards (`4` in Zen). Runs start with `1` guaranteed Tier 1 item plus `1` weighted roll (`2` bonus rolls in Zen). Higher tiers are visibly larger and match the active theme's visual family.

| Tier | Points | Growth | Spawn Weight | Lifetime | Botanical / Sakura | Cyber / Sunset | Obsidian / Arctic |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Tier 1** | `10 × combo` | `+1` | `62%` | Permanent* | Apple | Pulse Orb | Ruby Pentagon |
| **Tier 2** | `20 × combo` | `+1` | `28%` | Permanent | Twin Cherries | Hex Cell | Emerald Shard |
| **Tier 3** | `35 × combo` | `+2` | `10%` | `11.5–14.8 s` | Watermelon Slice | Nova Diamond | Amethyst / Sapphire Octagon |

- At most `1` Tier 3 item is active at a time.
- When the board runs low on regular edibles, missing slots refill after a jittered `1.4–3.9 s` delay (`0.9–2.6 s` in Zen). If the board ever hits `0` regular items, a permanent Tier 1 spawns immediately.
- \*When a Tier 1 spawns as the guaranteed safety fallback, it has no expiration timer.

## Special Pickups

At most `1` helpful special pickup is active at a time, spawning every `8.5–14.5 s` (jittered). Each displays a countdown ring and blinks during its final `2.2 s`.

| Pickup | Points | Growth / Length | Duration / Effect | Eligibility |
| --- | --- | --- | --- | --- |
| **Golden Star** | `40 × combo` | `+2` | Bonus score & growth. Lifetime: `8.0–10.5 s`. | All modes |
| **Chrono** | `20 × combo` | `0` | Slows movement by `38%` (`0.62×`) for `6.5 s`. Lifetime: `9.5–12.0 s`. | All modes |
| **Shield** | `20 × combo` | `0` | Absorbs one lethal hit or purifies one Cursed edible. Lifetime: `9.5–12.0 s`. | Non-Zen, if no shield held |
| **Ghost** | `25 × combo` | `0` | Pass through your own body for `5.5 s`. Lifetime: `9.5–12.0 s`. | Non-Zen |
| **Shrink Tonic** | `15 × combo` | `-3` length | Trims pending growth first, then tail (min length `3`). Keeps & builds combo. Lifetime: `10.0–12.5 s`. | Length `≥ 7` (doubled weight at length `≥ 14`) |

### Shield Behavior

- **Wall hit:** consumes Shield and bounces you onto a safe perpendicular direction (dies only if completely boxed in).
- **Obstacle hit:** consumes Shield and shatters the obstacle block.
- **Self-collision:** consumes Shield and grants `1.4 s` of Ghost phase to escape your coil.
- **Cursed edible:** consumes Shield and purifies the item (`PURIFIED`) with no point, combo, or length penalty.

## Shadow / Cursed Items

Alluring yet corrupted trembling twins of regular edibles, **Shrink Tonic**, **Chrono**, and **Ghost**, marked with a crimson/violet fissure, countdown ring, and soft rising shadow-smoke wisps.

- **Availability:** non-Zen modes only, once snake length is `≥ 5`.
- **Spawn rules:** at most `1` active at a time; spawns every `11.0–18.0 s` (jittered), always at least `3` tiles from the snake head (Manhattan distance). Rolls between **Cursed Bloat Tonic** (`18%`), **Cursed Haste** (`15%`), **Cursed Invert** (`15%`), and a **Cursed Edible** (`52%`).
- **Lifetime:** `9.3–12.0 s`.
- **Ignored by:** obstacle reachability checks and the menu AI snake.

| Item / Tier | Point Penalty | Effect | Spawn Weight |
| --- | --- | --- | --- |
| **Cursed Bloat Tonic** | `-25` | `+3` length (opposite of Shrink Tonic) | `18%` of cursed spawns |
| **Cursed Haste** | `-20` | `1.38×` speed for `5.5 s`; cancels **Slow** | `15%` of cursed spawns |
| **Cursed Invert** | `-25` | Flips directional inputs for `4.5 s`; cancels **Phase** (cannot trigger 180° self-reversals) | `15%` of cursed spawns |
| **Cursed Tier 1** | `-15` | `-2` length | `55%` of cursed edibles |
| **Cursed Tier 2** | `-25` | `-2` length | `30%` of cursed edibles |
| **Cursed Tier 3** | `-35` | `-3` length | `15%` of cursed edibles |

Score never drops below `0`, and snake length never drops below `3`. Eating any cursed item resets combo to `x1` (and clears `new_best` if score drops to or below your previous best). Eating **Chrono** clears **Haste**, and eating **Ghost** clears **Invert**. Holding a **Shield** purifies any cursed item (`PURIFIED`) with no penalty.

## Themes & Procedural Audio

All graphics, SFX, and background music loops are synthesized in memory with NumPy (zero external asset files). Switching themes (`T` or menu swatches) crossfades smoothly between matching music loops:

| Theme | Edible Family | Music Style | Meter & Tempo |
| --- | --- | --- | --- |
| **Botanical** | Fruit | Lydian waltz (flute & nylon harp) | `3/4` · 96 BPM |
| **Cyber** | Energy | Chillwave (octave bass, Juno pad, hollow lead) | `4/4` · 96 BPM |
| **Obsidian** | Jewels | Noir jazz (walking bass, swung Rhodes, muted horn) | `4/4` swing · 66 BPM |
| **Sakura** | Fruit | Hirajoshi koto, shakuhachi flute & wind chimes | `4/4` · 70 BPM |
| **Arctic** | Jewels | Beatless Lydian aurora pads & celesta | Free · 56 BPM |
| **Sunset** | Energy | Bossa nova (nylon guitar clave & vibraphone) | `4/4` · 104 BPM |

Music ducks gently on the menu (`85%`) and pause/game-over screens (`48%`).
