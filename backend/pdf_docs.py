"""Modern branded quote + invoice/receipt PDFs (shared header band, cards, line items, total panel)."""
import os
from io import BytesIO
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from pdf_utils import CORAL, GOLD, GREY, INK, NAVY, SAND, _route_map_drawing

LINE = colors.HexColor("#E2E8F0")
_ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
MUTED = colors.HexColor("#94A3B8")
GREEN = colors.HexColor("#059669")
W, H = letter
M = 0.7 * inch
BAND = 1.45 * inch
CONTACT = "Rox Taxi Service & Tours  ·  Nassau & Paradise Island, The Bahamas  ·  +1 (242) 432-2587  ·  hello@roxtaxi.com  ·  roxtaxi.com"
COMPANY = "ROX TAXI SERVICE & TOURS"
COMPANY_LINES = ["Nassau, New Providence, The Bahamas", "Tel / WhatsApp  +1 (242) 432-2587", "hello@roxtaxi.com  ·  roxtaxi.com"]

_S = {
    "lbl": ParagraphStyle("lbl", fontName="Helvetica-Bold", fontSize=7, leading=9, textColor=GOLD),
    "big": ParagraphStyle("big", fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=NAVY),
    "txt": ParagraphStyle("txt", fontName="Helvetica", fontSize=9, leading=13, textColor=INK),
    "mut": ParagraphStyle("mut", fontName="Helvetica", fontSize=8, leading=11, textColor=GREY),
    "th": ParagraphStyle("th", fontName="Helvetica-Bold", fontSize=7, leading=9, textColor=GREY),
    "item": ParagraphStyle("item", fontName="Helvetica", fontSize=9.5, leading=13, textColor=INK),
    "note": ParagraphStyle("note", fontName="Helvetica", fontSize=8.5, leading=12.5, textColor=INK),
}


def _white_logo():
    cache = "/tmp/rox_logo_white.png"
    try:
        if not os.path.exists(cache):
            from PIL import Image as PILImage  # noqa: PLC0415
            for p in (os.path.join(_ASSETS, "logo-white.webp"), "/app/frontend/public/logo-white.webp"):
                if os.path.exists(p):
                    PILImage.open(p).convert("RGBA").save(cache, "PNG")
                    break
        return cache if os.path.exists(cache) else None
    except Exception:  # noqa: BLE001
        return None


def holiday_on(now=None) -> bool:
    """Festive quotes/invoices from Dec 1 through Jan 15."""
    d = now or datetime.now(timezone.utc)
    return (d.month == 12) or (d.month == 1 and d.day <= 15)


