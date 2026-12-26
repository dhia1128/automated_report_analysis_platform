import { useState } from "react";
import { askQuestion, downloadReportPdf, getAnalysis, uploadCsv } from "./api";
import { parseCsvFile } from "./charts";
import UploadForm from "./components/UploadForm";
import Report from "./components/Report";
import ProfileTable from "./components/ProfileTable";
import Charts from "./components/Charts";
import QuestionPanel from "./components/QuestionPanel";
import {
  ChartIcon,
  DocIcon,
  DownloadIcon,
  LogoIcon,
  RefreshIcon,
  SparkIcon,
  TableIcon,
} from "./components/Icons";

function SectionCard({ icon: Icon, title, children, className = "" }) {
  return (
    <section className={`card ${className}`}>
      <div className="card-head">
        <span className="card-icon">
          <Icon />
        </span>
        <h2>{title}</h2>
      </div>
      {children}
    </section>
  );
}

export default function App() {
  const [analysis, setAnalysis] = useState(null);
  const [rows, setRows] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [lookupId, setLookupId] = useState("");

  async function handleUpload(file) {
    setError("");
    setLoading(true);
    try {
      const isCsv = /\.(csv|tsv|txt)$/i.test(file.name);
      const parsedRows = isCsv ? await parseCsvFile(file).catch(() => null) : null;
      const result = await uploadCsv(file);
      setRows(parsedRows);
      setAnalysis(result);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleLookup(e) {
    e.preventDefault();
    if (!lookupId.trim()) return;
    setError("");
    setLoading(true);
    try {
      setRows(null);
      setAnalysis(await getAnalysis(lookupId.trim()));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function reset() {
    setAnalysis(null);
    setRows(null);
    setError("");
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">
            <LogoIcon />
          </span>
          <div>
            <span className="brand-name">Rapport Analyzer</span>
            <span className="brand-sub">Analyse automatique de données</span>
          </div>
        </div>
      </header>

      <main className="page">
        {!analysis && (
          <div className="landing">
            <div className="hero">
              <span className="hero-pill">
                <SparkIcon width={14} height={14} />
                Rapports instantanés
              </span>
              <h1>
                Transformez vos <span className="hero-accent">fichiers CSV</span> en analyses claires
              </h1>
              <p className="subtitle">
                Importez un fichier CSV, Excel ou JSON pour obtenir un rapport structuré, des
                graphiques et un espace de questions sur vos données.
              </p>
            </div>

            {error && <div className="error">{error}</div>}

            <UploadForm
              onUpload={handleUpload}
              loading={loading}
              lookupId={lookupId}
              setLookupId={setLookupId}
              onLookup={handleLookup}
            />

            {loading && <div className="loading">Analyse en cours…</div>}
          </div>
        )}

        {analysis && (
          <>
            <div className="toolbar">
              <div className="toolbar-info">
                <span className="badge">Analyse #{analysis.id}</span>
                <span className="filename" title={analysis.filename}>
                  {analysis.filename}
                </span>
              </div>
              <div className="toolbar-actions">
                <button
                  className="btn secondary"
                  onClick={() => downloadReportPdf(analysis.id, `rapport_${analysis.filename}.pdf`)}
                >
                  <DownloadIcon />
                  Exporter en PDF
                </button>
                <button className="btn secondary" onClick={reset}>
                  <RefreshIcon />
                  Nouvelle analyse
                </button>
              </div>
            </div>

            {error && <div className="error">{error}</div>}
            {loading && <div className="loading">Chargement…</div>}

            <div className="workspace">
              <div className="workspace-main">
                <SectionCard icon={DocIcon} title="Rapport">
                  <Report text={analysis.report} />
                </SectionCard>

                <SectionCard icon={TableIcon} title="Profil des colonnes">
                  <ProfileTable profile={analysis.profile} />
                </SectionCard>

                <SectionCard icon={ChartIcon} title="Graphiques">
                  <Charts profile={analysis.profile} rows={rows} />
                </SectionCard>
              </div>

              <aside className="workspace-aside">
                <div className="aside-sticky">
                  <QuestionPanel analysisId={analysis.id} ask={askQuestion} />
                </div>
              </aside>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
