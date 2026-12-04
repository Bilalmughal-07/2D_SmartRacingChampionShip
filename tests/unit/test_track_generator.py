from smart_racing.services.race_engine import RaceEngine
from smart_racing.services.track_generator import CHECKPOINTS, generate_track, rejected_example
from smart_racing.services.track_validator import TrackValidator


def test_generated_circuits_validate_and_playtest_for_many_seeds():
    for seed in range(1, 9):
        report = generate_track(seed)
        assert report.valid, (seed, report.attempts[-1])
        track = report.track
        assert TrackValidator().validate(track).valid
        assert len(track.checkpoint_ids) == CHECKPOINTS
        assert sum(e.is_shortcut for e in track.edges) >= 2
        assert sum(e.obstacle_penalty > 0 for e in track.edges) == 3
        results = RaceEngine(track, events_enabled=False).run()
        assert all(not r.dnf for r in results), seed


def test_generator_uses_kruskal_backbone_plus_extra_roads():
    report = generate_track(3)
    track = report.track
    backbone_vertices = {v for a, b, _w in report.mst_edges for v in (a, b)}
    # MST over the candidate graph is a spanning tree: |V'| - 1 edges.
    assert len(report.mst_edges) == len(backbone_vertices) - 1
    candidate_pairs = {frozenset(e[:2]) for e in report.candidate_edges}
    assert all(frozenset(e[:2]) in candidate_pairs for e in report.mst_edges)
    # Extra roads (ring, shortcuts, pit lanes, alternatives) make cycles.
    assert len(track.edges) > len(report.mst_edges)
    assert report.service_placement["valid"] and report.obstacle_placement["valid"]
    assert report.service_placement["explored"] > 0


def test_generation_is_deterministic_per_seed():
    a, b = generate_track(5).track, generate_track(5).track
    assert [(v.x, v.y, v.type) for v in a.vertices] == [(v.x, v.y, v.type) for v in b.vertices]
    assert [(e.from_id, e.to_id, e.distance) for e in a.edges] == [(e.from_id, e.to_id, e.distance) for e in b.edges]


def test_validator_rejects_broken_candidate_with_reason():
    track = generate_track(1).track
    example = rejected_example(track)
    assert not example["valid"]
    assert "fewer than 2 shortcuts" in example["errors"]
