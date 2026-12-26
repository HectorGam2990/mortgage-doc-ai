const $ = (id) => document.getElementById(id);
const LABELS = {
  loan_application: "Loan application", pay_stub: "Pay stub", w2: "W-2",
  bank_statement: "Bank statement", photo_id: "Photo ID", unknown: "Unknown document",
};
const RESULT = { pass: "OK", review: "Review", missing: "Missing" };
const STATUS = {
  ready_for_underwriter: "Ready for an underwriter",
  needs_attention: "Needs attention",
  incomplete: "Incomplete file",
};
let current = null;

// The public demo is a set of plain files: the same screen with results saved in advance.
const demo = document.documentElement.hasAttribute("data-demo");
const urls = {
  page: (id, doc, page) =>
    demo ? `cases/${id}/${doc}-${page}.png` : `/api/cases/${id}/documents/${doc}/pages/${page}.png`,
  excel: (id) => (demo ? `cases/${id}/report.xlsx` : `/api/cases/${id}/report.xlsx`),
};

// Document text is untrusted, so it only ever enters the page as textContent.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}
const words = (name) => {
  const text = name.replaceAll("_", " ").replace("ytd", "year-to-date");
  return text[0].toUpperCase() + text.slice(1);
};
const usd = (v) => Number(v).toLocaleString("en-US", { style: "currency", currency: "USD" });
const pct = (v) => (v === null ? "Not available" : `${Number(v).toFixed(1)}%`);

function say(text, isError = false) {
  $("message").textContent = text;
  $("message").hidden = !text;
  $("message").classList.toggle("error", isError);
}

async function run(url, body) {
  const buttons = document.querySelectorAll("#samples button");
  buttons.forEach((b) => (b.disabled = true));
  if (!demo) $("files").disabled = true;
  $("case").hidden = true;
  say("Reading the documents...");
  try {
    const response = await fetch(url, { method: demo ? "GET" : "POST", body });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The upload was not accepted.");
    say("");
    show(data);
  } catch (error) {
    say(error.message, true);
  } finally {
    buttons.forEach((b) => (b.disabled = false));
    if (!demo) {
      $("files").disabled = false;
      $("files").value = "";
    }
  }
}

function show(data) {
  current = data;
  const r = data.report;
  $("borrower").textContent = r.borrower;
  $("status").textContent = STATUS[r.status];
  $("status").className = r.status;
  const metrics = [
    ["Documented income", r.monthly_income === null ? "Not available" : `${usd(r.monthly_income)}/mo`],
    ["DTI", pct(r.dti)],
    ["Housing ratio", pct(r.housing_ratio)],
    ["LTV", pct(r.ltv)],
  ];
  $("metrics").replaceChildren(
    ...metrics.map(([k, v]) => el("div", {}, el("dt", { textContent: k }), el("dd", { textContent: v }))),
  );
  $("download").href = urls.excel(data.id);
  $("checks").replaceChildren(
    ...r.checks.map((c) =>
      el("li", { className: c.level },
        el("b", { textContent: RESULT[c.level] }),
        el("div", {}, el("strong", { textContent: c.title }), el("span", { textContent: c.detail })))),
  );
  $("documents").replaceChildren(...r.documents.map(documentCard));
  $("case").hidden = false;
  document.querySelector(".field")?.click();
}

function documentCard(doc, index) {
  const card = el("div", { className: "doc" },
    el("h4", { textContent: LABELS[doc.doc_type] }),
    el("p", { textContent: `${doc.filename} → ${doc.organized_as}${doc.used_ocr ? " (scanned, read with OCR)" : ""}` }));
  for (const field of doc.fields) {
    const button = el("button", { className: field.verified ? "field" : "field bad", type: "button" },
      el("span", { textContent: words(field.name) }),
      el("span", { textContent: field.verified ? field.raw : `${field.raw} (not verified)` }));
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", (event) => {
      evidence(button, doc, index, field);
      // Only a real tap moves the screen, not the first value selected by the code.
      if (event.isTrusted && matchMedia("(max-width: 860px)").matches) {
        $("viewer").scrollIntoView({ behavior: "smooth" });
      }
    });
    card.append(button);
  }
  return card;
}

function evidence(button, doc, index, field) {
  document.querySelectorAll('.field[aria-pressed="true"]').forEach((b) => b.setAttribute("aria-pressed", "false"));
  button.setAttribute("aria-pressed", "true");
  const page = Math.min(Math.max(field.page, 1), doc.page_count);
  $("caption").textContent = `${words(field.name)}: ${field.problem ?? "found"} ${doc.filename}, page ${page}`
    .replace("found ", "found in ");
  $("image").src = urls.page(current.id, index, page);
  $("image").alt = `Page ${page} of ${doc.filename}`;
  $("mark").hidden = !field.box;
  if (field.box) {
    const { x0, y0, x1, y1 } = field.box;
    const size = (n) => `${n * 100}%`;
    Object.assign($("mark").style, {
      left: size(x0 - 0.006), top: size(y0 - 0.004),
      width: size(x1 - x0 + 0.012), height: size(y1 - y0 + 0.008),
    });
  }
}

function upload(files) {
  if (!files.length) return;
  const body = new FormData();
  for (const file of files) body.append("files", file);
  run("/api/cases", body);
}

document.querySelectorAll("[data-sample]").forEach((b) =>
  b.addEventListener("click", () =>
    run(demo ? `cases/${b.dataset.sample}/case.json` : `/api/samples/${b.dataset.sample}`)));

if (demo) {
  $("engine").textContent = "Demo with fictional data";
  run("cases/needs-attention/case.json");
} else {
  $("files").addEventListener("change", (e) => upload(e.target.files));
  for (const type of ["dragover", "dragleave", "drop"]) {
    $("drop").addEventListener(type, (e) => {
      e.preventDefault();
      $("drop").classList.toggle("over", type === "dragover");
      if (type === "drop") upload(e.dataTransfer.files);
    });
  }
  fetch("/api/engine").then((r) => r.json()).then(({ engine }) => {
    $("engine").textContent = engine === "rules" ? "Offline rules engine" : `AI engine: ${engine.slice(3)}`;
  });
}
