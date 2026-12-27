# -*- coding: utf-8 -*-
# Copyright (c) 2025, BrainWise and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import json
import time
import frappe
from frappe import _
from frappe.query_builder import Order
from frappe.utils import flt, cint, nowdate, nowtime, get_datetime, cstr, strip_html
from erpnext.stock.doctype.batch.batch import get_batch_qty, get_batch_no
from erpnext.accounts.doctype.sales_invoice.sales_invoice import get_bank_cash_account


# ==========================================
# Constants for field names (avoid typos and enable refactoring)
# ==========================================
FIELD_IS_RATE_MANUALLY_EDITED = "is_rate_manually_edited"
FIELD_ORIGINAL_RATE = "original_rate"
FIELD_PRICE_LIST_RATE = "price_list_rate"
FIELD_RATE = "rate"
FIELD_ITEM_CODE = "item_code"
FIELD_DISCOUNT_PERCENTAGE = "discount_percentage"
FIELD_ALLOW_USER_TO_EDIT_RATE = "allow_user_to_edit_rate"
FIELD_MAX_DISCOUNT_ALLOWED = "max_discount_allowed"
FIELD_DISABLE_ROUNDED_TOTAL = "disable_rounded_total"
FIELD_ALLOW_NEGATIVE_STOCK = "allow_negative_stock"

# Doctypes
DOCTYPE_SALES_INVOICE = "Sales Invoice"
DOCTYPE_POS_SETTINGS = "POS Next Settings"
DOCTYPE_POS_PROFILE = "POS Profile"
DOCTYPE_COMMENT = "Comment"


try:
    from erpnext.accounts.doctype.pricing_rule.pricing_rule import (
        apply_pricing_rule as erpnext_apply_pricing_rule,
    )
    from erpnext.accounts.doctype.pricing_rule.utils import (
        get_applied_pricing_rules as erpnext_get_applied_pricing_rules,
    )
except Exception:  # pragma: no cover - ERPNext not installed in some environments
    erpnext_apply_pricing_rule = None
    erpnext_get_applied_pricing_rules = None


# ==========================================
# Helper Functions
# ==========================================


def calculate_price_list_rate(item_rate, discount_pct, current_price_list_rate):
    """
    Calculate price_list_rate from discounted rate and discount percentage.

    Formula: rate = price_list_rate * (1 - discount_percentage/100)
    Reverse: price_list_rate = rate / (1 - discount_percentage/100)

    Args:
        item_rate: The current item rate (after discount)
        discount_pct: The discount percentage (0-100)
        current_price_list_rate: The existing price_list_rate if any

    Returns:
        float: The calculated price_list_rate
    """
    # Early exit: no discount applied
    if discount_pct <= 0 or discount_pct >= 100:
        return current_price_list_rate if current_price_list_rate else item_rate

    # Reverse-calculate price_list_rate from discounted rate
    if item_rate > 0:
        discount_multiplier = 1 - discount_pct / 100
        return item_rate / discount_multiplier

    return current_price_list_rate if current_price_list_rate else item_rate


def validate_manual_rate_edit(item, pos_profile=None, pos_settings_cache=None):
    """
    Validate manually edited item rates against POS Settings business rules.

    This function enforces:
    1. Rate must be positive
    2. Rate editing must be enabled in POS Settings
    3. Rate reduction must not exceed max_discount_allowed (if configured)

    Args:
        item: The item dict/object with rate information. Must contain:
            - is_rate_manually_edited: Flag indicating manual edit (1 or 0)
            - item_code: The item code for error messages
            - rate: The edited rate
            - original_rate or price_list_rate: The original catalog price
        pos_profile: POS Profile name for settings lookup. Required for manual edits.
        pos_settings_cache: Optional pre-fetched POS Settings dict to avoid repeated DB queries.
            Should contain: allow_user_to_edit_rate, max_discount_allowed

    Returns:
        dict with 'valid' boolean and 'message' string if invalid
    """
    is_manual_edit = cint(item.get(FIELD_IS_RATE_MANUALLY_EDITED) or 0)

    # Skip validation if not a manual edit
    if not is_manual_edit:
        return {"valid": True}

    item_code = item.get(FIELD_ITEM_CODE)
    item_rate = flt(item.get(FIELD_RATE) or 0)
    original_rate = flt(item.get(FIELD_ORIGINAL_RATE) or item.get(FIELD_PRICE_LIST_RATE) or 0)

    # Validate rate is not negative (zero is allowed, e.g. free items)
    if item_rate < 0:
        return {
            "valid": False,
            "message": _("Rate for item {0} cannot be negative").format(item_code)
        }

    # POS Profile is required for manual rate edit validation
    if not pos_profile:
        return {
            "valid": False,
            "message": _("POS Profile is required to validate rate edit for item {0}").format(item_code)
        }

    # Use cached POS Settings if provided, otherwise fetch from DB
    pos_settings = pos_settings_cache
    if pos_settings is None:
        pos_settings = frappe.db.get_value(
            DOCTYPE_POS_SETTINGS,
            {"pos_profile": pos_profile},
            [FIELD_ALLOW_USER_TO_EDIT_RATE, FIELD_MAX_DISCOUNT_ALLOWED],
            as_dict=True
        )

    # Check if POS Settings exists
    if not pos_settings:
        return {
            "valid": False,
            "message": _("POS Settings not found for profile {0}. Cannot validate rate edit.").format(pos_profile)
        }

    # Check if rate editing is allowed (global setting OR item-level flag)
    global_rate_edit_allowed = cint(pos_settings.get(FIELD_ALLOW_USER_TO_EDIT_RATE))
    item_rate_edit_allowed = cint(
        frappe.db.get_value("Item", item_code, "custom_allow_rate_edit")
    ) if item_code else 0

    if not global_rate_edit_allowed and not item_rate_edit_allowed:
        return {
            "valid": False,
            "message": _("Rate editing is not allowed for item {0}").format(item_code)
        }

    # Validate against max discount if configured and rate is reduced
    max_discount = flt(pos_settings.get(FIELD_MAX_DISCOUNT_ALLOWED) or 0)
    if max_discount > 0 and original_rate > 0 and item_rate < original_rate:
        # Calculate effective discount percentage
        discount_pct = round(((original_rate - item_rate) / original_rate) * 100, 2)
        if discount_pct > max_discount:
            return {
                "valid": False,
                "message": _("Rate reduction for item {0} is {1}% which exceeds the maximum allowed discount of {2}%").format(
                    item_code, discount_pct, max_discount
                )
            }

    return {"valid": True}


def log_manual_rate_edit(item, invoice_name, user=None):
    """
    Create an audit log entry for manual rate edits.

    This function creates a Comment on the Sales Invoice documenting the rate change.
    It should only be called ONCE per item, after the invoice is successfully submitted.

    Args:
        item: The item dict/object with rate information. Must contain:
            - is_rate_manually_edited: Flag indicating manual edit (1 or 0)
            - item_code: The item code
            - rate: The new/edited rate
            - original_rate: The original price before edit (or price_list_rate as fallback)
        invoice_name: The Sales Invoice document name
        user: Optional user who made the edit (defaults to session user)

    Returns:
        None
    """
    # Only log if rate was manually edited
    if not cint(item.get(FIELD_IS_RATE_MANUALLY_EDITED)):
        return

    user = user or frappe.session.user
    item_code = item.get(FIELD_ITEM_CODE)
    original_rate = flt(item.get(FIELD_ORIGINAL_RATE) or item.get(FIELD_PRICE_LIST_RATE) or 0)
    new_rate = flt(item.get(FIELD_RATE) or 0)

    # Skip logging if rates are the same (no actual change)
    if original_rate == new_rate:
        return

    # Calculate discount/markup percentage for logging
    change_pct = 0
    change_type = "reduction"
    if original_rate > 0:
        change_pct = round(abs((original_rate - new_rate) / original_rate) * 100, 2)
        if new_rate > original_rate:
            change_type = "increase"

    # Create audit comment on the invoice
    frappe.get_doc({
        "doctype": DOCTYPE_COMMENT,
        "comment_type": "Comment",
        "reference_doctype": DOCTYPE_SALES_INVOICE,
        "reference_name": invoice_name,
        "content": _("Manual rate edit by {user}: Item {item_code} rate changed from {original} to {new} ({change_pct}% {change_type})").format(
            user=user,
            item_code=item_code,
            original=frappe.format_value(original_rate, {"fieldtype": "Currency"}),
            new=frappe.format_value(new_rate, {"fieldtype": "Currency"}),
            change_pct=change_pct,
            change_type=change_type
        )
    }).insert(ignore_permissions=True)


def standardize_pricing_rules(items):
    """
    Standardize pricing_rules field on invoice items.
    ERPNext expects a comma-separated string, but frontend/offline may send:
    - Python list: ["PRLE-0001", "PRLE-0002"]
    - JSON string: '["PRLE-0001"]' or '[\\n "PRLE-0001"\\n]'

    Args:
        items: List of item dicts to standardize (modified in place)
    """
    for item in items or []:
        pricing_rules = item.get("pricing_rules")
        if not pricing_rules:
            continue

        item["pricing_rules"] = _pricing_rule_to_string(pricing_rules)


def _pricing_rule_to_string(value):
    """
    Convert pricing_rules value to comma-separated string.
    Returns empty string if value is invalid/unparseable.
    """
    if not value:
        return ""

    # Already a list - join it
    if isinstance(value, list):
        return ",".join(str(r) for r in value if r)

    # Must be a string at this point
    if not isinstance(value, str):
        return ""

    stripped = value.strip()

    # Not JSON-like - return as-is (already a string like "PRLE-0001,PRLE-0002")
    if not stripped.startswith("["):
        return stripped

    # Try to parse JSON array
    try:
        parsed = json.loads(stripped)
        if isinstance(parsed, list):
            return ",".join(str(r) for r in parsed if r)
    except (json.JSONDecodeError, TypeError, ValueError):
        # Malformed JSON that looks like array - clear it to prevent issues
        frappe.log_error(
            title="Pricing Rules Normalization",
            message=f"Invalid pricing_rules JSON: {stripped[:100]}"
        )
        return ""

    return ""


def get_payment_account(mode_of_payment, company):
    """
    Get account for mode of payment.
    Tries multiple fallback methods to find a suitable account.

    Resolution is cached for the lifetime of the current request: the same
    (mode_of_payment, company) pair is commonly resolved more than once while
    processing a single POS invoice submission.
    """
    cache = getattr(frappe.local, "_pos_payment_account_cache", None)
    if cache is None:
        cache = frappe.local._pos_payment_account_cache = {}

    cache_key = (mode_of_payment, company)
    if cache_key in cache:
        return cache[cache_key]

    account_info = _resolve_payment_account(mode_of_payment, company)
    cache[cache_key] = account_info
    return account_info


def _resolve_payment_account(mode_of_payment, company):
    # Try 1: Mode of Payment Account table
    account = frappe.db.get_value(
        "Mode of Payment Account",
        {"parent": mode_of_payment, "company": company},
        "default_account",
    )
    if account:
        return {"account": account}

    # Try 2: POS Payment Method from POS Profile
    account = frappe.db.sql(
        """
		SELECT ppm.default_account
		FROM `tabPOS Payment Method` ppm
		INNER JOIN `tabPOS Profile` pp ON ppm.parent = pp.name
		WHERE ppm.mode_of_payment = %s
		AND pp.company = %s
		AND ppm.default_account IS NOT NULL
		LIMIT 1
	""",
        (mode_of_payment, company),
        as_dict=1,
    )

    if account and account[0].default_account:
        return {"account": account[0].default_account}

    # Try 3: Company default cash account (for cash payments)
    if "cash" in mode_of_payment.lower():
        account = frappe.get_value("Company", company, "default_cash_account")
        if account:
            return {"account": account}

    # Try 4: Company default bank account
    account = frappe.get_value("Company", company, "default_bank_account")
    if account:
        return {"account": account}

    # Try 5: Any Cash/Bank account for the company
    account = frappe.db.get_value(
        "Account",
        {"company": company, "account_type": ["in", ["Cash", "Bank"]], "is_group": 0},
        "name",
    )
    if account:
        return {"account": account}

    # No account found - throw error
    frappe.throw(
        _(
            "Please set default Cash or Bank account in Mode of Payment {0} or set default accounts in Company {1}"
        ).format(mode_of_payment, company),
        title=_("Missing Account"),
    )


def _reapply_payment_amounts(invoice_doc, original_payments, doctype="Sales Invoice"):
    """
    Re-apply frontend payment amounts after ERPNext's set_pos_fields resets them.

    ERPNext's set_pos_fields (called inside set_missing_values during save) clears
    the entire payments child table and re-populates it from the POS Profile with
    amount=0 (or outstanding_amount for the default method, which may be 0 at that
    point). This wipes the cashier's actual payment entries.

    This function restores the amounts by directly updating the DB rows after save,
    bypassing set_missing_values.

    The cashier can settle one invoice with several taps on the *same* method (pay
    25.00 on the card, then the 0.0015 remainder on the same card), and the POS
    sends one row per tap. So a mode of payment can appear more than once on both
    sides: sum the requested rows per mode instead of letting the last one win, and
    settle each mode's total on a single invoice row, zeroing its duplicates —
    writing the per-mode amount into every matching row would multiply the payment.
    """
    if not original_payments or doctype != DOCTYPE_SALES_INVOICE:
        return
    if invoice_doc.get("is_return"):
        return  # Return invoice payments are handled separately (negated amounts)

    payment_amount_map = {}
    for p in original_payments:
        mode = p.get("mode_of_payment")
        if not mode:
            continue
        payment_amount_map[mode] = payment_amount_map.get(mode, 0) + flt(
            p.get("amount") or 0
        )

    payment_amount_map = {m: a for m, a in payment_amount_map.items() if a > 0}
    if not payment_amount_map:
        return

    conversion_rate = flt(invoice_doc.get("conversion_rate")) or 1
    base_precision = invoice_doc.precision("base_paid_amount")

    settled_modes = set()
    total_paid = 0
    base_total_paid = 0
    for payment in invoice_doc.payments:
        mode = payment.mode_of_payment
        if mode in payment_amount_map:
            # First row for this mode carries the whole per-mode total; any further
            # duplicate row for the same mode is zeroed so it is not counted twice.
            amt = 0 if mode in settled_modes else payment_amount_map[mode]
            settled_modes.add(mode)
            base_amt = flt(amt * conversion_rate, base_precision)
            payment.db_set("amount", amt, update_modified=False)
            payment.db_set("base_amount", base_amt, update_modified=False)
            payment.amount = amt
            payment.base_amount = base_amt
        total_paid += flt(payment.amount)
        base_total_paid += flt(payment.base_amount or 0)

    if total_paid > 0:
        invoice_doc.db_set("paid_amount", total_paid, update_modified=False)
        invoice_doc.db_set("base_paid_amount", base_total_paid, update_modified=False)
        invoice_doc.paid_amount = total_paid
        invoice_doc.base_paid_amount = base_total_paid


# ==========================================
# Stock Validation Functions
# ==========================================


def _get_available_stock(item, bin_qty_map=None):
    """Return available stock qty for an item row.

    If `bin_qty_map` is supplied (built by `_collect_stock_errors` from one
    bulk query), non-batch lookups are served from it instead of issuing a
    per-item query. Behavior is identical either way.
    """
    warehouse = item.get("warehouse")
    batch_no = item.get("batch_no")
    item_code = item.get("item_code")

    if not item_code or not warehouse:
        return 0

    if batch_no:
        return get_batch_qty(batch_no, warehouse) or 0

    if bin_qty_map is not None:
        return bin_qty_map.get((item_code, warehouse), 0)

    # Get stock from Bin
    bin_qty = frappe.db.get_value(
        "Bin", {"item_code": item_code, "warehouse": warehouse}, "actual_qty"
    )
    return flt(bin_qty) or 0


