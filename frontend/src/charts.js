import Papa from "papaparse";

export function parseCsvFile(file) {
  return new Promise((resolve, reject) => {
    Papa.parse(file, {
      header: true,
      skipEmptyLines: true,
      dynamicTyping: false,
      complete: (result) => resolve(result.data || []),
      error: (err) => reject(err),
    });
  });
}

export function toNumber(value) {
  if (value === null || value === undefined) return NaN;
  const raw = String(value).trim();
  if (!raw) return NaN;
  const normalized = raw.replace(/\s/g, "").replace(/\u00a0/g, "");
  if (normalized.includes(",") && !normalized.includes(".")) {
    const n = Number(normalized.replace(",", "."));
    return Number.isFinite(n) ? n : NaN;
  }
  const n = Number(normalized);
  return Number.isFinite(n) ? n : NaN;
}

export function buildHistogram(values, binCount = 10) {
  const nums = values.filter((v) => Number.isFinite(v));
  if (nums.length === 0) return [];

  let min = Math.min(...nums);
  let max = Math.max(...nums);
  if (min === max) {
    return [{ label: formatNum(min), count: nums.length }];
  }

  const step = (max - min) / binCount;
  const bins = Array.from({ length: binCount }, (_, i) => ({
    start: min + i * step,
    end: min + (i + 1) * step,
    count: 0,
  }));

  for (const v of nums) {
    let idx = Math.floor((v - min) / step);
    if (idx >= binCount) idx = binCount - 1;
    if (idx < 0) idx = 0;
    bins[idx].count++;
  }

  return bins.map((b) => ({
    label: `${formatNum(b.start)} – ${formatNum(b.end)}`,
    count: b.count,
  }));
}

export function formatNum(n) {
  if (!Number.isFinite(n)) return "—";
  if (Math.abs(n) >= 1000) return n.toLocaleString("fr-FR", { maximumFractionDigits: 1 });
  return String(Math.round(n * 100) / 100);
}

export function formatValue(v) {
  if (typeof v === "number") return formatNum(v);
  return String(v);
}
