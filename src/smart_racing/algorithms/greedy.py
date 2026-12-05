from __future__ import annotations

from typing import TYPE_CHECKING

from smart_racing.algorithms.dynamic_programming import DPResult

if TYPE_CHECKING:
    from smart_racing.algorithms.common import TraceCollector


def greedy_knapsack(items: list[dict], budget: int, trace: TraceCollector | None = None) -> DPResult:
    selected = []
    remaining = budget
    zero_positive = [i for i in items if int(i["cost"]) == 0 and float(i["benefit"]) > 0]
    for item in sorted(zero_positive, key=lambda x: int(x.get("id", 0))):
        selected.append(item)
    candidates = [i for i in items if i not in zero_positive and int(i["cost"]) > 0]
    candidates.sort(key=lambda x: (-float(x["benefit"]) / int(x["cost"]), int(x.get("id", 0))))
    value = sum(float(i["benefit"]) for i in selected)
    for item in candidates:
        cost = int(item["cost"])
        if cost <= remaining:
            selected.append(item)
            remaining -= cost
            value += float(item["benefit"])
            if trace is not None:
                from smart_racing.algorithms.common import Counters
                trace.emit(
                    f"take {item.get('name', 'item')} (ratio {float(item['benefit']) / cost:.2f})",
                    {"selected": [s.get("name", str(s)) for s in selected], "remaining": remaining, "value": value},
                    Counters(states=len(selected)),
                )
        elif trace is not None:
            from smart_racing.algorithms.common import Counters
            trace.emit(
                f"skip {item.get('name', 'item')} (cost {cost} > remaining {remaining})",
                {"selected": [s.get("name", str(s)) for s in selected], "remaining": remaining, "value": value},
                Counters(states=len(selected)),
            )
    return DPResult(
        value,
        selected,
        states=len(items),
        details={"remaining_budget": remaining, "heuristic": True},
    )
