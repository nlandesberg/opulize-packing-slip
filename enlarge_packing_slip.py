"""
enlarge_packing_slip.py
-----------------------
Takes an Opulize 2-page shipping PDF (Page 1 = EVRi label, Page 2 = packing slip)
and produces a new PDF where page 1 is kept byte-identical and page 2 is
redrawn with much larger fonts so the warehouse team can read it at a glance.

Usage:
    python enlarge_packing_slip.py input.pdf
    python enlarge_packing_slip.py input.pdf -o output.pdf
    python enlarge_packing_slip.py *.pdf                  # batch mode

Requires: pymupdf  ->  pip install pymupdf
"""

from __future__ import annotations
import argparse
import re
import sys
from pathlib import Path

import fitz  # PyMuPDF


# ---------- parsing ----------------------------------------------------------

def parse_packing_slip(page: fitz.Page) -> dict:
    """Extract the fields we care about from page 2 of the shipping PDF."""
    spans = []
    for block in page.get_text("dict")["blocks"]:
        if block["type"] != 0:
            continue
        for line in block["lines"]:
            for span in line["spans"]:
                txt = span["text"].strip()
                if txt:
                    spans.append({
                        "text": txt,
                        "x": span["bbox"][0],
                        "y": span["bbox"][1],
                        "bold": "Bold" in span["font"],
                    })

    data = {
        "page_marker": "",
        "shipping_address": [],
        "shipping_ref": "",
        "dispatch_date": "",
        "items": [],
    }

    # Simple label-based extraction
    by_text = {s["text"]: s for s in spans}

    # Shipping ref / date — value sits on same y as label, to the right
    for s in spans:
        if s["text"] == "Shipping Ref:":
            data["shipping_ref"] = _value_right_of(spans, s)
        elif s["text"] == "Dispatch Date:":
            data["dispatch_date"] = _value_right_of(spans, s)

    # Page marker like "1 / 1"
    for s in spans:
        if re.fullmatch(r"\d+\s*/\s*\d+", s["text"]):
            data["page_marker"] = s["text"]
            break

    # Shipping address: lines under "Shipping Address:" in the left column,
    # stopping BEFORE the items-table header row ("Qty").
    addr_label = by_text.get("Shipping Address:")
    qty_header_y = by_text["Qty"]["y"] if by_text.get("Qty") else float("inf")
    if addr_label:
        left_col = [s for s in spans
                    if abs(s["x"] - addr_label["x"]) < 3
                    and s["y"] > addr_label["y"]
                    and s["y"] < qty_header_y - 2]
        left_col.sort(key=lambda s: s["y"])
        data["shipping_address"] = [s["text"] for s in left_col]

    # Items table — find the "Qty / SKU / Name" header row, then take rows below
    qty_header = by_text.get("Qty")
    sku_header = by_text.get("SKU")
    name_header = by_text.get("Name")
    if qty_header and sku_header and name_header:
        header_y = qty_header["y"]
        # Group spans below the header by their y coordinate (row)
        below = [s for s in spans if s["y"] > header_y + 2]
        rows: dict[int, list] = {}
        for s in below:
            key = round(s["y"])
            rows.setdefault(key, []).append(s)

        for y in sorted(rows):
            row = sorted(rows[y], key=lambda s: s["x"])
            qty = next((s["text"] for s in row if s["x"] < sku_header["x"] - 2), "")
            sku = next((s["text"] for s in row
                        if sku_header["x"] - 2 <= s["x"] < name_header["x"] - 2), "")
            name_parts = [s["text"] for s in row if s["x"] >= name_header["x"] - 2]
            name = " ".join(name_parts)
            # Continuation line: only has Name-column content (no Qty, no SKU)
            # — append it to the previous item's name
            if not qty and not sku and name and data["items"]:
                data["items"][-1]["name"] += " " + name
            elif qty or sku or name:
                data["items"].append({"qty": qty, "sku": sku, "name": name})

    return data


def _value_right_of(spans, label_span, y_tol=1.5):
    """Find the first text span to the right of a label on the same y."""
    candidates = [s for s in spans
                  if abs(s["y"] - label_span["y"]) < y_tol
                  and s["x"] > label_span["x"] + 10
                  and s["text"] != label_span["text"]]
    if not candidates:
        return ""
    candidates.sort(key=lambda s: s["x"])
    return candidates[0]["text"]


# ---------- rendering --------------------------------------------------------

