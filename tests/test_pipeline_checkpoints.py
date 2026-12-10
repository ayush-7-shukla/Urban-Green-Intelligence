from pathlib import Path

from src.export_manager import ExportManager
from src.pipeline import _interval_outputs_verified, _verified_interval_outputs


def test_memory_split_checkpoints_resume_from_verified_child_intervals(tmp_path: Path):
    manager = ExportManager(database=tmp_path / "checkpoints.sqlite", output_dir=tmp_path / "raw")
    manager._record("landsat_qa_audit_20200101_20200105", dataset="landsat_qa_audit",
                    start_date="2020-01-01", end_date="2020-01-05", status="failed", retry_count=1)
    leaves = [
        ("2020-01-01", "2020-01-02"), ("2020-01-02", "2020-01-03"),
        ("2020-01-03", "2020-01-04"), ("2020-01-04", "2020-01-05"),
    ]
    for index, (start, end) in enumerate(leaves):
        output = tmp_path / f"child_{index}.csv"
        output.write_text(f"grid_id,value\ng{index},1\n", encoding="utf-8")
        batch_id = f"landsat_qa_audit_{start.replace('-', '')}_{end.replace('-', '')}"
        manager._record(batch_id, dataset="landsat_qa_audit", start_date=start, end_date=end,
                        status="verified", retry_count=0, output_path=str(output),
                        output_sha256=ExportManager._sha256(output))

    assert _interval_outputs_verified(manager, "landsat_qa_audit", "2020-01-01", "2020-01-05")
    paths = _verified_interval_outputs(manager, "landsat_qa_audit", "2020-01-01", "2020-01-05")
    assert len(paths) == 4
