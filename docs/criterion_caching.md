# Persistent criterion calculations

Requires `pysatl-criterion >=1.1.0.dev58,<1.2` from TestPyPI. Calculation and
persistence belong to the library; experiment adapters compose its public APIs.

## Native components

`PysatlCachedDecisionMethodFactory.create_service` assembles a native
`DistributionService` with a storage-first composite resolver. The fallback is
native `MonteCarloLimitDistributionResolver` or a caller-supplied resolver.
`create` returns native `CriticalValueDecisionMethod(provider=service)` for use
with `GoodnessOfFitTest.test(..., method=method)`. Construction performs no I/O.
The caller initializes and closes `AlchemyDatabase`.

`DistributionService.resolve_critical_values(statistic, sample_size, levels)`
obtains or calculates a source, persists it, calculates bounds for multiple
levels, and archives the selected source and bounds. No observed sample or
`GoodnessOfFitTest.test()` call is required. Its result provides `result_id`,
`source_id`, and `critical_values`. `get_result(result_id)` reads compact archived
bounds independently of the mutable catalog. Native empirical quantiles preserve
repeated observations.

## Experiment integration

Critical value retains generated samples, without a local statistic table.
`PreparedStatisticDistributionResolver` reads the exact sample range in pages
and evaluates the native criterion, without another Monte Carlo run. `PysatlCriticalValueService`
uses the native service to calculate and persist results. The framework saves
only `CriticalValueResultReference` records in `critical_value_reference`.
Reports resolve these IDs through the service and show actual source counts and
source versions. Existing references remain frozen on reuse; additional levels
can refer to a newer source. Missing archives fail explicitly.

Power uses `PysatlCalibrationResolver` to obtain bounds through the same native
service. A missing source triggers native Monte Carlo; an existing source must
meet the configured minimum and maximum. `PowerCalibrationService` freezes the
result as an experiment input before computing rejection counts. These input
snapshots keep partial power runs consistent across catalog changes. Reuse
retains them; overwrite obtains a new calibration. `generate.seed` controls
experiment samples, not the default Power Monte Carlo fallback.

## Source policy and limits

The native catalog accepts strictly larger populations and retains existing
sources for equal or smaller submissions. Calculations use the source actually
accepted, whose ID and count are saved in the archive. Updating or deleting the
current catalog does not alter archived results. Experiment deletion and
overwrite preserve these shared records.

`BoundedCalibrationReader` delegates to public `DistributionService.read_distribution`.
Count metadata is checked before payload decoding. An absent source enables
fallback; an undersized, oversized, corrupt, or inaccessible source fails.
`max_statistics` defaults to 100000. The native service operates on a complete
array within this cap; batched sample reading does not make this final
operation unbounded or streaming.

Source persistence and result-reference writes are separate transactions. If a
later write fails, committed library data remains available for a retry. Storage
failures are never treated as cache misses. Library operations use
`AlchemyDatabase.run` for its transaction and writer coordination.

The former custom decision method, persisting resolver, quantile override,
bounded unit of work, SQL quantile implementation, and publication service have
been removed. Reports use immutable native archives instead of duplicated local
critical-bound tables. Older development databases containing only local bounds
need a new calculation to create native archives and references; there is no
automatic conversion of those rows.

The experiment has no `AbstractCalibrationCatalogDAO` or `AbstractCriterionStatisticDAO`.
Calibration access goes through `AbstractCalibrationResolver` and its criterion
adapter. Power evaluates observed samples through the criterion abstraction in
bounded, optionally parallel batches. Intermediate scalar values are transient;
only completed rejection aggregates are saved. Reuse skips completed aggregates;
a failed aggregate is recalculated from retained samples. Critical-value retries
reuse saved library sources and experiment references. No experiment statistic
table is created. Existing development tables are not automatically migrated or
dropped; new calculations are required for changed result identities.
