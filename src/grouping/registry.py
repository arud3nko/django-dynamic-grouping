from collections.abc import Callable

from django.db.models import Model
from django.db.models.base import ModelBase
from django.db.models.signals import (
    ModelSignal,
    post_save,
)

DispatchUID = tuple[int, int, int]


class GroupingModelRegistry:
    """
    A registry that keeps track of the models that use `grouping` to group models dynamically.
    """

    def __init__(
        self,
        create: bool = True,
        custom: dict[ModelSignal, Callable] | None = None,
    ):
        self._registry = {}
        self._signals = {}

        if create:
            self._signals[post_save] = None
        # `check_model_grouping_features` supports post_save signature only.
        # Use `custom` mapping for additional signals if needed.

        if custom is not None:
            self._signals.update(custom)

    def register(
        self,
        model: ModelBase = None,
        include_rules: list[str] | None = None,
    ):
        """
        Register a model with grouping. Grouping will then track model's new instances and check grouping features.

        :param model: The model to register.
        :param include_rules: The rule names to include.
        """

        if include_rules is None:
            include_rules = []

        def registrar(cls):
            """Register models for a given class."""

            if not issubclass(cls, Model):
                raise TypeError("Supplied model is not a valid model.")

            self._registry[cls] = {
                "include_rules": include_rules,
            }
            self._connect_signals(cls)

            return cls

        if model is None:
            return lambda cls: registrar(cls)
        else:
            return registrar(model)

    def contains(self, model: ModelBase) -> bool:
        """
        Check if a model is registered with grouping.

        :param model: The model to check.
        :return: Whether the model has been registered.
        :rtype: bool
        """
        return model in self._registry

    def unregister(self, model: ModelBase) -> None:
        """
        Unregister a model with grouping. This will not affect the database.

        :param model: The model to unregister.
        """
        try:
            del self._registry[model]
        except KeyError:
            pass
        else:
            self._disconnect_signals(model)

    def get_models(self) -> list[ModelBase]:
        return list(self._registry.keys())

    def get_model_rules(self, model: ModelBase) -> list[str]:
        return list(self._registry[model]["include_rules"])

    def _connect_signals(self, model):
        """
        Connect signals for the model.
        """

        for signal, receiver in self._signals.items():
            actual_receiver = receiver
            if signal is post_save and actual_receiver is None:
                from grouping.receivers import check_model_grouping_features

                actual_receiver = check_model_grouping_features

            signal.connect(
                actual_receiver,
                sender=model,
                dispatch_uid=self._dispatch_uid(signal, actual_receiver),
            )

    def _disconnect_signals(self, model):
        """
        Disconnect signals for the model.
        """

        for signal, receiver in self._signals.items():
            actual_receiver = receiver
            if signal is post_save and actual_receiver is None:
                from grouping.receivers import check_model_grouping_features

                actual_receiver = check_model_grouping_features

            signal.disconnect(
                sender=model, dispatch_uid=self._dispatch_uid(signal, actual_receiver)
            )

    def _dispatch_uid(self, signal, receiver) -> DispatchUID:
        """Generate a dispatch_uid which is unique for a combination of self, signal, and receiver."""
        return id(self), id(signal), id(receiver)


grouping = GroupingModelRegistry()
