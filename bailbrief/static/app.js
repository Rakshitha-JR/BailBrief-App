const form = document.querySelector("#question-form");
const input = document.querySelector("#question");
const searchButton = document.querySelector("#search-button");
const status = document.querySelector("#search-status");
const results = document.querySelector("#results");
const pdfForm = document.querySelector("#pdf-form");
const pdfInput = document.querySelector("#pdf");
const pdfButton = document.querySelector("#pdf-button");
const pdfStatus = document.querySelector("#pdf-status");
const clearPdf = document.querySelector("#clear-pdf");
const dataset = "https://huggingface.co/datasets/SnehaDeshmukh/IndianBailJudgments-1200";
const headings = {
  facts: "Case facts",
  legal_issues: "Legal issues",
  judgment_reason: "Court reasoning",
  bail_decision: "Bail decision",
};
let matchedCase = null;

async function submit(path, body, headers) {
  const response = await fetch(path, {
    method: "POST",
    body,
    headers,
    signal: AbortSignal.timeout(35_000),
  });
  return response.json();
}

function node(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

function showAnswer(answer) {
  const reference = answer.case_reference;
  const sections = document.querySelector("#result-sections");
  sections.replaceChildren();
  results.hidden = !reference;
  status.textContent = answer.status === "ok" ? "" : answer.message;
  if (results.hidden) return;
  const mode = answer.answer_mode;
  document.querySelector("#answer-mode").textContent = mode === "evidence" ?
    "Verified dataset excerpts" : mode === "groq" ? "Judgment explanation" : "Verified case reference";
  const title = document.querySelector("#result-title");
  title.textContent = "Case " + reference.case_id;
  document.querySelector("#case-meta").textContent =
    [reference.court, reference.date, reference.source_filename].filter(Boolean).join(" · ");
  for (const [key, heading] of Object.entries(headings)) {
    const section = answer.sections[key];
    if (!section || section.status === "not_requested") continue;
    const card = document.createElement("article");
    card.className = "result-card";
    card.append(node("h3", heading));
    if (section.status === "unavailable") card.append(node("p", "Unavailable in the retrieved evidence."));
    for (const claim of section.claims) {
      card.append(node("p", claim.text));
      for (const citation of claim.citations) {
        const link = node("a", citation.source_filename + " · " + citation.source_fields.join(", "));
        link.href = dataset;
        card.append(link);
      }
    }
    sections.append(card);
  }
  title.focus({ preventScroll: true });
  results.scrollIntoView({ block: "start" });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (searchButton.disabled || pdfButton.disabled) return;
  searchButton.disabled = true;
  pdfButton.disabled = true;
  form.setAttribute("aria-busy", "true");
  results.hidden = true;
  status.textContent = "Looking up judgment evidence…";
  try {
    const body = { question: input.value };
    if (matchedCase) body.case_id = matchedCase;
    showAnswer(await submit("/api/answer", JSON.stringify(body), { "Content-Type": "application/json" }));
  } catch {
    status.textContent = "Could not complete the search. Try again.";
  } finally {
    searchButton.disabled = false;
    pdfButton.disabled = false;
    form.removeAttribute("aria-busy");
  }
});

function selectCase(caseId, message = "") {
  matchedCase = caseId;
  pdfStatus.textContent = message;
  clearPdf.hidden = !caseId;
}

pdfForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (pdfButton.disabled || searchButton.disabled) return;
  const pdf = pdfInput.files[0];
  if (!pdf) return;
  selectCase(null);
  if (pdf.size > 1_048_576) {
    pdfStatus.textContent = "Choose a PDF up to 1 MiB.";
    return;
  }
  pdfButton.disabled = true;
  searchButton.disabled = true;
  pdfStatus.textContent = "Matching the PDF…";
  try {
    const body = new FormData();
    body.set("pdf", pdf);
    const outcome = await submit("/api/pdf", body);
    if (outcome.status === "ok") {
      selectCase(outcome.case_id, outcome.message);
      input.value = "Explain case " + outcome.case_id;
    } else {
      pdfStatus.textContent = outcome.case_ids ?
        outcome.message + " Matching IDs: " + outcome.case_ids.join(", ") + "." : outcome.message;
    }
  } catch {
    pdfStatus.textContent = "Could not match the PDF. Try again.";
  } finally {
    pdfButton.disabled = false;
    searchButton.disabled = false;
    pdfForm.reset();
  }
  if (matchedCase) form.requestSubmit();
});

clearPdf.addEventListener("click", () => selectCase(null));
document.querySelectorAll("[data-question]").forEach((button) => {
  button.addEventListener("click", () => {
    if (searchButton.disabled || pdfButton.disabled) return;
    selectCase(null);
    input.value = button.dataset.question;
    form.requestSubmit();
  });
});
