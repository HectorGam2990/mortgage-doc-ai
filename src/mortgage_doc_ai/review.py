"""Plain Python rules that compare the documents with each other.

The AI model never decides anything here. The result only tells a person where to look:
this code does not approve or deny a loan.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .schemas import FIELDS, CaseReport, Check, DocType, Document, Level, Status

LABELS = {
    DocType.LOAN_APPLICATION: "Loan application",
    DocType.PAY_STUB: "Pay stub",
    DocType.W2: "W-2",
    DocType.BANK_STATEMENT: "Bank statement",
    DocType.PHOTO_ID: "Photo ID",
    DocType.UNKNOWN: "Unknown document",
}
REQUIRED = [kind for kind in LABELS if kind is not DocType.UNKNOWN]
SORT_DATE = {
    DocType.LOAN_APPLICATION: "application_date",
    DocType.PAY_STUB: "pay_date",
    DocType.W2: "tax_year",
    DocType.BANK_STATEMENT: "statement_end",
    DocType.PHOTO_ID: "expiration_date",
}


@dataclass(frozen=True)
class Policy:
    """Review thresholds. Every lender sets its own, so nothing is hardcoded below."""

    dti_review: Decimal = Decimal("36")
    dti_high: Decimal = Decimal("45")
    income_tolerance: Decimal = Decimal("0.05")
    history_tolerance: Decimal = Decimal("0.15")
    large_deposit_share: Decimal = Decimal("0.50")
    pay_stub_max_age_days: int = 30
    statement_max_age_days: int = 60


def money(value: Decimal) -> str:
    return f"${value:,.2f}"


def percent(part: Decimal, whole: Decimal) -> Decimal:
    return (part / whole * 100).quantize(Decimal("0.1"))


def name_key(name: str) -> tuple[str, str]:
    """First and last name without accents, middle names or suffixes."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    if "," in plain:
        last, first = plain.split(",", 1)
        plain = f"{first} {last}"
    parts = [p for p in re.findall(r"[a-z'-]+", plain) if p not in {"jr", "sr", "ii", "iii"}]
    return (parts[0], parts[-1]) if parts else ("", "")


def latest(documents: list[Document], kind: DocType) -> Document | None:
    options = [d for d in documents if d.doc_type is kind]
    if not options:
        return None

    def order(doc: Document) -> str:
        value = doc.get(SORT_DATE[kind])
        return str(value) if value is not None else ""

    return max(options, key=order)


