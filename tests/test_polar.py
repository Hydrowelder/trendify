"""Tests for polar plots, from `Format2D.plot_type` through both renderers and the viewer."""

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import matplotlib.pyplot as plt
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from trendify.base.pen import Pen
from trendify.base.record import RecordList
from trendify.formats.format2d import (
    AngleUnit,
    AxisScale,
    Format2D,
    PlotType,
    Rastered,
)
from trendify.generator.render import render_assets
from trendify.generator.xy_data_plotter import XYDataPlotter
from trendify.plotting.annotation import Annotation2D
from trendify.plotting.axline import AxLine, LineOrientation
from trendify.plotting.axspan import AxSpan
from trendify.plotting.figure import PlotlyFigure, SingleAxisFigure
from trendify.plotting.histogram import HistogramEntry
from trendify.plotting.point import Point2D
from trendify.plotting.scatter import Scatter2D
from trendify.plotting.shape import Rectangle, Shape2D
from trendify.plotting.trace import Trace2D
from trendify.store.record_store import RecordStore
from trendify.styling.fill import FillStyle
from trendify.styling.grid import Grid, GridTheme
from trendify.styling.interp import InterpMode
from trendify.styling.marker import Marker
from trendify.viewer.app import create_app


def _records() -> RecordList:
    tags = ["polar"]
    return [
        Format2D(
            tags=tags,
            plot_type=PlotType.POLAR,
            label_x="angle",
            label_y="range",
            lim_y=(0, 5),
            grid=Grid.from_theme(GridTheme.MATLAB),
            background_color="navy",
            text_color="white",
            axis_color="gray",
            renderer=Rastered(filetype=".png", dpi=50),
        ),
        Trace2D(tags=tags, x=np.linspace(0, 6, 30), y=np.linspace(1, 4, 30)),
        Trace2D(tags=tags, x=[0, 1, 2], y=[1, 2, 3], interp=InterpMode.HV),
        Point2D(tags=tags, x=1.0, y=2.0),
        AxLine(tags=tags, value=3, orientation=LineOrientation.HORIZONTAL),
        AxLine(tags=tags, value=1, orientation=LineOrientation.VERTICAL),
        Shape2D(
            tags=tags,
            shape=Rectangle(x0=0, x1=1, y0=3, y1=4),
            fill=FillStyle(color="#FF000040"),
        ),
        Annotation2D(tags=tags, x=2, y=3, text="note"),
        HistogramEntry(tags=tags, value=1.0),
    ]


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "trendify.db"
    with RecordStore.open(path) as store:
        store.write_run(
            tmp_path / "run",
            [
                *_records(),
                Trace2D(tags=["steps"], x=[0, 1], y=[0, 1], interp=InterpMode.HV),
                Shape2D(tags=["steps"], shape=Rectangle(x0=0, x1=1, y0=0, y1=1)),
                Annotation2D(tags=["note_only"], x=0, y=0, text="alone"),
            ],
        )
    return path


@pytest.fixture
def client(db_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path)) as test_client:
        yield test_client


def _plot(client: TestClient, tag: str, **params: Any) -> dict[str, Any]:
    response = client.get("/api/plot", params={"tag": json.dumps(tag), **params})
    assert response.status_code == 200
    return response.json()


def test_the_angle_axis_cannot_be_log() -> None:
    with pytest.raises(ValidationError, match="angle"):
        Format2D(tags=["t"], plot_type=PlotType.POLAR, scale_x=AxisScale.LOG)


@pytest.mark.parametrize("figure", [SingleAxisFigure, PlotlyFigure])
def test_a_cartesian_figure_refuses_a_polar_format(
    figure: type[SingleAxisFigure] | type[PlotlyFigure],
) -> None:
    with pytest.raises(ValueError, match="new"):
        figure.new("t").apply_format(Format2D(tags=["t"], plot_type=PlotType.POLAR))


