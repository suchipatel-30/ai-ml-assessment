# Phase 1 — File Processing Engine

A small Python package that reads CSV, JSON, and TXT files, applies a configurable transformation pipeline, and writes JSON output.

## Requirements

- Python 3.10 or newer

## Install and run

From this directory:

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
fileengine process sample_data/employees.csv sample_data/orders.json sample_data/notes.txt
```

Processed files are written to `output/`. To run the test suite, use `python -m pytest`.

## Configuration

The environment defaults to `dev`. Set `FILEENGINE_ENV` to `dev`, `staging`, or `prod`, or pass `--env prod` to the command. Individual settings can be overridden with `FILEENGINE_<SETTING>` variables, such as `FILEENGINE_LOG_LEVEL=ERROR`.

## Project structure

- `src/fileengine/readers/`, `transformers/`, and `writers/` contain the processing plugins.
- `src/fileengine/processor.py` runs the pipeline; `bootstrap.py` wires it together.
- `examples/` contains small OOP and dependency-injection examples.

See `tests/` for examples of adding a new reader or transformer.
