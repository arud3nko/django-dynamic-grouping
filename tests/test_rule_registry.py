"""Tests for grouping rule registry."""

import pytest

from grouping.rule_registry import (
    DuplicateGroupingRuleError,
    GroupingRuleRegistry,
    GroupingRuleSchemaError,
    InvalidGroupingRuleError,
    UnknownGroupingRuleError,
)
from grouping.rules import BaseGroupingRule


class _ValidRule(BaseGroupingRule):
    @property
    def rule_name(self) -> str:
        return "valid_rule"

    def get_rule_params_schema(self, version: int) -> dict:
        if version != 1:
            raise ValueError("unsupported")
        return {
            "type": "object",
            "properties": {
                "s": {"description": "string", "type": "string", "validators": {"min_length": 1}},
                "i": {"description": "int", "type": "integer", "validators": {"min": 0, "max": 10}},
                "n": {"description": "num", "type": "number", "validators": {"min": 0}},
                "b": {"description": "bool", "type": "boolean", "validators": {}},
            },
            "required": ["s"],
            "additionalProperties": False,
        }

    @property
    def actual_rule_params_schema(self) -> dict:
        return self.get_rule_params_schema(self.actual_rule_params_schema_version)

    @property
    def actual_rule_params_schema_version(self) -> int:
        return 1

    def migrate_rule_params(self, params: dict, from_schema_version: int, to_schema_version: int):
        return params

    def check_rule(self, model, params: dict):
        return False, None


def test_rule_registry_register_get_contains_and_clear():
    registry = GroupingRuleRegistry()
    rule = _ValidRule()

    registry.register(rule)
    assert registry.contains("valid_rule") is True
    assert registry.get("valid_rule") is rule
    assert registry.all_names() == ["valid_rule"]
    assert registry.all_rules() == [rule]

    registry.clear()
    assert registry.all_names() == []


def test_rule_registry_duplicate_and_replace():
    registry = GroupingRuleRegistry()
    rule1 = _ValidRule()
    rule2 = _ValidRule()
    registry.register(rule1)

    with pytest.raises(DuplicateGroupingRuleError):
        registry.register(rule2)

    registry.register(rule2, replace=True)
    assert registry.get("valid_rule") is rule2


def test_rule_registry_register_invalid_rule_type():
    registry = GroupingRuleRegistry()
    with pytest.raises(InvalidGroupingRuleError):
        registry.register(object())  # type: ignore[arg-type]


class _BadRuleNameType(_ValidRule):
    @property
    def rule_name(self):  # noqa: ANN201
        return 123


class _BadRuleNameBlank(_ValidRule):
    @property
    def rule_name(self) -> str:
        return "   "


def test_rule_registry_get_and_unregister_unknown():
    registry = GroupingRuleRegistry()
    with pytest.raises(UnknownGroupingRuleError):
        registry.get("missing")
    with pytest.raises(UnknownGroupingRuleError):
        registry.unregister("missing")


def test_rule_registry_register_invalid_rule_name_variants():
    registry = GroupingRuleRegistry()
    with pytest.raises(InvalidGroupingRuleError, match="non-empty string"):
        registry.register(_BadRuleNameType())
    with pytest.raises(InvalidGroupingRuleError, match="non-empty string"):
        registry.register(_BadRuleNameBlank())


def test_rule_registry_validate_rule_params_happy_path():
    registry = GroupingRuleRegistry()
    rule = _ValidRule()
    registry.validate_rule_schema(rule)
    registry.validate_rule_params(
        rule=rule,
        params={"s": "x", "i": 3, "n": 1.5, "b": True},
        schema_version=1,
    )


@pytest.mark.parametrize(
    "params,match",
    [
        ({"i": 1}, "Missing required param"),
        ({"s": "ok", "z": 1}, "Unknown rule params"),
        ({"s": ""}, "length >= 1"),
        ({"s": "ok", "i": -1}, "must be >= 0"),
        ({"s": "ok", "i": 20}, "must be <= 10"),
        ({"s": "ok", "i": "x"}, "must be of type 'integer'"),
    ],
)
def test_rule_registry_validate_rule_params_negative(params, match):
    registry = GroupingRuleRegistry()
    rule = _ValidRule()
    with pytest.raises(GroupingRuleSchemaError, match=match):
        registry.validate_rule_params(rule=rule, params=params, schema_version=1)


def test_rule_registry_bulk_register():
    registry = GroupingRuleRegistry()
    registry.bulk_register([_ValidRule()])
    assert registry.contains("valid_rule")


class _BadRootTypeRule(_ValidRule):
    @property
    def rule_name(self) -> str:
        return "bad_root_type"

    def get_rule_params_schema(self, version: int) -> dict:
        return {"type": "array", "properties": {}, "additionalProperties": False}


class _BadPropertiesRule(_ValidRule):
    @property
    def rule_name(self) -> str:
        return "bad_properties"

    def get_rule_params_schema(self, version: int) -> dict:
        return {"type": "object", "properties": [], "additionalProperties": False}


class _BadRequiredRule(_ValidRule):
    @property
    def rule_name(self) -> str:
        return "bad_required"

    def get_rule_params_schema(self, version: int) -> dict:
        schema = super().get_rule_params_schema(version)
        schema["required"] = "s"
        return schema


def test_rule_registry_validate_schema_additional_branches():
    registry = GroupingRuleRegistry()
    with pytest.raises(GroupingRuleSchemaError, match="root type"):
        registry.validate_rule_schema(_BadRootTypeRule())
    with pytest.raises(GroupingRuleSchemaError, match="properties"):
        registry.validate_rule_schema(_BadPropertiesRule())


