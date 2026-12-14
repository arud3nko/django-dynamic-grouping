"""Rule registry for grouping rules."""

import re
from collections.abc import Iterable
from numbers import Real

from grouping.rules import BaseGroupingRule


class GroupingRuleRegistryError(Exception):
    """Base exception for grouping rule registry errors."""


class DuplicateGroupingRuleError(GroupingRuleRegistryError):
    """Raised when trying to register an already registered rule name."""


class UnknownGroupingRuleError(GroupingRuleRegistryError):
    """Raised when trying to access an unknown rule."""


class InvalidGroupingRuleError(GroupingRuleRegistryError):
    """Raised when a provided object does not implement grouping rule contract."""


class GroupingRuleSchemaError(GroupingRuleRegistryError):
    """Raised when rule schema or rule params do not satisfy expected format."""


class GroupingRuleRegistry:
    """In-memory registry of grouping rules."""

    SUPPORTED_TYPES = {"string", "integer", "number", "boolean", "object"}
    SUPPORTED_VALIDATORS = {
        "string": {"min_length", "max_length", "pattern", "choices"},
        "integer": {"min", "max", "choices"},
        "number": {"min", "max", "choices"},
        "boolean": {"choices"},
        "object": set(),
    }

    def __init__(self) -> None:
        self._rules: dict[str, BaseGroupingRule] = {}

    def register(self, rule: BaseGroupingRule, *, replace: bool = False) -> None:
        """
        Register a grouping rule instance by its ``rule_name``.

        :param rule: Rule instance implementing ``BaseGroupingRule``.
        :param replace: Replace existing rule with same name if True.
        :raises InvalidGroupingRuleError: if provided rule is invalid.
        :raises DuplicateGroupingRuleError: if rule name already exists and replace=False.
        """

        if not isinstance(rule, BaseGroupingRule):
            raise InvalidGroupingRuleError("Rule must inherit from BaseGroupingRule.")

        rule_name = rule.rule_name
        if not isinstance(rule_name, str) or not rule_name.strip():
            raise InvalidGroupingRuleError("Rule name must be a non-empty string.")

        self.validate_rule_schema(rule)

        if not replace and rule_name in self._rules:
            raise DuplicateGroupingRuleError(f"Rule '{rule_name}' is already registered.")

        self._rules[rule_name] = rule

    def bulk_register(self, rules: Iterable[BaseGroupingRule], *, replace: bool = False) -> None:
        """
        Register multiple rule instances.

        :param rules: Iterable of rule instances.
        :param replace: Replace existing rules with same names if True.
        """

        for rule in rules:
            self.register(rule, replace=replace)

    def unregister(self, rule_name: str) -> None:
        """
        Remove a rule from registry.

        :param rule_name: Rule name.
        :raises UnknownGroupingRuleError: if rule does not exist.
        """

        try:
            del self._rules[rule_name]
        except KeyError as exc:
            raise UnknownGroupingRuleError(f"Rule '{rule_name}' is not registered.") from exc

    def get(self, rule_name: str) -> BaseGroupingRule:
        """
        Get a rule by its name.

        :param rule_name: Rule name.
        :return: Registered rule instance.
        :raises UnknownGroupingRuleError: if rule does not exist.
        """

        try:
            return self._rules[rule_name]
        except KeyError as exc:
            raise UnknownGroupingRuleError(f"Rule '{rule_name}' is not registered.") from exc

    def contains(self, rule_name: str) -> bool:
        """Check if a rule with the specified name exists in the registry."""

        return rule_name in self._rules

    def all_names(self) -> list[str]:
        """Return sorted list of registered rule names."""

        return sorted(self._rules.keys())

    def all_rules(self) -> list[BaseGroupingRule]:
        """Return list of all registered rule instances."""

        return [self._rules[name] for name in self.all_names()]

    def clear(self) -> None:
        """Remove all registered rules."""

        self._rules.clear()

    @staticmethod
    def validate_rule_schema(rule: BaseGroupingRule) -> None:
        """
        Validate that the rule provides an unambiguous params schema.

        Current contract:
        - schema version must be positive integer
        - `get_rule_params_schema(version)` must return dict
        - schema root must be an object with dict properties
        - `additionalProperties` must be False to keep schema deterministic
        - each property has:
          - `description`: non-empty string
          - `type`: supported scalar type
          - `validators`: dict with supported validators for property type
        """

        version = rule.actual_rule_params_schema_version
        if not isinstance(version, int) or version < 1:
            raise GroupingRuleSchemaError(
                f"Rule '{rule.rule_name}' has invalid schema version: {version!r}."
            )

        schema = rule.get_rule_params_schema(version)
        if not isinstance(schema, dict):
            raise GroupingRuleSchemaError(
                f"Rule '{rule.rule_name}' returned non-dict schema for version {version}."
            )

        schema_type = schema.get("type")
        if schema_type != "object":
            raise GroupingRuleSchemaError(
                f"Rule '{rule.rule_name}' schema must have root type 'object'."
            )

        properties = schema.get("properties", {})
        if not isinstance(properties, dict):
            raise GroupingRuleSchemaError(
                f"Rule '{rule.rule_name}' schema must define 'properties' as dict."
            )

        if schema.get("additionalProperties") is not False:
            raise GroupingRuleSchemaError(
                f"Rule '{rule.rule_name}' schema must set 'additionalProperties' to False."
            )

        for prop_name, prop_schema in properties.items():
            if not isinstance(prop_schema, dict):
                raise GroupingRuleSchemaError(
                    f"Property '{prop_name}' in rule '{rule.rule_name}' must be an object."
                )

            description = prop_schema.get("description")
            if not isinstance(description, str) or not description.strip():
                raise GroupingRuleSchemaError(
                    f"Property '{prop_name}' in rule '{rule.rule_name}' must define non-empty 'description'."
                )

            prop_type = prop_schema.get("type")
            if prop_type not in GroupingRuleRegistry.SUPPORTED_TYPES:
                supported = ", ".join(sorted(GroupingRuleRegistry.SUPPORTED_TYPES))
                raise GroupingRuleSchemaError(
                    f"Property '{prop_name}' in rule '{rule.rule_name}' has unsupported type '{prop_type}'. "
                    f"Supported: {supported}."
                )

            validators = prop_schema.get("validators", {})
            if not isinstance(validators, dict):
                raise GroupingRuleSchemaError(
                    f"Property '{prop_name}' in rule '{rule.rule_name}' must define 'validators' as dict."
                )

            allowed_validators = GroupingRuleRegistry.SUPPORTED_VALIDATORS[prop_type]
            unknown_validators = set(validators) - allowed_validators
            if unknown_validators:
                unknown = ", ".join(sorted(unknown_validators))
                allowed = ", ".join(sorted(allowed_validators))
                raise GroupingRuleSchemaError(
                    f"Property '{prop_name}' in rule '{rule.rule_name}' has unsupported validators: {unknown}. "
                    f"Allowed: {allowed}."
                )

    @staticmethod
    def validate_rule_params(rule: BaseGroupingRule, params: dict, schema_version: int) -> None:
        """
        Validate params against rule schema.

        Supported subset of schema:
        - root: object
        - property types: string, integer, number, boolean, object
        - required fields list
        - validators by type:
          - string: min_length, max_length, pattern, choices
          - integer/number: min, max, choices
          - boolean: choices
        """

        if not isinstance(params, dict):
            raise GroupingRuleSchemaError("Rule params must be a JSON object.")

        schema = rule.get_rule_params_schema(schema_version)
        properties = schema.get("properties", {})
        required = schema.get("required", [])

        if not isinstance(required, list):
            raise GroupingRuleSchemaError(
                f"Rule '{rule.rule_name}' schema has invalid 'required' section."
            )

        unknown_keys = set(params) - set(properties)
        if unknown_keys:
            unknown_keys_list = ", ".join(sorted(unknown_keys))
            raise GroupingRuleSchemaError(
                f"Unknown rule params for '{rule.rule_name}': {unknown_keys_list}."
            )

        for required_key in required:
            if required_key not in params:
                raise GroupingRuleSchemaError(
                    f"Missing required param '{required_key}' for rule '{rule.rule_name}'."
                )

        for key, value in params.items():
            prop_schema = properties.get(key, {})
            expected_type = prop_schema.get("type")
            if expected_type and not GroupingRuleRegistry._is_type_compatible(value, expected_type):
                raise GroupingRuleSchemaError(
                    f"Param '{key}' for rule '{rule.rule_name}' must be of type '{expected_type}'."
                )

            validators = prop_schema.get("validators", {})
            GroupingRuleRegistry._validate_param_value(
                key=key,
                value=value,
                expected_type=expected_type,
                validators=validators,
                rule_name=rule.rule_name,
            )

    @staticmethod
    def _is_type_compatible(value, expected_type: str) -> bool:
        if expected_type == "string":
            return isinstance(value, str)
        if expected_type == "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        if expected_type == "number":
            return isinstance(value, Real) and not isinstance(value, bool)
        if expected_type == "boolean":
            return isinstance(value, bool)
        if expected_type == "object":
            return isinstance(value, dict)
        return True

    @staticmethod
    def _validate_param_value(
            *,
            key: str,
            value,
            expected_type: str,
            validators: dict,
            rule_name: str,
    ) -> None:
        choices = validators.get("choices")
        if choices is not None:
            if not isinstance(choices, list):
                raise GroupingRuleSchemaError(
                    f"Validator 'choices' for param '{key}' in rule '{rule_name}' must be list."
                )
            if value not in choices:
                raise GroupingRuleSchemaError(
                    f"Param '{key}' for rule '{rule_name}' must be one of: {choices}."
                )

        if expected_type == "string":
            min_length = validators.get("min_length")
            if min_length is not None and len(value) < min_length:
                raise GroupingRuleSchemaError(
                    f"Param '{key}' for rule '{rule_name}' must have length >= {min_length}."
                )
            max_length = validators.get("max_length")
            if max_length is not None and len(value) > max_length:
                raise GroupingRuleSchemaError(
                    f"Param '{key}' for rule '{rule_name}' must have length <= {max_length}."
                )
            pattern = validators.get("pattern")
            if pattern is not None and re.fullmatch(pattern, value) is None:
                raise GroupingRuleSchemaError(
                    f"Param '{key}' for rule '{rule_name}' must match pattern '{pattern}'."
                )

        if expected_type in ("number", "integer"):
            min_value = validators.get("min")
            if min_value is not None and value < min_value:
                raise GroupingRuleSchemaError(
                    f"Param '{key}' for rule '{rule_name}' must be >= {min_value}."
                )
            max_value = validators.get("max")
            if max_value is not None and value > max_value:
                raise GroupingRuleSchemaError(
                    f"Param '{key}' for rule '{rule_name}' must be <= {max_value}."
                )


grouping_rules = GroupingRuleRegistry()
