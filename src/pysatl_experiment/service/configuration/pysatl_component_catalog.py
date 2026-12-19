"""Describe installed library components without generating observations."""

import inspect

from typing_extensions import override

from pysatl_experiment.service.abstract_component_catalog import AbstractComponentCatalog
from pysatl_experiment.types.configuration.catalog_entry import CatalogEntry
from pysatl_experiment.utils.resource_paths import get_report_templates_dir


class PysatlComponentCatalog(AbstractComponentCatalog):
    """Adapt public library discovery and bundled templates to display metadata."""

    @override
    def criteria(self, hypothesis: str | None = None) -> tuple[CatalogEntry, ...]:
        """Return codes, constructor options, and concise documentation."""
        from pysatl_criterion import DistributionType
        from pysatl_criterion.utils.statistic import get_available_criteria

        families = [DistributionType(hypothesis)] if hypothesis is not None else list(DistributionType)
        return tuple(
            sorted(
                (
                    CatalogEntry(
                        cls.short_code(),
                        (inspect.getdoc(cls) or "").split("\n")[0],
                        family.value,
                        str(inspect.signature(cls)),
                    )
                    for family in families
                    for cls in get_available_criteria(family)
                ),
                key=lambda entry: (entry.hypothesis or "", entry.name, entry.parameters or ""),
            )
        )

    @override
    def generators(self) -> tuple[CatalogEntry, ...]:
        """Inspect exported concrete generators without calling constructors."""
        from pysatl_criterion.generator import generators
        from pysatl_criterion.generator.model import AbstractRVSGenerator

        return tuple(
            sorted(
                (
                    CatalogEntry(
                        cls.distribution_type().value,
                        (inspect.getdoc(cls) or "").split("\n")[0],
                        parameters=str(inspect.signature(cls)),
                    )
                    for _, cls in inspect.getmembers(generators, inspect.isclass)
                    if issubclass(cls, AbstractRVSGenerator) and not inspect.isabstract(cls)
                ),
                key=lambda entry: entry.name,
            )
        )

    @override
    def templates(self) -> tuple[CatalogEntry, ...]:
        """List bundled HTML templates by the names accepted in configuration."""
        return tuple(CatalogEntry(path.stem) for path in sorted(get_report_templates_dir().glob("*.html")))
