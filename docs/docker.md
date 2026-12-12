# Running experiments in Docker

The image runs the current `experiment` CLI as a non-root user. Only current
configuration files are supported; the old package and CLI are not included.

## Build and inspect

From the repository root, select a local image tag and build using the committed dependency lock file:

```bash
export PYSATL_EXPERIMENT_IMAGE=pysatl-experiment:local
docker compose build
docker compose run --rm pysatl-experiment --help
```

The image installs a wheel with bundled configuration and report templates.
It does not require a source checkout inside the running container.

Before copying installed packages into the runtime image, the build removes
reviewed `tests` directories from NumPy, SciPy, pandas, Matplotlib, and NetworkX.
Numba tests and `scipy.special.tests` remain because library modules import
helpers from them. Public `testing` helpers, native modules, and package data
are preserved. This cleanup affects only the Docker image, not published wheels
or local development environments.

## Run an experiment

Compose mounts `./user_data` at `/app/user_data` and persists the registry there.
Create the host directory before starting:

```bash
mkdir -p user_data
docker compose run --rm pysatl-experiment init user_data/critical.yaml --type critical_value
# Review and edit user_data/critical.yaml on the host.
docker compose run --rm pysatl-experiment validate user_data/critical.yaml
docker compose run --rm pysatl-experiment plan user_data/critical.yaml
docker compose run --rm pysatl-experiment run user_data/critical.yaml
docker compose run --rm pysatl-experiment list
docker compose run --rm pysatl-experiment runs list critical
```

`init` supports `critical_value`, `power`, and `time_complexity`. To configure
PDF reports, set `output_format: pdf` in the report definition. To keep logs:

```bash
docker compose run --rm pysatl-experiment --log-level INFO --log-file user_data/critical.log run user_data/critical.yaml
```

Reuse mode fills missing checkpoints. Each run creates its own history entry
and report artifacts. For power experiments, an absent calibration source can
be simulated automatically; a critical-value experiment can also prepare the
shared catalog first. See [the experiment workflow](experiments.md).

## Concurrent containers and lock storage

Compose mounts the named volume `experiment-locks` at `/app/locks` and sets
`PYSATL_EXPERIMENT_LOCK_DIRECTORY=/app/locks`. All containers accessing the same
registry must share this lock volume. Configurations, the existing registry,
databases, and reports keep their previous paths under `/app/user_data`.

Ownership uses separate SQLite transactions through `SQLAlchemyExperimentLock`
for each experiment, independently of PID visibility. A second run or deletion fails while an owner is active; process
termination releases its lock. Failed deletions retain their `deleting` state
and must be retried. A short separate lock serializes registry metadata access.

Some shared filesystems do not propagate advisory locks between containers.
This was reproduced on a `fakeowner` bind mount; that filesystem is rejected
for lock storage. Native Docker volumes provide the required locking semantics.
Do not put the lock volume on the host bind mount or remove lock files while
containers are running. For multi-host deployment, supply an
`AbstractExperimentLock` implementation backed by the shared coordination service.

## PostgreSQL

The official image includes the `postgres` extra: source-built `psycopg2`
linked to system libpq. No driver installation is needed at container startup.
Run PostgreSQL separately and set the configuration field, for example:

```yaml
storage_connection: postgresql+psycopg2://experiment:password@postgres:5432/experiments
```

Here `postgres` is the database service name on a shared Docker network.
For PostgreSQL running on the Docker Desktop host, use `host.docker.internal`.
`localhost` inside the experiment container refers to that container.
The user must have permission to create the experiment tables.
The CLI registry remains SQLite in `/app/user_data/registry.sqlite`.

## Paths and persistence

Paths inside a configuration resolve relative to its directory. The starter
configuration at `user_data/critical.yaml` uses these locations:

| Artifact | Host path | Container path |
| --- | --- | --- |
| Configuration | `user_data/critical.yaml` | `/app/user_data/critical.yaml` |
| Registry | `user_data/registry.sqlite` | `/app/user_data/registry.sqlite` |
| Database | `user_data/data/experiments.sqlite` | `/app/user_data/data/experiments.sqlite` |
| Reports | `user_data/reports/` | `/app/user_data/reports/` |
| Optional log | `user_data/critical.log` | `/app/user_data/critical.log` |

The image defaults `PYSATL_EXPERIMENT_REGISTRY` to
`/app/user_data/registry.sqlite`. Override it with the environment variable or
`--registry PATH` before the command. Keep it on a persistent mount.

Custom templates should also be inside the mounted directory, referenced by
`template_path` relative to the configuration. Built-in names such as
`template: critical_value_template` resolve from the installed package.

A different working directory does not change paths inside the configuration.
Use an absolute container path for the configuration argument in that case:

```bash
docker compose run --rm --workdir /tmp pysatl-experiment validate /app/user_data/critical.yaml
```

Keep the same container mount location across runs: registrations and history
store absolute container paths. Configurations with host-specific absolute paths
must be adapted to paths available inside the container. Merely moving an old
database does not convert its configuration or schema.

