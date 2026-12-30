"""Create the initial experiment tables selected by the provider."""

import sqlalchemy as sa
from alembic import context, op


revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create only requested built-in tables, leaving external catalogs untouched."""
    selected = context.config.attributes["table_names"]
    if "critical_value_reference" in selected:
        op.create_table(
            "critical_value_reference",
            sa.Column("experiment_name", sa.String(length=255), nullable=False),
            sa.Column("work_id", sa.String(length=64), nullable=False),
            sa.Column("calculation_id", sa.String(length=255), nullable=False),
            sa.PrimaryKeyConstraint("experiment_name", "work_id"),
        )
    if "efficiency_p_value" in selected:
        op.create_table(
            "efficiency_p_value",
            sa.Column("experiment_name", sa.String(length=255), nullable=False),
            sa.Column("point_id", sa.String(length=64), nullable=False),
            sa.Column("point_json", sa.Text(), nullable=False),
            sa.PrimaryKeyConstraint("experiment_name", "point_id"),
        )
    if "efficiency_result" in selected:
        op.create_table(
            "efficiency_result",
            sa.Column("experiment_name", sa.String(length=255), nullable=False),
            sa.Column("result_id", sa.String(length=64), nullable=False),
            sa.Column("source_execution_id", sa.String(length=39), nullable=False),
            sa.Column("estimate_json", sa.Text(), nullable=False),
            sa.PrimaryKeyConstraint("experiment_name", "result_id"),
        )
    _create_history(selected)
    _create_checkpoints(selected)


def _create_history(selected: set[str]) -> None:
    if "experiment_execution" in selected:
        op.create_table(
            "experiment_execution",
            sa.Column("execution_id", sa.String(length=39), nullable=False),
            sa.Column("experiment_name", sa.String(length=255), nullable=False),
            sa.Column("experiment_type", sa.String(length=255), nullable=False),
            sa.Column("source_path", sa.Text(), nullable=False),
            sa.Column("configuration_json", sa.Text(), nullable=False),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("report_paths_json", sa.Text(), nullable=False),
            sa.CheckConstraint("status IN ('running', 'succeeded', 'failed')", name="execution_valid_status"),
            sa.PrimaryKeyConstraint("execution_id"),
        )
        op.create_index(
            "ix_execution_experiment", "experiment_execution", ["experiment_name", "execution_id"], unique=False
        )
    if "experiment_execution_scope" in selected:
        op.create_table(
            "experiment_execution_scope",
            sa.Column("execution_id", sa.String(length=39), nullable=False),
            sa.Column("experiment_name", sa.String(length=255), nullable=False),
            sa.Column("scope_id", sa.String(length=36), nullable=False),
            sa.PrimaryKeyConstraint("execution_id"),
        )
        op.create_index(
            op.f("ix_experiment_execution_scope_experiment_name"),
            "experiment_execution_scope",
            ["experiment_name"],
            unique=False,
        )
    if "experiment_execution_step" in selected:
        op.create_table(
            "experiment_execution_step",
            sa.Column("execution_id", sa.String(length=39), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.Column("experiment_name", sa.String(length=255), nullable=False),
            sa.Column("step_id", sa.Text(), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("tasks_total", sa.BigInteger(), nullable=False),
            sa.Column("tasks_failed", sa.BigInteger(), nullable=False),
            sa.PrimaryKeyConstraint("execution_id", "position"),
        )
        op.create_index(
            op.f("ix_experiment_execution_step_experiment_name"),
            "experiment_execution_step",
            ["experiment_name"],
            unique=False,
        )
    if "experiment_identity" in selected:
        op.create_table(
            "experiment_identity",
            sa.Column("experiment_name", sa.String(length=255), nullable=False),
            sa.Column("experiment_type", sa.String(length=255), nullable=False),
            sa.PrimaryKeyConstraint("experiment_name"),
        )


def _create_checkpoints(selected: set[str]) -> None:
    if "generated_sample" in selected:
        op.create_table(
            "generated_sample",
            sa.Column("experiment_name", sa.String(length=255), nullable=False),
            sa.Column("series_id", sa.String(length=255), nullable=False),
            sa.Column("sample_size", sa.BigInteger(), nullable=False),
            sa.Column("sample_index", sa.BigInteger(), nullable=False),
            sa.Column("sample_payload", sa.LargeBinary(), nullable=False),
            sa.Column("distribution_type", sa.String(length=255), nullable=True),
            sa.Column("parameters", sa.JSON(none_as_null=True), nullable=True),
            sa.Column("sample_seed", sa.BigInteger(), nullable=True),
            sa.CheckConstraint(
                "(distribution_type IS NULL AND parameters IS NULL AND sample_seed IS NULL) OR "
                "(distribution_type IS NOT NULL AND parameters IS NOT NULL AND sample_seed IS NOT NULL)",
                name="generated_sample_complete_labels",
            ),
            sa.CheckConstraint("sample_index >= 0", name="generated_sample_nonnegative_index"),
            sa.CheckConstraint("sample_size > 0", name="generated_sample_positive_size"),
            sa.PrimaryKeyConstraint("experiment_name", "series_id", "sample_size", "sample_index"),
        )
    if "power_calibration" in selected:
        op.create_table(
            "power_calibration",
            sa.Column("experiment_name", sa.String(length=255), nullable=False),
            sa.Column("calibration_id", sa.String(length=64), nullable=False),
            sa.Column("identity_json", sa.Text(), nullable=False),
            sa.Column("significance_level", sa.String(length=32), nullable=False),
            sa.Column("source_count", sa.BigInteger(), nullable=False),
            sa.Column("lower", sa.Float(), nullable=True),
            sa.Column("upper", sa.Float(), nullable=True),
            sa.PrimaryKeyConstraint("experiment_name", "calibration_id"),
        )
    if "power_execution_result" in selected:
        op.create_table(
            "power_execution_result",
            sa.Column("experiment_name", sa.String(length=255), nullable=False),
            sa.Column("execution_id", sa.String(length=39), nullable=False),
            sa.Column("scenario_name", sa.String(length=255), nullable=False),
            sa.Column("significance_level", sa.String(length=32), nullable=False),
            sa.Column("criterion_id", sa.String(length=128), nullable=False),
            sa.Column("sample_size", sa.BigInteger(), nullable=False),
            sa.Column("position", sa.BigInteger(), nullable=False),
            sa.Column("series_json", sa.Text(), nullable=False),
            sa.Column("calibration_id", sa.String(length=64), nullable=False),
            sa.Column("result_id", sa.String(length=64), nullable=False),
            sa.PrimaryKeyConstraint(
                "experiment_name", "execution_id", "scenario_name", "significance_level", "criterion_id", "sample_size"
            ),
        )
    if "power_result" in selected:
        op.create_table(
            "power_result",
            sa.Column("experiment_name", sa.String(length=255), nullable=False),
            sa.Column("result_id", sa.String(length=64), nullable=False),
            sa.Column("samples_count", sa.BigInteger(), nullable=False),
            sa.Column("rejected_count", sa.BigInteger(), nullable=False),
            sa.CheckConstraint(
                "rejected_count >= 0 AND rejected_count <= samples_count", name="power_valid_rejections"
            ),
            sa.CheckConstraint("samples_count > 0", name="power_positive_count"),
            sa.PrimaryKeyConstraint("experiment_name", "result_id"),
        )
    if "time_complexity_result" in selected:
        op.create_table(
            "time_complexity_result",
            sa.Column("experiment_name", sa.String(length=255), nullable=False),
            sa.Column("series_id", sa.String(length=255), nullable=False),
            sa.Column("sample_size", sa.BigInteger(), nullable=False),
            sa.Column("sample_index", sa.BigInteger(), nullable=False),
            sa.Column("criterion_id", sa.String(length=255), nullable=False),
            sa.Column("measurement_id", sa.String(length=255), nullable=False),
            sa.Column("process_run", sa.BigInteger(), nullable=False),
            sa.Column("repeat_index", sa.BigInteger(), nullable=False),
            sa.Column("elapsed_ns", sa.BigInteger(), nullable=False),
            sa.Column("calls_count", sa.BigInteger(), nullable=False),
            sa.CheckConstraint("calls_count > 0", name="timing_positive_calls_count"),
            sa.CheckConstraint("elapsed_ns >= 0", name="timing_nonnegative_elapsed_ns"),
            sa.CheckConstraint("process_run >= 0", name="timing_nonnegative_process_run"),
            sa.CheckConstraint("repeat_index >= 0", name="timing_nonnegative_repeat_index"),
            sa.CheckConstraint("sample_index >= 0", name="timing_nonnegative_sample_index"),
            sa.CheckConstraint("sample_size > 0", name="timing_positive_sample_size"),
            sa.PrimaryKeyConstraint(
                "experiment_name",
                "series_id",
                "sample_size",
                "sample_index",
                "criterion_id",
                "measurement_id",
                "process_run",
                "repeat_index",
            ),
        )


def downgrade() -> None:
    """Refuse to remove the initial schema and its experiment data."""
    raise NotImplementedError("The initial experiment schema cannot be downgraded")