def _collect_stock_errors(items):
    """Return list of items exceeding available stock."""
    # Bulk-fetch Bin quantities for all non-batch lines in one query instead of
    # one query per cart line. Batch items still resolve individually via
    # get_batch_qty (batch-specific logic, left untouched).
    bin_keys = {
        (d.get("item_code"), d.get("warehouse"))
        for d in items
        if d.get("item_code")
        and d.get("warehouse")
        and not d.get("batch_no")
        and flt(d.get("qty")) >= 0
    }

    bin_qty_map = {}
    if bin_keys:
        item_codes = list({k[0] for k in bin_keys})
        warehouses = list({k[1] for k in bin_keys})
        for row in frappe.get_all(
            "Bin",
            filters={
                "item_code": ["in", item_codes],
                "warehouse": ["in", warehouses],
            },
            fields=["item_code", "warehouse", "actual_qty"],
        ):
            bin_qty_map[(row.item_code, row.warehouse)] = flt(row.actual_qty)

    errors = []
    for d in items:
        if flt(d.get("qty")) < 0:
            continue

        available = _get_available_stock(d, bin_qty_map)
        requested = flt(
            d.get("stock_qty")
            or (flt(d.get("qty")) * flt(d.get("conversion_factor") or 1))
        )

        if requested > available:
            errors.append(
                {
                    "item_code": d.get("item_code"),
                    "warehouse": d.get("warehouse"),
                    "requested_qty": requested,
                    "available_qty": available,
                }
            )

    return errors


def _should_block(pos_profile):
    """Check if sale should be blocked for insufficient stock."""
    # First check global ERPNext Stock Settings
    allow_negative = cint(
        frappe.db.get_single_value("Stock Settings", "allow_negative_stock") or 0
    )
    if allow_negative:
        return False

    # Check POS Settings for the specific profile
    if pos_profile:
        # Check if POS Settings allows negative stock
        pos_settings_allow_negative = cint(
            frappe.db.get_value(
                "POS Next Settings",
                {"pos_profile": pos_profile},
                "allow_negative_stock"
            ) or 0
        )
        if pos_settings_allow_negative:
            return False

        # Try to get custom field (may not exist in vanilla ERPNext)
        block_sale = cint(
            frappe.db.get_value(
                "POS Profile", pos_profile, "posa_block_sale_beyond_available_qty"
            )
            or 1
        )
        return bool(block_sale)

    # Default to blocking if no profile specified
    return True


def _draft_on_insufficient_stock(pos_profile):
    """True if this POS Profile is configured to hold sales as a draft (backorder)
    when stock is insufficient, instead of blocking checkout."""
    if not pos_profile:
        return False
    return bool(
        cint(
            frappe.db.get_value(
                "POS Next Settings",
                {"pos_profile": pos_profile},
                "custom_draft_on_insufficient_stock",
            )
            or 0
        )
    )


def _error_reason(error):
    """Plain-text reason for a failed submit, as shown on the Pending Stock page."""
    reason = strip_html(cstr(error)).strip()
    return reason or error.__class__.__name__


def _hold_as_pending_stock(doctype, invoice_name, error):
    """Flag a still-draft Sales Invoice as pending stock and record why its
    submit failed. Returns the reason if the draft was held, else None.

    The caller must have rolled back the failed transaction first; this
    commits so the hold survives the request/job that raised.
    """
    if doctype != "Sales Invoice" or not invoice_name:
        return None
    if frappe.db.get_value(doctype, invoice_name, "docstatus") != 0:
        return None

    reason = _error_reason(error)
    values = {"posa_pending_stock": 1}
    if frappe.db.has_column(doctype, "posa_pending_stock_reason"):
        values["posa_pending_stock_reason"] = reason
    frappe.db.set_value(doctype, invoice_name, values, update_modified=False)
    frappe.db.commit()
    return reason


def _validate_stock_on_invoice(invoice_doc):
    """Validate stock availability before submission."""
    if invoice_doc.doctype == "Sales Invoice" and not cint(
        getattr(invoice_doc, "update_stock", 0)
    ):
        return

    # Collect all stock items to check
    items_to_check = [d.as_dict() for d in invoice_doc.items if d.get("is_stock_item")]

    # Include packed items if present
    if hasattr(invoice_doc, "packed_items"):
        items_to_check.extend([d.as_dict() for d in invoice_doc.packed_items])

    # Check for stock errors
    errors = _collect_stock_errors(items_to_check)

    # Throw error if stock insufficient and blocking is enabled
    if errors and _should_block(invoice_doc.pos_profile):
        frappe.throw(frappe.as_json({"errors": errors}), frappe.ValidationError)


def _auto_set_return_batches(invoice_doc):
    """Assign batch numbers for return invoices without a source invoice.

    When an item requires a batch number, this function allocates the first
    available batch in FIFO order. If no batches exist in the selected
    warehouse, an informative error is raised.
    """
    if not invoice_doc.get("is_return") or invoice_doc.get("return_against"):
        return

    for d in invoice_doc.items:
        if not d.get("item_code") or not d.get("warehouse"):
            continue

        has_batch = frappe.db.get_value("Item", d.item_code, "has_batch_no")
        if has_batch and not d.get("batch_no"):
            batch_list = (
                get_batch_qty(item_code=d.item_code, warehouse=d.warehouse) or []
            )
            batch_list = [b for b in batch_list if flt(b.get("qty")) > 0]

            if batch_list:
                # FIFO: batches are already sorted by posting/expiry in ERPNext
                d.batch_no = batch_list[0].get("batch_no")
            else:
                frappe.throw(
                    _("No batches available in {0} for {1}.").format(
                        d.warehouse, d.item_code
                    )
                )


# ==========================================
# Validation Functions
# ==========================================


@frappe.whitelist()
def validate_cart_items(items, pos_profile=None):
    """Validate cart items for available stock.

    Returns a list of item dicts where requested quantity exceeds availability.
    This can be used on the front-end for pre-submission checks.
    """
    if isinstance(items, str):
        items = json.loads(items)

    if pos_profile and not frappe.db.exists("POS Profile", pos_profile):
        pos_profile = None

    if not _should_block(pos_profile):
        return []

    errors = _collect_stock_errors(items)
    if not errors:
        return []

    return errors


@frappe.whitelist()
def validate_return_items(original_invoice_name, return_items, doctype="Sales Invoice"):
    """Ensure that return items do not exceed the quantity from the original invoice.
    Also validates return time frame based on POS Settings.

    Uses query builder for parameterized queries. Fetches invoice details, original
    item quantities, and already-returned quantities in 3 queries total.
    """
    from frappe.utils import date_diff, getdate
    from frappe.query_builder.functions import Sum, Abs

    if isinstance(return_items, str):
        return_items = json.loads(return_items)

    # Fetch invoice pos_profile and posting_date for validation
    si = frappe.qb.DocType(doctype)
    invoice_data = (
        frappe.qb.from_(si)
        .select(si.pos_profile, si.posting_date)
        .where(si.name == original_invoice_name)
    ).run(as_dict=True)

    if not invoice_data:
        return {"valid": False, "message": _("Invoice {0} not found").format(original_invoice_name)}

    invoice_info = invoice_data[0]

    # Check return validity period from POS Settings
    if invoice_info.pos_profile:
        return_validity_days = cint(
            frappe.db.get_value(
                "POS Next Settings",
                {"pos_profile": invoice_info.pos_profile},
                "return_validity_days"
            ) or 0
        )

        if return_validity_days > 0:
            days_since_invoice = date_diff(getdate(nowdate()), getdate(invoice_info.posting_date))
            if days_since_invoice > return_validity_days:
                return {
                    "valid": False,
                    "message": _(
                        "Return period has expired. Invoice {0} was created {1} days ago. "
                        "Returns are only allowed within {2} days of purchase."
                    ).format(original_invoice_name, days_since_invoice, return_validity_days),
                }

    # Aggregate original item quantities by item_code
    si_item = frappe.qb.DocType(f"{doctype} Item")
    original_items = (
        frappe.qb.from_(si_item)
        .select(si_item.item_code, Sum(si_item.qty).as_("total_qty"))
        .where(si_item.parent == original_invoice_name)
        .groupby(si_item.item_code)
    ).run(as_dict=True)

    original_item_qty = {item.item_code: flt(item.total_qty) for item in original_items}

    # Aggregate quantities already returned from previous return invoices
    ret_si = frappe.qb.DocType(doctype)
    ret_item = frappe.qb.DocType(f"{doctype} Item")

    returned_qty_data = (
        frappe.qb.from_(ret_si)
        .inner_join(ret_item).on(ret_item.parent == ret_si.name)
        .select(ret_item.item_code, Sum(Abs(ret_item.qty)).as_("returned_qty"))
        .where(
            (ret_si.return_against == original_invoice_name)
            & (ret_si.docstatus == 1)
            & (ret_si.is_return == 1)
        )
        .groupby(ret_item.item_code)
    ).run(as_dict=True)

    # Subtract returned quantities
    for row in returned_qty_data:
        if row.item_code in original_item_qty:
            original_item_qty[row.item_code] -= flt(row.returned_qty)

    # Validate new return items
    for item in return_items:
        item_code = item.get("item_code")
        return_qty = abs(flt(item.get("qty", 0)))
        remaining = original_item_qty.get(item_code, 0)
        if return_qty > remaining:
            return {
                "valid": False,
                "message": _(
                    "You are trying to return more quantity for item {0} than was sold."
                ).format(item_code),
            }

    return {"valid": True}


# ==========================================
# Invoice Management (Two-Step Flow)
# ==========================================


def _route_default_customer_items_to_sales_order(data):
    """An item with its own default customer (Item.custom_customer_default) must be
    sold as a Sales Order for that customer, never as a Sales Invoice.

    The cart enforces this in the browser, but a cashier on a stale cached bundle,
    a cart line from an item cache that predates the field, or an offline sale can
    still send doctype "Sales Invoice". Enforce it here so every path is covered.
    Mutates `data` in place (callers reuse the dict after update_invoice).
    """
    if data.get("doctype", "Sales Invoice") != "Sales Invoice":
        return
    # Returns, existing drafts and invoices billing a Sales Order stay as they are.
    if data.get("is_return") or data.get("name"):
        return
    items = data.get("items") or []
    if any(item.get("sales_order") for item in items):
        return

    item_codes = [item.get("item_code") for item in items if item.get("item_code")]
    if not item_codes:
        return
    defaults = dict(
        frappe.get_all(
            "Item",
            filters={"name": ["in", item_codes], "custom_customer_default": ["is", "set"]},
            fields=["name", "custom_customer_default"],
            as_list=True,
        )
    )
    item_customer = next((defaults[code] for code in item_codes if code in defaults), None)
    if not item_customer:
        return

    data["doctype"] = "Sales Order"
    data["customer"] = item_customer
    if not data.get("delivery_date"):
        data["delivery_date"] = nowdate()


