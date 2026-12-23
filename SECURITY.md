# Security Policy

## Reporting a vulnerability

Please do not report a vulnerability in a public issue. Report it privately through [GitHub's private vulnerability reporting](https://github.com/Hydrowelder/trendify/security/advisories/new) for this repository, with the version of trendify you used, what you found, and the steps to reproduce it.

A fix is released as a new version, and its changelog entry says it is a security fix.

## Supported versions

Only the latest release on [PyPI](https://pypi.org/project/trendify2/) receives security fixes.

## What is in scope

trendify reads data products and databases that can come from someone else, and it runs a local web viewer, so these are the areas where a report matters most:

- The viewer's server, including anything that lets a request from another machine, or from a web page open in your browser, read or write files it should not.
- Reading data products and the database in a trendify output folder, where a crafted file should never be able to run code.
- Writing plots and tables, where a crafted tag or name should never be able to write outside the folder it was given.

A vulnerability in a dependency, such as Matplotlib, Plotly or FastAPI, is best reported to that project. Please tell us as well if trendify's use of it makes the problem worse.
