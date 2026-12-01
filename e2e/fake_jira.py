"""Tiny fake Jira Cloud API for e2e tests (standard library only).

Serves GET /rest/api/3/search/jql and GET /rest/api/3/issue/{key} for two
fixed stories, so the import flow runs without a real Jira site.
Usage: python fake_jira.py <port>
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse


def _adf(story: str, criteria):
    return {
        "type": "doc",
        "version": 1,
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": story}]},
            {"type": "heading", "attrs": {"level": 3},
             "content": [{"type": "text", "text": "Acceptance Criteria"}]},
            {"type": "bulletList", "content": [
                {"type": "listItem", "content": [
                    {"type": "paragraph", "content": [{"type": "text", "text": c}]}]}
                for c in criteria
            ]},
        ],
    }


ISSUES = {
    "SHOP-101": {
        "key": "SHOP-101",
        "fields": {
            "summary": "Save a card at checkout",
            "description": _adf(
                "As a shopper, I want to save my card so that I pay faster next time.",
                ["Given a shopper paying by card, when they tick Save card, then the card is stored.",
                 "A saved card can be removed from the account page."],
            ),
            "status": {"name": "To Do"},
            "issuetype": {"name": "Story"},
            "project": {"key": "SHOP"},
        },
    },
    "SHOP-102": {
        "key": "SHOP-102",
        "fields": {
            "summary": "Order history",
            "description": _adf("As a shopper, I want to see my past orders.",
                                ["The account page lists the last 10 orders."]),
            "status": {"name": "In Progress"},
            "issuetype": {"name": "Story"},
            "project": {"key": "SHOP"},
        },
    },
}


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/":
            return self._send(200, {"fake": "jira"})
        if not self.headers.get("Authorization"):
            return self._send(401, {"errorMessages": ["Unauthorized"]})
        if path == "/rest/api/3/search/jql":
            return self._send(200, {"issues": list(ISSUES.values())})
        if path.startswith("/rest/api/3/issue/"):
            key = path.rsplit("/", 1)[-1]
            if key in ISSUES:
                return self._send(200, ISSUES[key])
            return self._send(404, {"errorMessages": ["Issue does not exist"]})
        return self._send(404, {"errorMessages": ["Not found"]})

    def log_message(self, *args) -> None:  # keep test output quiet
        pass


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
