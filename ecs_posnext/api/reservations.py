# -*- coding: utf-8 -*-
# Party reservation closing for the POS.
#
# Flow:
#   - A party is reserved (via the web/booking flow in ecs_vim) as a Sales Order
#     with pos_status="Open", advance_amount, select_event/select_slot, branch and
#     delivery_date (= visit/party date). A "deposit" Sales Invoice records the
#     down payment and is linked to the Sales Order.
#   - In the POS the cashier picks a Visit Date + Customer, selects the reserved
#     Sales Order (items auto-load), then closes the party: the deposit invoice is
#     reversed (return invoice) and the full party invoice is created, so the
#     customer pays (full - deposit). The Sales Order is then marked "Executed".
#
# NOTE: the accounting netting (deposit reversal + advance/credit application on
# the full invoice) must be validated against the GL with finance before rollout.

import json

import frappe
from frappe import _
from frappe.utils import flt, nowdate

from ecs_posnext.api.invoices import submit_invoice, update_invoice

DEPOSIT_ITEM_CODE = "PARTY-DEPOSIT"


def _get_or_create_deposit_item():
    """Return the dedicated party-deposit service item, creating it once if missing."""
    if frappe.db.exists("Item", DEPOSIT_ITEM_CODE):
        return DEPOSIT_ITEM_CODE

    group = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "All Item Groups"
    item = frappe.get_doc(
        {
            "doctype": "Item",
            "item_code": DEPOSIT_ITEM_CODE,
            "item_name": "Party Deposit",
            "item_group": group,
            "stock_uom": "Nos",
            "is_stock_item": 0,
            "is_sales_item": 1,
            "is_purchase_item": 0,
            "include_item_in_manufacturing": 0,
        }
    )
    item.flags.ignore_permissions = True
    item.insert()
    return DEPOSIT_ITEM_CODE


def _default_mode_of_payment(pos_profile_doc):
    """Pick the default (or first) mode of payment from the POS Profile."""
    if pos_profile_doc and pos_profile_doc.get("payments"):
        default = next((p for p in pos_profile_doc.payments if p.get("default")), None)
        return (default or pos_profile_doc.payments[0]).mode_of_payment
    return "Cash"


def _get_deposit_invoices(sales_order):
    """Return all (partial) deposit Sales Invoices for a reservation.

    Deposit invoices are identified by the header link `extended_order_no` (set by
    create_deposit_invoice), which the full closing invoice does NOT set — so this
    never picks up the full party invoice. A reservation may have several deposit
    invoices (e.g. 200 now, 400 later). Only submitted, non-return invoices.
    """
    if not sales_order:
        return []

    return frappe.db.get_all(
        "Sales Invoice",
        filters={"extended_order_no": sales_order, "is_return": 0, "docstatus": 1},
        fields=["name", "grand_total"],
        order_by="creation",
    )


def _net_unreversed_deposit(sales_order):
    """Sum of deposit invoices that have NOT already been reversed by a credit note.

    Already-reversed deposits (e.g. from an earlier failed close, where the credit
    note can't be cancelled because it was reported to ZATCA) are excluded so the
    closing invoice does not double-net them.
    """
    total = 0.0
    for deposit in _get_deposit_invoices(sales_order):
        already_returned = frappe.db.exists(
            "Sales Invoice", {"return_against": deposit["name"], "docstatus": 1}
        )
        if not already_returned:
            total += flt(deposit["grand_total"])
    return total


