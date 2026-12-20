"""A stand-in for LinkedTrust's claims API, for the tests. It takes the place of the
opener dashboard/linkedtrust.py sends through, so nothing reaches a network."""

import io
import json
import urllib.error

BASE = "https://lt.example"
CLIENT_ID = "volkit-client"
CLIENT_SECRET = "s3cret-value"


class Answer:
    def __init__(self, status, body):
        self.status = status
        self._raw = body if isinstance(body, bytes) else json.dumps(body).encode()

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeLinkedTrust:
    """Answers create, read and delete. Each answer can be changed by a test."""

    def __init__(self):
        self.seen = []                # (method, url, headers, body) of every request
        self.create = Answer(201, {"claim": {"id": 4242}})
        self.read = Answer(200, {"id": 4242, "proof": {"jws": "x"}})
        self.delete = Answer(200, {})
        self.fail = None              # an exception to raise instead of any answer

    def open(self, req, timeout=None):
        headers = {k.lower(): v for k, v in req.header_items()}
        body = json.loads(req.data) if req.data else None
        self.seen.append((req.get_method(), req.full_url, headers, body))
        if self.fail:
            raise self.fail
        answer = {"POST": self.create, "GET": self.read, "DELETE": self.delete}[req.get_method()]
        if answer.status >= 400:
            raise urllib.error.HTTPError(req.full_url, answer.status, "x", {}, io.BytesIO(answer.read()))
        return answer

    def methods(self):
        return [m for m, *_ in self.seen]
