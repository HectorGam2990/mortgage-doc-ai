"""Fictional borrower files, generated in code. No real person's data is used."""

import io
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

INK, MUTED, RULE = HexColor("#1b1f23"), HexColor("#5c6670"), HexColor("#c9ced3")
WIDTH, HEIGHT = letter


@dataclass
class Sheet:
    """One page: a header, then rows of (label, value, optional second value)."""

    issuer: str
    title: str
    rows: list[tuple[str, ...]]
    note: str = "FICTIONAL SAMPLE - NOT A REAL DOCUMENT"
    color: str = "#23415e"
    table: list[tuple[str, str, str]] = field(default_factory=list)

    def pdf(self) -> bytes:
        out = io.BytesIO()
        page = canvas.Canvas(out, pagesize=letter, invariant=1)
        page.setFillColor(HexColor(self.color))
        page.rect(0, HEIGHT - 92, WIDTH, 92, fill=1, stroke=0)
        page.setFillColor(HexColor("#ffffff"))
        page.setFont("Helvetica-Bold", 19)
        page.drawString(54, HEIGHT - 48, self.issuer)
        page.setFont("Helvetica", 12)
        page.drawString(54, HEIGHT - 70, self.title)
        y = HEIGHT - 128
        for label, *values in self.rows:
            page.setFillColor(MUTED)
            page.setFont("Helvetica", 11)
            page.drawString(54, y, label)
            page.setFillColor(INK)
            page.setFont("Helvetica-Bold", 11)
            for index, value in enumerate(values):
                page.drawString(300 + index * 130, y, value)
            page.setStrokeColor(RULE)
            page.line(54, y - 9, WIDTH - 54, y - 9)
            y -= 27
        if self.table:
            y -= 10
            page.setFont("Helvetica-Bold", 11)
            page.drawString(54, y, "Transactions")
            page.setFont("Helvetica", 10.5)
            for day, text, amount in self.table:
                y -= 20
                page.drawString(54, y, day)
                page.drawString(110, y, text)
                page.drawRightString(WIDTH - 54, y, amount)
        page.setFillColor(MUTED)
        page.setFont("Helvetica", 9)
        page.drawString(54, 40, self.note)
        page.save()
        return out.getvalue()


def as_scan(data: bytes) -> bytes:
    """Flatten a PDF into a slightly crooked gray image, like an office scanner."""
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        image = pdf.pages[0].to_image(resolution=170).original.convert("L")
    image = image.rotate(0.25, fillcolor=255)
    jpeg = io.BytesIO()
    image.save(jpeg, "JPEG", quality=70)
    out = io.BytesIO()
    page = canvas.Canvas(out, pagesize=letter, invariant=1)
    page.drawImage(ImageReader(jpeg), 0, 0, WIDTH, HEIGHT)
    page.save()
    return out.getvalue()


def application(name, date, income, debts, housing, price, loan, cash) -> bytes:
    return Sheet(
        "Harbor Sample Lending",
        "Loan Application Summary",
        [
            ("Borrower name", name),
            ("Social Security number", "000-12-3456"),
            ("Application date", date),
            ("Gross monthly income", income),
            ("Monthly debts", debts),
            ("Proposed housing payment", housing),
            ("Purchase price", price),
            ("Loan amount", loan),
            ("Cash to close", cash),
        ],
    ).pdf()


def pay_stub(name, employer, date, frequency, gross, deductions, net, ytd) -> bytes:
    return Sheet(
        employer,
        "Earnings Statement",
        [
            ("Employee name", name),
            ("Employer", employer),
            ("Pay date", date),
            ("Pay frequency", frequency),
            ("Earnings", "Current", "Year to date"),
            ("Gross pay", gross, ytd),
            ("Total deductions", deductions),
            ("Net pay", net),
        ],
        color="#5a4632",
    ).pdf()


def w2(name, employer, year, wages) -> bytes:
    return Sheet(
        "Form W-2 sample",
        "Wage and Tax Statement",
        [
            ("Tax year", year),
            ("Employee name", name),
            ("Employee SSN", "000-12-3456"),
            ("Employer name", employer),
            ("1 Wages, tips, other compensation", wages),
        ],
        color="#3f3f46",
    ).pdf()