def _holiday_band(c):
    """Happy Holidays lettering, snowflakes, holly and a string of lights on the header band."""
    import math  # noqa: PLC0415
    c.setFillColor(colors.HexColor("#FFFFFF"))
    for i, (x, y, r) in enumerate([(4.35, .35, 2.2), (4.6, .95, 1.6), (4.95, .22, 1.4), (5.1, .85, 1.8), (4.2, .75, 1.3)]):
        px, py = x * inch, H - BAND + y * inch
        c.setStrokeColor(colors.Color(1, 1, 1, alpha=.55))
        c.setLineWidth(.5)
        for k in range(3):
            a = math.pi / 3 * k
            c.line(px - r * math.cos(a) * 1.6, py - r * math.sin(a) * 1.6, px + r * math.cos(a) * 1.6, py + r * math.sin(a) * 1.6)
    hx, hy = 4.7 * inch, H - 0.6 * inch
    c.setFillColor(colors.HexColor("#1F7A4D"))
    c.ellipse(hx - 11, hy - 3, hx - 1, hy + 3, fill=1, stroke=0)
    c.ellipse(hx + 1, hy - 3, hx + 11, hy + 3, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#C8102E"))
    for bx, by in ((0, 3), (-3, 0), (3, 0)):
        c.circle(hx + bx, hy + by, 2, fill=1, stroke=0)
    y0 = H - BAND - 1.5
    c.setStrokeColor(colors.HexColor("#2D3748"))
    c.setLineWidth(.6)
    p = c.beginPath()
    p.moveTo(0, y0)
    n = 30
    for i in range(n + 1):
        p.lineTo(W * i / n, y0 - 4 * abs(math.sin(math.pi * i / 3)))
    c.drawPath(p, stroke=1, fill=0)
    bulbs = ["#C8102E", "#D4A94A", "#1F7A4D", "#2B6CB0"]
    for i in range(1, n):
        if i % 3 == 0:
            continue
        c.setFillColor(colors.HexColor(bulbs[i % 4]))
        x = W * i / n
        c.ellipse(x - 2.2, y0 - 4 * abs(math.sin(math.pi * i / 3)) - 7, x + 2.2, y0 - 4 * abs(math.sin(math.pi * i / 3)) - 1, fill=1, stroke=0)


def holiday_email_banner() -> str:
    if not holiday_on():
        return ""
    return ("<div style='background:#0B192C;border-radius:14px;padding:16px 20px;margin:0 0 18px;text-align:center'>"
            "<div style='font-size:13px;letter-spacing:6px'><span style='color:#C8102E'>&#9679;</span> <span style='color:#D4A94A'>&#9679;</span> "
            "<span style='color:#1F7A4D'>&#9679;</span> <span style='color:#2B6CB0'>&#9679;</span> <span style='color:#C8102E'>&#9679;</span> "
            "<span style='color:#D4A94A'>&#9679;</span> <span style='color:#1F7A4D'>&#9679;</span></div>"
            "<div style='font-family:Georgia,serif;font-style:italic;font-size:24px;color:#D4A94A;margin-top:6px'>&#10052; Happy Holidays &#10052;</div>"
            "<div style='font-family:Arial,sans-serif;font-size:10px;letter-spacing:3px;color:#CBD5E1;text-transform:uppercase;margin-top:4px'>"
            "Season's greetings from all of us at Rox Taxi Service &amp; Tours</div></div>")


def email_letterhead() -> str:
    from routes.payment_digest import _site_url  # noqa: PLC0415
    return (f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0' style='background:#0B3B5C;border-radius:14px;margin:0 0 18px'>"
            f"<tr><td style='padding:14px 18px;width:132px'><img src='{_site_url()}/logo-email.png' alt='Rox Taxi Service &amp; Tours' width='124' "
            f"style='display:block;width:124px;height:auto;border:0'></td>"
            f"<td style='padding:16px 20px 16px 0;font-family:Arial,sans-serif;color:#E2E8F0;font-size:11px;line-height:1.6'>"
            f"<div style='font-weight:bold;letter-spacing:2px;font-size:13px;color:#fff'>ROX TAXI SERVICE &amp; TOURS</div>"
            f"<div style='color:#D4A94A;font-style:italic'>Airport transfers · Island tours · Rentals</div>"
            f"<div>Nassau, New Providence, The Bahamas</div>"
            f"<div>Tel / WhatsApp +1 (242) 432-2587 · hello@roxtaxi.com</div></td></tr></table>")



def _holiday_note():
    if not holiday_on():
        return []
    return [_note_box("Happy Holidays  ·  Season's greetings", "Warmest wishes for a joyful holiday season and a happy New Year from all of us at "
                      "<b>Rox Taxi Service &amp; Tours</b>!", colors.HexColor("#C8102E"), pad=5), Spacer(1, 10)]


def _watermark_logo():
    cache = "/tmp/rox_logo_watermark.png"
    try:
        if not os.path.exists(cache):
            from PIL import Image as PILImage  # noqa: PLC0415
            for p in (os.path.join(_ASSETS, "logo-gold.webp"), os.path.join(_ASSETS, "logo-mark.png")):
                if os.path.exists(p):
                    im = PILImage.open(p).convert("RGBA")
                    im.putalpha(im.getchannel("A").point(lambda a: int(a * 0.08)))
                    im.save(cache, "PNG")
                    break
        return cache if os.path.exists(cache) else None
    except Exception:  # noqa: BLE001
        return None


def _page(kind: str, number: str, sub: str, watermark: bool = False):
    """Navy header band with logo + document number; footer rule with contact + page number."""
    logo = _white_logo()
    festive = holiday_on()
    wm = _watermark_logo() if watermark else None

    def draw(c, doc):
        c.saveState()
        if wm:
            s = 4.6 * inch
            c.drawImage(wm, (W - s) / 2, (H - BAND) / 2 - s / 2 + 0.3 * inch, width=s, height=s, mask="auto", preserveAspectRatio=True)
            c.setFillColor(colors.Color(0.02, 0.47, 0.34, alpha=0.07))
            c.setFont("Helvetica-Bold", 34)
            c.drawCentredString(W / 2, (H - BAND) / 2 - s / 2 + 0.05 * inch, "P A I D   I N   F U L L")
        c.setFillColor(INK)
        c.rect(0, H - BAND, W, BAND, fill=1, stroke=0)
        c.setFillColor(GOLD)
        c.rect(0, H - BAND - 3, W, 3, fill=1, stroke=0)
        if festive:
            _holiday_band(c)
        if logo:
            c.drawImage(logo, M - 8, H - BAND + 0.08 * inch, width=1.3 * inch, height=1.3 * inch, mask="auto", preserveAspectRatio=True)
        tx = M + 1.38 * inch
        c.setStrokeColor(colors.Color(0.83, 0.66, 0.29, alpha=0.6))
        c.setLineWidth(0.6)
        c.line(tx - 0.1 * inch, H - BAND + 0.3 * inch, tx - 0.1 * inch, H - 0.3 * inch)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 10.5)
        c.drawString(tx, H - 0.47 * inch, COMPANY)
        c.setFillColor(GOLD)
        c.setFont("Helvetica-Oblique", 6.5)
        c.drawString(tx, H - 0.6 * inch, "Airport transfers  ·  Island tours  ·  Rentals")
        c.setFillColor(colors.HexColor("#CBD5E1"))
        c.setFont("Helvetica", 7.3)
        for i, ln in enumerate(COMPANY_LINES):
            c.drawString(tx, H - 0.77 * inch - i * 10, ln)
        c.setFillColor(GOLD)
        c.setFont("Helvetica-Bold", 8)
        c.drawRightString(W - M, H - 0.45 * inch, "  ".join(kind.upper()))
        c.setFillColor(colors.white)
        c.setFont("Times-Bold", 24)
        c.drawRightString(W - M, H - 0.82 * inch, number)
        c.setFillColor(colors.HexColor("#CBD5E1"))
        c.setFont("Helvetica", 8)
        c.drawRightString(W - M, H - 1.05 * inch, sub)
        c.setStrokeColor(LINE)
        c.setLineWidth(0.6)
        c.line(M, 0.62 * inch, W - M, 0.62 * inch)
        c.setFillColor(GREY)
        c.setFont("Helvetica", 7)
        c.drawString(M, 0.45 * inch, CONTACT)
        c.drawRightString(W - M, 0.45 * inch, f"Page {doc.page}")
        c.restoreState()
    return draw


