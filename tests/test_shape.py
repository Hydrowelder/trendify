"""Tests for `Shape2D` and its geometries."""

from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
from matplotlib.colors import to_rgba
from pydantic import ValidationError

from trendify.base.pen import Pen
from trendify.generator.xy_data_plotter import XYDataPlotter
from trendify.plotting.figure import OVERLAY_META, PlotlyFigure
from trendify.plotting.shape import (
    Circle,
    Ellipse,
    Polygon,
    Rectangle,
    Shape,
    Shape2D,
)
from trendify.store.record_store import RecordStore
from trendify.styling.fill import FillStyle

GEOMETRIES: list[Shape] = [
    Rectangle(x0=1, x1=3, y0=2, y1=6),
    Circle(x=2, y=4, radius=1),
    Ellipse(x=2, y=4, width=4, height=2, angle=90),
    Polygon(x=np.array([1.0, 3.0, 2.0]), y=np.array([3.0, 3.0, 5.0])),
]
BOUNDS = [(1, 3, 2, 6), (1, 3, 3, 5), (1, 3, 2, 6), (1, 3, 3, 5)]


@pytest.mark.parametrize(("geometry", "bounds"), zip(GEOMETRIES, BOUNDS))
def test_outline_is_closed_and_spans_the_geometry(
    geometry: Shape, bounds: tuple[int, int, int, int]
) -> None:
    x, y = geometry.vertices().T
    np.testing.assert_allclose((x.min(), x.max(), y.min(), y.max()), bounds, atol=1e-9)
    np.testing.assert_allclose((x[0], y[0]), (x[-1], y[-1]), atol=1e-9)


@pytest.mark.parametrize("geometry", GEOMETRIES)
def test_the_geometry_survives_the_store(geometry: Shape, tmp_path: Path) -> None:
    record = Shape2D(tags=["t"], shape=geometry, fill=FillStyle(color="#FF000040"))
    with RecordStore.open(tmp_path / "t.db") as store:
        store.write_run(tmp_path / "run", [record])
        [loaded] = store.get_records_of_type(Shape2D, tag="t")
    assert type(loaded.shape) is type(geometry)
    np.testing.assert_allclose(loaded.shape.vertices(), geometry.vertices())


@pytest.mark.parametrize(
    "shape",
    [
        {"type": "hexagon"},
        {"type": "circle", "x": 0, "y": 0, "radius": 0},
        {"type": "polygon", "x": [0, 1], "y": [0, 1]},
        {"type": "polygon", "x": [0, 1, 2], "y": [0, 1]},
    ],
)
def test_invalid_geometry_is_rejected(shape: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Shape2D.model_validate({"tags": ["t"], "shape": shape})


class TestRendering:
    def _shape(self, **kwargs: Any) -> Shape2D:
        return Shape2D(
            tags=["t"],
            shape=Rectangle(x0=1, x1=3, y0=2, y1=6),
            pen=Pen(color="blue", label="limits"),
            **kwargs,
        )

    def test_static_patch_colors_and_autoscaling(self) -> None:
        saf = XYDataPlotter.handle_points_and_traces(
            "t", [], [], [], [], shapes=[self._shape(fill=FillStyle(color="#FF000040"))]
        )
        [patch] = saf.ax.patches
        assert patch.get_facecolor() == pytest.approx(to_rgba("#FF000040"))
        assert patch.get_edgecolor() == pytest.approx(to_rgba("blue"))
        assert saf.ax.get_xlim()[0] <= 1 and saf.ax.get_ylim()[1] >= 6
        assert saf.ax.get_legend_handles_labels()[1] == ["limits"]

    def test_static_shape_can_be_unfilled_and_without_an_outline(self) -> None:
        saf = XYDataPlotter.handle_points_and_traces(
            "t",
            [],
            [],
            [],
            [],
            shapes=[
                Shape2D(tags=["t"], shape=GEOMETRIES[0]),
                Shape2D(tags=["t"], shape=GEOMETRIES[1], pen=Pen(linestyle=None)),
            ],
        )
        unfilled, no_outline = saf.ax.patches
        assert to_rgba(unfilled.get_facecolor())[3] == 0
        assert to_rgba(no_outline.get_edgecolor())[3] == 0

    def test_plotly_filled_trace_is_an_overlay(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.add_record(self._shape(fill=FillStyle(color="#FF000040")))
        pf.add_record(self._shape(fill=FillStyle(color="#FF000040")))
        first, second = cast(Any, pf.fig.data)
        assert first.fill == "toself"
        assert first.fillcolor.startswith("rgba(255, 0, 0, 0.25")
        assert (first.showlegend, second.showlegend) == (True, False)
        assert first.meta == OVERLAY_META
        assert pf.overlay_traces == {0, 1}

    def test_plotly_shape_with_metadata_can_be_filtered(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.add_record(self._shape(metadata={"run": "3"}))
        [added] = cast(Any, pf.fig.data)
        assert added.meta == {"run": "3"}
        assert added.fill == "none"
