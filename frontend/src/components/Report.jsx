import Markdown from "./Markdown.jsx";

export default function Report({ text }) {
  return (
    <div className="report">
      <Markdown text={text} />
    </div>
  );
}
