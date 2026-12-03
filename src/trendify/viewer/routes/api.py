"""
JSON API for the dashboard frontend. Currently just the tag tree (the actual sidebar is
server-rendered from the same data, see `routes.pages`; this endpoint exists for any future
client-side refresh/polling use), a liveness/db-change ping, and the table/plot data endpoints.

Every handler does its database and plot-building work on a worker thread (never on the event
loop, so a slow request can't stall other endpoints when this app is embedded in a larger one),
each thread with its own read-only `RecordStore`, and caches its response in
`request.app.state.response_cache`. The `.db` file can be regenerated out from under a running
`viewer` process (e.g. someone re-runs `trendify generate`/`run`); `/ping` detects that via the
file's mtime and clears the cache, so this is a cache invalidation concern rather than something
that makes the cache unsafe to use.

Requests tagged `X-Trendify-Hydrate` (the frontend's background-prefetch scheduler, not a real
click -- see `_is_hydration_request`) run on `request.app.state.hydration_runner`'s thread
instead of `request.app.state.runner`'s, so a slow prefetch can never queue ahead of a real click
(see `viewer.app.create_app`'s docstring and `viewer.hydration.HydrationRunner`).
"""

from __future__ import annotations

import base64
import logging
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from trendify.base.helpers import Tag
from trendify.formats.format2d import Format2D
from trendify.generator.table_builder import TableBuilder
from trendify.plotting.annotation import Annotation2D
from trendify.plotting.axline import AxLine
from trendify.plotting.axspan import AxSpan
from trendify.plotting.figure import PlotlyFigure
from trendify.plotting.histogram import HistogramEntry
from trendify.plotting.point import Point2D
from trendify.plotting.scatter import Scatter2D
from trendify.plotting.shape import Shape2D
from trendify.plotting.trace import Trace2D
from trendify.store.record_store import RecordStore
from trendify.store.tags import decode_tag
from trendify.viewer.hydration import HydrationRunner, RunnerClosed
from trendify.viewer.plot_config import HoverMode, InterpMode, LineMode
from trendify.viewer.tag_tree import TagNode, build_tag_tree

TableView = Literal["melted", "pivot", "stats"]

__all__ = ["router"]

logger = logging.getLogger(__name__)

router = APIRouter()


class TableResponse(BaseModel):
    """Response body for the `/table` endpoint."""

    available: bool
    """Whether any `TableEntry` records exist for the requested tag/view."""

    columns: list[str]
    """Column names for the returned rows, in display order."""

    rows: list[dict[str, Any]]
    """Table rows, each a mapping from column name to cell value."""


class PlotResponse(BaseModel):
    """Response body for the `/plot` endpoint."""

    available: bool
    """Whether any plottable records exist for the requested tag."""

    data: list[dict[str, Any]]
    """Plotly trace definitions, one per series."""

    layout: dict[str, Any]
    """Plotly figure layout (axes, legend, grid) built from the tag's `Format2D`."""


_MAX_CACHED_RESPONSES = 512
"""Most responses kept in the cache. The key includes client-chosen query values, so without a
cap a public deployment could be made to hold unbounded memory. Large enough that background
hydration still keeps every tag of a typical database warm."""

_MAX_POINTS_LIMIT = 1_000_000
"""Largest `max_points` the `/plot` endpoint accepts."""


def _is_hydration_request(request: Request) -> bool:
    """
    `X-Trendify-Hydrate` is set only by the frontend's background-prefetch scheduler
    (`prefetch.ts`), never by a real user click. Hydration-tagged requests run on
    `app.state.hydration_runner`'s own worker thread instead of `app.state.runner`'s, so a slow
    background request can never queue ahead of a real click.
    """
    return bool(request.headers.get("x-trendify-hydrate"))


async def _run[T](request: Request, build: Callable[[RecordStore], T]) -> T:
    """
    Runs `build` against a read-only `RecordStore` on a worker thread, so SQLite and plot
    building never block the event loop (which a host app embedding the viewer shares).
    """
    runner: HydrationRunner = (
        request.app.state.hydration_runner
        if _is_hydration_request(request)
        else request.app.state.runner
    )
    try:
        return await runner.run(build)
    except RunnerClosed as error:
        raise HTTPException(
            status_code=503, detail="The viewer is shutting down."
        ) from error


