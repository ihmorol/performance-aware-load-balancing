"""Turns draft.md into a Word file: python paper/build_docx.py [draft.md] [out.docx]. Needs python-docx.

Reads only the Markdown the draft uses: headings, paragraphs, bullet and numbered
lists, quotes, tables, images, bold, italic, code, and links.
"""
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

INLINE = re.compile(r"(\*\*.+?\*\*|\*[^* ][^*]*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))")


def add_text(paragraph, text, size=None):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**"):
            run = paragraph.add_run(part[2:-2])
            run.bold = True
        elif part.startswith("*") and len(part) > 2:
            run = paragraph.add_run(part[1:-1])
            run.italic = True
        elif part.startswith("`"):
            run = paragraph.add_run(part[1:-1])
            run.font.name = "Consolas"
        elif part.startswith("[") and "](" in part:
            run = paragraph.add_run(part[1:part.index("](")])
        else:
            run = paragraph.add_run(part)
        if size:
            run.font.size = Pt(size)


def add_table(doc, lines):
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in lines]
    rows = [row for row in rows if not all(set(cell) <= set(":- ") for cell in row)]
    table = doc.add_table(len(rows), len(rows[0]), style="Table Grid")
    for i, row in enumerate(rows):
        for j, text in enumerate(row):
            paragraph = table.cell(i, j).paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(0)
            paragraph.paragraph_format.line_spacing = 1.0
            paragraph.paragraph_format.keep_with_next = True  # stays with its caption below
            add_text(paragraph, f"**{text}**" if i == 0 and text else text, size=8.5 if len(row) > 4 else 9.5)
    # Repeat the heading row if a table runs over a page, and never split a row.
    for i, row in enumerate(table.rows):
        properties = row._tr.get_or_add_trPr()
        for tag in (["w:tblHeader"] if i == 0 else []) + ["w:cantSplit"]:
            properties.append(OxmlElement(tag))


def page_number(doc):
    paragraph = doc.sections[0].footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        run = paragraph.add_run()
        element = OxmlElement("w:fldChar" if kind else "w:instrText")
        if kind:
            element.set(qn("w:fldCharType"), kind)
        else:
            element.text = text
        run._r.append(element)


def build(source: Path, target: Path) -> None:
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Cm(2.54)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Times New Roman", Pt(12)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.15
    for level, size in (("Title", 18), ("Heading 1", 14), ("Heading 2", 12), ("Heading 3", 12)):
        style = doc.styles[level]
        style.font.name, style.font.size, style.font.bold = "Times New Roman", Pt(size), True
        style.font.italic = level == "Heading 3"
        style.font.color.rgb = RGBColor(0, 0, 0)
        fonts = style.element.rPr.rFonts
        for name in list(fonts.attrib):
            if name.endswith("Theme"):
                del fonts.attrib[name]
        fonts.set(qn("w:hAnsi"), "Times New Roman")
        style.paragraph_format.space_after = Pt(4)
    quote = doc.styles["Intense Quote"].font
    quote.color.rgb, quote.bold = RGBColor(0, 0, 0), False
    page_number(doc)

    blocks = re.split(r"\n\s*\n", source.read_text(encoding="utf-8").strip())
    for number, block in enumerate(blocks):
        lines = block.splitlines()
        first = lines[0]
        if first.startswith("# "):
            doc.add_paragraph(first[2:], style="Title").alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif first.startswith("## "):
            doc.add_heading(first[3:], 1)
        elif first.startswith("### "):
            doc.add_heading(first[4:], 2)
        elif first.startswith("#### "):
            doc.add_heading(first[5:], 3)
        elif first.startswith("|"):
            add_table(doc, lines)
        elif first.startswith("!["):
            path = source.parent / re.search(r"\]\(([^)]+)\)", first).group(1)
            paragraph = doc.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.keep_with_next = True
            paragraph.add_run().add_picture(str(path), width=Cm(15.9))
        elif first.startswith("> "):
            add_text(doc.add_paragraph(style="Intense Quote"), " ".join(line[2:] for line in lines))
        elif re.match(r"(- |\d+\. )", first):
            references = blocks[number - 1].startswith("## References")
            for line in lines:
                mark, text = re.match(r"(- |\d+\. )(.*)", line).groups()
                if mark == "- ":
                    add_text(doc.add_paragraph(style="List Bullet"), text)
                    continue
                # The number is typed, so every list starts again at 1 and citations match.
                paragraph = doc.add_paragraph()
                paragraph.paragraph_format.left_indent = Cm(0.9)
                paragraph.paragraph_format.first_line_indent = Cm(-0.9)
                paragraph.paragraph_format.tab_stops.add_tab_stop(Cm(0.9))
                label = f"[{mark[:-2]}]" if references else mark.strip()
                add_text(paragraph, f"{label}\t{text}", size=10 if references else None)
        else:
            paragraph = doc.add_paragraph()
            caption = re.match(r"(Table|Figure) \d+\. ", first)
            add_text(paragraph, " ".join(lines), size=10 if caption else None)
            if caption:
                paragraph.paragraph_format.space_before = Pt(4)
                paragraph.paragraph_format.space_after = Pt(10)
            if caption or number == 1:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.save(target)


if __name__ == "__main__":
    here = Path(__file__).parent
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else here / "draft.md"
    build(source, Path(sys.argv[2]) if len(sys.argv) > 2 else source.with_suffix(".docx"))
