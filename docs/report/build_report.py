"""產生書面報告的 Word 檔與 PDF 預覽。

用法：python build_report.py（需要 python-docx；PDF 預覽另需 LibreOffice）
文字在 report_text.py，圖在 figures/（圖 4 由 make_figures.py 產生）。
PDF 用 headless LibreOffice 轉出，不開 Microsoft Word。
"""
import shutil
import subprocess
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

import report_text as T

HERE = Path(__file__).parent
FIG = HERE / "figures"
DOCX = HERE / "期末報告_雙北機車通勤路線事故比較工具.docx"
LATIN, CJK = "Times New Roman", "標楷體"
BODY_PT = 12
SMALL_PT = 10
ALIGN = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
         "right": WD_ALIGN_PARAGRAPH.RIGHT}


def set_fonts(run, size=BODY_PT, bold=False):
    run.font.name = LATIN
    run.font.size = Pt(size)
    run.font.bold = bold
    rpr = run._element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.append(fonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs"):
        fonts.set(qn(attr), LATIN)
    fonts.set(qn("w:eastAsia"), CJK)


def paragraph(doc, text, size=BODY_PT, bold=False, align=None, indent=True,
              before=0, after=4, line=1.2, keep_next=False):
    p = doc.add_paragraph()
    fmt = p.paragraph_format
    fmt.space_before, fmt.space_after = Pt(before), Pt(after)
    fmt.line_spacing = line
    fmt.keep_with_next = keep_next
    if indent:
        fmt.first_line_indent = Pt(size * 2)
    p.alignment = align if align is not None else WD_ALIGN_PARAGRAPH.JUSTIFY
    if text:
        set_fonts(p.add_run(text), size, bold)
    return p


def figure(doc, name, caption, width_cm):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(FIG / name), width=Cm(width_cm))
    paragraph(doc, caption, size=SMALL_PT, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False,
              after=10, line=1.15)


def cell_border(cell, **edges):
    """edges like top=12, bottom=6, sizes in eighths of a point."""
    tc_pr = cell._element.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for edge, size in edges.items():
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(size))
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tc_pr.append(borders)


def keep_row_together(row):
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:cantSplit")
    tr_pr.append(el)


def three_line_table(doc, caption, header, rows, widths, aligns):
    paragraph(doc, caption, size=SMALL_PT, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False,
              before=6, after=3, line=1.15, keep_next=True)
    table = doc.add_table(rows=1 + len(rows), cols=len(header))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    for j, w in enumerate(widths):  # LibreOffice reads the grid widths, Word the cell widths
        table.columns[j].width = Cm(w)
    tbl_pr = table._element.tblPr
    none = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        none.append(el)
    tbl_pr.append(none)
    for i, values in enumerate([header] + rows):
        keep_row_together(table.rows[i])
        for j, value in enumerate(values):
            cell = table.cell(i, j)
            cell.width = Cm(widths[j])
            cell.text = ""
            p = cell.paragraphs[0]
            p.alignment = ALIGN["center"] if i == 0 else ALIGN[aligns[j]]
            fmt = p.paragraph_format
            fmt.space_before, fmt.space_after = Pt(2), Pt(2)
            fmt.line_spacing = 1.1
            if i < len(rows):
                fmt.keep_with_next = True
            set_fonts(p.add_run(str(value)), SMALL_PT, bold=(i == 0))
            edges = {}
            if i == 0:
                edges.update(top=12, bottom=6)
            if i == len(rows):
                edges.update(bottom=12)
            if edges:
                cell_border(cell, **edges)
    paragraph(doc, "", indent=False, after=0, line=0.8)
    return table


def page_number_footer(section):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    set_fonts(run, SMALL_PT)
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if kind:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)


def build():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.top_margin = sec.bottom_margin = Cm(2.2)
    sec.left_margin = sec.right_margin = Cm(2.5)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = LATIN, Pt(BODY_PT)
    normal.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CJK)
    page_number_footer(sec)

    paragraph(doc, T.TITLE, size=18, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, after=6)
    paragraph(doc, T.AUTHOR, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, after=0)
    paragraph(doc, T.DATE, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, after=14)
    paragraph(doc, "摘要", size=13, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, after=4)
    paragraph(doc, T.ABSTRACT, after=4)
    p = paragraph(doc, "", indent=False, after=14)
    set_fonts(p.add_run("關鍵詞："), BODY_PT, bold=True)
    set_fonts(p.add_run(T.KEYWORDS))

    for block in T.BODY:
        kind = block[0]
        if kind == "h1":
            paragraph(doc, block[1], size=14, bold=True, indent=False, before=12, after=6, keep_next=True)
        elif kind == "h2":
            paragraph(doc, block[1], size=BODY_PT, bold=True, indent=False, before=6, after=4, keep_next=True)
        elif kind == "p":
            paragraph(doc, block[1])
        elif kind == "pl":  # 含長網址的段落，靠左以免左右對齊拉開字距
            paragraph(doc, block[1], align=WD_ALIGN_PARAGRAPH.LEFT)
        elif kind == "fig":
            figure(doc, block[1], block[2], block[3])
        elif kind == "table":
            three_line_table(doc, *block[1:])

    paragraph(doc, "參考文獻", size=14, bold=True, indent=False, before=12, after=6, keep_next=True)
    for ref in T.REFERENCES:
        p = paragraph(doc, ref, size=SMALL_PT + 0.5, indent=False, after=4, line=1.2,
                      align=WD_ALIGN_PARAGRAPH.LEFT)
        p.paragraph_format.left_indent = Cm(0.85)
        p.paragraph_format.first_line_indent = Cm(-0.85)
    doc.save(DOCX)
    print("wrote", DOCX)


def to_pdf():
    """PDF preview through headless LibreOffice with a private profile that carries
    標楷體 and Times New Roman (headless soffice here sees no system fonts)."""
    soffice = shutil.which("soffice")
    if not soffice:
        print("LibreOffice not found; skipped PDF preview")
        return
    profile = Path("/tmp") / "lo_profile_route_report"
    fonts = profile / "user" / "fonts"
    fonts.mkdir(parents=True, exist_ok=True)
    for src in [Path.home() / "Library/Fonts/KAIU.TTF",
                *Path("/System/Library/Fonts/Supplemental").glob("Times New Roman*.ttf")]:
        if src.exists() and not (fonts / src.name).exists():
            shutil.copy(src, fonts / src.name)
    subprocess.run([soffice, f"-env:UserInstallation=file://{profile}", "--headless",
                    "--convert-to", "pdf", "--outdir", str(HERE), str(DOCX)],
                   check=True, capture_output=True)
    print("wrote", DOCX.with_suffix(".pdf"))


if __name__ == "__main__":
    build()
    to_pdf()
