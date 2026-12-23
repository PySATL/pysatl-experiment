#!/usr/bin/env bash
# Check the built wheel outside the checkout with only public PyPI dependencies.
set -euo pipefail

wheel=${1:?Usage: bash scripts/smoke_wheel.sh WHEEL [RELEASE_TAG]}
tag=${2:-}
if [[ $# -gt 2 || ! -f "$wheel" ]]; then
    echo "Expected exactly one wheel" >&2
    exit 1
fi
if [[ -n "$tag" && ! "$tag" =~ ^v?[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo "Expected a stable release tag X.Y.Z or vX.Y.Z" >&2
    exit 1
fi

project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
workspace=$(mktemp -d)
trap 'rm -rf -- "$workspace"' EXIT
unset PYTHONPATH
export PIP_CONFIG_FILE=/dev/null
python -m venv "$workspace/env"
python_bin="$workspace/env/bin/python"
cli="$workspace/env/bin/experiment"
"$python_bin" -m pip --isolated install --index-url https://pypi.org/simple "$wheel"
cd "$workspace"
"$python_bin" -m pip check
version=$("$cli" --version)
echo "$version"
if [[ -n "$tag" && "$version" != "experiment, version ${tag#v}" ]]; then
    echo "Wheel version does not match release tag $tag" >&2
    exit 1
fi

export PYSATL_EXPERIMENT_REGISTRY="$workspace/registry.sqlite"
mkdir -p configs/critical_values
config=configs/critical_values/normal_critical_value.yaml
cp "$project_dir/experiment_example/$config" "$config"
"$python_bin" -m pysatl_experiment validate "$config"
"$cli" run "$config" --json > run.json
"$python_bin" - <<'PY'
import json
from pathlib import Path

result = json.loads(Path("run.json").read_text(encoding="utf-8"))
assert result["status"] == "succeeded", result
report, = result["report_paths"]
with Path(report).open("rb") as stream:
    assert stream.read(5) == b"%PDF-", report
PY
