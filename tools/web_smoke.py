"""Browser regression for explicit route choice, launch gating and race completion.

Run with Playwright installed; --browser-executable can reuse installed Chromium.
All server/session state is isolated in a temporary directory.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from smart_racing.web.api import GameAPI  # noqa: E402
from smart_racing.web.server import make_server  # noqa: E402


def main():
    from playwright.sync_api import expect, sync_playwright

    parser = argparse.ArgumentParser()
    parser.add_argument("--browser-executable")
    parser.add_argument("--output", default="docs/screenshots/web_regression")
    args = parser.parse_args()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        api = GameAPI(state_path=Path(temporary) / "season.json")
        server = make_server("127.0.0.1", 0, api)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    executable_path=args.browser_executable, headless=True,
                    args=["--no-sandbox", "--mute-audio"],
                )
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(base + "/#/explorer")
                expect(page.locator("#start")).to_be_disabled()
                expect(page.locator('[data-select-route][aria-pressed="true"]')).to_have_count(0)
                page.select_option("#circuit", "circuit_03")
                page.select_option("#algorithm", "bfs")
                expect(page.locator('[data-select-route="A"]')).to_be_disabled()
                expect(page.locator("#start")).to_be_disabled()
                page.screenshot(path=str(output / "infeasible-plan.png"))
                rejected = page.request.post(base + "/api/race", data={"track": "circuit_03", "algorithm": "bfs"})
                assert rejected.status == 400 and "Fuel" in rejected.json()["error"]

                page.select_option("#algorithm", "dijkstra")
                page.locator('[data-rb="safety"]').click()
                page.locator('[data-select-route="B"]').click()
                expect(page.locator("#start")).to_be_enabled()
                expect(page.locator("#plan-status")).to_have_text("Route B selected for race")
                page.screenshot(path=str(output / "route-b-selected.png"))
                with page.expect_response(lambda r: r.url == base + "/api/race" and r.request.method == "POST") as response:
                    page.locator("#start").click()
                state = response.value.json()
                sent = response.value.request.post_data_json
                assert sent["preset"] == state["preset"] == "safety"
                assert sent["player_path"] == state["player_route"]
                expect(page.locator("#go")).to_be_visible()
                page.locator("#go").click()
                expect(page.locator("#start-overlay")).to_have_class("overlay hidden", timeout=10000)
                for _ in range(350):
                    state = page.request.get(base + f"/api/race/{state['race_id']}?advance=2").json()
                    if state["finished"]:
                        break
                assert state["finished"] and all(r["finished"] or r["dnf"] for r in state["racers"])
                expect(page.locator("#results")).to_be_visible(timeout=10000)
                page.screenshot(path=str(output / "race-complete.png"))
                page.locator("#again").click()
                expect(page.locator("#start")).to_be_disabled()

                page.locator('[data-mode="free"]').click()
                track = next(t for t in page.request.get(base + "/api/tracks").json()["tracks"] if t["id"] == "circuit_03")
                for vertex_id, button in [(16, "left"), (5, "right")]:
                    vertex = next(v for v in track["vertices"] if v["id"] == vertex_id)
                    point = page.locator(".graph-svg").evaluate("""(svg, v) => {
                        const p = svg.createSVGPoint(); p.x = v.x; p.y = v.y;
                        const s = p.matrixTransform(svg.getScreenCTM()); return {x:s.x,y:s.y};
                    }""", vertex)
                    with page.expect_response(lambda r: "/api/free-route?" in r.url):
                        page.mouse.click(point["x"], point["y"], button=button)
                    expect(page.locator('[data-select-route="A"]')).to_be_enabled()
                page.locator('[data-select-route="A"]').click()
                with page.expect_response(lambda r: r.url == base + "/api/race" and r.request.method == "POST") as response:
                    page.locator("#start").click()
                state = response.value.json()
                assert state["laps"] == 1 and state["player_route"][0] == 16 and state["player_route"][-1] == 5
                page.locator("#go").click()
                expect(page.locator("#start-overlay")).to_have_class("overlay hidden", timeout=10000)
                page.on("dialog", lambda dialog: dialog.accept())
                page.locator("#end-race").click()
                expect(page.locator("#results")).to_be_visible()
                assert not errors, errors
                for size in [(1280, 720), (1100, 640)]:
                    page.set_viewport_size({"width": size[0], "height": size[1]})
                    page.goto(base + "/#/dashboard")
                    expect(page.locator("#season-next")).to_be_visible()
                    page.screenshot(path=str(output / f"dashboard-{size[0]}.png"))
                browser.close()
                print(json.dumps({"passed": True, "checks": ["explicit A/B selection", "infeasible UI/API gate", "exact selected path", "race completion", "replay reset", "free endpoints", "manual end", "responsive dashboard"], "page_errors": errors}))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
