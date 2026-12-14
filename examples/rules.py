"""Example for django.contrib.auth.models.Group."""

from grouping.rules import BaseGroupingRule


class NamePrefixRule(BaseGroupingRule):
    rule_name = "name_prefix"
    actual_rule_params_schema_version = 1

    def get_rule_params_schema(self, version):
        if version != 1:
            raise ValueError("Unsupported schema version")
        return {
            "type": "object",
            "properties": {
                "length": {
                    "description": "Number of leading characters to use",
                    "type": "integer",
                    "validators": {"min": 1, "max": 20},
                }
            },
            "required": ["length"],
            "additionalProperties": False,
        }

    @property
    def actual_rule_params_schema(self):
        return self.get_rule_params_schema(self.actual_rule_params_schema_version)

    def migrate_rule_params(self, params, from_schema_version, to_schema_version):
        if from_schema_version != 1 or to_schema_version != 1:
            raise ValueError("Unsupported migration")
        return params

    def check_rule(self, model, params):
        length = params["length"]
        if len(model.name) < length:
            return False, None, None, None
        return True, model, model.name[:length].lower(), {"length": length}
