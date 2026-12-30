"""PDF generation helpers — wedding-package quote + booking receipt.

Kept in a dedicated module to keep server.py lean. Callers supply a plain
dict; these functions return raw PDF bytes (no I/O).
"""
import os
import urllib.request
from io import BytesIO
from datetime import datetime, timezone

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image


NAVY = colors.HexColor("#0B3B5C")
GOLD = colors.HexColor("#D4A94A")
CORAL = colors.HexColor("#E86A3C")
GREY = colors.HexColor("#64748B")
SAND = colors.HexColor("#FBF7EF")
INK = colors.HexColor("#0B192C")

# Cached Rox Taxi logo — read from the local frontend build (portable
# after VPS deploy), converted to PNG for reportlab (which handles webp
# poorly on some builds), and reused on every PDF.
_LOGO_CACHE = "/tmp/rox_logo.png"
_LOCAL_LOGO_CANDIDATES = [
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "logo-gold.webp"),
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "logo-mark.png"),
    "/app/frontend/public/logo-gold.webp",
]
# Optional remote fallback (overridable via env for future CDN moves)
_LOGO_URL = os.environ.get(
    "PDF_LOGO_URL",
    "https://roxtaxi.com/logo-gold.webp",
)


def _load_logo():
    """Return a reportlab Image flowable for the header, or None on failure.
    We prefer a hard failure to render *without* a logo over a broken PDF."""
    try:
        if not os.path.exists(_LOGO_CACHE):
            raw = None
            # 1) Prefer a bundled local file — always available on the VPS.
            for path in _LOCAL_LOGO_CANDIDATES:
                if os.path.exists(path):
                    with open(path, "rb") as fh:
                        raw = fh.read()
                    break
            # 2) Fall back to the public URL only if no local file found.
            if raw is None:
                raw = urllib.request.urlopen(_LOGO_URL, timeout=8).read()
            # Convert webp/png → PNG via PIL for maximum reportlab compat.
            from PIL import Image as PILImage
            im = PILImage.open(BytesIO(raw)).convert("RGBA")
            im.save(_LOGO_CACHE, "PNG")
        img = Image(_LOGO_CACHE, width=1.1 * inch, height=1.1 * inch)
        img.hAlign = "LEFT"
        return img
    except Exception:
        return None


