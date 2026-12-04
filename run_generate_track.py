"""Generate a circuit with the MST + backtracking pipeline and report each step.

Usage:  python run_generate_track.py --seed 7 [--out output/generated_7.json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from smart_racing.services.track_generator import generate_track, rejected_example  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Smart Racing circuit generator")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", default=None, help="write the generated track JSON here")
    args = parser.parse_args()

    report = generate_track(args.seed)
    summary = {
        "seed": args.seed,
        "valid": report.valid,
        "attempts": report.attempts,
        "candidate_roads": len(report.candidate_edges),
        "mst_backbone_roads": len(report.mst_edges),
        "service_placement": report.service_placement,
        "obstacle_placement": report.obstacle_placement,
    }
    if report.track:
        track = report.track
        summary.update(
            vertices=len(track.vertices),
            roads=len(track.edges),
            shortcuts=sum(e.is_shortcut for e in track.edges),
            rejected_example=rejected_example(track),
        )
        if args.out:
            out = Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            track.to_json(out)
            summary["written_to"] = str(out)
    print(json.dumps(summary, indent=2, default=str))
    if not report.valid:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
