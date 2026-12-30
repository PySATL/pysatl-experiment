# Persistent criterion calculations

The project uses `pysatl-criterion 2.0.0` from PyPI. The library handles calculation and
persistence through public APIs composed by the experiment adapters.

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
retains them; overwrite obtains a new calibration. On a catalog miss, the native Monte Carlo
resolver receives a local seed derived from `generate.seed`, the resolved null
generator, the Monte Carlo purpose and the sample size. Each criterion starts
the same stream for a given null generator and size. The evaluation samples
and the indexed samples from `critical_value` each use a separate stream.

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

Reports read immutable archives from the criterion library. Databases with only
local bounds require a fresh calculation to create archives and references.

Calibration access goes through `AbstractCalibrationResolver` and its criterion
adapter. Power evaluates observed samples through the criterion abstraction in
bounded, optionally parallel batches. Intermediate scalar values are transient;
only completed rejection aggregates are saved. Reuse skips completed aggregates;
a failed aggregate is recalculated from retained samples. Critical-value retries
reuse saved library sources and experiment references. No experiment statistic
table is created. Existing development tables are not automatically migrated or
dropped; new calculations are required for changed result identities.
