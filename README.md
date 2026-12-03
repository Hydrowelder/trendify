<p align="center">
    <img alt="Trendify" src="https://raw.githubusercontent.com/Hydrowelder/trendify/refs/heads/main/docs/assets/read-me-banner.png" style="width: 100%">
</p>

# trendify: Efficient Plotting and Table Building

<p align="center">
  <a href="https://pypi.org/project/trendify2"><img src="https://img.shields.io/pypi/v/trendify2.svg?cacheSeconds=300" alt="PyPI version"></a>
  <a href="https://pypi.org/project/trendify2"><img src="https://img.shields.io/pypi/pyversions/trendify2.svg?cacheSeconds=86400" alt="Python versions"></a>
  <a href="https://github.com/Hydrowelder/trendify/actions/workflows/publish.yml"><img src="https://github.com/Hydrowelder/trendify/actions/workflows/publish.yml/badge.svg?branch=main" alt="Tests & Release Status"></a>
  <a href="https://github.com/astral-sh/uv"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json" alt="uv"></a>
  <a href="https://github.com/astral-sh/ruff"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json" alt="Ruff"></a>
  <a href="https://github.com/astral-sh/ty"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ty/main/assets/badge/v0.json" alt="ty"></a>
  <a href="https://docs.pydantic.dev/latest"><img src="https://img.shields.io/badge/Pydantic-v2-FF43A1?logo=pydantic&logoColor=white" alt="Pydantic v2"></a>
  <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License"></a>
  <a href="https://hydrowelder.github.io/trendify"><img src="https://img.shields.io/badge/docs-GitHub_Pages-blue.svg" alt="Documentation"></a>
  <a href="https://pepy.tech/projects/trendify"><img src="https://static.pepy.tech/personalized-badge/trendify?period=monthly&units=INTERNATIONAL_SYSTEM&left_color=GREY&right_color=BLUE&left_text=downloads%2Fmonth" alt="PyPI Downloads"></a>
</p>

---

## Installation

Install the package via your preferred manager:

```bash linenums="0"
uv add trendify2
```

or with `pip`:

```bash linenums="0"
pip install trendify2
```

---

## Core Features

- **Built to scale**: process thousands of runs without holding every run's data in memory at once. Throughput stays flat whether you have dozens of runs or tens of thousands.
- **Typed records, no migrations**: points, traces, tables, and histograms are validated [Pydantic](https://docs.pydantic.dev/latest/) models. Add your own record types anytime without writing a schema migration.
- **Parallelizable**: `trendify generate` can fan your processing function out across multiple CPU cores with `--n-procs`, with multiprocessing-safe logging that funnels every worker's output through a single queue.
- **Static assets or a live dashboard**: render tagged data straight to Matplotlib images and CSV tables with `trendify render`, or launch an interactive FastAPI dashboard with `trendify viewer` to browse tags, tables, and interactive plots in the browser.

---

## Why use `trendify`?

- **Scalable.** Throughput stays flat whether you're processing dozens of runs or tens of thousands.
- **Memory efficient.** Each run is processed once and cached on disk, nothing needs to stay open or held in memory for the whole sweep. This is critical for processing large amounts of data with less memory than is available when batch processing.
- **Flexible output.** Render static Matplotlib images and CSV tables for a report, or browse the same data interactively in a live dashboard.
