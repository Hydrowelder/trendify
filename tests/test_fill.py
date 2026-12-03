"""Tests for `FillStyle` and the shaded region of a `Trace2D`."""

import json
import re
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
from fastapi.testclient import TestClient
from matplotlib.colors import to_rgba
from pydantic import ValidationError

from trendify.base.pen import Pen
from trendify.formats.format2d import AxisScale, Format2D, PlotType
from trendify.generator.xy_data_plotter import XYDataPlotter
from trendify.plotting.axspan import AxSpan
from trendify.plotting.figure import PlotlyFigure, SingleAxisFigure
from trendify.plotting.shape import Rectangle, Shape2D
from trendify.plotting.trace import Trace2D
from trendify.store.record_store import RecordStore
from trendify.styling.fill import FillStyle, HatchStyle
from trendify.styling.interp import InterpMode
from trendify.viewer.app import create_app


def _trace(**kwargs: Any) -> Trace2D:
    fields: dict[str, Any] = {
        "tags": ["t"],
        "x": [0, 1, 2],
        "y": [1, 3, 2],
        "pen": Pen(color="red", label="a"),
        "fill": FillStyle(),
    }
    return Trace2D(**(fields | kwargs))


class TestOutlines:
    def test_down_to_a_constant(self) -> None:
        [outline] = _trace(fill_to=-1).fill_outlines()
        np.testing.assert_allclose(
            outline, [(0, 1), (1, 3), (2, 2), (2, -1), (1, -1), (0, -1), (0, 1)]
        )

    def test_between_two_curves_following_the_interpolation(self) -> None:
        [outline] = _trace(
            x=[0, 1], y=[5, 6], fill_to=[1, 2], interp=InterpMode.HV
        ).fill_outlines()
        np.testing.assert_allclose(
            outline, [(0, 5), (1, 5), (1, 6), (1, 2), (1, 1), (0, 1), (0, 5)]
        )

    def test_a_gap_splits_the_shading(self) -> None:
        trace = _trace(x=[0, 1, 2, 3, 4], y=[1, 1, np.nan, 1, 1])
        assert len(trace.fill_outlines()) == 2

    def test_one_baseline_value_per_x(self) -> None:
        with pytest.raises(ValidationError, match="fill_to"):
            _trace(fill_to=[0, 0])


@pytest.mark.parametrize("fill_to", [0.5, np.array([0.0, 1.0, 0.0])])
def test_survives_the_store(fill_to: float | np.ndarray, tmp_path: Path) -> None:
    record = _trace(fill_to=fill_to, fill=FillStyle(hatch=HatchStyle.BACK_DIAGONAL))
    with RecordStore.open(tmp_path / "t.db") as store:
        store.write_run(tmp_path / "run", [record])
        [loaded] = store.get_records_of_type(Trace2D, tag="t")
    assert loaded.fill == record.fill
    np.testing.assert_allclose(np.asarray(loaded.fill_to, dtype=float), fill_to)


class TestStatic:
    def test_default_fill_is_a_tint_of_the_line_under_one_legend_entry(self) -> None:
        saf = XYDataPlotter.handle_points_and_traces("t", [], [_trace()], [], [])
        [patch] = saf.ax.patches
        assert patch.get_facecolor() == pytest.approx(to_rgba("red", 0.25))
        assert saf.ax.get_legend_handles_labels()[1] == ["a"]
        assert saf.ax.get_ylim()[0] <= 0  # the shading counts toward autoscaling

    def test_a_band_without_a_line_takes_the_legend_entry(self) -> None:
        band = _trace(pen=Pen(linestyle=None, label="band"), fill_to=[0, 1, 0])
        saf = XYDataPlotter.handle_points_and_traces("t", [], [band], [], [])
        assert not saf.ax.collections
        assert saf.ax.get_legend_handles_labels()[0] == list(saf.ax.patches)

    def test_hatched_shape(self) -> None:
        shape = Shape2D(
            tags=["t"],
            shape=Rectangle(x0=0, x1=1, y0=0, y1=1),
            pen=Pen(linestyle=None),
            fill=FillStyle(
                color="none", hatch=HatchStyle.CROSS, hatch_color="b", hatch_density=3
            ),
        )
        saf = XYDataPlotter.handle_points_and_traces(
            "t", [], [], [], [], shapes=[shape]
        )
        [patch] = saf.ax.patches
        assert patch.get_hatch() == "xxx"
        assert to_rgba(patch.get_facecolor())[3] == 0
        assert to_rgba(patch.get_hatchcolor()) == to_rgba("b")


