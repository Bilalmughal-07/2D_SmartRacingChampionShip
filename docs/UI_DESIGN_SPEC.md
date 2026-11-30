# UI Design Specification

## Visual system — "Midnight Circuit" palette (2026-12-01)

All colours live in `src/smart_racing/arcade_ui/theme.py`; views import tokens, not raw RGB.

| Role | Token | Hex | Use |
|---|---|---|---|
| Background | `NAVY` | `#090D18` | app backdrop (with a faint 48 px blueprint grid) |
| Surface | `PANEL_DARK` | `#101626` | cards and panels (drop shadow + hairline border) |
| Raised | `PANEL` / `RAISED` | `#182034` / `#202A42` | hover, table stripes, cells |
| Border | `BORDER` | `#2C3956` | hairlines, dividers |
| Text | `WHITE` / `MUTED` | `#ECF1F8` / `#94A3BE` | primary / secondary text |
| Primary | `CYAN` | `#22D3EE` | focus ring, selected tab, main call to action, planned route |
| Success | `EMERALD` | `#34D399` | go/confirm actions, valid states |
| Warning | `AMBER` | `#FBBF24` | checkpoints, warnings, gold medal |
| Nitro / shortcut | `PURPLE` | `#A78BFA` | nitro pickups, shortcuts |
| Danger | `CORAL` | `#FB7185` | blocked roads, errors |

Design rules (based on current dark-first game/dashboard UI practice and the Xbox Accessibility Guideline 102 on contrast):

- Dark-first with three surface levels so panels separate instead of looking flat; one primary neon accent.
- Buttons have three variants chosen by fill: **solid** (cyan/emerald: primary action or selected toggle), **soft** (amber/violet/rose: tinted surface with accent border and text), **ghost** (everything else: surface fill, hairline border that lights up in the accent on hover). This removes the multi-colour "rainbow" toolbar effect.
- Button labels shrink automatically (`fit_font_size`) so text never spills outside a button.
- Body text keeps roughly 7:1 contrast on surfaces; state is never colour-only (blocked roads also carry an X, shortcuts are dashed, every button has a text label).
- Font stack: Segoe UI Semibold → Segoe UI → Aptos Display → Arial.
- Circuit maps use deep desaturated tints per theme (`MAP_SURFACE`) so roads and markers stay the brightest elements; the racing world is masked to its map rectangle.
- Dashboard podium uses the classic 2-1-3 layout with gold/silver/bronze medals.

## Screen contract

| Screen | Required content | Current controls |
|---|---|---|
| Main Menu | entry points, project title, controls | keys 1-5, Enter |
| Track Explorer | interactive graph, selectable start/destination, checkpoint-safe route, arrows, zoom/pan/hover, legend, exact metrics, fuel/nitro recommendations, four-preset comparison | mouse vertex selection, right-drag pan, wheel/+/− zoom, algorithm/preset controls, live closure reroute |
| Racing | roads, themed environment, oriented cars, camera, minimap, time, lap/checkpoint, fuel/nitro, standings, event feed | W/S throttle/brake, A/D junction choice, Enter confirm, Space nitro, R refuel, P pause, M minimap |
| Algorithm Lab | shared route output and counters | Dijkstra result/counters baseline |
| Dashboard | standings and points | headless championship output + screen |

## Visual verification

The verification harness initializes Pygame with `SDL_VIDEODRIVER=dummy`, renders every screen against the real `GameApp._draw` path at both supported sizes, saves PNGs under `docs/screenshots/`, and inspects them for clipping/overlap. Real display smoke was previously confirmed with `pygame-ce 2.5.8`.