def _doc(buf):
    return SimpleDocTemplate(buf, pagesize=letter, leftMargin=M, rightMargin=M, topMargin=BAND + 0.28 * inch, bottomMargin=0.8 * inch)


def _p(text, style="txt"):
    return Paragraph(escape(str(text or "")), _S[style])


def _card(label: str, lines: list):
    """Small labelled card: gold caps label, first line bold, rest muted."""
    body = [Paragraph(label, _S["lbl"]), Spacer(1, 3)]
    for i, ln in enumerate([x for x in lines if x]):
        body.append(_p(ln, "big" if i == 0 else "txt"))
    return body


def _cards(left, right):
    t = Table([[left, right]], colWidths=[(W - 2 * M) / 2 - 6, (W - 2 * M) / 2 - 6], hAlign="LEFT")
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, -1), SAND),
        ("BOX", (0, 0), (0, 0), 0.6, colors.HexColor("#F1E3C2")), ("BOX", (1, 0), (1, 0), 0.6, colors.HexColor("#F1E3C2")),
        ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("ROUNDEDCORNERS", [6, 6, 6, 6]),
    ]))
    t.setStyle(TableStyle([("LINEAFTER", (0, 0), (0, 0), 6, colors.white)]))
    return t


def _route(rows):
    """Itinerary rows: (role, place) — rendered as a clean two-column list."""
    data = [[Paragraph(r.upper(), _S["th"]), _p(v, "item")] for r, v in rows if v]
    if not data:
        return []
    t = Table(data, colWidths=[1.35 * inch, W - 2 * M - 1.35 * inch], hAlign="LEFT")
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
                           ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                           ("LEFTPADDING", (0, 0), (-1, -1), 2)]))
    return [Paragraph("ITINERARY", _S["lbl"]), Spacer(1, 4), t, Spacer(1, 12)]


def _money(v: float) -> str:
    return f"{'−' if v < 0 else ''}${abs(v):,.2f}"


def _items(lines: list, total_label: str, total: float, accent, extra_rows=()):
    """Numbered line-item table (qty · unit · amount, zebra rows) + right-aligned total panel."""
    r = lambda s: ParagraphStyle("r" + s.name, parent=s, alignment=2)  # noqa: E731
    data = [[Paragraph("#", _S["th"]), Paragraph("DESCRIPTION", _S["th"]), Paragraph("QTY", r(_S["th"])),
             Paragraph("UNIT", r(_S["th"])), Paragraph("AMOUNT", r(_S["th"]))]]
    n_item = 0
    for ln in lines:
        label, amt = ln[0], ln[1]
        qty, unit = (ln[2], ln[3]) if len(ln) > 3 else (None, None)
        style = ParagraphStyle("neg", parent=_S["item"], textColor=GREEN) if amt < 0 else _S["item"]
        mono = ParagraphStyle("amt", parent=style, fontName="Courier", alignment=2)
        n_item += 1
        data.append([Paragraph(str(n_item), _S["mut"]), Paragraph(escape(str(label)), style),
                     Paragraph(str(qty) if qty else "1" if amt >= 0 else "", r(_S["mut"])),
                     Paragraph(_money(unit) if unit else (_money(amt) if amt >= 0 else ""), ParagraphStyle("u", parent=mono, textColor=GREY)),
                     Paragraph(_money(amt), mono)])
    t = Table(data, colWidths=[0.3 * inch, W - 2 * M - 3.3 * inch, 0.55 * inch, 1.1 * inch, 1.35 * inch], hAlign="LEFT", repeatRows=1)
    st = [("BACKGROUND", (0, 0), (-1, 0), SAND), ("LINEBELOW", (0, 0), (-1, 0), 1, NAVY), ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE),
          ("TOPPADDING", (0, 0), (-1, -1), 5.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
          ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
    st += [("BACKGROUND", (0, i), (-1, i), colors.HexColor("#FCFBF8")) for i in range(2, len(data), 2)]
    t.setStyle(TableStyle(st))
    tot_rows = [[_p(k, "mut"), Paragraph(v, ParagraphStyle("tv", parent=_S["txt"], fontName="Helvetica-Bold", alignment=2))] for k, v in extra_rows]
    tot_rows.append([Paragraph(total_label.upper(), ParagraphStyle("tl", parent=_S["lbl"], textColor=colors.white, fontSize=8)),
                     Paragraph(f"${total:,.2f}", ParagraphStyle("tt", fontName="Times-Bold", fontSize=20, leading=24, textColor=colors.white, alignment=2))])
    tp = Table(tot_rows, colWidths=[1.75 * inch, 1.6 * inch], hAlign="RIGHT")
    n = len(tot_rows) - 1
    tp.setStyle(TableStyle([
        ("BACKGROUND", (0, n), (-1, n), accent), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, n), (-1, n), 10), ("BOTTOMPADDING", (0, n), (-1, n), 10),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10), ("ROUNDEDCORNERS", [6, 6, 6, 6]),
    ]))
    return [t, Spacer(1, 10), tp]