class TestPlotly:
    def test_fill_sits_under_its_line_and_shares_its_legend_entry(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.add_record(_trace(fill=FillStyle(hatch=HatchStyle.DOTS)))
        fill, line = cast(Any, pf.fig.data)
        assert fill.fill == "toself"
        assert fill.fillpattern.shape == "."
        assert fill.zorder < line.zorder
        assert fill.legendgroup == line.legendgroup
        assert (fill.showlegend, line.showlegend) == (False, True)
        assert pf.fixed_traces == {0} and not pf.overlay_traces

    def test_a_log_axis_shades_down_to_the_lowest_data(self) -> None:
        format2d = Format2D(tags=["t"], scale_y=AxisScale.LOG)
        pf = PlotlyFigure.new(tag="t", format2d=format2d)
        pf.add_record(_trace(y=[10, 100, 1000]))
        assert min(cast(Any, pf.fig.data)[0].y) == 10

    def test_a_pattern_on_a_clear_fill_is_tinted_on_polar(self) -> None:
        format2d = Format2D(tags=["t"], plot_type=PlotType.POLAR)
        pf = PlotlyFigure.new(tag="t", format2d=format2d)
        pf.add_record(_trace(fill=FillStyle(color="none", hatch=HatchStyle.GRID)))
        assert cast(Any, pf.fig.data)[0].fillcolor == "rgba(255, 0, 0, 0.25)"


def test_viewer_settings_keep_the_shading_on_the_line(tmp_path: Path) -> None:
    path = tmp_path / "t.db"
    x = np.arange(100.0)
    with RecordStore.open(path) as store:
        store.write_run(tmp_path / "run", [_trace(x=x, y=x, fill_to=-x)])
    with TestClient(create_app(path)) as client:
        body = client.get(
            "/api/plot",
            params={
                "tag": json.dumps("t"),
                "interp": "hv",
                "max_points": 10,
                "line_mode": "markers",
            },
        ).json()
    fill, line = body["data"]
    assert fill["mode"] == "lines" and line["mode"] == "markers"
    assert len(line["x"]) <= 10
    # upper and lower edges as steps through the kept points, plus the closing vertex
    assert len(fill["x"]) == 2 * (2 * len(line["x"]) - 1) + 1


@pytest.mark.parametrize(
    "record",
    [
        _trace(
            fill=FillStyle(hatch=HatchStyle.DIAGONAL),
            pen=Pen(label="a", linestyle=None),  # a band, so the legend shows the fill
        ),
        Shape2D(
            tags=["t"],
            shape=Rectangle(x0=0, x1=1, y0=0, y1=1),
            pen=Pen(label="a"),
            fill=FillStyle(hatch=HatchStyle.DIAGONAL),
        ),
        AxSpan(
            tags=["t"],
            orientation="horizontal",
            lower=1,
            pen=Pen(label="a"),
            fill=FillStyle(hatch=HatchStyle.DIAGONAL),
        ),
    ],
    ids=["trace", "shape", "span"],
)
def test_a_translucent_hatch_stays_visible_in_svg(
    record: Trace2D | Shape2D | AxSpan, tmp_path: Path
) -> None:
    saf = SingleAxisFigure.new(tag="t")
    record.plot_to_ax(saf.ax)
    saf.apply_format(Format2D(tags=["t"]))
    saf.savefig(tmp_path / "out.svg")
    svg = (tmp_path / "out.svg").read_text()

    backgrounds = re.findall(r"<pattern [^>]*>\s*<rect [^>]*fill=\"([^\"]+)\"", svg)
    hatched = re.findall(r"style=\"(fill: url\(#h\w+\)[^\"]*)\"", svg)
    # A solid background in the pattern, faded along with it, would hide the hatch.
    assert backgrounds and set(backgrounds) == {"none"}
    assert len(hatched) == 2  # on the plot, and in the legend swatch
    assert not any("fill-opacity" in style for style in hatched)
    # the translucent color is still painted, under each of them
    assert len(re.findall(r"fill-opacity: 0.25", svg)) >= 2
