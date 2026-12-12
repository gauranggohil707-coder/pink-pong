"""Pydantic v2 response and error schemas matching the API contract."""

from typing import Literal
from pydantic import BaseModel, Field


class UploadResponse(BaseModel):
    status: Literal["ok"]
    invoices_count: int = Field(ge=0)
    transactions_days: int = Field(ge=0)


class ForecastPoint(BaseModel):
    date: str
    predicted_balance: float
    lower: float
    upper: float


class Alert(BaseModel):
    type: Literal["shortfall", "critical"]
    date: str
    message: str


class ForecastResponse(BaseModel):
    horizon_days: int = Field(ge=1, le=90)
    forecast: list[ForecastPoint]
    alerts: list[Alert]


class InvoiceRisk(BaseModel):
    invoice_id: str
    customer: str
    amount: float
    currency: str = "USD"
    late_probability: float = Field(ge=0.0, le=1.0)
    expected_pay_date: str
    suggestion: str


class AlertsResponse(BaseModel):
    alerts: list[Alert]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    models_loaded: bool
    data_loaded: bool


class ValidationErrorResponse(BaseModel):
    detail: str
    errors: list[str]
