"""Fakes so tests never call Arbeitnow or Google."""

from __future__ import annotations

import requests


class FakeResponse:
    def __init__(self, status_code: int = 200, body=None, bad_json: bool = False):
        self.status_code = status_code
        self._body = body
        self._bad_json = bad_json

    def json(self):
        if self._bad_json:
            raise ValueError("not json")
        return self._body


class FakeSession:
    """Returns the queued responses in order. An Exception in the queue is raised instead."""

    def __init__(self, *responses):
        self.queue = list(responses)
        self.calls: list[dict] = []

    def get(self, url, params=None, timeout=None):
        self.calls.append({"url": url, "params": params, "timeout": timeout})
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeHTTPError(Exception):
    """Looks like gspread.exceptions.APIError: has .response.status_code."""

    def __init__(self, status_code: int):
        super().__init__(f"HTTP {status_code}")
        self.response = FakeResponse(status_code)


class FakeWorksheet:
    """Minimal gspread Worksheet. `fail` is a list of exceptions raised by the next append_row calls."""

    title = "jobs"

    def __init__(self, rows=None, fail=None):
        self.rows: list[list] = rows if rows is not None else []
        self.fail = list(fail or [])
        self.append_calls = 0

    def row_values(self, n):
        return self.rows[n - 1] if len(self.rows) >= n else []

    def col_values(self, n):
        return [r[n - 1] for r in self.rows if len(r) >= n]

    def get_all_values(self):
        return self.rows

    def append_row(self, values, value_input_option=None):
        self.append_calls += 1
        if self.fail:
            raise self.fail.pop(0)
        self.rows.append(values)
        n = len(self.rows)
        return {"updates": {"updatedRange": f"jobs!A{n}:R{n}"}}


NO_SLEEP = lambda _s: None  # noqa: E731
CONNECTION_ERROR = requests.ConnectionError("connection refused")


class FakeProvider:
    """LLM provider that returns queued answer texts (or raises queued exceptions)."""

    name = "fake"
    model = "fake-model"

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls: list[list[dict]] = []

    def complete(self, messages, job_id):
        from src.llm_transform import LLMReply

        self.calls.append(messages)
        item = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(item, Exception):
            raise item
        return LLMReply(item, self.model, {"input_tokens": 10, "output_tokens": 5})


class FakePost:
    """requests.Session stand-in for POST calls (Cohere)."""

    def __init__(self, *responses):
        self.queue = list(responses)
        self.calls: list[dict] = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append({"url": url, "json": json, "headers": headers})
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
