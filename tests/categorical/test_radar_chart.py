"""Tests for RadarChart across both backends."""

import os

import pandas as pd
import pytest

from plotify.categorical import RadarChart


@pytest.fixture
def radar_df():
    return pd.DataFrame(
        {
            "person": ["Alice", "Bob"],
            "strength": [7, 5],
            "speed": [6, 8],
            "stamina": [5, 7],
            "agility": [8, 6],
        }
    )


@pytest.mark.parametrize("backend,ext", [("seaborn", "png"), ("plotly", "html")])
def test_radar_chart(radar_df, tmp_path, backend, ext):
    plot = RadarChart(
        radar_df,
        categories=["strength", "speed", "stamina", "agility"],
        group_col="person",
        backend=backend,
    )
    out = plot.save_plot(f"radar.{ext}", folder=str(tmp_path))
    assert os.path.exists(out) and os.path.getsize(out) > 0


def test_spider_chart_alias_is_radar_chart():
    """SpiderChart is exported as an alias for RadarChart."""
    from plotify.categorical import RadarChart as _Radar
    from plotify.categorical import SpiderChart

    assert SpiderChart is _Radar


def test_long_category_names_fit_in_a_single_column_plotly_chart(tmp_path, request):
    """Plotly's automargin ignores angular labels, so Plotify sizes the margins for them."""
    from tests.test_contract import _ink_at_the_edge

    request.getfixturevalue("kaleido_server")
    skills = pd.DataFrame(
        {
            "name": ["Alice", "Bob"],
            "communication": [7, 5],
            "teamwork": [6, 8],
            "leadership": [8, 4],
            "problem solving": [5, 7],
            "creativity": [9, 6],
        }
    )
    plot = RadarChart(
        skills,
        categories=list(skills.columns[1:]),
        group_col="name",
        title="Skills",
        backend="plotly",
    )
    out = plot.save_plot("radar.png", folder=str(tmp_path), size=(3.5, 2.625), dpi=100)
    assert _ink_at_the_edge(out) == 0
    margin = plot.fig.layout.margin
    assert margin.l + margin.r < 0.75 * 350, "the circle has no room left"


def test_plotly_legend_goes_below_the_chart(radar_df):
    plot = RadarChart(radar_df, categories=["strength", "speed", "stamina", "agility"], group_col="person", backend="plotly")
    legend = plot.fig.layout.legend
    assert legend.orientation == "h"
    assert (legend.yref, legend.y, legend.yanchor) == ("container", 0, "bottom")
