"""Append verified stage outcomes to the project's continuity documents."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def record_stage(stage: str, result: Any, *, methodology: str | None = None,
                 decision: str | None = None) -> None:
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    progress = Path("PROGRESS.md")
    block = [f"\n### {stage} — {stamp}", "", f"```json\n{json.dumps(result, indent=2, default=str)}\n```", ""]
    with progress.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(block))
    if methodology:
        path = Path("METHODOLOGY.md")
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"\n\n## Recorded stage: {stage}\n\n{methodology}\n")
    if decision:
        path = Path("DECISIONS.md")
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"\n| Recorded {stamp} | {decision} | | |")
