# Smart Racing Championship — Web Frontend

The five game screens in the "Pit Wall Lux" design, driven by the Python game through a small JSON API. Routes, live races, algorithm traces and championship standings all come from the same planner, race engine, algorithms and scoring code as the Arcade game — the web app is another view of the authoritative implementation, not a copy.

## Run

From the repository root (Python 3.11+, no extra packages needed for the web app):

```powershell
python run_web.py
```

This starts a local server on <http://127.0.0.1:8000> and opens the browser. Use `--port` to change the port and `--no-browser` to skip opening a tab. Opening `index.html` directly without the server shows a "start the server" message, because every screen needs live data.

## Screens

| Route | Screen | What is live |
|---|---|---|
| `#/` | Main Menu | engine connection status, circuit count |
| `#/explorer` | Track Explorer / Route Planner | Full Race Plan through ordered checkpoints or Free Exploration between any two vertices; all four presets compared with distance, time, fuel, risk, cost and fuel feasibility; select a preset to highlight and race its exact path; refuelling DP, nitro DP-vs-greedy and search counters; click a road to close/reopen it and recalculate; "Generate new circuit" runs the MST + backtracking generator |
| `#/race` | Racing Screen | full-screen game view of a fixed-step race in the real engine (events, fuel, refuelling, DNF rules, AI strategies): themed scenery per circuit (parkland / canyon / city), kerbed roads, team cars with nitro flames, follow or full-track camera, start lights, live timing tower, speedometer, fuel and checkpoint HUD, minimap, event toasts, original synthesized music and sound effects, results podium |
| `#/lab` | Algorithm Lab | step-through traces recorded from the real implementations for Dijkstra, BFS, DFS, A*, 0/1 knapsack DP, greedy, backtracking, Prim, Kruskal, merge/quick/heap sort and the event min-heap |
| `#/dashboard` | Championship Dashboard | the 3-circuit championship run by the engine, ranked by the selected sort (merge/quick/heap) with comparison counts, a check that all three sorts agree, size-k heap top-k, records, spec §4.6 tie-break order |

## API

`src/smart_racing/web/api.py` (logic, unit-tested) and `src/smart_racing/web/server.py` (standard-library HTTP, bound to 127.0.0.1):

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/tracks` | circuits (vertices, roads, checkpoints) |
| GET | `/api/generate?seed=N` | generate + validate a circuit |
| GET | `/api/routes?track=&preset=&algorithm=&blocked=1,2&mode=race\|explore&source=&destination=` | selected route, all four presets, resources and counters; arbitrary endpoints in explore mode |
| POST | `/api/race` | start a race `{track, preset, algorithm, blocked, events, mode, source, destination}`; explore mode uses the selected one-lap path |
| GET | `/api/race/<id>?advance=0.2` | advance the simulation and return the state |
| POST | `/api/race/<id>/control` | `{action: nitro \| sprint \| refuel \| throttle}` |
| GET | `/api/lab?algorithm=&track=&target=` | algorithm trace |
| GET | `/api/championship?sort=&k=` | standings, top-k, sort checks, records |

Tests: `tests/integration/test_web_api.py`.

In Track Explorer, choose **Free exploration** and select Source and Destination from the dropdowns or click map vertices (the map click alternates between them). Choose **Full race plan** to plan the circuit's mandatory checkpoint sequence. In either mode, the four comparison cards use the same endpoints and blocked roads; **Select** makes that preset the highlighted route and **Start Race** uses it. Free exploration races are one lap from the selected source to destination. Weighted costs have different preset weights and should not be compared directly across presets.

## Racing screen controls

`Start engines` (or Enter / Space) runs the start lights. **N** nitro, **S** / **Shift** sprint, **R** pit for fuel, **C** camera (follow / full track), **P** pause, **M** mute (remembered). The music and engine sound are generated in the browser with WebAudio, so there are no audio files; browsers only allow sound after a click, which `Start engines` provides.

## Design notes

- Typography is scaled about 22% above the 1440×900 artboards; category labels are at least 12 px.
- Secondary text uses `#939CB3` (about 7.4:1 on the background) instead of the design's `#5A6175` (about 3:1); roads use `#565F76`; hollow markers have a solid backing and labels a dark outline so roads never run through text.
- The dashboard's tie-breaking tags follow the project specification §4.6 (most wins → lowest sum of finishing positions → best fastest lap → lower racer ID).
- Desktop-first layout, tested at 1440×900 and 1200×760.
