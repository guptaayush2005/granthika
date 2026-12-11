from io import BytesIO
from datetime import datetime
from typing import Iterable, List, Sequence
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


NAVY = colors.HexColor("#0A192F")
ROYAL = colors.HexColor("#1D4ED8")
GOLD = colors.HexColor("#C9A227")
LIGHT_BG = colors.HexColor("#F8FAFC")


def build_table_pdf(title: str, subtitle: str, headers: Sequence[str], rows: Iterable[Sequence[str]]) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"<font color='#0A192F'><b>GRANTHIKA</b></font> — {title}", styles["Title"]))
    elements.append(Paragraph(f"<font color='#475569'>{subtitle} | Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}</font>", styles["Normal"]))
    elements.append(Spacer(1, 8 * mm))

    data: List[List[str]] = [list(headers)] + [[str(c if c is not None else "-") for c in r] for r in rows]
    if len(data) == 1:
        data.append(["No records found"] + [""] * (len(headers) - 1))

    table = Table(data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9),
                ("FONTSIZE", (0, 1), (-1, -1), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(table)
    doc.build(elements)
    return buf.getvalue()


def build_receipt_pdf(receipt_title: str, reference_no: str, fields: List[tuple[str, str]]) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm, bottomMargin=20 * mm)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("<font color='#0A192F'><b>GRANTHIKA</b></font>", styles["Title"]),
        Paragraph(f"<font color='#1D4ED8'><b>{receipt_title}</b></font> — Ref: <b>{reference_no}</b>", styles["Heading3"]),
        Spacer(1, 6 * mm),
    ]
    data = [["Field", "Details"]] + [[k, str(v)] for k, v in fields]
    table = Table(data, colWidths=[55 * mm, 110 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), ROYAL),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(table)
    elements.append(Spacer(1, 8 * mm))
    elements.append(Paragraph(f"<font size='8' color='#64748B'>Issued electronically by GRANTHIKA on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</font>", styles["Normal"]))
    doc.build(elements)
    return buf.getvalue()
