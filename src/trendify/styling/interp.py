"""
`InterpMode`: how a line is drawn between its data points, and the vertices of that line for
renderers without a native equivalent.
"""

from __future__ import annotations

from enum import StrEnum

import numpy as np
from numpy.typing import ArrayLike

__all__ = ["InterpMode"]

_SPLINE_SAMPLES = 16
"""Vertices drawn per segment of a spline."""


class InterpMode(StrEnum):
    """Line interpolation method between data points."""

    LINEAR = "linear"
    """Straight segments between points."""

    SPLINE = "spline"
    """Smooth cubic spline."""

    HV = "hv"
    """Horizontal then vertical step."""

    VH = "vh"
    """Vertical then horizontal step."""

    HVH = "hvh"
    """Horizontal-vertical-horizontal step."""

    VHV = "vhv"
    """Vertical-horizontal-vertical step."""

    def interpolate(self, x: ArrayLike, y: ArrayLike) -> tuple[np.ndarray, int]:
        """
        Vertices of the line drawn through the points `(x, y)` under this mode.

        Args:
            x (ArrayLike): x values of the data points
            y (ArrayLike): y values of the data points

        Returns:
            (tuple[np.ndarray, int]): an `(M, 2)` vertex array, and the stride at which the data
                points appear in it (point `i` is vertex `i * stride`), so markers can be kept
                on the data

        """
        points = np.column_stack([x, y])
        if self == InterpMode.LINEAR or len(points) < 2:
            return points, 1
        points = points.astype(float)
        if self == InterpMode.SPLINE:
            return _spline(points), _SPLINE_SAMPLES

        start, end = points[:-1], points[1:]
        x0, y0 = start.T
        x1, y1 = end.T
        xm, ym = ((start + end) / 2).T
        corners = {
            InterpMode.HV: [(x1, y0)],
            InterpMode.VH: [(x0, y1)],
            InterpMode.HVH: [(xm, y0), (xm, y1)],
            InterpMode.VHV: [(x0, ym), (x1, ym)],
        }[self]
        steps = np.stack([start, *(np.column_stack(c) for c in corners)], axis=1)
        return np.vstack([steps.reshape(-1, 2), points[-1:]]), 1 + len(corners)


def _spline(points: np.ndarray) -> np.ndarray:
    """
    The centripetal Catmull-Rom spline Plotly draws for `shape="spline"`, sampled
    `_SPLINE_SAMPLES` times per segment. Matplotlib has no spline line style of its own.
    """
    # Plotly fits the curve in pixels. Scaling each axis to unit span stands in for that, so
    # the curve doesn't depend on the data's units.
    finite = points[np.isfinite(points).all(axis=1)]
    span = np.ptp(finite, axis=0) if len(finite) else np.ones(2)
    span[span == 0] = 1
    q = points / span

    # Bezier control points on either side of each interior point, NaN where there is none.
    before = np.full_like(q, np.nan)
    after = np.full_like(q, np.nan)
    d1 = q[:-2] - q[1:-1]
    d2 = q[2:] - q[1:-1]
    d1a = np.linalg.norm(d1, axis=1, keepdims=True) ** 0.5
    d2a = np.linalg.norm(d2, axis=1, keepdims=True) ** 0.5
    numerator = d2a**2 * d1 - d1a**2 * d2
    for controls, sign, other in ((before, 1, d2a), (after, -1, d1a)):
        denominator = 3 * other * (d1a + d2a)
        offset = np.divide(
            numerator,
            denominator,
            out=np.zeros_like(numerator),
            where=denominator != 0,
        )
        controls[1:-1] = q[1:-1] + sign * offset

    # A segment with only one control point (at an end of the line, or beside a NaN gap) is
    # a quadratic Bezier, written here as the equivalent cubic. With none it's straight.
    p0, p1 = q[:-1], q[1:]
    c1, c2 = after[:-1], before[1:]
    no_c1 = np.isnan(c1).any(axis=1, keepdims=True)
    no_c2 = np.isnan(c2).any(axis=1, keepdims=True)
    first = np.where(
        no_c1,
        np.where(no_c2, p0 + (p1 - p0) / 3, p0 + 2 / 3 * (c2 - p0)),
        np.where(no_c2, p0 + 2 / 3 * (c1 - p0), c1),
    )
    second = np.where(
        no_c2,
        np.where(no_c1, p0 + 2 / 3 * (p1 - p0), p1 + 2 / 3 * (c1 - p1)),
        np.where(no_c1, p1 + 2 / 3 * (c2 - p1), c2),
    )

    t = np.linspace(0, 1, _SPLINE_SAMPLES, endpoint=False)[:, None]
    curves = (
        (1 - t) ** 3 * p0[:, None]
        + 3 * (1 - t) ** 2 * t * first[:, None]
        + 3 * (1 - t) * t**2 * second[:, None]
        + t**3 * p1[:, None]
    )
    curves[:, 0] = p0  # exactly the data point, even when the segment leads into a gap
    return np.vstack([curves.reshape(-1, 2), q[-1:]]) * span