def _meta(rows):
    """FROM (company) block on the left, document facts on the right."""
    frm = [Paragraph("FROM", _S["lbl"]), Spacer(1, 3), _p("Rox Taxi Service & Tours", "big"),
           _p("Nassau & Paradise Island, New Providence, The Bahamas", "mut"),
           _p("+1 (242) 432-2587  ·  hello@roxtaxi.com  ·  roxtaxi.com", "mut")]
    kv = Table([[Paragraph(k.upper(), _S["th"]), Paragraph(escape(str(v)), ParagraphStyle("mv", parent=_S["txt"], fontName="Helvetica-Bold", alignment=2))]
                for k, v in rows if v], colWidths=[1.15 * inch, 1.95 * inch])
    kv.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("TOPPADDING", (0, 0), (-1, -1), 2.2),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    t = Table([[frm, kv]], colWidths=[W - 2 * M - 3.2 * inch, 3.2 * inch], hAlign="LEFT")
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    return [t, Spacer(1, 10)]


def _signoff(text: str):
    t = Table([[Paragraph(text, _S["mut"]), [Spacer(1, 16), Paragraph("<font name='Times-Italic' size='13' color='#0B3B5C'>Rox Taxi Service &amp; Tours</font>", _S["txt"]),
                                             Paragraph("AUTHORISED  ·  NASSAU, BAHAMAS", _S["th"])]]],
              colWidths=[W - 2 * M - 2.4 * inch, 2.4 * inch])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LINEABOVE", (1, 0), (1, 0), 0.6, NAVY),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (1, 0), (1, 0), 4)]))
    return [Spacer(1, 4), t]


def _pill(text: str, bg):
    from reportlab.pdfbase.pdfmetrics import stringWidth  # noqa: PLC0415
    t = Table([[Paragraph(text, ParagraphStyle("pill", fontName="Helvetica-Bold", fontSize=7.5, leading=9, textColor=colors.white))]],
              colWidths=[stringWidth(text, "Helvetica-Bold", 7.5) + 20], hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("ROUNDEDCORNERS", [8, 8, 8, 8]),
                           ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return t


def _note_box(title: str, html: str, border=GOLD, pad=9):
    t = Table([[[Paragraph(title.upper(), _S["lbl"]), Spacer(1, 3), Paragraph(html, _S["note"])]]], colWidths=[W - 2 * M], hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SAND), ("LINEBEFORE", (0, 0), (0, 0), 3, border),
                           ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                           ("TOPPADDING", (0, 0), (-1, -1), pad), ("BOTTOMPADDING", (0, 0), (-1, -1), pad)]))
    return t


def _when(v) -> str:
    s = str(v or "").replace("T", " ")
    try:
        d = datetime.fromisoformat(s[:16])
        return d.strftime("%a %b %d, %Y · %I:%M %p").replace(" 0", " ")
    except ValueError:
        return s


def _return_rows(d: dict):
    if not d.get("round_trip"):
        return []
    when = " ".join(x for x in (str(d.get("return_date") or "")[:10], str(d.get("return_time") or "")) if x)
    return [("Return pickup", _when(when) if when else "Time to be confirmed"),
            ("Return route", f"{d.get('return_pickup_location') or d.get('dropoff_location') or '—'} → {d.get('return_dropoff_location') or d.get('pickup_location') or '—'}")]


def _hm(v) -> str:
    try:
        return datetime.strptime(str(v)[:5], "%H:%M").strftime("%I:%M %p").lstrip("0")
    except ValueError:
        return str(v or "")


def _itinerary(d: dict):
    bd = str(d.get("booking_date") or "")
    rows = [("Pickup time", _hm(bd[11:16]))] if len(bd) >= 16 else []
    rows += [("Pickup", d.get("pickup_location"))]
    rows += [(f"Stop {i}", s) for i, s in enumerate(d.get("stops") or [], 1)]
    rows.append(("Drop-off", d.get("dropoff_location")))
    if d.get("dropoff_time"):
        rows.append(("Drop-off time", _hm(d["dropoff_time"])))
    return rows + _return_rows(d)


def build_quote_pdf(q: dict) -> bytes:
    buf = BytesIO()
    story = []
    who = _card("PREPARED FOR", [q.get("customer_name"), q.get("customer_email"), q.get("customer_phone")])
    pax = f"{q['days']} rental day(s)" if q.get("service_type") == "rental" and q.get("days") else (f"{q['passengers']} guest(s)" if q.get("passengers") else "")
    times = " → ".join(x for x in (f"Pickup {_hm(str(q.get('booking_date') or '')[11:16])}" if len(str(q.get("booking_date") or "")) >= 16 else "",
                                     f"Drop-off {_hm(q['dropoff_time'])}" if q.get("dropoff_time") else "") if x)
    trip = _card("YOUR TRIP", [q.get("item_name"), _when(q.get("booking_date")).split(" · ")[0], times, pax])
    story += [_pill("PRICE QUOTE  ·  NOT YET BOOKED", GOLD), Spacer(1, 10), *_holiday_note(),
              *_meta([("Quote no.", q.get("id")), ("Issued", str(q.get("created_at", ""))[:10]), ("Valid until", q.get("expires_label")),
                      ("Service", str(q.get("service_type") or "").title()), ("Currency", "USD")]),
              _cards(who, trip), Spacer(1, 12)]
    if q.get("change_note"):
        story += [_note_box("What changed", escape(q["change_note"])), Spacer(1, 14)]
    rm = _route_map_drawing(q)
    if rm is not None:
        story += [Paragraph("YOUR ROUTE", _S["lbl"]), Spacer(1, 4), rm, Spacer(1, 12)]
    else:
        story += _route(_itinerary(q))
    lines = [(ln["label"], float(ln["amount"])) for ln in q.get("lines", [])]
    extra = []
    if q.get("deposit_due"):
        extra = [("Deposit to book", f"${float(q['deposit_due']):,.2f}"), ("Balance before trip", f"${float(q.get('balance_later') or 0):,.2f}")]
    story += _items(lines, "Quote total (USD)", float(q.get("total") or 0), NAVY, extra)
    story += [Spacer(1, 12), _note_box("How to book",
              f"<b>This is a quote, not a booking</b> — nothing has been reserved or charged. Prices are held until "
              f"<b>{escape(str(q.get('expires_label', '')))}</b>. Open your quote online and press <b>Book this quote</b>, "
              f"or reply to the quote email. Gift cards and account discounts are applied at checkout.", NAVY)]
    story += _signoff("Prices include all fees shown. Bahamas VAT applies to tours and rentals; taxi and city-tour rides carry a processing fee. "
                      "Bookings follow our policy at <b>roxtaxi.com/refund-policy</b>.")
    _doc(buf).build(story, onFirstPage=_page("Price quote", q["id"], f"Issued {str(q.get('created_at', ''))[:10]}  ·  Valid until {q.get('expires_label', '')}"),
                    onLaterPages=_page("Price quote", q["id"], ""))
    return buf.getvalue()


