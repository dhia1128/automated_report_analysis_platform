const BASE = "/analyses";
const KEY_STORAGE = "report-analyser-api-key";

async function parse(res) {
  if (res.ok) return res.json();
  let detail = `Erreur ${res.status}`;
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") detail = body.detail;
    else if (Array.isArray(body?.detail)) detail = body.detail.map((d) => d.msg).join(", ");
  } catch {
    /* réponse non JSON */
  }
  throw new Error(detail);
}

export function getApiKey() {
  try {
    return localStorage.getItem(KEY_STORAGE) || "";
  } catch {
    return "";
  }
}

export function setApiKey(key) {
  try {
    if (key) localStorage.setItem(KEY_STORAGE, key);
    else localStorage.removeItem(KEY_STORAGE);
  } catch {
    /* stockage indisponible */
  }
}

function authHeaders(extra = {}) {
  const key = getApiKey();
  return key ? { ...extra, "X-API-Key": key } : extra;
}

export async function uploadCsv(file) {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(BASE, { method: "POST", body: form, headers: authHeaders() });
  return parse(res);
}

export async function getAnalysis(id) {
  const res = await fetch(`${BASE}/${id}`, { headers: authHeaders() });
  return parse(res);
}

export async function downloadReportPdf(id, filename) {
  const res = await fetch(`${BASE}/${id}/report.pdf`, { headers: authHeaders() });
  if (!res.ok) await parse(res);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename || `rapport_${id}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export async function askQuestion(id, question) {
  const res = await fetch(`${BASE}/${id}/questions`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ question }),
  });
  return parse(res);
}