def build_wedding_pdf(inquiry: dict) -> bytes:
    """Render a wedding-package quote PDF. `inquiry` must include:
      _pdf_rows: list[[label, "$amount"]] pre-formatted line items,
      _subtotal: float,
      _disc_pct: float (0..1),
      estimated_total: optional float (falls back to subtotal - discount).
    """
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.75 * inch, rightMargin=0.75 * inch, topMargin=0.75 * inch, bottomMargin=0.75 * inch)
    styles = getSampleStyleSheet()
    title = ParagraphStyle("title", parent=styles["Title"], fontName="Times-Italic", fontSize=32, textColor=NAVY, spaceAfter=6, leading=34)
    sub = ParagraphStyle("sub", parent=styles["Normal"], fontName="Helvetica", fontSize=9, textColor=GREY, spaceAfter=18, letterSpacing=1)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontName="Times-Italic", fontSize=18, textColor=NAVY, spaceBefore=10, spaceAfter=8)
    p = ParagraphStyle("p", parent=styles["Normal"], fontName="Helvetica", fontSize=10, textColor=INK, leading=14, spaceAfter=6)
    small = ParagraphStyle("small", parent=styles["Normal"], fontName="Helvetica", fontSize=8, textColor=GREY, leading=11)

    story = []
    logo = _load_logo()
    if logo:
        story.append(logo)
        story.append(Spacer(1, 6))
    story.append(Paragraph("ROX TAXI SERVICE AND TOURS", sub))
    story.append(Paragraph(f"Wedding Package for <font color='#D4A94A'><i>{inquiry.get('customer_name','the happy couple')}</i></font>", title))
    story.append(Paragraph(f"REFERENCE {inquiry['id']} · EVENT DATE {inquiry.get('event_date','')} · {inquiry.get('guest_count',0)} GUESTS", sub))

    lines = list(inquiry.get("_pdf_rows", []))
    if lines:
        story.append(Paragraph("Your package", h2))
        tbl = Table([["Item", "Amount"]] + lines, colWidths=[4.5 * inch, 1.5 * inch], hAlign="LEFT")
        tbl.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("TEXTCOLOR", (0, 0), (-1, 0), NAVY),
            ("BACKGROUND", (0, 0), (-1, 0), SAND),
            ("LINEBELOW", (0, 0), (-1, 0), 0.5, NAVY),
            ("LINEBELOW", (0, -1), (-1, -1), 0.5, GREY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SAND]),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("FONTNAME", (1, 1), (1, -1), "Courier"),
            ("TEXTCOLOR", (1, 1), (1, -1), NAVY),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(tbl)
        story.append(Spacer(1, 12))

    subtotal = float(inquiry.get("_subtotal", 0))
    disc_pct = float(inquiry.get("_disc_pct", 0))
    discount = subtotal * disc_pct
    total = float(inquiry.get("estimated_total") or (subtotal - discount))

    totals_rows = [["Subtotal", f"${subtotal:,.2f}"]]
    if disc_pct:
        totals_rows.append([f"Group discount ({int(disc_pct*100)}%)", f"-${discount:,.2f}"])
    totals_rows.append(["Estimated total", f"${total:,.2f}"])

    tot = Table(totals_rows, colWidths=[4.5 * inch, 1.5 * inch], hAlign="LEFT")
    tot.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("FONTNAME", (0, -1), (-1, -1), "Times-Bold"),
        ("FONTSIZE", (0, -1), (-1, -1), 14),
        ("TEXTCOLOR", (0, -1), (-1, -1), CORAL),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.5, NAVY),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(tot)

    story.append(Spacer(1, 24))
    story.append(Paragraph("What happens next", h2))
    story.append(Paragraph(
        "Our concierge will confirm final pricing within <b>2 hours</b> during business hours. Once you approve, "
        "we send a Stripe / PayPal / Zelle link and lock in your date. Cancellations at least 48 hours before the "
        "service are refundable minus a 15% fee.",
        p,
    ))

    if inquiry.get("notes"):
        story.append(Spacer(1, 6))
        story.append(Paragraph("Your notes", h2))
        story.append(Paragraph(inquiry["notes"].replace("\n", "<br/>"), p))

    story.append(Spacer(1, 30))
    story.append(Paragraph(
        "Rox Taxi Service &amp; Tours · Nassau, New Providence · The Bahamas<br/>"
        "hello@roxtaxi.com · facebook.com/roxtaxiservice · Estimate valid 30 days from date of issue.",
        small,
    ))

    doc.build(story)
    return buf.getvalue()


