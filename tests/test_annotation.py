"""Tests for `Annotation2D`."""

from typing import Any, cast

import pytest
from matplotlib.colors import to_rgba
from matplotlib.text import Annotation
from pydantic import ValidationError

from trendify.formats.format2d import AxisScale, Format2D
from trendify.generator.xy_data_plotter import XYDataPlotter
from trendify.plotting.annotation import Annotation2D
from trendify.plotting.figure import PlotlyFigure


def test_an_arrow_needs_an_offset() -> None:
    with pytest.raises(ValidationError, match="offset"):
        Annotation2D(tags=["t"], x=0, y=0, text="a", arrow=True)


def test_static_text_keeps_its_anchor_in_view_and_follows_text_color() -> None:
    inherits = Annotation2D(
        tags=["t"], x=10, y=20, text="peak", offset=(15, 15), arrow=True
    )
    own = Annotation2D(tags=["t"], x=0, y=0, text="start", color="red")
    saf = XYDataPlotter.handle_points_and_traces(
        "t", [], [], [], [], annotations=[inherits, own]
    )
    saf.apply_format(Format2D(tags=["t"], text_color="blue"))
    first, second = cast("list[Annotation]", saf.ax.texts)

    assert saf.ax.get_xlim()[1] >= 10 and saf.ax.get_ylim()[1] >= 20
    assert to_rgba(first.get_color()) == to_rgba("blue")
    assert first.arrow_patch is not None
    assert first.arrow_patch.get_edgecolor() == to_rgba("blue")
    assert to_rgba(second.get_color()) == to_rgba("red")


def test_plotly_arrow_offset_points_up_for_positive_values() -> None:
    pf = PlotlyFigure.new(tag="t")
    pf.add_record(
        Annotation2D(
            tags=["t"], x=1, y=2, text="a\nb", offset=(10, 30), arrow=True, ha="left"
        )
    )
    [added] = cast(Any, pf.fig.layout).annotations
    assert (added.x, added.y, added.ax, added.ay) == (1, 2, 10, -30)
    assert (added.text, added.xanchor, added.showarrow) == ("a<br>b", "left", True)


def test_plotly_position_on_log_axes_is_a_power_of_ten() -> None:
    format2d = Format2D(tags=["t"], scale_x=AxisScale.LOG, scale_y=AxisScale.LINEAR)
    pf = PlotlyFigure.new(tag="t", format2d=format2d)
    pf.add_record(Annotation2D(tags=["t"], x=1000, y=5, text="a", offset=(0, 8)))
    pf.apply_format(format2d)
    [added] = cast(Any, pf.fig.layout).annotations
    assert (added.x, added.y, added.yshift) == (3, 5, 8)