def render_packing_slip(page: fitz.Page, data: dict) -> None:
    """Draw the enlarged packing slip onto a blank page of identical dimensions.

    Layout is adaptive: the SKU is always the packer's focal point, but font
    sizes scale down gracefully as the number of line items grows, so
    everything still fits on the 100 × 150 mm A6 page.
    """
    w, h = page.rect.width, page.rect.height
    MARGIN = 14
    n_items = max(1, len(data.get("items", [])))

    # --- Pick a size tier based on how many items we need to squeeze in ---
    # Each tier is tuned so N items fit on the page with the address block above.
    if n_items <= 2:
        sz_header, sz_label, sz_field = 18, 11, 12
        sz_sku, sz_qty, sz_name, name_wrap_lines = 20, 20, 13, 2
        address_keep_country = True
    elif n_items <= 4:
        sz_header, sz_label, sz_field = 16, 10, 11
        sz_sku, sz_qty, sz_name, name_wrap_lines = 16, 16, 11, 2
        address_keep_country = False
    elif n_items <= 6:
        sz_header, sz_label, sz_field = 14, 9, 10
        sz_sku, sz_qty, sz_name, name_wrap_lines = 13, 13, 10, 2
        address_keep_country = False
    else:  # 7+ items — rare but handled
        sz_header, sz_label, sz_field = 13, 9, 9
        sz_sku, sz_qty, sz_name, name_wrap_lines = 11, 11, 9, 1
        address_keep_country = False

    y = MARGIN

    # --- Header row: page marker (left) + PACKING SLIP (centred) ---
    page.insert_text((MARGIN, y + 10),
                     data.get("page_marker", ""),
                     fontname="helv", fontsize=10)
    header = "PACKING SLIP"
    header_w = fitz.get_text_length(header, fontname="hebo", fontsize=sz_header)
    page.insert_text(((w - header_w) / 2, y + sz_header),
                     header, fontname="hebo", fontsize=sz_header)
    y += sz_header + 10

    # --- Shipping address (drop "United Kingdom" when space is tight) ---
    addr_lines = data.get("shipping_address", [])
    if not address_keep_country:
        addr_lines = [ln for ln in addr_lines if ln.strip().lower() != "united kingdom"]

    page.insert_text((MARGIN, y), "Ship To:",
                     fontname="hebo", fontsize=sz_label)
    y += sz_label + 3
    for line in addr_lines:
        page.insert_text((MARGIN, y), line,
                         fontname="helv", fontsize=sz_field)
        y += sz_field + 2
    y += 4

    # --- Ref + Date on a single line when tight, stacked otherwise ---
    if n_items <= 2:
        for label, value in (("Ref:", data.get("shipping_ref", "")),
                             ("Date:", data.get("dispatch_date", ""))):
            page.insert_text((MARGIN, y), label,
                             fontname="hebo", fontsize=sz_field)
            page.insert_text((MARGIN + 40, y), value,
                             fontname="helv", fontsize=sz_field)
            y += sz_field + 3
    else:
        page.insert_text((MARGIN, y), "Ref:",
                         fontname="hebo", fontsize=sz_field)
        page.insert_text((MARGIN + 26, y), data.get("shipping_ref", ""),
                         fontname="helv", fontsize=sz_field)
        page.insert_text((MARGIN + 110, y), "Date:",
                         fontname="hebo", fontsize=sz_field)
        page.insert_text((MARGIN + 140, y), data.get("dispatch_date", ""),
                         fontname="helv", fontsize=sz_field)
        y += sz_field + 3
    y += 6

    # --- Items table ---
    page.draw_line(fitz.Point(MARGIN, y), fitz.Point(w - MARGIN, y),
                   color=(0, 0, 0), width=0.5)
    y += 3

    # Column layout — qty, SKU, then name flows below (always below, so long
    # names don't get crushed by a narrow name column). Gap sized to comfortably
    # fit "QTY" header + up to 3-digit qty at any tier.
    col_sku_x = MARGIN + max(sz_sku * 1.8, 36)

    # Column header
    page.insert_text((MARGIN, y + sz_field), "QTY",
                     fontname="hebo", fontsize=sz_field)
    page.insert_text((col_sku_x, y + sz_field), "SKU / PRODUCT",
                     fontname="hebo", fontsize=sz_field)
    y += sz_field + 3
    page.draw_line(fitz.Point(MARGIN, y), fitz.Point(w - MARGIN, y),
                   color=(0, 0, 0), width=0.3)
    y += 4

    # --- Item rows ---
    items = data.get("items", [])
    for i, item in enumerate(items):
        # Safety: if we've run out of room, stop cleanly rather than crash
        line_h_name = sz_name + 1
        min_row_space = sz_sku + 4 + line_h_name
        if y + min_row_space > h - MARGIN:
            remaining = len(items) - i
            page.insert_text((MARGIN, y + sz_field),
                             f"+ {remaining} more — see original PDF",
                             fontname="hebo", fontsize=sz_field)
            break

        # Qty + SKU on one row — the packer's anchor
        page.insert_text((MARGIN, y + sz_sku), item["qty"],
                         fontname="hebo", fontsize=sz_qty)
        page.insert_text((col_sku_x, y + sz_sku), item["sku"],
                         fontname="hebo", fontsize=sz_sku)
        y += sz_sku + 3

        # Product name — allow generous space for sparse slips, tight for dense.
        # Budget is shared fairly across remaining items.
        items_left = len(items) - i
        remaining_h = (h - MARGIN) - y
        budget_h = remaining_h / items_left  # fair share of what's left
        # Allow at least name_wrap_lines, but use more if space is available
        max_h = max(name_wrap_lines * line_h_name,
                    budget_h - (sz_sku + 8 if items_left > 1 else 0))
        max_h = min(max_h, remaining_h - 2)

        if max_h > line_h_name:
            name_rect = fitz.Rect(MARGIN, y, w - MARGIN, y + max_h)
            # Auto-fit: try progressively smaller fonts until the text fits.
            # insert_textbox returns the unused vertical space if text fits (>=0),
            # or a negative value indicating how much overflowed.
            name_font = sz_name
            overflow = 0
            while True:
                overflow = page.insert_textbox(
                    name_rect, item["name"],
                    fontname="helv", fontsize=name_font,
                    align=fitz.TEXT_ALIGN_LEFT,
                )
                if overflow >= 0 or name_font <= 7:
                    break
                name_font -= 1

            # Exact space used = box height - unused space (with a small safety buffer)
            used_h = max(name_font + 2,
                         max_h - max(0, overflow) + 2)
            y += used_h + 4
        else:
            y += 4

        # Divider between items (skip after last)
        if i < len(items) - 1 and y < h - MARGIN - 2:
            page.draw_line(fitz.Point(MARGIN + 4, y),
                           fitz.Point(w - MARGIN - 4, y),
                           color=(0.7, 0.7, 0.7), width=0.2)
            y += 3


