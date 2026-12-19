"""Safe YAML loader that rejects duplicate and non-string mapping keys."""

from typing import Any

import yaml
from typing_extensions import override
from yaml.constructor import ConstructorError
from yaml.nodes import MappingNode


class UniqueSafeLoader(yaml.SafeLoader):
    """Preserve YAML safety while preventing silent replacement of fields."""

    @override
    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[str, Any]:
        """Construct a mapping only when every key is a unique string."""
        if not isinstance(node, MappingNode):
            raise ConstructorError(None, None, "Expected a mapping", node.start_mark)
        self.flatten_mapping(node)
        result: dict[str, Any] = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in result:
                raise ConstructorError(None, None, "Mapping keys must be unique strings", key_node.start_mark)
            result[key] = self.construct_object(value_node, deep=deep)
        return result
