from __future__ import annotations

import arcade

from smart_racing.arcade_ui.app import (
    AMBER,
    CORAL,
    CYAN,
    EMERALD,
    MUTED,
    NAVY,
    PURPLE,
    WHITE,
    ArcadeView,
    _text,
)
from smart_racing.arcade_ui.theme import BORDER, RAISED, draw_backdrop, draw_header_bar
from smart_racing.model.race import ChampionshipEntry
from smart_racing.services.scoring import rank_entries, top_k_entries


class ChampionshipDashboardView(ArcadeView):
    """Review screen for real race results, sorting methods and top-k standings."""

    def __init__(self, window, session):
        self.sort_method = "merge"
        self.top_k = 3
        self.entries: list[ChampionshipEntry] = []
        self.status = "Championship not started. Start a season to create persistent standings."
        self.confirm_reset = False
        self.laps = int(getattr(session, "championship_laps", 2))
        super().__init__(window, session)
        self.load_entries()

    def load_entries(self) -> None:
        if self.session.championship_entries:
            self.entries = [ChampionshipEntry(**value) for value in self.session.championship_entries.values()]
            self.status = f"Loaded {len(self.entries)} persistent standings entries."
        else:
            self.entries = [
                ChampionshipEntry(index, name)
                for index, name in enumerate(("Player", "Navigator", "Shortcut", "Distance"), 1)
            ]

    def run_preview(self) -> None:
        """Compatibility action retained for old callers; it now starts a real season."""
        self.start_championship()

    def rebuild_ui(self) -> None:
        self.clear_ui()
        _, height = self.window.width, self.window.height
        nav_y = height - 56
        self.add_button("BACK", 18, nav_y, 92, 38, self.go_menu, NAVY, WHITE, CYAN)
        self.add_button("MERGE SORT", 122, nav_y, 138, 38, lambda: self.set_sort("merge"), CYAN if self.sort_method == "merge" else NAVY, NAVY if self.sort_method == "merge" else WHITE, CYAN)
        self.add_button("QUICK SORT", 270, nav_y, 132, 38, lambda: self.set_sort("quick"), CYAN if self.sort_method == "quick" else NAVY, NAVY if self.sort_method == "quick" else WHITE, CYAN)
        self.add_button("HEAP SORT", 412, nav_y, 132, 38, lambda: self.set_sort("heap"), CYAN if self.sort_method == "heap" else NAVY, NAVY if self.sort_method == "heap" else WHITE, CYAN)
        self.add_button("TOP 3", 554, nav_y, 98, 38, lambda: self.set_top_k(3), PURPLE if self.top_k == 3 else NAVY, WHITE, PURPLE)
        self.add_button("TOP 4", 662, nav_y, 98, 38, lambda: self.set_top_k(4), PURPLE if self.top_k == 4 else NAVY, WHITE, PURPLE)
        start_label = "START SEASON" if not self.session.championship_in_progress else "CONTINUE SEASON"
        self.add_button(start_label, 24, 42, 220, 38, self.start_championship if not self.session.championship_in_progress else self.next_race, EMERALD, NAVY, EMERALD)
        self.add_button("NEXT ROUND", 256, 42, 140, 38, self.next_race, CYAN, NAVY, CYAN)
        self.add_button("RESET", 406, 42, 100, 38, self.request_reset, (84, 27, 39) if self.confirm_reset else NAVY, WHITE, CORAL)
        self.add_button(f"LAPS  {self.laps}", 518, 42, 112, 38, self.cycle_laps, NAVY, WHITE, CYAN)

    def go_menu(self) -> None:
        from smart_racing.arcade_ui.app import MainMenuView

        self.app.show_view(MainMenuView(self.app, self.session))

    def set_sort(self, method: str) -> None:
        self.sort_method = method
        self.status = f"Ranking recomputed with {method.title()} Sort using the common comparator."
        self.rebuild_ui()

    def set_top_k(self, count: int) -> None:
        self.top_k = count
        self.status = f"Top-{count} view selected using the same ranking comparator."
        self.rebuild_ui()

    def cycle_laps(self) -> None:
        if self.session.championship_in_progress and self.session.championship_status not in {"NOT_STARTED", "COMPLETED"}:
            self.status = "Lap count is locked while a championship is in progress. Start a new season to change it."
            self.rebuild_ui()
            return
        choices = (1, 2, 3, 5)
        self.laps = choices[(choices.index(self.laps) + 1) % len(choices)]
        self.session.championship_laps = self.laps
        self.session.save_state()
        self.status = f"Championship length set to {self.laps} lap(s) per circuit."
        self.rebuild_ui()

    def start_championship(self) -> None:
        self.session.start_new_championship(self.laps)
        self.entries = [ChampionshipEntry(**value) for value in self.session.championship_entries.values()]
        self.status = "New championship created. Round 1 is ready to launch."
        self.confirm_reset = False
        self.rebuild_ui()

    def request_reset(self) -> None:
        if not self.confirm_reset:
            self.confirm_reset = True
            self.status = "Reset will erase current points and race history. Press RESET again to confirm."
            self.rebuild_ui()
            return
        self.start_championship()

    def next_race(self) -> None:
        if not self.session.championship_in_progress:
            self.start_championship()
        if self.session.mode != "championship" or self.session.championship_status == "COMPLETED":
            self.status = "No championship race is waiting; start or continue a championship from the main menu."
            return
        if self.session.championship_index >= len(self.session.tracks):
            self.status = "Championship complete: final champion is shown below."
            return
        self.session.prepare_championship_race()
        from smart_racing.arcade_ui.app import TrackExplorerView

        self.app.show_view(TrackExplorerView(self.app, self.session))

    def on_resize(self, width: int, height: int):
        super().on_resize(width, height)
        self.rebuild_ui()

    def on_key_press(self, symbol: int, modifiers: int):
        if symbol == arcade.key.ESCAPE:
            self.go_menu()

    def on_draw(self):
        self.clear()
        width, height = self.window.width, self.window.height
        draw_backdrop(width, height)
        draw_header_bar(width, height)
        # Shrink the title so it never runs into the toolbar (which ends ~770 px).
        title_size = max(12, min(24, int((width - 20 - 785) / 18)))
        _text("CHAMPIONSHIP DASHBOARD", width - 20, height - 30, title_size, WHITE, anchor_x="right", anchor_y="center", bold=True)
        _text("PLAN  →  RACE  →  REVIEW", width - 20, height - 57, 11, CYAN, anchor_x="right", anchor_y="center")
        self.draw_content()
        self.ui.draw()
        self.draw_focus()
        self.capture_smoke()

    def draw_content(self):
        width, height = self.window.width, self.window.height
        ranked = rank_entries(self.entries, self.sort_method)
        leaders = top_k_entries(self.entries, self.top_k)
        left, bottom = 26, 90
        self.draw_panel(left, bottom, width * 0.38, height - 210, 246, AMBER)
        self.draw_panel(width * 0.41, bottom, width * 0.56, height - 210, 246, CYAN)
        _text("PODIUM", left + 22, height - 148, 18, WHITE, bold=True)
        if ranked:
            # Classic podium layout: 2nd | 1st | 3rd (| 4th), centred in the
            # panel, with first place tallest. Medal colours are gold, silver
            # and bronze; the optional fourth slot uses the violet accent.
            panel_width = width * 0.38
            shown = ranked[: self.top_k]
            order = [1, 0, 2, 3][: len(shown)]
            slot_w = min(110, (panel_width - 60) / max(1, len(order)))
            start_x = left + panel_width / 2 - slot_w * len(order) / 2
            base_y = bottom + 96
            max_h = max(120, height - 300 - base_y)
            heights = [1.0, 0.78, 0.62, 0.48]
            medals = [AMBER, (203, 213, 225), (217, 140, 82), PURPLE]
            for slot, rank in enumerate(order):
                entry = shown[rank]
                x = start_x + slot * slot_w + slot_w / 2
                bar_h = max_h * heights[rank]
                color = medals[rank]
                arcade.draw_lbwh_rectangle_filled(x - slot_w / 2 + 6, base_y, slot_w - 12, bar_h, (*color, 46))
                arcade.draw_lbwh_rectangle_filled(x - slot_w / 2 + 6, base_y + bar_h - 4, slot_w - 12, 4, color)
                arcade.draw_lbwh_rectangle_outline(x - slot_w / 2 + 6, base_y, slot_w - 12, bar_h, (*color, 120), 1)
                top = base_y + bar_h
                arcade.draw_circle_filled(x, top + 30, 22, color)
                arcade.draw_circle_outline(x, top + 30, 26, (*color, 90), 2)
                _text(str(rank + 1), x, top + 23, 17, NAVY, anchor_x="center", bold=True)
                _text(entry.name, x, base_y + bar_h - 30, 12, WHITE, anchor_x="center", bold=True)
                _text(f"{entry.total_points} pts", x, base_y + bar_h - 48, 10, color, anchor_x="center")
            arcade.draw_lbwh_rectangle_filled(left + 20, base_y - 3, panel_width - 40, 3, BORDER)
        _text("RANKING METHOD", left + 22, bottom + 60, 11, MUTED)
        _text(f"{self.sort_method.title()} Sort  |  comparator: points, wins, positions, lap, racer ID", left + 22, bottom + 40, 10, CYAN)
        _text("LEADERBOARD", width * 0.41 + 22, height - 148, 18, WHITE, bold=True)
        headers = "POS   RACER             POINTS   WINS   SUM POS   BEST LAP"
        _text(headers, width * 0.41 + 22, height - 184, 10, MUTED)
        for index, entry in enumerate(ranked):
            y = height - 218 - index * 40
            highlight = entry.name == "Player"
            if highlight:
                arcade.draw_lbwh_rectangle_filled(width * 0.41 + 10, y - 9, width * 0.56 - 20, 32, (*CYAN, 34))
                arcade.draw_lbwh_rectangle_filled(width * 0.41 + 10, y - 9, 3, 32, CYAN)
            elif index % 2 == 0:
                arcade.draw_lbwh_rectangle_filled(width * 0.41 + 10, y - 9, width * 0.56 - 20, 32, (*RAISED, 55))
            best = f"{entry.best_fastest_lap:.1f}s" if entry.best_fastest_lap is not None else "-"
            _text(f"{index + 1:02d}    {entry.name:<16} {entry.total_points:>4}     {entry.wins:>2}       {entry.sum_of_finish_positions:>2}       {best}", width * 0.41 + 22, y, 12, CYAN if highlight else WHITE, bold=highlight)
        _text(f"TOP-{self.top_k}", width * 0.41 + 22, bottom + 90, 12, PURPLE, bold=True)
        _text("  ".join(f"{index + 1}. {entry.name}" for index, entry in enumerate(leaders)), width * 0.41 + 22, bottom + 68, 12, WHITE)
        upcoming = ("Start a season" if self.session.championship_status == "NOT_STARTED" else
                    self.session.tracks[self.session.championship_index].name
                    if self.session.championship_index < len(self.session.tracks) else "Championship complete")
        _text(f"NEXT  {upcoming}", width * 0.41 + 22, bottom + 36, 11, EMERALD if upcoming != "Championship complete" else AMBER)
        _text(self.status, left + 22, 10, 10, MUTED, width=width - 52)
