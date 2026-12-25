"""Build compact, deterministic labels for variants of a criterion."""

import json
from collections import Counter
from collections.abc import Iterable, Mapping

from pydantic import JsonValue

from pysatl_experiment.types.criterion.resolved_criterion_spec import ResolvedCriterionSpec


class CriterionLabelResolver:
    """Distinguish resolved variants sharing a display name."""

    def resolve_many(self, criteria: Iterable[ResolvedCriterionSpec]) -> dict[str, str]:
        """Group resolved specifications by code and label each distinct identity once."""
        groups: dict[str, dict[str, str]] = {}
        for spec in criteria:
            groups.setdefault(spec.criterion_code, {})[spec.criterion_id] = spec.parameters_json

        labels: dict[str, str] = {}
        for code, variants in groups.items():
            labels.update(self.resolve(code, variants))
        return labels

    def resolve(self, name: str, parameters_by_id: Mapping[str, str]) -> dict[str, str]:
        """Compare canonical JSON once per distinct criterion ID within a group."""
        if len(parameters_by_id) <= 1:
            return dict.fromkeys(parameters_by_id, name)

        variants = {key: self._fields(json.loads(raw)) for key, raw in parameters_by_id.items()}
        common = set(next(iter(variants.values())).items())
        for fields in variants.values():
            common.intersection_update(fields.items())

        labels = {}
        for key, fields in variants.items():
            details = ", ".join(
                f"{path}={value}" for path, value in sorted(fields.items()) if (path, value) not in common
            )
            labels[key] = f"{name} ({details})" if details else name

        # Different implementations may have identical resolved parameters.
        frequencies = Counter(labels.values())
        ambiguous = [key for key, label in labels.items() if frequencies[label] > 1]
        width = 8
        while len({key[-width:] for key in ambiguous}) < len(ambiguous):
            width *= 2
        for key in ambiguous:
            labels[key] += f" [{key[-width:]}]"
        return labels

    @classmethod
    def _fields(cls, parameters: dict[str, JsonValue], prefix: str = "") -> dict[str, str]:
        """Flatten nested objects while preserving JSON types and literal dots in keys."""
        fields: dict[str, str] = {}
        for key, value in parameters.items():
            segment = key if key.isidentifier() else json.dumps(key, ensure_ascii=False)
            path = f"{prefix}.{segment}" if prefix else segment
            if isinstance(value, dict) and value:
                fields.update(cls._fields(value, path))
            else:
                fields[path] = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return fields
