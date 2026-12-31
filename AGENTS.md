# For whoever works on this, person or program

- `uv sync`, then `uv run pytest`, `uv run ruff check`, `uv run ruff format`, `uv run basedpyright --level error src`.
- **Never add a file to `src/xlinx/` itself,** no `__init__.py` either. Other packages put theirs under the same name
  (`xlinx.engine` and so on), and one file there hides them. On PyPI this package is `xlinx-fx`.
- The checks hold the type checker to errors only. The code came here with about 200 warnings (`Any`, attributes without
  a type), and they are still to be worked off. Don't add to them.
- Switch the secrets check on once in each clone: `git config core.hooksPath .githooks` (it needs `gitleaks`).
- **Services in use depend on the names here.** Never change by the way: the default topic prefix `printed`, the
  names of settings, and the environment variables `LOG_LEVEL`, `LOG_FORMAT`, `LOG_JSON`.
- `xlinx.fx.logging` has the name of Python's own module on purpose: it is what one looks for. Inside the package
  `import logging` still gets Python's.
- `src/xlinx/fx/mqtt/troubles.py` says the same sentences as `protocol/troubles.json` in xlinx. Change that one first.
- What happens follows from state, never from how long ago something was. Tests don't sleep: wait for a condition.
- No address, name or password of anybody's network, in code, tests or commit messages.
- A release: merge the pull request that release-please keeps open. It has the next version, in `pyproject.toml` and
  `uv.lock`, and the changelog, from the commits: `fix:` is a patch, `feat:` a minor version, and before 1.0 a breaking
  change is a minor version too. Don't change the version by hand. A version that is on PyPI can't be replaced.
