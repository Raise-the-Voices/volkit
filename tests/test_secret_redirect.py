"""A secret goes to the address it was set for, and to no other one an answer points at."""

import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from dashboard import members, people
from dashboard.net import _SamePlaceRedirect


class Stop:
    """A small server that writes down the headers it was sent, and may point elsewhere."""

    def __init__(self):
        self.seen, self.move_to = [], {}
        stop = self

        class Handler(BaseHTTPRequestHandler):
            def answer(self):
                stop.seen.append(dict(self.headers))
                target = stop.move_to.get(self.path)
                self.send_response(302 if target else 200)
                if target:
                    self.send_header("Location", target)
                self.end_headers()
                if not target:
                    self.wfile.write(json.dumps({"ok": True}).encode())

            do_GET = do_POST = answer

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def stops(settings):
    board, elsewhere = Stop(), Stop()
    settings.VOLKIT_TASK_BOARD_URL = board.url
    settings.VOLKIT_TASK_BOARD_AUTH = "Bearer the-admin"
    settings.VOLKIT_TASK_BOARD_TOKEN = "the-secret"
    yield board, elsewhere
    board.close()
    elsewhere.close()


def test_the_boards_admin_header_is_not_sent_on(stops):
    board, elsewhere = stops
    board.move_to["/x"] = elsewhere.url + "/x"
    with pytest.raises(RuntimeError, match="302"):
        people._taiga("GET", "/x")
    assert board.seen[0]["Authorization"] == "Bearer the-admin" and elsewhere.seen == []


def test_the_team_secret_is_not_sent_on(stops):
    board, elsewhere = stops
    board.move_to[members.MEMBERS_PATH] = elsewhere.url + "/x"
    with pytest.raises(urllib.error.HTTPError):
        members._post({"email": "m@example.org"})
    assert board.seen[0]["X-Volkit-Token"] == "the-secret" and elsewhere.seen == []


def test_a_move_on_the_same_address_is_followed(stops):
    board, _ = stops
    board.move_to["/x"] = "/y"
    assert people._taiga("GET", "/x") == {"ok": True}


@pytest.mark.parametrize("here, there, followed", [
    ("http://board.example/x", "https://board.example/x", True),
    ("https://board.example/x", "https://board.example:443/y", True),
    ("https://board.example/x", "http://board.example/x", False),
    ("https://board.example/x", "https://board.example:8443/x", False),
    ("https://board.example/x", "https://board.example.evil.example/x", False),
    ("https://board.example/x", "https://board.example@evil.example/x", False),
])
def test_where_a_secret_may_follow(here, there, followed):
    moved = _SamePlaceRedirect().redirect_request(
        urllib.request.Request(here), None, 302, "Found", {}, there)
    assert (moved is not None) is followed
