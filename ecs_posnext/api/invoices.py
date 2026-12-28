# -*- coding: utf-8 -*-
# Copyright (c) 2025, BrainWise and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import json
import frappe
from frappe import _
from frappe.utils import flt, cint, nowdate, nowtime, get_datetime, cstr
from erpnext.stock.doctype.batch.batch import get_batch_qty, get_batch_no
from erpnext.accounts.doctype.sales_invoice.sales_invoice import get_bank_cash_account
from ecs_posnext.api.offers import AllowedBranchFetcher, is_offer_allowed_for_branch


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
FIELD_ALLOW_ADDITIONAL_DISCOUNT = "allow_user_to_edit_additional_discount"
FIELD_DISABLE_ROUNDED_TOTAL = "disable_rounded_total"
FIELD_ALLOW_NEGATIVE_STOCK = "allow_negative_stock"

# Doctypes
DOCTYPE_SALES_INVOICE = "Sales Invoice"
DOCTYPE_POS_SETTINGS = "POS Settings"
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

    # Validate rate is positive
    if item_rate <= 0:
        return {
            "valid": False,
            "message": _("Rate for item {0} must be greater than zero").format(item_code)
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


def get_discount_eligible_total(invoice_doc):
    """Order total the invoice-level additional discount is measured against.

    Every line counts except items flagged `custom_not_included`, which mirrors the
    base the POS payment dialog uses (`discountEligibleSubtotal`). The flag is read
    from the Item master rather than the request, so a crafted payload cannot widen
    the base to slip a bigger discount through.
    """
    items = invoice_doc.get("items") or []
    item_codes = list({item.get(FIELD_ITEM_CODE) for item in items if item.get(FIELD_ITEM_CODE)})

    excluded = set()
    if item_codes and frappe.get_meta("Item").has_field("custom_not_included"):
        excluded = set(
            frappe.get_all(
                "Item",
                filters={"name": ["in", item_codes], "custom_not_included": 1},
                pluck="name",
            )
        )

    total = 0.0
    for item in items:
        if item.get(FIELD_ITEM_CODE) in excluded:
            continue
        # A manually edited line is worth what the cashier set it to; everything else
        # is measured at catalog price. Same rule as the dialog, so both sides agree.
        if cint(item.get(FIELD_IS_RATE_MANUALLY_EDITED) or 0):
            rate = flt(item.get(FIELD_RATE) or 0)
        else:
            rate = flt(item.get(FIELD_PRICE_LIST_RATE) or 0) or flt(item.get(FIELD_RATE) or 0)
        total += flt(rate) * flt(item.get("qty") or 0)

    return flt(total, 2)


def validate_additional_discount(
    invoice_doc, pos_profile=None, pos_settings_cache=None, existing_discount=0
):
    """Validate the invoice-level additional discount against POS Settings.

    Two separate rules, in order:

    1. `allow_user_to_edit_additional_discount` gates the feature. Where it is off
       the discount is simply not available — the profile may not introduce one or
       raise an existing one. (It may keep or reduce what is already on a draft, so
       editing an order that was discounted elsewhere never dead-ends.)
    2. `max_discount_allowed` caps what an enabled profile may give. The cap is a
       percentage, so a fixed-amount discount is checked against what that percentage
       is worth on this order — a 30% cap means the amount may not exceed 30% of the
       discount-eligible total, and both entry methods in the payment dialog hit the
       same ceiling.

    Both are re-checked here because the client can be bypassed.

    Returns a dict with 'valid' and, when invalid, a 'message'.
    """
    discount_amount = flt(invoice_doc.get("discount_amount") or 0)

    # Nothing given away (a return carries a negative discount) — nothing to check.
    if discount_amount <= 0:
        return {"valid": True}

    if not pos_profile:
        return {"valid": True}

    pos_settings = pos_settings_cache
    if pos_settings is None or FIELD_ALLOW_ADDITIONAL_DISCOUNT not in pos_settings:
        pos_settings = frappe.db.get_value(
            DOCTYPE_POS_SETTINGS,
            {"pos_profile": pos_profile},
            [FIELD_MAX_DISCOUNT_ALLOWED, FIELD_ALLOW_ADDITIONAL_DISCOUNT],
            as_dict=True,
        )

    # A profile with no POS Settings record falls to the field default, which is off.
    allowed = cint((pos_settings or {}).get(FIELD_ALLOW_ADDITIONAL_DISCOUNT) or 0)
    if not allowed and discount_amount - flt(existing_discount or 0) > 0.01:
        return {
            "valid": False,
            "message": _(
                "Additional discount is not enabled for POS Profile {0}."
            ).format(pos_profile),
        }

    max_discount = flt((pos_settings or {}).get(FIELD_MAX_DISCOUNT_ALLOWED) or 0)
    if max_discount <= 0:
        return {"valid": True}  # no cap configured

    eligible_total = get_discount_eligible_total(invoice_doc)
    if eligible_total <= 0:
        return {
            "valid": False,
            "message": _("A discount of {0} cannot be applied: no discountable items on this order.").format(
                frappe.format_value(discount_amount, {"fieldtype": "Currency"})
            ),
        }

    max_amount = flt(eligible_total * max_discount / 100, 2)

    # The client rounds to 2 decimals; allow that much slack before rejecting.
    if discount_amount - max_amount > 0.01:
        applied_pct = flt(discount_amount / eligible_total * 100, 2)
        return {
            "valid": False,
            "message": _(
                "Additional discount of {0} is {1}% of the order, which exceeds the maximum allowed discount of {2}% ({3})."
            ).format(
                frappe.format_value(discount_amount, {"fieldtype": "Currency"}),
                applied_pct,
                max_discount,
                frappe.format_value(max_amount, {"fieldtype": "Currency"}),
            ),
        }

    return {"valid": True}


def recursive_sanitize(data):
    """Recursively sanitize dictionaries and lists to replace "None", "null", 
    and "undefined" strings with None for common identifier fields.
    """
    if isinstance(data, dict):
        # Fields that are common candidates for causing DoesNotExistErrors
        identifier_keys = ["name", "pos_profile", "offline_id", "return_against", "doctype", "customer"]
        
        for key in list(data.keys()):
            val = data[key]
            
            # Sanitize identifier fields
            if key in identifier_keys:
                if isinstance(val, str) and val.strip() in ["None", "null", "undefined", ""]:
                    data[key] = None
                elif val is False:
                    data[key] = None
            
            # Recurse into nested structures
            if isinstance(val, (dict, list)):
                recursive_sanitize(val)
                
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, (dict, list)):
                recursive_sanitize(item)
    
    return data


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
            f"Invalid pricing_rules JSON: {stripped[:100]}",
            "Pricing Rules Normalization"
        )
        return ""

    return ""


def get_payment_account(mode_of_payment, company):
    """
    Get account for mode of payment.
    Tries multiple fallback methods to find a suitable account.
    Results are cached per-request via frappe.local to avoid repeated DB lookups.
    """
    # Per-request cache: avoid repeated DB lookups for the same mode_of_payment + company
    cache_attr = "_payment_account_cache"
    if not hasattr(frappe.local, cache_attr):
        frappe.local._payment_account_cache = {}
    cache_key = (mode_of_payment, company)
    if cache_key in frappe.local._payment_account_cache:
        return frappe.local._payment_account_cache[cache_key]

    def _cache_and_return(result):
        frappe.local._payment_account_cache[cache_key] = result
        return result

    # Try 1: Mode of Payment Account table
    account = frappe.db.get_value(
        "Mode of Payment Account",
        {"parent": mode_of_payment, "company": company},
        "default_account",
    )
    if account:
        return _cache_and_return({"account": account})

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
        return _cache_and_return({"account": account[0].default_account})

    # Try 3: Company default cash account (for cash payments)
    if "cash" in mode_of_payment.lower():
        account = frappe.get_value("Company", company, "default_cash_account")
        if account:
            return _cache_and_return({"account": account})

    # Try 4: Company default bank account
    account = frappe.get_value("Company", company, "default_bank_account")
    if account:
        return _cache_and_return({"account": account})

    # Try 5: Any Cash/Bank account for the company
    account = frappe.db.get_value(
        "Account",
        {"company": company, "account_type": ["in", ["Cash", "Bank"]], "is_group": 0},
        "name",
    )
    if account:
        return _cache_and_return({"account": account})

    # No account found - throw error
    frappe.throw(
        _(
            "Please set default Cash or Bank account in Mode of Payment {0} or set default accounts in Company {1}"
        ).format(mode_of_payment, company),
        title=_("Missing Account"),
    )


# ==========================================
# Stock Validation Functions
# ==========================================


def _get_available_stock(item):
    """Return available stock qty for an item row."""
    warehouse = item.get("warehouse")
    batch_no = item.get("batch_no")
    item_code = item.get("item_code")

    if not item_code or not warehouse:
        return 0

    if batch_no:
        return get_batch_qty(batch_no, warehouse) or 0

    # Get stock from Bin
    bin_qty = frappe.db.get_value(
        "Bin", {"item_code": item_code, "warehouse": warehouse}, "actual_qty"
    )
    return flt(bin_qty) or 0


def _collect_stock_errors(items):
    """Return list of items exceeding available stock.

    Uses batch SQL to fetch all non-batch stock in a single query
    instead of N individual queries.
    """
    errors = []

    # Separate batch items (need individual API calls) from non-batch items (can batch query)
    non_batch_items = []
    batch_items = []
    for d in items:
        if flt(d.get("qty")) < 0:
            continue
        if not d.get("item_code") or not d.get("warehouse"):
            continue
        if d.get("batch_no"):
            batch_items.append(d)
        else:
            non_batch_items.append(d)

    # Batch query: fetch all non-batch stock in a single SQL
    bin_stock = {}
    if non_batch_items:
        # Build unique (item_code, warehouse) pairs
        pairs = list({(d.get("item_code"), d.get("warehouse")) for d in non_batch_items})
        if pairs:
            conditions = " OR ".join(
                ["(item_code = %s AND warehouse = %s)"] * len(pairs)
            )
            flat_params = [v for pair in pairs for v in pair]
            rows = frappe.db.sql(
                f"SELECT item_code, warehouse, actual_qty FROM `tabBin` WHERE {conditions}",
                flat_params,
                as_dict=True,
            )
            for row in rows:
                bin_stock[(row.item_code, row.warehouse)] = flt(row.actual_qty)

    # Check non-batch items against batch-fetched stock
    for d in non_batch_items:
        available = bin_stock.get((d.get("item_code"), d.get("warehouse")), 0)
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

    # Check batch items individually (ERPNext API limitation)
    for d in batch_items:
        available = get_batch_qty(d.get("batch_no"), d.get("warehouse")) or 0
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
                "POS Settings",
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


def _stock_error_message(invoice_doc, errors):
    """Short text for the cashier: which sold items cannot be made from the stock we have."""
    short = {e["item_code"] for e in errors}
    parents = {p.parent_item for p in (invoice_doc.get("packed_items") or []) if p.item_code in short}
    names, seen = [], set()
    for it in invoice_doc.items:
        if it.item_code in seen:
            continue
        seen.add(it.item_code)
        if it.item_code in parents or it.item_code in short:
            names.append(it.get("item_name") or it.item_code)
    if not names:
        names = [frappe.get_cached_value("Item", c, "item_name") or c for c in sorted(short)]
    more = f" (و{len(names) - 8} أصناف أخرى)" if len(names) > 8 else ""
    return "الأصناف دي غير متاحة في المخزون: " + "، ".join(names[:8]) + more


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
        items_to_check.extend(
            d.as_dict()
            for d in invoice_doc.packed_items
            if d.get("item_code") != d.get("parent_item")
            and frappe.get_cached_value("Item", d.get("item_code"), "is_stock_item")
        )

    # Check for stock errors
    errors = _collect_stock_errors(items_to_check)

    # Throw error if stock insufficient and blocking is enabled
    if errors and _should_block(invoice_doc.pos_profile):
        frappe.throw(_stock_error_message(invoice_doc, errors), frappe.ValidationError)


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
                "POS Settings",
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


def _apply_cost_center(invoice_doc):
    """
    Set the invoice Cost Center from the POS Profile of the branch that fulfils it.

    A Call Center order keeps the Call Center's own opening shift, so that shift's
    profile put every target branch's sale on Smouha - M while its stock, business
    day and kitchen were Sidi Beshr's. The branch (Target Branch, or the profile's
    own branch) decides; the opening shift's profile is only the fallback for an
    invoice with no branch. Applied to the header and every item so the whole
    invoice posts consistently.
    """
    cost_center = _get_branch_cost_center(invoice_doc.get("branch"))

    if not cost_center:
        opening_shift = invoice_doc.get("posa_pos_opening_shift")
        if isinstance(opening_shift, dict):
            opening_shift = opening_shift.get("name")
        shift_profile = opening_shift and frappe.db.get_value("POS Opening Shift", opening_shift, "pos_profile")
        cost_center = shift_profile and frappe.db.get_value("POS Profile", shift_profile, "cost_center")

    if not cost_center:
        return

    invoice_doc.cost_center = cost_center
    for item in invoice_doc.get("items", []):
        item.cost_center = cost_center


def _get_branch_warehouse(branch):
    """Warehouse of the POS Profile that belongs to this branch."""
    if not branch:
        return None
    return frappe.db.get_value(
        "POS Profile", {"branch": branch, "disabled": 0}, "warehouse"
    )


def _get_branch_cost_center(branch):
    """Cost Center of the POS Profile that belongs to this branch."""
    if not branch:
        return None
    return frappe.db.get_value(
        "POS Profile", {"branch": branch, "disabled": 0}, "cost_center"
    )


def _apply_branch_warehouse(invoice_doc, branch):
    """Point every line at the branch's warehouse.

    Call this AFTER set_missing_values(). ERPNext's set_pos_fields() calls
    get_pos_profile_item_details(..., update_data=True), which unconditionally
    re-stamps the POS Profile's warehouse onto every item, so anything set before
    that is discarded.
    """
    branch_warehouse = _get_branch_warehouse(branch)
    if not branch_warehouse:
        return

    for item in invoice_doc.get("items", []):
        item.warehouse = branch_warehouse

    for p_item in invoice_doc.get("packed_items", []):
        p_item.warehouse = branch_warehouse


def _get_bundle_for(item_code):
    """Product Bundle that defines what item_code deducts from stock.

    A non-stock variant without its own bundle uses its template's recipe.
    """
    bundle = frappe.db.get_value("Product Bundle", {"new_item_code": item_code}, "name")
    if bundle:
        return bundle
    variant_of, is_stock_item = frappe.get_cached_value("Item", item_code, ["variant_of", "is_stock_item"]) or (None, 0)
    if variant_of and not is_stock_item:
        return frappe.db.get_value("Product Bundle", {"new_item_code": variant_of}, "name")
    return None


def _picked_packed_rows(components, factor=1.0):
    """[(item_code, qty, uom)] that picked components take from stock, per unit of the line.

    Same walk as getPackedItemsForSubmission() in the POS: a nested combo takes its own
    picks, a recipe item its ingredients minus the removed ones, anything else itself."""
    rows = []
    for comp in components if isinstance(components, list) else []:
        if not isinstance(comp, dict) or not comp.get("item_code") or cint(comp.get("removed")):
            continue
        qty = flt(comp.get("quantity") or comp.get("qty") or 1) * factor
        if comp.get("components"):
            rows += _picked_packed_rows(comp["components"], qty)
        elif comp.get("ingredients"):
            removed = comp.get("removed_ingredients") or []
            for ing in comp["ingredients"]:
                if ing.get("item_code") and ing["item_code"] not in removed:
                    rows.append((ing["item_code"], flt(ing.get("qty") or ing.get("quantity") or 1) * qty,
                                 ing.get("uom") or ing.get("stock_uom")))
        else:
            rows.append((comp["item_code"], qty, comp.get("uom") or comp.get("stock_uom")))
        for addon in comp.get("selected_addons") or []:
            if isinstance(addon, dict) and addon.get("item_code"):
                rows.append((addon["item_code"], flt(addon.get("qty") or 1) * qty,
                             addon.get("uom") or addon.get("stock_uom")))
    return rows


def _picks_of_line(item):
    """[(item_code, qty, uom)] of the picks saved on an invoice line, without what the customer removed."""
    try:
        picks = frappe.parse_json(item.get("custom_selected_components")) or []
        removed = frappe.parse_json(item.get("removed_ingredients") or "[]") or []
    except (ValueError, TypeError):
        return []
    return _picked_packed_rows(
        [c for c in picks if isinstance(c, dict) and c.get("item_code") not in removed]
        if isinstance(picks, list) else []
    )


def _complete_combo_lines(invoice_doc, saved_items=None, offline=False):
    """A combo line must never reach stock without its contents.

    Stock is deducted from packed_items only, so a combo that arrives without its picks
    sells and deducts nothing. In order: take the picks on the line itself, when only their
    stock rows are missing; else the picks saved on the draft being edited;
    else, when nothing in the combo is left to choose, take its Fixed / Default Selected
    items; else refuse the order. An offline sale already happened, so it is only logged."""
    if invoice_doc.get("is_return"):
        return
    covered = {cstr(p.get("posa_row_id")) for p in invoice_doc.get("packed_items", []) if p.get("posa_row_id")}
    unnamed = {p.get("parent_item") for p in invoice_doc.get("packed_items", []) if not p.get("posa_row_id")}

    def add_rows(item, rows):
        if not rows:
            return
        if not item.get("posa_row_id"):
            item.posa_row_id = "row-srv-{0}".format(frappe.generate_hash(length=10))
        for item_code, qty, uom in rows:
            # Per unit of the line; multiplied by the line qty in _prepare_invoice_doc
            invoice_doc.append("packed_items", {
                "parent_item": item.item_code,
                "item_code": item_code,
                "qty": qty,
                "posa_row_id": item.posa_row_id,
                "warehouse": item.get("warehouse"),
                "uom": uom or frappe.get_cached_value("Item", item_code, "stock_uom"),
                "conversion_factor": 1.0,
                "rate": 0,
            })

    for item in invoice_doc.get("items", []):
        row_id = cstr(item.get("posa_row_id"))
        if not item.item_code or (row_id and row_id in covered):
            continue
        if item.get("custom_selected_components"):
            # Picked on the line, but its stock rows did not come with it
            if item.item_code not in unnamed:
                add_rows(item, _picks_of_line(item))
            continue
        options = frappe.get_all(
            "Combo Component",
            filters={"parent": item.item_code, "parenttype": "Item", "paused": 0, "section_paused": 0},
            fields=["item_code", "qty", "section_name", "is_fixed", "default_selected"],
            order_by="idx",
        )
        if not options:
            continue

        saved = next((
            s for s in saved_items or []
            if s.item_code == item.item_code and s.custom_selected_components
            and row_id and row_id in (cstr(s.name), cstr(s.posa_row_id))
        ), None)
        rows = []
        if saved:
            item.custom_selected_components = saved.custom_selected_components
            if not item.get("removed_ingredients"):
                item.removed_ingredients = saved.removed_ingredients
            try:
                rows = _picked_packed_rows(json.loads(saved.custom_selected_components))
            except (ValueError, TypeError):
                rows = []
        else:
            own = [o for o in options if cint(o.is_fixed) or cint(o.default_selected)]
            sections = {cstr(o.section_name) for o in options}
            if sections == {cstr(o.section_name) for o in own}:
                rows = [(o.item_code, flt(o.qty) or 1, None) for o in own]
        if not rows:
            message = _("Choose the contents of {0} again: remove it from the order and add it.").format(
                item.get("item_name") or item.item_code
            )
            if not offline:
                frappe.throw(message, title=_("Missing Choices"))
            frappe.log_error(message, "POS Combo Without Picks")
            continue

        add_rows(item, rows)


