import io
from datetime import datetime

def money(minor, currency):
    return f"{currency} {minor / 100:,.2f}"

def render_invoice_pdf(payment, seller, buyer_email, plan_name):
    """Simple invoice/receipt PDF. SHIV AI does not calculate tax: if tax applies, configure it in Stripe Tax / Razorpay or with your accountant."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=A4); w, h = A4; y = h - 60
    def line(t, size=11, bold=False, dy=18, x=56):
        nonlocal y
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size); c.drawString(x, y, str(t)[:100]); y -= dy
    line("INVOICE / RECEIPT", 20, True, 34); line(f"Invoice number: {payment['invoice_number']}", 12, True)
    paid = payment.get("paid_at"); line(f"Date: {datetime.fromisoformat(str(paid).replace('Z', '+00:00')).strftime('%d %b %Y') if paid else '-'}")
    y -= 10; line("From", 10, True); line(seller["name"], 12)
    for part in (seller.get("address") or "").split("\n")[:4]:
        if part.strip(): line(part, 10, dy=14)
    if seller.get("tax_id"): line(f"Tax ID: {seller['tax_id']}", 10, dy=14)
    y -= 10; line("Billed to", 10, True); line(buyer_email or "SHIV AI user", 12)
    y -= 14; c.line(56, y + 8, w - 56, y + 8); line("Description", 10, True, 16); line(payment.get("description") or f"SHIV AI {plan_name}")
    y -= 8; line(f"Amount paid: {money(payment['amount_minor'], payment['currency'])}", 14, True, 26)
    line(f"Payment reference: {payment['provider']} {payment['provider_payment_id']}", 9, dy=14); line("Payment status: PAID", 9, dy=14)
    y -= 14; line("Prices are shown as charged by the payment provider. SHIV AI does not calculate tax on this document.", 8, dy=12)
    c.showPage(); c.save(); return buf.getvalue()
