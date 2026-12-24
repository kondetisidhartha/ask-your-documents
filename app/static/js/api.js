// Talks to the server.

async function send(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("The server cannot be reached. Please check your connection.");
  }
  if (response.ok) return response;
  const { detail } = await response.json().catch(() => ({}));
  throw new Error(typeof detail === "string" ? detail : "Something went wrong. Please try again.");
}

export const getSamples = async () => (await send("/api/documents")).json();

export async function uploadFile(file) {
  const body = new FormData();
  body.append("file", file);
  return (await send("/api/documents", { method: "POST", body })).json();
}

// The server sends one JSON object per line. onPart gets each one as soon as it arrives.
export async function askQuestion(documentId, text, onPart) {
  const response = await send("/api/questions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ document_id: documentId, text }),
  });
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    const lines = (rest + value).split("\n");
    rest = lines.pop();
    lines.forEach((line) => onPart(JSON.parse(line)));
  }
}