def _add_missing_line_packed_items(invoice_doc):
    """Give every invoice line that the POS sent no packed rows for a row of its own.

    Stock is deducted from packed_items only (CustomSalesInvoice.get_item_list), so
    without this a plain stock item, or a recipe item whose ingredients the POS did
    not know, would deduct nothing. The bundle expansion later turns a recipe row
    into its ingredients; a non-stock row is ignored by the stock ledger.
    """
    covered = {
        cstr(p.get("posa_row_id"))
        for p in invoice_doc.get("packed_items", [])
        if p.get("posa_row_id")
    }
    for item in invoice_doc.get("items", []):
        row_id = cstr(item.get("posa_row_id"))
        if not item.item_code or (row_id and row_id in covered):
            continue
        if not row_id and any(p.get("parent_item") == item.item_code for p in invoice_doc.get("packed_items", [])):
            continue
        # Rows with a posa_row_id are per unit and get multiplied by the line qty below
        invoice_doc.append("packed_items", {
            "parent_item": item.item_code,
            "item_code": item.item_code,
            "qty": 1 if row_id else flt(item.qty),
            "posa_row_id": row_id or None,
            "warehouse": item.get("warehouse"),
            "uom": item.get("stock_uom") or item.get("uom"),
            "conversion_factor": 1.0,
            "rate": 0,
        })


PACKAGING_ROW_PREFIX = "pkg:"


def _get_item_packaging(item_code, order_type):
    """Packaging rows configured on the item (or its template) for an order type.

    The product editor keeps one "Takeaway / Delivery / Talabat" list, saved to both
    packaging_takeaway and packaging_delivery; packaging_delivery is only read as a
    fallback for items saved before the two were merged.
    """
    item = frappe.get_cached_doc("Item", item_code)
    if order_type == "Dine In":
        rows = item.get("packaging_dinein") or []
    else:
        rows = item.get("packaging_takeaway") or item.get("packaging_delivery") or []
    if not rows and item.variant_of:
        return _get_item_packaging(item.variant_of, order_type)
    return rows


def _append_packaging_items(invoice_doc):
    """Issue each sold item's packaging from stock via packed_items.

    Packed items are what the stock ledger reads (see CustomSalesInvoice.get_item_list)
    and are never shown on KDS, which builds tickets from invoice items only.
    """
    # Drop rows from a previous save of this draft so they aren't doubled
    for p_item in list(invoice_doc.get("packed_items", [])):
        if cstr(p_item.get("posa_row_id")).startswith(PACKAGING_ROW_PREFIX):
            invoice_doc.packed_items.remove(p_item)

    order_type = invoice_doc.get("custom_order_type")
    if not order_type or invoice_doc.get("is_return"):
        return

    for item in invoice_doc.get("items", []):
        if not item.item_code or flt(item.qty) <= 0:
            continue
        row_id = PACKAGING_ROW_PREFIX + cstr(item.get("posa_row_id"))
        _append_item_packaging(invoice_doc, item, item.item_code, order_type, flt(item.qty), row_id)

        # Every level of a combo carries its own packaging (the sandwich's wrap, the rice
        # box inside a meal…), not only the outer item.
        components = item.get("custom_selected_components")
        if components:
            try:
                components = json.loads(components) if isinstance(components, str) else components
            except (ValueError, TypeError):
                components = []
            _append_component_packaging(invoice_doc, item, components, order_type, flt(item.qty), row_id)


def _append_component_packaging(invoice_doc, item, components, order_type, factor, row_id, depth=0):
    """Packaging of each picked component (and its add-ons), recursing into nested combos.

    A component's quantity is per unit of its parent, so it is multiplied down the tree.
    Fixed items the cashier marked "Without" were not served and take no packaging.
    """
    if depth >= 10 or not isinstance(components, list):
        return
    for comp in components:
        if not isinstance(comp, dict) or not comp.get("item_code") or cint(comp.get("removed")):
            continue
        qty = flt(comp.get("quantity") or comp.get("qty") or 1) * factor
        _append_item_packaging(invoice_doc, item, comp["item_code"], order_type, qty, row_id)
        for addon in comp.get("selected_addons") or []:
            if isinstance(addon, dict) and addon.get("item_code"):
                _append_item_packaging(
                    invoice_doc, item, addon["item_code"], order_type, flt(addon.get("qty") or 1) * qty, row_id
                )
        _append_component_packaging(
            invoice_doc, item, comp.get("components") or [], order_type, qty, row_id, depth + 1
        )


def _append_item_packaging(invoice_doc, item, item_code, order_type, qty, row_id):
    """Add packed rows for one item's packaging, for `qty` units of it on invoice line `item`."""
    try:
        packaging = _get_item_packaging(item_code, order_type)
    except frappe.DoesNotExistError:
        return  # a component code that no longer exists must not block the sale
    for pkg in packaging:
        if not pkg.item_code:
            continue
        stock_uom = frappe.get_cached_value("Item", pkg.item_code, "stock_uom")
        conversion_factor = 1.0
        if pkg.uom and pkg.uom != stock_uom:
            conversion_factor = flt(frappe.db.get_value(
                "UOM Conversion Detail",
                {"parent": pkg.item_code, "uom": pkg.uom},
                "conversion_factor",
            )) or 1.0
        invoice_doc.append("packed_items", {
            "parent_item": item.item_code,
            "item_code": pkg.item_code,
            "qty": flt(pkg.qty or 1) * conversion_factor * qty,
            "uom": stock_uom,
            "conversion_factor": 1.0,
            "posa_row_id": row_id,
            "warehouse": item.get("warehouse"),
            "rate": 0,
        })


def _fill_missing_packed_items(invoice_doc):
    """Add Product Bundle rows for non-combo lines that arrived without any packed items.

    Quantities are final (already multiplied by the line qty), and ingredients listed
    in the line's removed_ingredients are skipped. Nested bundles are expanded later
    by the recursive pass in _prepare_invoice_doc.
    """
    from ecs_posnext.api.items import _get_bundle_ingredients

    covered = {p.get("posa_row_id") for p in invoice_doc.get("packed_items", []) if p.get("posa_row_id")}

    for item in invoice_doc.get("items", []):
        if item.get("custom_selected_components"):
            continue  # combos: components come from the client's selection
        if item.get("posa_row_id") and item.posa_row_id in covered:
            continue
        # Already given a row of its own by _add_missing_line_packed_items
        if not item.get("posa_row_id") and any(
            p.get("parent_item") == item.item_code for p in invoice_doc.get("packed_items", [])
        ):
            continue

        ingredients = _get_bundle_ingredients(item.item_code)
        if not ingredients:
            continue

        removed = []
        if item.get("removed_ingredients"):
            try:
                removed = json.loads(item.removed_ingredients)
                if not isinstance(removed, list):
                    removed = []
            except (ValueError, TypeError):
                removed = []

        if not item.get("posa_row_id"):
            item.posa_row_id = "row-srv-{0}".format(frappe.generate_hash(length=10))
        covered.add(item.posa_row_id)

        for ing in ingredients:
            if ing.item_code in removed:
                continue
            invoice_doc.append("packed_items", {
                "parent_item": item.item_code,
                "item_code": ing.item_code,
                "qty": flt(ing.qty) * flt(item.qty),
                "posa_row_id": item.posa_row_id,
                "warehouse": item.get("warehouse"),
                "uom": ing.uom or frappe.db.get_value("Item", ing.item_code, "stock_uom"),
                "conversion_factor": 1.0,
                "rate": 0,
            })


def _compensation_fee_waiver(coupon_code, territory=None):
    """(include, cap) for a coupon that gives free delivery on this order.

    The coupon's Free Delivery settings decide it (pos_coupon.free_delivery_info, which
    falls back to the Compensation Coupon Request for older coupons): the order's delivery
    fee is waived up to the cap (0 = the whole fee) — only when the order goes to the
    coupon's Free Delivery Territory (or an area inside it), if it has one.
    Any other coupon, or none, waives nothing.
    """
    if not coupon_code or not frappe.db.table_exists("POS Coupon"):
        return False, 0.0
    coupon = frappe.db.get_value("POS Coupon", {"coupon_code": cstr(coupon_code).upper()}, "name")
    if not coupon:
        return False, 0.0
    from ecs_posnext.pos_next.doctype.pos_coupon.pos_coupon import free_delivery_applies, free_delivery_info
    info = free_delivery_info(coupon)
    if not free_delivery_applies(info, territory):
        return False, 0.0
    return True, flt(info["cap"])


def _apply_delivery_charge_rule(invoice_doc):
    """Re-resolve the Delivery Charge Rule for this invoice and set the final delivery charge.

    Runs after totals are calculated with the zone's undiscounted charge in place, so the
    order amount (grand total excluding delivery) is known for the rule's minimum. Throws
    when the result differs from what the POS showed: the cashier collected payment for
    that total, so silently changing it would leave the invoice over- or under-paid.
    """
    from ecs_posnext.api.delivery_charge_rules import resolve_delivery_charge

    base_rate = flt(invoice_doc.flags.get("delivery_charge_base_rate"))
    charge_name = invoice_doc.get("posa_delivery_charges")
    if not base_rate or not charge_name:
        return

    row = next((t for t in invoice_doc.get("taxes", []) if t.description == charge_name), None)
    if not row:
        return

    order_amount = flt(invoice_doc.grand_total) - flt(row.tax_amount)
    rule, final_rate = resolve_delivery_charge(
        base_rate,
        charge_name,
        branch=invoice_doc.get("branch"),
        pos_profile=invoice_doc.get("pos_profile"),
        order_amount=order_amount,
    )

    # A compensation coupon may waive this order's fee (never the zone's): charge what is
    # left after the waiver and record the waived part as compensation on the invoice.
    rule_rate = flt(final_rate)
    include_waiver, waiver_cap = invoice_doc.flags.get("fee_waiver") or (False, 0.0)
    waived = 0.0
    if include_waiver and rule_rate > 0:
        waived = flt(min(rule_rate, waiver_cap) if waiver_cap > 0 else rule_rate, invoice_doc.precision("grand_total"))
    final_rate = flt(rule_rate - waived, invoice_doc.precision("grand_total"))
    if invoice_doc.meta.has_field("custom_compensation_fee_waived"):
        invoice_doc.custom_compensation_fee_waived = waived

    client_rate = flt(invoice_doc.flags.get("client_delivery_charge_rate"))
    if abs(flt(final_rate) - client_rate) > 0.01:
        frappe.throw(
            _(
                "The delivery charge for this order is now {0} (the POS showed {1}) because the "
                "delivery offer changed or no longer applies. Please re-select the delivery address "
                "and review the total."
            ).format(
                frappe.format_value(final_rate, {"fieldtype": "Currency"}, currency=invoice_doc.currency),
                frappe.format_value(client_rate, {"fieldtype": "Currency"}, currency=invoice_doc.currency),
            ),
            title=_("Delivery Charge Changed"),
        )

    invoice_doc.posa_delivery_charges_rate = final_rate
    if flt(final_rate) == flt(row.tax_amount):
        return

    if rule:
        frappe.logger().info(
            f"Delivery Charge Rule {rule['name']} applied: {charge_name} {base_rate} -> {rule_rate}"
        )
    if waived:
        frappe.logger().info(f"Compensation waived {waived} of delivery charge {charge_name}: {rule_rate} -> {final_rate}")
    if flt(final_rate) > 0:
        row.tax_amount = final_rate
    else:
        invoice_doc.taxes = [t for t in invoice_doc.taxes if t.description != charge_name]
    invoice_doc.calculate_taxes_and_totals()


def get_delivery_fee_refund_info(original_name):
    """The delivery fee booked on an order and whether a return already refunded it.

    The fee is an "Actual" tax row named after the order's Delivery Charge
    (posa_delivery_charges), not an item. Returns None for an order with no fee.
    """
    charge_name = frappe.db.get_value("Sales Invoice", original_name, "posa_delivery_charges")
    if not charge_name:
        return None
    rows = frappe.get_all(
        "Sales Taxes and Charges",
        filters={
            "parent": original_name,
            "parenttype": "Sales Invoice",
            "description": charge_name,
            "charge_type": "Actual",
        },
        fields=["account_head", "cost_center", "tax_amount"],
        order_by="idx",
    )
    fee = sum(flt(r.tax_amount) for r in rows)
    if not fee:
        return None
    refunded = frappe.db.sql(
        """
        SELECT COUNT(*) FROM `tabSales Taxes and Charges` stc
        JOIN `tabSales Invoice` si ON si.name = stc.parent
        WHERE si.return_against = %s AND si.is_return = 1 AND si.docstatus = 1
          AND stc.description = %s AND stc.tax_amount != 0
        """,
        (original_name, charge_name),
    )[0][0]
    return {
        "description": charge_name,
        "amount": fee,
        "collected": _order_has_payment(original_name),
        "already_refunded": bool(refunded),
        "account_head": rows[0].account_head,
        "cost_center": rows[0].cost_center,
    }


def _order_has_payment(original_name):
    """True when money was collected on the order (POS payment or a later Payment Entry)."""
    paid = frappe.db.get_value("Sales Invoice", original_name, ["paid_amount", "change_amount"], as_dict=True)
    if paid and flt(paid.paid_amount) - flt(paid.change_amount) > 0.01:
        return True
    return bool(frappe.db.exists(
        "Payment Entry Reference",
        {"reference_doctype": "Sales Invoice", "reference_name": original_name, "docstatus": 1},
    ))


def _is_last_return(invoice_doc, original_name):
    """True when this return takes all the goods that earlier returns have not already taken.

    Compared by quantity: the lines sent by the POS do not always carry a computed amount."""
    original_qty = flt(frappe.db.sql(
        "SELECT IFNULL(SUM(qty), 0) FROM `tabSales Invoice Item` WHERE parent = %s", (original_name,)
    )[0][0])
    earlier = flt(frappe.db.sql(
        "SELECT IFNULL(SUM(ABS(sii.qty)), 0) FROM `tabSales Invoice Item` sii "
        "JOIN `tabSales Invoice` si ON si.name = sii.parent "
        "WHERE si.return_against = %s AND si.is_return = 1 AND si.docstatus = 1",
        (original_name,),
    )[0][0])
    returning = sum(abs(flt(i.get("qty"))) for i in invoice_doc.get("items") or [])
    return returning >= original_qty - earlier - 0.001


def _apply_return_delivery_fee_choice(invoice_doc, refund_fee):
    """Build the return's delivery fee row from the user's choice.

    The fee stays with the customer unless the user chose to refund it (default: keep).
    Kept fee: the row is removed, so the return is for the goods only and equals the money
    refunded - nothing is left as a credit balance on the original. Refunded fee: the row is
    a negative copy of the original's, so the return is goods + fee. A fee some earlier
    return already refunded is never refunded twice.
    """
    original = invoice_doc.get("return_against")
    if not (invoice_doc.get("is_return") and original):
        return
    info = get_delivery_fee_refund_info(original)
    if not info:
        return
    # A fee nobody paid cannot be "kept": when the whole unpaid order goes back, cancel the fee too,
    # otherwise it stays as an amount due on an order that was never delivered (the order shows
    # Partly Paid and blocks closing the business day).
    if not info["collected"] and _is_last_return(invoice_doc, original):
        refund_fee = 1
    rows = [
        t for t in invoice_doc.get("taxes") or []
        if t.description == info["description"] and t.charge_type == "Actual"
    ]
    if not (cint(refund_fee) and not info["already_refunded"]):
        if rows:
            invoice_doc.set("taxes", [t for t in invoice_doc.get("taxes") if t not in rows])
        return
    if rows:
        rows[0].tax_amount = -abs(flt(info["amount"]))
        extra = rows[1:]
        if extra:
            invoice_doc.set("taxes", [t for t in invoice_doc.get("taxes") if t not in extra])
        return
    invoice_doc.append("taxes", {
        "charge_type": "Actual",
        "description": info["description"],
        "tax_amount": -abs(flt(info["amount"])),
        "account_head": info["account_head"],
        "cost_center": info["cost_center"],
        "add_deduct_tax": "Add",
        "included_in_print_rate": 0,
    })


def _apply_profile_customer(invoice_doc, data, pos_profile):
    """Hold a "Sell to Default Customer Only" profile to its own customer.

    An order that already belongs to someone keeps its customer: a saved draft (e.g. a Call
    Center order the branch completes), an addition, and a return.
    """
    if not pos_profile or invoice_doc.get("is_return"):
        return
    profile = frappe.get_cached_doc("POS Profile", pos_profile)
    if not (profile.get("custom_sell_to_default_customer_only") and profile.get("customer")):
        return

    customer = invoice_doc.get("customer")
    if not customer:
        invoice_doc.customer = profile.customer
        return
    if customer == profile.customer:
        return
    if data.get("name") and customer == frappe.db.get_value(invoice_doc.doctype, data["name"], "customer"):
        return
    if data.get("parent_invoice") and customer == frappe.db.get_value(
        "Sales Invoice", data["parent_invoice"], "customer"
    ):
        return
    frappe.throw(
        _("This branch sells to {0} only. Refresh the page and try again.").format(
            frappe.db.get_value("Customer", profile.customer, "customer_name") or profile.customer
        ),
        title=_("Customer Not Allowed"),
    )