@frappe.whitelist()
def get_reservation_sales_orders(pos_profile, visit_date=None, customer=None):
    """List open party-reservation Sales Orders for a visit date and/or customer.

    Port of posawesome's get_sales_order_names, parameterized (no SQL injection).
    Returns each SO with remaining (un-invoiced) item quantities and the linked
    deposit invoice so the POS can close it.
    """
    filters = {"pos_status": "Open", "docstatus": 1}
    if visit_date:
        filters["delivery_date"] = visit_date
    if customer:
        filters["customer"] = customer

    sales_orders = frappe.db.get_all(
        "Sales Order",
        filters=filters,
        fields=[
            "name",
            "customer",
            "customer_name",
            "contact_mobile",
            "delivery_date",
            "pos_status",
            "select_event",
            "select_slot",
            "branch",
            "grand_total",
            "advance_amount",
            "custom_advance_paid",
        ],
        order_by="name",
    )

    for row in sales_orders:
        # Quantities already invoiced against this SO, per item.
        invoiced = frappe.db.sql(
            """
            SELECT item_code, SUM(qty) AS qty, SUM(amount) AS amount
            FROM `tabSales Invoice Item`
            WHERE sales_order = %s AND docstatus = 1
            GROUP BY item_code
            """,
            (row["name"],),
            as_dict=1,
        )
        invoiced_map = {i["item_code"]: i for i in invoiced}

        so_doc = frappe.get_doc("Sales Order", row["name"])
        remaining_items = []
        description_lines = []
        for it in so_doc.items:
            already = invoiced_map.get(it.item_code)
            remaining_qty = it.qty - (already["qty"] if already else 0)
            description_lines.append(f"{it.item_name} - ({remaining_qty})")
            if remaining_qty > 0:
                remaining_items.append(
                    {
                        "item_code": it.item_code,
                        "item_name": it.item_name,
                        "qty": remaining_qty,
                        "rate": it.rate,
                        "uom": it.uom,
                        "warehouse": it.warehouse,
                        "sales_order": row["name"],
                    }
                )

        row["items"] = remaining_items
        row["description"] = "\n".join(description_lines)
        deposits = _get_deposit_invoices(row["name"])
        row["deposit_invoices"] = [d["name"] for d in deposits]
        # Net (unreversed) deposit = what reduces the amount due at close.
        row["total_deposit"] = _net_unreversed_deposit(row["name"])

    return sales_orders


@frappe.whitelist()
def load_sales_order_into_cart(sales_order, pos_profile=None):
    """Build a full Sales Invoice from a Sales Order and return cart-ready items/taxes.

    Uses ERPNext's standard make_sales_invoice so pricing, taxes and SO links are
    populated correctly. The frontend uses this to auto-load the party items.
    """
    from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

    si = make_sales_invoice(sales_order)
    si.is_pos = 1
    if pos_profile:
        si.pos_profile = pos_profile

    items = [
        {
            "item_code": it.item_code,
            "item_name": it.item_name,
            "qty": it.qty,
            "rate": it.rate,
            "uom": it.uom,
            "warehouse": it.warehouse,
            "sales_order": sales_order,
        }
        for it in si.items
    ]
    taxes = [
        {
            "charge_type": t.charge_type,
            "account_head": t.account_head,
            "rate": t.rate,
            "description": t.description,
            "included_in_print_rate": t.included_in_print_rate,
        }
        for t in si.get("taxes", [])
    ]

    return {
        "sales_order": sales_order,
        "customer": si.customer,
        "customer_name": si.customer_name,
        "items": items,
        "taxes": taxes,
        "total_deposit": _net_unreversed_deposit(sales_order),
    }