def test_static_render_skips_histograms(
    db_path: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        render_assets(db_path, tmp_path / "out")
    assert (tmp_path / "out" / "polar.png").exists()
    assert (tmp_path / "out" / "note_only.jpg").exists()
    assert "Histograms aren't drawn on polar plots" in caplog.text


class TestViewer:
    def test_polar_tag_uses_polar_traces_and_layout(self, client: TestClient) -> None:
        body = _plot(client, "polar", show_spike=True)
        assert {trace["type"] for trace in body["data"]} == {"scatterpolar"}
        layout = body["layout"]
        assert "xaxis" not in layout and "yaxis" not in layout
        assert layout["polar"]["radialaxis"]["range"] == [0, 5]
        assert layout["polar"]["bgcolor"] == "rgba(0,0,0,0)"
        # the ray for the vertical line reaches the radial limit
        assert [0.0, 5.0] in [trace["r"] for trace in body["data"]]

    @pytest.mark.parametrize(
        ("params", "shape"), [({}, "hv"), ({"interp": "spline"}, "spline")]
    )
    def test_authored_interp_holds_until_overridden(
        self, client: TestClient, params: dict[str, str], shape: str
    ) -> None:
        body = _plot(client, "steps", **params)
        rectangle, trace = body["data"]
        assert trace["line"]["shape"] == shape
        # display settings leave overlays alone
        assert rectangle["mode"] == "lines"
        assert "shape" not in rectangle["line"]

    def test_a_tag_with_only_an_annotation_is_available(
        self, client: TestClient
    ) -> None:
        body = _plot(client, "note_only")
        assert body["available"] is True
        assert body["layout"]["annotations"][0]["text"] == "alone"


def _every_kind_of_angle(unit: AngleUnit, path: Path) -> None:
    """Saves one polar plot using every place an angle can be given, in `unit`."""

    def angle(degrees: float) -> float:
        return degrees if unit == AngleUnit.DEGREES else float(np.deg2rad(degrees))

    def angles(*degrees: float) -> np.ndarray:
        return np.array([angle(d) for d in degrees])

    tags = ["t"]
    format2d = Format2D(
        tags=tags,
        plot_type=PlotType.POLAR,
        angle_unit=unit,
        lim_x=(angle(0), angle(270)),
    )
    saf = XYDataPlotter.handle_points_and_traces(
        "t",
        points=[Point2D(tags=tags, x=angle(30), y=2)],
        traces=[
            Trace2D(tags=tags, x=angles(0, 100, 200), y=[1, 2, 3]),
            Trace2D(tags=tags, x=angles(10, 60), y=[3, 3], marker=Marker()),
            Trace2D(
                tags=tags,
                x=angles(100, 130),
                y=[3, 3],
                fill=FillStyle(),
                fill_to=1,
                interp=InterpMode.HV,
            ),
        ],
        axlines=[AxLine(tags=tags, value=angle(45), orientation="vertical")],
        scatters=[Scatter2D(tags=tags, x=angles(150, 160), y=[1, 2])],
        shapes=[
            Shape2D(
                tags=tags,
                shape=Rectangle(x0=angle(180), x1=angle(220), y0=2, y1=3),
                fill=FillStyle(),
            )
        ],
        annotations=[Annotation2D(tags=tags, x=angle(90), y=2, text="a")],
        spans=[
            AxSpan(
                tags=tags, orientation="vertical", lower=angle(230), upper=angle(260)
            )
        ],
        saf=SingleAxisFigure.new("t", format2d),
    )
    saf.apply_format(format2d)
    saf.savefig(path, dpi=60)


def test_degree_data_draws_the_same_picture_as_radians(tmp_path: Path) -> None:
    for unit in AngleUnit:
        _every_kind_of_angle(unit, tmp_path / f"{unit}.png")
    np.testing.assert_allclose(
        plt.imread(tmp_path / "degrees.png"),
        plt.imread(tmp_path / "radians.png"),
        atol=0.02,
    )


@pytest.mark.parametrize(
    ("labels", "expected"),
    [
        (AngleUnit.DEGREES, ["0°", "45°", "90°", "135°", "180°"]),
        (AngleUnit.RADIANS, ["0", "π/4", "π/2", "3π/4", "π"]),
    ],
)
def test_angle_tick_labels(labels: AngleUnit, expected: list[str]) -> None:
    format2d = Format2D(tags=["t"], plot_type=PlotType.POLAR, angle_labels=labels)
    saf = SingleAxisFigure.new("t", format2d)
    saf.apply_format(format2d)
    saf.fig.canvas.draw()
    assert [t.get_text() for t in saf.ax.get_xticklabels()][:5] == expected


def test_a_figure_made_for_radians_refuses_degrees() -> None:
    saf = SingleAxisFigure.new("t", Format2D(tags=["t"], plot_type=PlotType.POLAR))
    degrees = Format2D(tags=["t"], plot_type=PlotType.POLAR, angle_unit="degrees")
    with pytest.raises(ValueError, match="angle_unit"):
        saf.apply_format(degrees)


@pytest.mark.parametrize("unit", list(AngleUnit))
def test_plotly_takes_angles_in_either_unit(unit: AngleUnit) -> None:
    turn = 360.0 if unit == AngleUnit.DEGREES else 2 * np.pi
    format2d = Format2D(
        tags=["t"],
        plot_type=PlotType.POLAR,
        angle_unit=unit,
        angle_labels=AngleUnit.RADIANS,
        lim_x=(0, turn / 2),
    )
    pf = PlotlyFigure.new("t", format2d)
    pf.add_record(Trace2D(tags=["t"], x=[0, turn / 4], y=[1, 2]))
    pf.add_record(AxLine(tags=["t"], value=2, orientation="horizontal"))
    pf.add_record(
        AxSpan(tags=["t"], orientation="horizontal", lower=1, pen=Pen(linestyle=None))
    )
    pf.apply_format(format2d)
    traces = cast(Any, pf.fig.data)
    assert {trace.thetaunit for trace in traces} == {unit.value}
    _, circle, ring = traces
    assert max(circle.theta) == pytest.approx(turn)
    assert max(ring.theta) == pytest.approx(turn)
    assert len(ring.theta) > 300  # follows the arc in either unit
    polar = cast(Any, pf.fig.layout).polar
    assert polar.sector == pytest.approx((0, 180))
    assert polar.angularaxis.thetaunit == "radians"
