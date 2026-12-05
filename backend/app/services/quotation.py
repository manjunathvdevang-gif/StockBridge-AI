"""Quotation generation and pure-Python valid PDF rendering."""
from sqlalchemy.orm import Session

from ..models import Customer, Order, Quotation, Shop
from ..utils.money import format_inr, paise_to_inr


def create_or_update_quotation(db: Session, order: Order, status: str = "issued") -> Quotation:
    code = f"QT-{order.order_code.split('-')[-1]}"
    existing = db.query(Quotation).filter(Quotation.order_id == order.id).first()

    line_items = []
    qty_map = order.approved_quantities_json or {}
    for it in order.items:
        qty = int(qty_map.get(it.item_code, it.qty_approved or it.qty_requested))
        line_items.append({
            "item_code": it.item_code,
            "sku_code": it.sku_code,
            "name": it.matched_name,
            "qty": qty,
            "unit_price_paise": int(it.unit_price_paise),
            "gst_rate_bps": int(it.gst_rate_bps),
            "line_total_paise": qty * int(it.unit_price_paise),
        })

    if existing:
        existing.subtotal_paise = order.subtotal_paise
        existing.discount_paise = order.discount_paise
        existing.taxable_paise = order.taxable_paise
        existing.gst_paise = order.gst_paise
        existing.total_paise = order.total_paise
        existing.delivery_window = order.delivery_window
        existing.status = status
        existing.line_items_json = line_items
        db.flush()
        return existing

    quote = Quotation(
        shop_id=order.shop_id,
        quotation_code=code,
        order_id=order.id,
        customer_id=order.customer_id,
        subtotal_paise=order.subtotal_paise,
        discount_paise=order.discount_paise,
        taxable_paise=order.taxable_paise,
        gst_paise=order.gst_paise,
        total_paise=order.total_paise,
        delivery_window=order.delivery_window,
        status=status,
        line_items_json=line_items,
    )
    db.add(quote)
    db.flush()
    return quote


def serialize_quotation(quote: Quotation, shop: Shop, customer: Customer, order: Order) -> dict:
    return {
        "quotation_code": quote.quotation_code,
        "order_id": order.order_code,
        "status": quote.status,
        "shop": {
            "name": shop.name,
            "gstin": shop.gstin,
            "city": shop.city,
            "phone": shop.phone,
        },
        "customer": {
            "customer_code": customer.customer_code,
            "name": customer.name,
            "city": customer.city,
            "phone": customer.phone,
        },
        "delivery_window": quote.delivery_window,
        "line_items": [
            {
                **li,
                "unit_price_inr": paise_to_inr(li["unit_price_paise"]),
                "line_total_inr": paise_to_inr(li["line_total_paise"]),
            }
            for li in (quote.line_items_json or [])
        ],
        "subtotal_paise": quote.subtotal_paise,
        "discount_paise": quote.discount_paise,
        "taxable_paise": quote.taxable_paise,
        "gst_paise": quote.gst_paise,
        "total_paise": quote.total_paise,
        "subtotal_inr": paise_to_inr(quote.subtotal_paise),
        "discount_inr": paise_to_inr(quote.discount_paise),
        "taxable_inr": paise_to_inr(quote.taxable_paise),
        "gst_inr": paise_to_inr(quote.gst_paise),
        "total_inr": paise_to_inr(quote.total_paise),
        "created_at": quote.created_at.isoformat(),
    }


def _pdf_escape(text: str) -> str:
    ascii_safe = text.replace("₹", "INR ").encode("latin-1", "replace").decode("latin-1")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def render_quotation_pdf(quote: Quotation, shop: Shop, customer: Customer, order: Order) -> bytes:
    """Generate a valid single-page PDF 1.4 proforma GST quotation with zero native dependencies."""
    lines = [
        f"{shop.name}  (GSTIN: {shop.gstin})",
        f"PROFORMA GST QUOTATION: {quote.quotation_code}   |   Order: {order.order_code}",
        f"Status: {quote.status.upper()}   |   Delivery: {quote.delivery_window}",
        "-" * 74,
        f"Billed To: {customer.name} (#{customer.customer_code}, {customer.city})",
        f"Phone: {customer.phone}",
        "-" * 74,
        "SKU            Item                                  Qty    Rate       Total",
        "-" * 74,
    ]
    for li in quote.line_items_json or []:
        sku = str(li["sku_code"])[:14].ljust(14)
        name = str(li["name"])[:36].ljust(36)
        qty = str(li["qty"]).rjust(4)
        rate = format_inr(int(li["unit_price_paise"])).replace("₹", "Rs.").rjust(9)
        tot = format_inr(int(li["line_total_paise"])).replace("₹", "Rs.").rjust(11)
        lines.append(f"{sku} {name} {qty} {rate} {tot}")

    lines.extend([
        "-" * 74,
        f"Gross Subtotal: {format_inr(int(quote.subtotal_paise)).replace('₹', 'Rs.')}",
        f"Trade Discount: - {format_inr(int(quote.discount_paise)).replace('₹', 'Rs.')}",
        f"Taxable Value:  {format_inr(int(quote.taxable_paise)).replace('₹', 'Rs.')}",
        f"GST (18%):      + {format_inr(int(quote.gst_paise)).replace('₹', 'Rs.')}",
        f"GRAND TOTAL:    {format_inr(int(quote.total_paise)).replace('₹', 'Rs.')}",
    ])

    content_ops = ["BT", "/F1 10 Tf", "40 770 Td", "14 TL"]
    for idx, line in enumerate(lines):
        escaped = _pdf_escape(line)
        if idx == 0:
            content_ops.append(f"({escaped}) Tj")
        else:
            content_ops.append(f"T* ({escaped}) Tj")
    content_ops.append("ET")
    stream_bytes = "\n".join(content_ops).encode("latin-1")

    objects: list[bytes] = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier >> endobj\n",
        f"5 0 obj << /Length {len(stream_bytes)} >> stream\n".encode("latin-1") + stream_bytes + b"\nendstream endobj\n",
    ]

    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.extend(
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(buf)
