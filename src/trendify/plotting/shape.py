"""
`Shape2D`: a filled and/or outlined region drawn on a plot, such as a limit box or a target
circle. Its geometry is picked from the `Shape` discriminated union.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from itertools import pairwise
from typing import TYPE_CHECKING, Annotated, Literal

import numpy as np
from matplotlib.colors import to_rgba
from matplotlib.patches import Polygon as PolygonPatch
from pydantic import BaseModel, ConfigDict, Field, model_validator

from trendify.base.pen import Pen
from trendify.formats.format2d import PlottableData2D
from trendify.plotting._angles import axes_vertices
from trendify.plotting._region import add_painted
from trendify.plotting.figure import PlotlyFigure
from trendify.styling.fill import FillStyle
from trendify.typing import VecN

if TYPE_CHECKING:
    from matplotlib.axes import Axes

__all__ = ["Circle", "Ellipse", "Polygon", "Rectangle", "Shape", "Shape2D"]

logger = logging.getLogger(__name__)

_EDGE_SAMPLES = 32
"""Vertices along each straight edge of an outline."""

_CURVE_SAMPLES = 180
"""Vertices around a circle or ellipse."""


def _outline(corners: np.ndarray) -> np.ndarray:
    """
    Closed outline through `corners`, with extra vertices along each edge so the edges follow
    the axes' projection: a rectangle becomes an annular sector on a polar plot.
    """
    closed = np.vstack([corners, corners[:1]])
    t = np.linspace(0, 1, _EDGE_SAMPLES, endpoint=False)[:, None]
    edges = [start + t * (end - start) for start, end in pairwise(closed)]
    return np.vstack([*edges, closed[:1]])


class _ShapeGeometry(BaseModel, ABC):
    """Base class for the geometries in the `Shape` union. All coordinates are data units."""

    model_config = ConfigDict(extra="forbid")

    @abstractmethod
    def vertices(self) -> np.ndarray:
        """
        Returns:
            (np.ndarray): `(N, 2)` closed outline of the shape

        """


class Rectangle(_ShapeGeometry):
    """An axis-aligned rectangle spanning two opposite corners."""

    type: Literal["rectangle"] = "rectangle"
    """Discriminator identifying this shape variant."""

    x0: float
    """x coordinate of one side."""

    x1: float
    """x coordinate of the opposite side."""

    y0: float
    """y coordinate of one side."""

    y1: float
    """y coordinate of the opposite side."""

    def vertices(self) -> np.ndarray:
        return _outline(
            np.array(
                [
                    [self.x0, self.y0],
                    [self.x1, self.y0],
                    [self.x1, self.y1],
                    [self.x0, self.y1],
                ]
            )
        )


class Ellipse(_ShapeGeometry):
    """An ellipse, optionally rotated."""

    type: Literal["ellipse"] = "ellipse"
    """Discriminator identifying this shape variant."""

    x: float
    """x coordinate of the center."""

    y: float
    """y coordinate of the center."""

    width: float = Field(gt=0)
    """Full extent along x, before rotation."""

    height: float = Field(gt=0)
    """Full extent along y, before rotation."""

    angle: float = 0
    """Counterclockwise rotation about the center, in degrees. Applied in data units."""

    def vertices(self) -> np.ndarray:
        t = np.linspace(0, 2 * np.pi, _CURVE_SAMPLES + 1)
        dx = self.width / 2 * np.cos(t)
        dy = self.height / 2 * np.sin(t)
        angle = np.deg2rad(self.angle)
        return np.column_stack(
            [
                self.x + dx * np.cos(angle) - dy * np.sin(angle),
                self.y + dx * np.sin(angle) + dy * np.cos(angle),
            ]
        )


class Circle(_ShapeGeometry):
    """
    A circle in data units, so it only looks round when both axes have the same scale on
    screen.
    """

    type: Literal["circle"] = "circle"
    """Discriminator identifying this shape variant."""

    x: float
    """x coordinate of the center."""

    y: float
    """y coordinate of the center."""

    radius: float = Field(gt=0)
    """Radius in data units."""

    def vertices(self) -> np.ndarray:
        diameter = 2 * self.radius
        return Ellipse(x=self.x, y=self.y, width=diameter, height=diameter).vertices()


class Polygon(_ShapeGeometry):
    """A closed polygon through three or more corners."""

    type: Literal["polygon"] = "polygon"
    """Discriminator identifying this shape variant."""

    x: VecN
    """x coordinate of each corner, in order."""

    y: VecN
    """y coordinate of each corner, in order."""

    @model_validator(mode="after")
    def _matching_corners(self) -> Polygon:
        if len(self.x) != len(self.y) or len(self.x) < 3:
            raise ValueError(
                "a polygon needs at least 3 corners, with matching x and y"
            )
        return self

    def vertices(self) -> np.ndarray:
        return _outline(np.column_stack([self.x, self.y]).astype(float))


Shape = Annotated[Rectangle | Circle | Ellipse | Polygon, Field(discriminator="type")]
"""Any shape geometry, told apart by its `type` field."""


class Shape2D(PlottableData2D):
    """
    A shape drawn on a plot. On a polar plot, x is the angle (in `Format2D.angle_unit`)
    and y the radius.
    """

    shape: Shape
    """The geometry to draw: `Rectangle`, `Circle`, `Ellipse`, or `Polygon`."""

    pen: Pen = Pen()
    """Style of the outline, plus the legend label and z-order. `Pen(linestyle=None)` draws
    no outline."""

    fill: FillStyle | None = None
    """Paint inside the shape: a color, a hatch pattern, or both. `None` leaves the shape
    unfilled."""

    model_config = ConfigDict(extra="forbid")

    def plot_to_ax(self, ax: Axes) -> None:
        """
        Draws the shape on a matplotlib axes object.

        Args:
            ax (Axes): axes to draw onto

        """
        paint = (
            {"facecolor": "none"}
            if self.fill is None
            else self.fill.patch_kwargs(self.pen.color)
        )
        outline = axes_vertices(ax, self.shape.vertices())
        add_painted(
            lambda **properties: ax.add_patch(
                PolygonPatch(outline, closed=True, **properties)
            ),
            paint,
            edgecolor=to_rgba(self.pen.color, self.pen.alpha)
            if self.pen.has_line
            else "none",
            linewidth=self.pen.size,
            linestyle=self.pen.linestyle if self.pen.linestyle is not None else "-",
            zorder=self.pen.zorder,
            label=self.pen.label,
        )

    def add_to_plotly(self, plotly_figure: PlotlyFigure) -> PlotlyFigure:
        """
        Add the shape to a plotly figure as a closed trace, so unlike a layout shape it has a
        legend entry and hover text, and counts toward autoscaling.
        """
        label = self.pen.label
        legend_key = f"{label}_{self.pen.color}_{self.fill}" if label else None
        lines = [f"<b>{label}</b>"] if label else []
        lines += [f"{key}: {value}" for key, value in self.metadata.items()]
        x, y = self.shape.vertices().T
        paint = (
            {"fill": "none"}
            if self.fill is None
            else self.fill.plotly_kwargs(self.pen.color, polar=plotly_figure.polar)
        )

        plotly_figure.add_xy_trace(
            x,
            y,
            overlay=True,
            name=label,
            mode="lines",
            line=dict(
                color=self.pen.rgba,
                width=self.pen.size if self.pen.has_line else 0,
                dash=self.pen._convert_linestyle_to_plotly(),
            ),
            zorder=int(self.pen.zorder),
            text="<br>".join(lines),
            hoveron="points" if self.fill is None else "fills",
            hoverinfo="text" if lines else "skip",
            legendgroup=legend_key,
            showlegend=legend_key is not None
            and legend_key not in plotly_figure.legend_groups,
            **paint,
        )

        if legend_key:
            plotly_figure.legend_groups.add(legend_key)
        return plotly_figure
