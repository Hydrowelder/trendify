"""
`Format2D` (axis/legend/grid/scale/limit settings for a plot) and the `PlottableData2D`/
`XYData` base classes that know how to draw themselves onto a Plotly figure.

`Format2D` is a `Record` in its own right, written once per tag (like any other
record) rather than embedded in every plotted record; see `RecordStore.write_run`'s
upsert-by-tag handling for it, and `render.py`'s single per-tag lookup.
"""

from __future__ import annotations

import logging
import math
from abc import ABC, abstractmethod
from enum import StrEnum
from typing import TYPE_CHECKING, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from trendify.base.record import Record
from trendify.color import ColorSpec
from trendify.styling.grid import Grid
from trendify.styling.legend import Legend

if TYPE_CHECKING:
    from trendify.plotting.figure import PlotlyFigure
logger = logging.getLogger(__name__)

__all__ = [
    "AngleUnit",
    "AxisScale",
    "Format2D",
    "PlotType",
    "PlottableData2D",
    "Rastered",
    "Vector",
    "XYData",
]


class AxisScale(StrEnum):
    LINEAR = "linear"
    """Format axis as linear"""
    LOG = "log"
    """Format axis with log base 10"""


class PlotType(StrEnum):
    CARTESIAN = "cartesian"
    """Standard x/y axes"""
    POLAR = "polar"
    """Polar axes: x is the angle, y the radius"""


class AngleUnit(StrEnum):
    RADIANS = "radians"
    """Angles in radians"""
    DEGREES = "degrees"
    """Angles in degrees"""


class Rastered(BaseModel):
    """Renders to a raster image format (matplotlib's `dpi` setting applies)."""

    type: Literal["rastered"] = "rastered"
    """Discriminator identifying this renderer variant."""

    filetype: str = ".jpg"
    """File extension used when saving the rendered image."""

    dpi: int = 500
    """Resolution (dots per inch) used when saving the rendered image."""


class Vector(BaseModel):
    """Renders to a vector image format (matplotlib's `dpi` setting doesn't apply)."""

    type: Literal["vector"] = "vector"
    """Discriminator identifying this renderer variant."""

    filetype: str = ".svg"
    """File extension used when saving the rendered image."""


class Format2D(Record):
    """
    Formatting data for matplotlib figure and axes. Written once per tag.
    """

    title_fig: str | None = None
    """Sets the [figure title][matplotlib.figure.Figure.suptitle]."""

    legend: Legend | None = Legend()
    """Sets the [legend style][trendify.styling.legend.Legend]."""

    title_ax: str | None = None
    """Sets the [axis title][matplotlib.axes.Axes.set_title]."""

    label_x: str | None = None
    """Sets the [x-axis label][matplotlib.axes.Axes.set_xlabel]."""

    label_y: str | None = None
    """Sets the [y-axis label][matplotlib.axes.Axes.set_ylabel]."""

    lim_x: tuple[float | None, float | None] = (None, None)
    """x-axis (lower, upper) bound. Either side `None` means autofit that side to whatever's
    plotted."""

    lim_y: tuple[float | None, float | None] = (None, None)
    """y-axis (lower, upper) bound, same semantics as `lim_x`."""

    grid: Grid | None = None
    """Sets the [grid][matplotlib.pyplot.grid]."""

    scale_x: AxisScale = AxisScale.LINEAR
    """Sets the x axis scale to an option from [AxisScale][trendify.formats.format2d.AxisScale]."""

    scale_y: AxisScale = AxisScale.LINEAR
    """Sets the y axis scale to an option from [AxisScale][trendify.formats.format2d.AxisScale]."""

    plot_type: PlotType = PlotType.CARTESIAN
    """Sets the coordinate system. On a polar plot x is the angle and y is the radius, so
    `lim_x` bounds the angle while `lim_y`, `scale_y`, and `label_y` apply to the radius.
    Histograms aren't drawn on polar plots."""

    angle_unit: AngleUnit = AngleUnit.RADIANS
    """Unit of every angle given for a polar plot: the x values of its records, and
    `lim_x`."""

    angle_labels: AngleUnit = AngleUnit.DEGREES
    """Unit the angle ticks of a polar plot are labelled in. `RADIANS` writes multiples of
    π."""

    equal_aspect: bool = False
    """Draws one unit along x the same length as one unit along y, so circles look round and
    x/y paths keep their shape. Both axes need the same scale. With `lim_x` or `lim_y` set,
    the plot area changes shape to keep those limits; otherwise the limits widen to fill the
    figure."""

    figure_width: float = 6.4
    """Sets the width of the rendered figure in inches."""

    figure_height: float = 4.8
    """Sets the height of the rendered figure in inches."""

    background_color: ColorSpec | None = None
    """Sets the background color of the whole figure, including the plot area unless
    `plot_background_color` is also set. Accepts any matplotlib color (see
    [ColorSpec][trendify.color.ColorSpec]). `None` keeps the renderer's default.

    Transparency is only preserved by file formats with an alpha channel, such as
    `Rastered(filetype=".png")` or `Vector()`. The default `.jpg` blends it against white."""

    plot_background_color: ColorSpec | None = None
    """Sets the background color of the plot area (inside the axes) only. It's drawn on top
    of `background_color`, so a translucent value blends with it."""

    text_color: ColorSpec | None = None
    """Sets the color of the titles, axis labels, tick labels and legend text."""

    axis_color: ColorSpec | None = None
    """Sets the color of the axis lines and tick marks. Grid lines are colored by `grid`."""

    renderer: Rastered | Vector = Field(default_factory=Rastered, discriminator="type")
    """Chooses the saved file format: `Rastered` for a raster image at a configurable `dpi`,
    or `Vector` for a vector image."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _linear_angle_on_polar(self) -> Self:
        if self.is_polar and self.scale_x == AxisScale.LOG:
            raise ValueError(
                "x is the angle on a polar plot, so `scale_x` can't be log"
            )
        return self

    @model_validator(mode="after")
    def _equal_aspect_is_possible(self) -> Self:
        if self.equal_aspect and self.is_polar:
            raise ValueError("`equal_aspect` doesn't apply to polar plots")
        if self.equal_aspect and self.scale_x != self.scale_y:
            raise ValueError("`equal_aspect` needs `scale_x` and `scale_y` to match")
        return self

    @property
    def has_limits(self) -> bool:
        """Whether any axis limit is fixed."""
        return any(value is not None for value in (*self.lim_x, *self.lim_y))

    @property
    def is_polar(self) -> bool:
        """Whether this tag is drawn on polar axes."""
        return self.plot_type == PlotType.POLAR

    @property
    def full_turn(self) -> float:
        """One full turn in `angle_unit`."""
        return 360.0 if self.angle_unit == AngleUnit.DEGREES else 2 * math.pi

    @property
    def has_background(self) -> bool:
        """
        Whether either background color is set, which also leaves the legend box clear
        unless `Legend.facecolor` is set.
        """
        return (
            self.background_color is not None or self.plot_background_color is not None
        )


class PlottableData2D(Record, ABC):
    """
    Base class for children of Record to be plotted ax xy data on a 2D plot
    """

    @abstractmethod
    def add_to_plotly(self, plotly_figure: PlotlyFigure) -> PlotlyFigure:
        """
        Add this record to a plotly figure

        Args:
            plotly_figure (PlotlyFigure): Plotly figure to add data to

        """


class XYData(PlottableData2D):
    """
    Base class for children of Record to be plotted ax xy data on a 2D plot
    """
