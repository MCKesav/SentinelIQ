"""Render the technical report source to the submission PDF."""

import re
import json
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "report_draft.md"
OUTPUT = ROOT / "docs" / "report.pdf"
INK = colors.HexColor("#17212B")
SECONDARY = colors.HexColor("#526170")
ACCENT = colors.HexColor("#28556B")
LINE = colors.HexColor("#DDE2E8")
CANVAS = colors.HexColor("#F7F8FA")
SUBSTITUTIONS = str.maketrans({"–": "-", "—": "-", "‑": "-", "“": '"', "”": '"', "’": "'"})


class Pipeline(Flowable):
    def __init__(self):
        super().__init__()
        self.width = 475
        self.height = 78

    def draw(self):
        canvas = self.canv
        nodes = [
            ("CAPTURE", "Video or simulation", "Timestamped telemetry"),
            ("INTERPRET", "Indexed observations", "Property memory and episodes"),
            ("REVIEW", "Validated claims and alerts", "LangChain analyst and console"),
        ]
        for index, (heading, first, second) in enumerate(nodes):
            x = index * 162
            canvas.setFillColor(CANVAS)
            canvas.setStrokeColor(LINE)
            canvas.roundRect(x, 9, 151, 62, 4, stroke=1, fill=1)
            canvas.setFillColor(ACCENT)
            canvas.setFont("Helvetica-Bold", 9)
            canvas.drawString(x + 10, 54, heading)
            canvas.setFillColor(INK)
            canvas.setFont("Helvetica", 9)
            canvas.drawString(x + 10, 37, first)
            canvas.drawString(x + 10, 22, second)
            if index < 2:
                canvas.setStrokeColor(ACCENT)
                canvas.line(x + 151, 39, x + 162, 39)
                canvas.line(x + 158, 42, x + 162, 39)
                canvas.line(x + 158, 36, x + 162, 39)


class UnsupportedClaimsChart(Flowable):
    def __init__(self, comparisons):
        super().__init__()
        self.comparisons = comparisons
        self.width = 475
        self.height = 100

    def draw(self):
        labels = (
            ("latest_observation", "Latest observation"),
            ("quality_blind", "Quality blind"),
            ("evidence_contracts", "Full system"),
        )
        c = self.canv
        c.setFont("Helvetica", 10)
        for index, (name, label) in enumerate(labels):
            item = self.comparisons[name]
            count, denominator = item["unsupported_claims"], item["unsupported_opportunities"]
            y = 74 - index * 29
            c.setFillColor(INK)
            c.drawString(0, y + 2, label)
            c.setFillColor(LINE)
            c.roundRect(127, y, 268, 12, 3, stroke=0, fill=1)
            if count:
                c.setFillColor(ACCENT)
                c.roundRect(127, y, 268 * count / denominator, 12, 3, stroke=0, fill=1)
            c.setFillColor(INK)
            c.drawString(406, y + 2, f"{count} / {denominator}")


def evidence_page(styles):
    benchmark = json.loads((ROOT / "artifacts" / "benchmark.json").read_text(encoding="utf-8"))
    screenshot = ROOT / "artifacts" / "console-desktop.png"
    viewport = Image(str(screenshot), width=475, height=475 * 900 / 1440)
    viewport.hAlign = "LEFT"
    return [
        PageBreak(),
        Paragraph("Dashboard evidence", styles["Heading2"]),
        Paragraph("Patrol A after replay. The incident queue links the gate activity and obstruction alerts "
                  "to indexed observations. The capture is a simulated patrol displayed in the running console.",
                  styles["BodyText"]),
        viewport,
        Spacer(1, 12),
        Paragraph("The gate alert was supported by observation IDs 5-8 in this capture. The sampled interval "
                  "was 19:00:40 to 19:01:10 UTC and fell inside the configured local review window.",
                  styles["BodyText"]),
        Paragraph("Unsupported claims accepted", styles["Heading2"]),
        Paragraph("Counts among the unsupported claim opportunities in the same synthetic challenge set.",
                  styles["BodyText"]),
        UnsupportedClaimsChart(benchmark["comparisons"]),
        Paragraph("The latest-observation baseline and the quality-blind ablation show different contributions. "
                  "Only the quality-blind variant shares the full system's alert rules.", styles["BodyText"]),
    ]