@frappe.whitelist()
def update_invoice(data):
    """Create or update invoice draft (Step 1)."""
    try:
        data = json.loads(data) if isinstance(data, str) else data
        _route_default_customer_items_to_sales_order(data)

        pos_profile = data.get("pos_profile")
        doctype = data.get("doctype", "Sales Invoice")

        # Ensure the document type is set
        data.setdefault("doctype", doctype)

        # Normalize pricing_rules before document creation
        standardize_pricing_rules(data.get("items"))

        # Create or update invoice
        if data.get("name"):
            invoice_doc = frappe.get_doc(doctype, data.get("name"))
            invoice_doc.update(data)
        else:
            invoice_doc = frappe.get_doc(data)

        pos_profile_doc = None
        if pos_profile:
            try:
                pos_profile_doc = frappe.get_cached_doc("POS Profile", pos_profile)
            except Exception:
                frappe.throw(_("Unable to load POS Profile {0}").format(pos_profile))

            invoice_doc.pos_profile = pos_profile

            if pos_profile_doc:
                if pos_profile_doc.company and not invoice_doc.get("company"):
                    invoice_doc.company = pos_profile_doc.company
                if pos_profile_doc.currency and not invoice_doc.get("currency"):
                    invoice_doc.currency = pos_profile_doc.currency

                # Copy accounting dimensions from POS Profile.
                # NOTE: Sales Invoice.branch links to "Dimension Branch" (Property Setter),
                # while Sales Invoice Item.branch links to the standard "Branch" doctype.
                if pos_profile_doc.get("dimension_branch"):
                    invoice_doc.branch = pos_profile_doc.dimension_branch
                if hasattr(pos_profile_doc, "branch") and pos_profile_doc.branch:
                    # Set the (standard Branch) dimension on all items for GL entries
                    for item in invoice_doc.get("items", []):
                        item.branch = pos_profile_doc.branch

        company = invoice_doc.get("company") or (
            pos_profile_doc.company if pos_profile_doc else None
        )

        if company and invoice_doc.get("payments") and doctype == "Sales Invoice":
            for payment in invoice_doc.payments:
                mode_of_payment = payment.get("mode_of_payment")
                if mode_of_payment and not payment.get("account"):
                    try:
                        account_info = get_payment_account(
                            mode_of_payment, company
                        )
                        if account_info:
                            payment.update({"account": account_info.get("account")})
                    except Exception as e:
                        frappe.log_error(
                            title="Payment Account Lookup",
                            message=f"Failed to get payment account for {mode_of_payment}: {e}"
                        )

        # Validate return items if this is a return invoice
        if (data.get("is_return") or invoice_doc.get("is_return")) and invoice_doc.get(
            "return_against"
        ):
            validation = validate_return_items(
                invoice_doc.return_against,
                [d.as_dict() for d in invoice_doc.items],
                doctype=invoice_doc.doctype,
            )
            if not validation.get("valid"):
                frappe.throw(validation.get("message"))

        # Ensure customer exists
        customer_name = invoice_doc.get("customer")
        if customer_name and not frappe.db.exists("Customer", customer_name):
            try:
                cust = frappe.get_doc(
                    {
                        "doctype": "Customer",
                        "customer_name": customer_name,
                        "customer_group": "All Customer Groups",
                        "territory": "All Territories",
                        "customer_type": "Individual",
                    }
                )
                cust.flags.ignore_permissions = True
                cust.insert()
                invoice_doc.customer = cust.name
                invoice_doc.customer_name = cust.customer_name
            except Exception as e:
                frappe.log_error(
                    title="POS Auto-create Customer Error",
                    message=f"Failed to create customer {customer_name}: {e}"
                )

        # Disable automatic pricing rules (we handle discounts manually from POS)
        invoice_doc.ignore_pricing_rule = 1
        invoice_doc.flags.ignore_pricing_rule = True

        # ========================================================================
        # OPTIMIZATION: Cache POS Settings to avoid repeated DB queries
        # Fetch all needed settings in a single query at the start
        # ========================================================================
        pos_settings_cache = None
        if pos_profile:
            pos_settings_cache = frappe.db.get_value(
                DOCTYPE_POS_SETTINGS,
                {"pos_profile": pos_profile},
                [
                    FIELD_ALLOW_USER_TO_EDIT_RATE,
                    FIELD_MAX_DISCOUNT_ALLOWED,
                    FIELD_ALLOW_NEGATIVE_STOCK
                ],
                as_dict=True
            )
            # disable_rounded_total is on POS Profile, not POS Settings
            pos_profile_rounded = frappe.db.get_value(
                DOCTYPE_POS_PROFILE,
                pos_profile,
                FIELD_DISABLE_ROUNDED_TOTAL
            )
            if pos_settings_cache:
                pos_settings_cache[FIELD_DISABLE_ROUNDED_TOTAL] = pos_profile_rounded
            else:
                pos_settings_cache = {FIELD_DISABLE_ROUNDED_TOTAL: pos_profile_rounded}

        # ========================================================================
        # DISCOUNT CALCULATION - CRITICAL LOGIC
        # ========================================================================
        # Frontend sends: rate (discounted), price_list_rate (original), discount_percentage
        # Priority: Trust frontend's price_list_rate if provided (avoids rounding errors)
        # Fallback: Reverse-calculate price_list_rate from rate and discount_percentage
        #
        # Formula: rate = price_list_rate * (1 - discount_percentage/100)
        # Reverse: price_list_rate = rate / (1 - discount_percentage/100)
        # ========================================================================
        for item in invoice_doc.get("items", []):
            item_rate = flt(item.rate or 0)
            discount_pct = flt(item.discount_percentage or 0)
            frontend_price_list_rate = flt(item.get("price_list_rate") or 0)
            is_manual_edit = cint(item.get(FIELD_IS_RATE_MANUALLY_EDITED) or 0)

            if is_manual_edit:
                # MANUAL RATE EDIT: preserve original price_list_rate for audit
                original_rate = flt(item.get(FIELD_ORIGINAL_RATE) or item.get(FIELD_PRICE_LIST_RATE) or 0)
                if original_rate > 0:
                    item.price_list_rate = original_rate

                # ERPNext's core calculate_item_values() treats rate == 0 as "not yet
                # computed" (Python falsy) and recalculates it from
                # price_list_rate * (1 - discount_percentage/100) whenever price_list_rate
                # is set, silently clobbering a legitimate manual rate of 0 (e.g. a free
                # item) back to the price-list rate. Set discount_percentage to match the
                # manual rate so that recalculation reproduces the same value instead of
                # overwriting it (100% discount for rate=0 hits ERPNext's own
                # discount_percentage == 100 -> rate = 0.0 branch first).
                if item.price_list_rate:
                    item.discount_percentage = flt(
                        (1 - (item_rate / item.price_list_rate)) * 100,
                        item.precision("discount_percentage"),
                    )

                # Validate manual rate edit against business rules (uses cached settings)
                validation = validate_manual_rate_edit(item, pos_profile, pos_settings_cache)
                if not validation.get("valid"):
                    frappe.throw(validation.get("message"))
            else:
                # NORMAL FLOW: Trust frontend's price_list_rate if provided and valid
                if frontend_price_list_rate > 0:
                    item.price_list_rate = frontend_price_list_rate
                # Fallback: reverse-calculate if discount exists but no price_list_rate
                elif discount_pct > 0 and discount_pct < 100 and item_rate > 0:
                    item.price_list_rate = calculate_price_list_rate(
                        item_rate, discount_pct, frontend_price_list_rate
                    )
                else:
                    # No discount or price_list_rate - use rate as is
                    item.price_list_rate = item_rate

                # Ensure price_list_rate is never less than rate (data integrity)
                if flt(item.price_list_rate) < item_rate:
                    item.price_list_rate = item_rate

            # IMPORTANT: Keep the rate from frontend (do NOT set to 0)
            # ERPNext will recalculate if needed, but preserving frontend rate
            # prevents rounding issues and ensures UI matches invoice

            # Convert pricing_rules from list to comma-separated string
            # ERPNext expects pricing_rules as a string, not a list
            pricing_rules = item.get("pricing_rules")
            if pricing_rules:
                if isinstance(pricing_rules, list):
                    item.pricing_rules = ",".join(str(r) for r in pricing_rules)
                elif isinstance(pricing_rules, str) and pricing_rules.startswith("["):
                    # Handle JSON string representation of list
                    try:
                        rules_list = json.loads(pricing_rules)
                        if isinstance(rules_list, list):
                            item.pricing_rules = ",".join(str(r) for r in rules_list)
                    except (json.JSONDecodeError, TypeError):
                        # Keep original value - malformed JSON will be handled by standardize_pricing_rules
                        item.pricing_rules = ""

        # Set invoice flags BEFORE calculations
        if doctype == "Sales Invoice":
            invoice_doc.is_pos = 1
            invoice_doc.update_stock = 1
            if not pos_profile:
                # No POS Profile given (e.g. a deposit invoice created from the
                # Sales Order desk form) — don't let ERPNext's set_pos_fields()
                # silently assign one of its own during set_missing_values().
                invoice_doc.flags.ignore_pos_profile = True

        # ========================================================================
        # ROUNDING CONFIGURATION
        # ========================================================================
        # Load rounding preference from POS Settings (use cached value)
        # When disabled (0): ERPNext rounds to nearest whole number
        # When enabled (1): Shows exact amount without rounding
        # ========================================================================
        disable_rounded = 1  # Default: disable rounding for POS (show exact amounts)

        if pos_settings_cache and pos_settings_cache.get(FIELD_DISABLE_ROUNDED_TOTAL) is not None:
            disable_rounded = cint(pos_settings_cache.get(FIELD_DISABLE_ROUNDED_TOTAL))

        invoice_doc.disable_rounded_total = disable_rounded

        # Populate missing fields (company, currency, accounts, etc.)
        invoice_doc.set_missing_values()

        # Point the additional discount at the base the POS computed it from.
        # Must run after set_missing_values() (which resets apply_discount_on
        # from the POS Profile) and before the totals are calculated.
        _align_additional_discount_base(invoice_doc)

        # Calculate totals and apply discounts (with rounding disabled)
        invoice_doc.calculate_taxes_and_totals()
        if invoice_doc.grand_total is None:
            invoice_doc.grand_total = 0.0
        if invoice_doc.base_grand_total is None:
            invoice_doc.base_grand_total = 0.0

        # A ~100% discount combined with an inclusive tax can leave a tiny
        # negative grand_total (rounding in ERPNext's inclusive-tax
        # reconciliation). This first pass catches the common case, but
        # core reruns set_missing_values(for_validate=True) + calculate_
        # taxes_and_totals() again inside save()'s own validate(), which can
        # shift the rounding again after this point — see
        # _save_with_grand_total_correction below for the safety net that
        # actually fixes this at submit-time.
        grand_total_rounding_tolerance = 0.05
        for _attempt in range(3):  # not `_`: that would shadow the translate function
            if flt(invoice_doc.grand_total) >= 0:
                break
            shortfall = abs(flt(invoice_doc.grand_total))
            if shortfall > grand_total_rounding_tolerance:
                break  # not a rounding artifact; let normal validation surface it
            invoice_doc.discount_amount = flt(
                max(0, flt(invoice_doc.discount_amount) - shortfall),
                invoice_doc.precision("discount_amount"),
            )
            invoice_doc.additional_discount_percentage = 0
            invoice_doc.calculate_taxes_and_totals()

        if invoice_doc.grand_total is None:
            invoice_doc.grand_total = 0.0
        if invoice_doc.base_grand_total is None:
            invoice_doc.base_grand_total = 0.0

        # Set accounts for payment methods before saving
        for payment in invoice_doc.payments:
            mode_of_payment = payment.get("mode_of_payment")
            if mode_of_payment and not payment.get("account"):
                try:
                    account_info = get_payment_account(
                        mode_of_payment, invoice_doc.company
                    )
                    if account_info:
                        payment.update({"account": account_info.get("account")})
                except Exception as e:
                    frappe.log_error(
                        title="Payment Account Lookup",
                        message=f"Failed to get payment account for {mode_of_payment}: {e}"
                    )

        # For return invoices, ensure payments are negative
        if invoice_doc.get("is_return"):
            # Return handling is primarily for Sales Invoice
            if doctype == "Sales Invoice" and invoice_doc.get("payments"):
                for payment in invoice_doc.payments:
                    payment.amount = -abs(payment.amount)
                    if payment.base_amount:
                        payment.base_amount = -abs(payment.base_amount)

                invoice_doc.paid_amount = flt(sum(p.amount for p in invoice_doc.payments))
                invoice_doc.base_paid_amount = flt(
                    sum(p.base_amount or 0 for p in invoice_doc.payments)
                )

        # Validate and track POS Coupon if coupon_code is provided
        coupon_code = data.get("coupon_code")
        if coupon_code:
            # Validate POS Coupon exists and is valid
            if frappe.db.table_exists("POS Coupon"):
                from ecs_posnext.pos_next.doctype.pos_coupon.pos_coupon import check_coupon_code

                coupon_result = check_coupon_code(
                    coupon_code,
                    customer=invoice_doc.customer,
                    company=invoice_doc.company
                )

                if not coupon_result or not coupon_result.get("valid"):
                    error_msg = coupon_result.get("msg", "Invalid coupon code") if coupon_result else "Invalid coupon code"
                    frappe.throw(_(error_msg))

                # Store coupon code on invoice for tracking
                invoice_doc.coupon_code = coupon_code

                # The frontend computes discount_amount against the coupon's own
                # apply_on base (Grand Total = tax-inclusive price, matching what the
                # cashier/customer sees). The POS Profile's apply_discount_on can be
                # set to "Net Total" independently (most profiles are), which would
                # instead apply that same flat amount against the smaller pre-tax
                # net_total — overshooting by the tax portion and driving the invoice
                # into a real negative grand_total, not just a rounding artifact.
                # Force the invoice to use the coupon's own base so the two agree.
                coupon_doc = coupon_result.get("coupon")
                if coupon_doc and coupon_doc.get("apply_on"):
                    invoice_doc.apply_discount_on = coupon_doc.apply_on

                from ecs_posnext.pos_next.doctype.pos_coupon.pos_coupon import validate_gift_card_balance
                validate_gift_card_balance(coupon_doc, invoice_doc.discount_amount)

        if not invoice_doc.get("items"):
            frappe.throw(_("Cannot save invoice with no items"))

        # Save as draft
        invoice_doc.flags.ignore_permissions = True
        frappe.flags.ignore_account_permission = True
        invoice_doc.docstatus = 0
        _save_with_grand_total_correction(invoice_doc)

        # Re-apply payment amounts after save.
        # ERPNext's set_pos_fields (called inside save → set_missing_values) clears
        # the payments table and re-populates it from the POS Profile with amount=0,
        # wiping the cashier's actual entries. Restore them now via direct DB update.
        _reapply_payment_amounts(invoice_doc, data.get("payments"), doctype)

        return invoice_doc.as_dict()
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Update Invoice Error")
        raise


PENDING_TIMEOUT_MINUTES = 5  # Pending records older than this are considered stale
MIN_DRAFT_CLEANUP_AGE_HOURS = 6  # cleanup_old_drafts refuses to run below this age


def _is_pending_expired(modified_time):
    """Check if a pending record has expired based on modified time."""
    if not modified_time:
        return True  # No timestamp means treat as expired
    age_minutes = (frappe.utils.now_datetime() - modified_time).total_seconds() / 60
    return age_minutes > PENDING_TIMEOUT_MINUTES


def _reuse_sync_record(sync_record_name):
    """Reset an existing sync record to Pending status for retry."""
    sync_doc = frappe.get_doc("Offline Invoice Sync", sync_record_name)
    sync_doc.status = "Pending"
    sync_doc.synced_at = None
    sync_doc.flags.ignore_permissions = True
    sync_doc.save()
    return {"already_synced": False, "sync_record_name": sync_record_name}


def _ensure_offline_uniqueness(offline_id, pos_profile=None, customer=None):
    """
    Ensure offline invoice uniqueness with race condition protection.

    Uses a reservation pattern:
    1. Check if a sync record exists (with row-level lock)
    2. If synced with valid invoice, return existing invoice
    3. If synced but invoice deleted/invalid, allow retry
    4. If pending but expired (>5 min), allow retry
    5. If pending and active, reject (another request processing)
    6. If failed, allow retry
    7. If not exists, create pending reservation

    Args:
        offline_id: The unique offline ID from the client
        pos_profile: POS Profile name
        customer: Customer name

    Returns:
        dict with:
        - already_synced (bool): True if invoice was already synced
        - invoice_data (dict): Existing invoice data if already_synced
        - sync_record_name (str): Name of the sync record for this attempt
    """
    # Acquire row-level lock to prevent race conditions
    existing_sync = frappe.db.get_value(
        "Offline Invoice Sync",
        {"offline_id": offline_id},
        ["name", "sales_invoice", "status", "modified"],
        as_dict=True,
        for_update=True
    )

    if existing_sync:
        sync_status = existing_sync.get("status")
        sync_record_name = existing_sync.name

        # Handle Pending status
        if sync_status == "Pending":
            if _is_pending_expired(existing_sync.get("modified")):
                # Expired pending - allow retry
                return _reuse_sync_record(sync_record_name)
            else:
                # Active pending - reject with specific error code
                frappe.throw(
                    _("This invoice is currently being processed. Please wait."),
                    exc=frappe.ValidationError,
                    title="SYNC_IN_PROGRESS"
                )

        # Handle Failed status - allow retry
        if sync_status == "Failed":
            return _reuse_sync_record(sync_record_name)

        # Handle Synced status - verify invoice still valid
        if sync_status == "Synced" and existing_sync.sales_invoice:
            if frappe.db.exists("Sales Invoice", existing_sync.sales_invoice):
                existing_invoice = frappe.get_doc("Sales Invoice", existing_sync.sales_invoice)
                if existing_invoice.docstatus == 1:
                    return {
                        "already_synced": True,
                        "invoice_data": {
                            "name": existing_invoice.name,
                            "status": existing_invoice.docstatus,
                            "grand_total": existing_invoice.grand_total,
                            "total": existing_invoice.total,
                            "net_total": existing_invoice.net_total,
                            "outstanding_amount": getattr(existing_invoice, "outstanding_amount", 0),
                            "paid_amount": getattr(existing_invoice, "paid_amount", 0),
                            "change_amount": getattr(existing_invoice, "change_amount", 0),
                            "duplicate_prevented": True,
                            "offline_id": offline_id,
                        }
                    }

            # Synced record points to deleted/invalid invoice - allow retry
            return _reuse_sync_record(sync_record_name)

        # Unknown status or synced without invoice - allow retry
        return _reuse_sync_record(sync_record_name)

    # No existing record - create pending reservation
    try:
        pending_sync = frappe.get_doc({
            "doctype": "Offline Invoice Sync",
            "offline_id": offline_id,
            "sales_invoice": "",
            "pos_profile": pos_profile,
            "customer": customer,
            "status": "Pending",
        })
        pending_sync.flags.ignore_permissions = True
        pending_sync.insert()

        return {
            "already_synced": False,
            "sync_record_name": pending_sync.name
        }
    except frappe.DuplicateEntryError:
        # Race condition: another request just created the record
        # Retry the check to get the new record
        return _ensure_offline_uniqueness(offline_id, pos_profile, customer)


def _complete_offline_sync(sync_record_name, invoice_name):
    """
    Mark an offline sync record as completed after successful invoice submission.

    Args:
        sync_record_name: Name of the Offline Invoice Sync record
        invoice_name: Name of the submitted Sales Invoice
    """
    if not sync_record_name:
        return

    try:
        sync_doc = frappe.get_doc("Offline Invoice Sync", sync_record_name)
        sync_doc.sales_invoice = invoice_name
        sync_doc.status = "Synced"
        sync_doc.synced_at = frappe.utils.now_datetime()
        sync_doc.flags.ignore_permissions = True
        sync_doc.save()
    except Exception as error:
        frappe.log_error(
            title="Offline Sync Completion Error",
            message=f"Failed to complete sync record {sync_record_name} for invoice {invoice_name}: {str(error)}"
        )


def _cleanup_failed_sync(sync_record_name):
    """
    Mark a sync record as failed when invoice submission fails.

    Instead of deleting, we mark as 'failed' to:
    1. Preserve audit trail of sync attempts
    2. Allow manual investigation of failures
    3. Enable retry logic based on failure count

    Args:
        sync_record_name: Name of the Offline Invoice Sync record
    """
    if not sync_record_name:
        return

    try:
        sync_doc = frappe.get_doc("Offline Invoice Sync", sync_record_name)
        sync_doc.status = "Failed"
        sync_doc.synced_at = frappe.utils.now_datetime()
        sync_doc.flags.ignore_permissions = True
        sync_doc.save()
    except Exception as error:
        frappe.log_error(
            title="Offline Sync Cleanup Error",
            message=f"Failed to mark sync record {sync_record_name} as failed: {str(error)}"
        )


@frappe.whitelist()
def check_offline_invoice_synced(offline_id):
    """
    Check if an offline invoice has already been synced.

    This endpoint is called by the frontend before attempting to sync
    an offline invoice, preventing duplicate submissions.

    Args:
        offline_id: The unique offline ID to check

    Returns:
        dict with 'synced' (bool) and 'sales_invoice' (str or None)
    """
    from ecs_posnext.pos_next.doctype.offline_invoice_sync.offline_invoice_sync import (
        OfflineInvoiceSync,
    )

    result = OfflineInvoiceSync.is_synced(offline_id)

    # Defensive check - ensure result is a dict
    if not result or not isinstance(result, dict):
        return {"synced": False, "sales_invoice": None}

    # Additionally verify the sales invoice still exists and is submitted
    if result.get("synced") and result.get("sales_invoice"):
        if frappe.db.exists("Sales Invoice", result["sales_invoice"]):
            docstatus = frappe.db.get_value(
                "Sales Invoice", result["sales_invoice"], "docstatus"
            )
            if docstatus == 1:  # Submitted
                return result

        # Invoice was deleted or not submitted, clear the sync record
        return {"synced": False, "sales_invoice": None}

    return result