async def _cached[T](
    request: Request, cache_key: tuple[object, ...], build: Callable[[], Awaitable[T]]
) -> T:
    """
    Response cache, least-recently-used and capped at `_MAX_CACHED_RESPONSES`: `.db` files are
    static while a `viewer` process runs (no write path exists in this feature), so a handler's
    expensive work only needs to run once per distinct cache key -- whichever request
    (hydration or a real click) happens to compute it first, the other reuses the result.
    """
    cache: OrderedDict[tuple[object, ...], object] = request.app.state.response_cache
    if cache_key in cache:
        cache.move_to_end(cache_key)
    else:
        cache[cache_key] = await build()
        while len(cache) > _MAX_CACHED_RESPONSES:
            cache.popitem(last=False)
    return cast(T, cache[cache_key])


def _decode_tag_or_422(tag: str) -> Tag:
    """Decodes the `tag` query value, answering 422 (not a server error) when it isn't valid."""
    try:
        return decode_tag(tag)
    except ValueError as error:  # json.JSONDecodeError is a ValueError
        raise HTTPException(
            status_code=422, detail="`tag` must be a JSON-encoded tag."
        ) from error


@router.get("/tags", response_model=list[TagNode])
async def get_tags(request: Request) -> list[TagNode]:
    if _is_hydration_request(request):
        logger.debug("Hydrating tag tree in the background")

    return await _cached(
        request, ("tags",), lambda: _run(request, lambda store: build_tag_tree(store))
    )


@router.get("/ping")
async def ping(request: Request) -> dict[str, bool | float | None]:
    """
    Cheap liveness check the frontend polls to show a connected/disconnected indicator.

    Also reports the `.db` file's mtime, so the client can detect that someone regenerated it
    (e.g. re-ran `trendify generate`/`run` while this server is still up) and prompt a refresh.
    The underlying `RecordStore` connection itself stays valid across a regeneration (the
    generate pipeline writes into the same file/inode via WAL, it doesn't replace it); only
    this process's *response cache* goes stale, so an mtime change clears it here.
    """
    db_path: Path = request.app.state.db_path
    try:
        mtime = db_path.stat().st_mtime
    except OSError:
        mtime = None

    if mtime is not None and mtime != request.app.state.db_mtime:
        request.app.state.db_mtime = mtime
        request.app.state.response_cache.clear()

    return {"ok": True, "db_updated_at": mtime}


@router.get("/table", response_model=TableResponse)
async def get_table(tag: str, view: TableView, request: Request) -> TableResponse:
    """
    Table data for the table viewer's Melted/Pivot/Statistics tabs, as DataTables-ready
    `{available, columns, rows}` JSON.

    `tag` is the tag's `encode_tag` (JSON) form, the same string the sidebar's `tojson`-
    rendered `tag-selected` payload already produces client-side, since a tuple tag has no
    single unambiguous plain-string/path encoding to put directly in a URL path segment.

    `pivot`/`stats` report `available: false` (not a 500) rather than raising when the pivot
    fails (a repeated `(row, col)` pair) or there are no numeric pivoted columns: both are
    normal, expected shapes for some tags' data, not error conditions.
    """
    decoded_tag = _decode_tag_or_422(tag)
    is_hydration = _is_hydration_request(request)
    if is_hydration:
        logger.debug(
            f"Hydrating tag {decoded_tag!r} in the background (table, view={view})"
        )

    def build(store: RecordStore) -> TableResponse:
        melted = store.get_table_entries(decoded_tag)
        if view == "melted":
            return TableResponse(
                available=melted.height > 0,
                columns=melted.columns,
                rows=melted.to_dicts(),
            )

        pivot = TableBuilder.pivot_table(melted) if melted.height > 0 else None
        if view == "pivot":
            if pivot is None:
                return TableResponse(available=False, columns=[], rows=[])
            return TableResponse(
                available=True, columns=pivot.columns, rows=pivot.to_dicts()
            )

        stats = TableBuilder.get_stats_table(pivot) if pivot is not None else None
        if stats is None:
            return TableResponse(available=False, columns=[], rows=[])
        return TableResponse(
            available=True, columns=stats.columns, rows=stats.to_dicts()
        )

    return await _cached(request, ("table", view, tag), lambda: _run(request, build))


