"""Export du rapport d'analyse en PDF (ReportLab)."""
import io
import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

TABLE_SEPARATOR = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$")
INLINE_RE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)")


def _inline(text: str) -> str:
    parts = INLINE_RE.split(text)
    out = []
    for part in parts:
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            out.append("<b>" + escape(part[2:-2]) + "</b>")
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            out.append("<font face='Courier'>" + escape(part[1:-1]) + "</font>")
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            out.append("<i>" + escape(part[1:-1]) + "</i>")
        else:
            out.append(escape(part))
    return "".join(out)


def _split_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _blocks(text: str):
    lines = text.splitlines()
    blocks = []
    items = None
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            items = None
            i += 1
            continue
        if line.startswith("|") and i + 1 < len(lines) and TABLE_SEPARATOR.match(lines[i + 1].strip()):
            items = None
            header = _split_row(line)
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(_split_row(lines[i]))
                i += 1
            blocks.append(("table", header, rows))
            continue
        bullet = re.match(r"^[-*•]\s+(.*)$", line)
        if bullet:
            if items is None:
                items = []
                blocks.append(("list", items))
            items.append(bullet.group(1))
            i += 1
            continue
        items = None
        heading = re.match(r"^#{1,6}\s+(.*)$", line)
        if heading:
            blocks.append(("heading", heading.group(1)))
        else:
            blocks.append(("para", line))
        i += 1
    return blocks


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("Title", parent=base["Title"], fontSize=20, leading=24,
                                spaceAfter=6, textColor=colors.HexColor("#1c2330")),
        "meta": ParagraphStyle("Meta", parent=base["Normal"], fontSize=9, leading=12,
                               textColor=colors.HexColor("#5c6778"), spaceAfter=14),
        "h3": ParagraphStyle("H3", parent=base["Heading3"], fontSize=12, leading=15,
                             spaceBefore=10, spaceAfter=4,
                             textColor=colors.HexColor("#2f6fed")),
        "p": ParagraphStyle("P", parent=base["Normal"], fontSize=10, leading=14, spaceAfter=6),
        "bullet": ParagraphStyle("Bullet", parent=base["Normal"], fontSize=10, leading=14,
                                 leftIndent=12, bulletIndent=2, spaceAfter=2),
        "cell": ParagraphStyle("Cell", parent=base["Normal"], fontSize=8, leading=10),
    }


def _build_table(header: list[str], rows: list[list[str]], styles):
    ncols = max(len(header), 1)
    data = [[Paragraph(_inline(cell), styles["cell"]) for cell in header]]
    for row in rows:
        cells = [row[c] if c < len(row) else "" for c in range(ncols)]
        data.append([Paragraph(_inline(cell), styles["cell"]) for cell in cells])
    table = Table(data, repeatRows=1, colWidths=[None] * ncols, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef1f6")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#5c6778")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e2e5ea")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fafbfd")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return table


def render_report_pdf(filename: str, profile: dict, report: str) -> bytes:
    """Construit un PDF contenant l'en-tête et le rapport Markdown."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"Rapport - {filename}",
    )
    styles = _styles()
    story = [
        Paragraph("Rapport d'analyse", styles["title"]),
        Paragraph(
            f"Fichier : {escape(filename)} — {profile.get('lignes', 0)} lignes, "
            f"{len(profile.get('colonnes', {}))} colonnes, "
            f"{profile.get('doublons', 0)} doublons",
            styles["meta"],
        ),
    ]
    for block in _blocks(report):
        kind = block[0]
        if kind == "heading":
            story.append(Paragraph(_inline(block[1]), styles["h3"]))
        elif kind == "list":
            for item in block[1]:
                story.append(Paragraph(_inline(item), styles["bullet"], bulletText="•"))
            story.append(Spacer(1, 4))
        elif kind == "table":
            story.append(_build_table(block[1], block[2], styles))
            story.append(Spacer(1, 6))
        else:
            story.append(Paragraph(_inline(block[1]), styles["p"]))
    doc.build(story)
    return buffer.getvalue()
