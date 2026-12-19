"""Progress rendering, final output persistence, and error status."""

from collections.abc import Sequence
from io import StringIO
from typing import cast

import pytest
from rich.console import Console

from pysatl_experiment.service import AbstractBatchObserver
from pysatl_experiment.service.batch import BatchRunner, DbBatchItemWriter, ProgressBarBatchObserver, SequenceItemReader


def make_observer(total: int | None) -> tuple[ProgressBarBatchObserver, StringIO]:
    output = StringIO()
    console = Console(file=output, force_terminal=False, width=220, color_system=None)
    return ProgressBarBatchObserver(total=total, console=console), output


@pytest.mark.parametrize("total", [None, 0, 5])
def test_counts_and_final_output(total: int | None) -> None:
    observer, output = make_observer(total)
    contract: AbstractBatchObserver = observer
    with observer:
        if total != 0:
            contract.processed(2)
            contract.processed(3)
            contract.filtered(1)
            contract.written(2)
            contract.written(2)
    text = output.getvalue()
    assert "Done" in text and "Failed" not in text
    assert observer.processed_count == (0 if total == 0 else 5)
    assert observer.filtered_count == (0 if total == 0 else 1)
    assert observer.written_count == (0 if total == 0 else 4)
    assert f"Written: {observer.written_count}" in text
    assert f"Filtered: {observer.filtered_count}" in text
    if total is None:
        assert "%" not in text
    elif total == 5:
        assert "5/5" in text and "100%" in text


def test_final_remainder_failure_is_reported_after_processing_completes() -> None:
    def write(items: Sequence[int]) -> None:
        raise ValueError("write failed")

    observer, output = make_observer(2)
    with pytest.raises(ValueError, match="write failed"), observer:
        BatchRunner(write_batch_size=10).run(SequenceItemReader([1, 2]), DbBatchItemWriter(write), observer=observer)
    assert observer.processed_count == 2
    assert observer.written_count == 0
    assert "Failed" in output.getvalue() and "Done" not in output.getvalue()


def test_success_is_reported_after_final_remainder_is_written() -> None:
    batches: list[Sequence[int]] = []
    observer, output = make_observer(3)
    with observer:
        BatchRunner(write_batch_size=2).run(
            SequenceItemReader([0, 1, 2]), DbBatchItemWriter(batches.append), observer=observer
        )
        assert observer.written_count == 3
    assert batches == [[0, 1], [2]]
    assert "Done" in output.getvalue()


@pytest.mark.parametrize("total", [-1, True, 1.5])
def test_invalid_total_is_rejected(total: int | float) -> None:
    with pytest.raises(ValueError, match="total"):
        ProgressBarBatchObserver(total=cast(int, total))
