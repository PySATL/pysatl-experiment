# Contributing

## Contribute to pysatl-experiment

Feel like our lib is missing a feature? We welcome your pull requests! 

Few pointers for contributions:

- Create your PR against the `main` branch, not `release`.
- New features need to contain unit tests, must conform to PEP8 (max-line-length = 100) and should be documented with the introduction PR.
- PR's can be declared as `[WIP]` - which signify Work in Progress Pull Requests (which are not finished).

## Before sending the PR

Install the development dependencies first (pytest, ruff, pre-commit, etc.):

```bash
poetry install --with dev
```

### 1. Run unit tests

All unit tests must pass. If a unit test is broken, change your code to 
make it pass. It means you have introduced a regression.

#### Test the whole project

```bash
poetry run pytest --random-order tests
```

#### Test only one file

```bash
poetry run pytest tests/test_<file_name>.py
```

#### Test only one method from one file

```bash
poetry run pytest tests/test_<file_name>.py::test_<method_name>
```

### 2. Test if your code is PEP8 compliant

#### Run Ruff

```bash
poetry run ruff check src/pysatl_experiment tests --output-format=github
```

#### Check formatting with Ruff

```bash
poetry run ruff format --check src/pysatl_experiment tests
```

We receive a lot of code that fails the `ruff` checks.
To help with that, we encourage you to install the git pre-commit 
hook that will warn you when you try to commit code that fails these checks.

Run the hooks from the Poetry environment with `poetry run pre-commit run --all-files`.

##### Additional styles applied

* Have docstrings on all public methods
* Use double-quotes for docstrings
* Multiline docstrings should be indented to the level of the first quote
* Docstrings should follow the NumPy style configured in Ruff and mkdocstrings, with sections such as `Parameters`, `Returns`, and `Raises` as needed.

Checks target `src/pysatl_experiment` and `tests`.

### 3. Test if all type-hints are correct

#### Run mypy

``` bash
poetry run mypy src/pysatl_experiment
```

### 4. Ensure formatting is correct

#### Run ruff

``` bash
ruff format .
```

## (Core)-Committer Guide

### Process: Pull Requests

How to prioritize pull requests, from most to least important:

1. Fixes for broken tests. Broken means broken on any supported platform or Python version.
2. Extra tests to cover corner cases.
3. Minor edits to docs.
4. Bug fixes.
5. Major edits to docs.
6. Features.

Ensure that each pull request meets all requirements in the Contributing document.

### Process: Issues

If an issue is a bug that needs an urgent fix, mark it for the next patch release.
Then either fix it or mark as please-help.

For other issues: encourage friendly discussion, moderate debate, offer your thoughts.

### Process: Your own code changes

All code changes, regardless of who does them, need to be reviewed and merged by someone else.
This rule applies to all the core committers.

Exceptions:

- Minor corrections and fixes to pull requests submitted by others.
- While making a formal release, the release manager can make necessary, appropriate changes.
- Small documentation changes that reinforce existing subject matter. Most commonly being, but not limited to spelling and grammar corrections.

### Responsibilities

