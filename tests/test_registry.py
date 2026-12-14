"""Tests for grouping model registry."""

from django.contrib.auth.models import Group
from django.db.models.signals import post_save

from grouping.registry import GroupingModelRegistry


class _SignalStub:
    def __init__(self):
        self.connected = []
        self.disconnected = []

    def connect(self, receiver, sender, dispatch_uid):
        self.connected.append((receiver, sender, dispatch_uid))

    def disconnect(self, sender, dispatch_uid):
        self.disconnected.append((sender, dispatch_uid))


def test_registry_register_contains_get_rules_and_unregister():
    signal = _SignalStub()
    registry = GroupingModelRegistry(create=False, custom={signal: lambda *_args, **_kwargs: None})

    registry.register(model=Group, include_rules=["r1"])

    assert registry.contains(Group) is True
    assert registry.get_models() == [Group]
    assert registry.get_model_rules(Group) == ["r1"]
    assert len(signal.connected) == 1

    registry.unregister(Group)
    assert registry.contains(Group) is False
    assert len(signal.disconnected) == 1


def test_registry_register_as_decorator():
    signal = _SignalStub()
    registry = GroupingModelRegistry(create=False, custom={signal: lambda *_args, **_kwargs: None})

    decorator = registry.register(include_rules=["rule_x"])
    decorator(Group)

    assert registry.contains(Group) is True
    assert registry.get_model_rules(Group) == ["rule_x"]


def test_registry_raises_for_non_model():
    registry = GroupingModelRegistry(create=False)

    try:
        registry.register(model=int)
    except TypeError as exc:
        assert "valid model" in str(exc)
    else:
        raise AssertionError("TypeError was not raised for non-model registration.")


def test_registry_unregister_unknown_model_is_noop():
    registry = GroupingModelRegistry(create=False)
    registry.unregister(Group)
    assert registry.get_models() == []


def test_registry_default_post_save_signal_connected():
    registry = GroupingModelRegistry(create=True)
    original_connect = post_save.connect
    calls = []

    def fake_connect(receiver, sender, dispatch_uid):
        calls.append((receiver, sender, dispatch_uid))

    post_save.connect = fake_connect
    try:
        registry.register(model=Group, include_rules=["x"])
    finally:
        post_save.connect = original_connect

    assert len(calls) == 1
    receiver, sender, dispatch_uid = calls[0]
    assert sender is Group
    assert callable(receiver)
    assert isinstance(dispatch_uid, tuple)


def test_registry_default_post_save_signal_disconnected():
    registry = GroupingModelRegistry(create=True)
    original_disconnect = post_save.disconnect
    calls = []

    def fake_disconnect(sender, dispatch_uid):
        calls.append((sender, dispatch_uid))

    post_save.disconnect = fake_disconnect
    try:
        registry.register(model=Group, include_rules=["x"])
        registry.unregister(Group)
    finally:
        post_save.disconnect = original_disconnect

    assert len(calls) == 1
    sender, dispatch_uid = calls[0]
    assert sender is Group
    assert isinstance(dispatch_uid, tuple)