@frappe.whitelist()
def create_deposit_invoice(
    sales_order,
    pos_profile=None,
    amount=None,
    payments=None,
    posting_date=None,
    mode_of_payment=None,
    pos_opening_shift=None,
):
    """Create + submit a paid POS deposit (down-payment) Sales Invoice for a reservation.

    The deposit invoice is a single line of the dedicated "Party Deposit" item at the
    deposit amount, recorded as paid (is_pos) and linked to the Sales Order via
    `extended_order_no`. It is reversed later when the party is closed.

    Args:
        sales_order: the reservation Sales Order.
        pos_profile: active POS Profile, only meaningful when there's a live POS
                     session (e.g. the in-app Reservations screen). Optional —
                     when omitted (e.g. the "Create Deposit Invoice" button on
                     the Sales Order desk form, where there is no POS session),
                     no profile is guessed and none is set on the invoice;
                     company and branch are taken from the Sales Order instead.
        amount: deposit amount; defaults to the SO's advance_amount.
        payments: optional list of {mode_of_payment, amount}; takes precedence
                  over `mode_of_payment` when given.
        posting_date: invoice posting date; defaults to today.
        mode_of_payment: single mode of payment for the full amount; ignored
                         if `payments` is given; defaults to the profile's
                         default mode of payment when a POS Profile is given,
                         otherwise required.
        pos_opening_shift: the cashier's active POS Opening Shift, so the deposit
                            shows up in that shift's cash reconciliation.
    """
    so = frappe.get_doc("Sales Order", sales_order)
    amount = flt(amount) or flt(so.get("advance_amount"))
    if amount <= 0:
        frappe.throw(_("Please specify a deposit amount greater than zero"))

    if isinstance(payments, str):
        payments = json.loads(payments)

    # Multiple (partial) deposits are allowed per reservation (e.g. 200 now, 400 later),
    # so we do NOT block when a deposit invoice already exists.

    # pos_profile is only set when the caller actually has a POS session (the
    # in-app Reservations screen passes the cashier's active profile). We never
    # guess one here — any other enabled profile for the company is effectively
    # random and can carry the wrong branch/accounts onto the invoice.
    pos_profile_doc = frappe.get_cached_doc("POS Profile", pos_profile) if pos_profile else None
    if not payments and not mode_of_payment and not pos_profile_doc:
        frappe.throw(_("Please specify a mode of payment"))

    item_code = _get_or_create_deposit_item()

    # Copy the Sales Order's own VAT template + rows onto the deposit invoice so it
    # is taxed the same way the full party invoice / a normal POS sale would be.
    # Without this the invoice keeps an empty "taxes" table while
    # custom_zatca_tax_category still defaults to "Standard", which makes ZATCA's
    # e-invoice XML generation blow up (it indexes taxes[0] unconditionally for a
    # Standard-rated invoice).
    #
    # `amount` is the exact figure the cashier collects and records under
    # `payments` below, so tax must be forced inclusive here (regardless of the
    # SO template's own setting) — otherwise VAT is added on top of `amount`,
    # the grand total no longer matches what was collected, and the invoice
    # comes out "Partly Paid".
    taxes_and_charges = so.get("taxes_and_charges")
    tax_rows = so.get("taxes", [])
    if not tax_rows:
        # Reservation Sales Orders are usually saved without taxes — fall back to
        # the POS Profile's template, then the company's default one, so the
        # deposit still carries VAT.
        taxes_and_charges = (
            (pos_profile_doc and pos_profile_doc.get("taxes_and_charges"))
            or frappe.db.get_value(
                "Sales Taxes and Charges Template",
                {"company": so.company, "is_default": 1, "disabled": 0},
                "name",
            )
        )
        if taxes_and_charges:
            tax_rows = frappe.get_doc("Sales Taxes and Charges Template", taxes_and_charges).taxes
    taxes = [
        {
            "charge_type": t.charge_type,
            "account_head": t.account_head,
            "rate": t.rate,
            "description": t.description,
            "included_in_print_rate": 0 if t.charge_type == "Actual" else 1,
            "cost_center": t.cost_center,
        }
        for t in tax_rows
    ]

    invoice_data = {
        "doctype": "Sales Invoice",
        "customer": so.customer,
        "company": so.company,
        # Same fieldname on Sales Order and Sales Invoice — copy directly so the
        # deposit invoice lands on the reservation's own branch, not the POS
        # profile's.
        "dimension_branch": so.get("dimension_branch"),
        "is_pos": 1,
        "update_stock": 0,
        "extended_order_no": sales_order,
        "posting_date": posting_date or nowdate(),
        "posa_pos_opening_shift": pos_opening_shift,
        "taxes_and_charges": taxes_and_charges,
        "taxes": taxes,
        "items": [
            {
                "item_code": item_code,
                "qty": 1,
                "rate": amount,
                "sales_order": sales_order,
                "dimension_branch": so.get("dimension_branch"),
            }
        ],
        "payments": payments
        or [
            {
                "mode_of_payment": mode_of_payment or _default_mode_of_payment(pos_profile_doc),
                "amount": amount,
            }
        ],
    }
    if pos_profile:
        invoice_data["pos_profile"] = pos_profile

    draft = update_invoice(invoice_data)
    invoice_data["name"] = draft.get("name")
    result = submit_invoice(invoice=invoice_data, data={})
    frappe.db.commit()

    return {"deposit_invoice": draft.get("name"), "amount": amount, "result": result}