def _legacy_receipt_pdf(booking: dict) -> bytes:
    """Previous receipt layout (superseded by pdf_docs.build_receipt_pdf)."""
    buf = BytesIO()
    doc_pdf = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.75 * inch, rightMargin=0.75 * inch, topMargin=0.75 * inch, bottomMargin=0.75 * inch)
    styles = getSampleStyleSheet()
    title = ParagraphStyle("t", parent=styles["Title"], fontName="Times-Italic", fontSize=30, textColor=NAVY, spaceAfter=6, leading=32)
    sub = ParagraphStyle("s", parent=styles["Normal"], fontName="Helvetica", fontSize=9, textColor=GREY, spaceAfter=18)
    h2 = ParagraphStyle("h", parent=styles["Heading2"], fontName="Times-Italic", fontSize=16, textColor=NAVY, spaceBefore=8, spaceAfter=6)
    p = ParagraphStyle("p", parent=styles["Normal"], fontName="Helvetica", fontSize=10, textColor=INK, leading=14, spaceAfter=6)
    small = ParagraphStyle("sm", parent=styles["Normal"], fontName="Helvetica", fontSize=8, textColor=GREY, leading=11)

    now_iso = datetime.now(timezone.utc).isoformat()
    paid = booking.get("payment_status") == "paid"
    status_label = "PAID" if paid else "PENDING PAYMENT"
    is_invoice = bool(booking.get("invoice_number")) and not paid

    story = []
    logo = _load_logo()
    if logo:
        story.append(logo)
        story.append(Spacer(1, 6))
    story.append(Paragraph("ROX TAXI SERVICE AND TOURS", sub))
    story.append(Paragraph(f"{'Invoice' if is_invoice else 'Booking receipt'} for <font color='#D4A94A'><i>{booking.get('customer_name','')}</i></font>", title))
    _inv = f"INVOICE {booking['invoice_number']} · " if booking.get("invoice_number") else ""
    story.append(Paragraph(f"{_inv}REFERENCE {booking['id']} · {status_label} · ISSUED {now_iso[:10]}", sub))

    rows = [["Service", booking.get("item_name", "-")]]
    rows.append(["Date", str(booking.get("booking_date", ""))])
    if booking.get("pickup_location"):
        rows.append(["Pickup", booking["pickup_location"]])
    for _i, _stop in enumerate(booking.get("stops") or [], 1):
        rows.append([f"Stop {_i}", _stop])
    if booking.get("dropoff_location"):
        rows.append(["Dropoff", booking["dropoff_location"]])
    rows.append(["Passengers", str(booking.get("passengers", 1))])
    if booking.get("service_type") == "rental":
        rows.append(["Days", str(booking.get("days", 1))])
    rows.append(["Payment method", str(booking.get("payment_method", "-")).title()])
    _driver = booking.get("driver_name") or booking.get("assigned_driver") or ""
    if _driver:
        rows.append(["Driver", _driver])

    story.append(Paragraph("Details", h2))
    dtl = Table(rows, colWidths=[1.7 * inch, 4.3 * inch], hAlign="LEFT")
    dtl.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("TEXTCOLOR", (0, 0), (0, -1), GREY),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, SAND]),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(dtl)
    story.append(Spacer(1, 14))

    base = float(booking.get("price", 0)) * max(1, int(booking.get("days", 1)))
    lug = float(booking.get("luggage_fee", 0))
    pax = float(booking.get("passenger_fee", 0))
    deposit = float(booking.get("deposit_amount", 0) or 0)
    airport_dropoff = float(booking.get("rental_airport_dropoff_fee", 0) or 0)
    bridge_toll = float(booking.get("bridge_toll_fee", 0) or 0)
    additional_driver = float(booking.get("additional_driver_fee", 0) or 0)
    baby_seat = float(booking.get("baby_seat_fee", 0) or 0)
    tip = float(booking.get("tip_amount", 0) or 0)
    vat_amount = float(booking.get("vat_amount", 0) or 0)
    processing_fee = float(booking.get("processing_fee", 0) or 0)
    subtotal = float(booking.get("subtotal_before_tax", 0) or (base + lug + pax + bridge_toll + additional_driver + baby_seat + airport_dropoff))
    total = float(booking.get("total", 0))
    amt_rows = [["Base fare" if booking.get("service_type") != "rental" else f"Rental × {booking.get('days',1)} day(s)", f"${base:,.2f}"]]
    if booking.get("trip_legs"):
        amt_rows = [[f"Leg {_i}: {_lg.get('from')} → {_lg.get('to')}", f"${float(_lg.get('fare') or 0):,.2f}"]
                    for _i, _lg in enumerate(booking["trip_legs"], 1)]
    if lug:
        amt_rows.append([f"Extra luggage ({booking.get('extra_luggage',0)} × $3)", f"${lug:,.2f}"])
    if pax:
        amt_rows.append(["Group fee (3+ passengers)", f"${pax:,.2f}"])
    if bridge_toll:
        amt_rows.append(["Paradise Island bridge toll", f"${bridge_toll:,.2f}"])
    if additional_driver:
        amt_rows.append(["Additional driver(s)", f"${additional_driver:,.2f}"])
    if baby_seat:
        amt_rows.append(["Baby seat(s)", f"${baby_seat:,.2f}"])
    if airport_dropoff:
        amt_rows.append(["Airport drop-off surcharge", f"${airport_dropoff:,.2f}"])
    # Subtotal + VAT + processing — matches the live booking API.
    amt_rows.append(["Subtotal", f"${subtotal:,.2f}"])
    for _dk, _dl in (("promotion_discount", "Promotion"), ("online_discount", "Online booking discount")):
        if float(booking.get(_dk) or 0):
            amt_rows.append([_dl, f"-${float(booking[_dk]):,.2f}"])
    if vat_amount:
        amt_rows.append([f"Bahamas VAT ({float(booking.get('vat_pct') or 0.10) * 100:g}%)", f"${vat_amount:,.2f}"])
    if processing_fee:
        amt_rows.append([f"Processing fee ({float(booking.get('processing_fee_pct') or 0.05) * 100:g}%)", f"${processing_fee:,.2f}"])
    if deposit:
        amt_rows.append(["Refundable rental deposit (hold)", f"${deposit:,.2f}"])
    if tip:
        amt_rows.append(["Driver tip (gratuity)", f"${tip:,.2f}"])
    amt_rows.append(["Total", f"${total:,.2f}"])

    tot = Table(amt_rows, colWidths=[4.5 * inch, 1.5 * inch], hAlign="LEFT")
    tot.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("FONTNAME", (0, -1), (-1, -1), "Times-Bold"),
        ("FONTSIZE", (0, -1), (-1, -1), 14),
        ("TEXTCOLOR", (0, -1), (-1, -1), CORAL if paid else NAVY),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("FONTNAME", (1, 0), (1, -2), "Courier"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.5, NAVY),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(tot)

    if paid:
        story.append(Spacer(1, 12))
        story.append(Paragraph("<font color='#D4A94A'><b>PAID IN FULL</b></font> — thank you for choosing Rox.", p))
    else:
        story.append(Spacer(1, 12))
        story.append(Paragraph("<b>Payment pending.</b> Complete payment via the link in your confirmation email or contact us on WhatsApp.", p))

    story.append(Spacer(1, 18))
    story.append(Paragraph("Cancellation policy", h2))
    story.append(Paragraph(
        "Taxi, tour, and excursion bookings: cancellations made at least 48 hours before service are refunded minus a <b>20% cancellation fee</b>. Cancellations within 48 hours are non-refundable. "
        "Car rentals: base fare refunded when 48+ hours notice is given; the refundable security deposit is always released back once the vehicle is returned undamaged.",
        p,
    ))

    # ── Footer: Code128 barcode of the booking ID + QR for boarding pass ──
    # Scan the Code128 at the podium / dispatch desk — it decodes the booking
    # ID so staff can pull it up without typing. QR takes guests straight to
    # the live boarding pass. Both are regenerated per-PDF so a reprint keeps
    # working.
    #
    # Cable Beach bookings swap the QR target to the beach-attendant pass
    # (/attendant/pass/{id}) so the SAME printed receipt doubles as the
    # beach pass — attendants scan it on the sand with their phone camera.
    try:
        import qrcode as _qrcode
        from io import BytesIO as _BIO
        from reportlab.graphics.barcode import code128 as _code128
        from qr_utils import qr_png_bytes as _qr_png
        from routes.payment_digest import _site_url as _site

        _is_cable_beach = booking.get("item_id") == "cable-beach-day"
        if _is_cable_beach:
            import os as _os, hmac as _hmac, hashlib as _hashlib
            _tok = _hmac.new(
                _os.environ.get("JWT_SECRET", "rox-fallback-secret").encode(),
                f"cable-beach-attendant:{booking['id']}".encode(),
                _hashlib.sha256,
            ).hexdigest()[:24]
            _qr_url = f"{_site()}/attendant/scan?b={booking['id']}&t={_tok}"
            _qr_caption = (
                "<b>Scan QR</b> — beach attendants see your full order (chairs, "
                "lunch, drinks, water sports) and check your party in on arrival.<br/>"
                "<b>Scan barcode</b> at pickup — the driver verifies your booking "
                "in one tap.<br/>"
                "<font color='#64748B'>Keep this receipt. Rox Taxi Service &amp; "
                "Tours · TIN on file.</font>"
            )
        else:
            _qr_url = f"{_site()}/booking/{booking['id']}/pass"
            _qr_caption = (
                "<b>Scan QR</b> for your live boarding pass + driver tracker.<br/>"
                "<b>Scan barcode</b> at pickup — the driver verifies your booking "
                "in one tap.<br/>"
                "<font color='#64748B'>Keep this receipt. Rox Taxi Service &amp; "
                "Tours · TIN on file.</font>"
            )

        qrbuf = _BIO(_qr_png(_qr_url, box_size=8))
        qr_img = Image(qrbuf, width=1.25 * inch, height=1.25 * inch)

        # Code128 is already a reportlab Flowable — drop it straight into
        # the Table cell. humanReadable=True prints the booking id below
        # the bars so staff can type it if the scanner fails.
        bc = _code128.Code128(
            str(booking.get("id", "")),
            barHeight=0.55 * inch,
            humanReadable=True,
            barWidth=0.013 * inch,
        )

        story.append(Spacer(1, 20))
        # Big-type contact row — number must be VERY easy to find on a
        # printed invoice. Red-ish accent so it pops off a greyscale print.
        contact = ParagraphStyle("contact", parent=styles["Normal"],
                                 fontName="Helvetica-Bold", fontSize=13,
                                 textColor=NAVY, leading=16, spaceAfter=2)
        contact_sub = ParagraphStyle("csub", parent=styles["Normal"],
                                     fontName="Helvetica", fontSize=9,
                                     textColor=GREY, leading=12)
        story.append(Paragraph(
            "Call / WhatsApp: <font color='#D4A94A'>+1 (242) 432-2587</font>",
            contact,
        ))
        story.append(Paragraph(
            "hello@roxtaxi.com · roxtaxi.com · Nassau, New Providence, The Bahamas",
            contact_sub,
        ))
        story.append(Spacer(1, 10))

        footer_tbl = Table(
            [[qr_img,
              Paragraph(_qr_caption, small),
              bc]],
            colWidths=[1.4 * inch, 3.3 * inch, 1.8 * inch],
        )
        footer_tbl.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (2, 0), (2, 0), "RIGHT"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ]))
        story.append(footer_tbl)
    except Exception:  # noqa: BLE001
        story.append(Spacer(1, 24))
        story.append(Paragraph(
            "<b>Call / WhatsApp: +1 (242) 432-2587</b> · hello@roxtaxi.com<br/>"
            "Rox Taxi Service &amp; Tours · Nassau, New Providence · The Bahamas · Keep this receipt for your records.",
            small,
        ))

    doc_pdf.build(story)
    return buf.getvalue()



