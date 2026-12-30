"""Build a complete C4 class inventory from the project's Python AST."""

import ast
import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import TypeAlias


DiagramSpec: TypeAlias = dict[str, object]


@dataclass(frozen=True)
class ClassRecord:
    """Describe one declared class without importing project modules."""

    qualname: str
    module: str
    component: str
    bases: tuple[str, ...]
    methods: tuple[str, ...]
    abstract: bool
    decorators: tuple[str, ...]


@dataclass(frozen=True)
class _ClassContext:
    """Track lexical nesting while collecting class declarations."""

    parts: tuple[str, ...] = ()


def _expression_text(node: ast.expr) -> str:
    """Return a compact source representation of a base or decorator."""
    return ast.unparse(node)


def _public_methods(node: ast.ClassDef) -> tuple[str, ...]:
    """Return public methods plus the constructor declared directly on a class."""
    names = []
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if item.name == "__init__" or not item.name.startswith("_"):
                names.append(item.name)
    return tuple(names)


def _is_abstract(node: ast.ClassDef, bases: tuple[str, ...]) -> bool:
    """Detect explicit abstract contracts and abstract-method implementations."""
    if node.name.startswith("Abstract") or any(base.split(".")[-1] == "ABC" for base in bases):
        return True
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if any(_expression_text(decorator).endswith("abstractmethod") for decorator in item.decorator_list):
                return True
    return False


def _visit_classes(
    node: ast.AST,
    module: str,
    component: str,
    context: _ClassContext,
    records: list[ClassRecord],
) -> None:
    """Collect classes recursively, including nested and function-local declarations."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef):
            parts = (*context.parts, child.name)
            bases = tuple(_expression_text(base) for base in child.bases)
            decorators = tuple(_expression_text(decorator) for decorator in child.decorator_list)
            records.append(
                ClassRecord(
                    qualname=".".join(parts),
                    module=module,
                    component=component,
                    bases=bases,
                    methods=_public_methods(child),
                    abstract=_is_abstract(child, bases),
                    decorators=decorators,
                )
            )
            _visit_classes(child, module, component, _ClassContext(parts), records)
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _visit_classes(child, module, component, _ClassContext((*context.parts, child.name)), records)
        else:
            _visit_classes(child, module, component, context, records)


def collect_classes(source_root: Path) -> list[ClassRecord]:
    """Read every Python module and return all declared classes deterministically."""
    package_root = source_root.resolve()
    records: list[ClassRecord] = []
    for path in sorted(package_root.rglob("*.py")):
        relative = path.relative_to(package_root)
        module_parts = list(relative.with_suffix("").parts)
        if module_parts[-1] == "__init__":
            module_parts = module_parts[:-1]
        module = ".".join(("pysatl_experiment", *module_parts))
        component = relative.parts[0] if len(relative.parts) > 1 else "core"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        _visit_classes(tree, module, component, _ClassContext(), records)
    return sorted(records, key=lambda record: (record.module, record.qualname))


def _shorten(value: str, limit: int) -> str:
    """Keep diagram labels bounded while retaining their beginning."""
    if len(value) <= limit:
        return value
    return f"{value[: limit - 1]}…"


def _wrapped(value: str, width: int = 48) -> list[str]:
    """Wrap long Python identifiers so labels stay inside their boxes."""
    return textwrap.wrap(value, width=width, break_long_words=True, break_on_hyphens=False) or [""]


def _class_box(record: ClassRecord, x: float, y: float, detailed: bool) -> dict[str, object]:
    """Create a box compatible with the existing PNG and draw.io renderer."""
    stereotypes = []
    if record.abstract:
        stereotypes.append("«abstract»")
    if any(decorator.split(".")[-1] == "dataclass" for decorator in record.decorators):
        stereotypes.append("«dataclass»")
    bases = ", ".join(record.bases) if record.bases else "object"
    lines = _wrapped(record.module)
    lines.extend(_wrapped(_shorten(f"{' '.join(stereotypes)} bases: {bases}".strip(), 96)))
    if detailed:
        methods = ", ".join(record.methods) if record.methods else "—"
        lines.extend(_wrapped(_shorten(f"methods: {methods}", 96)))
    return {
        "x": x,
        "y": y,
        "w": 3.65,
        "h": 1.8 if detailed else 1.5,
        "title": _shorten(record.qualname, 48),
        "lines": lines,
        "body_fontsize": 7.4,
        "fill": _component_color(record.component),
        "dashed": record.abstract,
    }


def _component_color(component: str) -> str:
    """Map architectural packages to the established diagram palette."""
    colors = {
        "cli": "#dae8fc",
        "context": "#dae8fc",
        "exception": "#f8cecc",
        "factory": "#fff2cc",
        "loggers": "#e1d5e7",
        "parallel": "#e1d5e7",
        "persistence": "#e1d5e7",
        "service": "#d5e8d4",
        "types": "#ffffff",
    }
    return colors.get(component, "#f5f5f5")


def _layout(title: str, records: list[ClassRecord], columns: int, detailed: bool) -> DiagramSpec:
    """Lay out class boxes in a compact, deterministic grid."""
    width = 3.85
    height = 2.0 if detailed else 1.7
    rows = (len(records) + columns - 1) // columns
    boxes = []
    for index, record in enumerate(records):
        row, column = divmod(index, columns)
        y = 0.25 + (rows - row - 1) * height
        boxes.append(_class_box(record, 0.2 + column * width, y, detailed))
    return {
        "title": title,
        "size": (0.4 + columns * width, rows * height + 0.75),
        "boxes": boxes,
        "edges": [],
    }


def build_class_diagrams(source_root: Path) -> list[tuple[str, DiagramSpec]]:
    """Build one complete inventory and one C4 diagram per package with classes."""
    records = collect_classes(source_root)
    diagrams: list[tuple[str, DiagramSpec]] = [
        (
            "c4_all_classes",
            _layout(f"C4 — полный каталог классов проекта: {len(records)}", records, columns=8, detailed=False),
        )
    ]
    components = sorted({record.component for record in records})
    for component in components:
        selected = [record for record in records if record.component == component]
        columns = 6 if len(selected) > 60 else 4 if len(selected) > 16 else 3 if len(selected) > 6 else 2
        diagrams.append(
            (
                f"c4_classes_{component}",
                _layout(
                    f"C4 — классы компонента {component}: {len(selected)}",
                    selected,
                    columns=columns,
                    detailed=True,
                ),
            )
        )
    return diagrams


def write_class_inventory(source_root: Path, destination: Path) -> int:
    """Write an auditable class list and return the number of declarations."""
    records = collect_classes(source_root)
    lines = [
        "# Complete class inventory",
        "",
        "Generated from `src/pysatl_experiment/**/*.py` by `class_diagrams.py`.",
        "Nested and function-local classes are included; no project modules are imported.",
        "",
        f"Total: **{len(records)} class declarations**.",
        "",
        "| Component | Class | Module | Bases |",
        "| --- | --- | --- | --- |",
    ]
    for record in records:
        bases = ", ".join(record.bases).replace("|", "\\|") or "object"
        lines.append(f"| {record.component} | `{record.qualname}` | `{record.module}` | `{bases}` |")
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return len(records)
