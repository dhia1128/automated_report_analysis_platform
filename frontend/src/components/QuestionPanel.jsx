import { useState } from "react";
import Markdown from "./Markdown.jsx";
import { MessageIcon, SendIcon } from "./Icons";

const SUGGESTIONS = [
  "Quelles sont les tendances principales ?",
  "Résume les anomalies détectées",
  "Donne la moyenne des colonnes numériques",
];

export default function QuestionPanel({ analysisId, ask }) {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  async function submit(e) {
    e.preventDefault();
    const q = question.trim();
    if (!q || pending) return;
    setQuestion("");
    setError("");
    setMessages((m) => [...m, { role: "user", content: q }]);
    setPending(true);
    try {
      const { answer } = await ask(analysisId, q);
      setMessages((m) => [...m, { role: "ai", content: answer }]);
    } catch (err) {
      setMessages((m) => [...m, { role: "error", content: err.message }]);
    } finally {
      setPending(false);
    }
  }

  function askSuggestion(text) {
    if (pending) return;
    setQuestion(text);
  }

  return (
    <section className="card chat-card">
      <div className="card-head">
        <span className="card-icon">
          <MessageIcon />
        </span>
        <h2>Questions</h2>
      </div>

      <div className="chat">
        {messages.length === 0 && (
          <div className="chat-empty">
            <p>Posez une question sur les données de ce fichier.</p>
            <div className="suggestions">
              {SUGGESTIONS.map((s) => (
                <button key={s} type="button" className="suggestion" onClick={() => askSuggestion(s)}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        <div className="messages">
          {messages.map((m, i) => (
            <div key={i} className={`message message-${m.role}`}>
              {m.role === "ai" ? <Markdown text={m.content} /> : m.content}
            </div>
          ))}
          {pending && (
            <div className="message message-ai pending">
              <span className="typing">
                <i />
                <i />
                <i />
              </span>
              Réflexion…
            </div>
          )}
        </div>
        <form className="chat-form" onSubmit={submit}>
          <input
            type="text"
            maxLength={1000}
            placeholder="Ex. Quelle est la moyenne des ventes ?"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            disabled={pending}
          />
          <button className="btn primary icon-btn" type="submit" disabled={!question.trim() || pending} aria-label="Envoyer">
            <SendIcon />
          </button>
        </form>
      </div>
    </section>
  );
}
