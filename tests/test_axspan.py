"""Tests for `AxSpan`, shading that runs to the edge of a plot, and equal axis scaling."""

import json
import logging
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from trendify.base.pen import Pen
from trendify.formats.format2d import AxisScale, Format2D, PlotType
from trendify.generator.render import render_assets
from trendify.generator.xy_data_plotter import XYDataPlotter
from trendify.plotting.axline import AxLine, LineOrientation
from trendify.plotting.axspan import AxSpan
from trendify.plotting.figure import PlotlyFigure, SingleAxisFigure
from trendify.plotting.histogram import HistogramEntry
from trendify.plotting.trace import Trace2D
from trendify.store.record_store import RecordStore
from trendify.styling.fill import FillDirection, FillStyle
from trendify.viewer.app import create_app


def _span(**kwargs: Any) -> AxSpan:
    fields: dict[str, Any] = {"tags": ["t"], "orientation": "horizontal"}
    return AxSpan(**(fields | kwargs))


def _extent_of_patch(saf: SingleAxisFigure) -> tuple[float, float, float, float]:
    saf.fig.canvas.draw()
    [patch] = saf.ax.patches
    x, y = np.asarray(patch.get_path().vertices).T
    return float(x.min()), float(x.max()), float(y.min()), float(y.max())


def test_a_span_needs_a_bound_and_orders_two() -> None:
    with pytest.raises(ValidationError, match="bound"):
        _span()
    span = _span(lower=3, upper=1)
    assert (span.lower, span.upper) == (1, 3)


class TestStatic:
    @pytest.mark.parametrize("orientation", list(LineOrientation))
    def test_an_open_side_follows_limits_set_after_drawing(
        self, orientation: LineOrientation
    ) -> None:
        saf = SingleAxisFigure.new(tag="t")
        saf.ax.plot([0, 10], [0, 10])
        _span(orientation=orientation, lower=4).plot_to_ax(saf.ax)
        saf.ax.set_xlim(-5, 50)
        saf.ax.set_ylim(-5, 50)
        expected = (-5, 50, 4, 50)
        if orientation == LineOrientation.VERTICAL:
            expected = (4, 50, -5, 50)
        assert _extent_of_patch(saf) == pytest.approx(expected)

    def test_only_bounds_count_toward_autoscaling(self) -> None:
        saf = SingleAxisFigure.new(tag="t")
        _span(lower=20, upper=30).plot_to_ax(saf.ax)
        saf.ax.plot([0, 1], [0, 1])
        low, high = saf.ax.get_ylim()
        assert low < 0 and 30 < high < 35
        assert saf.ax.get_xlim() == pytest.approx((-0.05, 1.05))

    def test_one_legend_entry_even_with_edge_lines(self) -> None:
        span = _span(lower=1, upper=2, pen=Pen(label="spec", color="g"))
        saf = XYDataPlotter.handle_points_and_traces("t", [], [], [], [], spans=[span])
        assert saf.ax.get_legend_handles_labels()[1] == ["spec"]
        assert len(saf.ax.lines) == 2

    @pytest.mark.parametrize(
        ("direction", "expected"),
        [
            (FillDirection.UP, (1, 2, 1, 9)),
            (FillDirection.DOWN, (1, 2, -9, 3)),
            (FillDirection.LEFT, (-9, 2, 1, 3)),
            (FillDirection.RIGHT, (1, 9, 1, 3)),
        ],
    )
    def test_trace_shading_runs_to_the_edge(
        self, direction: FillDirection, expected: tuple[int, int, int, int]
    ) -> None:
        trace = Trace2D(
            tags=["t"], x=[1, 2], y=[1, 3], fill=FillStyle(), fill_to=direction
        )
        saf = SingleAxisFigure.new(tag="t")
        trace.plot_to_ax(saf.ax)
        sideways = direction in (FillDirection.LEFT, FillDirection.RIGHT)
        saf.ax.set_xlim(*((-9, 9) if sideways else (0, 4)))
        saf.ax.set_ylim(*((0, 4) if sideways else (-9, 9)))
        assert _extent_of_patch(saf) == pytest.approx(expected)

    def test_polar_ring_follows_the_arc(self, tmp_path: Path) -> None:
        format2d = Format2D(tags=["t"], plot_type=PlotType.POLAR)
        saf = SingleAxisFigure.new(tag="t", format2d=format2d)
        _span(lower=1, upper=2).plot_to_ax(saf.ax)
        saf.fig.canvas.draw()
        [patch] = saf.ax.patches
        assert len(np.asarray(patch.get_path().vertices)) > 300
        assert saf.ax.get_ylim()[1] >= 2


