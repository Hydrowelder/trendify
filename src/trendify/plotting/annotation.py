"""
`Annotation2D`: a text label pinned to a data coordinate, optionally offset from it with an
arrow pointing back.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Literal

from pydantic import ConfigDict, Field, model_validator

from trendify.color import ColorSpec, to_css_rgba
from trendify.formats.format2d import PlottableData2D
from trendify.plotting._angles import axes_x
from trendify.plotting.figure import INHERIT_TEXT_COLOR, PlotlyFigure

if TYPE_CHECKING:
    from matplotlib.axes import Axes

__all__ = ["Annotation2D"]

logger = logging.getLogger(__name__)

_NEUTRAL_ARROW = "#888888"
"""Arrow color in the viewer when no color is set anywhere: visible on light and dark."""


class Annotation2D(PlottableData2D):
    """
    Text pinned to a data coordinate. On a polar plot, x is the angle (in
    `Format2D.angle_unit`) and y the radius, and the viewer shows the text without `offset`, `arrow`, or `background_color`.
    """

    x: float
    """x coordinate of the point being labelled."""

    y: float
    """y coordinate of the point being labelled."""

    text: str
    """Text to show. May contain newlines."""

    color: ColorSpec | None = None
    """Color of the text and arrow. `None` follows `Format2D.text_color`, or the renderer's
    default."""

    font_size: float = Field(default=10, gt=0)
    """Text size in points (pixels in the viewer)."""

    ha: Literal["left", "center", "right"] = "center"
    """Which side of the text is placed horizontally at the anchor."""

    va: Literal["bottom", "center", "top"] = "bottom"
    """Which side of the text is placed vertically at the anchor."""

    offset: tuple[float, float] = (0, 0)
    """Distance of the text from `(x, y)` as `(right, up)`, in points (pixels in the
    viewer)."""

    arrow: bool = False
    """Draw an arrow from the text to `(x, y)`. Needs a non-zero `offset`."""

    background_color: ColorSpec | None = None
    """Color of a box behind the text. `None` draws no box."""

    zorder: float = 10
    """Prioritization of the text relative to plotted data (static plots only; the viewer
    always draws it on top)."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _arrow_needs_length(self) -> Annotation2D:
        if self.arrow and self.offset == (0, 0):
            raise ValueError("an arrow needs a non-zero `offset` to point across")
        return self

    def plot_to_ax(self, ax: Axes) -> None:
        """
        Draws the annotation on a matplotlib axes object, widening the axes if needed to keep
        its anchor in view.

        Args:
            ax (Axes): axes to draw onto

        """
        color = "black" if self.color is None else self.color
        x = axes_x(ax, self.x)
        annotation = ax.annotate(
            self.text,
            xy=(x, self.y),
            xytext=self.offset,
            textcoords="offset points",
            color=color,
            fontsize=self.font_size,
            ha=self.ha,
            va=self.va,
            zorder=self.zorder,
            bbox=None
            if self.background_color is None
            else dict(
                boxstyle="round", facecolor=self.background_color, edgecolor="none"
            ),
            arrowprops=dict(arrowstyle="->", color=color) if self.arrow else None,
        )
        if self.color is None:
            annotation.set_gid(INHERIT_TEXT_COLOR)
        ax.update_datalim([(x, self.y)])

    def add_to_plotly(self, plotly_figure: PlotlyFigure) -> PlotlyFigure:
        """Add the annotation to a plotly figure"""
        text = self.text.replace("\n", "<br>")
        color = None if self.color is None else to_css_rgba(self.color)
        font = dict(color=color, size=self.font_size)
        yanchor = {"bottom": "bottom", "center": "middle", "top": "top"}[self.va]

        if plotly_figure.polar:
            # Plotly's layout annotations can't be placed in polar coordinates. A text trace
            # can; its `textposition` names the side of the point the text sits on.
            vertical = {"bottom": "top", "center": "middle", "top": "bottom"}[self.va]
            horizontal = {"left": "right", "center": "center", "right": "left"}[self.ha]
            plotly_figure.add_xy_trace(
                [self.x],
                [self.y],
                overlay=True,
                mode="text",
                text=[text],
                textposition=f"{vertical} {horizontal}",
                textfont=font,
                hoverinfo="skip",
                showlegend=False,
            )
            return plotly_figure

        right, up = self.offset
        placement: dict[str, object] = {"showarrow": self.arrow}
        if self.arrow:
            placement.update(ax=right, ay=-up, arrowhead=2)
            arrow_color = color
            format2d = plotly_figure.format2d
            if arrow_color is None and format2d and format2d.text_color is not None:
                arrow_color = to_css_rgba(format2d.text_color)
            placement["arrowcolor"] = arrow_color or _NEUTRAL_ARROW
        else:
            placement.update(xshift=right, yshift=up)

        plotly_figure.add_data_annotation(
            x=self.x,
            y=self.y,
            text=text,
            font=font,
            xanchor=self.ha,
            yanchor=yanchor,
            bgcolor=None
            if self.background_color is None
            else to_css_rgba(self.background_color),
            **placement,
        )
        return plotly_figure
