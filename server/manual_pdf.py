"""Conversion du manuel Markdown en véritable PDF téléchargeable."""

from __future__ import annotations

import re
from html import escape
from io import BytesIO
from pathlib import Path
from typing import Any


def _inline_markup(value: str) -> str:
    """Convertit les marqueurs Markdown inline courants en balises ReportLab."""
    value = escape(value, quote=False)
    value = re.sub(r"`([^`]+)`", r'<font name="DCCode">\1</font>', value)
    value = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", value)
    value = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<i>\1</i>", value)
    return value


def generer_manuel_pdf(markdown: str) -> bytes:
    """Produit un PDF paginé avec couverture, titres, tableaux et blocs de code."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (
        HRFlowable, PageBreak, Paragraph, Preformatted, SimpleDocTemplate,
        Spacer, Table, TableStyle,
    )

    buffer = BytesIO()
    font_dir = Path(__import__("reportlab").__path__[0]) / "fonts"
    regular = font_dir / "Vera.ttf"
    bold = font_dir / "VeraBd.ttf"
    italic = font_dir / "VeraIt.ttf"
    bold_italic = font_dir / "VeraBI.ttf"
    if regular.is_file():
        for name, path in (
            ("DCRegular", regular), ("DCBold", bold),
            ("DCItalic", italic), ("DCBoldItalic", bold_italic),
        ):
            if path.is_file():
                pdfmetrics.registerFont(TTFont(name, str(path)))
        pdfmetrics.registerFontFamily(
            "DCRegular", normal="DCRegular", bold="DCBold",
            italic="DCItalic", boldItalic="DCBoldItalic",
        )
        pdfmetrics.registerFont(TTFont("DCCode", str(regular)))
        base_font = "DCRegular"
        heading_font = "DCBold"
    else:
        base_font = "Helvetica"
        heading_font = "Helvetica-Bold"

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="DCBody", parent=styles["BodyText"], fontName=base_font,
        fontSize=9, leading=13, spaceAfter=5, textColor=colors.HexColor("#20242b"),
    ))
    styles.add(ParagraphStyle(
        name="DCH1", parent=styles["Heading1"], fontName=heading_font,
        fontSize=17, leading=21, textColor=colors.HexColor("#b5121b"),
        spaceBefore=13, spaceAfter=9, keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name="DCH2", parent=styles["Heading2"], fontName=heading_font,
        fontSize=13, leading=17, textColor=colors.HexColor("#20242b"),
        spaceBefore=10, spaceAfter=6, keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name="DCH3", parent=styles["Heading3"], fontName=heading_font,
        fontSize=10.5, leading=14, textColor=colors.HexColor("#333333"),
        spaceBefore=8, spaceAfter=4, keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name="DCCover", fontName=heading_font, fontSize=26, leading=32,
        alignment=TA_CENTER, textColor=colors.HexColor("#b5121b"),
        spaceAfter=14,
    ))
    styles.add(ParagraphStyle(
        name="DCSubtitle", fontName=base_font, fontSize=12, leading=18,
        alignment=TA_CENTER, textColor=colors.HexColor("#444444"),
    ))
    styles.add(ParagraphStyle(
        name="DCCell", fontName=base_font, fontSize=7.5, leading=10,
        textColor=colors.HexColor("#20242b"),
    ))
    styles.add(ParagraphStyle(
        name="DCCellHead", fontName=heading_font, fontSize=7.5, leading=10,
        textColor=colors.white,
    ))

    def draw_page(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        width, height = A4
        if doc.page > 1:
            canvas.setStrokeColor(colors.HexColor("#dddddd"))
            canvas.line(18 * mm, height - 14 * mm, width - 18 * mm, height - 14 * mm)
            canvas.setFont(base_font, 7)
            canvas.setFillColor(colors.HexColor("#777777"))
            canvas.drawString(18 * mm, height - 11 * mm, "DARKCODEX · MANUEL DE FORMATION")
            canvas.drawRightString(width - 18 * mm, 11 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=22 * mm, bottomMargin=18 * mm,
        title="Manuel complet de formation DarkCodex",
        author="MOUSSA RAM — DarkCodex",
        subject="Guide de formation DarkCodex pour Android, Termux, Linux et Windows",
    )
    story: list[Any] = [
        Spacer(1, 45 * mm),
        Paragraph("DARKCODEX", styles["DCCover"]),
        Paragraph("MANUEL COMPLET DE FORMATION", styles["DCCover"]),
        Spacer(1, 5 * mm),
        Paragraph("Guide technique et pédagogique", styles["DCSubtitle"]),
        Paragraph("Android · Termux · Linux · Windows", styles["DCSubtitle"]),
        Spacer(1, 12 * mm),
        HRFlowable(width="55%", thickness=2, color=colors.HexColor("#b5121b"), hAlign="CENTER"),
        Spacer(1, 12 * mm),
        Paragraph("Apprendre à installer, configurer, utiliser et maîtriser DarkCodex.", styles["DCSubtitle"]),
        Spacer(1, 35 * mm),
        Paragraph("Édition officielle · 7 décembre 2026", styles["DCSubtitle"]),
        PageBreak(),
    ]

    lines = markdown.splitlines()
    in_code = False
    code_lines: list[str] = []
    in_table = False
    table_rows: list[list[str]] = []
    list_items: list[str] = []

    def flush_list() -> None:
        nonlocal list_items
        if list_items:
            for item in list_items:
                story.append(Paragraph("• " + _inline_markup(item), styles["DCBody"]))
            list_items = []

    def flush_table() -> None:
        nonlocal table_rows, in_table
        if not table_rows:
            in_table = False
            return
        data = []
        for row_index, row in enumerate(table_rows):
            cells = [cell.strip() for cell in row]
            if row_index == 1 and all(re.fullmatch(r":?-{3,}:?", c or "---") for c in cells):
                continue
            style = "DCCellHead" if row_index == 0 else "DCCell"
            data.append([Paragraph(_inline_markup(c), styles[style]) for c in cells])
        if data:
            widths = [doc.width / max(1, len(data[0]))] * len(data[0])
            table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#252525")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cccccc")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f5f6")]),
            ]))
            story.extend([Spacer(1, 3), table, Spacer(1, 7)])
        table_rows = []
        in_table = False

    for raw in lines:
        line = raw.rstrip()
        if line.startswith("```"):
            flush_list()
            flush_table()
            if in_code:
                story.append(Preformatted("\n".join(code_lines), ParagraphStyle(
                    "DCPre", fontName="DCCode" if regular.is_file() else "Courier",
                    fontSize=7, leading=9, backColor=colors.HexColor("#f1f2f4"),
                    borderColor=colors.HexColor("#dddddd"), borderWidth=0.5,
                    borderPadding=6, leftIndent=4, rightIndent=4, spaceBefore=4, spaceAfter=8,
                )))
                code_lines = []
                in_code = False
            else:
                in_code = True
            continue
        if in_code:
            code_lines.append(line)
            continue
        if line.startswith("|") and line.endswith("|"):
            flush_list()
            in_table = True
            table_rows.append([part.strip() for part in line.strip("|").split("|")])
            continue
        if in_table:
            flush_table()
        if not line.strip():
            flush_list()
            continue
        if line.startswith("# "):
            flush_list()
            story.append(Paragraph(_inline_markup(line[2:]), styles["DCH1"]))
        elif line.startswith("## "):
            flush_list()
            story.append(Paragraph(_inline_markup(line[3:]), styles["DCH1"]))
        elif line.startswith("### "):
            flush_list()
            story.append(Paragraph(_inline_markup(line[4:]), styles["DCH2"]))
        elif line.startswith("#### "):
            flush_list()
            story.append(Paragraph(_inline_markup(line[5:]), styles["DCH3"]))
        elif line.startswith("> "):
            flush_list()
            story.append(Paragraph("— " + _inline_markup(line[2:]), styles["DCBody"]))
        elif re.match(r"^\s*[-*+]\s+", line):
            list_items.append(re.sub(r"^\s*[-*+]\s+", "", line))
        elif re.match(r"^\s*\d+\.\s+", line):
            list_items.append(re.sub(r"^\s*\d+\.\s+", "", line))
        elif line.strip() in {"---", "***", "___"}:
            flush_list()
            story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#dddddd")))
        else:
            flush_list()
            story.append(Paragraph(_inline_markup(line), styles["DCBody"]))

    flush_list()
    flush_table()
    if in_code and code_lines:
        story.append(Preformatted("\n".join(code_lines), styles["Code"]))
    doc.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    return buffer.getvalue()
