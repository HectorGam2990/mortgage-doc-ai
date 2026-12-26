"""Command line: create samples, process a folder, or start the web app."""

import argparse
import sys
from pathlib import Path

from .demo import write_demo
from .engines import ExtractionError, choose_engine
from .pipeline import process_case, save_case
from .reader import UnreadableDocument
from .samples import write_samples


def main() -> None:
    parser = argparse.ArgumentParser(prog="mortgage-doc-ai")
    commands = parser.add_subparsers(dest="command", required=True)
    samples = commands.add_parser("samples", help="write fictional PDFs to try the app")
    samples.add_argument("--out", type=Path, default=Path("samples"))
    process = commands.add_parser("process", help="process one borrower's folder of PDFs")
    process.add_argument("folder", type=Path)
    process.add_argument("--out", type=Path, default=Path("output"))
    process.add_argument("--engine", choices=["auto", "ai", "rules"], default="auto")
    demo = commands.add_parser("demo", help="write the public demo as plain files")
    demo.add_argument("--out", type=Path, default=Path("demo"))
    serve = commands.add_parser("serve", help="start the web app on this computer")
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if args.command == "samples":
        write_samples(args.out)
        print(f"Samples written to {args.out}/")
    elif args.command == "demo":
        write_demo(args.out)
        print(f"Demo written to {args.out}/")
    elif args.command == "serve":
        import uvicorn

        uvicorn.run("mortgage_doc_ai.app:app", host="127.0.0.1", port=args.port)
    else:
        _process(args)


def _process(args) -> None:
    paths = sorted(args.folder.glob("*.pdf"))
    if not paths:
        sys.exit(f"No PDF files in {args.folder}")
    try:
        engine = choose_engine(args.engine)
        case = process_case([(p.name, p.read_bytes()) for p in paths], engine)
    except (UnreadableDocument, ExtractionError) as error:
        sys.exit(f"Error: {error}")
    report = case.report
    print(f"{report.borrower}: {report.status.value.replace('_', ' ')}")
    print(f"Income {report.monthly_income}  DTI {report.dti}%  LTV {report.ltv}%\n")
    for check in report.checks:
        print(f"[{check.level.value:^7}] {check.title}. {check.detail}")
    print(f"\nSaved to {save_case(case, args.out)}/")


if __name__ == "__main__":
    main()
