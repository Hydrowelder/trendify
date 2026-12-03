# Writing and Running a Record Generator

!!! abstract

    `trendify` turns a folder of raw run directories into plots and tables by mapping a single Python function, a **generator function**, over each one. This guide covers how to write that function and how to run it through the `trendify` CLI.

---

## Generator Function

A generator function takes a directory path as an argument and returns a `RecordList`:

???+ example "Example Generator Function Handle"

    ``` python
    --8<-- "docs/example_generator.py:handle"
    ```

`trendify` calls this function once per run directory, passing that directory's `Path`. The function processes raw data, and defines and returns a list of `Record` objects (`Point2D`, `Trace2D`, `TableEntry`, `HistogramEntry`, `AxLine`, and so on), each carrying one or more **tags**.

A tag is a string, an int, or a tuple of strings and ints, for example `"histogram"` or `("an_xy_plot", "trace_plot")`. Records that share a tag get aggregated onto the same plot or table when the data is rendered.

Because of `trendify`'s unique approach to building plots, the order you define a record has no bearing on the generators execution or the plot's appearnce.

???+ example

    The example functions shown here are small record generators. In the example, it reads the `results.csv` that `trendify example-data` writes into each run directory (a `time` column plus one column per wave) and builds one example of every plottable record type.

    ``` bash linenums="0"
    trendify example-data --workdir ./data --n-folders 20
    ```

### Scatter2D and Format2D

A `Scatter2D` plots a bulk collection of `(x, y)` points sharing one `Marker` style, unconnected by a line. Use it for a large array of points from one generation call that all share a style, such as a raw scatter of measurements from one run.

`Format2D` is itself a record: written once per tag, it configures that tag's axes (scale, limits, legend, grid, labels) for every other record sharing it:

???+ example

    ``` python
    --8<-- "docs/example_generator.py:scatter"
    ```

<figure markdown="span">
    ![Scatter2D Result](./example_data/trendify/assets/signature_correlation.svg){ width="50%" height="auto" }
    <figcaption>A rendered result of `Scatter2D` and `Format2D`.</figcaption>
</figure>

### Trace2D

A `Trace2D` draws an xy line and a `Pen` controls how it looks:

???+ example

    ``` python
    --8<-- "docs/example_generator.py:traces"
    ```

### AxLine

An `AxLine` draws a horizontal or vertical reference line. Giving it the same tag as the traces above (`"time_series"`) puts it on the same plot:

???+ example

    ``` python
    --8<-- "docs/example_generator.py:axline"
    ```

<figure markdown="span">
    ![Trace2D and AxLine Result](./example_data/trendify/assets/time_series.svg){ width="50%" height="auto" }
    <figcaption>A rendered result of `Trace2D` and `AxLine`.</figcaption>
</figure>

### Point2D

A `Point2D` is a single point, and unlike `Scatter2D` it's its own taggable, hoverable entity. This is the right choice when each point summarizes one run, aggregated across many runs that share a tag:

???+ example

    ``` python
    --8<-- "docs/example_generator.py:point"
    ```

<figure markdown="span">
    ![Point2D Result](./example_data/trendify/assets/run_means_tracking.svg){ width="50%" height="auto" }
    <figcaption>A rendered result of `Point2D`.</figcaption>
</figure>

### Histogram Entry

A `HistogramEntry` bins one value into a histogram. Every entry sharing a tag (here, one per run) is binned into the same histogram:

???+ example

    ``` python
    --8<-- "docs/example_generator.py:histogram"
    ```

<figure markdown="span">
    ![HistogramEntry Result](./example_data/trendify/assets/harmonic_mean_distribution.svg){ width="50%" height="auto" }
    <figcaption>A rendered result of `HistogramEntry`.</figcaption>
</figure>

### Table Entry

A `TableEntry` is a single `(row, col, value)` cell, collected into melted, pivot, and stats tables. `row` must be distinct per run, or entries from different runs collide on the same `(row, col)` pair:

???+ example

    ``` python
    --8<-- "docs/example_generator.py:table"
    ```

???+ example "`TableEntry` Result"

    === "batch_means_table_stats.csv"

        --8<-- "docs/example_data/trendify/assets/batch_means_table_stats.md"

    === "batch_means_table_pivot.csv"

        --8<-- "docs/example_data/trendify/assets/batch_means_table_pivot.md"

    === "batch_means_table_melted.csv"

        --8<-- "docs/example_data/trendify/assets/batch_means_table_melted.md"

### AxSpan

An `AxSpan` shades a band across the whole plot, such as a spec limit region or an event window. A `"horizontal"` span lies between two y values and a `"vertical"` one between two x values. Leave out `lower` or `upper` to shade all the way to that edge:

???+ example

    ``` python
    --8<-- "docs/example_generator.py:axspan"
    ```

<figure markdown="span">
    ![AxSpan Result](./example_data/trendify/assets/spec_limits.svg){ width="60%" height="auto" }
    <figcaption>A rendered result of `AxSpan`.</figcaption>
