"""Standard-library HTTP server: serves `web/` and the JSON API.

Routes
  GET  /api/tracks
  GET  /api/generate?seed=N
  GET  /api/routes?track=&preset=&algorithm=&blocked=1,2
  POST /api/race                    {"track", "preset", "algorithm", "blocked", "events"}
  GET  /api/race/<id>?advance=0.1   advance the fixed-step simulation (seconds)
  POST /api/race/<id>/control       {"action": "nitro"|"sprint"|"refuel"|"throttle", "value"}
  GET  /api/lab?algorithm=&track=&source=&target=&preset=
  GET  /api/championship?sort=merge|quick|heap&k=3&refresh=0
"""

from __future__ import annotations

import json
import mimetypes
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from smart_racing.paths import data_root, resource_root
from smart_racing.web.api import APIError, GameAPI

WEB_ROOT = resource_root() / "web"


def _qs(query: str) -> dict[str, str]:
    return {k: v[-1] for k, v in parse_qs(query).items()}


def _blocked(value: str | None) -> list[int]:
    return [int(x) for x in (value or "").split(",") if x.strip().lstrip("-").isdigit()]


class Handler(BaseHTTPRequestHandler):
    api: GameAPI  # set by make_server
    server_version = "SmartRacing/1.0"

    def log_message(self, format, *args):  # quieter console
        if "/api/race/" in (args[0] if args else ""):
            return
        super().log_message(format, *args)

    # -- responses --------------------------------------------------------
    def _json(self, payload, status=HTTPStatus.OK):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _error(self, message, status=HTTPStatus.BAD_REQUEST):
        self._json({"error": message}, status)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError as exc:
            raise APIError(f"invalid JSON body: {exc}") from exc

    def _static(self, path: str):
        relative = path.lstrip("/") or "index.html"
        target = (WEB_ROOT / relative).resolve()
        if WEB_ROOT.resolve() not in target.parents and target != WEB_ROOT.resolve():
            return self._error("not found", HTTPStatus.NOT_FOUND)
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            return self._error("not found", HTTPStatus.NOT_FOUND)
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    # -- routing ------------------------------------------------------------
    def _dispatch(self, method: str):
        url = urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        q = _qs(url.query)
        if not parts or parts[0] != "api":
            if method != "GET":
                return self._error("not found", HTTPStatus.NOT_FOUND)
            return self._static(url.path)
        try:
            api = self.api
            route = parts[1] if len(parts) > 1 else ""
            if method == "GET" and route == "tracks":
                return self._json(api.list_tracks())
            if method == "GET" and route == "generate":
                return self._json(api.generate(int(q.get("seed", "1"))))
            if method == "GET" and route == "routes":
                return self._json(api.routes(q.get("track"), q.get("preset"), q.get("algorithm"), _blocked(q.get("blocked"))))
            if method == "GET" and route == "free-route":
                return self._json(api.free_route(q.get("track"), q.get("source"), q.get("destination"),
                                                  q.get("preset"), q.get("algorithm"), _blocked(q.get("blocked"))))
            if route == "race":
                if method == "POST" and len(parts) == 2:
                    body = self._body()
                    return self._json(api.start_race(body.get("track"), body.get("preset"), body.get("algorithm"),
                                                     body.get("blocked") or [], body.get("events", True),
                                                     player_path=body.get("player_path"), source=body.get("source"),
                                                     destination=body.get("destination"),
                                                     checkpoint_aware=body.get("checkpoint_aware", True),
                                                     laps=body.get("laps"), race_mode=body.get("race_mode", "quick")))
                if method == "GET" and len(parts) == 3:
                    return self._json(api.race_state(parts[2], float(q.get("advance", "0"))))
                if method == "POST" and len(parts) == 4 and parts[3] == "control":
                    body = self._body()
                    return self._json(api.race_control(parts[2], body.get("action", ""), body.get("value")))
            if method == "GET" and route == "lab":
                return self._json(api.lab_trace(q.get("algorithm"), q.get("track"), q.get("source"), q.get("target"), q.get("preset")))
            if method == "POST" and route == "championship":
                body = self._body()
                if body.get("action", "start") not in {"start", "reset"}:
                    raise APIError("championship action must be start or reset")
                return self._json(api.start_championship(reset=body.get("action") == "reset"))
            if method == "GET" and route == "championship":
                return self._json(api.championship(q.get("sort", "merge"), int(q.get("k", "3")), q.get("refresh") == "1"))
            return self._error("unknown endpoint", HTTPStatus.NOT_FOUND)
        except (APIError, ValueError) as exc:
            return self._error(str(exc))
        except Exception as exc:  # pragma: no cover - surfaced to the client and console
            traceback.print_exc()
            return self._error(f"server error: {exc}", HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")


def make_server(host: str = "127.0.0.1", port: int = 8000, api: GameAPI | None = None) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"api": api if api is not None else GameAPI(state_path=data_root() / "web_championship.json")})
    return ThreadingHTTPServer((host, port), handler)
