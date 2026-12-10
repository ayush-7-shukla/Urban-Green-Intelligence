from src.export_manager import ExportManager


def test_export_checkpoint_persists_status_and_retry_count(tmp_path):
    manager = ExportManager(database=tmp_path / "checkpoints.sqlite", output_dir=tmp_path / "raw")
    manager._record("pilot_01", dataset="sentinel2", start_date="2025-04-01", end_date="2025-05-01",
                    status="failed", retry_count=2, error_message="memory limit")
    row = manager.status("pilot_01")
    assert row["dataset"] == "sentinel2"
    assert row["status"] == "failed"
    assert row["retry_count"] == 2
    assert row["error_message"] == "memory limit"
