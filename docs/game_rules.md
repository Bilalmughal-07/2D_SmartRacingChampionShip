# Frozen Game Rules and Assumptions

These values are frozen for the implementation and experiments.

- 3 circuits, 2 laps per circuit, 10 mandatory ordered checkpoints per circuit.
- 1 human racer and 3 deterministic computer opponents.
- Maximum fuel: 100 units; initial fuel: 100.
- Base road fuel cost: `fuelCost = distance / 3` (frozen 2026-12-04). It was tuned by simulation so that fuel is decisive: on every circuit each racer burns at least 75 % of a tank in a 2-lap race, at least half of the field has to stop for fuel, a racer can only skip refuelling by finishing nearly empty, and no racer runs dry with the default event set (`tests/integration/test_rules_fairness_fuel.py`).
- Final-lap refuel rule: on the last lap a racer does not detour to a station when the fuel left already covers the rest of the lap.
- Fuel per edge: `fuelCost * (1 + 0.1 * (difficulty - 1))`, doubled while nitro is active.
- Fuel station purchase cap: 40 units; positive purchase stop time: 3 seconds. Racers refuel at an active station when below 25 % of the tank (the player can also request a refuel).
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

The refuelling DP works in tenths of a fuel unit (`fuel_scale = 10`), so a 100-unit tank has 1 001 fuel states and the 40-unit purchase cap is 400 steps. Edge demands are rounded up to the next tenth, which keeps every DP plan conservative (never under-estimates fuel). The straightforward DP is `O(m · C · P)` with `C = 1 001` states and `P ≤ 401` purchase choices per stop; unreachable states stay at infinity and are skipped. The live engine uses floating-point fuel for travel.