def _plain_list(value: Any) -> list[Any]:
    """
    `Figure.to_plotly_json()` encodes large numeric arrays as a compact
    `{"dtype": ..., "bdata": <base64>}` typed-array form (Plotly.js's own array spec) instead of
    a plain JSON list, whenever a trace's `x`/`y` came from a numpy array (as `Trace2D`'s `VecN`
    fields do). Downsampling needs a plain, indexable list, so this decodes that form back;
    already-plain lists (small/non-numpy traces) pass through unchanged.
    """
    if isinstance(value, dict) and "bdata" in value and "dtype" in value:
        raw_bytes = base64.b64decode(value["bdata"])
        return np.frombuffer(raw_bytes, dtype=value["dtype"]).tolist()
    return list(value) if value is not None else []


def _downsample_xy(
    x: list[float], y: list[float], max_points: int
) -> tuple[list[float], list[float]]:
    """
    Downsamples one trace's `(x, y)` to at most `max_points` points, bucketing `x`'s range into
    `max_points` uniform intervals and keeping the first point seen in each bucket -- gives equal
    coverage across the x range regardless of variable point spacing, rather than just keeping
    every Nth point (which would over-represent densely-sampled regions).
    """
    if len(x) <= max_points:
        return x, y
    indices = _downsample_indices(x, max_points)
    return [x[i] for i in indices], [y[i] for i in indices]


