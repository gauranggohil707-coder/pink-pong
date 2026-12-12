"""ORM models for invoices, transactions, predictions, forecast points, and alerts.

Date convention:
All date and timestamp columns are stored consistently as ISO-8601 strings
(`YYYY-MM-DD` for calendar dates, `YYYY-MM-DDTHH:MM:SSZ` for UTC timestamps)
so SQLite sorting, comparison, and JSON serialization stay uniform and predictable.
"""

from sqlalchemy import Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.db import Base


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("owner_id", "invoice_id", name="uq_invoices_owner_invoice_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invoice_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    customer_id: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_name: Mapped[str] = mapped_column(String(255), nullable=False)
    invoice_date: Mapped[str] = mapped_column(String(10), nullable=False)
    due_date: Mapped[str] = mapped_column(String(10), nullable=False)
    paid_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="USD")
    payment_terms_days: Mapped[int] = mapped_column(Integer, nullable=False)
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_at: Mapped[str] = mapped_column(String(32), nullable=False)

    prediction: Mapped["Prediction | None"] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
        uselist=False,
    )


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("owner_id", "date", name="uq_transactions_owner_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    inflow: Mapped[float] = mapped_column(Float, nullable=False)
    outflow: Mapped[float] = mapped_column(Float, nullable=False)
    opening_balance: Mapped[float | None] = mapped_column(Float, nullable=True)


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        UniqueConstraint("owner_id", "invoice_id", name="uq_predictions_owner_invoice_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invoice_db_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("invoices.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    invoice_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    late_probability: Mapped[float] = mapped_column(Float, nullable=False)
    expected_days_late: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_pay_date: Mapped[str] = mapped_column(String(10), nullable=False)
    suggestion: Mapped[str] = mapped_column(String(255), nullable=False)
    computed_at: Mapped[str] = mapped_column(String(32), nullable=False)

    invoice: Mapped[Invoice] = relationship(back_populates="prediction")


class ForecastPointModel(Base):
    __tablename__ = "forecast_points"
    __table_args__ = (
        UniqueConstraint("owner_id", "date", name="uq_forecast_owner_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    predicted_balance: Mapped[float] = mapped_column(Float, nullable=False)
    lower: Mapped[float] = mapped_column(Float, nullable=False)
    upper: Mapped[float] = mapped_column(Float, nullable=False)
    computed_at: Mapped[str] = mapped_column(String(32), nullable=False)


class AlertModel(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[str] = mapped_column(String(32), nullable=False)
