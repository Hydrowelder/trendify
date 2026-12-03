"""Styling objects for plots: markers, grids, and legends."""

from trendify.styling import fill
from trendify.styling import grid
from trendify.styling import interp
from trendify.styling import legend
from trendify.styling import marker

from trendify.styling.fill import (
    FillDirection,
    FillStyle,
    HatchStyle,
)
from trendify.styling.grid import (
    Grid,
    GridAxis,
    GridTheme,
)
from trendify.styling.interp import (
    InterpMode,
)
from trendify.styling.legend import (
    Legend,
    LegendLocation,
)
from trendify.styling.marker import (
    Marker,
)

__all__ = [
    "FillDirection",
    "FillStyle",
    "Grid",
    "GridAxis",
    "GridTheme",
    "HatchStyle",
    "InterpMode",
    "Legend",
    "LegendLocation",
    "Marker",
    "fill",
    "grid",
    "interp",
    "legend",
    "marker",
]
