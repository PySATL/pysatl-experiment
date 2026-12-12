#!/usr/bin/env bash
# Exercise the packaged CLI and persistent mounts in separate containers.
set -euo pipefail

image=${1:?Usage: bash scripts/smoke_docker.sh IMAGE}
project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
workspace=$(mktemp -d)
locks_volume=""
cleanup() {
    if [[ -n "$locks_volume" ]]; then
        docker volume rm "$locks_volume" >/dev/null || true
    fi
    rm -rf -- "$workspace"
}
trap cleanup EXIT

locks_volume=$(docker volume create)
owner="$(id -u):$(id -g)"
# Keep the runner's ownership on the initially empty lock volume across containers.
locks_mount="type=volume,source=$locks_volume,target=/app/locks,volume-nocopy"
docker run --rm --user 0 --entrypoint sh \
    --mount "$locks_mount" \
    "$image" -c 'chown "$1" /app/locks' sh "$owner"

container_options=(
    --user "$owner" --workdir /tmp
    --mount "type=bind,source=$workspace,target=/app/user_data"
    --mount "$locks_mount"
    --env PYSATL_EXPERIMENT_LOCK_DIRECTORY=/app/locks
)
docker run --rm "${container_options[@]}" --entrypoint sh "$image" -ec '
    for directory in /app/user_data /app/locks; do
        if ! test -w "$directory"; then
            printf "Smoke test user %s cannot write to %s\n" "$(id -u):$(id -g)" "$directory" >&2
            ls -ld "$directory" >&2
            exit 1
        fi
    done
'

run_cli() {
    printf 'Smoke CLI:' >&2
    printf ' %q' "$@" >&2
    printf '\n' >&2
    docker run --rm -i "${container_options[@]}" "$image" "$@"
}

examples=(
    critical_values/normal_critical_value.json
    power/normal_power_current.json
    efficiency/normal_control_efficiency.yaml
    time_complexity/normal_time_complexity.json
)
for example in "${examples[@]}"; do
    mkdir -p -- "$workspace/configs/$(dirname -- "$example")"
    cp -- "$project_dir/experiment_example/configs/$example" "$workspace/configs/$example"
done

python3 - "$workspace/configs/${examples[3]}" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
config = json.loads(path.read_text(encoding="utf-8"))
config["generate"]["samples_count"] = 2
config["generate"]["sample_sizes"] = config["generate"]["sample_sizes"][:2]
path.write_text(json.dumps(config), encoding="utf-8")
PY

run_cli --help >/dev/null
run_cli init /app/user_data/starter.yaml --type efficiency >/dev/null
test -s "$workspace/starter.yaml"
run_cli validate "/app/user_data/configs/${examples[0]}" --json >/dev/null
run_cli plan "/app/user_data/configs/${examples[0]}" --json >/dev/null
test ! -e "$workspace/registry.sqlite"

for index in "${!examples[@]}"; do
    run_cli run "/app/user_data/configs/${examples[$index]}" --json > "$workspace/run-$index.json"
done
run_cli run "/app/user_data/configs/${examples[0]}" --json > "$workspace/reuse.json"
run_cli runs list normal_critical_values --json > "$workspace/history.json"
printf 'y\n' | run_cli delete normal_critical_values
run_cli list --json > "$workspace/registry.json"
test ! -e "$workspace/configs/${examples[0]}"
test -s "$workspace/registry.sqlite"
test -s "$workspace/data/normal_critical_values.sqlite"
test -s "$workspace/data/normal_time_complexity.sqlite"

python3 - "$workspace" <<'PY'
import json
import sys
from pathlib import Path

directory = Path(sys.argv[1])

def load(name: str) -> dict:
    return json.loads((directory / name).read_text(encoding="utf-8"))

runs = [load(f"run-{index}.json") for index in range(4)] + [load("reuse.json")]
assert all(run["status"] == "succeeded" and len(run["report_paths"]) == 1 for run in runs)
assert len({run["execution_id"] for run in runs}) == len(runs)
history = load("history.json")["items"]
registry = load("registry.json")["items"]
assert {item["experiment_type"] for item in registry} == {"power", "efficiency", "time_complexity"}
assert {run["execution_id"] for run in history} == {runs[0]["execution_id"], runs[-1]["execution_id"]}
for run in runs:
    path = Path(run["report_paths"][0]).relative_to("/app/user_data")
    with (directory / path).open("rb") as artifact:
        expected = b"<!DOC" if path.suffix == ".html" else b"%PDF-"
        assert artifact.read(5) == expected, path
PY
