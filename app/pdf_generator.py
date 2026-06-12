from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
)
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT
from reportlab.graphics.shapes import Drawing, Rect, String, Group, Line
from reportlab.graphics import renderPDF
from datetime import datetime
import os


def _draw_sl_logo(width=60, height=50):
    """Draw the stylized 'SL' logo programmatically.
    Replace this with an Image() call if a logo file is provided.
    """
    d = Drawing(width, height)
    # Black background rectangle
    d.add(Rect(0, 0, width, height, fillColor=colors.black, strokeColor=colors.black))
    # "S" letter
    d.add(String(5, 10, "SL", fontName="Helvetica-Bold", fontSize=32,
                 fillColor=colors.white))
    # Horizontal line under "S" part
    d.add(Line(5, 8, width - 5, 8, strokeColor=colors.white, strokeWidth=2))
    return d


def _get_logo_flowable(business):
    """Return a logo Image. Checks:
    1. business.logo_path from database
    2. app/logo.png (bundled with the project)
    3. Programmatically drawn fallback
    """
    # 1. Check business config for logo_path
    logo_path = business.get("logo_path", "")
    if logo_path and os.path.exists(logo_path):
        return Image(logo_path, width=22*mm, height=18*mm)

    # 2. Check for bundled logo in app/ directory
    app_dir = os.path.dirname(os.path.abspath(__file__))
    bundled_logo = os.path.join(app_dir, "logo.png")
    if os.path.exists(bundled_logo):
        return Image(bundled_logo, width=22*mm, height=18*mm)

    # 3. Fallback: render the drawn logo to a temp file
    d = _draw_sl_logo(65, 50)
    temp_logo = os.path.join("generated_bills", "_temp_logo.png")
    os.makedirs("generated_bills", exist_ok=True)
    from reportlab.graphics import renderPM
    renderPM.drawToFile(d, temp_logo, fmt="PNG", dpi=150)
    return Image(temp_logo, width=22*mm, height=18*mm)


