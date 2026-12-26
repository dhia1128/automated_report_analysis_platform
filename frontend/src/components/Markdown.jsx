function renderInline(text) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return <code key={i}>{part.slice(1, -1)}</code>;
    }
    if (part.length > 2 && part.startsWith("*") && part.endsWith("*")) {
      return <em key={i}>{part.slice(1, -1)}</em>;
    }
    return <span key={i}>{part}</span>;
  });
}

const TABLE_SEPARATOR = /^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$/;

function splitRow(line) {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

function parseBlocks(text) {
  const lines = text.split(/\r?\n/);
  const blocks = [];
  let list = null;
  let i = 0;

  while (i < lines.length) {
    const line = lines[i].trim();
    if (!line) {
      list = null;
      i++;
      continue;
    }

    if (line.startsWith("|") && i + 1 < lines.length && TABLE_SEPARATOR.test(lines[i + 1].trim())) {
      list = null;
      const header = splitRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(splitRow(lines[i]));
        i++;
      }
      blocks.push({ type: "table", header, rows });
      continue;
    }

    const bullet = line.match(/^[-*•]\s+(.*)$/);
    if (bullet) {
      if (!list) {
        list = [];
        blocks.push(list);
      }
      list.push(bullet[1]);
      i++;
      continue;
    }

    list = null;
    const heading = line.match(/^#{1,6}\s+(.*)$/);
    if (heading) {
      blocks.push({ type: "heading", text: heading[1] });
    } else {
      blocks.push({ type: "para", text: line });
    }
    i++;
  }

  return blocks;
}

export default function Markdown({ text }) {
  return (
    <>
      {parseBlocks(text).map((block, i) => {
        if (Array.isArray(block)) {
          return (
            <ul key={i}>
              {block.map((item, j) => (
                <li key={j}>{renderInline(item)}</li>
              ))}
            </ul>
          );
        }
        if (block.type === "heading") {
          return <h3 key={i}>{renderInline(block.text)}</h3>;
        }
        if (block.type === "table") {
          return (
            <div className="table-wrap report-table" key={i}>
              <table>
                <thead>
                  <tr>
                    {block.header.map((cell, j) => (
                      <th key={j}>{renderInline(cell)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {block.rows.map((row, r) => (
                    <tr key={r}>
                      {block.header.map((_, c) => (
                        <td key={c}>{renderInline(row[c] ?? "")}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        return <p key={i}>{renderInline(block.text)}</p>;
      })}
    </>
  );
}
