# Frozen Game Rules and Assumptions

These values are frozen for the implementation and experiments.

- 3 circuits, 2 laps per circuit, 10 mandatory ordered checkpoints per circuit.
- 1 human racer and 3 deterministic computer opponents.
- Maximum fuel: 100 units; initial fuel: 100.
- Base road fuel cost: `fuelCost = distance / 2.95` (retuned 2026-12-05 after correcting edge-arrival over-consumption). It was tuned by simulation so that fuel is decisive: on every circuit each racer burns at least 75 % of a tank in a 2-lap race, at least half of the field has to stop for fuel, a racer can only skip refuelling by finishing nearly empty, and no racer runs dry with the default event set (`tests/integration/test_rules_fairness_fuel.py`).
- Final-lap refuel rule: on the last lap a racer does not detour to a station when the fuel left already covers the rest of the lap.
- Fuel per edge: `fuelCost * (1 + 0.1 * (difficulty - 1))`, doubled while nitro is active.
- Fuel station purchase cap: 40 units; positive purchase stop time: 3 seconds. DP identifies required stops across all remaining laps using actual fuel and current station availability. At a required stop, or below 25 % of the tank, a racer buys up to the 40-unit cap to retain reserve for future outages/boosts. The player can also request a refuel. Refuelling and pickup collection happen only at a vertex, never after a racer has entered a road.
- Maximum nitro: 3 charges; nitro gives 1.5x speed for 4 seconds and doubles fuel use while active.
- Static obstacles: 3 roads per circuit carry `obstacle_penalty = 3`, placed by graph-aware backtracking (non-shortcut roads, not touching start/finish, at least 2 road hops apart). Oil-spill events add temporary obstacle penalties on top.
- Race time limit: 600 seconds. Unfinished racers receive no finish-position points.
- Unfinished ranking: completed laps descending, checkpoints completed descending, elapsed time ascending, racer ID ascending.
- Finished ties: lower racer ID wins.
- Event heap key: `(triggerTime, priority, insertionSequence)` ascending.
- No bonus points are used.
- All randomness is seeded and saved in experiment metadata.

## Same rules for player and opponents

- Full throttle moves the player at exactly the AI's normal pace (control multiplier 1.0); braking lowers it to a 0.25 floor. The "AI difficulty" setting (Easy 0.88 / Normal 1.0 / Hard 1.10) is an explicit, documented game option.
- Sprint (1.18x speed for 2 s, 1.2x fuel, 6 s cooldown) is available to every racer. Opponents use it by a fixed rule: the Shortcut racer on shortcut roads, the others on roads of length ≥ 12, only while fuel is above 50 %.
- Fuel, nitro, checkpoint order, events and refuelling rules are identical for all racers.

## Recovery policy (identical for all racers)

- After any closure or cost change, the route is recalculated from the racer's current state.
- **No legal route:** the racer waits in place; elapsed time keeps counting. It is marked DNF after 10 s of waiting when no scheduled event remains that could reopen a road, or after 60 s in any case.
- **Not enough fuel for the remaining part of the next road:** the racer stops. If it is not at a fuel station that a pending event may reopen, it is marked DNF after 5 s; in every case after 60 s.
- A DNF is written to the race event log and the racer receives no finish-position points.

## Cost normalization

The scalar route cost is:

```text
cost = wd*(distance/10) + wt*(effective_time/10)
     + wf*(effective_fuel/10) + wr*(difficulty/5)
     + wo*(obstacle_penalty/5)
```

All weights are non-negative. The four presets are Balanced, Speed, Economy, and Safety. The same `CostModel` is used by the Route Planner, race engine, Algorithm Lab and web API.

## Opponent strategies

1. Navigator: fixed planner route, deterministic reroute, refuels at the first eligible station *ahead* on its stored route (reachable with the fuel left) once below 25 % fuel.
2. Shortcut: uses an open shortcut when legal and falls back to a normal route if it closes; nearest reachable station below 25 %.
3. Distance: chooses the available route with the minimum distance and selects the nearest reachable station below 25 % fuel.

## DP fuel discretization

The refuelling DP works in tenths of a fuel unit (`fuel_scale = 10`), so a 100-unit tank has 1 001 fuel states and the 40-unit purchase cap is 400 steps. Edge demands are rounded up to the next tenth, which keeps every DP plan conservative (never under-estimates fuel). The recurrence allows `P ≤ 401` purchase choices per stop. Because every positive purchase has one fixed stop penalty, a sliding-window minimum evaluates it in `O(m · C)` time and `O(m · C)` space with `C = 1 001`, preserving reconstruction. Starting fuel and capacity are rounded down, while edge demands are rounded up, so the plan is conservative. The live engine uses floating-point fuel for travel.

## Route launch and termination (2026-12-05)

- Web Route A and Route B are candidates. Neither is selected automatically. Select a fuel-feasible candidate; changing the circuit, algorithm, preset, endpoints, closures or comparison invalidates the selection.
- The server validates the submitted exact path, legal roads, endpoints, ordered checkpoints and fuel over every configured lap. UI flags cannot override server validation. Free Exploration uses the selected endpoints and one lap.
- Closures affect entry to a road. A racer already on it may finish the road; it cannot teleport back to the source. Cost changes invalidate cached routes, with replanning at the next vertex.
- Race results are terminal when every racer finishes/DNFs or the 600-second simulation limit expires. Unfinished racers at the time/tick limit become DNF and receive zero points. A racer with no checkpoint progress for 60 simulated seconds also becomes DNF, preventing moving detour loops. In Free Exploration, reaching another vertex counts as progress.
- End Race explicitly classifies all remaining racers DNF. Finished racers retain their results. The web clock follows elapsed wall time while running, freezes during pause, and disposes countdown/poll timers on navigation.
- Completed-checkpoint telemetry counts each lap exactly once: two laps with ten checkpoints report 20, not 30.
- Web championship standings start empty, follow the three-circuit order, and record only played official races exactly once. Quick races never award season points. Round results persist in `data/web_championship.json`; an interrupted uncompleted round can be restarted after server restart.
- Nitro planning uses a budget of up to three optional pickup visits on the selected route, each with unit pickup-count cost and an abstract positional benefit. This budget is neither physical fuel nor detour time. Repeated occurrences of an already-listed pickup ID are excluded; the engine enforces actual charge capacity and availability.
