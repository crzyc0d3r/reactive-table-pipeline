"""A tiny reactive table: columns that run logic, not just store values.

A normal table is a passive store -- any logic that operates on a row runs
in an external service and writes results back through webhooks and sync
jobs. This engine collapses that glue into the table itself:

- an **enrichment/workflow column** holds a function; it receives the full
  row and writes its outputs back into columns on the same row;
- a column can declare an **auto-run condition**, so it only fires once the
  inputs it needs are filled in;
- a column can **watch** another column and re-run whenever the watched
  value changes -- chaining steps without webhooks.

Everything is pure standard library.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional


@dataclass
class Column:
    """One table column.

    kind:
      - "static": plain stored value.
      - "enrichment" / "workflow": ``fn(cells) -> dict`` runs against the row
        and its outputs are written back in place.
    """

    name: str
    kind: str = "static"
    fn: Optional[Callable[[dict], dict]] = None
    outputs: Optional[list[str]] = None      # columns written back (default: [name])
    watch: Optional[str] = None              # re-run when this column changes
    condition: Optional[Callable[[dict], bool]] = None  # auto-run gate


class Table:
    def __init__(self, name: str, columns: list[Column], verbose: bool = True):
        self.name = name
        self.columns = list(columns)
        self.rows: list[dict] = []
        self.verbose = verbose
        self.events: list[str] = []

    # ------------------------------------------------------------ metadata
    @property
    def computed_columns(self) -> list[Column]:
        return [c for c in self.columns if c.kind != "static"]

    def field_names(self) -> list[str]:
        fields: list[str] = []
        for col in self.columns:
            names = [col.name] if col.kind == "static" else (col.outputs or [col.name])
            for n in names:
                if n not in fields:
                    fields.append(n)
        return fields

    # ------------------------------------------------------------ mutation
    def insert(self, **values) -> int:
        row = {
            "id": len(self.rows) + 1,
            "cells": {f: None for f in self.field_names()},
            "ran": {},
        }
        row["cells"].update(values)
        self.rows.append(row)
        self._log(f"row {row['id']} inserted")
        self._react(row)
        return row["id"]

    def set(self, row_id: int, column: str, value) -> None:
        row = self.rows[row_id - 1]
        if row["cells"].get(column) == value:
            return
        row["cells"][column] = value
        self._log(f"row {row_id}: {column} <- {value!r}")
        self._react(row)

    def get(self, row_id: int, column: str):
        return self.rows[row_id - 1]["cells"].get(column)

    # ------------------------------------------------------------ reaction
    def _fingerprint(self, row: dict, col: Column) -> str:
        if col.watch:
            return repr(row["cells"].get(col.watch))
        return "once"

    def _should_run(self, row: dict, col: Column) -> bool:
        cells = row["cells"]
        if col.condition is not None and not col.condition(dict(cells)):
            return False
        last = row["ran"].get(col.name)
        if col.watch:
            if cells.get(col.watch) is None:
                return False
            return self._fingerprint(row, col) != last
        return last is None

    def _react(self, row: dict) -> None:
        """Run every computed column whose trigger is satisfied, until stable."""
        guard = 0
        progress = True
        while progress and guard < 25:
            progress = False
            guard += 1
            for col in self.computed_columns:
                if not self._should_run(row, col):
                    continue
                self._log(f"row {row['id']}: {col.kind} column '{col.name}' running")
                result = col.fn(dict(row["cells"]))
                if not isinstance(result, dict):
                    result = {col.name: result}
                row["ran"][col.name] = self._fingerprint(row, col)
                for out in col.outputs or [col.name]:
                    value = result.get(out)
                    if row["cells"].get(out) != value:
                        row["cells"][out] = value
                        self._log(f"row {row['id']}:   -> {out} = {_short(value)}")
                progress = True

    # ------------------------------------------------------------- display
    def _log(self, message: str) -> None:
        self.events.append(message)
        if self.verbose:
            print(f"  [{self.name}] {message}")

    def show(self, fields: list[str] | None = None, width: int = 20) -> None:
        fields = fields or self.field_names()
        header = " | ".join(f"{f[:width]:<{width}}" for f in ["id"] + fields)
        print(header)
        print("-" * len(header))
        for row in self.rows:
            cells = [str(row["id"])] + [_short(row["cells"].get(f), width) for f in fields]
            print(" | ".join(f"{c:<{width}}" for c in cells))
        print()


def _short(value, width: int = 40) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\n", " ")
    return text if len(text) <= width else text[: width - 1] + "…"
