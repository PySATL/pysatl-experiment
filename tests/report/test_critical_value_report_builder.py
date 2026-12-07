"""Tests for critical value report builder."""

import logging
from unittest.mock import ANY, MagicMock, patch

import pytest

from pysatl_experiment.configuration.models.report_mode import ReportMode
from pysatl_experiment.experiment_execution.step.report_step.critical_value.critical_value_report_builder import (
    CriticalValueReportBuilder,
)


class TestCriticalValueReportBuilder:
    @patch("pysatl_experiment.experiment_execution.step.report_step.critical_value.critical_value_report_builder.plt")
    def test_chunk_cv_values_splits_correctly(self, mock_criterion_config, cv_values):
        builder = CriticalValueReportBuilder(
            report_name="test",
            criteria_config=[mock_criterion_config, MagicMock(criterion_code="AD_")],
            sample_sizes=[10, 20],
            significance_levels=[0.05, 0.01],
            cv_values=cv_values,
            results_path=MagicMock(),
            with_chart=ReportMode.WITH_CHART,
        )
        result = builder._chunk_cv_values()
        assert len(result) == 2
        assert all(len(chunk) == 4 for chunk in result)

    @patch("pysatl_experiment.experiment_execution.step.report_step.critical_value.critical_value_report_builder.plt")
    def test_chunk_cv_values_empty(self, mock_criterion_config):
        builder = CriticalValueReportBuilder(
            report_name="test",
            criteria_config=[mock_criterion_config],
            sample_sizes=[10, 20],
            significance_levels=[0.05, 0.01],
            cv_values=[],
            results_path=MagicMock(),
            with_chart=ReportMode.WITH_CHART,
        )
        assert builder._chunk_cv_values() == []

    @pytest.mark.parametrize("chart_mode", [ReportMode.WITH_CHART, ReportMode.WITHOUT_CHART])
    @patch(
        "pysatl_experiment.experiment_execution.step.report_step.critical_value.critical_value_report_builder."
        "convert_html_to_pdf"
    )
    def test_build_calls_convert(self, mock_convert, mock_criterion_config, cv_values, chart_mode, results_path):
        builder = CriticalValueReportBuilder(
            report_name="test",
            criteria_config=[mock_criterion_config, MagicMock(criterion_code="AD_")],
            sample_sizes=[10, 20],
            significance_levels=[0.05, 0.01],
            cv_values=cv_values,
            results_path=results_path,
            with_chart=chart_mode,
        )
        builder.build()
        mock_convert.assert_called_once()

    @patch("pysatl_experiment.experiment_execution.step.report_step.critical_value.critical_value_report_builder.plt")
    def test_build_with_chart_calls_savefig(self, mock_plt, mock_criterion_config, cv_values, results_path):
        builder = CriticalValueReportBuilder(
            report_name="test",
            criteria_config=[mock_criterion_config, MagicMock(criterion_code="AD_")],
            sample_sizes=[10, 20],
            significance_levels=[0.05, 0.01],
            cv_values=cv_values,
            results_path=results_path,
            with_chart=ReportMode.WITH_CHART,
        )
        builder.build()
        mock_plt.savefig.assert_called()

    @patch("pysatl_experiment.experiment_execution.step.report_step.critical_value.critical_value_report_builder.plt")
    def test_build_no_chart_skips_plot(self, mock_plt, mock_criterion_config, cv_values, results_path):
        builder = CriticalValueReportBuilder(
            report_name="test",
            criteria_config=[mock_criterion_config, MagicMock(criterion_code="AD_")],
            sample_sizes=[10, 20],
            significance_levels=[0.05, 0.01],
            cv_values=cv_values,
            results_path=results_path,
            with_chart=ReportMode.WITHOUT_CHART,
        )
        builder.build()
        mock_plt.savefig.assert_not_called()

    def test_generate_table_data_has_correct_rows(self, mock_criterion_config, cv_values, results_path):
        builder = CriticalValueReportBuilder(
            report_name="test",
            criteria_config=[mock_criterion_config],
            sample_sizes=[10, 20],
            significance_levels=[0.05, 0.01],
            cv_values=cv_values,
            results_path=results_path,
            with_chart=ReportMode.WITH_CHART,
        )
        data = builder._generate_table_data("KS_")
        assert len(data["rows"]) == 2

    def test_generate_table_data_has_correct_values(self, mock_criterion_config, cv_values, results_path):
        builder = CriticalValueReportBuilder(
            report_name="test",
            criteria_config=[mock_criterion_config],
            sample_sizes=[10, 20],
            significance_levels=[0.05, 0.01],
            cv_values=cv_values,
            results_path=results_path,
            with_chart=ReportMode.WITH_CHART,
        )
        data = builder._generate_table_data("KS_")
        assert len(data["rows"][0]["values"]) == 2

    def test_build_marks_missing_critical_value_as_na(self, mock_criterion_config, results_path) -> None:
        builder = CriticalValueReportBuilder(
            report_name="test",
            criteria_config=[mock_criterion_config],
            sample_sizes=[10],
            significance_levels=[0.05],
            cv_values=[None],
            results_path=results_path,
            with_chart=ReportMode.WITHOUT_CHART,
        )

        with patch(
            "pysatl_experiment.experiment_execution.step.report_step.critical_value."
            "critical_value_report_builder.convert_html_to_pdf"
        ) as mock_convert:
            builder.build()

        html = mock_convert.call_args.args[0]
        assert "<td>N/A</td>" in html

    def test_build_falls_back_to_table_when_chart_generation_fails(
        self,
        mock_criterion_config,
        cv_values,
        results_path,
        caplog,
    ):
        builder = CriticalValueReportBuilder(
            report_name="test",
            criteria_config=[mock_criterion_config],
            sample_sizes=[10, 20],
            significance_levels=[0.05, 0.01],
            cv_values=cv_values[:4],
            results_path=results_path,
            with_chart=ReportMode.WITH_CHART,
        )

        with (
            caplog.at_level(
                logging.ERROR,
                logger="pysatl_experiment.experiment_execution.step.report_step.critical_value."
                "critical_value_report_builder",
            ),
            patch.object(
                builder,
                "_generate_chart_data",
                side_effect=RuntimeError("chart boom"),
            ) as mock_chart_data,
            patch(
                "pysatl_experiment.experiment_execution.step.report_step.critical_value."
                "critical_value_report_builder.convert_html_to_pdf"
            ) as mock_convert,
        ):
            builder.build()

        mock_chart_data.assert_called_once_with("KS_", ANY)
        mock_convert.assert_called_once()
        html_content = mock_convert.call_args[0][0]
        assert "KS_" in html_content

        assert "Failed to generate chart for KS_" in caplog.text
        error_records = [record for record in caplog.records if record.levelno == logging.ERROR]
        assert len(error_records) == 1
        assert error_records[0].exc_info is not None
        assert isinstance(error_records[0].exc_info[1], RuntimeError)