def generate_pdf(session, business, totals):
    """Generate invoice PDF using session data and business config.
    
    Args:
        session: Session dict with invoice_no, buyer, products, sale_type
        business: Business config dict (replaces old 'seller' param)
        totals: Pre-calculated GST totals dict
    
    Returns:
        Path to generated PDF file
    """
    invoice_no = session["invoice_no"]
    buyer = session["buyer"]
    products = session["products"]
    sale_type = session["sale_type"]
    bid = business.get("business_id", "default")

    # Output path — namespaced per business
    output_dir = os.path.join("generated_bills", bid)
    os.makedirs(output_dir, exist_ok=True)
    pdf_path = os.path.join(output_dir, f"invoice_{invoice_no}.pdf")

    doc = SimpleDocTemplate(
        pdf_path,
        pagesize=A4,
        rightMargin=12*mm,
        leftMargin=12*mm,
        topMargin=10*mm,
        bottomMargin=10*mm
    )

    PAGE_WIDTH = A4[0] - 24*mm  # usable width after margins

    elements = []

    # ── Styles ─────────────────────────────────────────────
    company_name_style = ParagraphStyle("company_name",
        fontSize=18, fontName="Helvetica-Bold",
        alignment=TA_CENTER, spaceAfter=0, leading=22)

    tax_invoice_style = ParagraphStyle("tax_invoice",
        fontSize=11, fontName="Helvetica-Bold",
        alignment=TA_CENTER, spaceAfter=2, leading=14)

    center_style = ParagraphStyle("center",
        fontSize=9, fontName="Helvetica",
        alignment=TA_CENTER, spaceAfter=1, leading=12)

    bold_center = ParagraphStyle("bold_center",
        fontSize=10, fontName="Helvetica-Bold",
        alignment=TA_CENTER, spaceAfter=2, leading=13)

    normal = ParagraphStyle("normal",
        fontSize=9, fontName="Helvetica",
        alignment=TA_LEFT, leading=12)

    normal_center = ParagraphStyle("normal_center",
        fontSize=9, fontName="Helvetica",
        alignment=TA_CENTER, leading=12)

    bold = ParagraphStyle("bold",
        fontSize=9, fontName="Helvetica-Bold",
        alignment=TA_LEFT, leading=12)

    bold_right = ParagraphStyle("bold_right",
        fontSize=9, fontName="Helvetica-Bold",
        alignment=TA_RIGHT, leading=12)

    right_style = ParagraphStyle("right",
        fontSize=9, fontName="Helvetica",
        alignment=TA_RIGHT, leading=12)

    small = ParagraphStyle("small",
        fontSize=7, fontName="Helvetica",
        alignment=TA_LEFT, leading=9)

    # ══════════════════════════════════════════════════════════
    # ── HEADER BLOCK (Logo + Company Info) ────────────────────
    # ══════════════════════════════════════════════════════════

    logo = _get_logo_flowable(business)

    header_content = [
        Paragraph("TAX INVOICE", tax_invoice_style),
        Paragraph(business.get("name", ""), company_name_style),
        Paragraph(business.get("address", ""), center_style),
        Paragraph(
            f'Email ID: {business.get("email", "")},  Mob: {business.get("mobile", "")}',
            center_style
        ),
        Paragraph(f'<b>GST IN: {business.get("gstin", "")}</b>', bold_center),
    ]

    # Wrap header text parts into a sub-table (stacked vertically)
    header_text_table = Table(
        [[item] for item in header_content],
        colWidths=[PAGE_WIDTH - 30*mm]
    )
    header_text_table.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))

    header_table = Table(
        [[logo, header_text_table]],
        colWidths=[28*mm, PAGE_WIDTH - 28*mm]
    )
    header_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (0, 0), "LEFT"),
        ("ALIGN", (1, 0), (1, 0), "CENTER"),
        ("BOX", (0, 0), (-1, -1), 1, colors.black),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (0, 0), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(header_table)
    elements.append(Spacer(1, 3*mm))

    # ══════════════════════════════════════════════════════════
    # ── BUYER DETAILS TABLE ───────────────────────────────────
    # ══════════════════════════════════════════════════════════
    date_str = datetime.now().strftime("%-d/%-m/%Y") if os.name != 'nt' else datetime.now().strftime("%#d/%#m/%Y")

    # Column widths for buyer table: Label | Value | ... | Info Label | Info Value
    b_col1 = 30*mm   # "Company Name" / "ADDRESS" / "GST IN" labels
    b_col5 = 28*mm   # "INVOICE NO" / "DATE" / "SALE TYPE" labels
    b_col6 = 22*mm   # values for invoice no, date, sale type
    b_col234 = PAGE_WIDTH - b_col1 - b_col5 - b_col6  # remaining for buyer value

    buyer_data = [
        # Row 0: "Buyer Detail" header spanning full width
        [Paragraph("<b>Buyer Detail</b>", bold), "", "", ""],
        # Row 1: Company Name | value | INVOICE NO | value
        [
            Paragraph("<b>Company Name</b>", bold),
            Paragraph(buyer.get("name", ""), normal),
            Paragraph("<b>INVOICE NO</b>", bold),
            Paragraph(str(invoice_no), normal_center),
        ],
        # Row 2: ADDRESS | value | DATE | value
        [
            Paragraph("<b>ADDRESS</b>", bold),
            Paragraph(buyer.get("address", ""), normal),
            Paragraph("<b>DATE</b>", bold),
            Paragraph(date_str, normal_center),
        ],
        # Row 3: GST IN | value | SALE TYPE | value
        [
            Paragraph("<b>GST IN</b>", bold),
            Paragraph(buyer.get("gstin", ""), bold),
            Paragraph("<b>SALE TYPE</b>", bold),
            Paragraph(sale_type, normal_center),
        ],
    ]

    buyer_table = Table(buyer_data, colWidths=[b_col1, b_col234, b_col5, b_col6])
    buyer_table.setStyle(TableStyle([
        # Span "Buyer Detail" header across all columns
        ("SPAN", (0, 0), (3, 0)),
        # Borders
        ("BOX", (0, 0), (-1, -1), 1, colors.black),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.black),
        # Thicker border for header row bottom
        ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
        # Alignment
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        # Padding
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(buyer_table)
    elements.append(Spacer(1, 3*mm))

    # ══════════════════════════════════════════════════════════
    # ── PRODUCT TABLE ─────────────────────────────────────────
    # ══════════════════════════════════════════════════════════
    product_header = [
        Paragraph("<b>S. No</b>", bold_center),
        Paragraph("<b>Description</b>", bold_center),
        Paragraph("<b>HSN Code</b>", bold_center),
        Paragraph("<b>GST RATE</b>", bold_center),
        Paragraph("<b>RATE</b>", bold_center),
        Paragraph("<b>QTY</b>", bold_center),
        Paragraph("<b>GROSS AMOUNT</b>", bold_center),
        Paragraph("<b>NET AMOUNT</b>", bold_center),
    ]

    product_rows = [product_header]
    for i, p in enumerate(products):
        gross = round(p["rate"] * p["qty"], 2)
        tax = round(gross * p["gst_rate"] / 100, 2)
        net = round(gross + tax, 2)
        product_rows.append([
            Paragraph(str(i + 1), normal_center),
            Paragraph(p["name"], normal),
            Paragraph(str(p["hsn"]), normal_center),
            Paragraph(f'{p["gst_rate"]}%', normal_center),
            Paragraph(str(p["rate"]), normal_center),
            Paragraph(f'{int(p["qty"])}', normal_center),
            Paragraph(str(gross), normal_center),
            Paragraph(str(net), normal_center),
        ])

    # Pad with empty rows to give the table visual height (minimum ~8 data rows)
    while len(product_rows) < 9:
        product_rows.append(["", "", "", "", "", "", "", ""])

    p_col_widths = [12*mm, 42*mm, 22*mm, 20*mm, 17*mm, 17*mm, 28*mm, 28*mm]
    product_table = Table(product_rows, colWidths=p_col_widths)
    product_table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 1, colors.black),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.black),
        # Header row styling
        ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.92, 0.92, 0.92)),
        ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(product_table)
    elements.append(Spacer(1, 3*mm))

    # ══════════════════════════════════════════════════════════
    # ── TERMS & CONDITIONS + SUMMARY (Side by Side) ───────────
    # ══════════════════════════════════════════════════════════
    terms_text = business.get("terms",
        "* OUR RISK RESPONSIBILITY CEASES ON THE DELIVERY OF THE GOODS TO\n  CARRIERS.\n"
        "* INTEREST @ 20% P.A. WILL BE CHARGED ON UNPAID AMOUNT  AFTER\n  DUE DATE\n"
        "* GOODS ONCE SOLD WILL NOT BE TAKEN BACK.\n"
        "* ALL DISPUTES SUBJECT TO THANE JURISDICTION ONLY"
    )

    terms_para = Paragraph(
        '<b>TERMS AND CONDITIONS:</b><br/>' + terms_text.replace("\n", "<br/>"),
        ParagraphStyle("terms", fontSize=7, fontName="Helvetica", leading=10,
                       alignment=TA_LEFT)
    )

    # Summary sub-table
    if sale_type == "State Sale":
        summary_data = [
            [Paragraph("<b>SUMMARY</b>", bold_center),
             Paragraph("<b>AMOUNT</b>", bold_right)],
            [Paragraph("GROSS AMOUNT", normal_center),
             Paragraph(str(totals["gross"]), right_style)],
            [Paragraph("CGST", normal_center),
             Paragraph(str(totals["cgst"]), right_style)],
            [Paragraph("SGST", normal_center),
             Paragraph(str(totals["sgst"]), right_style)],
            [Paragraph("<b>GRAND TOTAL</b>", bold_center),
             Paragraph(f'<b>{totals["grand_total"]}</b>', bold_right)],
        ]
    else:
        summary_data = [
            [Paragraph("<b>SUMMARY</b>", bold_center),
             Paragraph("<b>AMOUNT</b>", bold_right)],
            [Paragraph("GROSS AMOUNT", normal_center),
             Paragraph(str(totals["gross"]), right_style)],
            [Paragraph("IGST", normal_center),
             Paragraph(str(totals["igst"]), right_style)],
            [Paragraph("<b>GRAND TOTAL</b>", bold_center),
             Paragraph(f'<b>{totals["grand_total"]}</b>', bold_right)],
        ]

    summary_table = Table(summary_data, colWidths=[40*mm, 30*mm])
    summary_table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 1, colors.black),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.92, 0.92, 0.92)),
        ("LINEBELOW", (0, 0), (-1, 0), 1, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))

    terms_col_width = PAGE_WIDTH - 75*mm
    bottom_table = Table(
        [[terms_para, summary_table]],
        colWidths=[terms_col_width, 75*mm]
    )
    bottom_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (0, 0), 0),
        ("RIGHTPADDING", (1, 0), (1, 0), 0),
    ]))
    elements.append(bottom_table)
    elements.append(Spacer(1, 3*mm))

    # ══════════════════════════════════════════════════════════
    # ── AMOUNT IN WORDS ───────────────────────────────────────
    # ══════════════════════════════════════════════════════════
    from app.bot import amount_in_words
    words = amount_in_words(totals["grand_total"])

    words_data = [
        [Paragraph("<b>AMOUNT IN WORDS :</b>", bold),
         Paragraph(words, ParagraphStyle("words_val", fontSize=10,
                   fontName="Helvetica-Bold", alignment=TA_CENTER, leading=13))]
    ]
    words_table = Table(words_data, colWidths=[40*mm, PAGE_WIDTH - 40*mm])
    words_table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 1, colors.black),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("BACKGROUND", (0, 0), (0, 0), colors.Color(0.92, 0.92, 0.92)),
    ]))
    elements.append(words_table)
    elements.append(Spacer(1, 6*mm))

    # ══════════════════════════════════════════════════════════
    # ── SIGNATURE BLOCK ───────────────────────────────────────
    # ══════════════════════════════════════════════════════════
    sig_style = ParagraphStyle("sig", fontSize=10, fontName="Helvetica-BoldOblique",
                                alignment=TA_RIGHT, leading=13)
    mgr_style = ParagraphStyle("mgr", fontSize=10, fontName="Helvetica-Bold",
                                alignment=TA_RIGHT, leading=13)

    sig_data = [
        ["", Paragraph(f'for. {business.get("name", "")}', sig_style)],
        ["", ""],
        ["", ""],
        ["", Paragraph("PROPRIETOR/ MANAGER", mgr_style)],
    ]
    sig_table = Table(sig_data, colWidths=[PAGE_WIDTH - 90*mm, 90*mm])
    sig_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(sig_table)

    # ── Build PDF ──────────────────────────────────────────
    doc.build(elements)
    return pdf_path