def _receipt_lines(b: dict) -> list:
    """Fare/service (with what it includes) + discounts + taxes/fees + deposit + gratuity — always sums to the total."""
    f = lambda k: float(b.get(k) or 0)  # noqa: E731
    disc = [("promotion_discount", "Promotion"), ("online_discount", "Online booking discount"), ("admin_discount", "Special discount")]
    sub = f("subtotal_before_tax") or round(f("total") - f("vat_amount") - f("processing_fee") - f("tip_amount") - f("deposit_amount") + sum(f(k) for k, _ in disc), 2)
    inc = []
    if b.get("service_type") == "rental":
        inc.append(f"{b.get('days', 1)} day(s)")
    if b.get("trip_legs"):
        inc.append(f"{len(b['trip_legs'])} legs")
    if b.get("round_trip"):
        inc.append("return trip")
    if f("round_trip_discount"):
        inc.append(f"round-trip saving ${f('round_trip_discount'):,.2f}")
    if int(b.get("extra_luggage") or 0):
        inc.append(f"{b['extra_luggage']} extra bag(s)")
    if f("passenger_fee"):
        inc.append("extra passengers")
    if f("car_seat_fee") or f("baby_seat_fee"):
        inc.append("baby seat(s)")
    if f("bridge_toll_fee"):
        inc.append("Paradise Island bridge toll")
    if f("additional_driver_fee"):
        inc.append("additional driver")
    if f("rental_airport_dropoff_fee"):
        inc.append("airport drop-off")
    out = [(f"{b.get('item_name') or 'Fare / service'}" + (f" — includes {', '.join(inc)}" if inc else ""), sub)]
    guests = b.get("tour_guests") or []
    if guests and b.get("resident_price"):
        n_r = sum(1 for g in guests if g.get("resident"))
        n_t = len(guests) - n_r
        rp, tp = float(b["resident_price"]), float(b.get("price") or 0)
        out = [x for x in ((f"{b.get('item_name')} — tourist rate", round(n_t * tp, 2), n_t, tp),
                           (f"{b.get('item_name')} — Bahamas resident rate", round(n_r * rp, 2), n_r, rp)) if x[2]]
        rest = round(sub - n_t * tp - n_r * rp, 2)
        if rest > 0.005:
            out.append((b.get("taxi_addon_label") or "Extras", rest))
    out += [(label, -f(k)) for k, label in disc if f(k)]
    if float(b.get("vat_amount") or 0):
        out.append((f"Bahamas VAT ({float(b.get('vat_pct') or 0.10) * 100:g}%)", float(b["vat_amount"])))
    if float(b.get("processing_fee") or 0):
        out.append((f"Processing fee ({float(b.get('processing_fee_pct') or 0.05) * 100:g}%)", float(b["processing_fee"])))
    if float(b.get("deposit_amount") or 0):
        out.append(("Refundable rental deposit (hold)", float(b["deposit_amount"])))
    if float(b.get("tip_amount") or 0):
        out.append(("Driver gratuity", float(b["tip_amount"])))
    return out