def test_rule_registry_validate_params_invalid_required_section():
    registry = GroupingRuleRegistry()
    with pytest.raises(GroupingRuleSchemaError, match="required"):
        registry.validate_rule_params(_BadRequiredRule(), {"s": "ok"}, 1)


class _BadVersionRule(_ValidRule):
    @property
    def rule_name(self) -> str:
        return "bad_version"

    @property
    def actual_rule_params_schema_version(self):
        return 0


class _BadSchemaTypeRule(_ValidRule):
    @property
    def rule_name(self) -> str:
        return "bad_schema_return_type"

    def get_rule_params_schema(self, version: int):
        return []


class _BadPropertyObjectRule(_ValidRule):
    @property
    def rule_name(self) -> str:
        return "bad_property_obj"

    def get_rule_params_schema(self, version: int) -> dict:
        schema = super().get_rule_params_schema(version)
        schema["properties"]["s"] = "bad"
        return schema


class _BadPropertyTypeRule(_ValidRule):
    @property
    def rule_name(self) -> str:
        return "bad_property_type"

    def get_rule_params_schema(self, version: int) -> dict:
        schema = super().get_rule_params_schema(version)
        schema["properties"]["s"]["type"] = "array"
        return schema


class _BadValidatorsTypeRule(_ValidRule):
    @property
    def rule_name(self) -> str:
        return "bad_validators_type"

    def get_rule_params_schema(self, version: int) -> dict:
        schema = super().get_rule_params_schema(version)
        schema["properties"]["s"]["validators"] = []
        return schema


class _BadValidatorsUnknownRule(_ValidRule):
    @property
    def rule_name(self) -> str:
        return "bad_validators_unknown"

    def get_rule_params_schema(self, version: int) -> dict:
        schema = super().get_rule_params_schema(version)
        schema["properties"]["s"]["validators"] = {"unknown": 1}
        return schema


def test_rule_registry_validate_schema_more_negative_branches():
    registry = GroupingRuleRegistry()
    with pytest.raises(GroupingRuleSchemaError, match="invalid schema version"):
        registry.validate_rule_schema(_BadVersionRule())
    with pytest.raises(GroupingRuleSchemaError, match="non-dict schema"):
        registry.validate_rule_schema(_BadSchemaTypeRule())
    with pytest.raises(GroupingRuleSchemaError, match="must be an object"):
        registry.validate_rule_schema(_BadPropertyObjectRule())
    with pytest.raises(GroupingRuleSchemaError, match="unsupported type"):
        registry.validate_rule_schema(_BadPropertyTypeRule())
    with pytest.raises(GroupingRuleSchemaError, match="validators' as dict"):
        registry.validate_rule_schema(_BadValidatorsTypeRule())
    with pytest.raises(GroupingRuleSchemaError, match="unsupported validators"):
        registry.validate_rule_schema(_BadValidatorsUnknownRule())


def test_rule_registry_validate_params_non_dict():
    registry = GroupingRuleRegistry()
    with pytest.raises(GroupingRuleSchemaError, match="JSON object"):
        registry.validate_rule_params(_ValidRule(), [], 1)  # type: ignore[arg-type]


class _ChoicesRule(_ValidRule):
    @property
    def rule_name(self) -> str:
        return "choices_rule"

    def get_rule_params_schema(self, version: int) -> dict:
        return {
            "type": "object",
            "properties": {
                "x": {"description": "x", "type": "string", "validators": {"choices": ["a", "b"]}},
            },
            "additionalProperties": False,
        }


class _ChoicesBadTypeRule(_ChoicesRule):
    @property
    def rule_name(self) -> str:
        return "choices_bad_type"

    def get_rule_params_schema(self, version: int) -> dict:
        schema = super().get_rule_params_schema(version)
        schema["properties"]["x"]["validators"]["choices"] = "ab"
        return schema


class _StringMaxPatternRule(_ValidRule):
    @property
    def rule_name(self) -> str:
        return "string_max_pattern_rule"

    def get_rule_params_schema(self, version: int) -> dict:
        return {
            "type": "object",
            "properties": {
                "x": {
                    "description": "x",
                    "type": "string",
                    "validators": {"max_length": 3, "pattern": r"^[A-Z]+$"},
                },
            },
            "additionalProperties": False,
        }


def test_rule_registry_validate_params_choices_and_string_validators():
    registry = GroupingRuleRegistry()
    with pytest.raises(GroupingRuleSchemaError, match="must be list"):
        registry.validate_rule_params(_ChoicesBadTypeRule(), {"x": "a"}, 1)
    with pytest.raises(GroupingRuleSchemaError, match="must be one of"):
        registry.validate_rule_params(_ChoicesRule(), {"x": "z"}, 1)
    with pytest.raises(GroupingRuleSchemaError, match="length <= 3"):
        registry.validate_rule_params(_StringMaxPatternRule(), {"x": "ABCD"}, 1)
    with pytest.raises(GroupingRuleSchemaError, match="must match pattern"):
        registry.validate_rule_params(_StringMaxPatternRule(), {"x": "abc"}, 1)


def test_rule_registry_is_type_compatible_object_and_fallback():
    assert GroupingRuleRegistry._is_type_compatible({}, "object") is True
    assert GroupingRuleRegistry._is_type_compatible(123, "unknown-type") is True
