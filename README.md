# Mortgage Doc AI

Reads a borrower's PDFs, extracts the data a mortgage team needs, and shows what to review before the file reaches an underwriter.

**[Open the live demo](https://mortgage-doc-ai-nu.vercel.app)**. It shows the same screen with fictional files processed in advance.

![The review screen: checks on the left, the source line highlighted on the right](docs/screenshot.png)

*Every person, company and document in this repository is fictional.*

## What it does

1. **Classifies** each PDF: loan application, pay stub, W-2, bank statement or photo ID.
2. **Extracts** names, dates, income, debts and balances. Scanned pages go through OCR.
3. **Verifies** every value against the page. Select a value and the app highlights the line it came from.
4. **Reviews** the file: income, DTI, LTV, missing documents, names, large deposits and expired IDs.
5. **Organizes** the PDFs into named folders and exports the results to Excel and JSON.

It does not approve or deny loans. It tells a person where to look.

## The main idea: do not trust the model

A language model can return a number that looks right and is not in the document. In a loan file that is worse than no number.

So the model must return each value with the printed line that proves it. The code then looks for that line in the text it read by itself. If the line is not there, or the value is not in it, the value is rejected and never reaches a calculation. A test covers this case: an invented gross pay leaves the DTI empty and flags the file.

The model only reads. Income, DTI and every check are plain Python.

```mermaid
flowchart LR
    A[PDFs] --> B[Text or OCR]
    B --> C[Mask SSNs]
    C --> D[AI engine]
    B --> E[Rules engine]
    D --> F[Verify against the page]
    E --> F
    F --> G[Checks, DTI, LTV]
    G --> H[Screen, Excel, JSON, folders]
```

## Run it

You need Python 3.11 or later, and [Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html) for scanned pages.

```bash
pip install -e ".[dev]"
mortgage-doc-ai serve
```

Open http://127.0.0.1:8000 and choose one of the fictional files. This works without an API key.

To read documents with other layouts, set a Claude API key first:

```bash
export ANTHROPIC_API_KEY=your-key
```

From the command line:

```bash
mortgage-doc-ai samples
mortgage-doc-ai process samples/needs-attention
```

With Docker:

```bash
docker build -t mortgage-doc-ai .
docker run -p 127.0.0.1:8000:8000 -e ANTHROPIC_API_KEY mortgage-doc-ai
```

## Two engines

| | AI engine | Rules engine |
|---|---|---|
| Layouts | Any, in principle | Only the labels it knows |
| Needs a key | Yes | No |
| Used for | Real variety of documents | Demo, tests and baseline |

Both return the same schema, so the rest of the code does not know which one ran.

## Privacy

- Social Security numbers written as `123-45-6789` are masked before any text goes to the AI, and painted over in the preview.
- The web app keeps files in memory only. The command line writes to `output/`, which Git ignores.
- With the AI engine, the rest of the document text is sent to the Anthropic API.

## Limits

- The AI engine is tested with a simulated API. I have not measured its accuracy on real documents yet.
- SSNs printed without separators are not masked.
- Income comes from one pay stub. Overtime, bonuses, self-employment and co-borrowers are not handled.
- There is no login, so run it on your own computer and not on a public server.
- The 36% and 45% DTI limits follow Fannie Mae's [manual underwriting guide](https://selling-guide.fanniemae.com/sel/b3-6-02/debt-income-ratios). The other limits are defaults. All of them are in `Policy`, in `review.py`.

## Code

| File | Job |
|---|---|
| `reader.py` | PDF to words with positions, OCR, SSN masking |
| `engines.py` | AI engine and rules engine |
| `verify.py` | Finds each value on the page or rejects it |
| `review.py` | Income, DTI, LTV and cross-document checks |
| `pipeline.py` | Runs the steps, organizes files, exports |
| `app.py` | FastAPI web app |
| `demo.py` | Writes the public demo to `demo/` |

```bash
pytest
ruff check .
mortgage-doc-ai demo   # rebuild the public demo
```

Built by Héctor Alejandro Salazar Gamboa with AI-assisted development. MIT license.