def _footer_codes(b: dict):
    """QR (boarding pass / beach pass) + Code128 of the booking id."""
    try:
        from reportlab.graphics.barcode import code128  # noqa: PLC0415
        from qr_utils import qr_png_bytes  # noqa: PLC0415
        from routes.payment_digest import _site_url  # noqa: PLC0415
        if b.get("item_id") == "cable-beach-day":
            import hashlib  # noqa: PLC0415
            import hmac  # noqa: PLC0415
            tok = hmac.new(os.environ.get("JWT_SECRET", "rox-fallback-secret").encode(), f"cable-beach-attendant:{b['id']}".encode(), hashlib.sha256).hexdigest()[:24]
            url, cap = f"{_site_url()}/attendant/scan?b={b['id']}&t={tok}", "<b>Scan the QR</b> — beach attendants see your full order and check your party in."
        else:
            url, cap = f"{_site_url()}/booking/{b['id']}/pass", "<b>Scan the QR</b> for your live boarding pass and driver tracker."
        qr = Image(BytesIO(qr_png_bytes(url, box_size=8)), width=0.95 * inch, height=0.95 * inch)
        bc = code128.Code128(str(b.get("id", "")), barHeight=0.5 * inch, humanReadable=True, barWidth=0.013 * inch)
        t = Table([[qr, Paragraph(cap + "<br/><b>Show the barcode</b> at pickup so your driver can verify the booking in one tap.", _S["mut"]), bc]],
                  colWidths=[1.25 * inch, W - 2 * M - 3.05 * inch, 1.8 * inch])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (2, 0), (2, 0), "RIGHT"),
                               ("LINEABOVE", (0, 0), (-1, 0), 0.4, LINE), ("TOPPADDING", (0, 0), (-1, -1), 10), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        return [Spacer(1, 8), t]
    except Exception:  # noqa: BLE001
        return []


def build_receipt_pdf(booking: dict) -> bytes:
    b = booking
    buf = BytesIO()
    paid = b.get("payment_status") == "paid"
    is_invoice = bool(b.get("invoice_number")) and not paid
    kind = "Invoice" if is_invoice else ("Receipt" if paid else "Booking summary")
    number = b.get("invoice_number") or b.get("id", "")
    issued = datetime.now(timezone.utc).strftime("%b %d, %Y")
    who = _card("BILLED TO" if is_invoice else "GUEST", [b.get("customer_name"), b.get("customer_email"), b.get("customer_phone")])
    drv = b.get("driver_name") or b.get("assigned_driver")
    trip = _card("SERVICE", [b.get("item_name"), _when(b.get("booking_date")),
                             f"{b.get('passengers', 1)} passenger(s)" + (f" · Driver {drv}" if drv else "")])
    pill = _pill("PAID IN FULL", GREEN) if paid else _pill("PAYMENT DUE", CORAL)
    story = [pill, Spacer(1, 8), *_meta(_doc_facts(b, kind, number, issued, paid)), _cards(who, trip), Spacer(1, 12)]
    story += _route(_itinerary(b))
    total = float(b.get("total", 0) or 0)
    extra = [("Amount paid", f"${total:,.2f}"), ("Balance due", "$0.00")] if paid else []
    if not paid and b.get("balance_due") and b.get("quote_deposit"):
        extra = [("Deposit due now", f"${float(b['quote_deposit']):,.2f}"), ("Balance before trip", f"${float(b['balance_due']):,.2f}")]
    story += [KeepTogether(_items(_receipt_lines(b), "Total paid (USD)" if paid else "Amount due (USD)", total, GREEN if paid else NAVY, extra))]
    if not paid:
        story += [Spacer(1, 12), _note_box("Payment", "Pay securely online with card or PayPal using the link in your email or text, or message us on WhatsApp "
                                           "<b>+1 (242) 432-2587</b>. Your booking is held once payment is received.", CORAL, pad=6)]
    story += _footer_codes(b)
    story += _signoff("Thank you for choosing Rox Taxi Service &amp; Tours" + (" — this booking is <b>paid in full</b>." if paid else ".")
                      + " Changes and cancellations follow our policy at <b>roxtaxi.com/refund-policy</b>.")
    sub = f"{'Ref ' + b.get('id', '') + '  ·  ' if b.get('invoice_number') else ''}Issued {issued}"
    _doc(buf).build(story, onFirstPage=_page(kind, number, sub, paid), onLaterPages=_page(kind, number, "", paid))
    return buf.getvalue()



PAY_NAMES = {"stripe": "Card (Stripe)", "card": "Card", "paypal": "PayPal", "zelle": "Zelle", "cash": "Cash", "gift_card": "Gift card", "bank": "Bank transfer"}


def _paid_on(b: dict) -> str:
    v = b.get("paid_at") or b.get("balance_paid_at") or (b.get("updated_at") if b.get("payment_status") == "paid" else "")
    return str(v or "")[:10]


def _doc_facts(b: dict, kind: str, number: str, issued: str, paid: bool):
    return [(f"{kind} no.", number), ("Issued", issued), ("Booking ref", b.get("id") if b.get("id") != number else ""),
            ("Service date", _when(b.get("booking_date"))), ("Payment", PAY_NAMES.get(str(b.get("payment_method") or "").lower(), str(b.get("payment_method") or "").title())),
            ("Paid on", _paid_on(b) if paid else "")]


def _kv_table(rows, label: str):
    data = [[Paragraph(k.upper(), _S["th"]), _p(v, "item")] for k, v in rows if v not in (None, "", 0)]
    if not data:
        return []
    t = Table(data, colWidths=[1.6 * inch, W - 2 * M - 1.6 * inch], hAlign="LEFT")
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
                           ("TOPPADDING", (0, 0), (-1, -1), 4.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5), ("LEFTPADDING", (0, 0), (-1, -1), 2)]))
    return [Paragraph(label, _S["lbl"]), Spacer(1, 4), t, Spacer(1, 14)]


