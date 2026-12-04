# Experimental Studies

Run `python run_experiments.py` (about one minute). It writes raw rows to `experiments/data/*.csv`, charts to `experiments/charts/*.png`, verification results and data-driven findings to `experiments/data/summary.json`, and the environment to `experiments/data/experiment_metadata.json`. `python build_report.py` turns these into section 7 of the PDF report.

Method: 2 warm-up calls then 5 timed repetitions (mean, median, population standard deviation) with `perf_counter`, the cyclic garbage collector disabled while timing (as `timeit` does), timings including the algorithm's own working structures but excluding input generation, rendering and file I/O. Correctness checks run separately from timed calls. Seed `20261204`.

1. **BFS/DFS** — sparse (avg degree 2.6) and dense (avg degree 8) graphs, 100-6400 vertices, full traversals; records runtime, visited vertices, examined edges and time per (V+E); verifies BFS minimum edge count (vs unit-weight Dijkstra) and DFS component count and cycle detection.
2. **Dijkstra/A\*** — the three circuits, two generated circuits and 10x10 to 60x60 grids; A* with an admissible heuristic and with h = 0; records runtime, expanded vertices, relaxed edges, heap operations and cost; verifies equal optimal cost and classifies A* as expanding fewer/equal/more vertices.
3. **DP/Greedy** — the specification example, two team-created counterexamples (ratio trap; leftover waste) and random instances (8-160 items, budgets 25/100/400); records benefit, selection, DP states and runtime; verifies DP against exhaustive search for up to 16 items.
4. **Event heap** — 100-20 000 events; insertion and extraction time, heap operations, comparisons; verifies order against (triggerTime, priority, insertionSequence), equal-time ties, lazy cancellation and expiry.
5. **Sorting/top-k** — Merge/Quick/Heap Sort on random, sorted, reverse-sorted and duplicate-heavy standings (n = 100-8000) with comparison counts; size-k heap top-k vs full sort for k = 1, 10, n/2, n-1; verifies identical rankings, top-k = prefix of the full sort, and the racer-ID tie-break.