- Ensure cross-platform compatibility for every change that's accepted. Windows, Mac & Linux.
- Ensure no malicious code is introduced into the core code.
- Create issues for any major changes and enhancements that you wish to make. Discuss things transparently and get community feedback.
- Keep feature versions as small as possible, preferably one new feature per version.
- Be welcoming to newcomers and encourage diverse new contributors from all backgrounds. See the Python Community Code of Conduct (https://www.python.org/psf/codeofconduct/).

### Becoming a Committer

Contributors may be given commit privileges. Preference will be given to those with:

1. Past contributions to pysatl-experiment and other related open-source projects. Contributions to pysatl-experiment include both code (both accepted and pending) and friendly participation in the issue tracker and Pull request reviews. Both quantity and quality are considered.
2. Coding style that the other core committers find simple, minimal, and clean.
3. Access to resources for cross-platform development and testing.
4. Time to devote to the project regularly.

Being a Committer does not grant write permission on `main` or `release` for security reasons.

After being Committer for some time, a Committer may be named Core Committer and given full repository access.
# Dependency Management Guidelines

When updating dependencies:

1. **Update `pyproject.toml`** first with the new version requirements
2. **Run `poetry update <package>`** to resolve and update the dependency
3. **Run `poetry lock`** to regenerate the lock file with updated pins
4. **Check `poetry lock --diff`** to review what changed
5. **Commit `poetry.lock`** in a separate commit from code changes
   - Commit message format: `deps: update <package> to <version>`
   - This keeps history clean and makes code reviews easier
6. **Run full test suite** to ensure nothing broke:
   ```bash
   poetry run pytest --random-order tests
   ```
7. **If tests pass**, push your changes
8. **If tests fail**, revert `poetry.lock` changes and adjust version requirements

### Why we keep `poetry.lock` in the repository

- **Reproducibility**: Everyone (local, CI, production) uses exactly the same dependencies
- **Predictability**: `poetry install` is fast and deterministic
- **Audit trail**: `git log --oneline -- poetry.lock` shows exactly when and why dependencies changed
- **CI stability**: No surprises when deploying - the lock file ensures exact same environment

### Common scenarios

- **Adding a new dependency**: `poetry add <package> --group dev` then `poetry lock`
- **Minor version bump**: `poetry update <package>` then `poetry lock`
- **Major version change**: Review changes carefully, run full test suite, discuss in team if breaking changes are expected


### PostgreSQL integration

`tests/integration/test_postgresql_lifecycle.py` runs when
`PYSATL_TEST_POSTGRES_URL` is set. Use a dedicated test database and a role allowed
to create schemas. Each test creates a uniquely named schema and removes only
that schema afterward. Install the driver with `poetry install --with dev --extras postgres`.

```bash
PYSATL_TEST_POSTGRES_URL='postgresql+psycopg2://experiment:experiment@127.0.0.1:5432/experiments' \
  poetry run pytest tests/integration/test_postgresql_lifecycle.py -q
```

CI runs these tests against PostgreSQL 16, covering all experiment kinds, reuse,
overwrite, history, owned-data deletion, and conflicting-batch rollback.
Docker smoke additionally checks exclusion across two containers and lock
recovery after killing the owner. Its temporary native lock volume is removed
when the script exits.

## Build and verify a release

Use a full Git checkout with tags. CI installs the
[Poetry dynamic versioning plugin](https://github.com/mtkennerly/poetry-dynamic-versioning)
alongside Poetry. To make `poetry version` display the Git version locally,
install the plugin into Poetry once.

```bash
poetry self add 'poetry-dynamic-versioning[plugin]>=1.10.2,<2'
poetry version -s
poetry build
```

The PEP 517 backend also computes the version when building from Git without
the CLI plugin. In that case the Poetry console may display the fallback
version. Check the wheel and source archive names in `dist/`.

| Git state | Package version |
| --- | --- |
| Tag `v1.2.3` or `1.2.3` | `1.2.3` |
| Two commits after `v1.2.3` | `1.3.0.dev2` |
| Tag `v1.3.0-rc.1` | `1.3.0rc1` |

Before the first version tag, the development version is `0.1.0.devN`,
where `N` is the commit count. Choose the stable version with a Git tag.
Leave the fallback version in `pyproject.toml` unchanged. Local Docker
builds use that fallback because the build context excludes Git history.
Release images install the verified wheel. Published source distributions
retain the computed version even when unpacked outside Git.

### First publication

Before publishing the first stable GitHub release, configure a
[PyPI pending trusted publisher](https://pypi.org/manage/account/publishing/)
for project `pysatl-experiment`, owner `PySATL`, repository `pysatl-experiment`,
workflow filename `ci.yaml` and environment `pypi`. The GitHub environment
permits deployment from tags matching `*.*.*`. CI additionally requires a
stable version tag. The PyPI job uses GitHub OIDC.

Create the public Docker Hub repository `pysatl/pysatl-experiment` and grant
the publishing account write access. See the [Docker release checks](docs/docker.md#published-image-tags).
Run **PySATL CI** manually on `main` before tagging. Confirm the publisher
settings in PyPI separately. The manual run does not request a PyPI token.
