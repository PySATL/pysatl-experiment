"""Exercise labelled generation through the public CLI."""

import json
import sqlite3
from pathlib import Path

import numpy as np
from click.testing import CliRunner, Result

from pysatl_experiment.cli.cli import cli
from pysatl_experiment.factory.generation import PysatlSampleGeneratorFactory
from pysatl_experiment.persistence.sqlalchemy import SampleBinaryCodec
from pysatl_experiment.types.configuration import DistributionConfig


def test_labelled_generation_lifecycle(tmp_path: Path) -> None:
    source = tmp_path / "training.json"
    storage = tmp_path / "training.sqlite"

    def invoke(*args: str, confirm: bool = False) -> Result:
        result = CliRunner().invoke(
            cli, ["--registry", str(tmp_path / "registry.sqlite"), *args], input="y\n" if confirm else None
        )
        assert result.exit_code == 0, (result.output, result.exception)
        return result

    invoke("init", str(source), "--type", "generation_only")
    config = json.loads(source.read_text())
    config.update(storage_connection="sqlite:///training.sqlite", experiment_name="training")
    config["generate"].update(sample_sizes=[10, 20], samples_count=4, write_batch_size=2)
    source.write_text(json.dumps(config))

    def plan() -> list[str]:
        return json.loads(invoke("plan", str(source), "--json").stdout)["order"]

    assert plan() == ["generate", "generate"]
    assert not storage.exists()
    invoke("run", str(source))
    assert plan() == []
    with sqlite3.connect(storage) as db:
        query = (
            "SELECT sample_size, sample_index, parameters, sample_seed, sample_payload "
            "FROM labelled_sample ORDER BY 1,2"
        )
        rows = db.execute(query).fetchall()
        assert len(rows) == 8
        assert len({row[2] for row in rows}) == 8
        generators = PysatlSampleGeneratorFactory()
        for size, _, labels, seed, payload in rows:
            parameters = json.loads(labels)
            assert -5 <= parameters["mean"] < 5 and parameters["var"] == 1
            assert seed >= 0
            spec = generators.resolve(DistributionConfig(distribution_type="normal", distribution_params=parameters))
            replay = generators.create(spec).generate(size, np.random.default_rng(seed))
            assert SampleBinaryCodec().encode(replay) == payload
        db.execute("DELETE FROM labelled_sample WHERE sample_size=10 AND sample_index=1")
        db.commit()
        assert plan() == ["generate"]
        invoke("run", str(source))
        assert db.execute(query).fetchall() == rows
        config["generate"].update(parallel_workers=2, write_batch_size=3)
        source.write_text(json.dumps(config))
        assert plan() == []
        config["distribution"]["distribution_params"]["mean"]["high"] = 6
        source.write_text(json.dumps(config))
        assert plan() == ["generate", "generate"]
        config["distribution"]["distribution_params"]["mean"]["high"] = 5
        config["run_mode"] = "overwrite"
        source.write_text(json.dumps(config))
        assert plan() == ["delete", "generate", "generate"]
        assert db.execute(query).fetchall() == rows
        invoke("run", str(source))
        assert db.execute(query).fetchall() == rows
        assert db.execute("SELECT count(*) FROM experiment_execution").fetchone() == (3,)
        invoke("delete", "training", confirm=True)
        assert db.execute(query).fetchall() == []
        assert not source.exists()


def test_invalid_rules_fail_before_generation(tmp_path: Path) -> None:
    source = tmp_path / "training.json"
    runner = CliRunner()
    args = ["--registry", str(tmp_path / "registry.sqlite")]
    assert runner.invoke(cli, [*args, "init", str(source), "--type", "generation_only"]).exit_code == 0
    config = json.loads(source.read_text())
    params = config["distribution"]["distribution_params"]
    params["mean"]["high"] = -5
    source.write_text(json.dumps(config))
    assert "low < high" in runner.invoke(cli, [*args, "validate", str(source)]).output
    params["mean"] = 0
    params["var"] = -1
    source.write_text(json.dumps(config))
    assert runner.invoke(cli, [*args, "plan", str(source)]).exit_code != 0
    assert not (tmp_path / "data").exists()