def bank(name, period, start, deposits, withdrawals, end, table) -> bytes:
    return Sheet(
        "Lakeside Example Bank",
        "Checking Statement",
        [
            ("Account holder", name),
            ("Statement period", period),
            ("Beginning balance", start),
            ("Total deposits", deposits),
            ("Total withdrawals", withdrawals),
            ("Ending balance", end),
        ],
        color="#17483b",
        table=table,
    ).pdf()


def photo_id(name, expires) -> bytes:
    return Sheet(
        "State of Example",
        "Driver License",
        [("Name", name), ("License number", "SAMPLE-0001"), ("Expires", expires)],
        color="#4a2f57",
    ).pdf()


def build_cases() -> dict[str, list[tuple[str, bytes]]]:
    return {
        "clean-file": [
            ("scan_001.pdf", application(
                "Jordan Rivera", "12/14/2026", "$8,400.00", "$420.00", "$2,310.00",
                "$385,000.00", "$308,000.00", "$84,600.00")),
            ("IMG_2231.pdf", pay_stub(
                "Jordan Rivera", "Northwind Sample Clinic", "12/11/2026", "Semimonthly",
                "4,200.00", "1,092.00", "3,108.00", "96,600.00")),
            ("taxes final.pdf", w2(
                "Jordan A. Rivera", "Northwind Sample Clinic", "2025", "97,150.00")),
            ("november.pdf", bank(
                "Jordan Rivera", "11/01/2026 - 11/30/2026", "91,204.18", "6,216.00", "3,871.44",
                "93,548.74", [
                    ("11/03", "Mortgage savings transfer out", "-1,500.00"),
                    ("11/10", "Northwind Sample Clinic payroll", "+3,108.00"),
                    ("11/17", "Card payment", "-2,371.44"),
                    ("11/25", "Northwind Sample Clinic payroll", "+3,108.00")])),
            ("id.pdf", photo_id("Jordan Rivera", "08/19/2029")),
        ],
        "needs-attention": [
            ("application.pdf", application(
                "Casey Morgan", "12/15/2026", "$7,900.00", "$985.00", "$2,240.00",
                "$362,000.00", "$343,900.00", "$27,400.00")),
            ("paystub-scan.pdf", as_scan(pay_stub(
                "Casey Morgan", "Bluebird Example Freight", "12/11/2026", "Biweekly",
                "3,000.00", "744.00", "2,256.00", "75,000.00"))),
            ("w2-2025.pdf", w2("Casey Morgan", "Bluebird Example Freight", "2025", "71,880.00")),
            ("statement.pdf", bank(
                "Casey Morgan", "11/01/2026 - 11/30/2026", "14,310.22", "17,012.00", "2,905.10",
                "28,417.12", [
                    ("11/06", "Bluebird Example Freight payroll", "+2,256.00"),
                    ("11/12", "Counter deposit", "+12,500.00"),
                    ("11/18", "Card payment", "-2,905.10"),
                    ("11/20", "Bluebird Example Freight payroll", "+2,256.00")])),
            ("license.pdf", photo_id("Casey Morgan", "10/02/2026")),
        ],
        "incomplete-file": [
            ("app.pdf", application(
                "Sam Patel", "12/16/2026", "$6,500.00", "$310.00", "$1,875.00",
                "$298,000.00", "$253,300.00", "$50,900.00")),
            ("stub.pdf", pay_stub(
                "Samuel Patel", "Example Robotics", "10/30/2026", "Monthly",
                "6,500.00", "1,690.00", "4,810.00", "65,000.00")),
            ("dl.pdf", photo_id("Sam Patel", "03/04/2030")),
        ],
    }  # fmt: skip


def write_samples(folder: Path) -> None:
    for case, files in build_cases().items():
        (folder / case).mkdir(parents=True, exist_ok=True)
        for name, data in files:
            (folder / case / name).write_bytes(data)
