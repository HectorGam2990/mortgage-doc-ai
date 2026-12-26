import json
from decimal import Decimal
from types import SimpleNamespace

import pytest

from mortgage_doc_ai.engines import ClaudeEngine, ExtractionError, RulesEngine
from mortgage_doc_ai.pipeline import build_workbook, process_case, save_case
from mortgage_doc_ai.reader import UnreadableDocument, read_pdf, render_page
from mortgage_doc_ai.review import name_key
from mortgage_doc_ai.samples import build_cases
from mortgage_doc_ai.schemas import DocType, Level, RawExtraction, RawField, Status
from mortgage_doc_ai.verify import parse_value, verify

CASES = build_cases()


@pytest.fixture(scope="module")
def reports():
    return {name: process_case(files, RulesEngine()).report for name, files in CASES.items()}


def titles(report, level):
    return {check.title for check in report.checks if check.level is level}


def sample(case, filename):
    return dict(CASES[case])[filename]


def test_clean_file_has_no_findings(reports):
    report = reports["clean-file"]
    assert report.status is Status.READY
    assert (report.monthly_income, report.dti, report.ltv) == (
        Decimal("8400.00"), Decimal("32.5"), Decimal("80.0"),
    )  # fmt: skip


def test_problem_file_finds_every_planted_problem(reports):
    report = reports["needs-attention"]
    assert report.status is Status.ATTENTION
    assert titles(report, Level.REVIEW) == {
        "Stated income is higher than documented",
        "DTI is above 45%",
        "Large deposit needs an explanation",
        "ID is expired",
    }


def test_scanned_pay_stub_is_read_with_ocr(reports):
    stub = next(d for d in reports["needs-attention"].documents if d.doc_type is DocType.PAY_STUB)
    assert stub.used_ocr
    assert stub.get("gross_pay") == Decimal("3000.00")


def test_incomplete_file_lists_missing_documents(reports):
    report = reports["incomplete-file"]
    assert report.status is Status.INCOMPLETE
    assert titles(report, Level.MISSING) == {"W-2 is missing", "Bank statement is missing"}
    assert {"Names do not match", "Pay stub is too old"} <= titles(report, Level.REVIEW)


@pytest.mark.parametrize(
    ("value", "quote", "problem"),
    [
        ("9,900.00", "Gross pay 9,900.00 96,600.00", "not found on the page"),
        ("9,900.00", "Net pay 3,108.00", "not part of the quoted line"),
        ("200.00", "Gross pay 4,200.00 96,600.00", "not part of the quoted line"),
        ("a lot", "Net pay 3,108.00", "could not be parsed"),
    ],
)
def test_invented_values_are_rejected(value, quote, problem):
    pages = read_pdf(sample("clean-file", "IMG_2231.pdf"))
    raw = RawField(name="gross_pay", value=value, quote=quote, page=1)
    [field] = verify(RawExtraction(doc_type=DocType.PAY_STUB, fields=[raw]), pages)
    assert not field.verified
    assert problem in field.problem


def test_rejected_value_never_reaches_the_calculation():
    class Inventing(RulesEngine):
        def extract(self, pages):
            result = super().extract(pages)
            for item in result.fields:
                if item.name == "gross_pay":
                    item.value, item.quote = "9,900.00", "Gross pay 9,900.00"
            return result

    report = process_case(CASES["clean-file"], Inventing()).report
    assert report.monthly_income is None
    assert report.dti is None
    assert report.status is Status.ATTENTION


def fake_client(answer, stop_reason="end_turn"):
    calls = []

    def parse(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(parsed_output=answer, stop_reason=stop_reason)

    return SimpleNamespace(messages=SimpleNamespace(parse=parse)), calls


def test_ssn_is_masked_before_the_ai_sees_the_text():
    pages = read_pdf(sample("clean-file", "scan_001.pdf"))
    assert "000-12-3456" in pages[0].text
    client, calls = fake_client(RawExtraction(doc_type=DocType.UNKNOWN, fields=[]))
    ClaudeEngine(client).extract(pages)
    assert "000-12-3456" not in json.dumps(calls[0]["messages"])


def test_cut_off_ai_answer_is_an_error():
    client, _ = fake_client(None, "max_tokens")
    with pytest.raises(ExtractionError, match="max_tokens"):
        ClaudeEngine(client).extract([])


def test_preview_paints_over_the_ssn():
    data = sample("clean-file", "scan_001.pdf")
    page = read_pdf(data)[0]
    visible = render_page(data, page, 1)
    page.lines = []
    assert visible != render_page(data, page, 1)


def test_files_are_organized_and_exported(tmp_path):
    case = process_case(CASES["clean-file"], RulesEngine())
    folder = save_case(case, tmp_path)
    assert (folder / "02_income/pay_stub_2026-12-11_Jordan-Rivera.pdf").exists()
    assert json.loads((folder / "report.json").read_text())["dti"] == "32.5"
    assert (folder / "report.xlsx").exists()


def test_excel_export_does_not_run_document_text_as_a_formula():
    report = process_case(CASES["clean-file"], RulesEngine()).report
    report.borrower = "=HYPERLINK('http://example.com')"
    assert build_workbook(report)["Summary"]["B2"].data_type == "s"


def test_unreadable_files():
    for data in (b"hello", b"%PDF-1.7 broken"):
        with pytest.raises(UnreadableDocument):
            read_pdf(data)


def test_parsing_and_names():
    assert parse_value("$1,234.50", "money") == Decimal("1234.50")
    assert parse_value("NaN", "money") is None
    assert parse_value("Bi-weekly", "frequency") == 26
    assert parse_value("13/45/2026", "date") is None
    assert name_key("RIVERA, JORDAN A.") == name_key("Jordan Rivera")
    assert name_key("José Núñez Jr.") == name_key("Jose Nunez")