def _downsample_indices(x: list[float], max_points: int) -> list[int]:
    """The indices `_downsample_xy` keeps out of `x`."""
    n = len(x)
    x_min, x_max = x[0], x[-1]
    if x_max == x_min:
        return list(range(0, n, max(1, n // max_points)))

    span = x_max - x_min
    seen: set[int] = set()
    indices = []
    for i, xv in enumerate(x):
        bucket = min(int((xv - x_min) / span * max_points), max_points - 1)
        if bucket not in seen:
            seen.add(bucket)
            indices.append(i)
    return indices


def _apply_to_trace(
    trace: Trace2D, interp: InterpMode | None, max_points: int | None
) -> Trace2D:
    """
    Applies the viewer's interpolation and downsampling settings to a trace record. Shading
    is built from the record, so doing it here keeps it on the same points as its line.
    """
    update: dict[str, Any] = {} if interp is None else {"interp": interp}
    if trace.fill is not None and max_points is not None and len(trace.x) > max_points:
        keep = _downsample_indices(_plain_list(trace.x), max_points)
        for name in ("x", "y", "fill_to"):
            values = getattr(trace, name)
            if np.ndim(values):
                update[name] = np.asarray(values)[keep]
    return trace.model_copy(update=update) if update else trace


@router.get("/plot", response_model=PlotResponse)
async def get_plot(
    tag: str,
    request: Request,
    line_mode: LineMode = LineMode.LINES_AND_MARKERS,
    interp: InterpMode | None = None,
    hover: HoverMode = HoverMode.CLOSEST,
    show_spike: bool = False,
    max_points: int | None = Query(None, gt=0, le=_MAX_POINTS_LIMIT),
) -> PlotResponse:
    """
    Plotly figure JSON (`{available, data, layout}`) for the plot viewer, built the same way as
    the static Plotly/matplotlib renderers (`generator.render._render_tag_assets`): every
    `PlottableData2D` record sharing `tag` is added to one shared `PlotlyFigure`, then that
    tag's `Format2D` (if any) is applied.

    `interp` left unset keeps each trace's own `Trace2D.interp`. Reference overlays (shapes,
    and lines or text drawn as traces on polar plots) are exempt from the trace overrides.

    `line_mode`/`interp`/`hover`/`show_spike`/`max_points` are the dashboard's view-only
    `PlotConfig` settings (`viewer.plot_config`), applied as a post-process pass over the
    already-built figure JSON rather than baked into `PlotlyFigure`/the record classes
    themselves -- they're display overrides the *viewer* controls, independent of whatever
    style a record's own `Pen`/`Marker` authored. `AxLine` renders as layout shapes
    (`add_hline`/`add_vline`), not `data` traces, so it's naturally unaffected by the
    trace-level overrides below.
    """
    decoded_tag = _decode_tag_or_422(tag)
    is_hydration = _is_hydration_request(request)
    if is_hydration:
        logger.debug(f"Hydrating tag {decoded_tag!r} in the background (plot)")

    def build(store: RecordStore) -> PlotResponse:
        format2d_records = store.get_records_of_type(Format2D, tag=decoded_tag)
        format2d = format2d_records[0] if format2d_records else None

        points = store.get_records_of_type(Point2D, tag=decoded_tag)
        traces = store.get_records_of_type(Trace2D, tag=decoded_tag)
        scatters = store.get_records_of_type(Scatter2D, tag=decoded_tag)
        axlines = store.get_records_of_type(AxLine, tag=decoded_tag)
        histogram_entries = store.get_records_of_type(HistogramEntry, tag=decoded_tag)

        shapes = store.get_records_of_type(Shape2D, tag=decoded_tag)
        annotations = store.get_records_of_type(Annotation2D, tag=decoded_tag)

        traces = [_apply_to_trace(trace, interp, max_points) for trace in traces]

        figure = PlotlyFigure.new(decoded_tag, format2d)
        if figure.polar:
            histogram_entries = []
        spans = store.get_records_of_type(AxSpan, tag=decoded_tag)
        # Shapes go first so data draws over them. Axis lines and spans follow the data,
        # since an open side of theirs is measured from it.
        records = (*shapes, *points, *traces, *scatters, *axlines, *histogram_entries)
        if not (records or spans or annotations):
            return PlotResponse(available=False, data=[], layout={})
        for record in records:
            figure.add_record(record)
        first_span_trace = len(figure.fig.data)
        for span in spans:
            figure.add_record(span)
        if figure.polar:  # cartesian spans are shapes, already layered underneath
            figure.move_traces_to_back(first_span_trace)
        for annotation in annotations:
            figure.add_record(annotation)
        figure.anchor_autorange()

        if format2d is not None:
            figure.apply_format(format2d)

        raw = figure.fig.to_plotly_json()
        traces_json = cast(list[dict[str, Any]], raw["data"])
        layout_json = cast(dict[str, Any], raw["layout"])

        x_key, y_key = ("theta", "r") if figure.polar else ("x", "y")
        for index, trace in enumerate(traces_json):
            if trace.get("type") not in ("scatter", "scatterpolar"):
                continue
            trace[x_key] = _plain_list(trace.get(x_key))
            trace[y_key] = _plain_list(trace.get(y_key))
            if index in figure.fixed_traces:
                continue
            trace["mode"] = line_mode.value
            polar_shapes = (InterpMode.LINEAR, InterpMode.SPLINE)
            if interp is not None and (not figure.polar or interp in polar_shapes):
                trace.setdefault("line", {})["shape"] = interp.value
            if max_points is not None and len(trace[x_key]) > max_points:
                trace[x_key], trace[y_key] = _downsample_xy(
                    trace[x_key], trace[y_key], max_points
                )

        layout_json["hovermode"] = False if hover == HoverMode.NONE else hover.value
        if show_spike and not figure.polar:
            for axis_key in ("xaxis", "yaxis"):
                axis = layout_json.setdefault(axis_key, {})
                axis["showspikes"] = True
                axis["spikemode"] = "across"
                axis["spikedash"] = "dot"
                # Plotly's spike default (a heavy black/white line) reads harshly against either
                # theme -- rose-500 (this app's one accent color, see DASHBOARD.md's "Color
                # Scheme") stays legible and consistent in both, and a thinner line is less
                # visually loud than the default.
                axis["spikecolor"] = "#f43f5e"
                axis["spikethickness"] = 1

        return PlotResponse(available=True, data=traces_json, layout=layout_json)

    return await _cached(
        request,
        ("plot", tag, line_mode, interp, hover, show_spike, max_points),
        lambda: _run(request, build),
    )