def inline(text):
    text = escape(text.translate(SUBSTITUTIONS))
    text = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda match: (f'<link color="#28556B" href="{match[2]}">{match[1]}</link>'
                       if match[2].startswith("https://") else f"<i>{match[1]}</i>"),
        text,
    )
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", text)
    return re.sub(r"`([^`]+)`", r'<font name="Courier">\1</font>', text)


def measured_table(rows, styles):
    paragraphs = [
        [Paragraph("<b>" + inline(item) + "</b>" if index == 0 else inline(item), styles["Cell"])
         for item in row]
        for index, row in enumerate(rows)
    ]
    table = Table(paragraphs, colWidths=[120, 98, 88, 73, 96], repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), LINE),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, CANVAS]),
        ("LINEBELOW", (0, -1), (-1, -1), .6, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return table


def story_from_source(styles):
    story = []
    table_rows = []
    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("|"):
            if not re.fullmatch(r"[|:\- ]+", line):
                table_rows.append([value.strip() for value in line.strip("|").split("|")])
            continue
        if table_rows:
            story.extend([measured_table(table_rows, styles), Spacer(1, 8)])
            table_rows = []
        if line.startswith("# "):
            story.extend([
                Paragraph("FLYTBASE AI ENGINEER ASSIGNMENT", styles["Eyebrow"]),
                Paragraph(inline(line[2:]), styles["Title"]),
                Paragraph("Observation-aware memory and evidence contracts for drone patrols", styles["Subtitle"]),
                Spacer(1, 13),
            ])
        elif line.startswith("## "):
            if line == "## Demonstration":
                story.append(PageBreak())
            story.append(Paragraph(inline(line[3:]), styles["Heading2"]))
            if line.startswith("## Architecture"):
                story.append(Pipeline())
        elif line.startswith("### "):
            story.append(Paragraph(inline(line[4:]), styles["Heading3"]))
        elif re.match(r"^[1-9]\. ", line):
            story.append(Paragraph(inline(line[3:]), styles["List"], bulletText=line[:2]))
        elif line.startswith("- "):
            story.append(Paragraph(inline(line[2:]), styles["List"], bulletText="•"))
        elif line:
            story.append(Paragraph(inline(line), styles["BodyText"]))
    if table_rows:
        story.append(measured_table(table_rows, styles))
    return story


def footer(canvas, document):
    canvas.saveState()
    width = document.pagesize[0]
    canvas.setStrokeColor(LINE)
    canvas.line(document.leftMargin, 16 * mm, width - document.rightMargin, 16 * mm)
    canvas.setFillColor(SECONDARY)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(document.leftMargin, 11 * mm, "SentinelIQ  /  Technical report")
    canvas.drawRightString(width - document.rightMargin, 11 * mm, str(document.page))
    canvas.restoreState()


def main():
    styles = getSampleStyleSheet()
    styles["BodyText"].fontSize = 10.5
    styles["BodyText"].leading = 14.8
    styles["BodyText"].textColor = INK
    styles["BodyText"].spaceAfter = 7
    styles["BodyText"].allowWidows = 0
    styles["Title"].alignment = 0
    styles["Title"].fontSize = 32
    styles["Title"].leading = 36
    styles["Title"].textColor = INK
    for heading in ("Heading2", "Heading3"):
        styles[heading].textColor = ACCENT
        styles[heading].spaceBefore = 12
    styles.add(ParagraphStyle("Eyebrow", fontName="Helvetica-Bold", fontSize=9, textColor=ACCENT, spaceAfter=12))
    styles.add(ParagraphStyle("Subtitle", fontSize=11.5, leading=15, textColor=SECONDARY))
    styles.add(ParagraphStyle("List", parent=styles["BodyText"], leftIndent=15, bulletIndent=0))
    styles.add(ParagraphStyle("Cell", fontSize=8.7, leading=11, textColor=INK, alignment=TA_CENTER))
    document = SimpleDocTemplate(str(OUTPUT), title="SentinelIQ technical report", author="SentinelIQ",
                                 pagesize=(595.28, 841.89), rightMargin=54, leftMargin=54,
                                 topMargin=47, bottomMargin=57)
    document.build(story_from_source(styles) + evidence_page(styles), onFirstPage=footer, onLaterPages=footer)
    print(OUTPUT)


if __name__ == "__main__":
    main()