def build_full_receipt_pdf(b: dict, payments: list) -> bytes:
    """Complete printable receipt: every trip detail, guest list, itemised charges, payment history and policies."""
    buf = BytesIO()
    paid = b.get("payment_status") == "paid"
    number = b.get("invoice_number") or b.get("id", "")
    issued = datetime.now(timezone.utc).strftime("%b %d, %Y")
    drv = b.get("driver_name") or b.get("assigned_driver")
    story = [_pill("PAID IN FULL" if paid else "PAYMENT DUE", GREEN if paid else CORAL), Spacer(1, 10), *_holiday_note(),
             *_meta(_doc_facts(b, "Receipt", number, issued, paid))]
    story += _kv_table([("Name", b.get("customer_name")), ("Email", b.get("customer_email")), ("Phone", b.get("customer_phone"))], "GUEST")
    story += _kv_table([("Service", b.get("item_name")), ("Type", str(b.get("service_type") or "").title()), ("Date & time", _when(b.get("booking_date"))),
                        ("Passengers", b.get("passengers")), ("Rental days", b.get("days") if b.get("service_type") == "rental" else None),
                        ("Flight", b.get("flight_number")), ("Cruise ship", b.get("cruise_ship")), ("Extra bags", b.get("extra_luggage")),
                        ("Driver", drv), ("Vehicle", b.get("vehicle") or b.get("vehicle_name")), ("Booked on", str(b.get("created_at") or "")[:10]),
                        ("Notes", b.get("notes"))], "TRIP DETAILS")
    story += _route(_itinerary(b))
    guests = b.get("tour_guests") or []
    if guests:
        story += _kv_table([(f"Guest {i}", f"{g.get('name')} \u2014 {'Bahamas resident' if g.get('resident') else 'Tourist'}") for i, g in enumerate(guests, 1)], "GUESTS")
    total = float(b.get("total", 0) or 0)
    story += [KeepTogether([Paragraph("CHARGES", _S["lbl"]), Spacer(1, 4)] + _items(_receipt_lines(b), "Total paid (USD)" if paid else "Amount due (USD)", total, GREEN if paid else NAVY,
                    [("Amount paid", f"${total:,.2f}"), ("Balance due", "$0.00")] if paid else [("Balance due", f"${float(b.get('balance_due') or total):,.2f}")]))]
    hist = [(str(p.get("updated_at") or p.get("created_at") or "")[:10], PAY_NAMES.get(str(p.get("provider") or "").lower(), str(p.get("provider") or "").title()),
             f"\u2026{str(p.get('session_id') or '')[-6:]}", f"${float(p.get('amount') or 0):,.2f}", str(p.get("payment_status") or p.get("status") or "").title())
            for p in payments if str(p.get("payment_status") or "").lower() in ("paid", "complete", "completed", "succeeded")]
    if hist:
        data = [[Paragraph(h, _S["th"]) for h in ("DATE", "METHOD", "REFERENCE", "AMOUNT", "STATUS")]] + [[_p(c, "item") for c in row] for row in hist]
        t = Table(data, colWidths=[1.1 * inch, 1.5 * inch, 1.3 * inch, 1.2 * inch, W - 2 * M - 5.1 * inch], hAlign="LEFT")
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), SAND), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
                               ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        story += [Spacer(1, 16), Paragraph("PAYMENT HISTORY", _S["lbl"]), Spacer(1, 4), t]
    story += [Spacer(1, 16), _note_box("Policies", "Changes and cancellations, no-shows and travel credits follow "
                                       "our booking policy at <b>roxtaxi.com/refund-policy</b>. Gratuity is never charged a processing fee.", NAVY)]
    story += _footer_codes(b)
    story += _signoff("Thank you for choosing Rox Taxi Service &amp; Tours. Keep this receipt for your records.")
    _doc(buf).build(story, onFirstPage=_page("Full receipt", number, f"Booking {b.get('id', '')}  \u00b7  Printed {issued}", paid),
                    onLaterPages=_page("Full receipt", number, "", paid))
    return buf.getvalue()


def build_gift_receipt_pdf(gc: dict) -> bytes:
    """Buyer's watermarked purchase receipt for a Rox gift card."""
    buf = BytesIO()
    code = str(gc.get("code") or "")
    issued = datetime.now(timezone.utc).strftime("%b %d, %Y")
    paid_on = str(gc.get("activated_at") or gc.get("created_at") or "")[:10]
    method = PAY_NAMES.get(str(gc.get("pay_with") or ("paypal" if gc.get("paypal") else "stripe")).lower(), "Card")
    theme = str(gc.get("theme") or "classic").replace("_", " ").title()
    sched = str(gc.get("scheduled_send_at") or "")[:16].replace("T", " ")
    delivery = f"Scheduled for {sched} UTC" if sched and not gc.get("delivered_at") else "Delivered by email" + (" & text" if gc.get("recipient_phone") else "")
    exp = gc.get("expires_at")
    exp_label = datetime.fromisoformat(str(exp).replace("Z", "+00:00")).strftime("%b %d, %Y") if exp else "Never expires"
    who = [Paragraph("PURCHASED BY", _S["lbl"]), Spacer(1, 4), _p(gc.get("buyer_name") or "Guest", "big"), _p(gc.get("buyer_email") or "", "txt")]
    gift = [Paragraph("GIFT FOR", _S["lbl"]), Spacer(1, 4), _p(gc.get("recipient_name") or gc.get("recipient_email") or "Recipient", "big"),
            _p(gc.get("recipient_email") or "", "txt"), _p(f"{theme} design \u00b7 {delivery}", "mut")]
    story = [_pill("PAID IN FULL", GREEN), Spacer(1, 8), *_holiday_note(),
             *_meta([("Receipt no.", f"GC-{code}"), ("Issued", issued), ("Payment", method), ("Paid on", paid_on), ("Gift valid", exp_label)]),
             _cards(who, gift), Spacer(1, 12)]
    amount = float(gc.get("amount") or 0)
    lines = [(f"Rox gift card \u2014 {theme} design", amount, 1, amount)]
    if float(gc.get("processing_fee") or 0):
        lines.append(("Processing fee", float(gc["processing_fee"])))
    if float(gc.get("vat_amount") or 0):
        lines.append(("Bahamas VAT", float(gc["vat_amount"])))
    total = float(gc.get("total_charged") or sum(ln[1] for ln in lines))
    story += [KeepTogether(_items(lines, "Total paid (USD)", total, GREEN, [("Amount paid", f"${total:,.2f}"), ("Gift value", f"${amount:,.2f}")]))]
    if gc.get("message"):
        story += [Spacer(1, 12), _note_box("Your message", escape(str(gc["message"]))[:500], GOLD, pad=6)]
    story += [Spacer(1, 10), _note_box("Good to know", f"Gift code <b>{escape(code)}</b> can be used on any Rox taxi ride, tour or rental at checkout. "
                                       "Gift cards are non-refundable and cannot be exchanged for cash; any unused balance stays on the card.", NAVY, pad=6)]
    story += _signoff("Thank you for gifting the Bahamas with Rox Taxi Service &amp; Tours. Keep this receipt for your records.")
    _doc(buf).build(story, onFirstPage=_page("Gift card receipt", code, f"Issued {issued}", True),
                    onLaterPages=_page("Gift card receipt", code, "", True))
    return buf.getvalue()



