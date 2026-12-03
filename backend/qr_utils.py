"""Scanner-friendly QR rendering: medium error correction, 4-module quiet zone, pure black on white."""
import logging
from io import BytesIO


def qr_png_bytes(data: str, box_size: int = 10) -> bytes:
    import qrcode  # noqa: PLC0415
    from qrcode.constants import ERROR_CORRECT_M  # noqa: PLC0415
    qr = qrcode.QRCode(error_correction=ERROR_CORRECT_M, box_size=box_size, border=4)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _qr_svg_bytes(data: str, size: int = 450) -> bytes:
    # Pure-Python fallback (reportlab) when qrcode/Pillow can't load on the server.
    from reportlab.graphics import renderSVG  # noqa: PLC0415
    from reportlab.graphics.barcode.qr import QrCodeWidget  # noqa: PLC0415
    from reportlab.graphics.shapes import Drawing, Rect  # noqa: PLC0415
    from reportlab.lib.colors import white  # noqa: PLC0415
    w = QrCodeWidget(data, barLevel="M", barBorder=4)
    x0, y0, x1, y1 = w.getBounds()
    d = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0])
    d.add(Rect(x0, y0, x1 - x0, y1 - y0, fillColor=white, strokeColor=None))
    d.add(w)
    return renderSVG.drawToString(d).encode()


def qr_image(data: str) -> tuple:
    """Returns (bytes, media_type): PNG normally, SVG if the PNG renderer fails."""
    try:
        return qr_png_bytes(data), "image/png"
    except Exception as e:  # noqa: BLE001
        logging.exception("QR PNG render failed, using SVG fallback: %s", e)
        return _qr_svg_bytes(data), "image/svg+xml"