def _prepare_invoice_doc(data):
    """
    Build and prepare an invoice document from POS data WITHOUT saving.

    Shared logic between update_invoice (draft) and submit_invoice (direct submit).
    This avoids the double save/reload cycle that was causing ~2-3s of extra latency.

    Returns:
        tuple: (invoice_doc, pos_profile_doc) - prepared document and cached profile
    """
    # Normalize input
    recursive_sanitize(data)
    
    pos_profile = data.get("pos_profile")
    # A caller may pass the whole POS Profile object (e.g. from check_opening_shift)
    # instead of its name — normalise to the name string so downstream loads/compares work.
    if isinstance(pos_profile, dict):
        pos_profile = pos_profile.get("name")
    if pos_profile in ["None", "null", "", False]:
        pos_profile = None

    # Same guard for the opening shift — callers sometimes pass the whole POS Opening
    # Shift object; the Link field and every db lookup need the name string.
    if isinstance(data.get("posa_pos_opening_shift"), dict):
        data["posa_pos_opening_shift"] = data["posa_pos_opening_shift"].get("name")

    doctype = data.get("doctype") or "Sales Invoice"
    if doctype in ["None", "null", "", False]:
        doctype = "Sales Invoice"
    # Saved without permissions later: the browser may not choose another document
    if doctype not in ("Sales Invoice", "POS Invoice"):
        frappe.throw(_("Only an invoice can be saved from the POS."), frappe.PermissionError)
    data["doctype"] = doctype

    # Normalize pricing_rules before document creation
    standardize_pricing_rules(data.get("items"))

    # Create or update invoice
    name = data.get("name")
    if not name: # Catch both None and empty strings sanitized by helper
        name = None
        data.pop("name", None)

    # The POS sends its POS Coupon code as "coupon_code". From v16 Sales Invoice has its
    # own coupon_code Link to ERPNext "Coupon Code", so copying the key onto the doc
    # fails with "Could not find Coupon Code". Build the doc without it; the coupon is
    # validated below from `data` and kept on the invoice in posa_coupons.
    doc_data = {k: v for k, v in data.items() if k not in ("coupon_code", "refund_delivery_fee")}

    if name:
        invoice_doc = frappe.get_doc(doctype, name)
        # What was already saved on this draft, read before `update` overwrites it.
        # A profile without the additional-discount permission may keep or lower an
        # existing discount, so editing an order discounted elsewhere still works.
        existing_discount = flt(invoice_doc.get("discount_amount") or 0)
        saved_items = [
            frappe._dict({f: row.get(f) for f in (
                "name", "item_code", "posa_row_id", "custom_selected_components", "removed_ingredients"
            )})
            for row in invoice_doc.get("items", [])
        ]
        # Clear child tables to prevent duplicating lines when updating draft invoice
        invoice_doc.set("items", [])
        invoice_doc.set("payments", [])
        invoice_doc.set("sales_team", [])
        invoice_doc.update(doc_data)
    else:
        invoice_doc = frappe.get_doc(doc_data)
        existing_discount = 0.0
        saved_items = []

    _complete_combo_lines(invoice_doc, saved_items, offline=bool(data.get("offline_id")))
    _add_missing_line_packed_items(invoice_doc)

    # Parity with posawesome2: Adjust packed items and handle removed ingredients
    if hasattr(invoice_doc, "packed_items") and invoice_doc.packed_items:
        items_to_remove = []
        for item in invoice_doc.items:
            if item.get("posa_row_id"):
                removed_ingredients = []
                if item.get("removed_ingredients"):
                    try:
                        removed_ingredients = json.loads(item.removed_ingredients)
                        if not isinstance(removed_ingredients, list):
                            removed_ingredients = []
                    except (ValueError, TypeError):
                        removed_ingredients = []

                for p_item in invoice_doc.packed_items:
                    if p_item.get("posa_row_id") == item.get("posa_row_id"):
                        if p_item.item_code in removed_ingredients:
                            items_to_remove.append(p_item)
                        else:
                            # Multiply per-unit quantity by parent quantity
                            p_item.qty = flt(item.qty) * flt(p_item.qty)
        
        # Remove the filtered components from packed_items
        for p_item in items_to_remove:
            invoice_doc.packed_items.remove(p_item)

    # Safety net: ERPNext's update_packing_list is disabled (CustomSalesInvoice), so the
    # packing list is only what the client sends. A line whose recipe the client didn't
    # load (offline cache, older item payload) would otherwise reach stock with no
    # ingredients consumed — build its rows from the Product Bundle here.
    _fill_missing_packed_items(invoice_doc)

    # Must run before the bundle expansion below so packaging "kits" get expanded too.
    _append_packaging_items(invoice_doc)

    # Recursively expand packed items that are themselves Product Bundles — e.g.
    # a variant selected inside a combo that has its own recipe/bundle. Its
    # bundle components are added to the packing list too (and nested bundles
    # are expanded as well). Every occurrence is expanded, so the same bundle in
    # two lines or two combos is deducted twice; depth only guards against cycles.
    if hasattr(invoice_doc, "packed_items") and invoice_doc.packed_items:
        from ecs_posnext.api.stock_units import in_stock_unit

        # A recipe may say 1 box of an item kept in pieces: what leaves the stock is the pieces
        _queue = [(in_stock_unit(p), 0) for p in invoice_doc.packed_items]
        while _queue:
            p, depth = _queue.pop(0)
            if depth >= 10:
                continue
            bundle_name = _get_bundle_for(p.item_code)
            if not bundle_name:
                continue
            try:
                bundle = frappe.get_cached_doc("Product Bundle", bundle_name)
            except Exception:
                continue
            for b in bundle.items:
                row = invoice_doc.append("packed_items", {
                    "parent_item": p.get("parent_item") or p.item_code,
                    "item_code": b.item_code,
                    "qty": flt(b.qty) * flt(p.qty or 1),
                    "posa_row_id": p.get("posa_row_id"),
                    "warehouse": p.get("warehouse"),
                    "uom": b.uom or frappe.db.get_value("Item", b.item_code, "stock_uom"),
                    "conversion_factor": 1.0,
                    "rate": 0,
                })
                _queue.append((in_stock_unit(row), depth + 1))

    pos_profile_doc = None
    if pos_profile:
        try:
            pos_profile_doc = frappe.get_cached_doc("POS Profile", pos_profile)
        except Exception:
            frappe.throw(_("Unable to load POS Profile {0}").format(pos_profile))

        invoice_doc.pos_profile = pos_profile
        
        if pos_profile == "Call Center":
            current_notes = invoice_doc.get("posa_notes") or ""
            if "Created from Call Center" not in current_notes:
                invoice_doc.posa_notes = (current_notes + "\nCreated from Call Center").strip()
            
            # Note: Tagging is moved to submit_invoice/update_invoice after save()

        if pos_profile_doc:
            if pos_profile_doc.company and not invoice_doc.get("company"):
                invoice_doc.company = pos_profile_doc.company
            if pos_profile_doc.currency and not invoice_doc.get("currency"):
                invoice_doc.currency = pos_profile_doc.currency

            # Copy accounting dimensions from POS Profile
            profile_branch = getattr(pos_profile_doc, "branch", None)

            # A RETURN follows the SAME branch as the invoice it reverses — a return of a
            # Call Center order must not re-ask for the target branch; inherit it from the
            # original so it fulfils/reports against the right branch.
            if not data.get("branch"):
                return_against = data.get("return_against") or invoice_doc.get("return_against")
                if return_against:
                    original_branch = frappe.db.get_value("Sales Invoice", return_against, "branch")
                    if original_branch:
                        data["branch"] = original_branch

            selected_branch = data.get("branch") or profile_branch

            # MANDATORY: If in Call Center mode, a branch MUST be selected manually
            if pos_profile == "Call Center" and not data.get("branch"):
                frappe.throw(_("Target Branch is mandatory for Call Center orders."))

            if selected_branch:
                invoice_doc.branch = selected_branch
                for item in invoice_doc.get("items", []):
                    item.branch = selected_branch

                # Warehouse is re-applied after set_missing_values() further down:
                # ERPNext's set_pos_fields() stamps the POS Profile's own warehouse
                # over every line, which would send a Call Center order to the Call
                # Center warehouse instead of the branch fulfilling it.
                _apply_branch_warehouse(invoice_doc, selected_branch)

                for p_item in invoice_doc.get("packed_items", []):
                    if not flt(p_item.conversion_factor):
                        p_item.conversion_factor = 1.0

                # Link to the branch's open shift
                # Override if in Call Center mode or if branch is explicitly changed from profile default
                # if pos_profile == "Call Center" or selected_branch != profile_branch:
                #     branch_shift = _get_branch_open_shift(selected_branch)
                #     if branch_shift:
                #         invoice_doc.posa_pos_opening_shift = branch_shift

    # Validate return items if this is a return invoice
    return_against = invoice_doc.get("return_against")
    if return_against in ["None", "null", "", False]:
        return_against = None
        invoice_doc.return_against = None

    if (data.get("is_return") or invoice_doc.get("is_return")) and return_against:
        validation = validate_return_items(
            return_against,
            [d.as_dict() for d in invoice_doc.items],
            doctype=invoice_doc.doctype,
        )
        if not validation.get("valid"):
            frappe.throw(validation.get("message"))
        # The delivery fee is refunded only when the user chose to (default: kept).
        _apply_return_delivery_fee_choice(invoice_doc, data.get("refund_delivery_fee"))

    # Handle Delivery Charges
    delivery_charge_name = data.get("posa_delivery_charges")
    delivery_charge_rate = flt(data.get("posa_delivery_charges_rate"))
    passed_territory = data.get("territory")

    # posa_delivery_charges_rate is the charge AFTER any Delivery Charge Rule the POS
    # applied. The zone's undiscounted rate is booked first and the rule is re-resolved
    # server-side once totals are known (_apply_delivery_charge_rule), so an expired or
    # out-of-scope offer can't reach the invoice. Older clients don't send a base rate.
    client_delivery_charge_rate = delivery_charge_rate
    # Compensation free delivery: resolved from the order's coupon (the coupon block below
    # runs after this one) and applied with the Delivery Charge Rules in
    # _apply_delivery_charge_rule. Reset first, so a removed coupon leaves no waiver behind.
    invoice_doc.flags.fee_waiver = _compensation_fee_waiver(
        data.get("coupon_code"), passed_territory or invoice_doc.get("territory")
    )
    if invoice_doc.meta.has_field("custom_compensation_fee_waived"):
        invoice_doc.custom_compensation_fee_waived = 0
    if data.get("posa_delivery_charges_base_rate") not in (None, ""):
        delivery_charge_rate = flt(data.get("posa_delivery_charges_base_rate"))

    # An addition never re-charges delivery. Pressing "+" on an order bills the extra items
    # on a SEPARATE invoice, and the POS sends the same order context with it — including
    # the delivery charge the customer already paid on the original. Charging it again bills
    # one trip twice, and the driver's collection total (built from the whole order chain)
    # carries the duplicate straight to the customer's door.
    # A saved addition (draft the Call Center resumes in Take Action / Edit Order) is
    # re-sent without the parent keys, so it is recognised by its own parent link too.
    if (
        data.get("parent_invoice")
        or data.get("parent_order_number")
        or data.get("custom_parent_invoice")
        or invoice_doc.get("custom_parent_invoice")
    ):
        if delivery_charge_rate:
            frappe.logger().info(
                f"Skipping delivery charge {delivery_charge_name} ({delivery_charge_rate}) "
                f"on addition to {data.get('parent_invoice') or data.get('parent_order_number')}"
            )
        delivery_charge_rate = 0
        if delivery_charge_name and hasattr(invoice_doc, "taxes"):
            invoice_doc.taxes = [t for t in invoice_doc.taxes if t.description != delivery_charge_name]
    
    if passed_territory:
        invoice_doc.territory = passed_territory

    # Free Delivery: if this invoice's POS Profile waives delivery, force the charge to 0
    # regardless of what the (possibly cached/offline) payload sent.
    _fd_profile = invoice_doc.get("pos_profile") or data.get("pos_profile")
    if _fd_profile and cint(frappe.db.get_value("POS Profile", _fd_profile, "custom_free_delivery")):
        delivery_charge_rate = 0
        if delivery_charge_name and hasattr(invoice_doc, "taxes"):
            invoice_doc.taxes = [t for t in invoice_doc.taxes if t.description != delivery_charge_name]

    # Only a Delivery order pays a delivery fee, whatever the POS sent.
    order_type = cstr(invoice_doc.get("custom_order_type")).strip().lower()
    if order_type and order_type != "delivery" and not invoice_doc.get("is_return"):
        delivery_charge_rate = 0
        invoice_doc.posa_delivery_charges = None
        invoice_doc.posa_delivery_charges_rate = 0
        if delivery_charge_name and hasattr(invoice_doc, "taxes"):
            invoice_doc.taxes = [t for t in invoice_doc.taxes if t.description != delivery_charge_name]

    if delivery_charge_name and delivery_charge_rate:
        try:
            charge_doc = frappe.get_doc("Delivery Charges", delivery_charge_name)
            
            # Remove any existing delivery charge tax row to avoid duplicates
            if hasattr(invoice_doc, "taxes"):
                invoice_doc.taxes = [t for t in invoice_doc.taxes if t.description != delivery_charge_name]
            
            invoice_doc.append("taxes", {
                "charge_type": "Actual",
                "description": delivery_charge_name,
                "tax_amount": delivery_charge_rate,
                "cost_center": charge_doc.cost_center,
                "account_head": charge_doc.shipping_account,
                "add_deduct_tax": "Add",
                "included_in_print_rate": 0
            })

            # No totals here: they are calculated once the invoice is complete (after
            # set_missing_values), then _apply_delivery_charge_rule settles the final fee —
            # rules and a compensation fee waiver. Calculating now threw "Please select Apply
            # Discount On" on any order with a discount (e.g. a coupon); the error was
            # swallowed below, so the zone's full fee stayed on the invoice and the free
            # delivery / delivery offer was silently lost.
            invoice_doc.flags.delivery_charge_base_rate = delivery_charge_rate
            invoice_doc.flags.client_delivery_charge_rate = client_delivery_charge_rate
            
        except Exception as e:
            frappe.log_error(f"Error applying delivery charge: {str(e)}", "Delivery Charge Error")

    _apply_profile_customer(invoice_doc, data, pos_profile)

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
            frappe.log_error(f"Failed to create customer {customer_name}: {e}")

    # Disable automatic pricing rules (we handle discounts manually from POS)
    invoice_doc.ignore_pricing_rule = 1
    invoice_doc.flags.ignore_pricing_rule = True

    # ========================================================================
    # OPTIMIZATION: Cache POS Settings to avoid repeated DB queries
    # ========================================================================
    pos_settings_cache = None
    if pos_profile:
        pos_settings_cache = frappe.db.get_value(
            DOCTYPE_POS_SETTINGS,
            {"pos_profile": pos_profile},
            [
                FIELD_ALLOW_USER_TO_EDIT_RATE,
                FIELD_MAX_DISCOUNT_ALLOWED,
                FIELD_ALLOW_NEGATIVE_STOCK,
                FIELD_ALLOW_ADDITIONAL_DISCOUNT
            ],
            as_dict=True
        )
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
    for item in invoice_doc.get("items", []):
        item_rate = flt(item.rate or 0)
        discount_pct = flt(item.discount_percentage or 0)
        frontend_price_list_rate = flt(item.get("price_list_rate") or 0)
        is_manual_edit = cint(item.get(FIELD_IS_RATE_MANUALLY_EDITED) or 0)

        if is_manual_edit:
            original_rate = flt(item.get(FIELD_ORIGINAL_RATE) or item.get(FIELD_PRICE_LIST_RATE) or 0)
            if original_rate > 0:
                item.price_list_rate = original_rate
            validation = validate_manual_rate_edit(item, pos_profile, pos_settings_cache)
            if not validation.get("valid"):
                frappe.throw(validation.get("message"))
        else:
            if frontend_price_list_rate > 0:
                item.price_list_rate = frontend_price_list_rate
            elif discount_pct > 0 and discount_pct < 100 and item_rate > 0:
                item.price_list_rate = calculate_price_list_rate(
                    item_rate, discount_pct, frontend_price_list_rate
                )
            else:
                item.price_list_rate = item_rate
            if flt(item.price_list_rate) < item_rate:
                item.price_list_rate = item_rate

        pricing_rules = item.get("pricing_rules")
        if pricing_rules:
            if isinstance(pricing_rules, list):
                item.pricing_rules = ",".join(str(r) for r in pricing_rules)
            elif isinstance(pricing_rules, str) and pricing_rules.startswith("["):
                try:
                    rules_list = json.loads(pricing_rules)
                    if isinstance(rules_list, list):
                        item.pricing_rules = ",".join(str(r) for r in rules_list)
                except (json.JSONDecodeError, TypeError):
                    item.pricing_rules = ""

    # The payment dialog clamps the additional discount to max_discount_allowed, for
    # both the percentage and the amount input. Re-check it here: the client can be
    # bypassed, and this runs after price_list_rate is settled above, so the base the
    # cap is measured against matches what the dialog showed the cashier.
    discount_validation = validate_additional_discount(
        invoice_doc, pos_profile, pos_settings_cache, existing_discount
    )
    if not discount_validation.get("valid"):
        frappe.throw(discount_validation.get("message"))

    # Set invoice flags BEFORE calculations
    if doctype == "Sales Invoice":
        invoice_doc.is_pos = 1
        invoice_doc.update_stock = 1

    # ========================================================================
    # ROUNDING CONFIGURATION
    # ========================================================================
    disable_rounded = 1
    if pos_settings_cache and pos_settings_cache.get(FIELD_DISABLE_ROUNDED_TOTAL) is not None:
        disable_rounded = cint(pos_settings_cache.get(FIELD_DISABLE_ROUNDED_TOTAL))
    invoice_doc.disable_rounded_total = disable_rounded

    # Populate missing fields (company, currency, accounts, etc.)
    invoice_doc.set_missing_values()

    # MUST run after set_missing_values(): ERPNext's set_pos_fields() overwrites
    # every line's warehouse with the POS Profile's own, so setting it earlier is
    # silently undone. A Call Center order is fulfilled by its target branch, so
    # the stock has to come out of that branch's warehouse.
    if invoice_doc.get("branch"):
        _apply_branch_warehouse(invoice_doc, invoice_doc.branch)

    # Same reason for the cost center: set_pos_fields() stamps the ordering profile's
    # (Call Center → Smouha - M) onto the header and lines.
    _apply_cost_center(invoice_doc)

    # Calculate totals and apply discounts
    invoice_doc.calculate_taxes_and_totals()
    _apply_delivery_charge_rule(invoice_doc)
    if invoice_doc.grand_total is None:
        invoice_doc.grand_total = 0.0
    if invoice_doc.base_grand_total is None:
        invoice_doc.base_grand_total = 0.0

    # Set accounts for payment methods
    for payment in invoice_doc.payments:
        mode_of_payment = payment.get("mode_of_payment")
        if mode_of_payment and not payment.get("account"):
            try:
                account_info = get_payment_account(
                    mode_of_payment, invoice_doc.company
                )
                if account_info:
                    payment.account = account_info.get("account")
            except Exception as e:
                frappe.log_error(
                    f"Failed to get payment account for {mode_of_payment}: {e}",
                    "Payment Account Lookup"
                )

    # For return invoices, ensure payments are negative
    if invoice_doc.get("is_return"):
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
            # Do NOT set invoice_doc.coupon_code: from v16 Sales Invoice has its own
            # coupon_code Link to ERPNext "Coupon Code", and a POS Coupon code fails that
            # link check ("Could not find Coupon Code"). The coupon rides on posa_coupons.
            # Keep the coupon ON the invoice through that row. The submit hook reads it to record the
            # redemption, whichever path submits the invoice — e.g. a Call Center draft that a
            # branch approves later, which used to leave the coupon used with no record.
            coupon = coupon_result["coupon"]
            invoice_doc.set("posa_coupons", [{
                "coupon": coupon.name,
                "coupon_code": coupon.coupon_code,
                "customer": invoice_doc.customer,
                "applied": 1,
                "type": coupon.coupon_type,
            }])

    invoice_doc.flags.ignore_permissions = True
    frappe.flags.ignore_account_permission = True

    return invoice_doc, pos_profile_doc


@frappe.whitelist()
def update_invoice(data):
    """Create or update invoice draft (Step 1)."""
    try:
        data = json.loads(data) if isinstance(data, str) else data
        invoice_doc, _pos_profile_doc = _prepare_invoice_doc(data)

        # Save as draft
        invoice_doc.docstatus = 0
        invoice_doc.save()

        # Add tag after save
        if data.get("pos_profile") == "Call Center":
            invoice_doc.add_tag("Call Center")

        return invoice_doc.as_dict()
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Update Invoice Error")
        raise


PENDING_TIMEOUT_MINUTES = 5  # Pending records older than this are considered stale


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
        if sync_status == "Synced" and existing_sync.sales_invoice and existing_sync.sales_invoice not in ["None", "null"]:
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


