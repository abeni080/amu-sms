"""Live PDF (ReportLab) and Excel (openpyxl) export utilities."""
from io import BytesIO
from typing import Iterable

from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _sanitize_excel_cell(value):
    """Prevent CSV/Excel formula injection (=, +, -, @, tab, CR)."""
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{value}"
    return value


def build_excel_response(
    *, filename: str, title: str, headers: list[str], rows: Iterable[list]
) -> HttpResponse:
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]

    # Title banner
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(1, len(headers)))
    title_cell = ws.cell(row=1, column=1, value=_sanitize_excel_cell(title))
    title_cell.font = Font(bold=True, size=14, color="FFFFFF")
    title_cell.fill = PatternFill(start_color="0B2545", end_color="0B2545", fill_type="solid")
    title_cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 26

    # Headers
    header_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
    for col_idx, header in enumerate(headers, start=1):
        c = ws.cell(row=2, column=col_idx, value=_sanitize_excel_cell(str(header)))
        c.font = Font(bold=True, color="0B2545")
        c.fill = header_fill
        c.alignment = Alignment(horizontal="left", vertical="center")

    # Data rows
    for row_idx, row in enumerate(rows, start=3):
        for col_idx, val in enumerate(row, start=1):
            ws.cell(row=row_idx, column=col_idx, value=_sanitize_excel_cell(val))

    # Reasonable column widths
    for col_idx in range(1, len(headers) + 1):
        max_len = len(str(headers[col_idx - 1]))
        for r in range(3, ws.max_row + 1):
            v = ws.cell(row=r, column=col_idx).value
            if v is not None:
                max_len = max(max_len, len(str(v)))
        ws.column_dimensions[ws.cell(row=2, column=col_idx).column_letter].width = min(42, max_len + 4)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    response = HttpResponse(
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


def build_pdf_table_response(
    *,
    filename: str,
    institution_name: str,
    title: str,
    subtitle: str = "",
    headers: list[str],
    rows: list[list],
    use_landscape: bool = False,
) -> HttpResponse:
    buf = BytesIO()
    pagesize = landscape(A4) if use_landscape else A4
    doc = SimpleDocTemplate(
        buf,
        pagesize=pagesize,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0B2545")
    gold = colors.HexColor("#C89B3C")

    title_style = ParagraphStyle("AMUTitle", parent=styles["Heading1"], fontSize=15, textColor=navy, spaceAfter=2)
    sub_style = ParagraphStyle("AMUSub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#475569"), spaceAfter=10)
    cell_style = ParagraphStyle("AMUCell", parent=styles["Normal"], fontSize=8, leading=10)
    hdr_style = ParagraphStyle("AMUHdr", parent=styles["Normal"], fontSize=8.5, textColor=colors.white, leading=10)

    story = [
        Paragraph(institution_name, ParagraphStyle("AMUInst", parent=styles["Normal"], fontSize=10, textColor=gold, spaceAfter=2)),
        Paragraph(title, title_style),
    ]
    if subtitle:
        story.append(Paragraph(subtitle, sub_style))
    else:
        story.append(Spacer(1, 4 * mm))

    table_data = [[Paragraph(f"<b>{h}</b>", hdr_style) for h in headers]]
    for row in rows:
        table_data.append([Paragraph(str(val) if val is not None else "-", cell_style) for val in row])

    if len(table_data) == 1:
        table_data.append([Paragraph("No records found.", cell_style)] + [Paragraph("", cell_style)] * (len(headers) - 1))

    avail_width = pagesize[0] - 28 * mm
    col_width = avail_width / max(1, len(headers))
    tbl = Table(table_data, colWidths=[col_width] * len(headers), repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), navy),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(tbl)
    doc.build(story)

    buf.seek(0)
    response = HttpResponse(buf.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{filename}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response