# ---------------------------------------------------------------------------
# Reconciling the Sales Order with what was actually sold
# ---------------------------------------------------------------------------
#
# The cashier loads the reserved party's items into the cart and is free to edit
# them before closing: change a qty, drop a line the customer no longer wants,
# add something extra. The Sales Order is the reservation record, so at close it
# should end up carrying the same lines the customer was actually billed for.
#
# This runs ERPNext's own "Update Items" (update_child_qty_rate) against the
# submitted Sales Order, *before* the closing invoice exists — once that invoice
# is submitted its billed amounts would block the very rows we want to change.


def _invoiced_item_totals(invoice_items):
    """Aggregate the closing invoice's lines per (item_code, uom).

    The same item can appear on several cart lines (different batches, an offer
    line next to a normal one), and the Sales Order carries one row per item, so
    the lines are summed and the rate is the weighted average — that keeps each
    Sales Order row's amount equal to what the customer was billed for it.
    """
    totals = {}
    for item in invoice_items or []:
        item_code = item.get("item_code")
        # The negative deposit line only nets the advance out of the invoice; it
        # is not something the party was sold.
        if not item_code or item_code == DEPOSIT_ITEM_CODE:
            continue

        qty = flt(item.get("qty"))
        if qty <= 0:
            continue

        key = (item_code, item.get("uom") or None)
        row = totals.setdefault(
            key,
            {
                "item_code": item_code,
                "uom": item.get("uom"),
                "conversion_factor": flt(item.get("conversion_factor")) or None,
                "qty": 0.0,
                "amount": 0.0,
            },
        )
        row["qty"] += qty
        row["amount"] += qty * flt(item.get("rate"))

    for row in totals.values():
        row["rate"] = flt(row["amount"] / row["qty"]) if row["qty"] else 0.0

    return totals


def _committed_qty(so_item):
    """Qty on a Sales Order row that is already committed through another document.

    ERPNext refuses to delete such a row or to take its qty below this, so the row
    is left alone instead of letting the close blow up at the till.
    """
    return max(
        flt(so_item.get("delivered_qty")),
        flt(so_item.get("ordered_qty")),
        flt(so_item.get("work_order_qty")),
    )


def _row_unchanged(so_item):
    """trans_items entry that keeps a Sales Order row exactly as it stands."""
    return {
        "docname": so_item.name,
        "item_code": so_item.item_code,
        "qty": flt(so_item.qty),
        "rate": flt(so_item.rate),
        "uom": so_item.uom,
        "conversion_factor": flt(so_item.conversion_factor),
        "delivery_date": str(so_item.delivery_date) if so_item.delivery_date else None,
    }


