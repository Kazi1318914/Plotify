# Contributing to Plotify

Thanks for your interest! Plotify is a small project and any improvement —
docs, bug fixes, new chart types — is welcome.

## Local setup

```bash
git clone https://github.com/Kazi1318914/Plotify.git
cd Plotify
poetry install --with dev --extras full
```

`--extras full` pulls in the optional `geopandas` dependency used by
`ChoroplethMap`'s seaborn backend. Skip it if you don't need geopandas.

## Run the tests

```bash
poetry run pytest
```

The suite takes well under a minute. The Plotly image-export tests need
Google Chrome (run `plotly_get_chrome` once if it isn't installed), and the
map exports fetch map tiles over the network.

`tests/test_contract.py` runs every chart class on every backend and file
format. Tests marked `xfail(strict=True)` cover known bugs. They are expected
to fail, and the run fails once a bug is fixed, so remove the marker in the
same change as the fix.

## Regenerate the demo notebooks

The notebooks under `notebooks/` are **generated** from
[`scripts/build_notebooks.py`](scripts/build_notebooks.py) — please don't
hand-edit the `.ipynb` files. After changing an API or a chart class,
install the notebook tools once, then rebuild and re-execute in one step:

```bash
poetry install --with dev,notebooks --extras full
poetry run python scripts/build_notebooks.py --execute
```

The `--execute` flag runs each notebook via `jupyter nbconvert` so the
rendered outputs are embedded in the committed `.ipynb` files.

## Adding a new chart class

1. Pick the right subpackage (`numerical`, `categorical`, `num_cat`,
   `timeseries`, `network`, or `maps`).
2. Create a new file with one class that subclasses
   [`plotify.base.BasePlot`](plotify/base.py).
3. Implement `_plot_seaborn` and `_plot_plotly`. If only one backend is
   feasible, narrow `SUPPORTED_BACKENDS` at class level — the base class
   will reject unsupported backends with a clear `ValueError`.
4. Re-export the class from the subpackage's `__init__.py` and from
   [`plotify/__init__.py`](plotify/__init__.py).
5. Register the class in `CASES` in
   [`tests/test_contract.py`](tests/test_contract.py) with minimal valid
   inputs. If it supports Plotly, add the traces it draws to `PLOTLY_TRACES`.
   If it is drawn from x and y columns, add its axis labels to `AXIS_LABELS`.
   `test_every_chart_class_has_a_case` fails until the class is registered.
   Add any chart-specific tests under `tests/<subpackage>/`.
6. Add a section to the relevant notebook builder in
   `scripts/build_notebooks.py` and regenerate.
7. If the chart fits an existing `auto`/`suggest` rule, extend
   [`plotify/auto.py`](plotify/auto.py).

## Code style

* PEP 8, four-space indents.
* Docstrings open with `"""This is used to create …"""` and use a
  numpy-style `Parameters`/`Returns` block — see existing classes for the
  pattern.
* Comment the *why*, not the *what*. Explain non-obvious tricks (e.g.
  the orientation flip for Plotly dendrograms in
  [`plotify/categorical/dendrogram.py`](plotify/categorical/dendrogram.py)),
  not what `sns.boxplot` does.

## Pull requests

* One logical change per PR — keep diffs small.
* Run `poetry run pytest` before opening the PR.
* If you touched the API or a chart class, regenerate the notebooks and
  commit the updated outputs.
* Add a brief entry under `## [Unreleased]` in
  [`CHANGELOG.md`](CHANGELOG.md).

## Releasing (maintainers)

1. In a pull request, set the new version in both `pyproject.toml` and
   `plotify/__init__.py` (`tests/test_version.py` checks they match), and turn
   `## [Unreleased]` in `CHANGELOG.md` into `## [X.Y.Z] - YYYY-MM-DD`.
2. After it is merged, publish a GitHub release whose tag is `vX.Y.Z`, on the
   merge commit, with that CHANGELOG section as its notes.
3. The release starts `.github/workflows/publish.yml`. It checks that the tag
   matches the version, builds and checks the package, and then waits for a
   maintainer to approve the upload under the run's "Review deployments"
   button. PyPI accepts the upload through Trusted Publishing, so no token is
   needed.

That's it — thanks for contributing!
