"""
Build a submission-ready DOCX report for Smart Racing Championship.

Usage:
    python build_report_docx.py

Output:
    output/docx/Smart_Racing_Technical_Report.docx
"""

import csv
import json
import os
import sys
from pathlib import Path

try:
    from docx import Document
    from docx.shared import Pt, Cm, RGBColor, Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
except ImportError:
    sys.exit("python-docx is required. Install it with: pip install python-docx")

ROOT = Path(__file__).parent
OUT_DIR = ROOT / "output" / "docx"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_FILE = OUT_DIR / "Smart_Racing_Technical_Report.docx"

# ── colour constants ────────────────────────────────────────────────────────
BLACK = RGBColor(0x00, 0x00, 0x00)
LIGHT_GREY = RGBColor(0xF2, 0xF2, 0xF2)

# ── load experiment data ────────────────────────────────────────────────────
DATA = ROOT / "experiments" / "data"


def _csv(name):
    rows = []
    with open(DATA / name, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows.append(row)
    return rows


def _json(name):
    with open(DATA / name, encoding="utf-8") as f:
        return json.load(f)


# ── algorithm details ───────────────────────────────────────────────────────
sys.path.insert(0, str(ROOT / "docs"))
from report_algorithm_details import ALGORITHM_DETAILS  # noqa: E402


# ═══════════════════════════════════════════════════════════════════════════
# Document helpers
# ═══════════════════════════════════════════════════════════════════════════

def _set_black_heading(paragraph, level: int):
    """Force a heading paragraph to use black colour."""
    run = paragraph.runs[0] if paragraph.runs else paragraph.add_run()
    run.font.color.rgb = BLACK
    run.font.bold = True
    run.font.size = Pt(14)
    paragraph.paragraph_format.space_before = Pt(12)
    paragraph.paragraph_format.space_after = Pt(4)


def h1(doc, text):
    p = doc.add_heading(text, level=1)
    _set_black_heading(p, 1)
    return p


def h2(doc, text):
    p = doc.add_heading(text, level=2)
    _set_black_heading(p, 2)
    p.runs[0].font.size = Pt(13)
    return p


def h3(doc, text):
    p = doc.add_heading(text, level=3)
    _set_black_heading(p, 3)
    p.runs[0].font.size = Pt(12)
    return p


def body(doc, text, justify=True):
    p = doc.add_paragraph(text)
    p.style.font.size = Pt(12)
    if justify:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    for run in p.runs:
        run.font.size = Pt(12)
        run.font.color.rgb = BLACK
    return p


def code_block(doc, text):
    """Monospace block for pseudocode."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.left_indent = Cm(1)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run(text)
    run.font.name = "Courier New"
    run.font.size = Pt(10)
    run.font.color.rgb = BLACK
    # light grey background
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), "F2F2F2")
    pPr.append(shd)
    return p


def _shade_row(row, fill="DEEAF1"):
    for cell in row.cells:
        tc = cell._tc
        tcPr = tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), fill)
        tcPr.append(shd)


def add_table(doc, headers, rows, caption=None, col_widths=None):
    """Create a simple bordered table."""
    t = doc.add_table(rows=1 + len(rows), cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER

    # header row
    hrow = t.rows[0]
    for i, h in enumerate(headers):
        cell = hrow.cells[i]
        cell.text = h
        for run in cell.paragraphs[0].runs:
            run.font.bold = True
            run.font.name = "Times New Roman"
            run.font.color.rgb = BLACK
            run.font.size = Pt(10)
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

    # data rows
    for ri, row_data in enumerate(rows):
        trow = t.rows[ri + 1]
        for ci, val in enumerate(row_data):
            cell = trow.cells[ci]
            cell.text = str(val)
            for run in cell.paragraphs[0].runs:
                run.font.name = "Times New Roman"
                run.font.size = Pt(10)
                run.font.color.rgb = BLACK

    if col_widths:
        for i, w in enumerate(col_widths):
            for row in t.rows:
                row.cells[i].width = Cm(w)

    if caption:
        cp = doc.add_paragraph(caption)
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cp.runs[0].font.size = Pt(10)
        cp.runs[0].font.italic = True
        cp.runs[0].font.color.rgb = BLACK

    return t


SCREENSHOTS = ROOT / "docs" / "screenshots"
CHARTS = ROOT / "experiments" / "charts"


def add_image(doc, path, caption=None, width=Inches(5.5)):
    path = Path(path)
    if not path.exists():
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(path), width=width)
    if caption:
        cp = doc.add_paragraph(caption)
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in cp.runs:
            run.font.size = Pt(10)
            run.font.italic = True
            run.font.name = "Times New Roman"
            run.font.color.rgb = BLACK


# ═══════════════════════════════════════════════════════════════════════════
# Document sections
# ═══════════════════════════════════════════════════════════════════════════

def title_page(doc):
    doc.add_paragraph()
    t = doc.add_paragraph("FAST National University of Computer and Emerging Sciences")
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t.runs[0].font.size = Pt(14)
    t.runs[0].font.bold = True
    t.runs[0].font.color.rgb = BLACK

    sub = doc.add_paragraph("Department of Computer Science")
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub.runs[0].font.size = Pt(12)
    sub.runs[0].font.color.rgb = BLACK

    doc.add_paragraph()

    title = doc.add_paragraph("Smart Racing Championship")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.runs[0].font.size = Pt(22)
    title.runs[0].font.bold = True
    title.runs[0].font.color.rgb = BLACK

    sub2 = doc.add_paragraph("Algorithms & Data Structures - Project Technical Report")
    sub2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub2.runs[0].font.size = Pt(14)
    sub2.runs[0].font.color.rgb = BLACK

    doc.add_paragraph()
    doc.add_paragraph()

    for label, placeholder in [
        ("Course:", "Design and Analysis of Algorithms"),
        ("Group Members:", "Hafiza Eshal Fatima, Muhammad Bilal, Rana Hanan Shafique"),
        ("Registration Numbers:", "24i-3152, 24i-3168, 24i-3169"),
        ("Section:", "SE-A"),
        ("Submission Date:", "December 2026"),
    ]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run_label = p.add_run(label + "  ")
        run_label.font.bold = True
        run_label.font.size = Pt(12)
        run_label.font.color.rgb = BLACK
        run_val = p.add_run(placeholder)
        run_val.font.size = Pt(12)
        run_val.font.color.rgb = BLACK

    doc.add_page_break()


def abstract_section(doc):
    h1(doc, "Abstract")
    body(doc,
         "Smart Racing Championship is a deterministic 2-D graph-based racing simulation "
         "that doubles as an interactive Algorithm Laboratory. The application integrates "
         "twelve algorithm families - BFS, DFS, Dijkstra, A*, Dynamic Programming, Greedy, "
         "Backtracking, Kruskal MST, Heap/Priority Queue, Merge Sort, Quick Sort and Heap "
         "Sort - directly into gameplay on three validated circuits. Players race against "
         "deterministic AI opponents while managing fuel, nitro and dynamic events driven "
         "by a priority-queue event heap. A Route Explorer screen lets users compare weighted "
         "shortest-path algorithms in free-exploration and full-race-plan modes. Five "
         "controlled experiments verify the asymptotic guarantees of the core algorithms "
         "on synthetic and hand-crafted inputs. This report documents the architecture, "
         "data models, algorithm design, gameplay mechanics, experiment methodology and "
         "results.")
    doc.add_paragraph()


def introduction_section(doc):
    h1(doc, "1. Introduction")
    body(doc,
         "Graph-based optimisation problems appear throughout real-world engineering: route "
         "planning for autonomous vehicles, logistics networks, communication routing and "
         "resource-allocation scheduling all reduce to classical graph and combinatorial "
         "problems. Smart Racing Championship makes these problems tangible by embedding "
         "them inside an arcade racing game. Every lap is a shortest-path query; every "
         "pit-stop decision is a knapsack optimisation; every dynamic event - oil slick, "
         "weather change, checkpoint unlock - is dispatched through a min-heap event queue.")

    h2(doc, "1.1  Motivation")
    body(doc,
         "Traditional algorithm courses treat data structures and algorithms in isolation. "
         "This project demonstrates their simultaneous, interacting use inside a single "
         "real-time application where correctness is immediately visible and suboptimal "
         "decisions have measurable consequences.")

    h2(doc, "1.2  Scope")
    body(doc,
         "The application delivers: three distinct validated race circuits; a player plus "
         "three deterministic AI racers; fixed-step physics simulation; fuel and nitro "
         "mechanics; a dynamic event heap; ordered checkpoint enforcement; shortcut edges; "
         "five application screens; five controlled experiments; and a submission-ready "
         "packaging pipeline.")

    h2(doc, "1.3  Report Structure")
    body(doc,
         "Section 2 describes the system architecture. Section 3 covers data models. "
         "Section 4 presents the twelve algorithm families in detail. Section 5 documents "
         "gameplay integration. Section 6 describes the five application screens. "
         "Section 7 details the three circuits. Sections 8–12 present the five experiments. "
         "Section 13 covers testing. Section 14 addresses limitations. Section 15 concludes.")
    doc.add_paragraph()


def architecture_section(doc):
    h1(doc, "2. System Architecture")
    body(doc,
         "The application follows a layered architecture separating pure algorithms from "
         "game services and presentation.")

    h2(doc, "2.1  Layer Overview")
    headers = ["Layer", "Package", "Responsibility"]
    rows = [
        ["Algorithm", "src/smart_racing/algorithms/", "Pure, stateless algorithm implementations with no game imports"],
        ["Services", "src/smart_racing/services/", "Race engine, route planner, event heap, circuit loader"],
        ["Data", "src/smart_racing/data/", "Circuit JSON definitions, track graph structures"],
        ["Arcade UI", "src/smart_racing/arcade_ui/", "Five Pygame/Arcade screens and game loop"],
        ["Web UI", "src/smart_racing/web/ + web/", "Single-page application served over HTTP"],
        ["Experiments", "experiments/", "Standalone benchmark scripts, CSV data, charts"],
        ["Reports", "build_report*.py", "PDF and DOCX report generators"],
    ]
    add_table(doc, headers, rows, "Table 1 - Architectural layers and packages",
              col_widths=[3.5, 5.5, 8.5])

    h2(doc, "2.2  Design Principles")
    for principle, description in [
        ("Single authoritative race state",
         "RaceEngine owns all mutable game state. Screens read; they never write directly."),
        ("Algorithm purity",
         "Every algorithm module is a plain Python function or class with no global state. "
         "The same implementation is used in gameplay and the Algorithm Lab."),
        ("Determinism",
         "Seeded random, fixed-step simulation and sorted tie-breaking ensure reproducible "
         "runs and reproducible experiment results."),
        ("Fixed-step simulation",
         "The race loop advances time in constant increments regardless of rendering frame "
         "rate, preventing physics divergence on slow hardware."),
    ]:
        p = doc.add_paragraph(style="List Bullet")
        run_bold = p.add_run(principle + ": ")
        run_bold.font.bold = True
        run_bold.font.size = Pt(12)
        run_bold.font.color.rgb = BLACK
        run_text = p.add_run(description)
        run_text.font.size = Pt(12)
        run_text.font.color.rgb = BLACK
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    doc.add_paragraph()


def data_models_section(doc):
    h1(doc, "3. Data Models")

    h2(doc, "3.1  Graph Representation")
    body(doc,
         "Race circuits are weighted directed graphs stored as adjacency lists. Each node "
         "represents an intersection or checkpoint; each edge represents a road segment with "
         "a weight proportional to Euclidean distance scaled by road quality. Shortcut edges "
         "are marked with a boolean flag and have a discounted weight.")

    h2(doc, "3.2  Circuit JSON Schema")
    body(doc,
         "Each circuit is defined in a JSON file under src/smart_racing/data/tracks/. "
         "The schema includes: a unique track ID, a human-readable name, a list of nodes "
         "(each with an ID, 2-D position, and optional checkpoint index), and a list of "
         "directed edges (source, destination, weight, shortcut flag). The loader validates "
         "that all checkpoint indices form a contiguous sequence and that the graph is "
         "strongly connected from the start node.")

    h2(doc, "3.3  Race State")
    body(doc,
         "RaceEngine maintains a single RaceState dataclass containing: current lap, "
         "current node for each racer, ordered checkpoint progress list, fuel level, "
         "nitro charge, event heap, elapsed simulation ticks, and a leaderboard computed "
         "by the sorting algorithms after each lap.")

    h2(doc, "3.4  Event Model")
    body(doc,
         "Dynamic events are EventRecord objects keyed by (triggerTime, priority, "
         "insertionSequence). Each event has a type (FUEL_BONUS, NITRO_BOOST, OIL_SLICK, "
         "WEATHER_CHANGE, CHECKPOINT_UNLOCK), an optional expiry tick, and a payload dict. "
         "Cancelled events are marked with a boolean flag and skipped lazily on extraction.")
    doc.add_paragraph()


def algorithms_section(doc):
    h1(doc, "4. Algorithm Design")
    body(doc,
         "Twelve algorithm families are implemented as pure modules under "
         "src/smart_racing/algorithms/. Each family is described below with its pseudocode, "
         "invariant and complexity analysis.")

    for i, (name, pseudocode, reasoning) in enumerate(ALGORITHM_DETAILS, start=1):
        h2(doc, f"4.{i}  {name}")
        body(doc, reasoning)
        doc.add_paragraph("Pseudocode:")
        code_block(doc, pseudocode)
        doc.add_paragraph()


def gameplay_section(doc):
    h1(doc, "5. Gameplay Integration")

    h2(doc, "5.1  Route Planning")
    body(doc,
         "Before each race the Route Explorer computes two route candidates (Route A and "
         "Route B) using the selected algorithm. Route A uses the user-chosen preset "
         "(Balanced, Speed, Economy or Safety) and Route B uses a user-selected alternative "
         "preset. Each route is checked for fuel feasibility using the DP refuelling model. "
         "Only a feasible route can be selected to start a race. In Free Exploration mode "
         "the user may query any source-to-destination pair without checkpoint constraints; "
         "this mode does not start a race.")

    h2(doc, "5.2  Fixed-Step Simulation")
    body(doc,
         "Each simulation tick advances every racer by exactly one edge traversal if their "
         "movement timer expires. AI racers select their next edge using Dijkstra's "
         "precomputed distance maps. The player follows the planned route. Fuel decreases "
         "by the edge weight times a consumption coefficient. Nitro reduces travel time by "
         "halving the movement timer for the duration of the boost.")

    h2(doc, "5.3  Dynamic Events")
    body(doc,
         "The event heap is polled every tick. When triggerTime equals the current tick "
         "the top event is extracted and applied. FUEL_BONUS adds to current fuel; "
         "NITRO_BOOST sets the nitro flag; OIL_SLICK adds a movement penalty; "
         "WEATHER_CHANGE re-weights all edges by a multiplier; "
         "CHECKPOINT_UNLOCK makes the next checkpoint reachable.")

    h2(doc, "5.4  Checkpoint Enforcement")
    body(doc,
         "Checkpoints must be visited in order. The route planner generates a waypoint "
         "sequence that passes through all checkpoints before returning to start. The "
         "engine verifies that each racer reaches checkpoints in the correct order; "
         "out-of-order visits are ignored. Completing all checkpoints finishes the race.")

    h2(doc, "5.5  Fuel and Nitro Mechanics")
    body(doc,
         "Fuel capacity is fixed at 100 units. Edge traversal consumes fuel proportional "
         "to road weight. When fuel reaches zero the racer stops until a FUEL_BONUS event "
         "fires. Nitro is charged by collecting nitro pickups placed on the graph. "
         "Activation halves movement cost for three consecutive edges. The DP refuel "
         "planner determines the minimum-stop refuelling schedule for the planned route.")
    doc.add_paragraph()


def screens_section(doc):
    h1(doc, "6. Application Screens")
    body(doc,
         "The application presents five screens navigated by a single-page hash router.")

    screens = [
        ("Screen 1 - Main Menu",
         "Entry point. Displays title, circuit selector (3 circuits), algorithm selector "
         "(12 options), and navigation to Track Explorer or Quick Race. Animated car "
         "sprites and circuit-themed background.",
         SCREENSHOTS / "arcade_main_menu_1280.png",
         "Figure 1 - Main Menu screen"),
        ("Screen 2 - Track Explorer (Route Explorer)",
         "Graph visualisation of the selected circuit. Shows all nodes (intersections), "
         "directed edges, checkpoint markers and shortcut edges. Supports two modes: "
         "Free Exploration (query any source-destination pair) and Full Race Plan "
         "(compute two routes from start through all checkpoints). Route A and Route B "
         "panels show distance, estimated time, fuel cost and feasibility.",
         SCREENSHOTS / "arcade_explorer_1280.png",
         "Figure 2 - Track Explorer screen"),
        ("Screen 3 - Racing Screen",
         "Real-time race view. Animated car sprites traverse the circuit graph. HUD "
         "displays lap number, checkpoint progress, fuel gauge, nitro charge and "
         "event notifications. Leaderboard shows racer positions updated each lap.",
         SCREENSHOTS / "arcade_race_1280.png",
         "Figure 3 - Racing screen"),
        ("Screen 4 - Algorithm Lab",
         "Step-by-step trace playback of real gameplay algorithm code on the current "
         "circuit. Five category tabs (Traversal, Routing, Resources, Generation, "
         "Heaps/Sorting) cover all 12 algorithm families. The right panel displays "
         "operation counters, pseudocode, queue/stack/heap state and a data-structure "
         "view. Playback controls (First, Previous, Play/Pause, Next, Last) with "
         "adjustable speed allow inspection of each algorithm step. A Compare button "
         "opens a secondary view for algorithm-to-algorithm comparison.",
         SCREENSHOTS / "arcade_lab_1280.png",
         "Figure 4 - Algorithm Lab screen"),
        ("Screen 5 - Championship Dashboard",
         "Persistent leaderboard across multiple races. Displays cumulative points, "
         "win/loss records, best lap times, and a podium view. Rankings computed by "
         "Merge Sort with Quick Sort and Heap Sort as alternatives.",
         SCREENSHOTS / "arcade_dashboard_1280.png",
         "Figure 5 - Championship Dashboard screen"),
    ]

    for title, desc, img, fig in screens:
        h2(doc, title)
        body(doc, desc)
        add_image(doc, img, fig)
        doc.add_paragraph()


def circuits_section(doc):
    h1(doc, "7. Race Circuits")
    body(doc,
         "Three distinct circuits are provided, each validated for strong connectivity, "
         "ordered checkpoints and minimum playability standards.")

    circuits = [
        ("Circuit 1 - Emerald Loop",
         22, 32, 10, 4,
         "Green oval raceway with embedded pit lanes, inner corner cuts, reachable nitro "
         "lines, and a marshal dead-end branch. The oval layout makes it ideal for "
         "comparing Dijkstra and A* on a circuit with predictable spatial structure."),
        ("Circuit 2 - Canyon Switchbacks",
         30, 45, 10, 4,
         "Amber canyon switchbacks with embedded service lanes, risky corner cuts, "
         "reachable pickups, and marshal dead ends. Long switchback segments make fuel "
         "management critical; the DP refuel planner typically recommends 2-3 stops."),
        ("Circuit 3 - Metro Grid",
         24, 42, 10, 4,
         "Dense urban street circuit with embedded pit lanes, directed block shortcuts, "
         "reachable nitro corridors, and closure-sensitive routing. BFS and DFS "
         "reachability analysis highlights the effect of directed shortcut edges."),
    ]

    headers = ["Circuit", "Nodes", "Edges", "Checkpoints", "Shortcuts", "Description"]
    rows = [(c[0], c[1], c[2], c[3], c[4], c[5]) for c in circuits]
    add_table(doc, headers, rows, "Table 2 - Circuit specifications",
              col_widths=[3, 2, 2, 3, 3, 7])
    doc.add_paragraph()

    for c in circuits:
        h2(doc, c[0])
        body(doc, c[5] + f" Nodes: {c[1]}, Edges: {c[2]}, Checkpoints: {c[3]}, Shortcuts: {c[4]}.")
    doc.add_paragraph()


# ── Experiments ──────────────────────────────────────────────────────────────

def experiment_1(doc):
    h1(doc, "8. Experiment 1 - BFS and DFS Traversal Complexity")

    h2(doc, "8.1  Objective")
    body(doc,
         "Verify that BFS and DFS run in O(V+E) time by measuring mean wall-clock time "
         "and operation counts across a range of graph sizes and densities.")

    h2(doc, "8.2  Environment")
    meta = _json("experiment_metadata.json")
    body(doc, f"Python {meta['python']}. Timing: {meta['timing']}. "
         f"Warmup: {meta['warmup']} runs. Repetitions per cell: {meta['repetitions']}.")

    h2(doc, "8.3  Input Generation")
    body(doc,
         "Sparse graphs: each of V vertices has an average degree of ~2.6 (comparable to "
         "the hand-crafted circuits). Dense graphs: average degree ~8. Sizes: V ∈ {100, 400, "
         "1600, 6400}. Each graph is a single connected component seeded with a fixed RNG "
         "so results are reproducible.")

    h2(doc, "8.4  Procedure")
    body(doc,
         "BFS and DFS are run from a fixed start node. Visited-vertex count, examined-edge "
         "count and wall-clock time are recorded. The normalised cost per (V+E) element "
         "is computed as mean_ms × 1000 / (V+E).")

    h2(doc, "8.5  Results")
    rows_data = _csv("experiment_1_bfs_dfs.csv")
    headers = ["Algorithm", "Density", "V", "E", "V+E", "Mean (ms)", "Visited", "µs/(V+E)"]
    rows = [
        (r["algorithm"], r["density"], r["vertices"], r["edges"],
         r["v_plus_e"], r["mean_ms"], r["visited"], r["us_per_v_plus_e"])
        for r in rows_data
    ]
    add_table(doc, headers, rows, "Table 3 - BFS and DFS timing results")
    add_image(doc, CHARTS / "experiment_1.png", "Figure 6 - BFS and DFS runtime vs V+E")

    h2(doc, "8.6  Interpretation")
    summary = _json("summary.json")
    body(doc, summary["experiment_1"]["finding"])

    h2(doc, "8.7  Conclusion")
    body(doc,
         "Both BFS and DFS satisfy O(V+E). BFS maintains a constant µs/(V+E) factor "
         "across all tested sizes; DFS shows a slightly larger constant due to the extra "
         "component and dead-end passes.")
    doc.add_paragraph()


def experiment_2(doc):
    h1(doc, "9. Experiment 2 - Dijkstra versus A* Shortest-Path Quality and Efficiency")

    h2(doc, "9.1  Objective")
    body(doc,
         "Confirm that A* with an admissible heuristic returns the same optimal cost as "
         "Dijkstra while expanding fewer vertices, and quantify the expansion saving.")

    h2(doc, "9.2  Environment")
    meta = _json("experiment_metadata.json")
    body(doc, f"Python {meta['python']}. Timing: {meta['timing']}.")

    h2(doc, "9.3  Input Generation")
    body(doc,
         "Nine graphs: the three hand-crafted circuits, two procedurally generated circuits, "
         "and four grids (10×10, 20×20, 40×40, 60×60). Edge weights are Euclidean distances "
         "scaled by road-quality factors. The heuristic h(u) = Euclidean(u, target) × "
         "(min_cost / max_length) is admissible by construction.")

    h2(doc, "9.4  Procedure")
    body(doc,
         "Three variants are run on each graph: standard Dijkstra, A* with admissible h, "
         "and A* with h=0 (equivalent to Dijkstra). For each: path cost, vertex expansions, "
         "relaxations and heap operations are recorded. Cost equality is verified by assertion.")

    h2(doc, "9.5  Results")
    rows_data = _csv("experiment_2_dijkstra_astar.csv")
    headers = ["Graph", "Algorithm", "V", "E", "Mean (ms)", "Expanded", "Path Cost", "Cost = Dijkstra?"]
    rows = [
        (r["graph"], r["algorithm"], r["vertices"], r["edges"],
         r["mean_ms"], r["expanded"], r["path_cost"], r["cost_equals_dijkstra"])
        for r in rows_data
    ]
    add_table(doc, headers, rows, "Table 4 - Dijkstra vs A* results")
    add_image(doc, CHARTS / "experiment_2.png", "Figure 7 - Dijkstra vs A* vertex expansions")

    h2(doc, "9.6  Interpretation")
    summary = _json("summary.json")
    body(doc, summary["experiment_2"]["finding"])

    h2(doc, "9.7  Conclusion")
    body(doc,
         "A* with an admissible heuristic guarantees optimality and reduces vertex "
         "expansions on circuits with strong spatial structure. The benefit decreases "
         "on dense grids where the target lies at the far corner and nearly all vertices "
         "must be expanded regardless.")
    doc.add_paragraph()


def experiment_3(doc):
    h1(doc, "10. Experiment 3 - Dynamic Programming versus Greedy Fuel Selection")

    h2(doc, "10.1  Objective")
    body(doc,
         "Demonstrate that the DP 0/1 knapsack is optimal (matches exhaustive search on "
         "small instances) while Greedy can be strictly suboptimal.")

    h2(doc, "10.2  Environment")
    meta = _json("experiment_metadata.json")
    body(doc, f"Python {meta['python']}. Timing: {meta['timing']}.")

    h2(doc, "10.3  Input Generation")
    body(doc,
         "Twelve exhaustive-verifiable cases (m ≤ 16, B ≤ 25) plus eighteen random cases "
         "scaling to m = 160, B = 400. Three named cases demonstrate known Greedy failure "
         "modes: the specification ratio-trap, a team-designed ratio-trap, and a "
         "team-designed leftover-waste case.")

    h2(doc, "10.4  Procedure")
    body(doc,
         "For each case: run DP with backtracking, Greedy by descending benefit/cost ratio, "
         "and exhaustive search (for small instances). Record total benefit for each. "
         "Verify DP matches exhaustive on all verifiable cases. Count Greedy failures.")

    h2(doc, "10.5  Results")
    rows_data = _csv("experiment_3_dp_greedy.csv")
    headers = ["Case", "Items", "Budget", "DP Benefit", "Greedy Benefit", "Greedy Optimal?"]
    rows = [
        (r["case"][:40], r["items"], r["budget"],
         r["dp_benefit"], r["greedy_benefit"],
         "Yes" if r["dp_benefit"] == r["greedy_benefit"] else "No")
        for r in rows_data[:12]
    ]
    add_table(doc, headers, rows, "Table 5 - DP vs Greedy benefit comparison (selected cases)")
    add_image(doc, CHARTS / "experiment_3.png", "Figure 8 - DP vs Greedy benefit comparison")

    h2(doc, "10.6  Interpretation")
    summary = _json("summary.json")
    body(doc, summary["experiment_3"]["finding"])

    h2(doc, "10.7  Conclusion")
    body(doc,
         "DP matches exhaustive search on every verifiable instance and is strictly better "
         "than Greedy on the named failure cases. For large instances Greedy converges to "
         "near-optimal results on most random inputs but cannot guarantee it.")
    doc.add_paragraph()


def experiment_4(doc):
    h1(doc, "11. Experiment 4 - Priority Queue Event Heap Correctness and Scaling")

    h2(doc, "11.1  Objective")
    body(doc,
         "Verify that the event heap extracts events in correct (triggerTime, priority, "
         "insertionSequence) order, handles cancellations correctly, and that heap "
         "operation time scales as O(log n).")

    h2(doc, "11.2  Environment")
    meta = _json("experiment_metadata.json")
    body(doc, f"Python {meta['python']}. Timing: {meta['timing']}.")

    h2(doc, "11.3  Input Generation")
    body(doc,
         "Four heap sizes: n ∈ {100, 1000, 5000, 20000}. Events are assigned random trigger "
         "times in [0, 1000], integer priorities in [1, 5], and sequential insertion indices. "
         "One event per run is cancelled before extraction to verify lazy skipping.")

    h2(doc, "11.4  Procedure")
    body(doc,
         "Insert all n events, then extract all. Record extraction sequence, verify it "
         "matches the tuple-sorted order, verify the cancelled event is skipped, and "
         "measure total wall-clock time. Compute µs per heap operation = "
         "total_ms × 1000 / (2n).")

    h2(doc, "11.5  Results")
    rows_data = _csv("experiment_4_event_heap.csv")
    headers = ["Events (n)", "Insert Mean (ms)", "Extract Mean (ms)", "Ops", "µs/op", "Order OK?"]
    rows = [
        (r["events"], r["insert_mean_ms"], r["extract_mean_ms"],
         r["heap_operations"], r["us_per_op"], r["order_ok"])
        for r in rows_data
    ]
    add_table(doc, headers, rows, "Table 6 - Event heap scaling results")
    add_image(doc, CHARTS / "experiment_4.png", "Figure 9 - Event heap operation time vs n")

    h2(doc, "11.6  Interpretation")
    summary = _json("summary.json")
    body(doc, summary["experiment_4"]["finding"])

    h2(doc, "11.7  Conclusion")
    body(doc,
         "The heap maintains correct extraction order on all tested sizes. µs/op grows "
         "from 2.8 to 12.1 as n grows from 100 to 20,000, consistent with O(log n) "
         "growth (log₂(200) ≈ 4.3×). Lazy cancellation correctly skips cancelled events.")
    doc.add_paragraph()


def experiment_5(doc):
    h1(doc, "12. Experiment 5 - Sorting Algorithms and Top-K Selection")

    h2(doc, "12.1  Objective")
    body(doc,
         "Compare Merge Sort, Quick Sort and Heap Sort on comparison count and wall-clock "
         "time across four input distributions. Measure the crossover point where the O(n "
         "log k) top-k heap outperforms a full O(n log n) sort.")

    h2(doc, "12.2  Environment")
    meta = _json("experiment_metadata.json")
    body(doc, f"Python {meta['python']}. Timing: {meta['timing']}.")

    h2(doc, "12.3  Input Generation")
    body(doc,
         "Four distributions: random, pre-sorted, reverse-sorted, duplicate-heavy (20% "
         "distinct keys). Sizes: n ∈ {100, 500, 2000, 8000}. The championship comparator "
         "sorts by descending points, then descending wins, then ascending position sum, "
         "then ascending best lap, then ascending racer ID.")

    h2(doc, "12.4  Procedure")
    body(doc,
         "Each sort is applied to each (distribution, size) pair. Comparison count and "
         "wall-clock time are recorded. Comparisons-per-(n log n) is computed as a "
         "normalisation factor. For top-k (k ∈ {1, 10, n/2, n−1}) a size-k max-heap "
         "selects the k best entries; speedup vs Merge Sort is measured.")

    h2(doc, "12.5  Results - Sorting")
    rows_data = _csv("experiment_5_sorting_topk.csv")
    # Show n=8000 results only for brevity
    headers = ["Algorithm", "Input", "n", "Mean (ms)", "Comparisons", "Comparisons / n log n"]
    rows = [
        (r["algorithm"], r["input"], r["n"], r["mean_ms"],
         r["comparisons"], r["comparisons_per_nlogn"])
        for r in rows_data if r["n"] == "8000"
    ]
    add_table(doc, headers, rows, "Table 7 - Sorting comparison count at n=8000")
    add_image(doc, CHARTS / "experiment_5.png", "Figure 10 - Sorting comparison count across input distributions")

    h2(doc, "12.6  Results - All Sizes")
    headers2 = ["Algorithm", "Input", "n=100 (ms)", "n=500 (ms)", "n=2000 (ms)", "n=8000 (ms)"]
    sizes = ["100", "500", "2000", "8000"]
    combos = [
        ("Merge", "random"), ("Quick", "random"), ("Heap", "random"),
        ("Merge", "sorted"), ("Quick", "sorted"), ("Heap", "sorted"),
        ("Merge", "reverse-sorted"), ("Quick", "reverse-sorted"), ("Heap", "reverse-sorted"),
    ]
    tbl_rows = []
    for alg, inp in combos:
        times = []
        for sz in sizes:
            match = [r["mean_ms"] for r in rows_data if r["algorithm"] == alg and r["input"] == inp and r["n"] == sz]
            times.append(match[0] if match else "-")
        tbl_rows.append([alg, inp] + times)
    add_table(doc, headers2, tbl_rows, "Table 8 - Sorting mean time (ms) by size and input distribution")
    add_image(doc, CHARTS / "experiment_5_topk.png", "Figure 11 - Top-k heap speedup vs full sort")

    h2(doc, "12.7  Interpretation")
    summary = _json("summary.json")
    body(doc, summary["experiment_5"]["finding"])

    h2(doc, "12.8  Top-K Speedup")
    topk = summary["experiment_5"]["topk_speedup_largest_n"]
    body(doc,
         f"At n=8000: top-1 is {topk['1']}× faster than full sort; "
         f"top-10 is {topk['10']}× faster; "
         f"top-4000 (n/2) is {topk['4000']}× as fast (slower); "
         f"top-7999 (n−1) is {topk['7999']}× as fast (slower). "
         "Top-k outperforms full sort only when k ≪ n.")

    h2(doc, "12.9  Conclusion")
    body(doc,
         "All three sorts produce identical rankings on all input distributions. Merge "
         "Sort requires the fewest comparisons on pre-sorted and reverse-sorted input. "
         "Quick Sort and Heap Sort remain at approximately 1.7–1.8 × n log n comparisons "
         "regardless of input order. Top-k selection is beneficial only for small k.")
    doc.add_paragraph()


def testing_section(doc):
    h1(doc, "13. Testing")

    h2(doc, "13.1  Unit Tests")
    body(doc,
         "Each algorithm module has a corresponding test file under tests/. Tests verify: "
         "correct output on small hand-crafted inputs, edge cases (empty graph, single node, "
         "disconnected components), and known failure modes (DP vs Greedy knapsack instances).")

    h2(doc, "13.2  Integration Tests")
    body(doc,
         "The race engine is tested against three circuits with scripted racer movements "
         "to verify checkpoint enforcement, fuel depletion, event dispatch and leaderboard "
         "correctness.")

    h2(doc, "13.3  Experiment Verification")
    body(doc,
         "All five experiment scripts include assertion-based correctness checks. "
         "Experiment 1: visited-vertex count equals half V (connected component from centre). "
         "Experiment 2: all A* costs equal Dijkstra costs. "
         "Experiment 3: DP matches exhaustive on all small cases. "
         "Experiment 4: extraction order matches tuple sort. "
         "Experiment 5: all three sorts produce identical rankings.")

    h2(doc, "13.4  Visual Smoke Tests")
    body(doc,
         "Screenshots of all five screens are captured automatically by the packaging "
         "pipeline and stored in docs/screenshots/. Manual review confirms correct "
         "rendering on 1280×720 resolution.")
    doc.add_paragraph()


def limitations_section(doc):
    h1(doc, "14. Limitations and Future Work")

    items = [
        ("Heuristic strength",
         "The A* heuristic degrades on circuits where road costs are uncorrelated with "
         "Euclidean distance. A landmark-based heuristic would improve guidance."),
        ("Single-threaded simulation",
         "The fixed-step loop runs on a single thread. For larger circuits or more "
         "AI racers, parallel simulation steps would reduce wall-clock race time."),
        ("Fuel model granularity",
         "Fuel is modelled in integer tenths. A continuous model with floating-point "
         "precision would better reflect real fuel consumption curves."),
        ("Circuit count",
         "Three circuits satisfy the project specification. A procedural circuit "
         "generator (using the Kruskal backbone already implemented) could provide "
         "unlimited variety."),
        ("Multiplayer",
         "Only one human player is supported. Network multiplayer would require "
         "replacing the fixed-step loop with a consensus protocol."),
    ]

    for title, text in items:
        p = doc.add_paragraph(style="List Bullet")
        run_bold = p.add_run(title + ": ")
        run_bold.font.bold = True
        run_bold.font.size = Pt(12)
        run_bold.font.color.rgb = BLACK
        run_text = p.add_run(text)
        run_text.font.size = Pt(12)
        run_text.font.color.rgb = BLACK
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    doc.add_paragraph()


def conclusion_section(doc):
    h1(doc, "15. Conclusion")
    body(doc,
         "Smart Racing Championship successfully integrates all twelve required algorithm "
         "families into a playable, deterministic racing game. BFS and DFS provide graph "
         "reachability and exploration; Dijkstra and A* compute weighted shortest paths "
         "for route planning and AI navigation; DP and Greedy optimise fuel selection; "
         "Backtracking places static track elements; Kruskal MST generates the circuit "
         "backbone; the Heap manages real-time event dispatch; and Merge Sort, Quick Sort "
         "and Heap Sort rank championship standings.")
    body(doc,
         "Five controlled experiments verify the asymptotic complexity claims. BFS and DFS "
         "are confirmed O(V+E). A* returns the same optimal cost as Dijkstra while reducing "
         "vertex expansions by up to 47.8% on well-structured inputs. DP matches exhaustive "
         "search on all verifiable knapsack instances and outperforms Greedy on adversarial "
         "inputs. The event heap scales as O(log n). Merge Sort, Quick Sort and Heap Sort "
         "all achieve O(n log n), with Merge Sort requiring fewer comparisons on presorted "
         "input.")
    body(doc,
         "The project demonstrates that classical algorithms are not academic abstractions "
         "but practical engineering tools whose correctness and performance guarantees "
         "directly affect user experience in a real-time interactive application.")
    doc.add_paragraph()


def references_section(doc):
    h1(doc, "References")
    refs = [
        "[1] T. H. Cormen, C. E. Leiserson, R. L. Rivest, and C. Stein, "
        "Introduction to Algorithms, 4th ed. MIT Press, 2022.",
        "[2] S. Russell and P. Norvig, Artificial Intelligence: A Modern Approach, "
        "4th ed. Pearson, 2020.",
        "[3] R. Sedgewick and K. Wayne, Algorithms, 4th ed. Addison-Wesley, 2011.",
        "[4] Python Software Foundation, Python 3.12 Documentation. "
        "https://docs.python.org/3.12/, 2024.",
        "[5] python-docx Project. https://python-docx.readthedocs.io/, 2024.",
        "[6] Pygame Community, Pygame Documentation. https://www.pygame.org/docs/, 2024.",
    ]
    for ref in refs:
        p = doc.add_paragraph(ref, style="List Number")
        p.runs[0].font.size = Pt(12)
        p.runs[0].font.color.rgb = BLACK
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    doc.add_paragraph()


# ═══════════════════════════════════════════════════════════════════════════
# Document styles
# ═══════════════════════════════════════════════════════════════════════════

def _setup_styles(doc):
    """Configure default paragraph and heading styles."""
    styles = doc.styles

    # Normal paragraph
    normal = styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal.font.color.rgb = BLACK
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = Pt(14)

    # Headings
    for level in (1, 2, 3):
        hstyle = styles[f"Heading {level}"]
        hstyle.font.name = "Times New Roman"
        hstyle.font.bold = True
        hstyle.font.color.rgb = BLACK
        hstyle.font.size = Pt(14) if level == 1 else Pt(13) if level == 2 else Pt(12)
        hstyle.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        hstyle.paragraph_format.space_before = Pt(14)
        hstyle.paragraph_format.space_after = Pt(4)

    # List Bullet
    lb = styles.add_style("List Bullet Override", 1) if "List Bullet Override" not in [s.name for s in styles] else styles["List Bullet"]
    lb.font.name = "Times New Roman"
    lb.font.size = Pt(12)


# ═══════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════

def build():
    doc = Document()

    # Page margins
    for section in doc.sections:
        section.top_margin = Cm(2.54)
        section.bottom_margin = Cm(2.54)
        section.left_margin = Cm(3.17)
        section.right_margin = Cm(3.17)

    _setup_styles(doc)

    title_page(doc)
    abstract_section(doc)
    introduction_section(doc)
    architecture_section(doc)
    data_models_section(doc)
    algorithms_section(doc)
    gameplay_section(doc)
    screens_section(doc)
    circuits_section(doc)
    experiment_1(doc)
    experiment_2(doc)
    experiment_3(doc)
    experiment_4(doc)
    experiment_5(doc)
    testing_section(doc)
    limitations_section(doc)
    conclusion_section(doc)
    references_section(doc)

    doc.save(str(OUT_FILE))
    print(f"Report saved to: {OUT_FILE}")


if __name__ == "__main__":
    build()