def build_gift_voucher_pdf(gc: dict) -> bytes:
    """Render a branded Toes-in-the-Turquoise gift voucher PDF.

    `gc` must include: code, amount, buyer_name, recipient_name,
    recipient_email, message (optional), created_at.
    """
    buf = BytesIO()
    doc_pdf = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.6 * inch, rightMargin=0.6 * inch, topMargin=0.6 * inch, bottomMargin=0.6 * inch)
    styles = getSampleStyleSheet()
    title = ParagraphStyle("vt", parent=styles["Title"], fontName="Times-Italic", fontSize=40, textColor=NAVY, leading=42, spaceAfter=6)
    sub = ParagraphStyle("vs", parent=styles["Normal"], fontName="Helvetica", fontSize=10, textColor=GREY, spaceAfter=4)
    kicker = ParagraphStyle("vk", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=9, textColor=GOLD, spaceAfter=4)
    amt = ParagraphStyle("va", parent=styles["Normal"], fontName="Times-Italic", fontSize=56, textColor=CORAL, leading=58, alignment=1, spaceBefore=16, spaceAfter=4)
    code_p = ParagraphStyle("vc", parent=styles["Normal"], fontName="Courier-Bold", fontSize=18, textColor=NAVY, alignment=1, spaceAfter=18)
    body = ParagraphStyle("vb", parent=styles["Normal"], fontName="Helvetica", fontSize=11, textColor=INK, leading=16, spaceAfter=10)
    small = ParagraphStyle("vsm", parent=styles["Normal"], fontName="Helvetica", fontSize=8, textColor=GREY, leading=11)

    story = []
    logo = _load_logo()
    if logo:
        story.append(logo)
        story.append(Spacer(1, 6))
    from routes.gift_redeem import gift_theme as _gift_theme
    _th = _gift_theme(gc)
    story.append(Paragraph(_th["kicker"].upper(), kicker))
    story.append(Paragraph(_th["pdf_title"], title))
    story.append(Paragraph(f"For {gc.get('recipient_name') or 'you'} · from {gc.get('buyer_name','a friend')}", sub))
    story.append(Spacer(1, 10))

    # Amount panel
    story.append(Paragraph(f"${float(gc.get('amount') or 0):.0f}", amt))
    story.append(Paragraph(f"Code · {gc.get('code','')}", code_p))

    if gc.get("message"):
        story.append(Paragraph("A note for you", kicker))
        story.append(Paragraph(gc["message"].replace("\n", "<br/>"), body))
        story.append(Spacer(1, 6))

    story.append(Paragraph("How to use it", kicker))
    story.append(Paragraph(
        "1. Pick your Cable Beach day at <b>roxtaxi.com/tours/cable-beach-day</b>, or any Rox taxi, tour or rental.<br/>"
        "2. On checkout, paste the code above into the gift-card field.<br/>"
        "3. Your balance covers your total up to the voucher amount; any remainder is paid with Stripe or PayPal.",
        body,
    ))
    story.append(Spacer(1, 10))
    story.append(Paragraph("Fine print", kicker))
    story.append(Paragraph(
        ("Valid until " + datetime.fromisoformat(str(gc["expires_at"]).replace("Z", "+00:00")).strftime("%b %d, %Y") if gc.get("expires_at") else "Never expires") + ". Non-refundable and not redeemable for cash. Transferable only via Rox dispatch — contact hello@roxtaxi.com if you want to re-assign it. Balance carries across multiple bookings until exhausted.",
        small,
    ))
    story.append(Spacer(1, 20))
    story.append(Paragraph(
        "Rox Taxi Service &amp; Tours · Nassau, New Providence · The Bahamas · hello@roxtaxi.com",
        small,
    ))
    doc_pdf.build(story)
    return buf.getvalue()



