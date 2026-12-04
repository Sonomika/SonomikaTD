"""Rebuild the distributed manual PDF from production/manual.md."""
from __future__ import annotations

import html
import os
import re
import shutil

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase import pdfmetrics
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
)


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SOURCE = os.path.join(ROOT, "production", "manual.md")
OUTPUT = os.path.join(ROOT, "output", "pdf", "Sonomika_Manual.pdf")
PRODUCTION_OUTPUT = os.path.join(ROOT, "production", "manual.pdf")


def ascii_safe(text: str) -> str:
    replacements = {
        "\u2013": "-",
        "\u2014": "-",
        "\u2011": "-",
        "\u2212": "-",
        "\u2192": "->",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2026": "...",
        "\u00a0": " ",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def inline_markup(text: str) -> str:
    text = ascii_safe(text)
    # Printed section references should show the section name, not a raw slug.
    text = re.sub(r"\[([^\]]+)\]\(#[^)]+\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)
    text = html.escape(text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    text = re.sub(
        r"`([^`]+)`",
        r'<font name="Courier" color="#000000">\1</font>',
        text,
    )
    return text


def build_story(markdown: str):
    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "Body",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=9.3,
        leading=13.2,
        textColor=colors.black,
        spaceAfter=5,
        allowWidows=0,
        allowOrphans=0,
    )
    h1 = ParagraphStyle(
        "H1",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=26,
        leading=30,
        textColor=colors.black,
        alignment=TA_CENTER,
        spaceAfter=15,
    )
    h2 = ParagraphStyle(
        "H2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=17,
        leading=21,
        textColor=colors.black,
        spaceBefore=12,
        spaceAfter=7,
        keepWithNext=True,
    )
    h3 = ParagraphStyle(
        "H3",
        parent=styles["Heading3"],
        fontName="Helvetica-Bold",
        fontSize=12.5,
        leading=16,
        textColor=colors.black,
        spaceBefore=9,
        spaceAfter=5,
        keepWithNext=True,
    )
    h4 = ParagraphStyle(
        "H4",
        parent=h3,
        fontSize=10.5,
        leading=14,
        textColor=colors.black,
    )
    bullet = ParagraphStyle(
        "Bullet",
        parent=body,
        leftIndent=13,
        firstLineIndent=-8,
        bulletIndent=2,
        spaceAfter=3,
    )
    code = ParagraphStyle(
        "Code",
        parent=body,
        fontName="Courier",
        fontSize=7.6,
        leading=10,
        leftIndent=8,
        rightIndent=8,
        borderColor=colors.HexColor("#b0b0b0"),
        borderWidth=0.5,
        borderPadding=7,
        backColor=colors.HexColor("#f3f7f8"),
        spaceBefore=4,
        spaceAfter=8,
    )

    story = []
    lines = markdown.splitlines()
    paragraph = []
    in_code = False
    code_lines = []

    def flush_paragraph():
        if paragraph:
            story.append(Paragraph(inline_markup(" ".join(paragraph)), body))
            paragraph.clear()

    for raw in lines:
        line = raw.rstrip()
        if line.startswith("```"):
            flush_paragraph()
            if in_code:
                story.append(Preformatted(ascii_safe("\n".join(code_lines)), code))
                code_lines.clear()
                in_code = False
            else:
                in_code = True
            continue
        if in_code:
            code_lines.append(line)
            continue
        if not line.strip():
            flush_paragraph()
            continue
        if line.strip() == "---":
            flush_paragraph()
            story.append(Spacer(1, 4 * mm))
            continue
        heading = re.match(r"^(#{1,4})\s+(.+)$", line)
        if heading:
            flush_paragraph()
            level = len(heading.group(1))
            text = inline_markup(heading.group(2))
            if level == 1:
                story.append(Paragraph(text, h1))
            elif level == 2:
                story.append(Paragraph(text, h2))
            elif level == 3:
                story.append(Paragraph(text, h3))
            else:
                story.append(Paragraph(text, h4))
            continue
        item = re.match(r"^\s*[-*]\s+(.+)$", line)
        numbered = re.match(r"^\s*(\d+)\.\s+(.+)$", line)
        if item or numbered:
            flush_paragraph()
            if item:
                marker, text = "-", item.group(1)
            else:
                marker, text = numbered.group(1) + ".", numbered.group(2)
            story.append(
                Paragraph(
                    inline_markup(text),
                    bullet,
                    bulletText=marker,
                )
            )
            continue
        if line.startswith("|"):
            flush_paragraph()
            story.append(Preformatted(ascii_safe(line), code))
            continue
        paragraph.append(line.strip())

    flush_paragraph()
    if code_lines:
        story.append(Preformatted(ascii_safe("\n".join(code_lines)), code))
    # Keep this short final reference section together rather than leaving
    # its last few bullets alone on the final page.
    for index, flowable in enumerate(story):
        if isinstance(flowable, Paragraph) and flowable.getPlainText() == 'Making Effects For Sonomika':
            story[index:] = [KeepTogether(story[index:])]
            break
    return story


def footer(canvas, doc):
    canvas.saveState()
    width, _ = A4
    canvas.setStrokeColor(colors.HexColor("#b0b0b0"))
    canvas.line(18 * mm, 14 * mm, width - 18 * mm, 14 * mm)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.black)
    canvas.drawString(18 * mm, 9 * mm, "Sonomika Manual")
    canvas.drawRightString(width - 18 * mm, 9 * mm, str(doc.page))
    canvas.restoreState()


def main():
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(SOURCE, encoding="utf-8") as stream:
        markdown = stream.read()
    doc = SimpleDocTemplate(
        OUTPUT,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=17 * mm,
        bottomMargin=19 * mm,
        title="Sonomika Manual",
        author="Sonomika",
    )
    doc.build(build_story(markdown), onFirstPage=footer, onLaterPages=footer)
    shutil.copy2(OUTPUT, PRODUCTION_OUTPUT)
    print(OUTPUT)
    print(PRODUCTION_OUTPUT)


if __name__ == "__main__":
    main()