The default container user has UID 1000. The host mount must be writable by the
container user. On Linux, if necessary, run with your host UID and GID. First give that UID
ownership of the native lock volume (all participating containers should use
that same UID):

```bash
docker compose run --rm --user 0 --entrypoint sh pysatl-experiment \
  -c 'touch /app/locks/.initialized && chown "$1:$2" /app/locks' sh "$(id -u)" "$(id -g)"
```

Then run commands with your host UID and GID:

```bash
docker compose run --rm --user "$(id -u):$(id -g)" pysatl-experiment init user_data/power.yaml --type power
```

Numba and Matplotlib caches use writable directories under `/tmp`, including
when a custom UID is supplied. These disposable caches are not experiment data.

## Run without Compose

Use the locally built image with the same persistent directory:

```bash
docker build -t pysatl-experiment:local .
mkdir -p user_data
docker volume create pysatl-experiment-locks
docker run --rm -v "$PWD/user_data:/app/user_data" \
  -v pysatl-experiment-locks:/app/locks \
  -e PYSATL_EXPERIMENT_LOCK_DIRECTORY=/app/locks \
  pysatl-experiment:local --help
docker run --rm -v "$PWD/user_data:/app/user_data" \
  -v pysatl-experiment-locks:/app/locks \
  -e PYSATL_EXPERIMENT_LOCK_DIRECTORY=/app/locks \
  pysatl-experiment:local run /app/user_data/critical.yaml
```

## Delete an experiment

Deletion requires an interactive confirmation:

```bash
docker compose run --rm pysatl-experiment delete critical
```

It removes experiment-owned database records, the configuration, and registry
entry. Reports, the database file, other experiments, and the shared calibration
catalog remain. See [configuration and deletion](configuration.md#experiment-identity-and-permanent-deletion).

## Verify an image

The smoke check uses an isolated temporary host directory. It runs all four
experiment types, validates and plans from another working directory, repeats
a run in separate containers, checks PDF output and history, and confirms
experiment deletion.

```bash
bash scripts/smoke_docker.sh pysatl-experiment:local
```

The script requires Docker and Python 3 on the host. CI runs the same check
before publishing Docker images.

## Published image tags

Images are published to
[`pysatl/pysatl-experiment`](https://hub.docker.com/r/pysatl/pysatl-experiment).

| Tag | Meaning |
| --- | --- |
| `latest` | Last stable release |
| `vX.Y.Z` | Specific release |

The repository's `docker-compose.yml` defaults to the published `latest` image. Use
`docker compose pull pysatl-experiment` from the directory containing the file.
Set `PYSATL_EXPERIMENT_IMAGE` to select a different tag.

To pull and run the image directly with Docker:

```bash
docker pull pysatl/pysatl-experiment:latest
docker run --rm pysatl/pysatl-experiment:latest --help
```

Stable GitHub releases with tags `X.Y.Z` or `vX.Y.Z` publish both `vX.Y.Z` and
`latest` after the Python checks, PostgreSQL integration checks, and Docker smoke
check pass. Prereleases and pushes to `main` do not publish Docker images.
The image is built once for `linux/amd64`, tested, and pushed without rebuilding.
BuildKit layers are cached between runs.

On pull requests to `main`, Docker checks run only when `Dockerfile`,
`.dockerignore`, `pyproject.toml`, `poetry.lock`, `README.md`,
`scripts/smoke_docker.sh`, example configurations, or either CI workflow changes. Application source and
resource changes alone do not trigger this check; they are checked in Docker
on release or by a manual run. Superseded Docker runs for the same PR are cancelled.
The **Docker image** workflow also supports **Run workflow** for a manual
build and smoke check on the selected branch, without publishing or running the
full Python CI matrix.

To enable publishing, add repository secrets in GitHub under
**Settings → Secrets and variables → Actions**:

- `DOCKERHUB_TOKEN`: a Docker Hub access token with write access to
  `pysatl/pysatl-experiment`.
- `DOCKERHUB_USERNAME`: the Docker Hub account owning the token; defaults to
  `pysatl` if omitted. An account publishing to the `pysatl` organization must
  have permission to push to this repository.

Create the `pysatl-experiment` repository in the `pysatl` Docker Hub namespace
before the first release. Authentication does not change the destination namespace.
The local build commands above do not require Docker Hub credentials.


## Interactive configuration wizard

Run the wizard in an interactive terminal (do not pass `-T`):

```bash
docker compose run --rm pysatl-experiment init user_data/experiment.yaml --interactive
```

Use arrow keys and Enter to select an experiment and options; Space toggles
criteria. Review the settings, preview the file, and choose **Validate and save**.
Cancel or Ctrl+C writes no configuration. Compose must mount the configuration
workspace as described above; paths inside the file remain relative to its
location. For scripts or redirected input use `init CONFIG --type KIND` without
`--interactive`. See the [CLI guide](cli.md#create-and-edit-configurations).
