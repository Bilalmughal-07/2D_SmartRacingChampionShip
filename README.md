# Smart Racing Championship

Smart Racing Championship is a deterministic 2D top-down racing game for Design and Analysis of Algorithms. The game uses graph routing, dynamic programming, greedy planning, backtracking, an MST backbone, heaps, and three sorting algorithms as real gameplay services.

## Requirements

- Python 3.11+ (tested on 3.11.9).
- `pygame-ce` for the graphical game.
- `arcade` for the final user-facing application and all five screens.
- `matplotlib` for experiment charts.
- `pytest` and `ruff` for development checks.

## Install

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
```

If PowerShell blocks activation, run the commands with the Python executable inside `.venv` directly.

## Run

Validate all circuits:

```powershell
python run_validation.py
```

Run a deterministic headless race:

```powershell
python run_game.py --headless --track circuit_01
```

Launch the graphical application:

```powershell
python run_game.py
```

Launch the web frontend (all five screens, backed by the same engine):

```powershell
python run_web.py
```

It opens <http://127.0.0.1:8000>. See [`web/README.md`](web/README.md).

Generate a new circuit with the MST + backtracking pipeline:

```powershell
python run_generate_track.py --seed 7
```

Launch the final Arcade application:

```powershell
python run_arcade.py
```

The Arcade application provides the complete PLAN → RACE → REVIEW flow. It uses
the shared authoritative track repository, graph, route planner, resource
modules, race engine, algorithm lab, and championship scoring state. The Explorer
supports interactive endpoint selection, checkpoint-aware routing, route
comparison, resource planning, map inspection, and road-event rerouting. Racing
supports fixed-step graph movement, speed/brake/fork decisions, fuel, nitro,
sprint, closures, camera/minimap controls, and persistent results.

Build a Windows executable after installing development requirements:

```powershell
.\build_executable.ps1
```

The executables are created under `dist/SmartRacingChampionship/` and `dist/SmartRacingChampionshipArcade/`. PyInstaller builds for the operating system on which it runs; a Linux build is not a Windows `.exe`.

Controls: `1` Main Menu, `2` Track Explorer, `3` Racing Screen, `4` Algorithm Lab, `5` Dashboard, `Enter` starts a quick race, and `Esc` returns to the menu.

Run the championship:

```powershell
python run_championship.py
```

Run all five experiments and regenerate raw data/charts:

```powershell
python run_experiments.py
```

Run tests:

```powershell
python -m pytest
```

## Project rules

The fixed rules are documented in [`docs/game_rules.md`](docs/game_rules.md). The three JSON circuits are deterministic and validated at startup. Opponents use fixed strategies; there is no machine learning or reinforcement learning.

## Submission

Run `build_submission.ps1` after replacing the registration-number and section placeholders. It runs validation, tests, a headless smoke race, builds a clean staging directory, writes a manifest, and creates the final ZIP.

## Layout

- `src/smart_racing/algorithms`: algorithm implementations and counters.
- `src/smart_racing/model`: graph, race, and event records.
- `src/smart_racing/services`: route planning, event scheduling, racing, scoring, and validation.
- `src/smart_racing/ui`: optional Pygame UI with the five required areas.
- `tests`: unit and integration tests.
- `experiments`: headless measurement scripts, raw CSV/JSON, and charts.
- `docs`: architecture, rules, algorithm notes, test plan, experiments, and demo script.


## Route choice and race completion

In the web Explorer, inspect Route A/B and click **Select Route A** or **Select Route B**. There is no automatic selection. **Start Race** is enabled only for a selected feasible plan; the server checks the exact path and fuel over all laps again. Changing the planning inputs clears the selection. Free Exploration launches one lap between the chosen endpoints.

Races finish when the field is classified or the simulation time limit expires. A racer that makes no checkpoint progress for 60 simulated seconds is DNF. **End Race** provides an explicit terminal result. Use the dashboard's **Start Championship / Plan next round** to play an official season; quick races do not award championship points.

## Release and browser audits

`python tools/package_release.py` runs checks, builds both local-platform executables, includes all entry scripts, web assets, report builder, tests and experiment results, then verifies ZIP hashes and launches the extracted executables. The default filename is `DRAFT_Section.zip` until actual group details are supplied. On Windows, the PowerShell wrappers accept `-Python` for the interpreter path and stop on any failed command.

Browser regression (optional development dependency: Playwright):

```text
python tools/web_smoke.py
```

Pass `--browser-executable /path/to/chrome` to reuse installed Chromium. The regression isolates save data and checks explicit A/B selection, infeasible starts, exact route transfer, completion, replay, free endpoints and End Race.