@frappe.whitelist()
def submit_invoice(invoice=None, data=None):
    """Create/validate the invoice draft synchronously (Step 1), then queue
    only the actual submit (Step 2).

    Previously the entire Step 1 + Step 2 pipeline ran inside the background
    job, so the HTTP response never carried more than {"queued": True} — no
    invoice name, no total, and no way to print a receipt or learn a Tabby/
    backorder outcome without polling Invoice History. Running Step 1
    (_prepare_invoice_for_submit) inline gives the caller a real invoice
    name/total immediately — enough to print — and surfaces Tabby/backorder
    outcomes right away since those are decided in Step 1. Only the heavier
    submit() (stock ledger + GL postings) still runs in the background, kept
    there for the worker-timeout resilience it was queued for in the first
    place.
    """
    prepared = _prepare_invoice_for_submit(invoice=invoice, data=data, hold_on_error=True)

    if not prepared.get("proceed"):
        # Terminal outcome decided in Step 1 — offline dedup hit, Tabby
        # payment link, or a backorder hold. Nothing left to submit/queue.
        return prepared

    frappe.enqueue(
        method=_finalize_invoice_submit_with_retry,
        queue="short",
        name=prepared["name"],
        doctype=prepared["doctype"],
        invoice=prepared["invoice"],
        data=prepared["data"],
        offline_id=prepared.get("offline_id"),
        sync_record_name=prepared.get("sync_record_name"),
    )

    return {
        "name": prepared["name"],
        "queued": True,
        "status": 0,
        "grand_total": prepared["grand_total"],
        "total": prepared["total"],
        "net_total": prepared["net_total"],
        "outstanding_amount": prepared.get("outstanding_amount", 0),
        "paid_amount": prepared.get("paid_amount", 0),
    }


def _submit_invoice_sync(invoice=None, data=None):
    """Submit the invoice (Step 1 + Step 2), synchronously, no queue.

    Used directly by callers that need the finished, submitted invoice
    before continuing (ticket wristband/renewal flows in tickets.py).
    _submit_invoice_with_retry still retries on deadlock/transient failure
    within this same call.
    """
    return _submit_invoice_with_retry(invoice=invoice, data=data)


def _with_deadlock_retry(fn, max_attempts=3):
    """Call fn() and retry on a MariaDB deadlock (error 1213).

    frappe.QueryDeadlockError is a plain Exception subclass, not
    frappe.db.InternalError, so it is NOT actually covered by frappe's own
    background-job deadlock-retry logic in execute_job() (background_jobs.py)
    even though that code's except clause and comments suggest it handles
    deadlocks — the two exception classes don't share a base, so that except
    clause never matches and the job fails on the very first deadlock. This
    matters here because invoice_doc.save()/submit() writes child tables (e.g.
    Packed Item for bundle items), which can deadlock under concurrent writes
    to the same invoice; without a retry the invoice is left stuck as an
    unsubmitted draft with no automatic recovery.
    """
    for attempt in range(max_attempts):
        try:
            return fn()
        except frappe.QueryDeadlockError:
            frappe.db.rollback()
            if attempt == max_attempts - 1:
                raise
            time.sleep(0.5 * (attempt + 1))


def _has_inclusive_tax(invoice_doc):
    """True when any tax row is already included in the item rate."""
    return any(
        cint(tax.get("included_in_print_rate"))
        for tax in (invoice_doc.get("taxes") or [])
    )


def _align_additional_discount_base(invoice_doc):
    """Point apply_discount_on at the base the POS computed discount_amount from.

    The POS takes the additional discount as a percentage of the cart subtotal
    it shows the cashier and sends only the resulting flat amount. That subtotal
    is tax-inclusive when the tax template is inclusive
    (included_in_print_rate), tax-exclusive otherwise -- while ERPNext subtracts
    discount_amount from whatever apply_discount_on names, which is "Net Total"
    on most POS Profiles and is re-copied from the profile by
    set_missing_values() right before this runs. So on an inclusive-tax profile
    a 90-100% discount had a gross amount taken off the (smaller) net total,
    driving grand_total negative and failing validation with
    "Grand Total (Company Currency) must be >= 0" on save.

    The amount is also clamped to that base, so an additional discount stacked
    on top of item-level discounts lands the invoice at zero instead of below
    it (the payment dialog already floors the payable total at zero, so this
    matches what the cashier collected).

    Returns are left alone: their totals are legitimately negative.
    """
    discount_amount = flt(invoice_doc.get("discount_amount"))
    if discount_amount <= 0 or invoice_doc.get("is_return"):
        return

    on_grand_total = _has_inclusive_tax(invoice_doc)
    invoice_doc.apply_discount_on = "Grand Total" if on_grand_total else "Net Total"

    # Measure that base with the discount removed, then cap the discount to it.
    # additional_discount_percentage is cleared for good: the flat amount from
    # the POS is authoritative, and leaving a stale percentage behind would let
    # calculate_taxes_and_totals() recompute discount_amount from it.
    invoice_doc.discount_amount = 0
    invoice_doc.additional_discount_percentage = 0
    invoice_doc.calculate_taxes_and_totals()
    base = flt(invoice_doc.grand_total if on_grand_total else invoice_doc.net_total)

    invoice_doc.discount_amount = flt(
        min(discount_amount, max(base, 0)),
        invoice_doc.precision("discount_amount"),
    )


def _save_with_grand_total_correction(invoice_doc, max_attempts=5, tolerance=0.5):
    """Save invoice_doc, self-healing a tiny negative grand total.

    invoice_doc.calculate_taxes_and_totals() is called once before save() to
    pre-correct the common case, but Document.insert() -> validate() reruns
    set_missing_values(for_validate=True) and calculate_taxes_and_totals()
    itself right before checking base_grand_total >= 0, so a near-100%
    discount can still land a hair negative by the time that check runs —
    after our own pre-save pass already looked fine. Rather than guess at
    that recomputation, retry against the doc's own post-failure totals:
    on that specific failure, shave the shortfall off discount_amount and
    retry save() (which recalculates from scratch), bounded by tolerance so
    a real (non-rounding) negative total still surfaces to the caller.
    """
    for attempt in range(max_attempts):
        try:
            return _with_deadlock_retry(invoice_doc.save)
        except frappe.ValidationError:
            base_total = flt(invoice_doc.base_grand_total)
            if base_total >= 0:
                raise
            shortfall = abs(base_total)
            if shortfall > tolerance or attempt == max_attempts - 1:
                raise
            conversion_rate = flt(invoice_doc.conversion_rate) or 1
            invoice_doc.discount_amount = flt(
                max(0, flt(invoice_doc.discount_amount) - shortfall / conversion_rate),
                invoice_doc.precision("discount_amount"),
            )
            invoice_doc.additional_discount_percentage = 0


def _wait_for_draft_visible(doctype, invoice_name, attempts=5, base_delay=0.3):
    """Retry frappe.db.exists() for a draft created earlier in Step 1.

    A rollback (safe: no writes have happened yet) is issued between
    attempts to close out the current transaction, since REPEATABLE READ
    would otherwise keep returning the same stale snapshot no matter how
    long we sleep.
    """
    for attempt in range(attempts):
        if frappe.db.exists(doctype, invoice_name):
            return True
        if attempt == attempts - 1:
            return False
        time.sleep(base_delay * (attempt + 1))
        frappe.db.rollback()
    return False


def _submit_invoice_with_retry(invoice=None, data=None, max_attempts=3):
    """Run _submit_invoice, retrying the whole step on any failure.

    A transient error (deadlock past its own retries, a momentary DB blip,
    or any other unexpected exception) previously killed the background job
    outright, leaving the invoice permanently stuck as an unsubmitted draft
    with no automatic recovery. Each attempt is a fresh, independent call —
    _submit_invoice's own error logging/cleanup runs unchanged on every
    attempt; this only decides whether to try again afterwards.
    """
    for attempt in range(1, max_attempts + 1):
        try:
            return _submit_invoice(invoice=invoice, data=data)
        except Exception:
            frappe.db.rollback()
            if attempt == max_attempts:
                raise
            time.sleep(1.5 * attempt)


def _finalize_invoice_submit_with_retry(
    name=None, doctype="Sales Invoice", invoice=None, data=None,
    offline_id=None, sync_record_name=None, max_attempts=3,
):
    """Run _finalize_invoice_submit, retrying on any failure.

    Same rationale as _submit_invoice_with_retry, scoped to just the
    finalize step (the part this one queues): a transient error shouldn't
    leave the (already-validated) draft stuck unsubmitted with no retry.

    In backorder mode ("Draft on Insufficient Stock"), a draft that still
    fails after the last attempt is held as pending stock with the error as
    its reason, so it shows on the Pending Stock page instead of silently
    staying an orphaned draft.
    """
    for attempt in range(1, max_attempts + 1):
        try:
            return _finalize_invoice_submit(
                name=name, doctype=doctype, invoice=invoice, data=data,
                offline_id=offline_id, sync_record_name=sync_record_name,
            )
        except Exception as e:
            frappe.db.rollback()
            if attempt == max_attempts:
                if doctype == "Sales Invoice" and _draft_on_insufficient_stock(
                    frappe.db.get_value(doctype, name, "pos_profile")
                ):
                    _hold_as_pending_stock(doctype, name, e)
                raise
            time.sleep(1.5 * attempt)


def _submit_invoice(invoice=None, data=None):
    """Submit the invoice (Step 1 + Step 2), synchronously, no queue.

    Composes _prepare_invoice_for_submit (Step 1) and _finalize_invoice_submit
    (Step 2) back-to-back. Used by _submit_invoice_sync. The whitelisted
    submit_invoice() endpoint instead runs Step 1 inline and queues just
    Step 2 — see its docstring for why.
    """
    prepared = _prepare_invoice_for_submit(invoice=invoice, data=data)
    if not prepared.get("proceed"):
        return prepared
    return _finalize_invoice_submit(
        name=prepared["name"],
        doctype=prepared["doctype"],
        invoice=prepared["invoice"],
        data=prepared["data"],
        offline_id=prepared.get("offline_id"),
        sync_record_name=prepared.get("sync_record_name"),
    )


