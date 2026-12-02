"""Tests for the BasePlot class."""

import matplotlib
import matplotlib.pyplot as plt
import pandas as pd
import pytest

from plotify.base import BasePlot
from plotify.categorical import BarPlot


@pytest.fixture
def restore_interactive_mode():
    was_interactive = matplotlib.is_interactive()
    yield
    plt.interactive(was_interactive)


def _bar_plot():
    return BarPlot(pd.DataFrame({"cat": ["A", "B"], "val": [1, 2]}), x="cat", y="val")


def test_invalid_backend_raises():
    """BasePlot should reject unknown backend strings in __init__."""
    with pytest.raises(ValueError):
        BasePlot(backend="ggplot")


def test_unsupported_subclass_backend_raises():
    """A subclass that narrows SUPPORTED_BACKENDS should reject excluded ones."""

    class SeabornOnly(BasePlot):
        SUPPORTED_BACKENDS = ("seaborn",)

    with pytest.raises(ValueError):
        SeabornOnly(backend="plotly")


def test_default_backend_is_seaborn():
    """Default backend matches the original numerical.py behaviour."""
    bp = BasePlot()
    assert bp._backend == "seaborn"


def test_save_without_fig_raises_for_plotly():
    """save_plot on the Plotly backend should complain if _fig was never populated."""
    bp = BasePlot(backend="plotly")
    with pytest.raises(RuntimeError):
        bp._save_plotly("x.html", (10, 6))


@pytest.mark.parametrize("interactive", [False, True], ids=["off", "on"])
def test_plotting_keeps_interactive_mode(interactive, restore_interactive_mode):
    """Drawing a chart must not change Matplotlib's interactive mode."""
    plt.interactive(interactive)
    _bar_plot()
    assert matplotlib.is_interactive() is interactive


@pytest.mark.parametrize(
    "interactive",
    [
        pytest.param(
            False,
            id="off",
            marks=pytest.mark.xfail(
                strict=True,
                reason="save_plot calls plt.ion(), switching interactive mode on "
                "for the whole session",
            ),
        ),
        pytest.param(True, id="on"),
    ],
)
def test_save_plot_keeps_interactive_mode(interactive, tmp_path, restore_interactive_mode):
    """Saving a chart must not change Matplotlib's interactive mode."""
    plot = _bar_plot()
    plt.interactive(interactive)
    plot.save_plot("bar.png", folder=str(tmp_path))
    assert matplotlib.is_interactive() is interactive
