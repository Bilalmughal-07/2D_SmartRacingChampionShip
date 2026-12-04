# Smart Racing Championship — Web Frontend

A static frontend prototype of the five game screens, built from the "Pit Wall Lux" design (Claude Design artifact, artboards `Main`, `TrackExplorer`, `RacingScreen`, `AlgorithmLab`, `ChampionshipDashboard`).

Plain HTML, CSS and JavaScript — no build step and no dependencies. Fonts (Syne, DM Sans, Space Mono) load from Google Fonts.

## Run

Any static file server works. From the repository root:

```powershell
python -m http.server 8000 --directory web
```

Then open <http://localhost:8000>. Opening `web/index.html` directly from disk also works.

## Screens and routes

| Route | Screen | Interactive parts |
|---|---|---|
| `#/` | Main Menu | navigation cards |
| `#/explorer` | Track Explorer / Route Planner | strategy preset toggle, Recalculate (re-pulses the route), Start Race |
| `#/race` | Racing Screen | live race clock |
| `#/lab` | Algorithm Lab | algorithm list, step back/forward, play/pause, speed slider |
| `#/dashboard` | Championship Dashboard | — |

## Notes

- All values are static mock data copied from the artboards (Metro Loop graph, Dijkstra at step 8/23, season standings). The frontend is not yet connected to the Python game engine.
- Only Dijkstra has a step-through snapshot in the mock data; other algorithms show their description and an empty graph with a note.
- Secondary text uses `#939CB3` instead of the design's Pitlane Grey `#5A6175`, which only reached about 3:1 contrast on the `#05060A` background; the new grey is about 7.4:1 (7:1 on carbon panels). The blocked Route B card is faded to 60% instead of 40% so its text stays legible.
- Road lines use `#565F76` instead of the border colour `#1A1D28` so the track graph is visible (about 3.2:1 against the background); hollow markers have a solid backing and Lab labels a dark outline so the brighter roads never run through text.
- Typography is scaled about 22% above the 1440×900 artboards for readability; category labels are at least 12 px.
- Layout is desktop-first: tested at 1440×900 and the 1200×760 minimum, with narrower sidebars below 1440 px and tighter menu spacing on short screens.
- The dashboard's tie-breaking tags follow the project specification §4.6 (most wins → lowest sum of finishing positions → best fastest lap → lower racer ID), replacing the design's placeholder order (Most Wins, Best Finish, Avg Time, Fuel Eff.).