def _prepare_invoice_for_submit(invoice=None, data=None, hold_on_error=False):
    """Validate, save (and decide any terminal outcome for) the invoice —
    Step 1 of submission.

    Runs synchronously (an offline dedup hit, Tabby payment link, or
    backorder hold is decided here and returned as-is — nothing left to
    submit). Otherwise returns a dict describing the saved draft, ready for
    _finalize_invoice_submit (Step 2: invoice_doc.submit() and its
    downstream side effects) to pick up by name.

    hold_on_error: in backorder mode, if this step fails once the draft
    already exists, hold it as pending stock (with the error as its reason)
    and return the pending result instead of raising. Only the POS checkout
    endpoint passes this — internal callers (tickets) still get the error.
    """
    # Handle different calling conventions
    if invoice is None:
        if data:
            # Check if data is a JSON string containing both params
            data_parsed = json.loads(data) if isinstance(data, str) else data

            # frappe-ui might send all params nested in data
            if isinstance(data_parsed, dict):
                if "invoice" in data_parsed:
                    invoice = data_parsed.get("invoice")
                    data = data_parsed.get("data", {})
                elif "name" in data_parsed or "doctype" in data_parsed:
                    # Data itself might be the invoice
                    invoice = data_parsed
                    data = {}
                else:
                    frappe.throw(
                        _("Missing invoice parameter. Received data: {0}").format(
                            json.dumps(data_parsed, default=str)
                        )
                    )
            else:
                frappe.throw(_("Missing invoice parameter"))
        else:
            frappe.throw(_("Both invoice and data parameters are missing"))

    # Parse JSON strings if needed
    if isinstance(data, str):
        data = json.loads(data) if data and data != "{}" else {}
    if isinstance(invoice, str):
        invoice = json.loads(invoice)

    # Ensure invoice and data are dicts
    if not isinstance(invoice, dict):
        frappe.throw(_("Invalid invoice format"))
        return  # Never reached, but helps type checker
    if not isinstance(data, dict):
        data = {}

    _route_default_customer_items_to_sales_order(invoice)
    pos_profile = invoice.get("pos_profile")
    doctype = invoice.get("doctype", "Sales Invoice")

    # Normalize pricing_rules before processing
    standardize_pricing_rules(invoice.get("items"))

    # ========================================================================
    # OFFLINE INVOICE DEDUPLICATION
    # ========================================================================
    # Prevents duplicate invoice creation when the same offline invoice is
    # submitted multiple times (e.g., network retry, multiple tabs).
    # Uses a reservation pattern: create a "pending" record first, then
    # update to "synced" after successful submission.
    # ========================================================================
    offline_id = invoice.get("offline_id") or data.get("offline_id")
    sync_record_name = None

    # Live POS checkout: only the cashier currently holding the shift may sell on
    # it (shift handover). Offline-synced sales made before a handover still sync.
    if hold_on_error and not offline_id:
        from ecs_posnext.api.shifts import assert_shift_holder

        assert_shift_holder(invoice.get("posa_pos_opening_shift"))

    # POS checkout only (not internal ticket flows, not offline sync, where no
    # photo could have been taken): membership tickets need a kid photo each.
    if hold_on_error and not offline_id and not invoice.get("is_return"):
        from ecs_posnext.api.kid_photos import validate_required_kid_photos

        validate_required_kid_photos(invoice)

    # POS checkout Sales Order: the delivery / order date is always the server's
    # current date, never the cashier PC's clock. (Offline-synced orders keep the
    # date they were taken on.)
    if hold_on_error and not offline_id and doctype == "Sales Order":
        invoice["delivery_date"] = nowdate()
        invoice["transaction_date"] = nowdate()

    if offline_id:
        dedup_result = _ensure_offline_uniqueness(
            offline_id=offline_id,
            pos_profile=pos_profile,
            customer=invoice.get("customer")
        )

        if dedup_result and dedup_result.get("already_synced"):
            # Invoice was already synced - return the existing invoice details
            return dedup_result.get("invoice_data", {})

        # Store the sync record name for later update
        sync_record_name = dedup_result.get("sync_record_name") if dedup_result else None

    try:
        invoice_name = invoice.get("name")

        # Get or create invoice.
        # When invoice_name is already set, Step 1 (update_invoice) already
        # created this draft in an earlier request — a failed exists() check
        # here almost always means this worker's DB connection just hasn't
        # caught up yet (MariaDB's default REPEATABLE READ isolation means a
        # stale snapshot won't see the commit no matter how long we wait
        # without starting a new transaction), not that the draft is missing.
        # Retry with a fresh snapshot before falling back to recreating it —
        # recreating here previously meant re-loading a doc that (from this
        # connection's point of view) "doesn't exist", which itself threw
        # DoesNotExistError and permanently killed the job, leaving the
        # invoice stuck as an orphaned, never-submitted draft.
        if invoice_name:
            if not _wait_for_draft_visible(doctype, invoice_name):
                # Previously fell back to update_invoice(), which — since
                # `name` is set here — either raises DoesNotExistError, or
                # (if it somehow doesn't) risks recreating item rows without
                # the income-account resolution the original draft got,
                # both failing while burning an invoice number. Fail loudly
                # instead and let _submit_invoice_with_retry's outer retry
                # loop try the whole step again — by then the draft is
                # essentially always visible.
                frappe.throw(
                    _("Draft invoice {0} is not yet visible to this worker; will retry.").format(invoice_name)
                )
            invoice_doc = frappe.get_doc(doctype, invoice_name)
            # `invoice` is the client's Step-1 payload round-tripped back to
            # us; it carries doc-identity/timestamp fields (modified, owner,
            # creation, ...) captured when the draft was first created.
            # Applying those onto this freshly loaded doc can overwrite a
            # `modified` that has since moved on, tripping check_if_latest()
            # with a spurious TimestampMismatchError. Apply only actual
            # invoice data, not the doc's own bookkeeping fields.
            stale_fields = ("modified", "modified_by", "creation", "owner", "docstatus", "name")
            invoice_doc.update({k: v for k, v in invoice.items() if k not in stale_fields})
        else:
            created = update_invoice(json.dumps(invoice))
            if not created or not isinstance(created, dict):
                frappe.throw(_("Failed to create invoice draft"))
            invoice_name = created.get("name")
            if not invoice_name:
                frappe.throw(_("Failed to get invoice name from draft"))
            invoice_doc = frappe.get_doc(doctype, invoice_name)

        # Ensure POS flags are set for Sales Invoice
        if doctype == "Sales Invoice":
            invoice_doc.is_pos = 1
            invoice_doc.update_stock = 1
            if not pos_profile:
                # Mirrors update_invoice(): no POS Profile given, so don't let
                # ERPNext's set_pos_fields() assign one during save()/submit().
                invoice_doc.flags.ignore_pos_profile = True

        # For return invoices, set update_outstanding_for_self = 0
        # This ensures the GL entry's against_voucher points to the original invoice,
        # which properly reduces the original invoice's outstanding amount and
        # sets its status to "Credit Note Issued"
        if invoice_doc.get("is_return") and invoice_doc.get("return_against"):
            invoice_doc.update_outstanding_for_self = 0

        # Copy accounting dimensions from POS Profile if not already set
        if pos_profile and not invoice_doc.get("branch"):
            try:
                pos_profile_doc = frappe.get_cached_doc("POS Profile", pos_profile)
                # Sales Invoice.branch links to "Dimension Branch"; items link to "Branch".
                if pos_profile_doc.get("dimension_branch"):
                    invoice_doc.branch = pos_profile_doc.dimension_branch
                if hasattr(pos_profile_doc, "branch") and pos_profile_doc.branch:
                    # Set the (standard Branch) dimension on all items for GL entries
                    for item in invoice_doc.get("items", []):
                        if not item.get("branch"):
                            item.branch = pos_profile_doc.branch
            except Exception as e:
                # Branch is optional, log and continue
                frappe.log_error(
                    title="POS Profile Branch",
                    message=f"Failed to set branch from POS Profile {pos_profile}: {e}"
                )

        # Set accounts for all payment methods before saving
        if doctype == "Sales Invoice" and hasattr(invoice_doc, "payments"):
            for payment in invoice_doc.payments:
                if payment.mode_of_payment:
                    account_info = get_payment_account(
                        payment.mode_of_payment, invoice_doc.company
                    )
                    if account_info:
                        payment.update({"account": account_info.get("account")})

        # Handle sales team (multiple sales persons)
        sales_team_data = invoice.get("sales_team") or data.get("sales_team")
        if sales_team_data and isinstance(sales_team_data, list):
            # Clear existing sales team entries
            invoice_doc.sales_team = []

            # Add new sales team entries
            for member in sales_team_data:
                if member and isinstance(member, dict):
                    invoice_doc.append("sales_team", {
                        "sales_person": member.get("sales_person"),
                        "allocated_percentage": member.get("allocated_percentage", 0),
                    })

        # Handle POS Coupon if coupon_code is provided
        coupon_code = invoice.get("coupon_code") or data.get("coupon_code")
        if coupon_code:
            # Increment usage counter for POS Coupon
            if frappe.db.table_exists("POS Coupon"):
                try:
                    from ecs_posnext.pos_next.doctype.pos_coupon.pos_coupon import increment_coupon_usage
                    increment_coupon_usage(coupon_code, invoice_doc.discount_amount)
                except Exception as e:
                    frappe.log_error(
                        title="Failed to increment coupon usage",
                        message=f"Coupon: {coupon_code}, Error: {str(e)}"
                    )

        # Auto-set batch numbers for returns
        _auto_set_return_batches(invoice_doc)

        # Handle write-off amount if provided
        write_off_amount = flt(data.get("write_off_amount") or invoice.get("write_off_amount") or 0)
        if write_off_amount > 0 and doctype == "Sales Invoice":
            # Get write-off account and cost center from POS Profile
            if pos_profile:
                try:
                    pos_profile_doc = frappe.get_cached_doc("POS Profile", pos_profile)
                    write_off_account = pos_profile_doc.write_off_account
                    write_off_cost_center = pos_profile_doc.write_off_cost_center
                    write_off_limit = flt(pos_profile_doc.write_off_limit or 0)

                    # Validate write-off amount is within limit
                    if write_off_limit > 0 and write_off_amount > write_off_limit:
                        frappe.throw(
                            _("Write-off amount {0} exceeds limit {1}").format(
                                write_off_amount, write_off_limit
                            )
                        )

                    # Set write-off fields on invoice
                    if write_off_account:
                        invoice_doc.write_off_account = write_off_account
                        invoice_doc.write_off_cost_center = write_off_cost_center
                        invoice_doc.write_off_amount = write_off_amount
                        invoice_doc.base_write_off_amount = write_off_amount  # Assuming same currency
                except Exception as e:
                    frappe.log_error(
                        title="POS Write-Off Error",
                        message=f"Failed to apply write-off from POS Profile {pos_profile}: {e}"
                    )

        # Check if POS Settings allows negative stock
        pos_settings_allow_negative = False
        if pos_profile:
            pos_settings_allow_negative = cint(
                frappe.db.get_value(
                    "POS Next Settings",
                    {"pos_profile": pos_profile},
                    "allow_negative_stock"
                ) or 0
            )

        # Stock pre-check only if negative stock is not allowed. In backorder
        # mode ("Draft on Insufficient Stock") there is no qty pre-check at all:
        # the sale is submitted as-is, and if anything throws (here or in the
        # background submit) the draft is held as pending stock with that
        # error as its reason, to be finalized later from the Pending Stock page.
        if not pos_settings_allow_negative and not _draft_on_insufficient_stock(
            invoice_doc.pos_profile
        ):
            _validate_stock_on_invoice(invoice_doc)

        # Save before submit
        invoice_doc.flags.ignore_permissions = True
        frappe.flags.ignore_account_permission = True
        _save_with_grand_total_correction(invoice_doc)

        # Tabby (Paymob QuickLink): keep the invoice as a pending draft, create the
        # payment link, SMS it to the customer, and return the link — do NOT submit
        # yet. The invoice is settled later when the customer pays the link.
        # Same for "Send Payment Link" (a "Paymob" payment row): card / Apple Pay link.
        from ecs_posnext.api.payment_links import create_payment_link, link_kind

        is_tabby = data.get("is_tabby") or invoice.get("is_tabby")
        kind = link_kind(invoice, is_tabby=is_tabby) if doctype == "Sales Invoice" and not invoice.get("is_return") else None
        if kind:
            # Keep the cashier's payment amounts on the draft (ERPNext's save resets
            # them); they are what the invoice is submitted with once the link is paid.
            _reapply_payment_amounts(invoice_doc, invoice.get("payments"), doctype)
            link_result = create_payment_link(invoice_doc.name, kind)
            if sync_record_name:
                _cleanup_failed_sync(sync_record_name)
            return {
                "name": invoice_doc.name,
                "status": invoice_doc.docstatus,
                # is_tabby kept for the POS screen: it shows the link (QR + copy) for both kinds.
                "is_tabby": True,
                "is_payment_link": kind == "link",
                "payment_url": link_result.get("payment_url"),
                "sms_sent": link_result.get("sms_sent"),
                "mobile": link_result.get("mobile"),
                "link_amount": link_result.get("amount"),
            }

        # Draft is validated and saved — hand off to Step 2 (submit) by name.
        # invoice/data are forwarded as-is so _finalize_invoice_submit has the
        # client's raw payments/items/coupon_code/etc. (needed for
        # _reapply_payment_amounts and the manual-rate-edit/credit-redemption
        # steps) without re-deriving them from the now-saved invoice_doc.
        return {
            "proceed": True,
            "name": invoice_doc.name,
            "doctype": doctype,
            "invoice": invoice,
            "data": data,
            "grand_total": invoice_doc.grand_total,
            "total": invoice_doc.total,
            "net_total": invoice_doc.net_total,
            "outstanding_amount": getattr(invoice_doc, "outstanding_amount", 0),
            "paid_amount": getattr(invoice_doc, "paid_amount", 0),
            "offline_id": offline_id,
            "sync_record_name": sync_record_name,
        }

    except Exception as e:
        # frappe.log_error(frappe.get_traceback(), "Submit Invoice Error")
        hold = (
            hold_on_error
            and invoice_name
            and doctype == "Sales Invoice"
            and _draft_on_insufficient_stock(pos_profile)
        )
        if hold:
            # Drop the failed transaction's partial writes before holding.
            frappe.db.rollback()
        if sync_record_name:
            _cleanup_failed_sync(sync_record_name)
        if hold:
            reason = _hold_as_pending_stock(doctype, invoice_name, e)
            if reason:
                # The throw's msgprint is still queued; drop it so the client
                # treats this as a hold, not a failed checkout.
                frappe.local.message_log = []
                return {
                    "name": invoice_name,
                    "docstatus": 0,
                    "pending_stock": True,
                    "reason": reason,
                    "grand_total": frappe.db.get_value(doctype, invoice_name, "grand_total"),
                }
        raise


def _finalize_invoice_submit(
    name=None, doctype="Sales Invoice", invoice=None, data=None,
    offline_id=None, sync_record_name=None,
):
    """Submit the already-saved draft (Step 2): invoice_doc.submit() and its
    downstream side effects.

    The draft itself (name, totals, any Tabby/backorder decision) was
    already validated and saved by _prepare_invoice_for_submit (Step 1) —
    this only re-loads it by name and finishes the submission. Runs in the
    background queue when called via submit_invoice(); runs inline
    (back-to-back with Step 1) when called via _submit_invoice_sync.
    """
    invoice = invoice or {}
    data = data or {}
    invoice_submitted = False

    try:
        if not _wait_for_draft_visible(doctype, name):
            frappe.throw(
                _("Draft invoice {0} is not yet visible to this worker; will retry.").format(name)
            )
        invoice_doc = frappe.get_doc(doctype, name)

        # Re-apply payment amounts after save.
        # ERPNext's set_pos_fields (called inside save → set_missing_values) clears
        # the payments table and re-populates it from the POS Profile with amount=0,
        # wiping the cashier's actual entries. Restore them now via direct DB update
        # so the submitted invoice has the correct paid_amount and status = "Paid".
        _reapply_payment_amounts(invoice_doc, invoice.get("payments"), doctype)

        # _reapply_payment_amounts wrote directly via db_set (bypassing this
        # in-memory doc), and invoice_doc's own `modified` may still trail
        # the row's true current value. Reload so submit()'s
        # check_if_latest() compares against the actual current row.
        invoice_doc.reload()

        # `flags` live only on this Python object, never in the DB, so the
        # `ignore_pos_profile` flag _prepare_invoice_for_submit set on Step 1's
        # invoice_doc does not carry over to this freshly loaded one. Without
        # it, submit()'s own validate() pass lets set_pos_fields() silently
        # assign a random enabled POS Profile to a POS invoice that was
        # deliberately created without one (e.g. a deposit invoice from the
        # Sales Order desk form) — which then also flips any inclusive tax
        # rows to that profile's own tax_inclusive setting via
        # sales_invoice_hooks.apply_tax_inclusive(), silently changing the
        # grand total right at submit.
        if doctype == DOCTYPE_SALES_INVOICE and not invoice.get("pos_profile") and not invoice_doc.pos_profile:
            invoice_doc.flags.ignore_pos_profile = True

        # Submit invoice
        _with_deadlock_retry(invoice_doc.submit)
        invoice_submitted = True

        # Handle wallet transaction reversal for returns
        if invoice_doc.get("is_return") and invoice_doc.get("return_against"):
            try:
                from ecs_posnext.pos_next.doctype.wallet_transaction.wallet_transaction import reverse_wallet_transactions_for_return
                reverse_wallet_transactions_for_return(
                    original_invoice=invoice_doc.return_against,
                    return_invoice=invoice_doc.name
                )
            except Exception as wallet_error:
                frappe.log_error(
                    title="Wallet Reversal on Return Error",
                    message=f"Return Invoice: {invoice_doc.name}, Error: {str(wallet_error)}\n{frappe.get_traceback()}"
                )
                frappe.msgprint(
                    _("Return submitted but wallet reversal failed. Please check manually."),
                    alert=True, indicator="orange"
                )
        # Complete the offline sync record
        if sync_record_name:
            _complete_offline_sync(sync_record_name, invoice_doc.name)

        # Handle credit redemption after successful submission
        customer_credit_dict = data.get("customer_credit_dict") or invoice.get("customer_credit_dict")
        redeemed_customer_credit = data.get("redeemed_customer_credit") or invoice.get("redeemed_customer_credit")

        if redeemed_customer_credit and customer_credit_dict:
            try:
                from ecs_posnext.api.credit_sales import redeem_customer_credit
                redeem_customer_credit(invoice_doc.name, customer_credit_dict)
            except Exception as credit_error:
                frappe.log_error(
                    title="Credit Redemption Error",
                    message=f"Invoice: {invoice_doc.name}, Error: {str(credit_error)}\n{frappe.get_traceback()}"
                )
                # Don't fail the entire transaction, just log the error
                frappe.msgprint(
                    _("Invoice submitted successfully but credit redemption failed. Please contact administrator."),
                    alert=True,
                    indicator="orange"
                )

        # Log manual rate edits for audit trail (only after successful submission)
        if doctype == DOCTYPE_SALES_INVOICE:
            incoming_items = invoice.get("items") or []
            for item in incoming_items:
                if cint(item.get(FIELD_IS_RATE_MANUALLY_EDITED)):
                    log_manual_rate_edit({
                        FIELD_ITEM_CODE: item.get(FIELD_ITEM_CODE),
                        "item_name": item.get("item_name"),
                        FIELD_RATE: flt(item.get(FIELD_RATE)),
                        FIELD_ORIGINAL_RATE: flt(item.get(FIELD_ORIGINAL_RATE) or item.get(FIELD_PRICE_LIST_RATE)),
                        FIELD_IS_RATE_MANUALLY_EDITED: 1
                    }, invoice_doc.name)

        # Return complete invoice details
        result = {
            "name": invoice_doc.name,
            "status": invoice_doc.docstatus,
            "grand_total": invoice_doc.grand_total,
            "total": invoice_doc.total,
            "net_total": invoice_doc.net_total,
            "outstanding_amount": getattr(invoice_doc, "outstanding_amount", 0),
            "paid_amount": getattr(invoice_doc, "paid_amount", 0),
            "change_amount": getattr(invoice_doc, "change_amount", 0),
        }

        # Include offline_id in response for client-side tracking
        if offline_id:
            result["offline_id"] = offline_id

        return result

    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Submit Invoice Error")
        raise

    finally:
        # Cleanup sync record if invoice was not successfully submitted
        if sync_record_name and not invoice_submitted:
            _cleanup_failed_sync(sync_record_name)


# ==========================================
# Invoice History Management
# ==========================================


@frappe.whitelist()
def get_invoice(invoice_name, doctype="Sales Invoice"):
	"""
	Get a single Sales Invoice or Sales Order with all details for POS.

	Args:
		invoice_name: document name
		doctype: "Sales Invoice" or "Sales Order"

	Returns:
		Complete document with items and payments
	"""
	if doctype not in ("Sales Invoice", "Sales Order"):
		frappe.throw(_("Invalid doctype"))

	if not invoice_name:
		frappe.throw(_("Invoice name is required"))

	if not frappe.db.exists(doctype, invoice_name):
		frappe.throw(_("{0} {1} does not exist").format(doctype, invoice_name))

	# Check permissions
	if not frappe.has_permission(doctype, "read", invoice_name):
		frappe.throw(_("You don't have permission to view this document"))

	# Get invoice document
	invoice = frappe.get_doc(doctype, invoice_name)

	return invoice.as_dict()


@frappe.whitelist()
def mark_invoice_printed(invoice_name, doctype="Sales Invoice"):
	"""Mark an invoice as printed after a successful receipt print.

	Uses db_set(update_modified=False) so this never disturbs a concurrent
	background submit's check_if_latest() comparison for the same invoice.
	Only Sales Invoice carries posa_is_printed; other doctypes are a no-op.
	"""
	if doctype != "Sales Invoice" or not frappe.db.has_column(doctype, "posa_is_printed"):
		return
	if not frappe.db.exists(doctype, invoice_name):
		frappe.throw(_("{0} {1} does not exist").format(doctype, invoice_name))

	frappe.db.set_value(doctype, invoice_name, "posa_is_printed", 1, update_modified=False)


@frappe.whitelist()
def get_invoices(pos_profile, limit=100):
	"""
	Get list of invoices for a POS Profile.

	Args:
		pos_profile: POS Profile name
		limit: Maximum number of invoices to return (default 100)

	Returns:
		List of invoices with details
	"""
	if not pos_profile:
		frappe.throw(_("POS Profile is required"))

	# Check if user has access to this POS Profile
	has_access = frappe.db.exists(
		"POS Profile User",
		{"parent": pos_profile, "user": frappe.session.user}
	)

	if not has_access and not frappe.has_permission("Sales Invoice", "read"):
		frappe.throw(_("You don't have access to this POS Profile"))

	# Query for invoices
	invoices = frappe.db.sql("""
		SELECT
			name,
			customer,
			customer_name,
			posting_date,
			posting_time,
			grand_total,
			paid_amount,
			outstanding_amount,
			status,
			docstatus,
			is_return,
			return_against
		FROM
			`tabSales Invoice`
		WHERE
			pos_profile = %(pos_profile)s
			AND docstatus = 1
			AND is_pos = 1
		ORDER BY
			posting_date DESC,
			posting_time DESC
		LIMIT %(limit)s
	""", {
		"pos_profile": pos_profile,
		"limit": limit
	}, as_dict=True)

	# Load items for each invoice for filtering purposes
	for invoice in invoices:
		items = frappe.db.sql("""
			SELECT
				item_code,
				item_name,
				qty,
				rate,
				amount
			FROM
				`tabSales Invoice Item`
			WHERE
				parent = %(invoice_name)s
			ORDER BY
				idx
		""", {
			"invoice_name": invoice.name
		}, as_dict=True)
		invoice.items = items

	return invoices


