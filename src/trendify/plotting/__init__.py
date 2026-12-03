"""Plottable record types (points, traces, scatters, axis lines, histogram entries) and figure wrappers."""

from trendify.plotting import annotation
from trendify.plotting import axline
from trendify.plotting import axspan
from trendify.plotting import figure
from trendify.plotting import histogram
from trendify.plotting import point
from trendify.plotting import scatter
from trendify.plotting import shape
from trendify.plotting import trace

from trendify.plotting.annotation import (
    Annotation2D,
)
from trendify.plotting.axline import (
    AxLine,
    LineOrientation,
)
from trendify.plotting.axspan import (
    AxSpan,
)
from trendify.plotting.figure import (
    PlotlyFigure,
    SingleAxisFigure,
)
from trendify.plotting.histogram import (
    HistogramEntry,
    HistogramStyle,
)
from trendify.plotting.point import (
    Point2D,
)
from trendify.plotting.scatter import (
    Scatter2D,
)
from trendify.plotting.shape import (
    Circle,
    Ellipse,
    Polygon,
    Rectangle,
    Shape,
    Shape2D,
)
from trendify.plotting.trace import (
    Trace2D,
)

__all__ = [
    "Annotation2D",
    "AxLine",
    "AxSpan",
    "Circle",
    "Ellipse",
    "HistogramEntry",
    "HistogramStyle",
    "LineOrientation",
    "PlotlyFigure",
    "Point2D",
    "Polygon",
    "Rectangle",
    "Scatter2D",
    "Shape",
    "Shape2D",
    "SingleAxisFigure",
    "Trace2D",
    "annotation",
    "axline",
    "axspan",
    "figure",
    "histogram",
    "point",
    "scatter",
    "shape",
    "trace",
]