def _route_map_drawing(q: dict):
    """Map-style A → B → C route list for multi-stop quotes (None for simple trips)."""
    from reportlab.graphics.shapes import Drawing, Circle, Line, String  # noqa: PLC0415
    pts = [p for p in [q.get("pickup_location"), *(q.get("stops") or []), q.get("dropoff_location")] if p]
    if len(pts) < 3:
        return None
    legs = q.get("trip_legs") or []
    step = 34
    height = step * (len(pts) - 1) + 24
    d = Drawing(7.1 * inch, height)
    for i, p in enumerate(pts):
        y = height - 12 - i * step
        if i < len(pts) - 1:
            d.add(Line(12, y - 9, 12, y - step + 9, strokeColor=GOLD, strokeWidth=1.5, strokeDashArray=[3, 2]))
            if i < len(legs):
                d.add(String(360, y - step / 2 - 3, f"Leg {i + 1} · ${float(legs[i].get('fare') or 0):,.2f}",
                             fontName="Helvetica-Bold", fontSize=8, fillColor=GREY))
        fill = NAVY if i == 0 else (CORAL if i == len(pts) - 1 else colors.white)
        d.add(Circle(12, y, 9, fillColor=fill, strokeColor=GOLD if 0 < i < len(pts) - 1 else fill, strokeWidth=1.5))
        d.add(String(12, y - 3, chr(65 + i) if i < 26 else str(i + 1), fontName="Helvetica-Bold", fontSize=8,
                     fillColor=colors.white if fill != colors.white else NAVY, textAnchor="middle"))
        role = "Pickup" if i == 0 else ("Drop-off" if i == len(pts) - 1 else f"Stop {i}")
        d.add(String(30, y + 1, str(p)[:60], fontName="Helvetica-Bold", fontSize=10, fillColor=NAVY))
        d.add(String(30, y - 9, role, fontName="Helvetica", fontSize=7, fillColor=GREY))
    return d


