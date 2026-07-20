"""Rule registry for the AITL Validator.

The ``RuleRegistry`` manages ``ValidationRule`` instances.  Stages register
their rules during initialization.  Plugins may register additional rules
at any time.  The registry supports lookup by code, enumeration of all
rules, and scoping to specific stages.

No validator core code changes are required to extend rule coverage.
"""

from __future__ import annotations

from docshort.validate.models import ValidationRule

# ---------------------------------------------------------------------------
# RuleRegistry
# ---------------------------------------------------------------------------


class RuleRegistry:
    """Registry for validation rules.

    Stages register their rules during initialization.  Plugins may register
    additional rules post-initialization.  The registry supports lookup by
    code, enumeration of all rules, and scoping to specific stages.
    """

    def __init__(self) -> None:
        """Initialize an empty registry."""
        self._rules: dict[str, ValidationRule] = {}

    def register(self, rule: ValidationRule) -> None:
        """Register a single rule.

        Args:
            rule: The rule to register.

        Raises:
            ValueError: If a rule with the same code is already registered.

        """
        if rule.code in self._rules:
            raise ValueError(f"Rule with code '{rule.code}' is already registered.")
        self._rules[rule.code] = rule

    def register_many(self, rules: list[ValidationRule]) -> None:
        """Register multiple rules at once.

        Args:
            rules: The rules to register.

        Raises:
            ValueError: If any rule code duplicates an existing registration.

        """
        for rule in rules:
            self.register(rule)

    def get(self, code: str) -> ValidationRule:
        """Look up a rule by its code.

        Args:
            code: The rule code (e.g. ``"P-001"``).

        Returns:
            The matching ``ValidationRule``.

        Raises:
            KeyError: If the code is not registered.

        """
        if code not in self._rules:
            raise KeyError(f"Rule with code '{code}' is not registered.")
        return self._rules[code]

    def get_by_stage(self, stage_name: str) -> list[ValidationRule]:
        """Get all rules belonging to a given stage.

        Args:
            stage_name: The stage name (e.g. ``"project"``).

        Returns:
            A list of matching rules, ordered by registration order.

        """
        return [rule for rule in self._rules.values() if rule.stage_name == stage_name]

    def all_rules(self) -> list[ValidationRule]:
        """Get all registered rules.

        Returns:
            A list of all rules, ordered by registration order.

        """
        return list(self._rules.values())

    def count(self) -> int:
        """Return the number of registered rules.

        Returns:
            The total number of registered rules.

        """
        return len(self._rules)

    def __repr__(self) -> str:
        """Return a debug-friendly representation."""
        return f"RuleRegistry({self.count()} rules)"