def _build_sales_order_updates(so_doc, invoiced):
    """Return (trans_items, untouched) for update_child_qty_rate.

    `untouched` names the rows that could not follow the invoice because another
    document already claims them; they are reported back rather than forced.
    """
    remaining = dict(invoiced)
    trans_items = []
    untouched = []

    for so_item in so_doc.items:
        match = remaining.pop((so_item.item_code, so_item.uom), None)
        if match is None:
            # Same item billed under a different UOM: update this row to the sold
            # UOM instead of deleting it and adding a near-identical one.
            alt_key = next((k for k in remaining if k[0] == so_item.item_code), None)
            if alt_key:
                match = remaining.pop(alt_key)

        committed = _committed_qty(so_item)

        if match is None:
            # Not sold at all: drop the row by leaving it out of trans_items,
            # unless another document already depends on it.
            if committed or flt(so_item.billed_amt):
                trans_items.append(_row_unchanged(so_item))
                untouched.append(so_item.item_code)
            continue

        qty = flt(match["qty"])
        rate = flt(match["rate"])

        # ERPNext throws on qty below what is delivered/produced, and on an amount
        # below what is already billed. Keep the row as it is in either case.
        if qty < committed or (
            rate > 0 and flt(so_item.billed_amt) > flt(qty * rate)
        ):
            trans_items.append(_row_unchanged(so_item))
            untouched.append(so_item.item_code)
            continue

        trans_items.append(
            {
                "docname": so_item.name,
                "item_code": so_item.item_code,
                "qty": qty,
                "rate": rate,
                "uom": match["uom"] or so_item.uom,
                "conversion_factor": match["conversion_factor"]
                or flt(so_item.conversion_factor),
                "delivery_date": str(so_item.delivery_date)
                if so_item.delivery_date
                else None,
            }
        )

    # Sold at the till but never reserved: these become new Sales Order rows.
    for match in remaining.values():
        trans_items.append(
            {
                "item_code": match["item_code"],
                "qty": flt(match["qty"]),
                "rate": flt(match["rate"]),
                "uom": match["uom"],
                "conversion_factor": match["conversion_factor"],
                "delivery_date": str(so_doc.delivery_date)
                if so_doc.delivery_date
                else None,
            }
        )

    return trans_items, untouched


def sync_sales_order_items(sales_order, invoice_items):
    """Make the Sales Order's items match the invoice the party is being closed with.

    Never raises: a Sales Order that cannot be reconciled must not stop the cashier
    from taking the money. The outcome is returned (and logged) so the mismatch is
    visible instead of silent.
    """
    from erpnext.controllers.accounts_controller import update_child_qty_rate

    invoiced = _invoiced_item_totals(invoice_items)
    if not invoiced:
        return {"updated": False, "reason": "no billable items on the invoice"}

    so_doc = frappe.get_doc("Sales Order", sales_order)
    if not so_doc.docstatus.is_submitted():
        # Update Items only applies to a submitted order.
        return {"updated": False, "reason": "Sales Order is not submitted"}

    trans_items, untouched = _build_sales_order_updates(so_doc, invoiced)
    if not trans_items:
        # A Sales Order cannot end up with no items at all.
        return {"updated": False, "reason": "update would leave the Sales Order empty"}

    try:
        update_child_qty_rate("Sales Order", json.dumps(trans_items), sales_order)
    except Exception:
        frappe.log_error(
            title="Party close: Sales Order items not updated",
            message=f"Sales Order: {sales_order}\n\n{frappe.get_traceback()}",
        )
        return {"updated": False, "reason": "update failed", "untouched_items": untouched}

    return {"updated": True, "rows": len(trans_items), "untouched_items": untouched}


def _mark_sales_order_executed(sales_order):
    """Set pos_status = "Executed" through a full document save.

    A save (not db.set_value) is required so the Sales Order's on_update_after_submit
    hooks fire: loyalty_engine issues the birthday voucher / stages birthday points,
    and ecs_vim creates the party coupon. This matches the legacy POS flow.
    If the save fails, the status is still written directly so the reservation
    closes, and the failure is logged for follow-up.
    """
    frappe.db.savepoint("mark_so_executed")
    try:
        so_doc = frappe.get_doc("Sales Order", sales_order)
        so_doc.pos_status = "Executed"
        so_doc.save(ignore_permissions=True)
    except Exception:
        frappe.db.rollback(save_point="mark_so_executed")
        frappe.log_error(
            title="Party close: Sales Order save failed (rewards not triggered)",
            message=f"Sales Order: {sales_order}\n\n{frappe.get_traceback()}",
        )
        frappe.db.set_value("Sales Order", sales_order, "pos_status", "Executed")