# ---------- main -------------------------------------------------------------

def enlarge(input_path: Path, output_path: Path) -> None:
    src = fitz.open(input_path)
    n = len(src)
    if n < 2 or n % 2 != 0:
        raise ValueError(
            f"Expected an even number of pages (label + slip per order), "
            f"got {n} in {input_path.name}"
        )

    out = fitz.open()
    # Iterate over (label, slip) pairs — handles single orders and batches alike
    for i in range(0, n, 2):
        label_page_idx = i
        slip_page_idx = i + 1

        # Label page — copied byte-identical (preserves barcodes + exact layout)
        out.insert_pdf(src, from_page=label_page_idx, to_page=label_page_idx)

        # Slip page — rebuilt with enlarged fonts, same page dimensions
        slip_page = src[slip_page_idx]
        data = parse_packing_slip(slip_page)
        new_slip = out.new_page(width=slip_page.rect.width,
                                height=slip_page.rect.height)
        render_packing_slip(new_slip, data)

    out.save(output_path, garbage=4, deflate=True)
    out.close()
    src.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", help="Input PDF file(s)")
    ap.add_argument("-o", "--output", help="Output path (single-file mode only)")
    ap.add_argument("--suffix", default="_LARGE", help="Suffix for batch mode (default: _LARGE)")
    args = ap.parse_args()

    paths = [Path(p) for p in args.inputs]
    if args.output and len(paths) > 1:
        sys.exit("Error: -o/--output only works when processing one file.")

    for p in paths:
        if not p.exists():
            print(f"  SKIP  {p}  (not found)")
            continue
        out = Path(args.output) if args.output else p.with_stem(p.stem + args.suffix)
        try:
            enlarge(p, out)
            print(f"  OK    {p.name}  ->  {out.name}")
        except Exception as e:
            print(f"  FAIL  {p.name}  ({e})")


if __name__ == "__main__":
    main()