# ==========================================
# Draft Invoice Management
# ==========================================


@frappe.whitelist()
def get_pos_invoice_history(
	pos_profile=None, search_term=None, last_modified=None, last_name=None, page_length=20
):
	"""Page through POS Sales Invoices for the History dialog's Invoices tab.

	Args:
		pos_profile: Optional POS Profile filter.
		search_term: Optional search on invoice name, customer name or mobile.
		last_modified: Cursor - `modified` of the last row from the previous page.
		last_name: Cursor - `name` of the last row from the previous page (tie-breaker).
		page_length: Page size.

	Search runs here rather than in the browser: filtering only the pages already
	loaded made an invoice that exists but hasn't been paged in look missing.

	Paging is keyset on (modified, name), like get_third_party_sales_orders():
	`modified` on a Sales Invoice moves whenever it is resaved (payment,
	return, status recalculation), so an OFFSET page drifts between requests and
	"Load More" silently skips or repeats rows.
	"""
	si = frappe.qb.DocType("Sales Invoice")
	customer = frappe.qb.DocType("Customer")

	query = (
		frappe.qb.from_(si)
		.left_join(customer)
		.on(customer.name == si.customer)
		.select(
			si.name,
			si.customer,
			si.customer_name,
			customer.mobile_no.as_("customer_mobile"),
			si.posting_date,
			si.posting_time,
			si.grand_total,
			si.status,
			si.docstatus,
			si.is_return,
			si.modified,
		)
		.where(si.is_pos == 1)
		.orderby(si.modified, order=Order.desc)
		.orderby(si.name, order=Order.desc)
		.limit(cint(page_length))
	)

	if pos_profile:
		query = query.where(si.pos_profile == pos_profile)

	if search_term:
		term = f"%{cstr(search_term).strip()}%"
		query = query.where(
			(si.name.like(term))
			| (si.customer_name.like(term))
			| (customer.mobile_no.like(term))
		)

	if last_modified and last_name:
		query = query.where(
			(si.modified < last_modified)
			| ((si.modified == last_modified) & (si.name < last_name))
		)

	return query.run(as_dict=True)


@frappe.whitelist()
def get_draft_invoices(pos_opening_shift, doctype="Sales Invoice"):
    """Get all draft invoices for a POS opening shift."""
    filters = {
        "docstatus": 0,
    }

    # Add pos_opening_shift filter if the field exists
    if frappe.db.has_column(doctype, "pos_opening_shift"):
        filters["pos_opening_shift"] = pos_opening_shift

    # Performance: Get all invoice names first
    invoices_list = frappe.get_list(
        doctype,
        filters=filters,
        fields=["name"],
        limit_page_length=0,
        order_by="modified desc",
    )

    # Performance: Batch load all documents at once using get_cached_doc
    # This leverages Frappe's internal caching and is faster than individual queries
    data = []
    for invoice in invoices_list:
        data.append(frappe.get_cached_doc(doctype, invoice["name"]))

    return data


@frappe.whitelist()
def delete_invoice(invoice):
    """Delete draft invoice."""
    doctype = "Sales Invoice"

    if not frappe.db.exists(doctype, invoice):
        frappe.throw(_("Invoice {0} does not exist").format(invoice))

    # Check if it's a draft
    if frappe.db.get_value(doctype, invoice, "docstatus") != 0:
        frappe.throw(_("Cannot delete submitted invoice {0}").format(invoice))

    frappe.delete_doc(doctype, invoice, force=1)
    return _("Invoice {0} Deleted").format(invoice)


@frappe.whitelist()
def cleanup_old_drafts(pos_profile=None, max_age_hours=24):
    pass
    # """
    # Clean up old, unpaid draft invoices to prevent stock reservation issues.
    # Deletes drafts older than max_age_hours (default, and minimum, 24 hours).

    # Never deletes a draft that has money on it (paid_amount, a non-zero
    # payment row, or a pending-stock backorder flag) — those are completed,
    # paid sales waiting on the background submit job, not abandoned carts.
    # """
    # from datetime import datetime, timedelta

    # doctype = "Sales Invoice"
    # max_age_hours = int(max_age_hours)
    # if max_age_hours < MIN_DRAFT_CLEANUP_AGE_HOURS:
    #     frappe.throw(
    #         _("max_age_hours must be at least {0} hours").format(MIN_DRAFT_CLEANUP_AGE_HOURS)
    #     )

    # cutoff_time = datetime.now() - timedelta(hours=max_age_hours)

    # filters = {
    #     "docstatus": 0,  # Draft only
    #     "modified": ["<", cutoff_time.strftime("%Y-%m-%d %H:%M:%S")],
    #     "posa_pending_stock": ["!=", 1],
    # }

    # # Optionally filter by POS profile
    # if pos_profile:
    #     filters["pos_profile"] = pos_profile

    # # Get old drafts
    # old_drafts = frappe.get_all(
    #     doctype,
    #     filters=filters,
    #     fields=["name", "modified", "paid_amount"],
    #     limit_page_length=100,  # Safety limit
    # )

    # skipped = []
    # deleted_count = 0
    # for draft in old_drafts:
    #     if flt(draft.get("paid_amount")) > 0:
    #         skipped.append(draft["name"])
    #         continue

    #     if frappe.db.exists("Sales Invoice Payment", {"parent": draft["name"], "amount": [">", 0]}):
    #         skipped.append(draft["name"])
    #         continue

    #     try:
    #         frappe.delete_doc(
    #             doctype, draft["name"], force=True, ignore_permissions=True
    #         )
    #         deleted_count += 1
    #     except Exception as e:
    #         frappe.log_error(
    #             title="Draft Cleanup Error",
    #             message=f"Failed to delete draft {draft['name']}: {str(e)}",
    #         )

    # if skipped:
    #     frappe.log_error(
    #         title="Draft Cleanup Skipped Paid Drafts",
    #         message=f"Skipped {len(skipped)} draft(s) with money on them: {', '.join(skipped)}",
    #     )

    # return {
    #     "deleted": deleted_count,
    #     "skipped": len(skipped),
    #     "message": f"Cleaned up {deleted_count} old draft invoices, skipped {len(skipped)} with payments",
    # }


# ==========================================
# Return Invoice Management
# ==========================================


@frappe.whitelist()
def get_returnable_invoices(limit=50, pos_profile=None):
    """Get list of invoices that have items available for return.
    Filters by return validity period if configured in POS Settings.

    Uses query builder with LEFT JOINs to calculate original and returned quantities
    in a single query. Returns invoices where total_original_qty > total_returned_qty.
    """
    from frappe.query_builder.functions import Sum, Coalesce, Abs
    from frappe.query_builder import Case
    from frappe.utils import add_days, today

    # Check return validity days from POS Settings
    return_validity_days = 0
    if pos_profile:
        return_validity_days = cint(
            frappe.db.get_value(
                "POS Next Settings",
                {"pos_profile": pos_profile},
                "return_validity_days"
            ) or 0
        )

    # Define tables
    si = frappe.qb.DocType("Sales Invoice")
    si_item = frappe.qb.DocType("Sales Invoice Item")
    ret_si = frappe.qb.DocType("Sales Invoice").as_("ret_si")
    ret_item = frappe.qb.DocType("Sales Invoice Item").as_("ret_item")

    # Build query with query builder
    query = (
        frappe.qb.from_(si)
        .left_join(si_item).on(si_item.parent == si.name)
        .left_join(ret_si).on(
            (ret_si.return_against == si.name)
            & (ret_si.docstatus == 1)
            & (ret_si.is_return == 1)
        )
        .left_join(ret_item).on(
            (ret_item.parent == ret_si.name)
            & ((ret_item.sales_invoice_item == si_item.name) | (ret_item.item_code == si_item.item_code))
        )
        .select(
            si.name,
            si.customer,
            si.customer_name,
            si.contact_mobile,
            si.posting_date,
            si.grand_total,
            si.status,
            Coalesce(Sum(Case().when(ret_item.qty.isnotnull(), Abs(ret_item.qty)).else_(0)), 0).as_("total_returned_qty"),
            Coalesce(Sum(Case().when(si_item.qty.isnotnull(), si_item.qty).else_(0)), 0).as_("total_original_qty"),
        )
        .where(
            (si.docstatus == 1)
            & (si.is_return == 0)
            & (si.is_pos == 1)
        )
        .groupby(si.name)
        .orderby(si.posting_date, order=frappe.qb.desc)
        .orderby(si.creation, order=frappe.qb.desc)
        .limit(cint(limit))
    )

    # Add date filter if return validity is configured
    if return_validity_days > 0:
        cutoff_date = add_days(today(), -return_validity_days)
        query = query.where(si.posting_date >= cutoff_date)

    # Execute and filter results with HAVING equivalent (post-filter)
    results = query.run(as_dict=True)

    # Filter: only include invoices where original qty > returned qty
    returnable_invoices = [
        inv for inv in results
        if flt(inv.get("total_original_qty", 0)) > flt(inv.get("total_returned_qty", 0))
    ]

    return returnable_invoices


@frappe.whitelist()
def search_invoice_by_number(search_term, pos_profile=None):
    """Search for invoices by invoice number across the entire database.
    No date restrictions - searches all returnable invoices matching the term.

    Uses query builder with LEFT JOINs to calculate remaining returnable quantities.
    Only returns invoices that have items available for return.

    Args:
        search_term: Invoice number or partial number to search for (min 3 chars)
        pos_profile: Optional POS profile for context (reserved for future use)

    Returns:
        List of matching invoices with return availability info (max 10 results)
    """
    from frappe.query_builder.functions import Sum, Coalesce, Abs
    from frappe.query_builder import Case

    if not search_term or len(search_term) < 3:
        return []

    search_term = cstr(search_term).strip()

    # Define tables
    si = frappe.qb.DocType("Sales Invoice")
    si_item = frappe.qb.DocType("Sales Invoice Item")
    ret_si = frappe.qb.DocType("Sales Invoice").as_("ret_si")
    ret_item = frappe.qb.DocType("Sales Invoice Item").as_("ret_item")

    # Build query with query builder
    query = (
        frappe.qb.from_(si)
        .left_join(si_item).on(si_item.parent == si.name)
        .left_join(ret_si).on(
            (ret_si.return_against == si.name)
            & (ret_si.docstatus == 1)
            & (ret_si.is_return == 1)
        )
        .left_join(ret_item).on(
            (ret_item.parent == ret_si.name)
            & ((ret_item.sales_invoice_item == si_item.name) | (ret_item.item_code == si_item.item_code))
        )
        .select(
            si.name,
            si.customer,
            si.customer_name,
            si.contact_mobile,
            si.posting_date,
            si.grand_total,
            si.status,
            Coalesce(Sum(Case().when(ret_item.qty.isnotnull(), Abs(ret_item.qty)).else_(0)), 0).as_("total_returned_qty"),
            Coalesce(Sum(Case().when(si_item.qty.isnotnull(), si_item.qty).else_(0)), 0).as_("total_original_qty"),
        )
        .where(
            (si.docstatus == 1)
            & (si.is_return == 0)
            & (si.is_pos == 1)
            & (si.name.like(f"%{search_term}%"))
        )
        .groupby(si.name)
        .orderby(si.posting_date, order=frappe.qb.desc)
        .orderby(si.creation, order=frappe.qb.desc)
        .limit(10)
    )

    results = query.run(as_dict=True)

    # Filter: only include invoices where original qty > returned qty
    matching_invoices = [
        inv for inv in results
        if flt(inv.get("total_original_qty", 0)) > flt(inv.get("total_returned_qty", 0))
    ]

    return matching_invoices


@frappe.whitelist()
def check_invoice_return_validity(invoice_name):
    """Check if an invoice is within the return validity period.

    Returns detailed information for the UI to display, including:
    - valid: Boolean indicating if return is allowed
    - error_type: 'not_found' or 'return_period_expired' if invalid
    - Additional context (invoice_date, days_since, allowed_days) for expired returns
    """
    from frappe.utils import date_diff, getdate, formatdate

    # Fetch only the fields needed for validation
    si = frappe.qb.DocType("Sales Invoice")
    invoice_data = (
        frappe.qb.from_(si)
        .select(si.pos_profile, si.posting_date)
        .where(si.name == invoice_name)
    ).run(as_dict=True)

    if not invoice_data:
        return {
            "valid": False,
            "error_type": "not_found",
            "message": _("Invoice {0} does not exist").format(invoice_name)
        }

    invoice_info = invoice_data[0]

    # Check return validity period from POS Settings
    if invoice_info.pos_profile:
        return_validity_days = cint(
            frappe.db.get_value(
                "POS Next Settings",
                {"pos_profile": invoice_info.pos_profile},
                "return_validity_days"
            ) or 0
        )

        if return_validity_days > 0:
            days_since_invoice = date_diff(getdate(nowdate()), getdate(invoice_info.posting_date))
            if days_since_invoice > return_validity_days:
                return {
                    "valid": False,
                    "error_type": "return_period_expired",
                    "invoice_name": invoice_name,
                    "invoice_date": formatdate(invoice_info.posting_date),
                    "days_since": days_since_invoice,
                    "allowed_days": return_validity_days,
                    "message": _("Return period has expired")
                }

    return {"valid": True}


@frappe.whitelist()
def get_invoice_for_return(invoice_name):
    """Get invoice with return tracking - calculates remaining qty for each item.
    Also validates return validity period based on POS Settings.

    Returns the full invoice document with each item's qty adjusted to show
    only the remaining returnable quantity (original qty minus already returned).
    """
    from frappe.utils import date_diff, getdate
    from frappe.query_builder.functions import Sum, Abs, Coalesce

    # Validate invoice exists and get fields needed for return period check
    si = frappe.qb.DocType("Sales Invoice")
    invoice_check = (
        frappe.qb.from_(si)
        .select(si.pos_profile, si.posting_date)
        .where(si.name == invoice_name)
    ).run(as_dict=True)

    if not invoice_check:
        frappe.throw(_("Invoice {0} does not exist").format(invoice_name))

    invoice_info = invoice_check[0]

    # Check return validity period from POS Settings
    if invoice_info.pos_profile:
        return_validity_days = cint(
            frappe.db.get_value(
                "POS Next Settings",
                {"pos_profile": invoice_info.pos_profile},
                "return_validity_days"
            ) or 0
        )

        if return_validity_days > 0:
            days_since_invoice = date_diff(getdate(nowdate()), getdate(invoice_info.posting_date))
            if days_since_invoice > return_validity_days:
                frappe.throw(
                    _("Return period has expired. Invoice {0} was created {1} days ago. "
                      "Returns are only allowed within {2} days of purchase.").format(
                        invoice_name, days_since_invoice, return_validity_days
                    )
                )

    # Aggregate quantities already returned from previous return invoices.
    # Uses COALESCE to match by sales_invoice_item (row ID) first, then item_code as fallback.
    ret_si = frappe.qb.DocType("Sales Invoice")
    ret_item = frappe.qb.DocType("Sales Invoice Item")

    returned_qty_results = (
        frappe.qb.from_(ret_si)
        .inner_join(ret_item).on(ret_item.parent == ret_si.name)
        .select(
            Coalesce(ret_item.sales_invoice_item, ret_item.item_code).as_("key_field"),
            Sum(Abs(ret_item.qty)).as_("returned_qty")
        )
        .where(
            (ret_si.return_against == invoice_name)
            & (ret_si.docstatus == 1)
            & (ret_si.is_return == 1)
        )
        .groupby(Coalesce(ret_item.sales_invoice_item, ret_item.item_code))
    ).run(as_dict=True)

    returned_qty = {row["key_field"]: flt(row["returned_qty"]) for row in returned_qty_results}

    # Get the full invoice document (needed for complete response)
    invoice = frappe.get_doc("Sales Invoice", invoice_name)
    invoice_dict = invoice.as_dict()

    # Calculate remaining quantities
    updated_items = []
    for item in invoice_dict.get("items", []):
        # Check how much has been returned using the item's name (row ID)
        already_returned = returned_qty.get(item.name, 0)
        remaining_qty = flt(item.qty) - already_returned

        if remaining_qty > 0:
            item_copy = item.copy()
            item_copy["original_qty"] = item.qty
            item_copy["qty"] = remaining_qty
            item_copy["already_returned"] = already_returned
            updated_items.append(item_copy)

    invoice_dict["items"] = updated_items
    return invoice_dict