def test_a_fill_direction_survives_the_store(tmp_path: Path) -> None:
    record = Trace2D(tags=["t"], x=[0, 1], y=[0, 1], fill=FillStyle(), fill_to="up")
    with RecordStore.open(tmp_path / "t.db") as store:
        store.write_run(tmp_path / "run", [record])
        [loaded] = store.get_records_of_type(Trace2D, tag="t")
    assert loaded.fill_to is FillDirection.UP


class TestPlotly:
    def test_closed_span_is_a_shape_across_the_plot(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.add_record(_span(lower=1, upper=2, pen=Pen(label="spec", linestyle=None)))
        [shape] = cast(Any, pf.fig.layout).shapes
        assert (shape.xref, shape.yref) == ("x domain", "y")
        assert (shape.y0, shape.y1, shape.showlegend) == (1, 2, True)
        assert cast(Any, pf.fig.layout).yaxis.autorangeoptions.clipmax is None

    def test_open_span_reaches_far_but_autorange_stays_on_the_data(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.add_record(Trace2D(tags=["t"], x=[0, 1], y=[0, 10]))
        pf.add_record(_span(lower=8, pen=Pen(linestyle=None)))
        layout = cast(Any, pf.fig.layout)
        [shape] = layout.shapes
        assert shape.y1 > 500
        limits = layout.yaxis.autorangeoptions
        assert (limits.clipmin, limits.clipmax) == pytest.approx((-0.6, 10.6))

    def test_open_shading_reaches_far_in_its_direction(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.add_record(
            Trace2D(tags=["t"], x=[0, 10], y=[0, 1], fill=FillStyle(), fill_to="left")
        )
        fill, _ = cast(Any, pf.fig.data)
        assert min(fill.x) < -500
        limits = cast(Any, pf.fig.layout).xaxis.autorangeoptions
        assert (limits.clipmin, limits.clipmax) == pytest.approx((-0.6, 10.6))

    def test_histogram_bars_are_not_cut_off_by_an_open_span(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        for value in range(20):
            pf.add_record(HistogramEntry(tags=["t"], value=value % 3))
        pf.add_record(_span(orientation="vertical", lower=1))
        pf.add_record(_span(lower=5))
        assert cast(Any, pf.fig.layout).yaxis.autorangeoptions.clipmax >= 20

    def test_axline_label_on_a_log_axis_is_a_power_of_ten(self) -> None:
        format2d = Format2D(tags=["t"], scale_x=AxisScale.LOG, scale_y=AxisScale.LOG)
        pf = PlotlyFigure.new(tag="t", format2d=format2d)
        for orientation in LineOrientation:
            pf.add_record(
                AxLine(
                    tags=["t"],
                    value=100,
                    orientation=orientation,
                    pen=Pen(label=str(orientation)),
                )
            )
        pf.apply_format(format2d)
        horizontal, vertical = cast(Any, pf.fig.layout).annotations
        # only the data coordinate is converted, not the one relative to the plot area
        assert (horizontal.x, horizontal.y) == (1.0, 2)
        assert (vertical.x, vertical.y) == (2, 1.0)

    def test_a_label_a_log_axis_has_no_place_for_is_hidden(self) -> None:
        format2d = Format2D(tags=["t"], scale_y=AxisScale.LOG)
        pf = PlotlyFigure.new(tag="t", format2d=format2d)
        pf.add_record(
            AxLine(tags=["t"], value=0, orientation="horizontal", pen=Pen(label="a"))
        )
        pf.apply_format(format2d)
        assert cast(Any, pf.fig.layout).annotations[0].visible is False

    def test_an_unlabelled_axline_adds_no_text(self) -> None:
        pf = PlotlyFigure.new(tag="t")
        for orientation in LineOrientation:
            pf.add_record(AxLine(tags=["t"], value=1, orientation=orientation))
        assert not cast(Any, pf.fig.layout).annotations


class TestViewer:
    @pytest.fixture
    def db_path(self, tmp_path: Path) -> Path:
        path = tmp_path / "trendify.db"
        polar = Format2D(tags=["polar"], plot_type=PlotType.POLAR)
        with RecordStore.open(path) as store:
            store.write_run(
                tmp_path / "run",
                [
                    AxSpan(tags=["only"], orientation="vertical", lower=40, upper=60),
                    polar,
                    Trace2D(tags=["polar"], x=[0, 1, 2], y=[1, 2, 3]),
                    AxSpan(tags=["polar"], orientation="horizontal", lower=2),
                ],
            )
        return path

    def test_a_tag_with_only_a_span_gets_axes_covering_it(self, db_path: Path) -> None:
        with TestClient(create_app(db_path)) as client:
            body = client.get("/api/plot", params={"tag": json.dumps("only")}).json()
        assert body["available"] is True
        [anchor] = body["data"]
        assert anchor["x"] == [40, 60] and anchor["marker"]["opacity"] == 0
        assert len(body["layout"]["shapes"]) == 3  # the band and its two edges

    def test_polar_span_sits_behind_the_data(self, db_path: Path) -> None:
        with TestClient(create_app(db_path)) as client:
            body = client.get("/api/plot", params={"tag": json.dumps("polar")}).json()
        band, edge, data = body["data"]
        assert band["fill"] == "toself" and max(band["r"]) == 3
        assert edge["meta"] == "trendify:overlay"
        assert data["r"] == [1, 2, 3]

    def test_static_render_of_both(self, db_path: Path, tmp_path: Path) -> None:
        render_assets(db_path, tmp_path / "out")
        assert {p.stem for p in (tmp_path / "out").iterdir()} == {"only", "polar"}


class TestEqualAspect:
    @pytest.mark.parametrize(
        "limits", [{}, {"lim_x": (0, 100), "lim_y": (0, 10)}], ids=["auto", "fixed"]
    )
    def test_a_unit_is_the_same_length_on_both_axes(
        self, limits: dict[str, Any], caplog: pytest.LogCaptureFixture
    ) -> None:
        saf = SingleAxisFigure.new(tag="t")
        saf.ax.plot([0, 100], [0, 10])
        saf.apply_format(Format2D(tags=["t"], equal_aspect=True, **limits))
        with caplog.at_level(logging.WARNING):
            saf.fig.canvas.draw()
        assert "Ignoring fixed" not in caplog.text
        origin, x_unit, y_unit = saf.ax.transData.transform([(0, 0), (1, 0), (0, 1)])
        assert np.linalg.norm(x_unit - origin) == pytest.approx(
            np.linalg.norm(y_unit - origin), rel=0.02
        )
        if limits:
            assert saf.ax.get_xlim() == (0, 100) and saf.ax.get_ylim() == (0, 10)

    @pytest.mark.parametrize(
        ("limits", "constrain"), [({}, None), ({"lim_x": (0, 1)}, "domain")]
    )
    def test_plotly_anchors_y_to_x(
        self, limits: dict[str, Any], constrain: str | None
    ) -> None:
        pf = PlotlyFigure.new(tag="t")
        pf.apply_format(Format2D(tags=["t"], equal_aspect=True, **limits))
        yaxis = cast(Any, pf.fig.layout).yaxis
        assert (yaxis.scaleanchor, yaxis.scaleratio) == ("x", 1)
        assert yaxis.constrain == constrain

    @pytest.mark.parametrize(
        "other", [{"plot_type": "polar"}, {"scale_x": "log"}], ids=["polar", "mixed"]
    )
    def test_rejected_where_it_cannot_apply(self, other: dict[str, Any]) -> None:
        with pytest.raises(ValidationError, match="equal_aspect"):
            Format2D(tags=["t"], equal_aspect=True, **other)


def test_a_hidden_legend_stays_hidden_in_saved_images() -> None:
    saf = SingleAxisFigure.new(tag="t")
    saf.ax.plot([0, 1], [0, 1], label="a")
    saf.apply_format(
        Format2D.model_validate({"tags": ["t"], "legend": {"visible": False}})
    )
    assert saf.ax.get_legend() is None