def _legacy_quote_pdf(q: dict) -> bytes:
    """Previous quote layout (superseded by pdf_docs.build_quote_pdf)."""
    buf = BytesIO()
    doc_pdf = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.7 * inch, rightMargin=0.7 * inch, topMargin=0.6 * inch, bottomMargin=0.6 * inch)
    styles = getSampleStyleSheet()
    h = ParagraphStyle("qh", parent=styles["Title"], fontName="Times-Bold", fontSize=26, leading=30, textColor=NAVY, alignment=0, spaceAfter=2)
    k = ParagraphStyle("qk", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=8, textColor=GOLD, spaceAfter=2)
    n = ParagraphStyle("qn", parent=styles["Normal"], fontName="Helvetica", fontSize=10, textColor=INK, leading=14)
    s = ParagraphStyle("qs", parent=styles["Normal"], fontName="Helvetica", fontSize=8, textColor=GREY, leading=11)
    story = []
    logo = _load_logo()
    head_left = [Paragraph("PRICE QUOTE", k), Paragraph(f"Quote {q['id']}", h),
                 Paragraph(f"Issued {str(q.get('created_at', ''))[:10]} · Valid until <b>{q.get('expires_label', '')}</b>", s)]
    head = Table([[head_left, logo or ""]], colWidths=[4.9 * inch, 2.2 * inch])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")]))
    story += [head, Spacer(1, 14)]
    info = [["Prepared for", q.get("customer_name") or ""], ["Email / phone", f"{q.get('customer_email') or ''}  {q.get('customer_phone') or ''}"],
            ["Service", q.get("item_name") or ""], ["Date & time", str(q.get("booking_date") or "").replace("T", " ")]]
    if q.get("pickup_location"):
        info.append(["Pickup", q["pickup_location"]])
    for _i, _stop in enumerate(q.get("stops") or [], 1):
        info.append([f"Stop {_i}", _stop])
    if q.get("dropoff_location"):
        info.append(["Drop-off", q["dropoff_location"]])
    if q.get("service_type") == "rental" and q.get("days"):
        info.append(["Rental days", str(q["days"])])
    elif q.get("passengers"):
        info.append(["Guests", str(q["passengers"])])
    t = Table(info, colWidths=[1.6 * inch, 5.5 * inch])
    t.setStyle(TableStyle([("FONT", (0, 0), (0, -1), "Helvetica-Bold", 9), ("FONT", (1, 0), (1, -1), "Helvetica", 10),
                           ("TEXTCOLOR", (0, 0), (0, -1), GREY), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#E2E8F0"))]))
    story += [t, Spacer(1, 16)]
    route_map = _route_map_drawing(q)
    if route_map is not None:
        story += [Paragraph("YOUR ROUTE", k), Spacer(1, 4), route_map, Spacer(1, 14)]
    rows = [["Description", "Amount"]] + [[ln["label"], f"{'-' if ln['amount'] < 0 else ''}${abs(ln['amount']):,.2f}"] for ln in q.get("lines", [])]
    rows.append(["Quote total (USD)", f"${float(q.get('total') or 0):,.2f}"])
    pt = Table(rows, colWidths=[5.3 * inch, 1.8 * inch])
    pt.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                            ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9), ("FONT", (0, 1), (-1, -2), "Helvetica", 10),
                            ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("BACKGROUND", (0, -1), (-1, -1), SAND),
                            ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 12), ("TEXTCOLOR", (1, -1), (1, -1), CORAL),
                            ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                            ("LINEBELOW", (0, 1), (-1, -2), 0.25, colors.HexColor("#E2E8F0"))]))
    story += [pt, Spacer(1, 18)]
    story.append(Paragraph(f"<b>This is a quote, not a booking.</b> Nothing has been reserved or charged. Prices are held for 48 hours, "
                           f"until {q.get('expires_label', '')}. To book at this price, open your quote online and press <b>Book this quote</b>, "
                           f"or reply to the quote email. Discounts and gift cards on your account are applied at checkout.", n))
    story += [Spacer(1, 22), Paragraph("Rox Taxi Service &amp; Tours · Nassau &amp; Paradise Island, The Bahamas · Call / WhatsApp +1 (242) 432-2587", s)]
    doc_pdf.build(story)
    return buf.getvalue()



from pdf_docs import build_quote_pdf, build_receipt_pdf  # noqa: E402,F401  modern layouts
