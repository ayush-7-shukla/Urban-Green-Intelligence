from pydantic import BaseModel, Field


class ForecastCell(BaseModel):
    grid_id: str
    region_name: str
    predicted_LST_Celsius: float | None
    actual_LST_Celsius_retrospective: float | None = None
    prediction_error_predicted_minus_actual_Celsius: float | None = None
    availability_status: str = "available"


class Coverage(BaseModel):
    expected_grid_cells: int = 400
    available_grid_cells: int
    missing_grid_cells: int
    coverage_pct: float


class InferenceRequest(BaseModel):
    model_id: str = Field(min_length=1, max_length=64)
    record_id: str = Field(min_length=8, max_length=128)
