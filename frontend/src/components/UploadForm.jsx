import { useRef, useState } from "react";
import { getApiKey, setApiKey } from "../api";
import { FileIcon, KeyIcon, SearchIcon, UploadIcon, XIcon } from "./Icons";

export default function UploadForm({ onUpload, loading, lookupId, setLookupId, onLookup }) {
  const [file, setFile] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [apiKey, setApiKeyState] = useState(getApiKey());
  const inputRef = useRef(null);

  function submit(e) {
    e.preventDefault();
    if (file) onUpload(file);
  }

  function saveKey(e) {
    const value = e.target.value.trim();
    setApiKeyState(value);
    setApiKey(value);
  }

  function pickFile(f) {
    if (f) setFile(f);
  }

  function handleDrop(e) {
    e.preventDefault();
    setDragging(false);
    pickFile(e.dataTransfer.files[0]);
  }

  function clearFile(e) {
    e.preventDefault();
    e.stopPropagation();
    setFile(null);
    if (inputRef.current) inputRef.current.value = "";
  }

  function formatSize(bytes) {
    if (bytes < 1024) return `${bytes} o`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} Ko`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} Mo`;
  }

  return (
    <div className="upload-layout">
      <section className="card upload">
        <form onSubmit={submit}>
          <label
            className={`dropzone${dragging ? " dragging" : ""}${file ? " has-file" : ""}`}
            htmlFor="csv-file"
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
          >
            <input
              ref={inputRef}
              id="csv-file"
              type="file"
              accept=".csv,.tsv,.txt,.xlsx,.xls,.json,.jsonl,.ndjson,.parquet,text/csv,application/json"
              onChange={(e) => pickFile(e.target.files[0])}
            />
            {file ? (
              <>
                <span className="dropzone-icon file">
                  <FileIcon width={26} height={26} />
                </span>
                <span className="dropzone-title">{file.name}</span>
                <span className="dropzone-hint">{formatSize(file.size)} · prêt à analyser</span>
                <button className="dropzone-clear" type="button" onClick={clearFile} aria-label="Retirer le fichier">
                  <XIcon width={14} height={14} />
                </button>
              </>
            ) : (
              <>
                <span className="dropzone-icon">
                  <UploadIcon width={26} height={26} />
                </span>
                <span className="dropzone-title">
                  Glissez votre fichier ici ou <span className="dropzone-link">parcourez</span>
                </span>
                <span className="dropzone-hint">CSV, Excel, JSON, Parquet · 5 Mo max</span>
              </>
            )}
          </label>
          <button className="btn primary block" type="submit" disabled={!file || loading}>
            {loading ? "Analyse en cours…" : "Analyser le fichier"}
          </button>
        </form>
      </section>

      <div className="upload-side">
        <section className="card side-card">
          <div className="card-head">
            <span className="card-icon">
              <SearchIcon />
            </span>
            <h2>Relire une analyse</h2>
          </div>
          <form className="lookup" onSubmit={onLookup}>
            <input
              type="text"
              placeholder="Identifiant d'analyse"
              value={lookupId}
              onChange={(e) => setLookupId(e.target.value)}
            />
            <button className="btn secondary" type="submit" disabled={!lookupId || loading}>
              Ouvrir
            </button>
          </form>
        </section>

        <section className="card side-card">
          <div className="card-head">
            <span className="card-icon">
              <KeyIcon />
            </span>
            <h2>Accès API</h2>
          </div>
          <form onSubmit={(e) => e.preventDefault()}>
            <input
              className="full"
              type="password"
              autoComplete="off"
              placeholder="Clé API (si activée côté serveur)"
              value={apiKey}
              onChange={saveKey}
            />
          </form>
        </section>
      </div>
    </div>
  );
}
