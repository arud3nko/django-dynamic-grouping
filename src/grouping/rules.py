"""This module contains base architectural features"""

import abc

from django.db import models


class BaseGroupingRule(abc.ABC):
    """This class is a base for concrete grouping rules"""

    @property
    @abc.abstractmethod
    def rule_name(self) -> str:
        """Should return unique rule name as a string"""
        pass  # pragma: no cover

    @abc.abstractmethod
    def get_rule_params_schema(self, version: int) -> dict:
        """Should return rule schema for specified schema version"""
        pass  # pragma: no cover

    @property
    @abc.abstractmethod
    def actual_rule_params_schema(self) -> dict:
        """Should return actual rule schema"""
        pass  # pragma: no cover

    @property
    @abc.abstractmethod
    def actual_rule_params_schema_version(self) -> int:
        """Should return actual rule schema version"""
        pass  # pragma: no cover

    @abc.abstractmethod
    def migrate_rule_params(
            self,
            params: dict,
            from_schema_version: int,
            to_schema_version: int,
    ):
        """Should migrate rule params from one specified schema version to another"""
        pass  # pragma: no cover

    @abc.abstractmethod
    def check_rule(
            self,
            model: models.Model,
            params: dict,
    ) -> tuple[bool, models.Model | None, str | None, dict | None]:
        """Should return True and model instance to be grouped if the rule is satisfied,
        False and None otherwise. Optionally returns bucket key & meta."""
        pass  # pragma: no cover

    def validate_schema(self) -> None:
        """Validate current rule schema."""
        from grouping.rule_registry import grouping_rules

        grouping_rules.validate_rule_schema(self)

    def validate_params(self, params: dict, schema_version: int) -> None:
        """Validate params against provided schema version."""
        from grouping.rule_registry import grouping_rules

        grouping_rules.validate_rule_params(
            rule=self,
            params=params,
            schema_version=schema_version,
        )

    def validate(self, params: dict, schema_version: int) -> None:
        """Validate both schema and params."""
        self.validate_schema()
        self.validate_params(params=params, schema_version=schema_version)

    def get_ui_option_sources(self) -> dict[str, list[dict]]:
        """
        Optional UI option sources for remote selectors used by this rule schema.
        Key is an option source name, value is list of option objects.
        """
        return {}
