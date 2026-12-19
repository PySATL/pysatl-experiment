"""Lock ownership survives PID namespace differences and disappears after process death."""

import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from pysatl_experiment.persistence.models import ExperimentRegistration
from pysatl_experiment.persistence.sqlalchemy import SQLAlchemyExperimentRegistryDAO


def test_live_lease_rejects_other_instances_even_with_an_unrecognizable_owner(tmp_path: Path) -> None:
    path = tmp_path / "registry.sqlite"
    first, second = SQLAlchemyExperimentRegistryDAO(path), SQLAlchemyExperimentRegistryDAO(path)
    registration = ExperimentRegistration("same", "power", tmp_path / "config.json", "sqlite://")
    with first.execution(registration):
        with sqlite3.connect(path) as connection:
            connection.execute("UPDATE experiments SET owner_pid = 2147483647, owner_started = -1")
        with pytest.raises(ValueError, match="already running"), second.execution(registration):
            pytest.fail("A live owner must exclude other PID namespaces")
        assert (saved := second.read("same")) is not None
        with pytest.raises(ValueError, match="already running"):
            second.begin_deletion(saved)
    with second.execution(registration):
        assert second.read("same") is not None


def test_killed_process_releases_lease_without_removing_the_registration(tmp_path: Path) -> None:
    source = """
import sys
from pathlib import Path
from pysatl_experiment.persistence.models import ExperimentRegistration
from pysatl_experiment.persistence.sqlalchemy import SQLAlchemyExperimentRegistryDAO
root = Path(sys.argv[1])
registry = SQLAlchemyExperimentRegistryDAO(root / 'registry.sqlite')
with registry.execution(ExperimentRegistration('same', 'power', root / 'config.json', 'sqlite://')):
    print('ready', flush=True)
    sys.stdin.read(1)
"""
    process = subprocess.Popen(
        [sys.executable, "-c", source, str(tmp_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.stdout is not None and process.stdout.readline().strip() == "ready"
        registry = SQLAlchemyExperimentRegistryDAO(tmp_path / "registry.sqlite")
        registration = registry.read("same")
        assert registration is not None
        with pytest.raises(ValueError, match="already running"), registry.execution(registration):
            pytest.fail("The child still owns its lease")
        process.kill()
        process.wait(timeout=10)
        with registry.execution(registration):
            assert registry.read("same") == registration
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=10)


def test_known_nonlocking_filesystem_is_rejected_before_creating_lock_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pysatl_experiment.persistence.sqlalchemy import SQLAlchemyExperimentLock

    is_file = Path.is_file
    read_text = Path.read_text

    def virtual_mounts(path: Path, encoding: str | None = None, errors: str | None = None) -> str:
        if path == Path("/proc/mounts"):
            return f"source / normal rw 0 0\nsource {tmp_path} fakeowner rw 0 0\n"
        return read_text(path, encoding=encoding, errors=errors)

    def virtual_file(path: Path) -> bool:
        return path == Path("/proc/mounts") or is_file(path)

    monkeypatch.setattr(Path, "is_file", virtual_file)
    monkeypatch.setattr(Path, "read_text", virtual_mounts)
    with (
        pytest.raises(ValueError, match="native Docker volume"),
        SQLAlchemyExperimentLock(tmp_path / "locks").acquire("same"),
    ):
        pytest.fail("Unsupported filesystems must fail closed")
    assert list(tmp_path.iterdir()) == []
