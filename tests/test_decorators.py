"""Tests for grouping decorators."""

from django.db import connections

from grouping.decorators import on_transaction_commit


def test_executes_immediately_outside_atomic(monkeypatch):
    calls = []

    @on_transaction_commit
    def callback(value):
        calls.append(value)

    monkeypatch.setattr(connections["default"], "in_atomic_block", False)

    callback("now")

    assert calls == ["now"]


def test_defers_execution_inside_atomic_until_on_commit(monkeypatch):
    calls = []
    queued = []

    @on_transaction_commit
    def callback(value):
        calls.append(value)

    monkeypatch.setattr(connections["default"], "in_atomic_block", True)

    def fake_on_commit(fn):
        queued.append(fn)

    monkeypatch.setattr("grouping.decorators.transaction.on_commit", fake_on_commit)

    callback("deferred")

    assert calls == []
    assert len(queued) == 1

    queued[0]()
    assert calls == ["deferred"]


def test_returns_none_in_atomic_and_non_atomic(monkeypatch):
    @on_transaction_commit
    def callback():
        return "value"

    monkeypatch.setattr(connections["default"], "in_atomic_block", False)
    assert callback() is None

    monkeypatch.setattr(connections["default"], "in_atomic_block", True)
    monkeypatch.setattr("grouping.decorators.transaction.on_commit", lambda fn: None)
    assert callback() is None
