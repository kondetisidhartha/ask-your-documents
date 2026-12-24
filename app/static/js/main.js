// The page: choosing or uploading a document, asking, and showing the answer with its sources.

import { askQuestion, getSamples, uploadFile } from "./api.js";

const $ = (id) => document.getElementById(id);
let current; // The chosen document: { id, title, url, questions }
let isBusy = false;

function showMessage(element, text, isBad = false) {
  element.textContent = text;
  element.hidden = !text;
  element.classList.toggle("bad", isBad);
}

function setBusy(busy) {
  isBusy = busy;
  for (const button of document.querySelectorAll("#form button, #examples button")) button.disabled = busy;
}

function clearResult() {
  showMessage($("status"), "");
  $("answer").hidden = true;
  $("used").replaceChildren();
  $("other").hidden = true;
}

function addDocument(item, about) {
  const card = $("document-template").content.cloneNode(true).firstElementChild;
  card.querySelector("strong").textContent = item.title;
  card.querySelector("small").textContent = about;
  const input = card.querySelector("input");
  input.addEventListener("change", () => choose(item));
  $("documents").append(card);
  return input;
}

function choose(item) {
  current = item;
  $("document-title").textContent = `“${item.title}”`;
  clearResult();
  $("examples").replaceChildren(
    ...item.questions.map((text) => {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = text;
      button.addEventListener("click", () => {
        $("question").value = text;
        ask(text);
      });
      return button;
    }),
  );
}

function makePassage({ page, text }, number) {
  const card = $("passage-template").content.cloneNode(true).firstElementChild;
  card.id = `source-${number}`;
  card.querySelector("h3").textContent = `[${number}] Page ${page}`;
  card.querySelector("p").textContent = text;
  const link = card.querySelector("a");
  link.href = `${current.url}#page=${page}`;
  link.textContent = `Open page ${page}`;
  return card;
}

function showAnswer(answer, passages) {
  const cards = passages.map((passage, index) => makePassage(passage, index + 1));
  const isAnswered = answer.status === "answered";
  // Everything is added as text, never as HTML. Only [1] becomes a link to the passage.
  $("answer").replaceChildren(
    ...answer.text.split(/(\[\d+\])/).map((part) => {
      const number = part.match(/^\[(\d+)\]$/)?.[1];
      if (!number) return part;
      const link = document.createElement("a");
      link.href = `#source-${number}`;
      link.textContent = number;
      link.setAttribute("aria-label", `Source ${number}`);
      return link;
    }),
  );
  $("answer").hidden = false;

  const showAll = answer.status === "unsupported" || answer.status === "unavailable";
  const isUsed = (_, index) => showAll || (isAnswered && answer.sources.includes(index + 1));
  const others = cards.filter((card, index) => !isUsed(card, index));
  $("used").replaceChildren(...cards.filter(isUsed));
  $("other").querySelector("div").replaceChildren(...others);
  $("other").open = false;
  $("other").hidden = !others.length;
}

async function ask(text) {
  if (isBusy) return;
  clearResult();
  if (text.length < 3) {
    showMessage($("status"), "Please type a question.", true);
    $("question").focus();
    return;
  }
  setBusy(true);
  showMessage($("status"), "Searching the document…");
  let passages = [];
  let hasAnswer = false;
  try {
    await askQuestion(current.id, text, (part) => {
      if (part.passages) {
        passages = part.passages;
        const pages = [...new Set(passages.map(({ page }) => page))].sort((a, b) => a - b);
        showMessage($("status"), `Found text on page ${pages.join(", ")}. The AI is reading it…`);
      } else {
        hasAnswer = true;
        showAnswer(part.answer, passages);
        showMessage($("status"), part.is_saved ? "This is a saved answer to an example question." : "");
      }
    });
    if (!hasAnswer) throw new Error("The answer did not arrive. Please try again.");
  } catch (error) {
    clearResult();
    showMessage($("status"), error.message, true);
  } finally {
    setBusy(false);
  }
}

async function upload(file) {
  if (!file || isBusy) return;
  const message = $("upload-message");
  if (file.size > 4_000_000) {
    showMessage(message, "This file is too large. The limit is 4 MB.", true);
    return;
  }
  setBusy(true);
  showMessage(message, `Reading ${file.name}…`);
  try {
    const { id, title, pages } = await uploadFile(file);
    // The browser opens its own copy, so the server does not need to keep the file.
    const item = { id, title, url: URL.createObjectURL(file), questions: [] };
    const about = `Your upload, ${pages} ${pages === 1 ? "page" : "pages"}`;
    addDocument(item, about).click();
    showMessage(message, "Ready. Ask a question about it.");
    $("question").value = "";
    $("question").focus();
  } catch (error) {
    showMessage(message, error.message, true);
  } finally {
    setBusy(false);
    $("file").value = "";
  }
}

$("form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (current) ask($("question").value.trim());
});
$("file").addEventListener("change", () => upload($("file").files[0]));
for (const name of ["dragover", "dragleave", "drop"]) {
  $("drop").addEventListener(name, (event) => {
    event.preventDefault();
    $("drop").classList.toggle("over", name === "dragover");
    if (name === "drop") upload(event.dataTransfer.files[0]);
  });
}

try {
  for (const { id, title, about, file, questions } of await getSamples()) {
    const item = { id, title, questions, url: `/static/samples/${file}.pdf` };
    const input = addDocument(item, about);
    if (!current) input.click();
  }
} catch (error) {
  showMessage($("upload-message"), error.message, true);
}