def _parse_item_wise_tax_detail(raw_detail):
    """Parse item_wise_tax_detail from string or dict format."""
    if not raw_detail:
        return {}
    if isinstance(raw_detail, str):
        return json.loads(raw_detail)
    return raw_detail


def _build_item_tax_map(taxes: list) -> dict:
    """Build item_code -> tax_amount map from taxes child table.

    Args:
        taxes: List of tax row dicts containing item_wise_tax_detail

    Returns:
        Dict mapping item_code to total tax amount (absolute value)

    Note:
        item_wise_tax_detail format: {"ITEM-CODE": [tax_rate, tax_amount]}
        Return documents have negative amounts, hence abs() is used.
    """
    from collections import defaultdict
    tax_map = defaultdict(float)

    for tax_row in taxes:
        try:
            details = _parse_item_wise_tax_detail(tax_row.get("item_wise_tax_detail"))
            for item_code, (_, tax_amount) in details.items():
                tax_map[item_code] += abs(flt(tax_amount))
        except (json.JSONDecodeError, TypeError, ValueError, KeyError):
            continue

    return dict(tax_map)


@frappe.whitelist()
def prepare_return_invoice(invoice_name, pos_opening_shift=None):
    """Prepare a return invoice using ERPNext's make_sales_return.

    This uses ERPNext's standard return document creation which properly copies
    all child tables including:
    - sales_team: For correct commission reversal on returned items
    - taxes: For correct tax reversal
    - Other child tables maintained by ERPNext

    The function validates:
    - Invoice exists and is submitted (docstatus = 1)
    - Invoice is not already a return
    - Return is within the validity period (if configured in POS Settings)

    Args:
        invoice_name: The original Sales Invoice name to create return against
        pos_opening_shift: The current POS Opening Shift name

    Returns:
        dict: The prepared return invoice document with:
            - items: Only items with remaining_qty > 0 (not fully returned)
            - _original_invoice: Reference data from original invoice (payments, amounts)
            - Each item includes original_qty, already_returned, and remaining_qty
    """
    from frappe.utils import date_diff, getdate
    from frappe.query_builder.functions import Sum, Abs, Coalesce
    from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

    # Validate invoice and get fields needed for return period check
    si = frappe.qb.DocType("Sales Invoice")
    invoice_check = (
        frappe.qb.from_(si)
        .select(
            si.docstatus,
            si.is_return,
            si.pos_profile,
            si.posting_date,
            si.is_pos,
            si.grand_total,
            si.paid_amount,
            si.outstanding_amount,
            si.customer,
            si.customer_name,
            si.net_total,
            si.total_taxes_and_charges
        )
        .where(si.name == invoice_name)
    ).run(as_dict=True)

    if not invoice_check:
        frappe.throw(_("Invoice {0} does not exist").format(invoice_name))

    invoice_info = invoice_check[0]

    # Validate docstatus
    if invoice_info.docstatus != 1:
        frappe.throw(_("Invoice must be submitted to create a return"))

    # Check if it's already a return
    if invoice_info.is_return:
        frappe.throw(_("Cannot create return against a return invoice"))

    # Check return validity period from POS Settings
    if invoice_info.pos_profile:
        return_validity_days = cint(
            frappe.db.get_value(
                "POS Next Settings",
                {"pos_profile": invoice_info.pos_profile},
                "return_validity_days"
            ) or 0
        )

        if return_validity_days > 0:
            days_since_invoice = date_diff(getdate(nowdate()), getdate(invoice_info.posting_date))
            if days_since_invoice > return_validity_days:
                frappe.throw(
                    _("Return period has expired. Invoice {0} was created {1} days ago. "
                      "Returns are only allowed within {2} days of purchase.").format(
                        invoice_name, days_since_invoice, return_validity_days
                    )
                )

    # Use ERPNext's make_sales_return to create properly mapped return document
    # This automatically copies sales_team, taxes, and other child tables
    return_doc = make_sales_return(invoice_name)

    # Set POS-specific fields
    if pos_opening_shift:
        return_doc.posa_pos_opening_shift = pos_opening_shift

    # Ensure POS flags are set
    return_doc.is_pos = invoice_info.is_pos
    return_doc.pos_profile = invoice_info.pos_profile

    # Aggregate quantities already returned from previous return invoices
    ret_si = frappe.qb.DocType("Sales Invoice")
    ret_item = frappe.qb.DocType("Sales Invoice Item")

    returned_qty_results = (
        frappe.qb.from_(ret_si)
        .inner_join(ret_item).on(ret_item.parent == ret_si.name)
        .select(
            Coalesce(ret_item.sales_invoice_item, ret_item.item_code).as_("key_field"),
            Sum(Abs(ret_item.qty)).as_("returned_qty")
        )
        .where(
            (ret_si.return_against == invoice_name)
            & (ret_si.docstatus == 1)
            & (ret_si.is_return == 1)
        )
        .groupby(Coalesce(ret_item.sales_invoice_item, ret_item.item_code))
    ).run(as_dict=True)

    returned_qty_map = {row["key_field"]: flt(row["returned_qty"]) for row in returned_qty_results}

    # Convert to dict and update items with remaining quantities
    return_dict = return_doc.as_dict()

    # Fetch original invoice payments for refund handling in frontend
    si_payment = frappe.qb.DocType("Sales Invoice Payment")
    payments_data = (
        frappe.qb.from_(si_payment)
        .select(
            si_payment.mode_of_payment,
            si_payment.amount,
            si_payment.base_amount,
            si_payment.account
        )
        .where(si_payment.parent == invoice_name)
    ).run(as_dict=True)

    # Include original invoice data for reference (payments, amounts, etc.)
    return_dict["_original_invoice"] = {
        "name": invoice_name,
        "grand_total": invoice_info.grand_total,
        "paid_amount": invoice_info.paid_amount,
        "outstanding_amount": invoice_info.outstanding_amount,
        "customer": invoice_info.customer,
        "customer_name": invoice_info.customer_name,
        "posting_date": invoice_info.posting_date,
        "payments": payments_data,
        "net_total": invoice_info.net_total,
        "total_taxes_and_charges": invoice_info.total_taxes_and_charges,
    }

    item_tax_map = _build_item_tax_map(return_dict.get("taxes", []))

    # Check if taxes are inclusive by inspecting the tax rows copied from the original
    # invoice (immutable after submission, unlike POS Settings which can change later).
    # Only consider percentage-based taxes (On Net Total, etc.) — Actual charge types
    # are never inclusive (same logic as sales_invoice_hooks.apply_tax_inclusive).
    applicable_taxes = [
        tax for tax in return_dict.get("taxes", [])
        if tax.get("charge_type") != "Actual"
    ]
    tax_inclusive = bool(applicable_taxes) and all(
        tax.get("included_in_print_rate") for tax in applicable_taxes
    )

    precision = cint(frappe.get_cached_value("System Settings", None, "currency_precision")) or 2

    def process_return_item(item):
        """Process single item for return, returns None if not returnable."""
        item_ref = item.get("sales_invoice_item") or item.get("item_code")
        original_qty = abs(flt(item.get("qty", 0)))
        remaining_qty = original_qty - returned_qty_map.get(item_ref, 0)

        if remaining_qty <= 0:
            return None

        # Get rate breakdown for display
        price_list_rate = flt(item.get("price_list_rate") or item.get("rate"), precision)
        net_rate = flt(item.get("net_rate") or item.get("rate"), precision)
        tax_per_unit = flt(item_tax_map.get(item.get("item_code"), 0) / original_qty, precision) if original_qty else 0

        # For inclusive taxes, use the original rate (already includes tax) to prevent
        # ERPNext from back-calculating and double-reducing the tax.
        # For exclusive taxes, use net_rate as before.
        if tax_inclusive:
            item_rate = flt(item.get("rate"), precision)
            rate_with_tax = item_rate
            # Both price_list_rate and rate are tax-inclusive, so discount is their difference
            discount_per_unit = flt(price_list_rate - item_rate, precision)
        else:
            item_rate = net_rate
            rate_with_tax = flt(net_rate + tax_per_unit, precision)
            discount_per_unit = flt(price_list_rate - net_rate, precision)

        return {
            **item,
            "original_qty": original_qty,
            "already_returned": original_qty - remaining_qty,
            "remaining_qty": remaining_qty,
            "qty": -remaining_qty,
            "price_list_rate": price_list_rate,
            "rate": item_rate,
            "discount_per_unit": discount_per_unit,
            "amount": flt(item_rate * -remaining_qty, precision),
            "tax_per_unit": tax_per_unit,
            "rate_with_tax": rate_with_tax,
            "tax_included_in_rate": tax_inclusive,
        }

    return_dict["items"] = [
        processed for item in return_dict.get("items", [])
        if (processed := process_return_item(item)) is not None
    ]

    # Check if all items have been fully returned
    if not return_dict["items"]:
        frappe.throw(_("All items from this invoice have already been returned"))

    return return_dict


@frappe.whitelist()
def search_invoices_for_return(
    invoice_name=None,
    company=None,
    customer_name=None,
    customer_id=None,
    mobile_no=None,
    from_date=None,
    to_date=None,
    min_amount=None,
    max_amount=None,
    page=1,
    doctype="Sales Invoice",
):
    """Search for invoices that can be returned with pagination.

    Supports filtering by:
    - invoice_name: Partial match on invoice number
    - company: Exact match
    - customer_name, customer_id, mobile_no: Partial match (OR condition)
    - from_date, to_date: Date range
    - min_amount, max_amount: Amount range

    Returns invoices with their items adjusted to show remaining returnable quantities.
    """
    from frappe.query_builder.functions import Sum, Abs, Count

    page = cint(page) or 1
    page_length = 100
    start = (page - 1) * page_length

    # Build main invoice query
    si = frappe.qb.DocType(doctype)

    # Start building the query
    query = (
        frappe.qb.from_(si)
        .select(
            si.name,
            si.customer,
            si.customer_name,
            si.posting_date,
            si.grand_total,
            si.status
        )
        .where(
            (si.docstatus == 1)
            & (si.is_return == 0)
        )
        .orderby(si.posting_date, order=frappe.qb.desc)
        .orderby(si.name, order=frappe.qb.desc)
        .limit(page_length)
        .offset(start)
    )

    # Add company filter
    if company:
        query = query.where(si.company == company)

    # Add invoice name filter
    if invoice_name:
        query = query.where(si.name.like(f"%{invoice_name}%"))

    # Add date range filters
    if from_date and to_date:
        query = query.where(si.posting_date.between(from_date, to_date))
    elif from_date:
        query = query.where(si.posting_date >= from_date)
    elif to_date:
        query = query.where(si.posting_date <= to_date)

    # Add amount filters
    if min_amount and max_amount:
        query = query.where(si.grand_total.between(float(min_amount), float(max_amount)))
    elif min_amount:
        query = query.where(si.grand_total >= float(min_amount))
    elif max_amount:
        query = query.where(si.grand_total <= float(max_amount))

    # Search customers matching any of the provided criteria (OR logic)
    if customer_name or customer_id or mobile_no:
        cust = frappe.qb.DocType("Customer")
        cust_query = frappe.qb.from_(cust).select(cust.name).limit(100)

        # Build OR conditions for customer search
        cust_conditions = []
        if customer_name:
            cust_conditions.append(cust.customer_name.like(f"%{customer_name}%"))
        if customer_id:
            cust_conditions.append(cust.name.like(f"%{customer_id}%"))
        if mobile_no:
            cust_conditions.append(cust.mobile_no.like(f"%{mobile_no}%"))

        # Combine with OR
        if cust_conditions:
            combined_condition = cust_conditions[0]
            for cond in cust_conditions[1:]:
                combined_condition = combined_condition | cond
            cust_query = cust_query.where(combined_condition)

        customers = cust_query.run(as_dict=True)
        customer_ids = [c.name for c in customers]

        if customer_ids:
            query = query.where(si.customer.isin(customer_ids))
        else:
            return {"invoices": [], "has_more": False}

    # Execute main query
    invoices_list = query.run(as_dict=True)

    if not invoices_list:
        return {"invoices": [], "has_more": False}

    invoice_names = [inv["name"] for inv in invoices_list]

    # Count total matching invoices for pagination
    count_query = (
        frappe.qb.from_(si)
        .select(Count(si.name).as_("total"))
        .where(
            (si.docstatus == 1)
            & (si.is_return == 0)
        )
    )

    # Re-apply the same filters for count
    if company:
        count_query = count_query.where(si.company == company)
    if invoice_name:
        count_query = count_query.where(si.name.like(f"%{invoice_name}%"))
    if from_date and to_date:
        count_query = count_query.where(si.posting_date.between(from_date, to_date))
    elif from_date:
        count_query = count_query.where(si.posting_date >= from_date)
    elif to_date:
        count_query = count_query.where(si.posting_date <= to_date)
    if min_amount and max_amount:
        count_query = count_query.where(si.grand_total.between(float(min_amount), float(max_amount)))
    elif min_amount:
        count_query = count_query.where(si.grand_total >= float(min_amount))
    elif max_amount:
        count_query = count_query.where(si.grand_total <= float(max_amount))
    if customer_name or customer_id or mobile_no:
        if customer_ids:
            count_query = count_query.where(si.customer.isin(customer_ids))

    count_result = count_query.run(as_dict=True)
    total_count = count_result[0].total if count_result else 0

    # Batch fetch returned quantities for all invoices in current page
    ret_si = frappe.qb.DocType(doctype)
    ret_item = frappe.qb.DocType(f"{doctype} Item")

    returned_qty_results = (
        frappe.qb.from_(ret_si)
        .inner_join(ret_item).on(ret_item.parent == ret_si.name)
        .select(
            ret_si.return_against.as_("invoice_name"),
            ret_item.item_code,
            Sum(Abs(ret_item.qty)).as_("returned_qty")
        )
        .where(
            (ret_si.return_against.isin(invoice_names))
            & (ret_si.docstatus == 1)
            & (ret_si.is_return == 1)
        )
        .groupby(ret_si.return_against, ret_item.item_code)
    ).run(as_dict=True)

    # Build a map of invoice_name -> {item_code: returned_qty}
    returned_qty_map = {}
    for row in returned_qty_results:
        inv_name = row["invoice_name"]
        if inv_name not in returned_qty_map:
            returned_qty_map[inv_name] = {}
        returned_qty_map[inv_name][row["item_code"]] = flt(row["returned_qty"])

    # Batch fetch all items for invoices in current page
    si_item = frappe.qb.DocType(f"{doctype} Item")
    all_items = (
        frappe.qb.from_(si_item)
        .select(
            si_item.parent,
            si_item.name,
            si_item.item_code,
            si_item.item_name,
            si_item.qty,
            si_item.rate,
            si_item.amount,
            si_item.stock_qty,
            si_item.uom,
            si_item.warehouse
        )
        .where(si_item.parent.isin(invoice_names))
        .orderby(si_item.idx)
    ).run(as_dict=True)

    # Group items by parent invoice
    items_by_invoice = {}
    for item in all_items:
        parent = item["parent"]
        if parent not in items_by_invoice:
            items_by_invoice[parent] = []
        items_by_invoice[parent].append(item)

    # Process and return results
    data = []
    for invoice in invoices_list:
        inv_name = invoice["name"]
        returned_qty = returned_qty_map.get(inv_name, {})
        items = items_by_invoice.get(inv_name, [])

        # Calculate remaining quantities
        filtered_items = []
        for item in items:
            already_returned = returned_qty.get(item["item_code"], 0)
            remaining_qty = flt(item["qty"]) - already_returned

            if remaining_qty > 0:
                new_item = item.copy()
                new_item["qty"] = remaining_qty
                new_item["amount"] = remaining_qty * flt(item["rate"])
                if item.get("stock_qty") and item.get("qty"):
                    new_item["stock_qty"] = flt(item["stock_qty"]) / flt(item["qty"]) * remaining_qty
                filtered_items.append(frappe._dict(new_item))

        # Only include invoices with returnable items
        if filtered_items or not returned_qty:
            invoice_data = frappe._dict(invoice)
            invoice_data["items"] = filtered_items if filtered_items else items
            data.append(invoice_data)

    # Check if there are more results
    has_more = (start + page_length) < total_count

    return {"invoices": data, "has_more": has_more}


# ==========================================
# Legacy/Helper Functions
# ==========================================


