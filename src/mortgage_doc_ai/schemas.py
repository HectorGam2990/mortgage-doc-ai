"""Data shapes shared by every step of the pipeline."""

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class DocType(StrEnum):
    LOAN_APPLICATION = "loan_application"
    PAY_STUB = "pay_stub"
    W2 = "w2"
    BANK_STATEMENT = "bank_statement"
    PHOTO_ID = "photo_id"
    UNKNOWN = "unknown"


# The fields we want from each document, and how to parse each one.
FIELDS: dict[DocType, dict[str, str]] = {
    DocType.LOAN_APPLICATION: {
        "borrower_name": "text",
        "application_date": "date",
        "stated_monthly_income": "money",
        "monthly_debts": "money",
        "proposed_housing_payment": "money",
        "purchase_price": "money",
        "loan_amount": "money",
        "cash_to_close": "money",
    },
    DocType.PAY_STUB: {
        "borrower_name": "text",
        "employer": "text",
        "pay_date": "date",
        "pay_frequency": "frequency",
        "gross_pay": "money",
        "total_deductions": "money",
        "net_pay": "money",
        "ytd_gross": "money",
    },
    DocType.W2: {
        "borrower_name": "text",
        "employer": "text",
        "tax_year": "year",
        "wages": "money",
    },
    DocType.BANK_STATEMENT: {
        "borrower_name": "text",
        "statement_end": "date",
        "beginning_balance": "money",
        "total_deposits": "money",
        "total_withdrawals": "money",
        "ending_balance": "money",
        "largest_deposit": "money",
    },
    DocType.PHOTO_ID: {
        "borrower_name": "text",
        "expiration_date": "date",
    },
    DocType.UNKNOWN: {},
}

FieldName = Literal[
    "borrower_name", "application_date", "stated_monthly_income", "monthly_debts",
    "proposed_housing_payment", "purchase_price", "loan_amount", "cash_to_close",
    "employer", "pay_date", "pay_frequency", "gross_pay", "total_deductions", "net_pay",
    "ytd_gross", "tax_year", "wages", "statement_end", "beginning_balance",
    "total_deposits", "total_withdrawals", "ending_balance", "largest_deposit",
    "expiration_date",
]  # fmt: skip


class RawField(BaseModel):
    """One value exactly as an extraction engine returned it."""

    name: FieldName
    value: str = Field(description="The value only, copied as printed.")
    quote: str = Field(description="The full printed line that proves the value, copied verbatim.")
    page: int = Field(description="Page number, starting at 1.")


class RawExtraction(BaseModel):
    """What an engine must return. Also the schema enforced on the AI model."""

    doc_type: DocType
    fields: list[RawField]


class Box(BaseModel):
    """Position on the page as fractions from 0 to 1."""

    x0: float
    y0: float
    x1: float
    y1: float


FieldValue = Decimal | date | int | str


class VerifiedField(BaseModel):
    name: str
    raw: str
    value: FieldValue | None
    quote: str
    page: int
    box: Box | None = None
    verified: bool
    problem: str | None = None


class Document(BaseModel):
    filename: str
    doc_type: DocType
    engine: str
    used_ocr: bool
    page_count: int
    fields: list[VerifiedField]
    organized_as: str = ""

    def get(self, name: str) -> FieldValue | None:
        """Only verified values may reach the calculations."""
        for field in self.fields:
            if field.name == name and field.verified:
                return field.value
        return None


class Level(StrEnum):
    PASS = "pass"
    REVIEW = "review"
    MISSING = "missing"


class Check(BaseModel):
    level: Level
    title: str
    detail: str


class Status(StrEnum):
    READY = "ready_for_underwriter"
    ATTENTION = "needs_attention"
    INCOMPLETE = "incomplete"


class CaseReport(BaseModel):
    borrower: str
    status: Status
    monthly_income: Decimal | None = None
    dti: Decimal | None = None
    housing_ratio: Decimal | None = None
    ltv: Decimal | None = None
    documents: list[Document]
    checks: list[Check]
