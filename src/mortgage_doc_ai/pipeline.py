"""Read, extract, verify, review and organize one borrower's documents."""

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .engines import Engine
from .reader import Page, read_pdf
from .review import LABELS, Policy, Reviewer
from .schemas import CaseReport, DocType, Document, FieldValue
from .verify import verify

FOLDERS = {
    DocType.LOAN_APPLICATION: "01_application",
    DocType.PAY_STUB: "02_income",
    DocType.W2: "02_income",
    DocType.BANK_STATEMENT: "03_assets",
    DocType.PHOTO_ID: "04_identity",
    DocType.UNKNOWN: "99_unsorted",
}
NAME_DATE = {
    DocType.LOAN_APPLICATION: "application_date",
    DocType.PAY_STUB: "pay_date",
    DocType.W2: "tax_year",
    DocType.BANK_STATEMENT: "statement_end",
}


@dataclass
class ProcessedCase:
    report: CaseReport
    files: list[bytes]
    pages: list[list[Page]]


def process_case(
    files: list[tuple[str, bytes]], engine: Engine, policy: Policy | None = None
) -> ProcessedCase:
    documents, all_pages = [], []
    for filename, data in files:
        pages = read_pdf(data)
        extraction = engine.extract(pages)
        documents.append(
            Document(
                filename=filename,
                doc_type=extraction.doc_type,
                engine=engine.name,
                used_ocr=any(page.used_ocr for page in pages),
                page_count=len(pages),
                fields=verify(extraction, pages),
            )
        )
        all_pages.append(pages)
    _plan_names(documents)
    report = Reviewer(documents, policy).run()
    return ProcessedCase(report, [data for _, data in files], all_pages)


def slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", plain).strip("-") or "unknown"


def _plan_names(documents: list[Document]) -> None:
    """Give every file a predictable folder and name built from its verified data."""
    used: set[str] = set()
    for doc in documents:
        when = doc.get(NAME_DATE.get(doc.doc_type, ""))
        parts = [doc.doc_type.value, str(when) if when else "", slug(str(doc.get("borrower_name")))]
        if doc.doc_type is DocType.UNKNOWN:
            parts = [slug(Path(doc.filename).stem)]
        base = f"{FOLDERS[doc.doc_type]}/{'_'.join(p for p in parts if p)}"
        name, copy = f"{base}.pdf", 2
        while name in used:
            name, copy = f"{base}_{copy}.pdf", copy + 1
        used.add(name)
        doc.organized_as = name


def save_case(case: ProcessedCase, output: Path) -> Path:
    folder = output / slug(case.report.borrower)
    for doc, data in zip(case.report.documents, case.files, strict=True):
        target = folder / doc.organized_as
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    report = case.report.model_dump(mode="json")
    (folder / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    build_workbook(case.report).save(folder / "report.xlsx")
    return folder


def _cell(value: FieldValue | None):
    """Text that starts like a formula must stay text when the file is opened."""
    if isinstance(value, str) and value[:1] in "=+-@":
        return "'" + value
    return value


def build_workbook(report: CaseReport) -> Workbook:
    book = Workbook()
    summary = book.active
    summary.title = "Summary"
    rows = [
        ("Borrower", _cell(report.borrower)),
        ("Status", report.status.value.replace("_", " ")),
        ("Documented monthly income", report.monthly_income),
        ("DTI %", report.dti),
        ("Housing ratio %", report.housing_ratio),
        ("LTV %", report.ltv),
    ]
    _sheet(summary, ("Item", "Value"), rows, (30, 32))
    for row in summary.iter_rows(min_row=4, max_row=4, min_col=2, max_col=2):
        row[0].number_format = "$#,##0.00"
    _sheet(
        book.create_sheet("Checks"),
        ("Result", "Check", "Detail"),
        [(c.level.value, c.title, _cell(c.detail)) for c in report.checks],
        (12, 42, 80),
    )
    _sheet(
        book.create_sheet("Extracted data"),
        ("Document", "File", "Field", "Value", "Page", "Verified", "Evidence"),
        [
            (LABELS[d.doc_type], _cell(d.filename), f.name, _cell(f.value), f.page,
             "yes" if f.verified else "no", _cell(f.quote))
            for d in report.documents
            for f in d.fields
        ],
        (18, 30, 28, 24, 8, 10, 60),
    )  # fmt: skip
    return book


def _sheet(sheet, header: tuple, rows: list[tuple], widths: tuple[int, ...]) -> None:
    sheet.append(header)
    for row in rows:
        sheet.append(row)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="17483B")
    for index, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A2"
