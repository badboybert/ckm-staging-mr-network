# -*- coding: utf-8 -*-
"""One markdown-table renderer for every .docx this project builds.

WHY THIS FILE EXISTS
--------------------
Round 4 found the Additional-files table shipping in CKM_Paper4_manuscript.docx as SEVEN paragraphs
of literal pipe syntax, separator row included:

    | File | Format | Title | Description |
    |---|---|---|---|
    | Additional file 1 | DOCX | STROBE-MR checklist | ... |

The same table renders correctly in DECLARATIONS.docx, because build_submission_v1.py has a
`render_table` and build_manuscript_docx.py's `add_body` never had one. Two renderers, one of them
fixed — the fork pattern in CLAUDE.md §9. Both now import from here, so a fix cannot land in one and
not the other.

`add_inline` is passed in rather than imported: the two builders style runs differently (font size,
bold headers) and only the TABLE construction is shared.
"""
# --- portable roots -----------------------------------------------------------------------------
# Injected by the deposit builder (scripts/build_repo.py, not included in this deposit). The working
# tree hardcoded an absolute local path; the deposit resolves it from CKM_P4_BASE, or from this file's
# own location (repo/code/ plays the role the working tree called independent_build/). Raw GWAS summary
# statistics are NOT deposited: set CKM_ROOT to wherever you obtained them to re-run the extraction steps.
import os as _os
P4_BASE = _os.environ.get("CKM_P4_BASE") or _os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__)))
P4_ROOT = _os.environ.get("CKM_P4_ROOT") or _os.path.dirname(P4_BASE)
CKM_ROOT = _os.environ.get("CKM_ROOT") or _os.path.dirname(P4_ROOT)
SHARED_LIB = _os.environ.get("CKM_SHARED_LIB") or _os.path.join(CKM_ROOT, "_shared")
# ------------------------------------------------------------------------------------------------

from docx.shared import Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

SEP = set("-: ")

# python-docx's template ships docProps/app.xml claiming the file was written by "Microsoft Macintosh
# Word" 14.0 from "Normal.dotm", with zero page and word counts, plus a template thumbnail image. None
# of that describes a generated document (2026-09-28). This is the extended-properties part written in
# its place: only elements that state a fact about every generated file.
_APP_XML = (b"<?xml version='1.0' encoding='UTF-8' standalone='yes'?>\n"
            b'<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
            b'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
            b"<DocSecurity>0</DocSecurity><ScaleCrop>false</ScaleCrop><LinksUpToDate>false</LinksUpToDate>"
            b"<SharedDoc>false</SharedDoc><HyperlinksChanged>false</HyperlinksChanged></Properties>")


def scrub_generator_props(path):
    """Replace the template's extended properties and drop its thumbnail, in place, then read the file
    back and raise if any template value survives. Call after Document.save()."""
    import os
    import re
    import zipfile
    with zipfile.ZipFile(path) as z:
        entries = [(i, z.read(i.filename)) for i in z.infolist()]
    tmp = path + ".scrub"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as out:
        for info, data in entries:
            name = info.filename
            if name.startswith("docProps/thumbnail"):
                continue
            if name == "docProps/app.xml":
                data = _APP_XML
            elif name == "_rels/.rels":
                data = re.sub(rb'<Relationship [^>]*Type="[^"]*/metadata/thumbnail"[^>]*/>', b"", data)
            elif name == "[Content_Types].xml":
                data = re.sub(rb'<Override PartName="/docProps/thumbnail[^"]*"[^>]*/>', b"", data)
            zi = zipfile.ZipInfo(name, date_time=info.date_time)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = info.external_attr
            out.writestr(zi, data)
    os.replace(tmp, path)
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        app = z.read("docProps/app.xml")
        rels = z.read("_rels/.rels")
    if (any(n.startswith("docProps/thumbnail") for n in names) or b"thumbnail" in rels
            or re.search(rb"<(Application|AppVersion|Template)\b", app)):
        raise RuntimeError(f"{os.path.basename(path)}: template extended properties or thumbnail survived")


def add_page_number_footer(section):
    """A centred PAGE field in the section's footer (2026-09-28). Moved here from build_manuscript_docx.py
    so the manuscript, the STROBE-MR checklist and the Supplementary Information number their pages with
    one implementation. The literal "1" is the field's cached result; Word recomputes it per page."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    run = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = "1"
    run.append(t)
    fld.append(run)
    p._p.append(fld)
    return p


def is_table_row(line):
    """A markdown table row: starts and ends with a pipe and has at least one interior pipe."""
    s = line.strip()
    return s.startswith("|") and s.endswith("|") and s.count("|") >= 3


def split_row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _no_split(row):
    """Word: <w:cantSplit/> — do not break this row across a page boundary."""
    pr = row._tr.get_or_add_trPr()
    if pr.find(qn("w:cantSplit")) is None:
        pr.append(OxmlElement("w:cantSplit"))


def _repeat_header(row):
    """Word: <w:tblHeader/> — repeat this row at the top of every page the table spans."""
    pr = row._tr.get_or_add_trPr()
    if pr.find(qn("w:tblHeader")) is None:
        pr.append(OxmlElement("w:tblHeader"))


def render_md_table(doc, rows, add_inline, font_pt=8, bold_header=True):
    """Render consecutive markdown pipe rows as a real Word table. Drops the |---|---| separator.

    Round 5 (M6): every row is marked cantSplit and the header row tblHeader. The Additional-files
    table was breaking mid-row across manuscript pages 44-45, leaving the orphan fragments
    "SupplFig7)." and "study." stranded at the top of the next page — in the manuscript AND in the
    standalone Declarations, because both render through this one function. Setting it here means
    neither builder can regress, and any future table inherits the same behaviour.
    """
    cells = [split_row(r) for r in rows]
    cells = [c for c in cells if not all(set(x) <= SEP for x in c)]
    if not cells:
        return None
    ncol = len(cells[0])
    t = doc.add_table(rows=len(cells), cols=ncol)
    t.style = "Table Grid"
    for ri, row in enumerate(t.rows):
        _no_split(row)
        if ri == 0 and bold_header:
            _repeat_header(row)
    for ri, row in enumerate(cells):
        for ci, val in enumerate(row):
            if ci >= ncol:
                continue
            cell = t.cell(ri, ci)
            cell.paragraphs[0].text = ""
            add_inline(cell.paragraphs[0], val)
            for run in cell.paragraphs[0].runs:
                run.font.size = Pt(font_pt)
                if ri == 0 and bold_header:
                    run.font.bold = True
            # Round 10 (fix verification): a repeating header row can still be left alone at the foot
            # of a page (Table 1 did, on manuscript page 58, before its first body row started page 59).
            # Keep the header with the row after it.
            if ri == 0 and bold_header and len(cells) > 1:
                for p in cell.paragraphs:
                    p.paragraph_format.keep_with_next = True
    return t