@frappe.whitelist()
def apply_offers(invoice_data, selected_offers=None):
    """Calculate and apply promotional offers using ERPNext Pricing Rules.

    Args:
            invoice_data (str | dict): Sales Invoice payload used for offer evaluation.
            selected_offers (str | list | None): Optional collection of Pricing Rule names.
                    When provided, results are filtered to only include these rules.
                    ERPNext handles all conflict resolution based on priority.
    """
    try:
        if isinstance(invoice_data, str):
            invoice_data = json.loads(invoice_data or "{}")

        invoice = frappe._dict(invoice_data or {})
        items = invoice.get("items") or []

        if isinstance(selected_offers, str):
            try:
                selected_offers = json.loads(selected_offers)
            except ValueError:
                selected_offers = [selected_offers]

        if isinstance(selected_offers, (list, tuple, set)):
            selected_offer_names = {
                cstr(name) for name in selected_offers if cstr(name)
            }
        else:
            selected_offer_names = set()

        if not items:
            return {"items": []}

        if not invoice.get("pos_profile") or not erpnext_apply_pricing_rule:
            # Either no POS profile supplied or ERPNext promotional engine unavailable
            return {"items": items}

        profile = frappe.get_cached_doc("POS Profile", invoice.get("pos_profile"))

        # Batch fetch all item details in a single query (reduces N queries to 1)
        item_codes = list({item.get("item_code") for item in items if item.get("item_code")})
        item_details_map = {}
        if item_codes:
            item_records = frappe.get_all(
                "Item",
                filters={"name": ["in", item_codes]},
                fields=["name", "item_name", "item_group", "brand", "stock_uom"],
            )
            item_details_map = {r.name: r for r in item_records}

        pricing_items = []
        index_map = []
        prepared_items = [frappe._dict(row) for row in items]

        for idx, item in enumerate(prepared_items):
            item_code = item.get("item_code")
            qty = flt(item.get("qty") or item.get("quantity") or 0)

            if not item_code or qty <= 0:
                continue

            # Use batch-fetched item details
            cached = item_details_map.get(item_code)

            conversion_factor = flt(item.get("conversion_factor") or 1) or 1
            price_list_rate = flt(item.get("price_list_rate") or item.get("rate") or 0)

            pricing_items.append(
                frappe._dict(
                    {
                        "doctype": "Sales Invoice Item",
                        "name": item.get("name") or f"POS-{idx}",
                        "item_code": item_code,
                        "item_name": (
                            cached.item_name if cached else item.get("item_name")
                        ),
                        "item_group": (
                            cached.item_group if cached else item.get("item_group")
                        ),
                        "brand": (cached.brand if cached else item.get("brand")),
                        "qty": qty,
                        "stock_qty": qty * conversion_factor,
                        "conversion_factor": conversion_factor,
                        "uom": item.get("uom")
                        or item.get("stock_uom")
                        or (cached.stock_uom if cached else None),
                        "stock_uom": item.get("stock_uom")
                        or (cached.stock_uom if cached else None),
                        "price_list_rate": price_list_rate,
                        "base_price_list_rate": price_list_rate,
                        "rate": flt(item.get("rate") or price_list_rate),
                        "base_rate": flt(item.get("rate") or price_list_rate),
                        "discount_percentage": 0,
                        "discount_amount": 0,
                        "warehouse": item.get("warehouse") or profile.warehouse,
                        "parenttype": invoice.get("doctype") or "Sales Invoice",
                    }
                )
            )
            index_map.append(idx)

            # Clear previously applied promotional metadata if the
            # current quantity can no longer satisfy the rule.
            item.discount_percentage = 0
            item.discount_amount = 0
            item.pricing_rules = []
            item.applied_promotional_schemes = []

        if not pricing_items:
            return {"items": items}

        company_currency = frappe.get_cached_value(
            "Company", profile.company, "default_currency"
        )

        # Get customer details if customer is provided
        customer = invoice.get("customer")
        customer_group = invoice.get("customer_group")
        territory = invoice.get("territory")

        if customer and not customer_group:
            # Fetch customer_group from customer
            try:
                customer_data = frappe.get_cached_value(
                    "Customer", customer, ["customer_group", "territory"], as_dict=1
                )
                if customer_data:
                    customer_group = customer_data.get("customer_group")
                    if not territory:
                        territory = customer_data.get("territory")
            except Exception as e:
                # Customer lookup failed, will use defaults
                frappe.log_error(
                    title="Customer Data Lookup",
                    message=f"Failed to fetch customer data for {customer}: {e}"
                )

        # If still no customer_group, use default
        if not customer_group:
            customer_group = "All Customer Groups"

        pricing_args = frappe._dict(
            {
                "doctype": invoice.get("doctype") or "Sales Invoice",
                "name": invoice.get("name") or "POS-INVOICE",
                "company": profile.company,
                "transaction_date": invoice.get("posting_date") or nowdate(),
                "posting_date": invoice.get("posting_date") or nowdate(),
                "currency": invoice.get("currency")
                or profile.get("currency")
                or company_currency,
                "conversion_rate": flt(invoice.get("conversion_rate") or 1) or 1,
                "plc_conversion_rate": flt(invoice.get("plc_conversion_rate") or 1)
                or 1,
                "price_list": invoice.get("price_list")
                or profile.get("selling_price_list"),
                "customer": customer,
                "customer_group": customer_group,
                "territory": territory,
                "items": pricing_items,
            }
        )

        # Call ERPNext pricing engine - it handles all conflicts based on priority
        #
        # Why we pass pricing_args twice:
        # - 1st param (args): ERPNext extracts and pops 'items' from this, then processes each item individually
        # - 2nd param (doc): Used by 'mixed_conditions' pricing rules to access the FULL items list
        #                    for quantity accumulation across different items in the same group
        #
        # Example: A rule "Buy 2 from Demo Item Group, get 10% off" with mixed_conditions=1
        # needs to see ALL items (1 Book + 1 Camera) to know total qty=2, not just each item's qty=1
        #
        # See: erpnext/accounts/doctype/pricing_rule/utils.py -> get_qty_and_rate_for_mixed_conditions()
        pricing_results = erpnext_apply_pricing_rule(pricing_args, doc=pricing_args) or []

        if not pricing_results:
            return {"items": items}

        raw_rule_names = set()
        for result in pricing_results:
            if not result:
                continue
            rules = []
            if erpnext_get_applied_pricing_rules:
                rules = erpnext_get_applied_pricing_rules(result.get("pricing_rules"))
            else:
                raw_rules = result.get("pricing_rules") or []
                if isinstance(raw_rules, str):
                    if raw_rules.startswith("["):
                        rules = json.loads(raw_rules)
                    else:
                        rules = [r.strip() for r in raw_rules.split(",") if r.strip()]
                elif isinstance(raw_rules, (list, tuple, set)):
                    rules = list(raw_rules)
            raw_rule_names.update(rules)

        # Build a map of applicable pricing rules from the ERPNext engine results.
        #
        # ERPNext has two types of pricing rules:
        #
        # 1. Promotional Scheme Rules (promotional_scheme is set):
        #    - Created automatically when a Promotional Scheme is saved
        #    - The scheme acts as a "template" that generates one or more Pricing Rules
        #    - Example: "Summer Sale" scheme creates "PRLE-0001", "PRLE-0002" rules
        #
        # 2. Standalone Pricing Rules (promotional_scheme is empty):
        #    - Created directly as Pricing Rule documents
        #    - Not linked to any Promotional Scheme
        #    - Example: A direct "10% off Item X" rule created in Pricing Rule doctype
        #
        # We include BOTH types for POS, but exclude coupon_code_based rules
        # (those require explicit coupon entry and are handled separately).
        #
        rule_map = {}
        if raw_rule_names:
            rule_records = frappe.get_all(
                "Pricing Rule",
                filters={"name": ["in", list(raw_rule_names)]},
                fields=[
                    "name",
                    "promotional_scheme",
                    "coupon_code_based",
                    "promotional_scheme_id",
                    "price_or_product_discount",
                ],
            )
            for record in rule_records:
                # Skip coupon-based rules (require explicit coupon code entry)
                if record.coupon_code_based:
                    continue

                # Include both promotional scheme rules and standalone pricing rules
                rule_map[record.name] = record

        if selected_offer_names:
            # Restrict available rules to the ones explicitly selected from the UI.
            rule_map = {
                name: details
                for name, details in rule_map.items()
                if name in selected_offer_names
            }

        if not rule_map:
            return {"items": items}

        applied_rules = set()
        free_items = []

        for result, item_index in zip(pricing_results, index_map):
            if not result:
                continue

            if erpnext_get_applied_pricing_rules:
                rule_names = erpnext_get_applied_pricing_rules(
                    result.get("pricing_rules")
                )
            else:
                raw_rules = result.get("pricing_rules") or []
                if isinstance(raw_rules, str):
                    if raw_rules.startswith("["):
                        rule_names = json.loads(raw_rules)
                    else:
                        rule_names = [
                            r.strip() for r in raw_rules.split(",") if r.strip()
                        ]
                elif isinstance(raw_rules, (list, tuple, set)):
                    rule_names = list(raw_rules)
                else:
                    rule_names = []

            applicable_rule_names = [
                name for name in rule_names or [] if name in rule_map
            ]

            if not applicable_rule_names:
                continue

            applied_rules.update(applicable_rule_names)

            item_doc = prepared_items[item_index]
            qty = flt(item_doc.get("qty") or item_doc.get("quantity") or 0)
            price_list_rate = flt(
                result.get("price_list_rate")
                or item_doc.get("price_list_rate")
                or item_doc.get("rate")
                or 0
            )

            # Get discount from result or fetch from pricing rule
            discount_percentage = flt(result.get("discount_percentage") or 0)
            per_unit_discount = flt(result.get("discount_amount") or 0)

            # If ERPNext didn't calculate discount (validate_applied_rule=1),
            # we need to fetch and apply it manually
            if (
                not discount_percentage
                and not per_unit_discount
                and applicable_rule_names
            ):
                for rule_name in applicable_rule_names:
                    rule_doc = rule_map.get(rule_name)
                    if not rule_doc:
                        continue

                    # Fetch full pricing rule to get discount values
                    full_rule = frappe.get_cached_doc("Pricing Rule", rule_name)

                    if (
                        full_rule.rate_or_discount == "Discount Percentage"
                        and full_rule.discount_percentage
                    ):
                        discount_percentage += flt(full_rule.discount_percentage)
                    elif (
                        full_rule.rate_or_discount == "Discount Amount"
                        and full_rule.discount_amount
                    ):
                        per_unit_discount += flt(full_rule.discount_amount)
                    elif full_rule.rate_or_discount == "Rate" and full_rule.rate:
                        # Apply fixed rate
                        price_list_rate = flt(full_rule.rate)

            line_discount_amount = 0
            if discount_percentage and qty and price_list_rate:
                line_discount_amount = price_list_rate * qty * discount_percentage / 100
            elif per_unit_discount and qty:
                line_discount_amount = per_unit_discount * qty
            else:
                line_discount_amount = per_unit_discount

            if (
                not discount_percentage
                and line_discount_amount
                and qty
                and price_list_rate
            ):
                base_amount = price_list_rate * qty
                if base_amount:
                    discount_percentage = (line_discount_amount / base_amount) * 100

            item_doc.discount_percentage = discount_percentage
            item_doc.discount_amount = line_discount_amount
            item_doc.price_list_rate = price_list_rate
            item_doc.rate = flt(item_doc.get("rate") or price_list_rate)
            # ERPNext expects pricing_rules as comma-separated string, not a list
            item_doc.pricing_rules = ",".join(applicable_rule_names) if applicable_rule_names else ""

            item_doc.applied_promotional_schemes = list(
                {
                    rule_map[name].promotional_scheme
                    for name in applicable_rule_names
                    if rule_map[name].promotional_scheme
                }
            )

            for free_item in result.get("free_item_data") or []:
                rule_name = free_item.get("pricing_rules")
                if not rule_name or rule_name not in rule_map:
                    continue
                free_item_doc = frappe._dict(free_item)
                free_item_doc.applied_promotional_scheme = rule_map[
                    rule_name
                ].promotional_scheme
                free_items.append(free_item_doc)

        return {
            "items": [dict(item) for item in prepared_items],
            "free_items": [dict(item) for item in free_items],
            "applied_pricing_rules": sorted(applied_rules),
        }
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Apply Offers Error")
        frappe.throw(_("Error applying offers: {0}").format(str(e)))


@frappe.whitelist()
def process_return_by_cancel(invoice_name, returned_items, pos_opening_shift=None, pos_profile=None, return_reason=None):
    """Process a return by cancelling the original invoice.

    If there are remaining items (not all returned), a new Sales Invoice
    is created with only the remaining items.

    Args:
        invoice_name: Original Sales Invoice name
        returned_items: JSON list of returned items with sales_invoice_item and return_qty
        pos_opening_shift: Current POS Opening Shift
        pos_profile: POS Profile (fallback if original doesn't have one)
        return_reason: Optional reason for the return

    Returns:
        dict: cancelled_invoice, new_invoice (if any), has_remaining_items
    """
    import json

    returned_items = json.loads(returned_items) if isinstance(returned_items, str) else returned_items

    original = frappe.get_doc("Sales Invoice", invoice_name)
    if original.docstatus != 1:
        frappe.throw(_("Invoice must be submitted to process a return"))

    # Build map of returned items by row name or item_code
    returned_map = {}
    for item in returned_items:
        key = item.get("sales_invoice_item") or item.get("name") or item.get("item_code")
        returned_map[key] = flt(item.get("return_qty", 0))

    # Determine remaining items
    remaining_items = []
    for item in original.items:
        returned_qty = returned_map.get(item.name, 0)
        if returned_qty == 0:
            returned_qty = returned_map.get(item.item_code, 0)

        remaining_qty = flt(item.qty) - returned_qty
        if remaining_qty > 0:
            remaining_items.append({
                "item_code": item.item_code,
                "item_name": item.item_name,
                "qty": remaining_qty,
                "rate": flt(item.rate),
                "price_list_rate": flt(item.price_list_rate),
                "discount_percentage": flt(item.discount_percentage),
                "warehouse": item.warehouse,
                "uom": item.uom,
                "conversion_factor": flt(item.conversion_factor or 1),
                "branch": item.branch,
            })

    # Cancel the original invoice
    try:
        original.cancel()
    except Exception as e:
        frappe.log_error(
            title="Process Return by Cancel Error",
            message=f"Failed to cancel invoice {invoice_name}: {str(e)}\n{frappe.get_traceback()}"
        )
        frappe.throw(_("Failed to cancel invoice {0}: {1}").format(invoice_name, str(e)))

    new_invoice_name = None
    if remaining_items:
        # Build proportional payments based on original invoice payments.
        # If the original had no payments (credit sale), the new invoice
        # also has no payments.
        original_payments = original.get("payments") or []
        original_total = flt(original.grand_total)
        new_payments = []
        if original_payments and original_total > 0:
            # Proportional payments: new invoice total / original grand_total
            new_total = sum(
                flt(it["qty"]) * flt(it["rate"]) for it in remaining_items
            )
            ratio = new_total / original_total if original_total else 0
            for p in original_payments:
                p_amount = flt(p.get("amount", 0)) * ratio
                if p_amount > 0:
                    new_payments.append({
                        "mode_of_payment": p.get("mode_of_payment"),
                        "amount": round(p_amount, 2),
                    })

        new_invoice_data = {
            "doctype": "Sales Invoice",
            "customer": original.customer,
            "company": original.company,
            "pos_profile": original.pos_profile or pos_profile,
            "is_pos": 1,
            "update_stock": 1,
            "posting_date": frappe.utils.nowdate(),
            "posting_time": frappe.utils.nowtime(),
            "set_posting_time": 1,
            "items": remaining_items,
            "payments": new_payments,
            "remarks": return_reason or _("Amended from {0}").format(invoice_name),
        }

        if original.branch:
            new_invoice_data["branch"] = original.branch

        # Copy sales team
        if original.sales_team:
            new_invoice_data["sales_team"] = []
            for member in original.sales_team:
                new_invoice_data["sales_team"].append({
                    "sales_person": member.sales_person,
                    "allocated_percentage": flt(member.allocated_percentage),
                })

        # Use standard submit flow to create and submit the new invoice
        result = submit_invoice(invoice=json.dumps(new_invoice_data), data="{}")
        if result and isinstance(result, dict):
            new_invoice_name = result.get("name")

    return {
        "cancelled_invoice": invoice_name,
        "new_invoice": new_invoice_name,
        "has_remaining_items": bool(remaining_items),
    }
