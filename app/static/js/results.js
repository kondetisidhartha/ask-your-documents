// Shows the newest results of evals/run.py in the explanation.

const NAMES = { words: "Keywords only", meaning: "Meaning only", both: "Both (used here)" };

function makeRow(tag, cells) {
  const row = document.createElement("tr");
  for (const text of cells) {
    const cell = document.createElement(tag);
    cell.textContent = text;
    row.append(cell);
  }
  return row;
}

function makeTable({ questions, terms }) {
  const table = document.createElement("table");
  table.createCaption().textContent = "The right page is among the five results";
  table.createTHead().append(makeRow("th", ["Search", "Questions in other words", "Exact terms"]));
  table.createTBody().append(
    ...Object.entries(NAMES).map(([mode, name]) =>
      makeRow("td", [
        name,
        `${questions[mode].found} of ${questions.total}`,
        `${terms[mode].found} of ${terms.total}`,
      ]),
    ),
  );
  return table;
}

const response = await fetch("/static/results.json").catch(() => null);
if (response?.ok) {
  const { search, answers } = await response.json();
  document.getElementById("search-results").append(makeTable(search));
  for (const result of answers) {
    const item = document.createElement("li");
    item.textContent =
      `${result.model}: ${result.correct} of ${result.answerable} answers correct. ` +
      `When the document has no answer, it said so in ${result.refused} of ${result.unanswerable} cases. ` +
      `Wrong answers that were shown: ${result.wrong}.`;
    document.getElementById("answer-results").append(item);
  }
  document.getElementById("results").hidden = false;
}
