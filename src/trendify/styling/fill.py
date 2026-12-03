"""
`FillStyle`: how a filled region is painted (a color, a hatch pattern, or both), shared by
`Shape2D` and the shaded region of a `Trace2D`.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

import numpy as np
from matplotlib.colors import to_rgba
from pydantic import ConfigDict, Field

from trendify.base.helpers import HashableBase
from trendify.color import ColorSpec, to_css_rgba

__all__ = ["FillDirection", "FillStyle", "HatchStyle"]

_DEFAULT_ALPHA = 0.25
"""Opacity of a fill that takes its color from the line around it."""


class FillDirection(StrEnum):
    """
    Which way shading runs from a trace to the edge of the plot, as its `Trace2D.fill_to`.
    Directions are in data terms, so on an inverted axis `UP` still means larger y.
    """

    UP = "up"
    """Toward larger y."""

    DOWN = "down"
    """Toward smaller y."""

    LEFT = "left"
    """Toward smaller x."""

    RIGHT = "right"
    """Toward larger x."""

    @property
    def toward(self) -> tuple[int, float]:
        """The column of an `(x, y)` array this runs along, and the infinity it runs to."""
        return {
            FillDirection.UP: (1, np.inf),
            FillDirection.DOWN: (1, -np.inf),
            FillDirection.LEFT: (0, -np.inf),
            FillDirection.RIGHT: (0, np.inf),
        }[self]


class HatchStyle(StrEnum):
    """Fill patterns that matplotlib and Plotly can both draw."""

    DIAGONAL = "/"
    """Lines rising to the right."""

    BACK_DIAGONAL = "\\"
    """Lines falling to the right."""

    CROSS = "x"
    """Both diagonals."""

    HORIZONTAL = "-"
    """Horizontal lines."""

    VERTICAL = "|"
    """Vertical lines."""

    GRID = "+"
    """Horizontal and vertical lines."""

    DOTS = "."
    """Dots."""


class FillStyle(HashableBase):
    """
    Paint for a filled region. `FillStyle()` is a translucent shade of the outline or line
    color.
    """

    color: ColorSpec | None = None
    """Color of the region. `None` uses the outline or line color at 25% opacity. `"none"`
    leaves it clear, to show a hatch pattern on its own."""

    hatch: HatchStyle | None = None
    """Pattern drawn over the color. `None` draws a plain fill. The viewer shows no patterns
    on polar plots."""

    hatch_color: ColorSpec | None = None
    """Color of the pattern. `None` uses the outline or line color."""

    hatch_density: int = Field(default=2, ge=1, le=6)
    """How tightly the pattern is packed, from 1 (sparse) to 6 (dense)."""

    model_config = ConfigDict(extra="forbid")

    def _face(self, line_color: Any) -> tuple[float, float, float, float]:
        if self.color is not None:
            return to_rgba(self.color)
        r, g, b, a = to_rgba(line_color)
        return (r, g, b, a * _DEFAULT_ALPHA)

    def _pattern(self, line_color: Any) -> tuple[float, float, float, float]:
        return to_rgba(line_color if self.hatch_color is None else self.hatch_color)

    def patch_kwargs(self, line_color: Any) -> dict[str, Any]:
        """
        Args:
            line_color (Any): color of the outline or line the region belongs to

        Returns:
            (dict[str, Any]): kwargs for a matplotlib patch

        """
        kwargs: dict[str, Any] = {"facecolor": self._face(line_color)}
        if self.hatch is not None:
            kwargs["hatch"] = self.hatch.value * self.hatch_density
            kwargs["hatchcolor"] = self._pattern(line_color)
        return kwargs

    def flat_color(self, line_color: Any) -> str:
        """
        The fill as a single CSS color, for Plotly objects with no fill patterns (polar
        traces and layout shapes). A pattern on a clear background would leave nothing to
        see, so that case is tinted with the pattern's color.

        Args:
            line_color (Any): color of the outline or line the region belongs to

        Returns:
            (str): `rgba(r, g, b, a)`

        """
        face = self._face(line_color)
        if self.hatch is not None and face[3] == 0:
            return to_css_rgba(self._pattern(line_color), _DEFAULT_ALPHA)
        return to_css_rgba(face)

    def plotly_kwargs(self, line_color: Any, *, polar: bool) -> dict[str, Any]:
        """
        Args:
            line_color (Any): color of the outline or line the region belongs to
            polar (bool): whether the trace is drawn on polar axes

        Returns:
            (dict[str, Any]): properties for a closed Plotly scatter trace

        """
        if self.hatch is None or polar:
            return {"fill": "toself", "fillcolor": self.flat_color(line_color)}
        face = self._face(line_color)
        kwargs: dict[str, Any] = {"fill": "toself", "fillcolor": to_css_rgba(face)}
        kwargs["fillpattern"] = dict(
            shape=self.hatch.value,
            fgcolor=to_css_rgba(self._pattern(line_color)),
            bgcolor=to_css_rgba(face),
            size=round(16 / self.hatch_density),
            solidity=0.15,
            fillmode="replace",
        )
        return kwargs