def _reconcile_return_against_original(return_doc):
    """Knock a no-cash Return credit note off the original invoice it reverses.

    For an UNPAID / credit-sale original, the return carries no refund payment, so it
    lands as a standalone -X credit note while the original keeps its +X outstanding
    (still showing as collectible). This posts a Debtors knock-off Journal Entry so BOTH
    the original and the credit note settle to 0 — nothing collected, nothing owed.
    Skipped when the original was already paid or the return already carries a cash
    refund (return outstanding not negative).
    """
    if return_doc.docstatus != 1:
        return None  # only settle once the credit note is actually submitted
    original_name = return_doc.get("return_against")
    if not original_name:
        return None
    # A return created with update_outstanding_for_self = 0 (what submit_invoice sets
    # for every POS return, see below) books its Debtors entry AGAINST THE ORIGINAL —
    # ERPNext has already knocked it off, and the credit note holds no balance of its
    # own. Settling it again credits the original twice and leaves the credit note with
    # a POSITIVE outstanding, as if the customer owed money on a refund. Only a return
    # that settles against ITSELF is still open and needs this knock-off.
    if not return_doc.get("update_outstanding_for_self"):
        return None
    orig = frappe.db.get_value(
        "Sales Invoice", original_name,
        ["outstanding_amount", "debit_to", "customer", "company"], as_dict=True,
    )
    if not orig or flt(orig.outstanding_amount) <= 0:
        return None  # original already settled/paid — nothing to knock off
    ret_out = flt(frappe.db.get_value("Sales Invoice", return_doc.name, "outstanding_amount"))
    if ret_out >= 0:
        return None  # return already settled by a cash refund
    knockoff = min(flt(orig.outstanding_amount), abs(ret_out))
    if knockoff <= 0:
        return None

    je = frappe.new_doc("Journal Entry")
    je.voucher_type = "Credit Note"
    je.posting_date = nowdate()
    je.company = orig.company
    je.user_remark = _("Auto-settle return {0} against {1}").format(return_doc.name, original_name)
    je.append("accounts", {
        "account": orig.debit_to, "party_type": "Customer", "party": orig.customer,
        "reference_type": "Sales Invoice", "reference_name": original_name,
        "credit_in_account_currency": knockoff,  # clears the original receivable
    })
    je.append("accounts", {
        "account": orig.debit_to, "party_type": "Customer", "party": orig.customer,
        "reference_type": "Sales Invoice", "reference_name": return_doc.name,
        "debit_in_account_currency": knockoff,  # clears the credit note
    })
    je.flags.ignore_permissions = True
    je.insert(ignore_permissions=True)
    je.submit()
    return je.name


def _reserve_order_count(scope_condition, scope_value, channel_condition, shift_start_str, key_scope):
    """Atomically reserve the next order slot of a shift (per branch/profile and channel).

    Returns how many orders were issued BEFORE this one, same meaning as the old COUNT(*).
    The counter lives in tabSeries; the UPDATE takes a row lock, so concurrent submits
    are serialised and can never read the same number.
    """
    key = f"POSORD|{key_scope}|{shift_start_str}"[:140]
    seed = 0
    if not frappe.db.sql("SELECT 1 FROM `tabSeries` WHERE `name`=%s", key):
        seed = frappe.db.sql(
            f"""
            SELECT COUNT(name) FROM `tabSales Invoice`
            WHERE {scope_condition} {channel_condition}
              AND TIMESTAMP(posting_date, posting_time) >= %s
              AND (custom_number_order IS NULL OR custom_number_order NOT LIKE '%%-%%-%%')
              AND is_return = 0
            """,
            (scope_value, shift_start_str),
        )[0][0]
    frappe.db.sql(
        "INSERT INTO `tabSeries` (`name`, `current`) VALUES (%s, %s) "
        "ON DUPLICATE KEY UPDATE `current` = `current` + 1",
        (key, seed + 1),
    )
    return frappe.db.sql("SELECT `current` FROM `tabSeries` WHERE `name`=%s", key)[0][0] - 1