def _cart_gross_total(invoice_data):
    """What the closing invoice bills before the deposit line (VAT-inclusive rates).

    Sum of the cart lines less any invoice-level discount, floored at zero.
    """
    gross = sum(
        flt(item.get("qty")) * flt(item.get("rate")) for item in invoice_data.get("items") or []
    )
    gross -= flt(invoice_data.get("discount_amount"))
    return max(flt(gross, 2), 0.0)


@frappe.whitelist()
def close_party_reservation(sales_order, invoice_data, data=None, pos_profile=None):
    """Close a reserved party: bill the full party and net out the deposits paid.

    Instead of reversing each deposit invoice and reallocating credit (which is fragile),
    the full party invoice carries a single NEGATIVE "Party Deposit" line equal to the
    total deposit already paid. So:
        net invoice total = full - total_deposit   (the customer pays this now)
    and the deposit-item revenue cancels out across the deposit invoices (+) and this
    invoice (-), leaving exactly the party's real revenue. No returns, no credit JEs.

    Args:
        sales_order: the reserved Sales Order (pos_status="Open").
        invoice_data: the draft-invoice input (same dict the cart builds) for the full
                      party invoice; the cashier's payments collect (full - deposit).
        data: extra submit data (change_amount, write_off_amount, customer_credit_dict).
        pos_profile: active POS Profile.
    """
    invoice_data = json.loads(invoice_data) if isinstance(invoice_data, str) else invoice_data
    data = json.loads(data) if isinstance(data, str) else (data or {})

    if not frappe.db.exists("Sales Order", sales_order):
        frappe.throw(_("Sales Order {0} not found").format(sales_order))

    profile = pos_profile or invoice_data.get("pos_profile")

    # Only net deposits that haven't already been reversed (avoids double-netting
    # when an earlier attempt left an uncancellable credit note).
    total_deposit = _net_unreversed_deposit(sales_order)

    # Build the full party invoice; link each real line back to the SO.
    invoice_data["pos_profile"] = profile
    invoice_data.setdefault("is_pos", 1)
    for item in invoice_data.get("items", []):
        item.setdefault("sales_order", sales_order)

    # Bring the reservation in line with what is actually being billed (the cashier
    # may have changed quantities, dropped lines or added items at the till). This
    # has to happen before the invoice is submitted, while no billed amount on the
    # Sales Order rows blocks the change yet.
    so_update = sync_sales_order_items(sales_order, invoice_data.get("items"))

    # Net out the deposits already paid with one negative deposit line — but never
    # more than the bill itself. Customers often pay a deposit equal to (or above)
    # the final party price; netting the whole deposit would push the invoice below
    # zero and ERPNext rejects it ("Grand Total must be >= 0"). Prices are VAT
    # inclusive, so the cart's own line amounts are what the customer is billed.
    applied_deposit = min(total_deposit, _cart_gross_total(invoice_data))
    if applied_deposit > 0:
        invoice_data.setdefault("items", []).append(
            {
                "item_code": _get_or_create_deposit_item(),
                "item_name": "Party Deposit (paid)",
                "qty": 1,
                "rate": -applied_deposit,
                "sales_order": sales_order,
            }
        )

    draft = update_invoice(invoice_data)
    invoice_data["name"] = draft.get("name")
    full_result = submit_invoice(invoice=invoice_data, data=data)

    # Mark the reservation as executed so it drops out of the open list.
    _mark_sales_order_executed(sales_order)
    frappe.db.commit()

    return {
        "sales_order": sales_order,
        "sales_order_update": so_update,
        "total_deposit": total_deposit,
        "applied_deposit": applied_deposit,
        # Deposit paid beyond the bill: not netted here, it stays on the deposit
        # invoice(s) (refund it separately if the customer is owed it).
        "excess_deposit": flt(total_deposit - applied_deposit, 2),
        "full_invoice": full_result,
    }