def build_itinerary_pdf(plan: dict, guest: dict, bookings: dict) -> bytes:
    """Day-by-day trip plan: one table per day, rides sorted by pickup time."""
    buf = BytesIO()
    rides = sorted(plan.get("rides") or [], key=lambda r: (str(r.get("date") or "9999"), str(r.get("time") or "")))
    paid = plan.get("status") == "paid"
    ids = plan.get("booking_ids") or plan.get("pending_booking_ids") or []
    by_ride = {i: ids[i] for i in range(len(ids))} if paid else {}
    order = {id(r): n for n, r in enumerate(plan.get("rides") or [])}
    who = _card("PREPARED FOR", [guest.get("name"), guest.get("email"), guest.get("phone")])
    days = sorted({str(r.get("date") or "") for r in rides})
    summary = _card("YOUR STAY", [f"{len(rides)} ride{'s' if len(rides) != 1 else ''} over {len(days)} day{'s' if len(days) != 1 else ''}",
                                  "Booked and paid" if paid else "Planned — not booked yet"])
    story = [_pill("TRIP ITINERARY  ·  " + ("BOOKED" if paid else "PLAN"), GREEN if paid else GOLD), Spacer(1, 10),
             _cards(who, summary), Spacer(1, 14)]
    hdr = [Paragraph(h, _S["th"]) for h in ("PICKUP", "ROUTE", "GUESTS", "BAGS", "BOOKING")]
    for day in days:
        try:
            label = datetime.strptime(day, "%Y-%m-%d").strftime("%A, %B %d, %Y").replace(" 0", " ")
        except ValueError:
            label = "Date to be confirmed"
        data = [hdr]
        for r in [x for x in rides if str(x.get("date") or "") == day]:
            route = " → ".join(escape(p) for p in [r.get("pickup") or "—", *[s for s in (r.get("stops") or []) if s], r.get("dropoff") or "—"])
            bid = by_ride.get(order.get(id(r)), "")
            bk = bookings.get(bid) or {}
            data.append([Paragraph(f"<b>{escape(_hm(r.get('time')) or '—')}</b>", _S["item"]), Paragraph(route, _S["item"]),
                         _p(str(r.get("passengers") or 1), "item"), _p(str(r.get("extra_luggage") or 0), "item"),
                         _p(bid or "—", "mut") if not bk.get("driver_name") else Paragraph(f"{escape(bid)}<br/>Driver: {escape(bk['driver_name'])}", _S["mut"])])
            if r.get("notes"):
                data.append(["", Paragraph(f"<i>{escape(r['notes'])}</i>", _S["mut"]), "", "", ""])
        t = Table(data, colWidths=[0.85 * inch, W - 2 * M - 3.15 * inch, 0.6 * inch, 0.5 * inch, 1.2 * inch], hAlign="LEFT", repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), SAND), ("LINEBELOW", (0, 0), (-1, 0), 1, NAVY),
                               ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                               ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))
        story.append(KeepTogether([Paragraph(label.upper(), _S["lbl"]), Spacer(1, 4), t, Spacer(1, 14)]))
    story += [_note_box("On the day",
              "Please be ready at your pickup point at the time shown. Your driver will text when on the way. "
              "Need a change? Call or WhatsApp <b>+1 (242) 432-2587</b>." + ("" if paid else
              " <b>This is a plan, not a booking</b> — book and pay in your trip planner to reserve every ride."), NAVY)]
    story += _signoff("1 checked bag + 1 carry-on per ride included. Extra bags are charged at booking.")
    num = plan.get("id") or "TRIP PLAN"
    _doc(buf).build(story, onFirstPage=_page("Trip itinerary", num, f"Printed {datetime.now(timezone.utc).strftime('%Y-%m-%d')}"),
                    onLaterPages=_page("Trip itinerary", num, ""))
    return buf.getvalue()

