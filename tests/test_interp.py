"""Tests for line interpolation: `InterpMode.interpolate` and how `Trace2D.interp` renders."""

from typing import Any, cast

import numpy as np
import pytest

from trendify.generator.xy_data_plotter import XYDataPlotter
from trendify.plotting.figure import PlotlyFigure, SingleAxisFigure
from trendify.plotting.trace import Trace2D
from trendify.styling.interp import InterpMode
from trendify.styling.marker import Marker


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        (InterpMode.LINEAR, [(0, 0), (2, 4)]),
        (InterpMode.HV, [(0, 0), (2, 0), (2, 4)]),
        (InterpMode.VH, [(0, 0), (0, 4), (2, 4)]),
        (InterpMode.HVH, [(0, 0), (1, 0), (1, 4), (2, 4)]),
        (InterpMode.VHV, [(0, 0), (0, 2), (2, 2), (2, 4)]),
    ],
)
def test_step_vertices(mode: InterpMode, expected: list[tuple[int, int]]) -> None:
    vertices, stride = mode.interpolate([0, 2], [0, 4])
    np.testing.assert_allclose(vertices, expected)
    assert stride == len(expected) - 1


@pytest.mark.parametrize("mode", list(InterpMode))
def test_data_points_appear_at_the_stride(mode: InterpMode) -> None:
    x = [0.0, 1.0, 3.0, 4.0, 7.0]
    y = [1.0, 5.0, 2.0, 2.0, 0.0]
    vertices, stride = mode.interpolate(x, y)
    np.testing.assert_allclose(vertices[::stride], np.column_stack([x, y]))


def test_spline_is_unaffected_by_units() -> None:
    x = np.array([0.0, 1.0, 2.0, 3.0])
    y = np.array([0.0, 1.0, 0.0, 1.0])
    base, _ = InterpMode.SPLINE.interpolate(x, y)
    scaled, _ = InterpMode.SPLINE.interpolate(x * 1000, y / 1000)
    np.testing.assert_allclose(scaled, base * [1000, 1 / 1000])


def test_spline_gap_only_removes_the_segments_touching_it() -> None:
    x = np.arange(6.0)
    y = np.array([0.0, 1.0, np.nan, 1.0, 0.0, 1.0])
    vertices, stride = InterpMode.SPLINE.interpolate(x, y)
    np.testing.assert_allclose(vertices[::stride], np.column_stack([x, y]))
    assert np.isfinite(vertices[:stride]).all()
    assert np.isfinite(vertices[3 * stride :]).all()


class TestTraceInterp:
    def test_static_plot_draws_the_steps(self) -> None:
        trace = Trace2D(tags=["t"], x=[0, 1], y=[0, 1], interp=InterpMode.HV)
        saf = XYDataPlotter.handle_points_and_traces("t", [], [trace], [], [])
        [collection] = saf.ax.collections
        [path] = cast(Any, collection).get_paths()
        np.testing.assert_allclose(path.vertices, [(0, 0), (1, 0), (1, 1)])

    def test_static_markers_stay_on_the_data(self) -> None:
        trace = Trace2D(
            tags=["t"],
            x=[0, 1, 2],
            y=[0, 1, 0],
            interp=InterpMode.HVH,
            marker=Marker(),
            markevery=2,
        )
        saf = SingleAxisFigure.new(tag="t")
        trace.plot_to_ax(saf.ax)
        [line] = saf.ax.lines
        assert line.get_markevery() == 6

    @pytest.mark.parametrize(
        ("mode", "shape"), [(InterpMode.LINEAR, None), (InterpMode.VH, "vh")]
    )
    def test_plotly_line_shape(self, mode: InterpMode, shape: str | None) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.add_record(Trace2D(tags=["t"], x=[0, 1], y=[0, 1], interp=mode))
        [added] = cast(Any, pf.fig.data)
        assert added.line.shape == shape