class Reviewer:
    def __init__(self, documents: list[Document], policy: Policy | None = None):
        self.documents = documents
        self.policy = policy or Policy()
        self.checks: list[Check] = []
        self.docs = {kind: latest(documents, kind) for kind in REQUIRED}

    def _value(self, kind: DocType, name: str):
        doc = self.docs[kind]
        return doc.get(name) if doc else None

    def _add(self, ok: bool, title: str, detail: str) -> None:
        self.checks.append(
            Check(level=Level.PASS if ok else Level.REVIEW, title=title, detail=detail)
        )

    def run(self) -> CaseReport:
        self._completeness()
        self._names()
        income = self._income()
        dti, housing = self._debt_ratios(income)
        ltv = self._loan_to_value()
        self._assets(income)
        self._dates()

        levels = {check.level for check in self.checks}
        status = Status.READY
        if Level.MISSING in levels:
            status = Status.INCOMPLETE
        elif Level.REVIEW in levels:
            status = Status.ATTENTION
        order = [Level.MISSING, Level.REVIEW, Level.PASS]
        self.checks.sort(key=lambda check: order.index(check.level))
        return CaseReport(
            borrower=self._borrower(),
            status=status,
            monthly_income=income,
            dti=dti,
            housing_ratio=housing,
            ltv=ltv,
            documents=self.documents,
            checks=self.checks,
        )

    def _borrower(self) -> str:
        for kind in REQUIRED:
            if name := self._value(kind, "borrower_name"):
                return str(name)
        return "Unknown borrower"

    def _completeness(self) -> None:
        for kind in REQUIRED:
            if self.docs[kind] is None:
                self.checks.append(
                    Check(
                        level=Level.MISSING,
                        title=f"{LABELS[kind]} is missing",
                        detail="Request this document from the borrower.",
                    )
                )
        for doc in self.documents:
            if doc.doc_type is DocType.UNKNOWN:
                self._add(False, "Unknown document", f"{doc.filename} needs manual sorting.")
                continue
            for field in doc.fields:
                if not field.verified:
                    self._add(
                        False,
                        f"{LABELS[doc.doc_type]}: check {field.name.replace('_', ' ')}",
                        f'Read as "{field.raw}". {field.problem} It was not used.',
                    )
            absent = [n for n in FIELDS[doc.doc_type] if n not in {f.name for f in doc.fields}]
            if absent:
                names = ", ".join(n.replace("_", " ") for n in absent)
                self._add(False, f"{LABELS[doc.doc_type]}: data not found", f"Missing: {names}.")

    def _names(self) -> None:
        names = {
            LABELS[doc.doc_type]: str(name)
            for doc in self.documents
            if (name := doc.get("borrower_name"))
        }
        if len(names) < 2:
            return
        same = len({name_key(name) for name in names.values()}) == 1
        detail = (
            "The same borrower appears on every document."
            if same
            else "; ".join(f"{label}: {name}" for label, name in names.items())
        )
        self._add(same, "Names match" if same else "Names do not match", detail)

    def _income(self) -> Decimal | None:
        gross = self._value(DocType.PAY_STUB, "gross_pay")
        periods = self._value(DocType.PAY_STUB, "pay_frequency")
        if gross is None or periods is None:
            return None
        income = (gross * periods / 12).quantize(Decimal("0.01"))

        deductions = self._value(DocType.PAY_STUB, "total_deductions")
        net = self._value(DocType.PAY_STUB, "net_pay")
        if deductions is not None and net is not None:
            ok = gross - deductions == net
            self._add(
                ok,
                "Pay stub adds up" if ok else "Pay stub does not add up",
                f"{money(gross)} gross - {money(deductions)} deductions, net {money(net)}.",
            )

        stated = self._value(DocType.LOAN_APPLICATION, "stated_monthly_income")
        if stated is not None:
            ok = stated <= income * (1 + self.policy.income_tolerance)
            self._add(
                ok,
                "Stated income is supported" if ok else "Stated income is higher than documented",
                f"Application: {money(stated)} a month. Pay stub: {money(income)} a month.",
            )

        ytd = self._value(DocType.PAY_STUB, "ytd_gross")
        paid = self._value(DocType.PAY_STUB, "pay_date")
        if ytd is not None and paid is not None:
            months = Decimal(paid.timetuple().tm_yday) / 365 * 12
            self._compare_history("Year-to-date pay", ytd / months, income)
        wages = self._value(DocType.W2, "wages")
        if wages is not None:
            self._compare_history("W-2 wages", wages / 12, income)
        return income

    def _compare_history(self, source: str, monthly: Decimal, income: Decimal) -> None:
        ok = monthly >= income * (1 - self.policy.history_tolerance)
        self._add(
            ok,
            f"{source}: consistent with income" if ok else f"{source}: lower than current income",
            f"Average of {money(monthly)} a month against {money(income)} now.",
        )

    def _debt_ratios(self, income: Decimal | None) -> tuple[Decimal | None, Decimal | None]:
        debts = self._value(DocType.LOAN_APPLICATION, "monthly_debts")
        housing = self._value(DocType.LOAN_APPLICATION, "proposed_housing_payment")
        if not income or debts is None or housing is None:
            return None, None
        dti = percent(debts + housing, income)
        if dti > self.policy.dti_high:
            title = f"DTI is above {self.policy.dti_high}%"
        elif dti > self.policy.dti_review:
            title = f"DTI is above {self.policy.dti_review}%"
        else:
            title = "DTI is within the base limit"
        self._add(
            dti <= self.policy.dti_review,
            title,
            f"({money(housing)} housing + {money(debts)} debts) / {money(income)} = {dti}%.",
        )
        return dti, percent(housing, income)

    def _loan_to_value(self) -> Decimal | None:
        loan = self._value(DocType.LOAN_APPLICATION, "loan_amount")
        price = self._value(DocType.LOAN_APPLICATION, "purchase_price")
        return percent(loan, price) if loan is not None and price else None

    def _assets(self, income: Decimal | None) -> None:
        bank = DocType.BANK_STATEMENT
        start = self._value(bank, "beginning_balance")
        added = self._value(bank, "total_deposits")
        spent = self._value(bank, "total_withdrawals")
        end = self._value(bank, "ending_balance")
        if None not in (start, added, spent, end):
            ok = start + added - spent == end
            self._add(
                ok,
                "Bank statement adds up" if ok else "Bank statement does not add up",
                f"{money(start)} + {money(added)} - {money(spent)}, ending {money(end)}.",
            )
        needed = self._value(DocType.LOAN_APPLICATION, "cash_to_close")
        if needed is not None and end is not None:
            ok = end >= needed
            self._add(
                ok,
                "Funds cover cash to close" if ok else "Funds do not cover cash to close",
                f"Balance {money(end)}, needed {money(needed)}.",
            )
        largest = self._value(bank, "largest_deposit")
        if income and largest is not None:
            limit = income * self.policy.large_deposit_share
            ok = largest <= limit
            self._add(
                ok,
                "No unusually large deposits" if ok else "Large deposit needs an explanation",
                f"Largest deposit {money(largest)}. Review limit {money(limit)}.",
            )

    def _dates(self) -> None:
        applied = self._value(DocType.LOAN_APPLICATION, "application_date")
        if applied is None:
            return
        expires = self._value(DocType.PHOTO_ID, "expiration_date")
        if expires is not None:
            ok = expires >= applied
            self._add(ok, "ID is valid" if ok else "ID is expired", f"Expires {expires:%b %d, %Y}.")
        self._age("Pay stub", applied, self._value(DocType.PAY_STUB, "pay_date"),
                  self.policy.pay_stub_max_age_days)  # fmt: skip
        self._age("Bank statement", applied, self._value(DocType.BANK_STATEMENT, "statement_end"),
                  self.policy.statement_max_age_days)  # fmt: skip

    def _age(self, label: str, applied: date, issued: date | None, limit: int) -> None:
        if issued is None:
            return
        days = (applied - issued).days
        ok = days <= limit
        self._add(
            ok,
            f"{label} is recent" if ok else f"{label} is too old",
            f"Dated {issued:%b %d, %Y}, {max(days, 0)} days before the application.",
        )