</figure>

`fill` takes a [`FillStyle`](#fill-styles) and defaults to a tint of the `pen` color. The `pen` also draws a line along each bound unless its `linestyle` is `None`.

!!! tip
    The records from every run are drawn together. If every run adds the same translucent span or shape, the copies stack into a solid block, so add reference regions from just one run, as [Putting it Together](#putting-it-together) does.

### Shape2D

A `Shape2D` draws a region such as an acceptance window or a target. Pick its geometry with `shape`: a `Rectangle`, `Circle`, `Ellipse`, or `Polygon`, all in data units. The `pen` styles the outline and names the legend entry (`Pen(linestyle=None)` removes the outline), and `fill` paints the inside with a [`FillStyle`](#fill-styles):

???+ example

    ``` python
    --8<-- "docs/example_generator.py:shape"
    ```

<figure markdown="span">
    ![Shape2D Result](./example_data/trendify/assets/regions.svg){ width="70%" height="auto" }
    <figcaption>A rendered result of each `Shape2D` geometry.</figcaption>
</figure>

A `Circle` is round in data units, so it appears stretched when the two axes have different scales on screen. Set `Format2D(equal_aspect=True)` to scale them equally, which also keeps x/y paths undistorted. With fixed `lim_x` or `lim_y` the plot area changes shape to keep them, and otherwise the limits widen to fill the figure. For full-width reference lines and bands, use `AxLine` and `AxSpan`.

### Annotation2D

An `Annotation2D` pins text to a data point. `offset` moves the text `(right, up)` from that point, and `arrow=True` draws an arrow back to it:

???+ example

    ``` python
    --8<-- "docs/example_generator.py:annotation"
    ```

<figure markdown="span">
    ![Annotation2D Result](./example_data/trendify/assets/annotated_peak.svg){ width="60%" height="auto" }
    <figcaption>A rendered result of `Annotation2D`.</figcaption>
</figure>

`ha` and `va` choose how the text is aligned on the point, `font_size` sets its size, and `color` defaults to the plot's `Format2D.text_color`.

### Line Interpolation

`Trace2D.interp` sets how a line gets from one point to the next:

| `InterpMode`       | Line                                                |
| ------------------ | --------------------------------------------------- |
| `LINEAR` (default) | Straight segments                                   |
| `SPLINE`           | Smooth curve                                        |
| `HV`               | Step: horizontal, then vertical                     |
| `VH`               | Step: vertical, then horizontal                     |
| `HVH`              | Step halfway between points                         |
| `VHV`              | Vertical, horizontal at the halfway value, vertical |

???+ example

    ``` python
    --8<-- "docs/example_generator.py:interpolation"
    ```

<figure markdown="span">
    ![InterpMode Result](./example_data/trendify/assets/interpolation.svg){ width="80%" height="auto" }
    <figcaption>Each `InterpMode`.</figcaption>
</figure>

The viewer draws each trace as authored unless you choose a different mode in its "Interp" menu.

### Shaded Lines

Give a `Trace2D` a `fill` to shade the region between the line and `fill_to`. That is a constant y value (0 by default), or one value per x to shade the band between two curves. The shading follows the line's `interp` and breaks wherever the data has a gap:

???+ example

    ``` python
    --8<-- "docs/example_generator.py:shaded"
    ```

<figure markdown="span">
    ![Shaded Line Result](./example_data/trendify/assets/shaded_signal.svg){ width="60%" height="auto" }
    <figcaption>An area under a line, and a band.</figcaption>
</figure>

To shade from a line all the way to an edge of the plot, give `fill_to` a `FillDirection`: `UP`, `DOWN`, `LEFT`, or `RIGHT`.

???+ example

    ``` python
    --8<-- "docs/example_generator.py:fill_direction"
    ```

<figure markdown="span">
    ![FillDirection Result](./example_data/trendify/assets/limit_curves.svg){ width="60%" height="auto" }
    <figcaption>Shading out to the edges of the plot.</figcaption>
</figure>

For a straight limit rather than a curve, use an `AxSpan` with one side left open.

### Fill Styles

A `FillStyle` paints shapes, spans, and shaded lines:

| Setting         | Effect                                                                                                    |
| --------------- | --------------------------------------------------------------------------------------------------------- |
| `color`         | Fill color. The default is the outline or line color at 25% opacity. Use `"none"` to show only a pattern  |
| `hatch`         | A `HatchStyle` pattern: `DIAGONAL`, `BACK_DIAGONAL`, `CROSS`, `HORIZONTAL`, `VERTICAL`, `GRID`, or `DOTS` |
| `hatch_color`   | Pattern color. The default is the outline or line color                                                   |
| `hatch_density` | How tightly the pattern is packed, from 1 to 6 (default 2)                                                |

???+ example

    ``` python
    --8<-- "docs/example_generator.py:fill_style"
    ```

<figure markdown="span">
    ![FillStyle Result](./example_data/trendify/assets/fill_styles.svg){ width="80%" height="auto" }
    <figcaption>Hatch patterns and fill options.</figcaption>
</figure>

### Polar Plots

Set `plot_type` on a tag's `Format2D` to draw it on polar axes. `x` is then the angle and `y` is the radius. `lim_x` bounds the angle, while `lim_y`, `scale_y`, and `label_y` apply to the radius.

Angles are in radians unless the `Format2D` sets `angle_unit="degrees"`, which covers every angle on that plot: record x values, vertical `AxLine` and `AxSpan` values, shape and annotation coordinates, and `lim_x`. The ticks are labelled in degrees either way, or as multiples of π with `angle_labels="radians"`:

???+ example

    ``` python
    --8<-- "docs/example_generator.py:polar"
    ```

<figure markdown="span">
    ![Polar Plot Result](./example_data/trendify/assets/antenna.svg){ width="50%" height="auto" }
    <figcaption>A rendered polar plot.</figcaption>
</figure>

Points, scatters, traces, axis lines, shapes, and annotations all work on polar plots. Histograms are not drawn on them. In the viewer, polar annotations show their text without offsets, arrows, or background boxes, and hatch patterns appear as plain fills (as they do on every `AxSpan`).

### Putting it Together

The generator function itself just calls each of the helpers above and returns the combined list:

``` python
--8<-- "docs/example_generator.py:generate_records"
```

A generator you write for real data follows the same shape: read the run directory's contents (CSV, JSON, or whatever format your raw data uses), build up a `RecordList`, tag each record according to how you want it grouped, and return the list.

---

## Running the Generator

The `trendify` CLI accepts a generator in the form `module:function`, `package.submodule.module:Class.method` (`@classmethod` or `@staticmethod`), or `/path/to/file.py:function`.

### Generating Records

`trendify generate` maps the generator over a set of input directories and writes the resulting records into a `trendify.db` under the given output directory:

``` bash linenums="0"
trendify generate \
    --input-directories "./data/models/*" \
    --record-generator "docs/example_generator.py:generate_records" \
    --output-directory "./data/trendify"
```

`--input-directories` accepts glob patterns and can be repeated to combine several. Use `--n-procs` to fan the generator call out across multiple worker processes.

???+ question "But Why?"

    This can be helpful if you are still debugging your generator, or you only care about viewing interactive assets (see the later section on [Trendify Viewer](#trendify-viewer))

### Rendering Assets

`trendify render` reads the records already written to `trendify.db` and produces CSV tables and Matplotlib images, one set of assets per tag, in `<output-directory>/assets`:

``` bash linenums="0"
trendify render --output-directory ./data/trendify
```

### Running In One Step

`trendify run` combines the two steps above:

``` bash linenums="0"
trendify run \
    --input-directories "./data/models/*" \
    --record-generator docs/example_generator.py:generate_records \
    --output-directory ./data/trendify
```

### Trendify Viewer

`trendify viewer` launches a local web dashboard for browsing a `trendify.db` file's records interactively, by tag, table, or plot:

``` bash linenums="0"
trendify viewer ./data/trendify/trendify.db
```

### Embedding the Viewer in Your Own Site

The viewer is an ordinary FastAPI app, so an existing FastAPI site can serve it and show it in an `<iframe>`:

``` python linenums="0"
from fastapi import FastAPI
from trendify.viewer.app import create_app

site = FastAPI()
site.mount("/viz", create_app("data/trendify/trendify.db", show_db_path=False))
```

``` html linenums="0"
<iframe src="/viz/" title="Trendify viewer" allow="fullscreen; clipboard-write"
        style="width: 100%; height: 80vh; border: 0"></iframe>
```

- **Where it lives:** a path prefix (as above) or its own hostname (`Host("viewer.example.com", app=...)`) both work, and your site's startup needs no changes. `show_db_path=False` keeps the server's file path out of the page.
- **Access control:** the viewer has no login of its own, so put it behind your site's. A small ASGI wrapper around the mounted app protects its pages and data in one place.
- **CORS:** not needed for an iframe, because the viewer only talks to its own address. Only if scripts on _your_ page fetch from the viewer's API, pass `cors_origins=["https://your-site.example"]`.
- **Security headers:** if your site sets `X-Frame-Options` or `frame-ancestors`, allow framing on the viewer's path. If it sets a Content Security Policy, the viewer's pages need one that allows inline scripts and styles and `unsafe-eval`, for example `script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:`.
- **Other sites:** browsers that block third-party storage can't save the viewer's theme and layout when it is framed from a different site. It still works; those settings just reset on reload.

---

!!! success

    You can now write a `RecordGenerator` and run it end to end:

    - `generate` to write records
    - `render` for static CSV tables and plots
    - `run` to do both in one step
    - `viewer` to browse the results in a live dashboard.

    Point `--record-generator` at your own function and `--input-directories` at your real raw data to automate record creation in your project.
