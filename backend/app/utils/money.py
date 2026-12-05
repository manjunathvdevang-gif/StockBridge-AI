"""Deterministic integer-paise financial calculations.

All monetary storage and arithmetic uses integer paise (1 INR = 100 paise)
and integer basis points (1% = 100 bps) to prevent floating-point drift.
"""


def inr_to_paise(amount_inr: int | float | str) -> int:
    if isinstance(amount_inr, int):
        return amount_inr * 100
    text = str(amount_inr).strip()
    if "." in text:
        whole, frac = text.split(".", 1)
        frac = (frac + "00")[:2]
        sign = -1 if whole.startswith("-") else 1
        whole_int = abs(int(whole)) if whole not in ("", "-", "+") else 0
        return sign * (whole_int * 100 + int(frac))
    return int(text) * 100


def paise_to_inr(paise: int) -> float:
    """Convert integer paise to INR ONLY at API serialization boundaries."""
    whole, rem = divmod(abs(paise), 100)
    sign = -1 if paise < 0 else 1
    if rem == 0:
        return sign * whole
    return sign * float(f"{whole}.{rem:02d}")


def format_inr(paise: int) -> str:
    whole, rem = divmod(abs(paise), 100)
    sign = "-" if paise < 0 else ""
    s = str(whole)
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        formatted = ",".join(reversed(parts)) + "," + last3
    else:
        formatted = s
    if rem:
        return f"{sign}₹{formatted}.{rem:02d}"
    return f"{sign}₹{formatted}"


def pct_to_bps(pct: int | float) -> int:
    if isinstance(pct, int):
        return pct * 100
    text = f"{pct:.2f}"
    whole, frac = text.split(".", 1)
    return int(whole) * 100 + int(frac)


def clamp_discount_bps(discount_bps: int) -> int:
    return max(0, min(2500, int(discount_bps)))


def compute_line_totals_paise(
    items: list[tuple[int, int, int]],
    discount_bps: int = 0,
) -> dict[str, int]:
    """Compute exact integer-paise totals.

    Args:
        items: list of (qty, unit_price_paise, gst_rate_bps)
        discount_bps: trade discount in basis points (0..2500)
    """
    gross_paise = sum(max(0, qty) * max(0, unit_paise) for qty, unit_paise, _ in items)
    clamped_disc_bps = clamp_discount_bps(discount_bps)
    discount_paise = (gross_paise * clamped_disc_bps + 5000) // 10000
    taxable_paise = gross_paise - discount_paise

    # Compute per-item GST on post-discount taxable share when rates differ,
    # or exact 18% on taxable_paise when uniform (matching frontend 18% formula).
    if gross_paise == 0:
        gst_paise = 0
    else:
        rates = {gst_bps for _, _, gst_bps in items}
        if len(rates) == 1:
            rate_bps = next(iter(rates))
            gst_paise = (taxable_paise * rate_bps + 5000) // 10000
        else:
            gst_paise = 0
            for qty, unit_paise, gst_bps in items:
                line_gross = max(0, qty) * max(0, unit_paise)
                line_disc = (line_gross * clamped_disc_bps + 5000) // 10000
                line_taxable = line_gross - line_disc
                gst_paise += (line_taxable * gst_bps + 5000) // 10000

    total_paise = taxable_paise + gst_paise
    return {
        "gross_paise": gross_paise,
        "discount_bps": clamped_disc_bps,
        "discount_paise": discount_paise,
        "taxable_paise": taxable_paise,
        "gst_paise": gst_paise,
        "total_paise": total_paise,
    }
