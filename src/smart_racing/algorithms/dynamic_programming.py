from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from smart_racing.algorithms.common import TraceCollector


@dataclass
class DPResult:
    value: float
    selected: list
    feasible: bool = True
    states: int = 0
    details: dict = None


def knapsack_01(items: list[dict], budget: int, trace: TraceCollector | None = None) -> DPResult:
    if budget < 0:
        raise ValueError("budget must be non-negative")
    dp = [[0.0] * (budget + 1) for _ in range(len(items) + 1)]
    for i, item in enumerate(items, 1):
        cost, benefit = int(item["cost"]), float(item["benefit"])
        for b in range(budget + 1):
            dp[i][b] = dp[i - 1][b]
            if cost <= b:
                dp[i][b] = max(dp[i][b], dp[i - 1][b - cost] + benefit)
        if trace is not None:
            from smart_racing.algorithms.common import Counters
            trace.emit(
                f"fill row {i} ({item.get('name', f'item {i}')})",
                {"row": i, "table": [row[:] for row in dp[: i + 1]], "budget": budget},
                Counters(states=i * (budget + 1)),
            )
    selected = []
    b = budget
    for i in range(len(items), 0, -1):
        if dp[i][b] != dp[i - 1][b]:
            selected.append(items[i - 1])
            b -= int(items[i - 1]["cost"])
    selected.reverse()
    if trace is not None:
        from smart_racing.algorithms.common import Counters
        trace.emit(
            "backtrack selections",
            {"selected": [s.get("name", str(s)) for s in selected], "value": dp[-1][-1]},
            Counters(states=(len(items) + 1) * (budget + 1)),
        )
    return DPResult(
        dp[-1][-1],
        selected,
        states=(len(items) + 1) * (budget + 1),
        details={"budget": budget, "table": dp},
    )


def refuel_dp(
    stops: list[dict],
    demands: list[int],
    capacity: int,
    starting_fuel: int,
    purchase_cap: int = 40,
    stop_time: float = 3.0,
    trace: TraceCollector | None = None,
) -> DPResult:
    if len(demands) != len(stops):
        raise ValueError("stops must contain one record for each route leg")
    inf = float("inf")
    dp = [[inf] * (capacity + 1) for _ in range(len(demands) + 1)]
    choices: dict[tuple[int, int], tuple[int, int]] = {}
    dp[0][min(capacity, starting_fuel)] = 0.0
    for j, demand in enumerate(demands):
        # Positive purchases all have the same fixed stop penalty. A sliding
        # minimum over previous fuel states therefore evaluates the identical
        # recurrence in O(C), rather than enumerating up to P buys per state.
        available = stops[j].get("available", False)
        window = deque()
        for after_purchase in range(capacity + 1):
            previous = after_purchase - 1
            if available and previous >= 0 and dp[j][previous] != inf:
                while window and dp[j][window[-1]] > dp[j][previous]:
                    window.pop()
                window.append(previous)
            while window and window[0] < after_purchase - purchase_cap:
                window.popleft()
            if after_purchase < demand:
                continue
            best, fuel, buy = dp[j][after_purchase], after_purchase, 0
            if window and dp[j][window[0]] + stop_time < best:
                fuel = window[0]
                buy = after_purchase - fuel
                best = dp[j][fuel] + stop_time
            if best != inf:
                next_fuel = after_purchase - demand
                dp[j + 1][next_fuel] = best
                choices[(j + 1, next_fuel)] = (fuel, buy)
    best_fuel, best = min(enumerate(dp[-1]), key=lambda pair: pair[1])
    if best == inf:
        return DPResult(inf, [], feasible=False, states=(len(demands) + 1) * (capacity + 1))
    plan = []
    state = (len(demands), best_fuel)
    while state[0] > 0:
        previous_fuel, buy = choices[state]
        plan.append({"stop_index": state[0] - 1, "buy": buy, "arrival_fuel": previous_fuel})
        state = (state[0] - 1, previous_fuel)
    plan.reverse()
    return DPResult(
        best,
        plan,
        states=(len(demands) + 1) * (capacity + 1),
        details={"destination_fuel": best_fuel},
    )