@frappe.whitelist()
def submit_invoice(invoice=None, data=None):
    """Submit the invoice (Step 2)."""

    # Log incoming data for debugging
    if frappe.conf.get("pos_debug_logs"): frappe.log_error(
        title="POS Submit Invoice Entry",
        message=f"Raw Invoice: {frappe.as_json(invoice)}\nRaw Data: {frappe.as_json(data)}"
    )

    # -----------------------------
    # Helpers
    # -----------------------------
    def is_empty_value(value):
        if value is None:
            return True

        if isinstance(value, str):
            return value.strip() in ["", "None", "none", "null", "undefined", "False", "false"]

        return value is False

    # -----------------------------
    # Handle different calling conventions
    # -----------------------------
    if is_empty_value(invoice):
        if data:
            data_parsed = json.loads(data) if isinstance(data, str) else data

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

    # -----------------------------
    # Parse JSON strings if needed
    # -----------------------------
    if isinstance(data, str):
        data = data.strip()
        data = json.loads(data) if data and data != "{}" else {}

    if isinstance(invoice, str):
        invoice = invoice.strip()

        if is_empty_value(invoice):
            frappe.throw(_("Invalid invoice parameter"))

        try:
            invoice = json.loads(invoice)
        except Exception:
            frappe.throw(_("Invalid invoice JSON: {0}").format(invoice))

    # Log incoming request for debugging
    if frappe.conf.get("pos_debug_logs"): frappe.log_error(
        title="POS Submit Invoice Debug",
        message=f"Invoice: {frappe.as_json(invoice)}\nData: {frappe.as_json(data)}"
    )

    # -----------------------------
    # Ensure invoice and data are dicts
    # -----------------------------
    if not isinstance(invoice, dict):
        frappe.throw(_("Invalid invoice format"))

    if not isinstance(data, dict):
        data = {}

    # -----------------------------
    # Deep sanitize all identifiers
    # -----------------------------
    recursive_sanitize(invoice)
    recursive_sanitize(data)

    # ============================================================
    # IMPORTANT FIX
    # Remove invalid Sales Invoice name before _prepare_invoice_doc
    # This prevents: Sales Invoice None not found
    # ============================================================
    invoice_name = invoice.get("name")

    if is_empty_value(invoice_name):
        invoice.pop("name", None)

    # لو doctype جاي غلط
    doctype = invoice.get("doctype", "Sales Invoice")
    if is_empty_value(doctype):
        doctype = "Sales Invoice"
        invoice["doctype"] = "Sales Invoice"

    pos_profile = invoice.get("pos_profile")

    # Normalize pricing_rules before processing
    standardize_pricing_rules(invoice.get("items"))

    # ========================================================================
    # OFFLINE INVOICE DEDUPLICATION
    # ========================================================================
    offline_id = invoice.get("offline_id") or data.get("offline_id")
    sync_record_name = None

    if offline_id:
        dedup_result = _ensure_offline_uniqueness(
            offline_id=offline_id,
            pos_profile=pos_profile,
            customer=invoice.get("customer")
        )

        if dedup_result and dedup_result.get("already_synced"):
            return dedup_result.get("invoice_data", {})

        sync_record_name = dedup_result.get("sync_record_name") if dedup_result else None

    invoice_submitted = False
    wastage_stock_entry = None  # set when a return carries a wastage / charged handling

    try:
        # Debug before prepare
        if frappe.conf.get("pos_debug_logs"): frappe.log_error(
            title="Before Prepare Invoice Doc",
            message=(
                f"invoice.name={repr(invoice.get('name'))}\n"
                f"invoice.doctype={repr(invoice.get('doctype'))}\n"
                f"invoice={frappe.as_json(invoice)}"
            )
        )

        # Build and prepare invoice doc
        if "refund_delivery_fee" not in invoice and "refund_delivery_fee" in data:
            invoice["refund_delivery_fee"] = data.get("refund_delivery_fee")
        invoice_doc, pos_profile_doc = _prepare_invoice_doc(invoice)

        # Invoice follows the Business Day; stamp it + the owning cashier shift, and
        # enforce the sales cut-off (no-op unless business-day control is enabled).
        from ecs_posnext.api.business_day import apply_business_day_to_invoice
        apply_business_day_to_invoice(invoice_doc)

        # For return invoices, set update_outstanding_for_self = 0
        if invoice_doc.get("is_return") and invoice_doc.get("return_against"):
            invoice_doc.update_outstanding_for_self = 0

        # Handle sales team
        sales_team_data = invoice.get("sales_team") or data.get("sales_team")

        if sales_team_data and isinstance(sales_team_data, list):
            invoice_doc.sales_team = []

            for member in sales_team_data:
                if member and isinstance(member, dict):
                    invoice_doc.append("sales_team", {
                        "sales_person": member.get("sales_person"),
                        "allocated_percentage": member.get("allocated_percentage", 0),
                    })

        # POS Coupon usage, redemption record, balance and compensation entry are all
        # handled when the invoice is SUBMITTED (Sales Invoice on_submit →
        # api.coupon_redemption), from the coupon row saved on the invoice.
        coupon_code = invoice.get("coupon_code") or data.get("coupon_code")

        # Auto-set batch numbers for returns
        _auto_set_return_batches(invoice_doc)

        # Handle write-off amount
        write_off_amount = flt(data.get("write_off_amount") or invoice.get("write_off_amount") or 0)

        if write_off_amount > 0 and doctype == "Sales Invoice":
            if pos_profile:
                try:
                    pos_profile_doc = frappe.get_cached_doc("POS Profile", pos_profile)
                    write_off_account = pos_profile_doc.write_off_account
                    write_off_cost_center = pos_profile_doc.write_off_cost_center
                    write_off_limit = flt(pos_profile_doc.write_off_limit or 0)

                    if write_off_limit > 0 and write_off_amount > write_off_limit:
                        frappe.throw(
                            _("Write-off amount {0} exceeds limit {1}").format(
                                write_off_amount,
                                write_off_limit
                            )
                        )

                    if write_off_account:
                        invoice_doc.write_off_account = write_off_account
                        invoice_doc.write_off_cost_center = write_off_cost_center
                        invoice_doc.write_off_amount = write_off_amount
                        invoice_doc.base_write_off_amount = write_off_amount

                except Exception as e:
                    frappe.log_error(
                        f"Failed to apply write-off from POS Profile {pos_profile}: {e}",
                        "POS Write-Off Error"
                    )

        # Validate stock availability
        _validate_stock_on_invoice(invoice_doc)

        # Generate custom order sequence number
        parent_invoice = invoice.get("parent_invoice")
        parent_order_number = invoice.get("parent_order_number")

        if parent_invoice or parent_order_number:
            # Supplement invoice. The cashier pressed "+" on one specific order, so
            # the parent is identified by its docname (ACC-SINV-...) — unique and
            # never recycled. The display label in custom_number_order is NOT: it
            # restarts every shift, so the same "M-36" belongs to a different order
            # on a different day. Anchor on the docname and take the label from the
            # parent itself; count siblings by the parent link so the suffix is per
            # parent order, never a global text match.
            if parent_invoice:
                parent = frappe.db.get_value(
                    "Sales Invoice",
                    parent_invoice,
                    ["name", "custom_number_order"],
                    as_dict=True,
                )
                if not parent:
                    frappe.throw(_("Order {0} not found").format(parent_invoice))

                parent_order_number = parent.custom_number_order or parent_order_number
                invoice_doc.custom_parent_invoice = parent.name

                count = frappe.db.count(
                    "Sales Invoice",
                    {"custom_parent_invoice": parent.name, "docstatus": ["<", 2]},
                )
            else:
                # Legacy client that only sends the label: fall back to matching it,
                # scoped to the parent's own branch so at least concurrent branches
                # don't collide. Kept only for older POS builds still in the field.
                count = frappe.db.sql(
                    """
                    SELECT COUNT(sup.name)
                    FROM `tabSales Invoice` sup
                    WHERE sup.custom_number_order LIKE %s
                      AND IFNULL(sup.branch, '') = IFNULL(%s, '')
                      AND sup.docstatus < 2
                    """,
                    (f"{parent_order_number}-%", invoice_doc.get("branch"))
                )[0][0]

            invoice_doc.custom_number_order = f"{parent_order_number}-{count + 1}"

            # Link back to the ORIGINAL order (custom_number_order's "-N" suffix is
            # cosmetic only — KDS/Dispatcher need a real relational link).
            #
            # The label must NEVER be used to find it: order numbers cycle per branch
            # (M-1 .. custom_order_number_limit), so the same "M-50" exists in several
            # branches on the same day. Looking the parent up by label picked an
            # arbitrary match — additions ended up linked to another BRANCH's order and
            # their items were merged onto that kitchen's ticket. The docname the
            # cashier pressed "+" on is unique, so anchor on it and walk up to the root
            # of the chain (an addition on an addition still belongs to the root order).
            if invoice_doc.meta.has_field("custom_parent_order"):
                root_invoice = None
                if parent_invoice:
                    root_invoice = (
                        frappe.db.get_value("Sales Invoice", parent.name, "custom_parent_order")
                        or parent.name
                    )
                else:
                    # Legacy client that only sent the label — scope the lookup to this
                    # branch and this shift, and take the most recent match.
                    matches = frappe.get_all(
                        "Sales Invoice",
                        filters={
                            "custom_number_order": parent_order_number,
                            "docstatus": 1,
                            "is_return": 0,
                            "branch": invoice_doc.get("branch"),
                        },
                        order_by="creation desc",
                        limit=1,
                        pluck="name",
                    )
                    root_invoice = matches[0] if matches else None
                if root_invoice:
                    invoice_doc.custom_parent_order = root_invoice

        elif (
            invoice_doc.get("is_return")
            and invoice_doc.get("return_against")
            and not invoice_doc.get("custom_number_order")
            and frappe.db.get_value("Sales Invoice", invoice_doc.get("return_against"), "custom_number_order")
        ):
            # A return carries its original order's number prefixed with R (RM-9, RT-3)
            # and does not consume the sale sequence. A 2nd partial return gets -2, etc.
            orig_no = frappe.db.get_value("Sales Invoice", invoice_doc.get("return_against"), "custom_number_order")
            prev_returns = frappe.db.count("Sales Invoice", {
                "return_against": invoice_doc.get("return_against"), "is_return": 1, "docstatus": ["<", 2],
            })
            invoice_doc.custom_number_order = f"R{orig_no}" + (f"-{prev_returns + 1}" if prev_returns else "")

        elif not invoice_doc.get("custom_number_order") and invoice_doc.get("custom_order_type"):
            order_type = invoice_doc.get("custom_order_type")
            pos_profile = invoice_doc.get("pos_profile")
            branch = invoice_doc.get("branch")

            shift_start_str, _unused = _get_pos_profile_shift_date_range(pos_profile)

            # Talabat (aggregator) orders are numbered T-*, with their own sequence.
            # Everything else (Dine In / Pickup / Delivery ...) shares a single M-* sequence.
            is_talabat = order_type == "Talabat"
            prefix = "T" if is_talabat else "M"

            # Count within the current shift, grouped by channel (Talabat vs. everything
            # else), excluding supplement invoices (X-Y-Z format). Scope by branch so all
            # POS Profiles serving the same branch (including Call Center orders targeting
            # it) share one continuous sequence; fall back to POS Profile if no branch.
            channel_condition = (
                "AND custom_order_type = 'Talabat'"
                if is_talabat
                else "AND custom_order_type != 'Talabat'"
            )

            if branch:
                scope_condition = "branch = %s"
                scope_value = branch
            else:
                scope_condition = "pos_profile = %s"
                scope_value = pos_profile

            count = _reserve_order_count(
                scope_condition, scope_value, channel_condition, shift_start_str,
                key_scope=f"{'B' if branch else 'P'}|{scope_value}|{prefix}",
            )

            # Read the cycling limit from POS Profile (0 = no cycling)
            limit = frappe.utils.cint(
                frappe.db.get_value("POS Profile", pos_profile, "custom_order_number_limit") or 0
            )

            if limit and limit > 0:
                # Cycle: 1 → 2 → ... → limit → 1 → 2 → ...
                seq = (count % limit) + 1
            else:
                seq = count + 1

            invoice_doc.custom_number_order = f"{prefix}-{seq}"

        # Return controls: record WHO initiated the return (for the KDS alarm label) and
        # enforce the branch grace window — past it, prepared food is likely wasted, so a
        # branch manager must have approved (branch_approved flag from the password prompt).
        if invoice_doc.get("is_return") and invoice_doc.get("return_against"):
            return_source = (data.get("return_source") or invoice.get("return_source") or "User")
            if invoice_doc.meta.has_field("custom_return_source"):
                invoice_doc.custom_return_source = return_source
            from ecs_posnext.api.manager_approval import is_checked, return_manager
            # Audit: the manager whose password approved the return, and when. Set before
            # submit so additions returned with a whole order (order_chain) inherit it.
            if invoice_doc.meta.has_field("custom_cancelled_by_manager"):
                invoice_doc.custom_cancelled_by_manager = return_manager(
                    invoice_doc.return_against,
                    data.get("cancelled_by_manager") or invoice.get("cancelled_by_manager"),
                )
            if invoice_doc.meta.has_field("custom_cancel_time"):
                invoice_doc.custom_cancel_time = frappe.utils.now_datetime()
            # A branch returning a Call Center order sends a request instead: the Call
            # Center approves it (with password) on Need My Action. The marker lets the
            # return dialog turn this into a request.
            from ecs_posnext.api.return_request import call_center_order_return_blocked
            if call_center_order_return_blocked(invoice_doc.get("return_against"), invoice_doc.get("pos_profile")):
                frappe.throw(
                    _("RETURN_NEEDS_CALL_CENTER_APPROVAL: Order {0} was placed by the Call Center, "
                      "so its return must be approved by the Call Center.").format(invoice_doc.get("return_against")),
                    title=_("Call Center Approval Needed"),
                )
            # Given by an approval on Need My Action, never by the browser
            branch_approved = is_checked()
            from ecs_posnext.ecs_posnext.api.kds import assert_return_within_grace
            assert_return_within_grace(invoice_doc.get("return_against"), branch_approved)

        _assert_delivery_charge_present(invoice_doc, data)

        # Save before submit
        invoice_doc.flags.ignore_permissions = True
        frappe.flags.ignore_account_permission = True

        invoice_doc.save()

        # An overpaid order (payment above the total) leaves a negative balance and
        # confuses the branch; refuse it before anything is submitted.
        if not invoice_doc.get("is_return") and flt(invoice_doc.get("outstanding_amount")) < -1:
            frappe.throw(
                _("The payment entered ({0}) is more than the order total ({1}). Please correct the payment amounts before checkout.").format(
                    flt(flt(invoice_doc.get("paid_amount")) - flt(invoice_doc.get("change_amount")), 2),
                    flt(invoice_doc.get("grand_total"), 2),
                ),
                title=_("Payment Exceeds Total"),
            )

        # Add tag after save
        is_call_center_invoice = "call center" in (invoice_doc.pos_profile or "").lower()
        if is_call_center_invoice or invoice_doc.pos_profile == "Call Center":
            invoice_doc.add_tag("Call Center")

        # Submit invoice if NOT a call center POS profile, or if force_submit is requested
        force_submit = flt(data.get("force_submit") or invoice.get("force_submit") or 0)
        
        # Allow Call Center to submit if Payment Type is selected and outstanding > 0
        call_center_can_submit = is_call_center_invoice and invoice_doc.custom_payment_type and invoice_doc.outstanding_amount > 0

        # Talabat orders never need branch approval — submit them straight away so
        # they go to the kitchen / dispatch instead of waiting in Need My Action.
        is_talabat = (invoice_doc.custom_order_type or "").strip().lower() == "talabat"

        # A return / credit note is a reversal of an already-existing order, not a new
        # order that needs branch approval — always submit it (even on Call Center),
        # otherwise it gets stuck as a Draft and never reverses the original.
        is_return_invoice = bool(invoice_doc.get("is_return"))
        if (
            is_return_invoice
            and doctype == "Sales Invoice"
            and invoice_doc.get("return_against")
            and invoice_doc.get("update_stock")
            and not data.get("offline_id")  # already happened at the counter
        ):
            from ecs_posnext.api.kitchen_order import require_return_handling

            require_return_handling(data.get("return_handling") or invoice.get("return_handling"))

        will_submit = (
            not is_call_center_invoice or force_submit or call_center_can_submit or is_talabat or is_return_invoice
        )

        # A Call Center order may only be submitted with an amount still due when the cashier
        # chose how it will be collected (Expected Payment Type, e.g. Cash on delivery).
        # Without it the order went through Unpaid unnoticed (payment removed in Take Action).
        # Other profiles' credit / pay-later sales and returns are not touched.
        if (
            will_submit
            and is_call_center_invoice
            and not is_return_invoice
            and not is_talabat
            and doctype == "Sales Invoice"
            and flt(invoice_doc.outstanding_amount) > 0
            and not invoice_doc.custom_payment_type
        ):
            frappe.throw(
                _(
                    "This order has {0} unpaid. Add the payment, or choose an Expected Payment Type "
                    "(e.g. Cash on delivery) to submit it unpaid."
                ).format(frappe.format_value(invoice_doc.outstanding_amount, {"fieldtype": "Currency"}, currency=invoice_doc.currency)),
                title=_("Payment Required"),
            )

        # The return screen lists the additions itself and sends the returns it wants for them
        additions_in_request = is_return_invoice and "addition_returns" in data
        if additions_in_request:
            invoice_doc.flags.additions_in_request = True
            invoice_doc.flags.keep_additions = data.get("keep_additions") or []

        if will_submit:
            invoice_doc.submit()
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
                    message=(
                        f"Return Invoice: {invoice_doc.name}, "
                        f"Error: {str(wallet_error)}\n{frappe.get_traceback()}"
                    )
                )

                frappe.msgprint(
                    _("Return submitted but wallet reversal failed. Please check manually."),
                    alert=True,
                    indicator="orange"
                )

            # Settle a no-cash return against its (unpaid) original so the original
            # stops showing as collectible. No-op when the original was already paid
            # or the return carried a real cash refund.
            try:
                _reconcile_return_against_original(invoice_doc)
            except Exception:
                frappe.log_error(title="Return auto-settle failed", message=frappe.get_traceback())

            # Return handling chosen in the return dialog (back to stock / wastage /
            # charged to an employee): its Stock Entry is posted here, in the same request
            # as the return, so it cannot be skipped and an error stops the whole return.
            return_handling = data.get("return_handling") or invoice.get("return_handling")
            if return_handling and invoice_doc.docstatus == 1:
                from ecs_posnext.api.kitchen_order import apply_return_handling
                wastage_stock_entry = apply_return_handling(invoice_doc, return_handling)
                # Additions returned with the order follow the same choice. Without this their
                # items went back to stock even when the order was wasted or charged.
                for addition_return in invoice_doc.flags.get("returned_additions") or []:
                    apply_return_handling(
                        frappe.get_doc("Sales Invoice", addition_return), return_handling
                    )

        if additions_in_request and data.get("addition_returns"):
            from ecs_posnext.api.order_return import submit_addition_returns
            submit_addition_returns(invoice_doc, data.get("addition_returns"), data)

        if is_return_invoice and invoice_doc.docstatus == 1 and invoice_doc.get("return_against"):
            from ecs_posnext.api.order_chain import sync_delivery_after_return
            sync_delivery_after_return(invoice_doc.return_against)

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
                    message=(
                        f"Invoice: {invoice_doc.name}, "
                        f"Error: {str(credit_error)}\n{frappe.get_traceback()}"
                    )
                )

                frappe.msgprint(
                    _("Invoice submitted successfully but credit redemption failed. Please contact administrator."),
                    alert=True,
                    indicator="orange"
                )

        # Log manual rate edits for audit trail
        if doctype == DOCTYPE_SALES_INVOICE:
            incoming_items = invoice.get("items") or []

            for item in incoming_items:
                if cint(item.get(FIELD_IS_RATE_MANUALLY_EDITED)):
                    log_manual_rate_edit({
                        FIELD_ITEM_CODE: item.get(FIELD_ITEM_CODE),
                        "item_name": item.get("item_name"),
                        FIELD_RATE: flt(item.get(FIELD_RATE)),
                        FIELD_ORIGINAL_RATE: flt(
                            item.get(FIELD_ORIGINAL_RATE) or item.get(FIELD_PRICE_LIST_RATE)
                        ),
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
            "branch": invoice_doc.get("branch"),
        }

        if offline_id:
            result["offline_id"] = offline_id
        if invoice_doc.get("is_return") and (data.get("return_handling") or invoice.get("return_handling")):
            # The return dialog already chose the handling: the screen must not ask again.
            result["return_handling_applied"] = 1
            result["wastage_stock_entry"] = wastage_stock_entry

        return result

    except frappe.ValidationError as e:
        frappe.log_error(
            title="POS Submit Invoice ValidationError",
            message=f"Error: {str(e)}\nTraceback: {frappe.get_traceback()}"
        )
        raise

    except Exception:
        frappe.log_error(
            title="Submit Invoice Error",
            message=frappe.get_traceback()
        )
        raise

    finally:
        if sync_record_name and not invoice_submitted:
            _cleanup_failed_sync(sync_record_name)
# ==========================================
# Invoice History Management
# ==========================================


@frappe.whitelist()
def get_invoice(invoice_name):
	"""
	Get a single invoice with all details for POS.

	Args:
		invoice_name: Sales Invoice name

	Returns:
		Complete invoice document with items and payments
	"""
	if not invoice_name:
		frappe.throw(_("Invoice name is required"))

	if not frappe.db.exists("Sales Invoice", invoice_name):
		frappe.throw(_("Invoice {0} does not exist").format(invoice_name))

	# Check permissions
	if not frappe.has_permission("Sales Invoice", "read", invoice_name):
		frappe.throw(_("You don't have permission to view this invoice"))

	if not invoice_name or invoice_name in ["None", "null", "", False]:
		frappe.throw(_("Invoice name is required"))

	# Get invoice document
	invoice = frappe.get_doc("Sales Invoice", invoice_name)

	return invoice.as_dict()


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
# All Orders (Sales Invoices across all branches)
# ==========================================


def _get_user_branch_filter_info():
	"""
	Returns (branch, is_call_center) for the current user.
	'Call Center' users can see all branches.
	Others are restricted to their POS Profile's branch.
	"""
	user = frappe.session.user

	# Find the user's currently open POS shift
	shift = frappe.db.sql("""
		SELECT pos_profile
		FROM `tabPOS Opening Shift`
		WHERE status = 'Open' AND user = %s AND docstatus != 2
		ORDER BY creation DESC
		LIMIT 1
	""", (user,), as_dict=True)

	pos_profile = None
	if shift:
		pos_profile = shift[0].pos_profile
	elif frappe.db.has_column("User", "pos_profile"):
		# Fallback to a default POS Profile on the User — only if that (optional) custom
		# field actually exists. Without this guard the query errors with "Unknown column
		# 'pos_profile'" for any user with no open shift, breaking the whole All Orders list.
		pos_profile = frappe.db.get_value("User", user, "pos_profile")

	# Administrator bypass ONLY if no profile/shift found
	if user == "Administrator" and not pos_profile:
		frappe.logger().debug(f"POS Branch Filter: Administrator bypass (no profile)")
		return None, True

	if not pos_profile:
		frappe.logger().debug(f"POS Branch Filter: No profile found for user {user}")
		return None, False

	branch = frappe.db.get_value("POS Profile", pos_profile, "branch")
	# Case-insensitive check for Call Center
	is_call_center = "call center" in (pos_profile or "").lower()

	frappe.logger().debug(f"POS Branch Filter: User={user}, Profile={pos_profile}, Branch={branch}, CallCenter={is_call_center}")

	return branch, is_call_center


def _get_user_shift_date_range():
	"""
	Get datetime range from the current user's open POS Profile shift.

	Determines the "logical shift window" based on the current time and the
	shift start/end times from the POS Profile, so the date range always
	reflects the CURRENT or LAST shift — not a stale period_start_date from an
	old POS Opening Shift that was never closed.

	Returns (shift_start_datetime, shift_end_datetime) as 'YYYY-MM-DD HH:MM:SS'
	strings for precise time-based filtering. Falls back to full-day range if
	no open shift or no shift times configured.
	"""
	from frappe.utils import get_time, getdate, now_datetime
	from datetime import timedelta

	# Find the user's currently open POS shift
	shift = frappe.db.sql("""
		SELECT pos_profile, period_start_date
		FROM `tabPOS Opening Shift`
		WHERE status = 'Open' AND user = %s AND docstatus != 2
		ORDER BY creation DESC
		LIMIT 1
	""", (frappe.session.user,), as_dict=True)

	today = frappe.utils.today()
	today_date = getdate(today)

	if not shift:
		# No open shift — default to full day today
		return f"{today} 00:00:00", f"{today} 23:59:59"

	pos_profile_name = shift[0].pos_profile
	from ecs_posnext.api.business_day import business_day_range_strings
	_bd = business_day_range_strings(pos_profile_name)
	if _bd:
		return _bd

	profile_data = frappe.db.get_value(
		"POS Profile",
		pos_profile_name,
		["custom_shift_start_time", "custom_shift_end_time"],
		as_dict=True,
	)

	start_time = profile_data.get("custom_shift_start_time") if profile_data else None
	end_time = profile_data.get("custom_shift_end_time") if profile_data else None

	if not start_time or not end_time:
		return f"{today} 00:00:00", f"{today} 23:59:59"

	start_t = get_time(start_time)
	end_t = get_time(end_time)

	now = now_datetime()
	current_time = now.time()

	# Format times as HH:MM:SS
	start_time_str = start_t.strftime("%H:%M:%S")
	end_time_str = end_t.strftime("%H:%M:%S")

	if start_t <= end_t:
		# Same-day shift (e.g. 13:00–18:00)
		if current_time >= start_t:
			# Currently in shift or past shift end — show today's shift
			shift_date = today_date
		else:
			# Before shift start today — show yesterday's shift
			shift_date = today_date - timedelta(days=1)

		return f"{shift_date} {start_time_str}", f"{shift_date} {end_time_str}"
	else:
		# Overnight shift (e.g. 13:00–06:00)
		if current_time >= start_t:
			# After shift start today — shift runs into tomorrow
			next_day = today_date + timedelta(days=1)
			return f"{today_date} {start_time_str}", f"{next_day} {end_time_str}"
		elif current_time <= end_t:
			# Early morning — still in yesterday's shift
			yesterday = today_date - timedelta(days=1)
			return f"{yesterday} {start_time_str}", f"{today_date} {end_time_str}"
		else:
			# Between shifts — show last overnight shift
			yesterday = today_date - timedelta(days=1)
			return f"{yesterday} {start_time_str}", f"{today_date} {end_time_str}"


def _get_pos_profile_shift_date_range(pos_profile):
	"""
	Get datetime range for the logical shift window based on a given POS
	Profile's own custom_shift_start_time / custom_shift_end_time.

	Unlike _get_user_shift_date_range, this does not depend on which user has
	a POS Opening Shift open — every invoice created against the same POS
	Profile resolves to the same window at a given moment, so the M-*/T-*
	counter stays in sync across users/terminals sharing that profile.

	Returns (shift_start_datetime, shift_end_datetime) as 'YYYY-MM-DD HH:MM:SS'
	strings. Falls back to full-day range if no profile or no shift times
	configured.
	"""
	from frappe.utils import get_time, getdate, now_datetime
	from datetime import timedelta

	today = frappe.utils.today()
	today_date = getdate(today)

	if not pos_profile:
		return f"{today} 00:00:00", f"{today} 23:59:59"

	from ecs_posnext.api.business_day import business_day_range_strings
	_bd = business_day_range_strings(pos_profile)
	if _bd:
		return _bd

	profile_data = frappe.db.get_value(
		"POS Profile",
		pos_profile,
		["custom_shift_start_time", "custom_shift_end_time"],
		as_dict=True,
	)

	start_time = profile_data.get("custom_shift_start_time") if profile_data else None
	end_time = profile_data.get("custom_shift_end_time") if profile_data else None

	if not start_time or not end_time:
		return f"{today} 00:00:00", f"{today} 23:59:59"

	start_t = get_time(start_time)
	end_t = get_time(end_time)

	now = now_datetime()
	current_time = now.time()

	start_time_str = start_t.strftime("%H:%M:%S")
	end_time_str = end_t.strftime("%H:%M:%S")

	if start_t <= end_t:
		# Same-day shift (e.g. 13:00-18:00)
		if current_time >= start_t:
			shift_date = today_date
		else:
			shift_date = today_date - timedelta(days=1)

		return f"{shift_date} {start_time_str}", f"{shift_date} {end_time_str}"
	else:
		# Overnight shift (e.g. 13:00-06:00)
		if current_time >= start_t:
			next_day = today_date + timedelta(days=1)
			return f"{today_date} {start_time_str}", f"{next_day} {end_time_str}"
		elif current_time <= end_t:
			yesterday = today_date - timedelta(days=1)
			return f"{yesterday} {start_time_str}", f"{today_date} {end_time_str}"
		else:
			yesterday = today_date - timedelta(days=1)
			return f"{yesterday} {start_time_str}", f"{today_date} {end_time_str}"


def _get_branch_open_shift(branch_name):
	"""
	Find the most recently opened 'Open' POS Opening Shift for a specific branch.
	Uses caching to reduce DB load.
	"""
	if not branch_name:
		return None

	# Try to get from cache first
	cache_key = f"branch_open_shift:{branch_name}"
	cached_val = frappe.cache().get_value(cache_key)
	if cached_val:
		return cached_val

	# 1. Find all POS Profiles associated with this branch
	branch_profiles = frappe.get_all(
		"POS Profile",
		filters={"branch": branch_name, "disabled": 0},
		pluck="name"
	)

	if not branch_profiles:
		return None

	# 2. Find any open shift for these profiles
	open_shift = frappe.db.get_value(
		"POS Opening Shift",
		{
			"pos_profile": ["in", branch_profiles],
			"status": "Open",
			"docstatus": 1
		},
		"name",
		order_by="period_start_date desc"
	)

	# Cache for 86400 seconds (1 day)
	if open_shift in ["None", "null", "", False]:
		open_shift = None

	if open_shift:
		frappe.cache().set_value(cache_key, open_shift, expires_in_sec=86400)

	return open_shift


@frappe.whitelist()
def clear_branch_shift_cache(branch_name):
	"""
	Clear the cached open shift for a branch.
	Called when shifts are opened or closed.
	"""
	if branch_name:
		frappe.cache().delete_value(f"branch_open_shift:{branch_name}")


@frappe.whitelist()
def get_all_orders_config():
	"""
	Get All Orders page configuration for the current user.

	Checks the 'All Orders Settings' DocType to see if the current user
	is listed in the user_date_ranges child table.

	Child table field 'days':
		- 0 = unlimited (user can pick any date range)
		- N = user can view last N days

	Returns:
		dict with:
		- can_select_dates (bool): True if user is in the settings table
		- days (int): Max past days (0 = unlimited)
		- date_from (str): Default start date
		- date_to (str): Default end date
	"""
	from frappe.utils import add_days

	user = frappe.session.user
	can_select = False
	max_days = 0
	date_from = None
	date_to = None
	shift_start = None
	shift_end = None

	try:
		settings = frappe.get_single("All Orders Settings")
		for row in settings.user_date_ranges or []:
			if row.user == user:
				can_select = True
				max_days = cint(row.days)
				break
	except Exception:
		pass

	if can_select:
		date_to = frappe.utils.today()
		if max_days > 0:
			date_from = add_days(date_to, -max_days)
		else:
			# Unlimited — default to last 30 days but user can change freely
			date_from = add_days(date_to, -30)
	else:
		# User not in settings — use shift-based datetime range
		shift_start, shift_end = _get_user_shift_date_range()
		# Extract date portions for the date inputs
		date_from = str(shift_start)[:10]
		date_to = str(shift_end)[:10]

	# Fill defaults if still empty
	if not date_from:
		date_from = frappe.utils.today()
	if not date_to:
		date_to = frappe.utils.today()

	# Include order number limit from the current user's POS Profile
	order_number_limit = 0
	try:
		from ecs_posnext.api.shifts import check_opening_shift
		shift_info = check_opening_shift(frappe.session.user)
		if shift_info and shift_info.get("pos_profile"):
			profile_name = shift_info["pos_profile"].get("name") or shift_info["pos_profile"]
			order_number_limit = cint(
				frappe.db.get_value("POS Profile", profile_name, "custom_order_number_limit") or 0
			)
	except Exception:
		pass

	return {
		"can_select_dates": can_select,
		"days": max_days,
		"date_from": date_from,
		"date_to": date_to,
		"shift_start": shift_start,
		"shift_end": shift_end,
		"order_number_limit": order_number_limit,
	}


@frappe.whitelist()
def update_order_number_limit(pos_profile, limit):
    """Update custom_order_number_limit on the given POS Profile. System Manager only."""
    if "System Manager" not in frappe.get_roles(frappe.session.user):
        frappe.throw(_("Only System Managers can change the Order Number Limit"))

    limit_val = cint(limit)
    if limit_val < 0:
        frappe.throw(_("Limit must be 0 (no cycling) or a positive number"))

    if not frappe.db.exists("POS Profile", pos_profile):
        frappe.throw(_("POS Profile {0} not found").format(pos_profile))

    frappe.db.set_value("POS Profile", pos_profile, "custom_order_number_limit", limit_val)
    frappe.db.commit()
    return {"message": _("Order Number Limit updated to {0}").format(limit_val), "limit": limit_val}


# How far back a customer-number / name search looks (independent of the browse max_days).
SEARCH_LOOKBACK_DAYS = 730


@frappe.whitelist()
def get_all_orders(
	date_from=None,
	date_to=None,
	limit=500,
	search=None,
	respect_dates=None,
	filters=None,
	page=None,
	page_length=50,
	sort_field=None,
	sort_dir=None,
	with_options=None,
):
	"""
	Get all Sales Invoices across all branches for the All Orders page.

	Every filter, the sort and the paging run on the SERVER. Earlier the page loaded
	only the latest 500 rows and filtered them in the browser, so e.g. Miami + Delivery
	over 90 days showed a few dozen orders out of ~2,000.

	Date range security: a user NOT in All Orders Settings is always limited to the
	dates of their shift (client-supplied dates are ignored).

	Args:
		date_from / date_to: Date range (YYYY-MM-DD). Only honoured for users allowed
			to pick dates.
		search: Free text (order #, customer, mobile, branch, driver...). Without an
			explicit date range (respect_dates) it looks back SEARCH_LOOKBACK_DAYS.
		filters: dict / JSON of screen filters — invoice_name, customer, status,
			pos_source, branch, order_type, invoice_type, order_number, driver,
			unique_number.
		page: 1-based page number. When given, returns {rows, total, page,
			page_length[, options]}; when omitted, returns the legacy flat list capped
			at `limit` (kept for any older client still loaded in a browser).
		page_length: Orders per page (1..500).
		sort_field / sort_dir: One of name, customer_name, posting_date, branch,
			grand_total; asc / desc.
		with_options: Also return the dropdown options (statuses, branches, order
			types) for the whole date window, not just the current page. "only" returns
			the options alone, so the screen shows its orders without waiting for them.

	Paging is over ORDERS: an addition (supplement invoice) is not a row of its own —
	it is returned together with its parent order on the same page, so the screen can
	nest it. A text filter that matches an addition brings back its parent order.
	"""
	if isinstance(filters, str):
		filters = json.loads(filters or "{}")
	f = frappe._dict(filters or {})
	search = (search or "").strip()
	customer_term = cstr(f.get("customer")).strip()
	paged = page not in (None, "", 0, "0")

	# ── Date window (enforced server-side) ───────────────────────────────────────
	user = frappe.session.user
	can_select = False
	max_days = 0
	try:
		settings = frappe.get_single("All Orders Settings")
		for row in settings.user_date_ranges or []:
			if row.user == user:
				can_select = True
				max_days = cint(row.days)
				break
	except Exception:
		pass

	from frappe.utils import add_days

	win_range = None
	if can_select:
		date_from = date_from or nowdate()
		date_to = date_to or nowdate()
		# A bare customer lookup (no explicit date range) looks across a broad history
		# window so a customer's older orders are found. Once the user has EXPLICITLY
		# set a date range (respect_dates), the search stays INSIDE that range.
		if (search or customer_term) and not cint(respect_dates):
			date_from = add_days(nowdate(), -SEARCH_LOOKBACK_DAYS)
			date_to = nowdate()
		elif max_days > 0:
			earliest = add_days(nowdate(), -max_days)
			if str(date_from) < earliest:
				date_from = earliest
	else:
		# Not allowed to pick dates: always the shift's dates (what the screen shows
		# them), whatever the client sent.
		shift_start, shift_end = _get_user_shift_date_range()
		date_from = str(shift_start)[:10]
		date_to = str(shift_end)[:10]
		if len(str(shift_start)) > 10 and len(str(shift_end)) > 10:
			win_range = (str(shift_start), str(shift_end))

	params = {"date_from": date_from, "date_to": date_to}

	# ── Visibility (who may see what) ────────────────────────────────────────────
	# Branch Access Control: Call Center sees everything, others see their branch.
	branch, is_call_center = _get_user_branch_filter_info()
	visibility = ["si.posting_date BETWEEN %(date_from)s AND %(date_to)s", "si.docstatus != 2"]
	if win_range:
		visibility.append("TIMESTAMP(si.posting_date, si.posting_time) BETWEEN %(win_from)s AND %(win_to)s")
		params["win_from"], params["win_to"] = win_range
	if not is_call_center:
		visibility.append("si.branch = %(user_branch)s")
		params["user_branch"] = branch or "___NONE___"

	# Order-type visibility: only Call Center users/roles can see Talabat & Delivery.
	cc_roles = {"CallCenterAgent", "Call center supervisor", "Call center manager", "System Manager"}
	has_cc_role = bool(cc_roles & set(frappe.get_roles(user)))
	if not (is_call_center or has_cc_role):
		visibility.append("IFNULL(si.custom_order_type, '') NOT IN ('Talabat', 'Delivery')")

	# Hide return credit notes and fully-returned originals from the All Orders list.
	# Return credit notes carry mixed DB statuses (Return / Unpaid / Overdue) — the
	# "Return" label is derived from is_return — so filter on the flag, not the status.
	visibility.append("IFNULL(si.is_return, 0) = 0")
	# ERPNext sets "Credit Note Issued" on the original as soon as ANY return exists, so
	# the status alone would hide an order after a partial return (and its additions with
	# it). Hide only an order whose items have ALL been returned; a partly returned one
	# stays, shown as "Partly Returned" (see DISPLAY_STATUS_SQL / _enrich_all_orders).
	visibility.append("NOT " + _fully_returned_sql("si"))

	if with_options == "only":
		return {"options": _all_orders_options(visibility, params)}

	# ── Screen filters ───────────────────────────────────────────────────────────
	conds = []

	def like(key, value):
		params[key] = f"%{value}%"

	# Text filters can match the order itself OR one of its additions (so typing an
	# addition's number finds the order it belongs to). `{a}` is the table alias.
	text_parts = []
	if search:
		like("search", search)
		text_parts.append(
			"""(
			{a}.name LIKE %(search)s
			OR {a}.custom_number_order LIKE %(search)s
			OR {a}.contact_mobile LIKE %(search)s
			OR {a}.customer LIKE %(search)s
			OR {a}.customer_name LIKE %(search)s
			OR {a}.pos_profile LIKE %(search)s
			OR {a}.branch LIKE %(search)s
			OR {a}.driver LIKE %(search)s
			OR {a}.custom_unique_talbat_number LIKE %(search)s
			OR EXISTS (SELECT 1 FROM `tabCustomer` sc WHERE sc.name = {a}.customer
				AND (sc.mobile_no LIKE %(search)s OR sc.custom_other_mobile_no LIKE %(search)s))
		)"""
		)
	if f.get("invoice_name"):
		like("f_invoice_name", cstr(f.invoice_name).strip())
		text_parts.append("{a}.name LIKE %(f_invoice_name)s")
	if f.get("order_number"):
		like("f_order_number", cstr(f.order_number).strip())
		text_parts.append("({a}.custom_number_order LIKE %(f_order_number)s OR {a}.name LIKE %(f_order_number)s)")
	if f.get("unique_number"):
		like("f_unique_number", cstr(f.unique_number).strip())
		text_parts.append("{a}.custom_unique_talbat_number LIKE %(f_unique_number)s")
	for part in text_parts:
		# Uncorrelated IN-subquery (materialised once) over the same date window — a
		# correlated EXISTS on the unindexed custom_parent_invoice would scan per row.
		# The second subquery covers older additions linked only by order number
		# (same day & branch, label = order label + "-n").
		conds.append(
			"""({own}
			OR si.name IN (SELECT ts.custom_parent_invoice FROM `tabSales Invoice` ts
				WHERE ts.posting_date >= %(date_from)s AND ts.docstatus != 2
				AND IFNULL(ts.custom_parent_invoice, '') != '' AND {sub})
			OR (si.custom_number_order, si.posting_date, IFNULL(si.branch, '')) IN (
				SELECT SUBSTRING_INDEX(ts.custom_number_order, '-',
					CHAR_LENGTH(ts.custom_number_order) - CHAR_LENGTH(REPLACE(ts.custom_number_order, '-', ''))),
					ts.posting_date, IFNULL(ts.branch, '')
				FROM `tabSales Invoice` ts
				WHERE ts.posting_date >= %(date_from)s AND ts.docstatus != 2
				AND IFNULL(ts.custom_parent_invoice, '') = ''
				AND (CHAR_LENGTH(IFNULL(ts.custom_number_order, ''))
					- CHAR_LENGTH(REPLACE(IFNULL(ts.custom_number_order, ''), '-', ''))) >= 2
				AND {sub}))""".format(own=part.format(a="si"), sub=part.format(a="ts"))
		)

	if customer_term:
		like("f_customer", customer_term)
		conds.append(
			"""(si.customer_name LIKE %(f_customer)s OR si.customer LIKE %(f_customer)s
			OR cust.mobile_no LIKE %(f_customer)s OR cust.custom_other_mobile_no LIKE %(f_customer)s)"""
		)
	if f.get("status"):
		params["f_status"] = f.status
		conds.append(f"{DISPLAY_STATUS_SQL} = %(f_status)s")
	if f.get("pos_source") == "call_center":
		conds.append("si.pos_profile = 'Call Center'")
	elif f.get("pos_source") == "cashier":
		conds.append("IFNULL(si.pos_profile, '') != 'Call Center'")
	if f.get("branch"):
		params["f_branch"] = f.branch
		conds.append("si.branch = %(f_branch)s")
	if f.get("order_type"):
		params["f_order_type"] = f.order_type
		conds.append("si.custom_order_type = %(f_order_type)s")
	if f.get("invoice_type") == "return":
		conds.append("IFNULL(si.is_return, 0) = 1")
	elif f.get("invoice_type") == "regular":
		conds.append("IFNULL(si.is_return, 0) = 0")
	if f.get("driver"):
		params["f_driver"] = f.driver
		# As shown on the row: the driver set here, else the one the Dispatcher sent it with
		conds.append(
			"""(si.driver = %(f_driver)s OR (IFNULL(si.driver, '') = '' AND si.name IN (
				SELECT da.order_reference FROM `tabDelivery Assignment` da
				WHERE da.driver = %(f_driver)s AND da.order_doctype = 'Sales Invoice' AND da.docstatus != 2
				  AND NOT EXISTS (SELECT 1 FROM `tabDelivery Assignment` later
					WHERE later.order_reference = da.order_reference
					  AND later.order_doctype = 'Sales Invoice' AND later.docstatus != 2
					  AND later.creation > da.creation))))"""
		)

	if not paged:
		# Legacy flat list (older client): same filters, capped, newest first.
		where = " AND ".join(visibility + conds)
		limit_clause = "" if search else "LIMIT %(limit)s"
		params["limit"] = cint(limit) or 500
		invoices = frappe.db.sql(
			f"""SELECT {ALL_ORDERS_FIELDS}
			FROM `tabSales Invoice` si
				LEFT JOIN `tabCustomer` cust ON cust.name = si.customer
				LEFT JOIN `tabKDS Order` ko ON ko.sales_invoice = si.name
			WHERE {where}
			ORDER BY si.posting_date DESC, si.posting_time DESC, si.creation DESC
			{limit_clause}""",
			params,
			as_dict=True,
		)
		return _enrich_all_orders(invoices)

	# ── Paged: one row per ORDER ─────────────────────────────────────────────────
	# An addition is linked by custom_parent_invoice; older ones only by order number
	# (parent "M-62" → addition "M-62-7", same branch & day). Neither is a row of its own,
	# unless its order is gone (returned whole or cancelled): an addition the customer kept
	# would otherwise be nowhere on the screen, with no way to print, collect or return it.
	top_level = [
		f"""(IFNULL(si.custom_parent_invoice, '') = '' OR EXISTS (
			SELECT 1 FROM `tabSales Invoice` pp
			WHERE pp.name = si.custom_parent_invoice AND (pp.docstatus = 2 OR {_fully_returned_sql("pp")})
		))""",
		"""NOT (
			IFNULL(si.custom_parent_invoice, '') = '' AND
			(CHAR_LENGTH(IFNULL(si.custom_number_order, '')) - CHAR_LENGTH(REPLACE(IFNULL(si.custom_number_order, ''), '-', ''))) >= 2
			AND EXISTS (
				SELECT 1 FROM `tabSales Invoice` lp
				WHERE lp.posting_date = si.posting_date
				  AND IFNULL(lp.branch, '') = IFNULL(si.branch, '')
				  AND lp.docstatus != 2 AND lp.name != si.name
				  AND lp.custom_number_order = SUBSTRING_INDEX(
					si.custom_number_order, '-',
					CHAR_LENGTH(si.custom_number_order) - CHAR_LENGTH(REPLACE(si.custom_number_order, '-', ''))
				  )
			)
		)""",
	]
	where = " AND ".join(visibility + top_level + conds)
	base_from = "FROM `tabSales Invoice` si"
	if customer_term:
		base_from += " LEFT JOIN `tabCustomer` cust ON cust.name = si.customer"

	page = max(1, cint(page))
	page_length = min(max(1, cint(page_length) or 50), 500)
	params["page_length"] = page_length
	params["offset"] = (page - 1) * page_length

	direction = "ASC" if cstr(sort_dir).lower() == "asc" else "DESC"
	sort_columns = {
		"name": "si.name",
		"customer_name": "si.customer_name",
		"branch": "si.branch",
		"grand_total": "si.grand_total",
	}
	if sort_field in sort_columns:
		order_by = f"{sort_columns[sort_field]} {direction}, si.posting_date DESC, si.posting_time DESC, si.creation DESC"
	else:
		order_by = f"si.posting_date {direction}, si.posting_time {direction}, si.creation {direction}"

	# The page and the number of orders come out of the same pass over the window
	found = frappe.db.sql(
		f"""SELECT si.name, COUNT(*) OVER() {base_from} WHERE {where}
		ORDER BY {order_by} LIMIT %(page_length)s OFFSET %(offset)s""",
		params,
	)
	names = [r[0] for r in found]
	if found:
		total = found[0][1]
	else:
		total = frappe.db.sql(f"SELECT COUNT(*) {base_from} WHERE {where}", params)[0][0] if page > 1 else 0

	rows = []
	if names:
		# The page's orders, in page order, plus their additions (any filter-matching
		# or not — they belong to the order), so the screen can nest them.
		params["page_names"] = tuple(names)
		parents = frappe.db.sql(
			f"""SELECT {ALL_ORDERS_FIELDS}
			FROM `tabSales Invoice` si
				LEFT JOIN `tabCustomer` cust ON cust.name = si.customer
				LEFT JOIN `tabKDS Order` ko ON ko.sales_invoice = si.name
			WHERE si.name IN %(page_names)s""",
			params,
			as_dict=True,
		)
		position = {n: i for i, n in enumerate(names)}
		parents.sort(key=lambda r: position.get(r.name, 0))

		# Additions are never dated before their order, so bound the scan by the page's
		# earliest order date (uses the posting_date index; the link column has none).
		supp_visibility = " AND ".join(c for c in visibility if "posting_date" not in c)
		params["supp_from"] = min(p.posting_date for p in parents)
		select_supp = f"""SELECT {ALL_ORDERS_FIELDS}
			FROM `tabSales Invoice` si
				LEFT JOIN `tabCustomer` cust ON cust.name = si.customer
				LEFT JOIN `tabKDS Order` ko ON ko.sales_invoice = si.name
			WHERE {supp_visibility}
			  AND si.name NOT IN %(page_names)s"""
		supplements = frappe.db.sql(
			f"""{select_supp}
			  AND si.posting_date >= %(supp_from)s
			  AND si.custom_parent_invoice IN %(page_names)s
			ORDER BY si.posting_date, si.posting_time, si.creation""",
			params,
			as_dict=True,
		)

		# Older additions linked only by order number: same branch & day, label is the
		# order's label plus one more "-n" segment (M-62 → M-62-7).
		parent_by_label = {
			(p.posting_date, p.branch or "", p.custom_number_order): p
			for p in parents
			if p.custom_number_order
		}
		if parent_by_label:
			params["page_dates"] = tuple({k[0] for k in parent_by_label})
			for s in frappe.db.sql(
				f"""{select_supp}
				  AND si.posting_date IN %(page_dates)s
				  AND IFNULL(si.custom_parent_invoice, '') = ''
				  AND (CHAR_LENGTH(IFNULL(si.custom_number_order, ''))
				       - CHAR_LENGTH(REPLACE(IFNULL(si.custom_number_order, ''), '-', ''))) >= 2
				ORDER BY si.posting_date, si.posting_time, si.creation""",
				params,
				as_dict=True,
			):
				label = s.custom_number_order.rsplit("-", 1)[0]
				if (s.posting_date, s.branch or "", label) in parent_by_label:
					supplements.append(s)

		rows = _enrich_all_orders(parents + supplements)

	out = {"rows": rows, "total": cint(total), "page": page, "page_length": page_length}

	if cint(with_options):
		out["options"] = _all_orders_options(visibility, params)

	return out


def _all_orders_options(visibility, params):
	"""Dropdown options for the whole window the user can see (not just one page)."""
	found = frappe.db.sql(
		f"""SELECT DISTINCT {DISPLAY_STATUS_SQL}, si.branch, si.custom_order_type
		FROM `tabSales Invoice` si WHERE {" AND ".join(visibility)}""",
		params,
	)
	statuses, branches, order_types = (sorted({r[i] for r in found if r[i]}) for i in range(3))
	return {"statuses": statuses, "branches": branches, "order_types": order_types}


def _fully_returned_sql(alias):
	"""True for an invoice whose items have ALL been returned. `alias` is its table alias."""
	return f"""(IFNULL({alias}.status, '') = 'Credit Note Issued' AND (
		SELECT IFNULL(SUM(ABS(ri.qty)), 0)
		FROM `tabSales Invoice Item` ri
		INNER JOIN `tabSales Invoice` rs ON rs.name = ri.parent
		WHERE rs.return_against = {alias}.name AND rs.is_return = 1 AND rs.docstatus = 1
	) >= (
		SELECT IFNULL(SUM(ABS(oi.qty)), 0) FROM `tabSales Invoice Item` oi WHERE oi.parent = {alias}.name
	) - 0.001)"""


def _returns_by_invoice(names):
	"""What came back on each invoice: {name: {"total": amount, "items": [...]}}."""
	out = {}
	if not names:
		return out
	params = {"names": tuple(names)}
	for r in frappe.db.sql(
		"""SELECT return_against, SUM(ABS(grand_total)) AS total
		FROM `tabSales Invoice`
		WHERE is_return = 1 AND docstatus = 1 AND return_against IN %(names)s
		GROUP BY return_against""",
		params,
		as_dict=True,
	):
		out[r.return_against] = {"total": flt(r.total), "items": []}
	if out:
		for r in frappe.db.sql(
			"""SELECT rs.return_against, ri.item_code, ri.item_name, SUM(ABS(ri.qty)) AS qty
			FROM `tabSales Invoice Item` ri
			INNER JOIN `tabSales Invoice` rs ON rs.name = ri.parent
			WHERE rs.is_return = 1 AND rs.docstatus = 1 AND rs.return_against IN %(names)s
			GROUP BY rs.return_against, ri.item_code, ri.item_name""",
			params,
			as_dict=True,
		):
			out[r.return_against]["items"].append(
				{"item_code": r.item_code, "item_name": r.item_name, "qty": flt(r.qty)}
			)
	return out


# Same rule as the display_status set in _enrich_all_orders — kept in SQL so the
# Status filter runs on the server.
DISPLAY_STATUS_SQL = """(CASE
	WHEN si.docstatus = 0 THEN 'Draft'
	WHEN IFNULL(si.is_return, 0) = 1 THEN 'Return'
	WHEN si.outstanding_amount > 0 THEN 'Unpaid'
	WHEN si.status = 'Paid' THEN 'Paid'
	WHEN si.status = 'Credit Note Issued' THEN 'Partly Returned'
	ELSE COALESCE(NULLIF(si.status, ''), 'Submitted')
END)"""

ALL_ORDERS_FIELDS = """
	si.name,
	si.customer,
	si.customer_name,
	si.posting_date,
	si.posting_time,
	si.grand_total,
	si.net_total,
	si.paid_amount,
	si.outstanding_amount,
	si.status,
	si.docstatus,
	si.is_return,
	si.return_against,
	si.is_pos,
	si.pos_profile,
	si.currency,
	si.custom_order_type,
	si.custom_number_order,
	si.custom_parent_invoice,
	si.custom_parent_order,
	si.custom_receipt_number,
	si.custom_third_party_referance_number,
	si.custom_unique_talbat_number,
	si.branch,
	si.driver,
	si.owner,
	COALESCE(si.custom_is_rejected, 0) AS custom_is_rejected,
	si.custom_payment_type,
	si.custom_rejection_reason,
	COALESCE(cust.mobile_no, '') AS mobile_no,
	COALESCE(cust.custom_other_mobile_no, '') AS other_mobile_no,
	ko.status AS kds_status
"""


def _enrich_all_orders(invoices):
	"""Attach items, creator name, delivery status, whole-order outstanding and the
	display status to All Orders rows."""
	# Batch-load items for all invoices
	if invoices:
		invoice_names = [inv.name for inv in invoices]
		placeholders = ", ".join(["%s"] * len(invoice_names))
		items = frappe.db.sql(f"""
			SELECT
				parent,
				item_code,
				item_name,
				qty,
				rate,
				amount,
				uom,
				custom_selected_components,
				removed_ingredients
			FROM
				`tabSales Invoice Item`
			WHERE
				parent IN ({placeholders})
			ORDER BY
				parent, idx
		""", tuple(invoice_names), as_dict=True)

		# Group items by invoice
		items_map = {}
		for item in items:
			items_map.setdefault(item.parent, []).append(item)

		# Resolve creator (owner) display names in one batch
		owner_ids = list({inv.owner for inv in invoices if inv.get("owner")})
		owner_name_map = {}
		if owner_ids:
			for u in frappe.get_all(
				"User", filters=[["name", "in", owner_ids]], fields=["name", "full_name"]
			):
				owner_name_map[u.name] = u.full_name

		# Latest non-cancelled Delivery Assignment per invoice (delivery flow): its status
		# and its driver. The Dispatcher keeps the driver there, not on the invoice.
		da_rows = frappe.db.sql(f"""
			SELECT da.order_reference, da.status, da.driver
			FROM `tabDelivery Assignment` da
			INNER JOIN (
				SELECT order_reference, MAX(creation) AS mx
				FROM `tabDelivery Assignment`
				WHERE order_doctype = 'Sales Invoice' AND docstatus != 2
				  AND order_reference IN ({placeholders})
				GROUP BY order_reference
			) latest ON latest.order_reference = da.order_reference AND latest.mx = da.creation
			WHERE da.order_doctype = 'Sales Invoice' AND da.docstatus != 2
		""", tuple(invoice_names), as_dict=True)
		da_map = {r.order_reference: r for r in da_rows}

		# What each ORDER still owes, additions included. An addition is a separate
		# supplement invoice, so a parent row's own outstanding understates the order and
		# the cashier settles it without ever seeing the addition. Computed per root, so
		# the extra work is one pass over the roots actually present on this page.
		chain_out_map = {}
		roots = {inv.get("custom_parent_order") or inv.name for inv in invoices}
		if roots:
			# Two lookups by index: asking for "parent, or else name" in one condition reads
			# every invoice in the table for each page
			for r in frappe.db.sql("""
				SELECT root, SUM(due) AS due FROM (
					SELECT name AS root, outstanding_amount AS due
					FROM `tabSales Invoice`
					WHERE name IN %(roots)s AND IFNULL(custom_parent_order, '') = ''
					  AND docstatus = 1 AND IFNULL(is_return, 0) = 0
					UNION ALL
					SELECT custom_parent_order AS root, outstanding_amount AS due
					FROM `tabSales Invoice`
					WHERE custom_parent_order IN %(roots)s
					  AND docstatus = 1 AND IFNULL(is_return, 0) = 0
				) chain
				GROUP BY root
			""", {"roots": tuple(roots)}, as_dict=True):
				chain_out_map[r.root] = flt(r.due)

		returns_map = _returns_by_invoice([inv.name for inv in invoices])
		for inv in invoices:
			inv.items = items_map.get(inv.name, [])
			returned = returns_map.get(inv.name) or {}
			inv.returned_total = returned.get("total", 0)
			inv.returned_items = returned.get("items", [])
			inv.owner_name = owner_name_map.get(inv.owner) or inv.owner
			# Delivery status from the Delivery Assignment (empty for non-delivery orders)
			delivery = da_map.get(inv.name) or {}
			inv.delivery_status = delivery.get("status")
			inv.driver = inv.driver or delivery.get("driver")

			# Whole-order figure for the row that IS the order; an addition row keeps its
			# own amount so paying it directly never double-charges the order.
			# is_addition also lets the screen label the row as an addition.
			inv.is_addition = bool(inv.get("custom_parent_order"))
			inv.chain_outstanding = (
				flt(inv.outstanding_amount)
				if inv.is_addition
				else flt(chain_out_map.get(inv.name, inv.outstanding_amount))
			)

			# Derive a display status
			if inv.docstatus == 0:
				inv.display_status = "Draft"
			elif inv.is_return:
				inv.display_status = "Return"
			elif inv.outstanding_amount > 0:
				inv.display_status = "Unpaid"
			elif inv.status == "Paid":
				inv.display_status = "Paid"
			elif inv.status == "Credit Note Issued":
				# Fully returned orders are filtered out of the list, so any left is partial.
				inv.display_status = "Partly Returned"
			else:
				inv.display_status = inv.status or "Submitted"

	return invoices


@frappe.whitelist()
def get_active_drivers():
	"""
	Get all drivers with status 'Active'.

	Returns:
		List of dicts with name and full_name for each active driver.
	"""
	drivers = frappe.get_all(
		"Driver",
		filters={"status": "Active"},
		fields=["name", "full_name"],
		order_by="full_name asc",
		limit_page_length=0,
	)
	return drivers


@frappe.whitelist()
def assign_driver_to_invoice(invoice_name, driver):
	"""
	Assign a driver to a Sales Invoice.

	Args:
		invoice_name: Sales Invoice name
		driver: Driver name (ID) to assign

	Returns:
		dict with success message
	"""
	if not invoice_name or not frappe.db.exists("Sales Invoice", invoice_name):
		frappe.throw(_("Invoice {0} does not exist").format(invoice_name))

	if driver and not frappe.db.exists("Driver", driver):
		frappe.throw(_("Driver {0} does not exist").format(driver))

	frappe.db.set_value("Sales Invoice", invoice_name, "driver", driver or "")
	frappe.db.commit()

	# Emit realtime event so other open AllOrders pages refresh
	try:
		pos_profile = frappe.db.get_value("Sales Invoice", invoice_name, "pos_profile") or ""
		frappe.publish_realtime(
			event="pos_order_changed",
			message={
				"invoice_name": invoice_name,
				"action": "update",
				"pos_profile": pos_profile,
				"timestamp": frappe.utils.now(),
			},
			user=None,
			after_commit=True,
		)
	except Exception:
		pass

	driver_name = ""
	if driver:
		driver_name = frappe.db.get_value("Driver", driver, "full_name") or driver

	return {"message": _("Driver {0} assigned to {1}").format(driver_name, invoice_name)}


def _remove_delivery_charge_row(invoice_doc):
	"""Strip the Delivery Charges tax row (if any) and return it for GL bookkeeping."""
	existing_charge_name = invoice_doc.get("posa_delivery_charges")
	removed_row = None
	if existing_charge_name:
		for row in invoice_doc.taxes:
			if row.description == existing_charge_name:
				removed_row = row
				break
		invoice_doc.taxes = [t for t in invoice_doc.taxes if t.description != existing_charge_name]
	return removed_row


def _post_delivery_charge_gl_adjustment(invoice_doc, delta, removed_row, new_charge):
	"""Book a balancing GL adjustment for the delivery-charge delta on an already
	submitted invoice, without touching the GL entries created at submit time.

	Mirrors the pattern used by WalletTransaction.build_gl_entries: self.get_gl_dict()
	for company/posting_date/voucher fields, then erpnext's make_gl_entries().
	"""
	from erpnext.accounts.general_ledger import make_gl_entries

	if delta > 0:
		shipping_account = new_charge and new_charge.get("shipping_account")
		cost_center = new_charge and new_charge.get("cost_center")
	else:
		shipping_account = removed_row and removed_row.account_head
		cost_center = removed_row and removed_row.cost_center

	if not shipping_account:
		# Nothing to safely book against; the invoice fields are still correct,
		# only the GL side is skipped.
		return

	amount = abs(flt(delta))
	remarks = _("Delivery charge adjustment: order type changed to {0}").format(invoice_doc.custom_order_type)
	debtors_row = {
		"account": invoice_doc.debit_to,
		"party_type": "Customer",
		"party": invoice_doc.customer,
		"against": shipping_account,
		"against_voucher_type": "Sales Invoice",
		"against_voucher": invoice_doc.name,
		"cost_center": invoice_doc.get("cost_center") or cost_center,
		"remarks": remarks,
	}
	shipping_row = {
		"account": shipping_account,
		"against": invoice_doc.customer,
		"cost_center": cost_center,
		"remarks": remarks,
	}

	if delta > 0:
		debtors_row.update({"debit": amount, "debit_in_account_currency": amount})
		shipping_row.update({"credit": amount, "credit_in_account_currency": amount})
	else:
		debtors_row.update({"credit": amount, "credit_in_account_currency": amount})
		shipping_row.update({"debit": amount, "debit_in_account_currency": amount})

	gl_entries = [invoice_doc.get_gl_dict(debtors_row), invoice_doc.get_gl_dict(shipping_row)]
	make_gl_entries(
		gl_entries,
		cancel=False,
		update_outstanding="Yes",
		merge_entries=frappe.db.get_single_value("Accounts Settings", "merge_similar_account_heads"),
	)


def _validate_refund_mode(invoice_doc, mode_of_payment):
	if not frappe.db.exists("Mode of Payment", mode_of_payment):
		frappe.throw(_("Invalid mode of payment: {0}").format(mode_of_payment))
	if not get_bank_cash_account(mode_of_payment, invoice_doc.company).get("account"):
		frappe.throw(
			_("No account is set for mode of payment {0} in company {1}.").format(mode_of_payment, invoice_doc.company)
		)


@frappe.whitelist()
def get_convert_order_type_preview(invoice_name, order_type):
	"""What converting to `order_type` would do, without changing anything.

	Used by All Orders to ask for confirmation and, for a paid order that loses its delivery
	fee, to let the user pick the refund method. Zone changes into Delivery are not previewed.
	"""
	invoice_doc = frappe.get_doc("Sales Invoice", invoice_name)
	frappe.has_permission("Sales Invoice", "read", doc=invoice_doc, throw=True)
	fee = 0
	refund_due = 0
	if order_type != "Delivery" and invoice_doc.docstatus == 1:
		old_total = flt(invoice_doc.grand_total)
		collected = old_total - flt(invoice_doc.outstanding_amount)  # Payment Entries included
		removed = _remove_delivery_charge_row(invoice_doc)
		fee = flt(removed.tax_amount) if removed else 0
		invoice_doc.calculate_taxes_and_totals()
		delta = flt(invoice_doc.grand_total) - old_total
		if delta < 0:
			refund_due = min(abs(delta), max(collected - flt(invoice_doc.grand_total), 0))
	modes = []
	if refund_due > 0:
		paid = frappe.get_all(
			"Sales Invoice Payment",
			filters={"parent": invoice_name, "amount": [">", 0]},
			fields=["mode_of_payment", "amount"],
			order_by="amount desc",
		)
		modes = [p.mode_of_payment for p in paid if p.mode_of_payment]
		profile_modes = frappe.get_all(
			"POS Payment Method", filters={"parent": invoice_doc.pos_profile}, pluck="mode_of_payment", order_by="idx"
		) if invoice_doc.pos_profile else []
		for m in profile_modes:
			if m not in modes:
				modes.append(m)
		# The Talabat card is only for Talabat orders - never offer it as a refund method
		# for a Pickup / Dine In order.
		from ecs_posnext.api.sales_invoice_hooks import is_payment_mode_allowed_for_order_type

		modes = [m for m in modes if is_payment_mode_allowed_for_order_type(m, order_type)] or modes
	return {
		"fee": fee,
		"refund_due": flt(refund_due),
		"modes": modes,
		"default_mode": modes[0] if modes else None,
		"currency": invoice_doc.currency,
	}


def _create_fee_refund_payment_entry(invoice_doc, amount, mode_of_payment):
	"""Pay `amount` back to the customer against the invoice.

	Accounting: Dr Debtors (customer, against the invoice - clears the credit balance the
	fee removal created) / Cr the refund mode's cash/bank account. Together with the fee
	adjustment (Dr Debtors / Cr Delivery income) the net effect is Dr Delivery income /
	Cr cash-bank, and the invoice's outstanding returns to 0.
	"""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	from ecs_posnext.api.cashier_shift import _is_cash_mode, open_shift_for_profile

	pe = get_payment_entry("Sales Invoice", invoice_doc.name, party_amount=-flt(amount))
	bank = get_bank_cash_account(mode_of_payment, invoice_doc.company)
	pe.payment_type = "Pay"
	pe.mode_of_payment = mode_of_payment
	pe.paid_from = bank.get("account")
	pe.paid_from_account_currency = bank.get("account_currency") or invoice_doc.currency
	pe.paid_amount = flt(amount)
	pe.received_amount = flt(amount)
	pe.remarks = _("Refund of delivery fee: order {0} converted to {1}").format(
		invoice_doc.name, invoice_doc.custom_order_type
	)
	if _is_cash_mode(mode_of_payment) and invoice_doc.get("branch"):
		profile = frappe.db.get_value("POS Profile", {"branch": invoice_doc.branch, "disabled": 0}, "name")
		shift = open_shift_for_profile(profile, prefer_user=frappe.session.user) if profile else None
		if shift:
			pe.reference_no = shift
			cs = frappe.db.get_value(
				"POS Cashier Shift", {"pos_opening_shift": shift}, ["name", "pos_business_day"], as_dict=True
			)
			if cs:
				if pe.meta.has_field("custom_pos_cashier_shift"):
					pe.custom_pos_cashier_shift = cs.name
				if pe.meta.has_field("custom_pos_business_day"):
					pe.custom_pos_business_day = cs.pos_business_day
	# Bank-type accounts require a reference; a cash refund keeps the shift in reference_no.
	pe.reference_no = pe.reference_no or invoice_doc.name
	pe.reference_date = pe.reference_date or nowdate()
	pe.flags.ignore_permissions = True
	pe.insert()
	pe.submit()
	return pe


def _log_order_type_change(invoice_doc, old_type, new_type, fee, delta, refund_due, mode, refund_pe):
	"""Leave a trace on the invoice: who changed the order type, the fee and the refund."""
	lines = [
		_("Order type changed from {0} to {1} by {2}.").format(old_type or "-", new_type, frappe.session.user),
	]
	if fee or delta:
		lines.append(_("Delivery fee removed/changed: {0}; invoice total change: {1}.").format(fee, delta))
	if refund_due > 0:
		lines.append(
			_("Fee refunded: {0} by {1} (Payment Entry {2}).").format(refund_due, mode, refund_pe.name if refund_pe else "-")
		)
	invoice_doc.add_comment("Info", "<br>".join(lines))


@frappe.whitelist()
def convert_order_type(invoice_name, order_type, territory=None, refund_mode_of_payment=None):
	"""Convert an order between Pickup/Delivery/Dine In from the All Orders page.

	When the order was already paid, dropping/lowering the delivery fee leaves a credit
	balance (negative outstanding). The caller must then pass `refund_mode_of_payment`:
	a Payment Entry (Pay to the customer, against the invoice) is booked in the same
	transaction so outstanding goes back to 0. Who/what/how much is logged on the invoice.

	Unlike a plain field rename, this must keep the Delivery Charges tax row,
	posa_delivery_charges*, territory and grand_total/outstanding_amount in sync
	with the new type — switching into Delivery adds the zone's charge, switching
	out of it removes whatever charge is currently on the invoice. Orders here are
	always submitted (the All Orders buttons only show for docstatus == 1), so the
	update bypasses validate()/on_submit (same approach already used by
	assign_driver_to_invoice) and, since that also skips GL regeneration, posts a
	small balancing GL adjustment for the resulting total delta.
	"""
	from ecs_posnext.api.customers import get_delivery_charge_for_territory

	allowed = ("Delivery", "Pickup", "Dine In")
	if order_type not in allowed:
		frappe.throw(_("Invalid order type: {0}").format(order_type))

	invoice_doc = frappe.get_doc("Sales Invoice", invoice_name)
	if invoice_doc.docstatus == 2:
		frappe.throw(_("Cannot change the order type of a cancelled invoice."))

	old_grand_total = flt(invoice_doc.grand_total)
	# What the customer actually paid so far, from the ledger-based outstanding saved on the
	# invoice. calculate_taxes_and_totals() below recomputes outstanding from the invoice's
	# own payment rows only, so it misses a Payment Entry (Call Center / cash on delivery
	# collection) and the paid fee was never refunded - the order stayed with a credit.
	collected = old_grand_total - flt(invoice_doc.outstanding_amount)
	removed_row = _remove_delivery_charge_row(invoice_doc)

	# An addition rides along on the order's trip — it is a separate invoice, but the
	# customer paid for delivery once on the original. Converting it to Delivery must set
	# the type and zone WITHOUT charging the trip again; the charge belongs on the order.
	is_addition = bool(invoice_doc.get("custom_parent_order"))

	new_charge = None
	if order_type == "Delivery":
		if not territory:
			frappe.throw(_("Please select a delivery zone to convert this order to Delivery."))
		new_charge = get_delivery_charge_for_territory(
			territory,
			invoice_doc.pos_profile,
			branch=invoice_doc.get("branch"),
			order_amount=old_grand_total - flt(removed_row.tax_amount if removed_row else 0),
		)
		if not new_charge:
			frappe.throw(_("No delivery charge is configured for zone {0}.").format(territory))

		invoice_doc.territory = territory
		if is_addition:
			invoice_doc.posa_delivery_charges = None
			invoice_doc.posa_delivery_charges_rate = 0
		else:
			invoice_doc.posa_delivery_charges = new_charge["name"]
			invoice_doc.posa_delivery_charges_rate = new_charge["rate"]
		if flt(new_charge["rate"]) and not is_addition:
			invoice_doc.append("taxes", {
				"charge_type": "Actual",
				"description": new_charge["name"],
				"tax_amount": new_charge["rate"],
				"cost_center": new_charge["cost_center"],
				"account_head": new_charge["shipping_account"],
				"add_deduct_tax": "Add",
				"included_in_print_rate": 0,
			})
	else:
		invoice_doc.posa_delivery_charges = None
		invoice_doc.posa_delivery_charges_rate = 0

	old_order_type = invoice_doc.custom_order_type
	old_fee = flt(removed_row.tax_amount) if removed_row else 0
	invoice_doc.custom_order_type = order_type
	invoice_doc.calculate_taxes_and_totals()
	delta = flt(invoice_doc.grand_total) - old_grand_total

	# Fee already collected: the new total is lower than what the customer paid.
	refund_due = 0
	if invoice_doc.docstatus == 1:
		invoice_doc.outstanding_amount = flt(
			flt(invoice_doc.grand_total) - collected, invoice_doc.precision("outstanding_amount")
		)
	if invoice_doc.docstatus == 1 and delta < 0:
		refund_due = min(abs(delta), max(-flt(invoice_doc.outstanding_amount), 0))
		refund_due = flt(refund_due, invoice_doc.precision("grand_total"))
		if refund_due > 0:
			if not refund_mode_of_payment:
				frappe.throw(
					_("The delivery fee {0} was already paid. Choose how to refund it before converting.").format(refund_due),
					title=_("Refund Method Required"),
				)
			_validate_refund_mode(invoice_doc, refund_mode_of_payment)

	refund_pe = None
	if invoice_doc.docstatus == 1:
		invoice_doc.flags.ignore_validate_update_after_submit = True
		invoice_doc.flags.ignore_permissions = True
		invoice_doc.db_update()
		invoice_doc.update_children()
		if delta:
			_post_delivery_charge_gl_adjustment(invoice_doc, delta, removed_row, new_charge)
		if refund_due > 0:
			refund_pe = _create_fee_refund_payment_entry(invoice_doc, refund_due, refund_mode_of_payment)
		_log_order_type_change(invoice_doc, old_order_type, order_type, old_fee, delta, refund_due, refund_mode_of_payment, refund_pe)
		invoice_doc.reload()
	else:
		invoice_doc.flags.ignore_permissions = True
		invoice_doc.save()

	frappe.db.commit()
	try:
		frappe.publish_realtime(
			event="pos_order_changed",
			message={
				"invoice_name": invoice_name,
				"action": "update",
				"pos_profile": invoice_doc.pos_profile or "",
			},
			after_commit=True,
		)
	except Exception:
		pass
	return {
		"status": "success",
		"grand_total": invoice_doc.grand_total,
		"outstanding_amount": invoice_doc.outstanding_amount,
		"refunded": refund_due,
		"refund_payment_entry": refund_pe.name if refund_pe else None,
	}


@frappe.whitelist()
def get_all_order_items(invoice_name):
	"""
	Get items for a specific Sales Invoice.

	Args:
		invoice_name: Sales Invoice name

	Returns:
		List of items with details
	"""
	if not invoice_name or not frappe.db.exists("Sales Invoice", invoice_name):
		frappe.throw(_("Invoice not found"))

	items = frappe.db.sql("""
		SELECT
			item_code,
			item_name,
			qty,
			rate,
			amount,
			uom
		FROM
			`tabSales Invoice Item`
		WHERE
			parent = %(invoice_name)s
		ORDER BY
			idx
	""", {"invoice_name": invoice_name}, as_dict=True)

	return items



@frappe.whitelist()
def get_need_my_action_orders():
	user = frappe.session.user
	branch, is_call_center = _get_user_branch_filter_info()

	branch_cond = ""
	branch_params = {}
	if not is_call_center:
		branch_cond = " AND si.branch = %(user_branch)s "
		branch_params["user_branch"] = branch or "___NONE___"

	invoices = frappe.db.sql("""
		SELECT
			si.name,
			si.customer,
			si.customer_name,
			si.posting_date,
			si.posting_time,
			si.grand_total,
			si.net_total,
			si.paid_amount,
			si.outstanding_amount,
			si.status,
			si.docstatus,
			si.is_return,
			si.return_against,
			si.is_pos,
			si.pos_profile,
			si.currency,
			si.custom_order_type,
			si.custom_number_order,
			si.custom_parent_invoice,
			si.custom_receipt_number,
			si.custom_third_party_referance_number,
			si.custom_unique_talbat_number,
			si.branch,
			si.driver,
			COALESCE(NULLIF(si.contact_mobile, ''), cust.mobile_no) AS mobile_no,
			cust.custom_other_mobile_no AS other_mobile_no
		FROM
			`tabSales Invoice` si
			LEFT JOIN `tabCustomer` cust ON cust.name = si.customer
		WHERE
			si.docstatus = 0
			AND (COALESCE(si.custom_is_rejected, 0) = 0)
			AND (COALESCE(si.custom_order_type, '') != 'Talabat')
			AND (LOWER(si.pos_profile) LIKE '%%call center%%' OR EXISTS(
				SELECT 1 FROM `tabTag Link` tl WHERE tl.document_type='Sales Invoice' AND tl.document_name=si.name AND tl.tag='Call Center'
			))
			{branch_cond}
		ORDER BY
			si.posting_date DESC,
			si.posting_time DESC,
			si.creation DESC
	""".format(branch_cond=branch_cond), branch_params, as_dict=True)

	# Batch-load items for all invoices
	if invoices:
		invoice_names = [inv.name for inv in invoices]
		placeholders = ", ".join(["%s"] * len(invoice_names))
		items = frappe.db.sql(f"""
			SELECT
				parent,
				item_code,
				item_name,
				qty,
				rate,
				amount,
				uom,
				warehouse
			FROM
				`tabSales Invoice Item`
			WHERE
				parent IN ({placeholders})
			ORDER BY
				parent, idx
		""", tuple(invoice_names), as_dict=True)

		items_map = {}
		for item in items:
			items_map.setdefault(item.parent, []).append(item)

		for inv in invoices:
			inv.items = items_map.get(inv.name, [])
			inv.display_status = "Draft"

	return invoices


# ==========================================
# Draft Invoice Management
# ==========================================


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
def get_unpaid_invoice_for_table(table_number):
    """Get the latest unpaid Sales Invoice for a given table."""
    invoice_name = frappe.db.get_value(
        "Sales Invoice",
        {
            "custom_table_number": table_number,
            "docstatus": 1,
            "custom_order_type": "Dine In",
            "outstanding_amount": (">", 0)
        },
        "name",
        order_by="modified desc"
    )
    if invoice_name:
        return frappe.get_cached_doc("Sales Invoice", invoice_name).as_dict()
    return None


@frappe.whitelist()
def delete_invoice(invoice):
    """Delete draft invoice."""
    doctype = "Sales Invoice"

    if not frappe.db.exists(doctype, invoice):
        frappe.throw(_("Invoice {0} does not exist").format(invoice))

    # Check if it's a draft
    if frappe.db.get_value(doctype, invoice, "docstatus") != 0:
        frappe.throw(_("Cannot delete submitted invoice {0}").format(invoice))

    from ecs_posnext.api.branch_scope import assert_own_branch
    assert_own_branch(frappe.db.get_value(doctype, invoice, "branch"), invoice)

    frappe.delete_doc(doctype, invoice, force=1)
    return _("Invoice {0} Deleted").format(invoice)


@frappe.whitelist()
def reject_order_payment(invoice_name, reason=None):
    """Flag a Call Center draft order as rejected without deleting it."""
    doctype = "Sales Invoice"

    if not frappe.db.exists(doctype, invoice_name):
        frappe.throw(_("Invoice {0} does not exist").format(invoice_name))

    if frappe.db.get_value(doctype, invoice_name, "docstatus") != 0:
        frappe.throw(_("Cannot reject a submitted invoice {0}").format(invoice_name))

    frappe.db.set_value(
        doctype,
        invoice_name,
        {
            "custom_is_rejected": 1,
            "custom_rejection_reason": reason or "",
        },
        update_modified=True,
    )
    frappe.db.commit()

    # Who rejected it, when and why stays on the order
    frappe.get_doc(doctype, invoice_name).add_comment(
        "Info", _("Rejected by {0}: {1}").format(frappe.session.user, reason or "-")
    )

    # db.set_value bypasses document hooks, so emit the realtime event manually
    try:
        pos_profile = frappe.db.get_value(doctype, invoice_name, "pos_profile") or ""
        frappe.publish_realtime(
            event="pos_order_changed",
            message={
                "invoice_name": invoice_name,
                "action": "reject",
                "docstatus": 0,
                "pos_profile": pos_profile,
                "timestamp": frappe.utils.now(),
            },
            user=None,
            after_commit=True,
        )
    except Exception:
        pass

    return {"message": _("Order {0} has been rejected").format(invoice_name)}


@frappe.whitelist()
def return_order_to_need_my_action(invoice_name, payment_type=None, receipt_number=None):
    """
    Clear the 'rejected' flag on a Call Center draft so it reappears in Need My Action.

    When a draft is rejected from Need My Action, custom_is_rejected is set to 1 and the
    order drops off the list. It has no other way back, so this restores it. Only drafts
    (docstatus 0) can be returned — a submitted invoice is no longer awaiting checkout.

    The Call Center may correct the expected payment type (custom_payment_type) and the
    receipt number (custom_receipt_number) while returning the order so the cashier can
    complete checkout with the right details.
    """
    doctype = "Sales Invoice"

    if not frappe.db.exists(doctype, invoice_name):
        frappe.throw(_("Invoice {0} does not exist").format(invoice_name))

    if frappe.db.get_value(doctype, invoice_name, "docstatus") != 0:
        frappe.throw(_("Only draft orders can be returned to Need My Action ({0}).").format(invoice_name))

    updates = {
        "custom_is_rejected": 0,
        "custom_rejection_reason": "",
    }
    if payment_type is not None:
        updates["custom_payment_type"] = payment_type
    if receipt_number is not None:
        updates["custom_receipt_number"] = receipt_number

    frappe.db.set_value(doctype, invoice_name, updates, update_modified=True)
    frappe.db.commit()

    # db.set_value bypasses document hooks, so emit the realtime event manually
    try:
        pos_profile = frappe.db.get_value(doctype, invoice_name, "pos_profile") or ""
        frappe.publish_realtime(
            event="pos_order_changed",
            message={
                "invoice_name": invoice_name,
                "action": "return_to_action",
                "docstatus": 0,
                "pos_profile": pos_profile,
                "timestamp": frappe.utils.now(),
            },
            user=None,
            after_commit=True,
        )
    except Exception:
        pass

    return {"message": _("Order {0} returned to Need My Action").format(invoice_name)}


def _draft_hours(fieldname):
    """0 keeps the drafts. A field never saved: 1 hour for carts, never for waiting orders."""
    row = frappe.db.sql(
        "SELECT `value` FROM `tabSingles` WHERE `doctype` = 'All Orders Settings' AND `field` = %s", fieldname
    )
    if row and row[0][0] not in (None, ""):
        return cint(row[0][0])
    return 1 if fieldname == "delete_draft_carts_after_hours" else 0


@frappe.whitelist()
def cleanup_old_drafts(pos_profile=None, max_age_hours=None):
    """
    Delete the carts left as drafts on a POS Profile, after the hours set in All Orders Settings.

    An order waiting on Need My Action or rejected there is not a forgotten cart: it has its own
    setting, and stays for good by default. `max_age_hours` is kept for older screens and ignored.
    Draft invoices have no GL/stock/payment ledger entries, so direct SQL is safe.
    """
    if not pos_profile:
        return {"deleted": 0, "message": "No POS Profile"}

    waiting = "(LOWER(si.pos_profile) LIKE '%%call center%%' OR IFNULL(si.custom_is_rejected, 0) = 1)"
    rules, params = [], {"pos_profile": pos_profile}
    for key, condition in (
        ("delete_draft_carts_after_hours", f"NOT {waiting}"),
        ("delete_waiting_orders_after_hours", waiting),
    ):
        hours = _draft_hours(key)
        if hours > 0:
            params[key] = frappe.utils.add_to_date(frappe.utils.now_datetime(), hours=-hours)
            rules.append(f"({condition} AND si.modified < %({key})s)")
    if not rules:
        return {"deleted": 0, "message": "Drafts are kept"}
    conditions = f"si.docstatus = 0 AND si.pos_profile = %(pos_profile)s AND ({' OR '.join(rules)})"

    # Get draft names (limit 200 per run for safety)
    draft_names = frappe.db.sql(
        f"SELECT name FROM `tabSales Invoice` si WHERE {conditions} LIMIT 200",
        params,
        pluck="name",
    )

    if not draft_names:
        return {"deleted": 0, "message": "No old drafts to clean up"}

    placeholders = ", ".join(["%s"] * len(draft_names))

    # Batch delete child tables
    child_tables = [
        "Sales Invoice Item",
        "Sales Invoice Payment",
        "Sales Taxes and Charges",
        "Payment Schedule",
        "Sales Invoice Timesheet",
    ]
    for table in child_tables:
        frappe.db.sql(
            f"DELETE FROM `tab{table}` WHERE parent IN ({placeholders}) AND parenttype='Sales Invoice'",
            draft_names,
        )

    # Clean up metadata
    frappe.db.sql(
        f"DELETE FROM `tabComment` WHERE reference_doctype='Sales Invoice' AND reference_name IN ({placeholders})",
        draft_names,
    )
    frappe.db.sql(
        f"DELETE FROM `tabVersion` WHERE ref_doctype='Sales Invoice' AND docname IN ({placeholders})",
        draft_names,
    )

    # Delete parent records (re-check docstatus=0 for safety)
    frappe.db.sql(
        f"DELETE FROM `tabSales Invoice` WHERE name IN ({placeholders}) AND docstatus = 0",
        draft_names,
    )

    frappe.db.commit()

    # Bulk clear document cache (cheaper than per-doc clearing for large batches)
    if len(draft_names) > 10:
        frappe.cache.delete_keys("Sales Invoice::*")
    else:
        for name in draft_names:
            frappe.clear_document_cache("Sales Invoice", name)

    return {
        "deleted": len(draft_names),
        "message": f"Cleaned up {len(draft_names)} old draft invoices",
    }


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
                "POS Settings",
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
def get_original_collection_breakdown(invoice_name):
    """How an original invoice was ACTUALLY collected, split by mode of payment.

    A refund goes back the way the money came in, so the return dialog needs the real
    inflow — and it arrives through two different channels:

      * `Sales Invoice Payment` rows — ordinary POS sales, and
      * submitted "Receive" Payment Entries — Call Center / COD collections, which
        never write a payment row on the invoice at all.

    Reading only the payment rows (as the dialog used to) makes every COD order look
    like an unpaid credit sale: the refund is seeded at 0, the cashier hands real cash
    back, and nothing records it leaving the drawer. That is how 43 returns worth
    ~18,844 EGP became unexplained cashier shortages.

    Returns {total_collected, payments: [{mode_of_payment, amount, source}]}.
    """
    if not invoice_name:
        return {"total_collected": 0, "payments": []}

    by_mode = {}

    for row in frappe.db.sql(
        """
        SELECT mode_of_payment, SUM(amount) amount
        FROM `tabSales Invoice Payment`
        WHERE parent = %s AND amount <> 0
        GROUP BY mode_of_payment
        """,
        invoice_name,
        as_dict=True,
    ):
        by_mode[row.mode_of_payment] = {
            "mode_of_payment": row.mode_of_payment,
            "amount": flt(row.amount),
            "source": "invoice",
        }

    for row in frappe.db.sql(
        """
        SELECT pe.mode_of_payment, SUM(pref.allocated_amount) amount
        FROM `tabPayment Entry Reference` pref
        INNER JOIN `tabPayment Entry` pe ON pe.name = pref.parent
        WHERE pref.reference_doctype = 'Sales Invoice'
          AND pref.reference_name = %s
          AND pe.docstatus = 1 AND pe.payment_type = 'Receive'
        GROUP BY pe.mode_of_payment
        """,
        invoice_name,
        as_dict=True,
    ):
        entry = by_mode.setdefault(
            row.mode_of_payment,
            {"mode_of_payment": row.mode_of_payment, "amount": 0, "source": "payment_entry"},
        )
        entry["amount"] = flt(entry["amount"]) + flt(row.amount)

    payments = [p for p in by_mode.values() if flt(p["amount"]) > 0]
    return {
        "total_collected": flt(sum(flt(p["amount"]) for p in payments)),
        "payments": payments,
    }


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
                "POS Settings",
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
                "POS Settings",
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

    if not invoice_name or invoice_name in ["None", "null", "", False]:
        frappe.throw(_("Invoice {0} does not exist").format(invoice_name))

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


def _back_to_stock_items(items):
    """Codes among the lines and their direct contents marked Back to Stock on Return."""
    if not frappe.get_meta("Item").has_field("custom_back_to_stock_on_return"):
        return []
    codes = set()
    for item in items or []:
        codes.add(item.get("item_code"))
        try:
            picks = json.loads(item.get("custom_selected_components") or "[]")
        except (ValueError, TypeError):
            picks = []
        codes.update(p.get("item_code") for p in picks if isinstance(p, dict))
    codes.discard(None)
    if not codes:
        return []
    return frappe.get_all(
        "Item", filters={"name": ["in", list(codes)], "custom_back_to_stock_on_return": 1}, pluck="name"
    )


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
                "POS Settings",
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
    # This automatically copies sales_team, taxes, and other child tables.
    # get_mapped_doc enforces "create" permission on Sales Invoice for the SESSION user,
    # which POS cashiers / call-center staff don't hold — elevate to Administrator around
    # ONLY the mapping call (nothing is saved here), then restore the real user.
    from ecs_posnext.api.return_mapping import make_return_doc_for_pos
    return_doc = make_return_doc_for_pos(invoice_name)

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

    # How the original was really collected, per mode. `payments` above holds only the
    # invoice's own rows, which a COD / Call Center order never has — its money came in
    # through Payment Entries. The dialog seeds the refund from this, so a paid COD order
    # is no longer mistaken for an unpaid credit sale and refunded at zero.
    return_dict["_original_collection"] = get_original_collection_breakdown(invoice_name)

    # The delivery fee is not an item: the return dialog asks whether to refund it.
    return_dict["_delivery_fee"] = get_delivery_fee_refund_info(invoice_name)

    # Items that start on Back to Stock (Item > Back to Stock on Return), alone or in a meal.
    return_dict["_back_to_stock"] = _back_to_stock_items(return_dict.get("items"))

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


def _resolve_branch(invoice, profile):
    """Branch this sale belongs to.

    Call Center has no branch of its own and targets one explicitly per order;
    every other profile uses its own. Mirrors the resolution used when the
    invoice is actually created.
    """
    return invoice.get("branch") or profile.get("branch")


def _filter_rules_by_branch(rule_map, branch):
    """Drop pricing rules that are not allowed at `branch`.

    A rule with no branches listed applies everywhere.
    """
    if not rule_map:
        return rule_map

    branches_map = AllowedBranchFetcher.fetch(list(rule_map.keys()))
    if not branches_map:
        return rule_map

    return {
        name: details
        for name, details in rule_map.items()
        if is_offer_allowed_for_branch(branches_map.get(name), branch)
    }


def _resolve_selling_price_list(invoice, profile, customer=None):
    """Resolve the price list used to evaluate Pricing Rules.

    Mirrors the chain a Sales Invoice resolves on submit (POS Profile ->
    Customer -> Customer Group -> Selling Settings). Pricing Rules bound to a
    `for_price_list` only match when this is populated, so falling back the
    same way keeps the POS preview consistent with the submitted invoice.
    """
    price_list = (
        invoice.get("price_list")
        or invoice.get("selling_price_list")
        or profile.get("selling_price_list")
    )
    if price_list:
        return price_list

    if customer:
        # db.get_value (not get_cached_value) so an unknown customer yields None
        # instead of raising and silently disabling every offer.
        price_list, customer_group = (
            frappe.db.get_value(
                "Customer", customer, ["default_price_list", "customer_group"]
            )
            or (None, None)
        )
        if price_list:
            return price_list

        if customer_group:
            price_list = frappe.db.get_value(
                "Customer Group", customer_group, "default_price_list"
            )
            if price_list:
                return price_list

    return frappe.db.get_single_value("Selling Settings", "selling_price_list")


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
                    f"Failed to fetch customer data for {customer}: {e}",
                    "Customer Data Lookup"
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
                "price_list": _resolve_selling_price_list(invoice, profile, customer),
                "customer": customer,
                "customer_group": customer_group,
                "territory": territory,
                # Order context, so a Pricing Rule's Dynamic Condition can use it,
                # e.g. custom_order_type == "Dine In" (TASK-2026-01831).
                "custom_order_type": invoice.get("custom_order_type") or None,
                "pos_profile": invoice.get("pos_profile"),
                "branch": invoice.get("branch") or None,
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

        # Honour the per-rule branch restriction. Done here rather than in the
        # ERPNext engine call so the POS preview and the submitted invoice agree.
        rule_map = _filter_rules_by_branch(rule_map, _resolve_branch(invoice, profile))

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

    if not invoice_name or invoice_name in ["None", "null", "", False]:
        frappe.throw(_("Invoice must be submitted to process a return"))

    original = frappe.get_doc("Sales Invoice", invoice_name)
    if original.docstatus != 1:
        frappe.throw(_("Invoice must be submitted to process a return"))

    # A branch may not return a Call Center order by itself (Call Center approval needed)
    from ecs_posnext.api.return_request import call_center_order_return_blocked
    if call_center_order_return_blocked(invoice_name, pos_profile or original.pos_profile):
        frappe.throw(
            _("Order {0} was placed by the Call Center, so its return must be approved by the Call Center.").format(invoice_name),
            title=_("Call Center Approval Needed"),
        )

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
        frappe.log_error(f"Failed to cancel invoice {invoice_name}: {str(e)}")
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


def _assert_delivery_charge_present(invoice_doc, data):
    """Stop a new Delivery order that was about to be saved with no delivery fee at all.

    The POS sometimes sends a Delivery order without its delivery charge (the zone fetch had
    not finished or failed, and the cart falls back to a zero fee without telling anyone).
    The Call Center then collects payment for a total that leaves the fee out, and the branch
    finds the fee "added" later in Need My Action. A free delivery (rule, coupon waiver or a
    free-delivery profile) still carries the charge name, so only a missing name is refused.
    """
    if (invoice_doc.get("custom_order_type") or "").strip().lower() != "delivery":
        return
    if invoice_doc.get("is_return") or invoice_doc.get("posa_delivery_charges"):
        return
    if (
        data.get("parent_invoice")
        or data.get("parent_order_number")
        or data.get("custom_parent_invoice")
        or invoice_doc.get("custom_parent_invoice")
    ):
        return  # an addition never charges delivery again
    profile = invoice_doc.get("pos_profile") or data.get("pos_profile")
    if profile and cint(frappe.db.get_value("POS Profile", profile, "custom_free_delivery")):
        return
    territory = invoice_doc.get("territory") or data.get("territory")
    if territory and frappe.db.exists(
        "Delivery Charges", {"territory": territory, "disabled": 0, "default_rate": [">", 0]}
    ):
        frappe.throw(
            _("The delivery fee was not added to this order. Please re-select the delivery address "
              "and check the total before checkout."),
            title=_("Delivery Charge Missing"),
        )
    frappe.throw(
        _("Select the delivery zone for this order before checkout. A Delivery order cannot be "
          "saved without a delivery zone and its fee."),
        title=_("Delivery Zone Missing"),
    )
