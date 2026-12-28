# -*- coding: utf-8 -*-
# Copyright (c) 2024, POS Next and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
import json
from frappe import _
from frappe.utils import flt, nowdate, get_datetime, add_days, now_datetime, get_time, getdate
from datetime import datetime, date, timedelta

@frappe.whitelist()
def get_stock_items_for_wastage(sales_invoice):
    """Get stock items from Sales Invoice items and packed items for wastage selection."""
    stock_items = []
    
    # Get items from Sales Invoice Item where is_stock_item = 1
    si_items = frappe.db.sql("""
        SELECT sii.item_code, sii.item_name, sii.qty, sii.uom, sii.warehouse
        FROM `tabSales Invoice Item` sii
        JOIN `tabItem` i ON i.name = sii.item_code
        WHERE sii.parent = %s AND i.is_stock_item = 1
    """, sales_invoice, as_dict=True)
    
    for item in si_items:
        stock_items.append({
            "item_code": item.item_code,
            "item_name": item.item_name,
            "qty": abs(item.qty),
            "original_qty": abs(item.qty),
            "uom": item.uom or "Nos",
            "warehouse": item.warehouse,
            "source": "items"
        })
    
    # Get items from Packed Item in Sales Invoice where is_stock_item = 1
    packed_items = frappe.db.sql("""
        SELECT pi.item_code, i.item_name, pi.qty, pi.warehouse, i.stock_uom
        FROM `tabPacked Item` pi
        JOIN `tabItem` i ON i.name = pi.item_code
        WHERE pi.parent = %s AND i.is_stock_item = 1
    """, sales_invoice, as_dict=True)
    
    for item in packed_items:
        stock_items.append({
            "item_code": item.item_code,
            "item_name": item.item_name,
            "qty": abs(item.qty),
            "original_qty": abs(item.qty),
            "uom": item.stock_uom,  # packed qty is in the stock unit
            "warehouse": item.warehouse,
            "source": "packed_items"
        })
    
    return stock_items

@frappe.whitelist()
def verify_cancel_manager(pos_profile=None, password=None):
    """Verify a manager password for authorizing an order cancellation.

    Passwords are stored (encrypted) on the ``POS Manager`` doctype and are
    never shipped to the browser. A manager is valid for the given POS Profile
    when it has no allowed profiles configured (valid for all) or the profile is
    listed. Returns the matched manager name so it can be recorded for audit.
    """
    from ecs_posnext.api.manager_approval import verify

    return verify(password, pos_profile)


RETURN_HANDLING_METHODS = ("stock", "wastage", "loaded")


def require_return_handling(handling):
    """Refuse a return that does not say where its items go. Such a return puts all of them back
    in stock, the eaten and the thrown away too (POS Return Settings switches this off)."""
    from ecs_posnext.api.manager_approval import _setting

    handling = frappe.parse_json(handling) if isinstance(handling, str) else handling
    if not (handling or {}).get("method") and _setting("require_return_handling"):
        frappe.throw(
            _("Choose where the returned items go first: Back to Stock or Wastage. Make the return again from the return screen."),
            title=_("Stock or Wastage"),
        )


def _picked_contents(row_name):
    """The saved selection of an original invoice row: what the customer got inside the meal."""
    raw = frappe.db.get_value("Sales Invoice Item", row_name, "custom_selected_components") if row_name else None
    try:
        picks = frappe.parse_json(raw) if raw else []
    except ValueError:
        picks = []
    return picks if isinstance(picks, list) else []


def _stock_of_content(pick, qty):
    """{item_code: qty in stock units} that one content takes from stock, for `qty` of its meal.

    The same walk as the sale (_picked_packed_rows, then each recipe down to its stock items)."""
    from ecs_posnext.api.invoices import _get_bundle_for, _picked_packed_rows
    from ecs_posnext.api.stock_units import stock_factor

    out = {}
    queue = [
        (code, amount * stock_factor(code, uom), 0) for code, amount, uom in _picked_packed_rows([pick], qty)
    ]
    while queue:
        code, amount, depth = queue.pop()
        if frappe.get_cached_value("Item", code, "is_stock_item"):
            out[code] = out.get(code, 0) + amount
        bundle = _get_bundle_for(code) if depth < 10 else None
        if bundle:
            for b in frappe.get_cached_doc("Product Bundle", bundle).items:
                queue.append((b.item_code, flt(b.qty) * stock_factor(b.item_code, b.uom) * amount, depth + 1))
    return out


def _record_item_handling(return_doc, method, method_of, content_methods):
    """Write what was chosen for each returned item (stock / wastage / loaded) on its row, and
    for a meal whose contents went different ways, where each content went."""
    meta = frappe.get_meta("Sales Invoice Item")
    if not meta.has_field("custom_return_handling"):
        return
    for it in return_doc.get("items") or []:
        value = method_of(it) if method == "wastage" else method
        own = content_methods.get(it.get("sales_invoice_item")) if method == "wastage" else None
        if own and it.name and meta.has_field("custom_contents_handling"):
            it.custom_contents_handling = json.dumps([
                {"item_name": p.get("item_name") or p.get("item_code"),
                 "quantity": flt(p.get("quantity") or p.get("qty") or 1),
                 "handling": own.get(i, value)}
                for i, p in enumerate(_picked_contents(it.get("sales_invoice_item")))
                if isinstance(p, dict) and p.get("item_code") and not int(flt(p.get("removed")))
            ], ensure_ascii=False)
            frappe.db.set_value("Sales Invoice Item", it.name, "custom_contents_handling",
                                it.custom_contents_handling, update_modified=False)
        if it.name and value in ("stock", "wastage", "loaded"):
            it.custom_return_handling = value
            frappe.db.set_value("Sales Invoice Item", it.name, "custom_return_handling",
                                value, update_modified=False)


def _packaging_was_used(return_doc):
    """True when the packaging of what goes back to stock is written off: the kitchen had
    finished the order, so its boxes and paper were already used (POS Return Settings)."""
    if not frappe.get_cached_doc("POS Return Settings").get("write_off_packaging"):
        return False
    sold = return_doc.get("return_against")
    root = frappe.db.get_value("Sales Invoice", sold, "custom_parent_order") or sold
    return bool(frappe.db.exists(
        "KDS Order", {"sales_invoice": ["in", [sold, root]], "completed_time": ["is", "set"]}
    ))


def apply_return_handling(return_doc, handling):
    """Post the Stock Entry for a submitted return's chosen handling method.

    The return itself puts back exactly what the sale deducted (its packed items mirror
    the sale's). Then, by method:
      - "stock"   : the items stay in stock. Only the packaging the kitchen used is written off;
      - "wastage" : written off — a هالك (Material Issue) entry consumes them again;
      - "loaded"  : charged to an employee — a "Loaded" (Material Issue) entry, with the
                    employee, consumes them again.
    Runs inside the request that submitted the return, so the two commit together or
    not at all; it raises on failure. Idempotent per return. Returns the entry name.
    """
    handling = frappe.parse_json(handling) if isinstance(handling, str) else (handling or {})
    method = (handling.get("method") or "stock").strip().lower()
    if method not in RETURN_HANDLING_METHODS:
        frappe.throw(_("Unknown return handling method: {0}").format(method))
    if not return_doc.get("is_return") or return_doc.docstatus != 1:
        return None
    employee = handling.get("employee") or None
    if method == "loaded" and not employee:
        frappe.throw(_("Please select the employee the returned items are charged to."))

    # Wastage can be chosen per returned item ({original row or item_code: "stock" | "wastage"}):
    # e.g. the soft drink and the ketchup go back to stock while the cooked food is written off.
    # Items not listed follow the return's method. Charging to an employee stays for the
    # whole return (its Journal Entry is for the whole order).
    item_methods = {}
    if method == "wastage":
        raw = handling.get("item_methods") or {}
        if isinstance(raw, list):
            raw = {r.get("item_code"): r.get("method") for r in raw if isinstance(r, dict)}
        for code, m in (raw or {}).items():
            m = (m or "").strip().lower()
            if code and m in ("stock", "wastage"):
                item_methods[code] = m

    # Inside a meal, each content can go another way than its item:
    # {original row: {place in the saved selection: "stock" | "wastage"}}.
    content_methods = {}
    if method == "wastage":
        for row, picks in (handling.get("content_methods") or {}).items():
            chosen = {int(i): m for i, m in (picks or {}).items() if m in ("stock", "wastage")}
            if row and chosen:
                content_methods[row] = chosen

    def method_of(it):
        return item_methods.get(it.get("sales_invoice_item")) or item_methods.get(it.item_code) or method

    # Remember the choice per returned item, even when everything went back to stock.
    _record_item_handling(return_doc, method, method_of, content_methods)
    used_packaging = method != "loaded" and _packaging_was_used(return_doc)
    if method == "stock" and not used_packaging:
        return None

    # What the return put back: its stock rows (in stock units), per returned line, item and
    # warehouse. A packed row names its line by the row id of the original sale.
    lines = return_doc.get("items") or []
    row_ids = {
        r.name: r.posa_row_id
        for r in frappe.get_all(
            "Sales Invoice Item",
            filters={"name": ["in", [it.get("sales_invoice_item") for it in lines if it.get("sales_invoice_item")] or [""]]},
            fields=["name", "posa_row_id"],
        )
    }
    by_row_id = {row_ids[it.sales_invoice_item]: it for it in lines if row_ids.get(it.get("sales_invoice_item"))}
    by_code = {}
    for it in lines:
        by_code.setdefault(it.item_code, it)
    back = {}
    packaging = {}
    for p in return_doc.get("packed_items") or []:
        row_id = str(p.get("posa_row_id") or "")
        line = by_row_id.get(row_id[4:] if row_id.startswith("pkg:") else row_id) or by_code.get(p.parent_item)
        found = back.setdefault(line.name if line else None, {})
        if frappe.get_cached_value("Item", p.item_code, "is_stock_item"):
            key = (p.item_code, p.warehouse)
            if used_packaging and row_id.startswith("pkg:"):
                packaging[key] = packaging.get(key, 0) + abs(flt(p.qty))
            else:
                found[key] = found.get(key, 0) + abs(flt(p.qty))
    # A plain stock item (no bundle / recipe) has no packed rows: the item row itself is
    # what went back to stock.
    for it in lines:
        if it.name not in back and frappe.get_cached_value("Item", it.item_code, "is_stock_item"):
            back[it.name] = {(it.item_code, it.warehouse): abs(flt(it.stock_qty or it.qty))}

    # The wasted part of each line: all of it or none, turned around for the contents that go
    # the other way. Used packaging never goes back; otherwise it stays with its item.
    rows = dict(packaging)
    by_name = {it.name: it for it in lines}
    for name, found in back.items():
        it = by_name.get(name)
        wasted = (method_of(it) if it else method) != "stock"
        other = {}
        if it and content_methods.get(it.get("sales_invoice_item")):
            picks = _picked_contents(it.sales_invoice_item)
            for i, where in content_methods[it.sales_invoice_item].items():
                if i < len(picks) and (where != "stock") != wasted:
                    for code, qty in _stock_of_content(picks[i], abs(flt(it.qty))).items():
                        other[code] = other.get(code, 0) + qty
        for key, qty in found.items():
            turned = min(qty, other.get(key[0], 0))
            other[key[0]] = other.get(key[0], 0) - turned
            qty = qty - turned if wasted else turned
            if qty > 0.0000001:
                rows[key] = rows.get(key, 0) + qty
    wastage_items = [
        {"item_code": code, "warehouse": wh, "qty": qty,
         "uom": frappe.get_cached_value("Item", code, "stock_uom")}
        for (code, wh), qty in rows.items() if qty > 0
    ]
    if not wastage_items:
        return None

    default_warehouse = (return_doc.items[0].warehouse if return_doc.items else None) or \
        frappe.db.get_single_value("Stock Settings", "default_warehouse")
    stock_entry = _create_wastage_stock_entry(
        return_doc.company, default_warehouse, wastage_items,
        LOADED_STOCK_ENTRY_TYPE if method == "loaded" else WASTAGE_STOCK_ENTRY_TYPE,
        employee, return_doc.name,
        reason=handling.get("reason") or return_doc.get("remarks"),
    )
    if method == "loaded":
        # The order is sold to the employee instead of the customer
        _create_employee_charge_journal_entry(return_doc, employee)
    return stock_entry


def _create_employee_charge_journal_entry(return_doc, employee):
    """Charge a returned order to the employee it was given to.

    Dr Employee Receivable (Party Type Employee, the employee) / Cr Sales, for the order
    amount, on the branch cost center — accounts from POS Settings. The return number is
    the JE's reference (cheque_no), so it shows on the employee's statement. One per
    return: a retried request finds the existing entry.
    """
    existing = frappe.db.sql(
        """SELECT je.name FROM `tabJournal Entry` je
        JOIN `tabJournal Entry Account` jea ON jea.parent = je.name AND jea.party_type = 'Employee'
        WHERE je.cheque_no = %s AND je.company = %s AND je.docstatus = 1 LIMIT 1""",
        (return_doc.name, return_doc.company),
    )
    if existing:
        return existing[0][0]
    amount = abs(flt(return_doc.get("base_rounded_total") or return_doc.get("base_grand_total")))
    if not amount:
        return None
    receivable = _return_account(return_doc.name, "receivable")
    income = _return_account(return_doc.name, "income")
    cost_center, branch = _invoice_cost_center_and_branch(return_doc.name)
    employee_name = frappe.db.get_value("Employee", employee, "employee_name") or employee

    je = frappe.new_doc("Journal Entry")
    je.voucher_type = "Journal Entry"
    je.company = return_doc.company
    je.posting_date = nowdate()
    je.cheque_no = return_doc.name
    je.cheque_date = nowdate()
    je.user_remark = _("Charged to employee {0}: returned order {1} (original {2})").format(
        employee_name, return_doc.name, return_doc.get("return_against") or ""
    )
    if branch and je.meta.has_field("branch"):
        je.branch = branch
    je.append("accounts", {
        "account": receivable,
        "party_type": "Employee",
        "party": employee,
        "debit_in_account_currency": amount,
        "cost_center": cost_center,
    })
    je.append("accounts", {
        "account": income,
        "credit_in_account_currency": amount,
        "cost_center": cost_center,
    })
    # Linked both ways: the JE and each of its rows name the return, and the return names
    # its JE. The rows use their own "Return Invoice" column, not Reference Type/Name:
    # ERPNext only accepts an invoice reference on a row that posts to that invoice's
    # customer account (Debit To, party = its customer) and then allocates the row against
    # the invoice — which would change the return's balance.
    if je.meta.has_field("custom_return_invoice"):
        je.custom_return_invoice = return_doc.name
    if frappe.get_meta("Journal Entry Account").has_field("custom_return_invoice"):
        for row in je.accounts:
            row.custom_return_invoice = return_doc.name
    je.flags.ignore_permissions = True
    je.insert()
    je.submit()
    if frappe.get_meta("Sales Invoice").has_field("custom_employee_charge_journal_entry"):
        frappe.db.set_value("Sales Invoice", return_doc.name, "custom_employee_charge_journal_entry", je.name,
                            update_modified=False)
    return je.name


@frappe.whitelist()
def cancel_sales_invoice_with_wastage(sales_invoice, is_wastage=False, items_to_return="[]", wastage_items="[]", stock_entry_type="Consumptions", employee=None, cancelled_by_manager=None):
    """Cancel Sales Invoice with wastage handling - create stock entry for wastage items."""
    from ecs_posnext.api.manager_approval import approved_manager
    cancelled_by_manager = approved_manager(cancelled_by_manager, required=True, order=sales_invoice)

    
    is_wastage = is_wastage if isinstance(is_wastage, bool) else is_wastage == "true" or is_wastage == True
    items_to_return = json.loads(items_to_return) if isinstance(items_to_return, str) else items_to_return
    wastage_items = json.loads(wastage_items) if isinstance(wastage_items, str) else wastage_items

    # Get Sales Invoice details
    si_doc = frappe.get_doc("Sales Invoice", sales_invoice)

    # Business-day guard — fail BEFORE creating any wastage stock entry (the cancel
    # below is wrapped in a try/except that would otherwise swallow this block).
    from ecs_posnext.api.business_day import assert_pos_invoice_cancellable
    assert_pos_invoice_cancellable(si_doc)

    company = si_doc.company
    
    # Get default warehouse
    default_warehouse = None
    if si_doc.items:
        default_warehouse = si_doc.items[0].warehouse
    if not default_warehouse:
        default_warehouse = frappe.db.get_single_value("Stock Settings", "default_warehouse")
    
    wastage_stock_entry_name = None

    has_wastage_items = bool(is_wastage and wastage_items and len(wastage_items) > 0)

    # Employee is only required for a "Loaded" wastage stock entry — i.e. when a
    # wastage stock entry is actually going to be created. A plain cancellation
    # (No wastage) must never demand an employee.
    if has_wastage_items and stock_entry_type == "Loaded" and not employee:
        frappe.throw(_("Please select an employee"))

    # Create Stock Entry for wastage items
    if has_wastage_items:
        try:
            # Shared helper: هالك type, the branch's cost center, linked to this invoice.
            wastage_stock_entry_name = _create_wastage_stock_entry(
                company, default_warehouse, wastage_items, stock_entry_type, employee, sales_invoice
            )

        except Exception:
            # Never cancel the order without its wastage entry: stop here so the cashier
            # sees why, instead of logging it and carrying on with stock left wrong.
            frappe.log_error(title="Wastage Stock Entry Error", message=frappe.get_traceback())
            raise
    
    # Identify linked Sales Orders
    sales_orders = set()
    for item in si_doc.items:
        if item.sales_order:
            sales_orders.add(item.sales_order)

    # Cancel the Sales Invoice
    try:
        if si_doc.docstatus == 1:
            si_doc.ignore_permissions = True
            si_doc.flags.ignore_validate_update_after_submit = True
            si_doc.flags.ignore_links = True
            si_doc.cancel()
    except Exception as e:
        frappe.log_error(title="Cancel Invoice Error", message=f"Error cancelling Sales Invoice {sales_invoice}: {str(e)}")
        return {"status": "error", "message": str(e)}

    # Record which manager authorized the cancellation (audit trail)
    if cancelled_by_manager:
        try:
            frappe.db.set_value(
                "Sales Invoice", sales_invoice,
                "custom_cancelled_by_manager", cancelled_by_manager,
                update_modified=False,
            )
        except Exception:
            frappe.log_error(title="Record Cancel Manager Error", message=frappe.get_traceback())

    # Cancel linked Sales Orders
    for so_name in sales_orders:
        try:
            so_doc = frappe.get_doc("Sales Order", so_name)
            if so_doc.docstatus == 1:
                # Check if all invoices for this SO are cancelled
                invoices = frappe.get_all("Sales Invoice Item", filters={"sales_order": so_name}, fields=["parent"])
                all_cancelled = True
                for inv in invoices:
                    if frappe.db.get_value("Sales Invoice", inv.parent, "docstatus") == 1:
                        all_cancelled = False
                        break
                
                if all_cancelled:
                    so_doc.ignore_permissions = True
                    so_doc.flags.ignore_validate_update_after_submit = True
                    so_doc.flags.ignore_links = True
                    so_doc.cancel()
        except Exception as e:
            frappe.log_error(title="Cancel Sales Order Error", message=str(e))

    frappe.db.commit()

    return {
        "status": "success",
        "message": _("Invoice {0} cancelled successfully.").format(sales_invoice),
        "wastage_stock_entry": wastage_stock_entry_name,
        "is_wastage": is_wastage
    }


# Stock Entry Type wasted food is booked under. The POS still sends "Consumptions" (the
# old label) from some screens, so that is mapped here; "Loaded" (charged to an
# employee) keeps its own type.
WASTAGE_STOCK_ENTRY_TYPE = "هالك"


# Returned items charged to an employee instead of written off as wastage.
LOADED_STOCK_ENTRY_TYPE = "Loaded"

# Stock Entry.custom_waste_reason option for wastage coming from a customer return.
RETURN_WASTE_REASON = "مرتجع عميل"


def _ensure_issue_type(name):
    """Create a Material Issue Stock Entry Type if the site lacks it."""
    if not frappe.db.exists("Stock Entry Type", name):
        frappe.get_doc({
            "doctype": "Stock Entry Type",
            "name": name,
            "purpose": "Material Issue",
        }).insert(ignore_permissions=True)
    return name


def ensure_wastage_stock_entry_type():
    """Create the wastage Stock Entry Type (a Material Issue) if the site lacks it."""
    return _ensure_issue_type(WASTAGE_STOCK_ENTRY_TYPE)


def _existing_wastage_entry(reference):
    """The submitted wastage / charged entry already posted for this invoice, if any —
    one per return, so a retried request or a second dialog never issues it twice."""
    if not reference or not frappe.db.has_column("Stock Entry", "custom_wastage_invoice"):
        return None
    return frappe.db.get_value(
        "Stock Entry", {"custom_wastage_invoice": reference, "docstatus": 1}, "name"
    )


def _returned_items_only(return_doc, wastage_items):
    """The wasted rows, limited to what this return put back: no other item, no larger quantity,
    and out of the warehouse it went into. A row's unit is the one the return screen listed."""
    left = {}
    for row in get_stock_items_for_wastage(return_doc.name):
        left.setdefault((row["item_code"], row["uom"]), []).append([flt(row["qty"]), row["warehouse"]])
    rows = []
    for item in wastage_items:
        qty = flt(item.get("qty"))
        if qty <= 0:
            continue
        for part in left.get((item.get("item_code"), item.get("uom")), []):
            take = min(qty, part[0])
            if take <= 0:
                continue
            rows.append({**item, "qty": take, "warehouse": part[1]})
            part[0] = flt(part[0] - take, 6)
            qty = flt(qty - take, 6)
        if qty > 0.001:
            frappe.throw(
                _("{0}: the wasted quantity is more than what return {1} put back.").format(
                    item.get("item_name") or item.get("item_code"), return_doc.name
                )
            )
    return rows


def _invoice_cost_center_and_branch(invoice):
    """The branch an invoice belongs to and that branch's cost center.

    Without this the stock entry fell back to the company default (Main - M), so the
    branch's wastage was booked against head office.
    """
    if not invoice:
        return None, None
    inv = frappe.db.get_value(
        "Sales Invoice", invoice, ["company", "branch", "cost_center", "pos_profile"], as_dict=True
    )
    if not inv:
        return None, None
    profile = (
        frappe.db.get_value("POS Profile", inv.pos_profile, ["cost_center", "branch"], as_dict=True)
        if inv.pos_profile else None
    ) or frappe._dict()
    branch = inv.branch or profile.branch
    cost_center = None
    if branch:
        # Branch first: a Call Center order carries the Call Center profile's cost
        # center (Smouha) even when the El Agamy kitchen made — and wasted — the food.
        cost_center = (
            frappe.db.get_value(
                "POS Profile", {"branch": branch, "company": inv.company, "disabled": 0}, "cost_center"
            )
            or frappe.db.get_value("Cost Center", {"branch": branch, "company": inv.company}, "name")
            or frappe.db.get_value("Cost Center", {"cost_center_name": branch, "company": inv.company}, "name")
        )
    return cost_center or inv.cost_center or profile.cost_center, branch


RETURN_ACCOUNT_FIELDS = {
    "wastage": ("return_wastage_expense_account", "Wastage Expense Account"),
    "cogs": ("return_employee_cogs_account", "Employee Charge Cost Account"),
    "receivable": ("return_employee_receivable_account", "Employee Receivable Account"),
    "income": ("return_employee_income_account", "Employee Charge Income Account"),
}


def _return_account(invoice, key):
    """An account from POS Settings → Return Handling Accounts, for this invoice.

    Looked up on the branch's own POS profile first (a Call Center order is wasted in the
    branch kitchen), then the invoice's profile, then any POS Settings that sets it.
    Raises naming the missing setting, so nothing is booked to a default account.
    """
    fieldname, label = RETURN_ACCOUNT_FIELDS[key]
    inv = frappe.db.get_value("Sales Invoice", invoice, ["branch", "pos_profile", "company"], as_dict=True) or frappe._dict()
    profiles = []
    if inv.branch:
        profiles += frappe.get_all(
            "POS Profile", filters={"branch": inv.branch, "company": inv.company, "disabled": 0}, pluck="name"
        )
    if inv.pos_profile:
        profiles.append(inv.pos_profile)
    if frappe.get_meta("POS Settings").has_field(fieldname):
        for profile in profiles:
            if frappe.db.exists("POS Settings", profile):
                account = frappe.db.get_value("POS Settings", profile, fieldname)
                if account:
                    return account
        account = frappe.db.get_value("POS Settings", {fieldname: ["is", "set"]}, fieldname)
        if account:
            return account
    frappe.throw(
        _("Set the {0} in POS Settings → Return Handling Accounts before processing this return.").format(
            frappe.bold(_(label))
        ),
        title=_("Return Account Missing"),
    )


def _valid_uom(item_code, uom):
    """The unit to issue in: the one given when the item knows it, else its stock unit.
    Older screens sent "Nos" for every packed (recipe) row, whose qty is in stock units."""
    stock_uom = frappe.get_cached_value("Item", item_code, "stock_uom")
    if uom and (uom == stock_uom or frappe.db.exists("UOM Conversion Detail", {"parent": item_code, "uom": uom})):
        return uom
    return stock_uom


def _create_wastage_stock_entry(company, default_warehouse, wastage_items, stock_entry_type, employee, reference, reason=None):
    """Create + submit a stock entry that consumes wasted items out of stock.

    `reference` is the (return) invoice the wastage came from: the entry is linked to
    it and booked on its branch's cost center. Returns the stock entry name, or None
    if nothing was created.
    """
    rows = [w for w in (wastage_items or []) if flt(w.get("qty", 0)) > 0]
    if not rows:
        return None
    if stock_entry_type == LOADED_STOCK_ENTRY_TYPE and not employee:
        frappe.throw(_("Please select an employee"))
    existing = _existing_wastage_entry(reference)
    if existing:
        return existing
    other_branch_manager = None
    if stock_entry_type == LOADED_STOCK_ENTRY_TYPE:
        from ecs_posnext.api.charge_employee import check
        other_branch_manager = check(employee, reference)
    if stock_entry_type == LOADED_STOCK_ENTRY_TYPE:
        # "Loaded" (charged to an employee) was offered by the POS but never existed as a
        # Stock Entry Type, so every such entry failed on its link check.
        stock_entry_type = _ensure_issue_type(LOADED_STOCK_ENTRY_TYPE)
    else:
        stock_entry_type = ensure_wastage_stock_entry_type()

    reason = (reason or "").strip()
    cost_center, branch = _invoice_cost_center_and_branch(reference)
    # At cost: wastage → Wastage expense, charged to an employee → Cost of Goods Sold
    # (the order is sold to the employee), both from POS Settings. Without it ERPNext
    # booked both to the company's Stock Adjustment account.
    expense_account = _return_account(reference, "cogs" if stock_entry_type == LOADED_STOCK_ENTRY_TYPE else "wastage") \
        if reference else None

    se = frappe.new_doc("Stock Entry")
    se.stock_entry_type = stock_entry_type  # هالك / Loaded
    se.posting_date = nowdate()
    se.set_posting_time = 1
    se.company = company
    if branch and se.meta.has_field("branch"):
        se.branch = branch
    if se.meta.has_field("custom_wastage_invoice"):
        se.custom_wastage_invoice = reference
    if reason and se.meta.has_field("custom_wastage_reason"):
        se.custom_wastage_reason = reason
    if (
        reference and se.meta.has_field("custom_waste_reason")
        and frappe.db.get_value("Sales Invoice", reference, "is_return")
        and RETURN_WASTE_REASON in (se.meta.get_field("custom_waste_reason").options or "")
    ):
        se.custom_waste_reason = RETURN_WASTE_REASON
    se.remarks = " — ".join(filter(None, [_("Wastage from {0}").format(reference) if reference else None, reason]))
    if employee and se.meta.has_field("custom_employee"):
        se.custom_employee = employee
    for item in rows:
        se.append("items", {
            "item_code": item.get("item_code"),
            "qty": item.get("qty"),
            "uom": _valid_uom(item.get("item_code"), item.get("uom")),
            "s_warehouse": item.get("warehouse") or default_warehouse,
            "cost_center": cost_center,
            "expense_account": expense_account,
        })
    if not se.items:
        return None
    se.flags.ignore_permissions = True
    se.insert()
    se.submit()
    if other_branch_manager and reference:
        frappe.get_doc("Sales Invoice", reference).add_comment(
            "Info",
            _("Charged to {0}, an employee of another branch. Approved by {1}.").format(
                frappe.db.get_value("Employee", employee, "employee_name") or employee, other_branch_manager
            ),
        )
    return se.name


@frappe.whitelist()
def return_sales_invoice_with_wastage(
    sales_invoice,
    is_wastage=None,
    items_to_return="[]",
    wastage_items="[]",
    stock_entry_type="Consumptions",
    employee=None,
    cancelled_by_manager=None,
    pos_opening_shift=None,
    return_reason=None,
    wastage_reason=None,
):
    """Forward-only reversal: create a Return / Credit Note (NOT a cancel) on the
    CURRENT open shift, with the same wastage + manager-approval capabilities the
    cancel flow had. The original invoice stays on the books; the refund is owned by
    today's cashier (its cash counts as a Cash Refund on the current cashier shift).
    """
    from ecs_posnext.api.manager_approval import approved_manager
    cancelled_by_manager = approved_manager(cancelled_by_manager, required=True, order=sales_invoice)

    from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return
    from ecs_posnext.api.business_day import apply_business_day_to_invoice, log_pos_event

    if is_wastage in (None, ""):
        require_return_handling(None)
    is_wastage = is_wastage in (True, "true", "1", 1)
    items_to_return = json.loads(items_to_return) if isinstance(items_to_return, str) else items_to_return
    wastage_items = json.loads(wastage_items) if isinstance(wastage_items, str) else wastage_items

    original = frappe.get_doc("Sales Invoice", sales_invoice)
    if original.docstatus != 1:
        frappe.throw(_("Only a submitted invoice can be returned."))
    if original.is_return:
        frappe.throw(_("Cannot create a return against a return invoice."))

    # Build the credit note from the original (negative qtys, taxes, payments copied).
    # make_sales_return -> get_mapped_doc enforces "create" permission on Sales Invoice
    # for the SESSION user, and it honours only its own ignore_permissions argument
    # (not frappe.flags), which make_sales_return does not expose. POS cashiers /
    # supervisors don't hold that desk permission — the POS creates invoices with
    # ignore_permissions. This is a manager-authorised server-side action, so build the
    # mapped doc elevated and restore the real user immediately, before insert, so the
    # document owner and audit trail stay accurate.
    from ecs_posnext.api.return_mapping import make_return_doc_for_pos
    ret = make_return_doc_for_pos(sales_invoice)

    # Partial return: keep only the requested rows/quantities.
    if items_to_return:
        want = {}
        for it in items_to_return:
            key = it.get("sales_invoice_item") or it.get("name") or it.get("item_code")
            want[key] = flt(it.get("return_qty") or it.get("qty") or 0)
        kept = []
        for row in ret.items:
            q = want.get(row.get("sales_invoice_item")) or want.get(row.item_code)
            if q and q > 0:
                row.qty = -abs(q)
                kept.append(row)
        if kept:
            ret.set("items", kept)

    # Stamp the current open shift so the refund follows today's cashier.
    if pos_opening_shift:
        ret.posa_pos_opening_shift = pos_opening_shift
    ret.update_stock = original.update_stock
    if return_reason:
        ret.remarks = return_reason
    # Audit: who approved this return and when. Set before submit so the additions that
    # follow a whole-order return (order_chain.return_additions_with_order) inherit it.
    ret.custom_cancelled_by_manager = cancelled_by_manager or None
    ret.custom_cancel_time = now_datetime()

    ret.flags.ignore_permissions = True
    ret.run_method("set_missing_values")
    ret.run_method("calculate_taxes_and_totals")

    # Refund proportionally across the original payment modes (faithful to how the
    # customer paid). make_sales_return copies full-invoice payments, so rescale for
    # partial returns to match the actual return total.
    total = flt(ret.grand_total)
    pay_sum = sum(flt(p.amount) for p in (ret.get("payments") or []))
    if ret.get("payments") and pay_sum:
        scale = total / pay_sum
        for p in ret.payments:
            p.amount = flt(p.amount * scale)
    if ret.is_pos:
        ret.paid_amount = total

    # Business-day stamp (stamping normally lives in the submit_invoice API path).
    apply_business_day_to_invoice(ret)

    ret.insert(ignore_permissions=True)
    ret.submit()

    # Wastage: remove wasted items from stock (net: refunded, not restocked).
    wastage_se = None
    if not is_wastage:
        apply_return_handling(ret, {"method": "stock"})  # the choice is kept on the items
    else:
        default_warehouse = (original.items[0].warehouse if original.items else None) or \
            frappe.db.get_single_value("Stock Settings", "default_warehouse")
        # Link the wastage to the RETURN it came from, not the original sale.
        wastage_se = _create_wastage_stock_entry(
            original.company, default_warehouse, wastage_items, stock_entry_type, employee, ret.name,
            reason=wastage_reason or return_reason,
        )

    log_pos_event(
        action="Return",
        reference_doctype="Sales Invoice",
        reference_name=ret.name,
        pos_profile=ret.pos_profile,
        pos_business_day=ret.get("custom_pos_business_day"),
        old_value=sales_invoice,
        new_value=flt(ret.grand_total),
        reason=return_reason,
    )
    # NOTE: deliberately no frappe.db.commit() here — the request lifecycle commits.
    # An explicit commit would break atomicity when returning several invoices for one
    # order (a later failure could leave earlier returns committed).

    return {
        "status": "success",
        "message": _("Return {0} created for invoice {1}.").format(ret.name, sales_invoice),
        "return_invoice": ret.name,
        "refunded_amount": abs(total),
        "wastage_stock_entry": wastage_se,
    }


@frappe.whitelist()
def return_sales_order_and_invoices(
    sales_order, cancelled_by_manager=None, pos_opening_shift=None, return_reason=None, back_to_stock=None
):
    """Forward-only reversal for a whole order: create a Return / Credit Note for every
    submitted invoice linked to the Sales Order (or for the invoice itself), on the
    CURRENT open shift. Originals stay on the books.
    """
    if frappe.db.exists("Sales Invoice", sales_order):
        invoice_names = [sales_order]
    else:
        invoice_names = [
            r.parent for r in frappe.get_all(
                "Sales Invoice Item", filters={"sales_order": sales_order}, fields=["parent"]
            )
        ]

    returns, seen = [], set()
    for inv in invoice_names:
        if inv in seen:
            continue
        seen.add(inv)
        info = frappe.db.get_value("Sales Invoice", inv, ["docstatus", "is_return"], as_dict=True)
        if not info or info.docstatus != 1 or info.is_return:
            continue
        res = return_sales_invoice_with_wastage(
            inv,
            is_wastage=False if back_to_stock in (True, "true", "1", 1) else None,
            pos_opening_shift=pos_opening_shift,
            cancelled_by_manager=cancelled_by_manager,
            return_reason=return_reason,
        )
        returns.append(res["return_invoice"])

    if not returns:
        frappe.throw(_("No submitted invoice found to return for {0}.").format(sales_order))

    return {"status": "success", "returns": returns, "count": len(returns)}


def _is_now_in_shift(now, start_str, end_str):
    """Check if current time falls within a shift window.
    Handles both same-day and overnight shifts.
    Returns (matched, time_condition_sql, date_params).
    """
    today = now.date()
    yesterday = today - timedelta(days=1)
    tomorrow = today + timedelta(days=1)

    shift_start = datetime.strptime(start_str, "%H:%M:%S").time()
    shift_end = datetime.strptime(end_str, "%H:%M:%S").time()

    if shift_start <= shift_end:
        # Same-day shift (e.g. 08:00 to 17:00)
        if shift_start <= now.time() <= shift_end:
            cond = "AND t.transaction_date = %s AND TIME(t.creation) BETWEEN %s AND %s"
            params = [today, start_str, end_str]
            return True, cond, params
    else:
        # Overnight shift (e.g. 22:00 to 06:00)
        if now.time() >= shift_start:
            cond = "AND ((t.transaction_date = %s AND TIME(t.creation) >= %s) OR (t.transaction_date = %s AND TIME(t.creation) <= %s))"
            params = [today, start_str, tomorrow, end_str]
            return True, cond, params
        elif now.time() <= shift_end:
            cond = "AND ((t.transaction_date = %s AND TIME(t.creation) >= %s) OR (t.transaction_date = %s AND TIME(t.creation) <= %s))"
            params = [yesterday, start_str, today, end_str]
            return True, cond, params

    return False, "", []


def _parse_time_parts(val):
    if not val:
        return None
    try:
        h, m, s = val.hour, val.minute, val.second
        return h, m
    except Exception:
        pass
    if isinstance(val, str):
        parts = val.strip().split(":")
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            return int(parts[0]), int(parts[1])
    return None


def _get_shift_times(pos_profiles=None, explicit_profile=None):
    if explicit_profile:
        candidates = [explicit_profile]
    else:
        candidates = list(pos_profiles or [])
    if not candidates:
        candidates = frappe.get_all("POS Profile", filters={"disabled": 0}, pluck="name") or []
    if not candidates:
        candidates = frappe.get_all("POS Profile", pluck="name") or []
    fields = ["posa_shift_1_start", "posa_shift_1_end", "posa_shift_2_start", "posa_shift_2_end"]
    for profile in candidates:
        data = frappe.db.get_value("POS Profile", profile, fields, as_dict=True) or {}
        parsed = {
            "s1_start": _parse_time_parts(data.get("posa_shift_1_start")),
            "s1_end": _parse_time_parts(data.get("posa_shift_1_end")),
            "s2_start": _parse_time_parts(data.get("posa_shift_2_start")),
            "s2_end": _parse_time_parts(data.get("posa_shift_2_end")),
        }
        if any(parsed.values()):
            return parsed
    return {}


@frappe.whitelist()
def get_sales_order2(status=None, target_date=None):
    if status:
        status_list = [s.strip() for s in status.split(",")]
    else:
        status_list = ["Pending", "Preparing", "Dining", "Packing", "Delivery", "Completed"]

    # Separate status into SO and SI
    so_statuses = [s for s in status_list if s != "Completed"]
    include_completed = "Completed" in status_list

    # Get the user's currently open POS shift
    shift = frappe.db.sql("""
        SELECT pos_profile
        FROM `tabPOS Opening Shift`
        WHERE status = 'Open' AND user = %s AND docstatus != 2
        ORDER BY creation DESC
        LIMIT 1
    """, (frappe.session.user,), as_dict=True)

    branch_filter_sql_so = ""
    branch_filter_sql_si = ""
    branch_filter_param = None
    time_condition_so = ""
    time_condition_si = ""
    date_params = []

    if shift:
        pos_profile_name = shift[0].pos_profile
        profile_data = frappe.db.get_value(
            "POS Profile",
            pos_profile_name,
            ["custom_shift_start_time", "custom_shift_end_time"],
            as_dict=True,
        )

        start_time = profile_data.get("custom_shift_start_time") if profile_data else None
        end_time = profile_data.get("custom_shift_end_time") if profile_data else None

        now = now_datetime()

        start_t = get_time(start_time) if start_time else None
        end_t = get_time(end_time) if end_time else None

        # A zero-width window (start == end) is invalid configuration and would
        # filter out every order; treat it as "no window" (whole day) instead.
        from ecs_posnext.api.business_day import business_day_range
        bd_range = business_day_range(pos_profile_name, getdate(target_date) if target_date else None)
        if bd_range or (start_t and end_t and start_t != end_t):
            if bd_range:
                range_start, range_end = bd_range
            elif target_date:
                # Explicit shift date selected — return that shift's full window
                # deterministically. For an overnight shift (e.g. 12:00 PM → 06:00 AM)
                # this spans midnight, so invoices after 12 midnight are shown under
                # the SAME selected day instead of leaking to the next calendar date.
                anchor = getdate(target_date)
                range_start = datetime.combine(anchor, start_t)
                if start_t <= end_t:
                    range_end = datetime.combine(anchor, end_t)
                else:
                    range_end = datetime.combine(anchor + timedelta(days=1), end_t)
            else:
                today = now.date()
                yesterday = today - timedelta(days=1)
                tomorrow = today + timedelta(days=1)
                current_time = now.time()

                if start_t <= end_t:
                    # Same-day range (e.g. 06:00 - 23:00)
                    if current_time >= start_t:
                        range_start = datetime.combine(today, start_t)
                        range_end = datetime.combine(today, end_t)
                    else:
                        range_start = datetime.combine(yesterday, start_t)
                        range_end = datetime.combine(yesterday, end_t)
                else:
                    # Overnight range (e.g. 13:00 - 05:00)
                    if current_time >= start_t:
                        range_start = datetime.combine(today, start_t)
                        range_end = datetime.combine(tomorrow, end_t)
                    else:
                        range_start = datetime.combine(yesterday, start_t)
                        range_end = datetime.combine(today, end_t)

            time_condition_so = "AND t.creation BETWEEN %s AND %s"
            time_condition_si = "AND TIMESTAMP(t.posting_date, t.posting_time) BETWEEN %s AND %s"
            date_params = [range_start, range_end]
        else:
            day = getdate(target_date) if target_date else now.date()
            time_condition_so = "AND t.transaction_date = %s"
            time_condition_si = "AND t.posting_date = %s"
            date_params = [day]

        if pos_profile_name.lower() != "call center":
            branch_filter_sql_so = " AND t.branch = %s "
            branch_filter_sql_si = " AND t.branch = %s "
            branch_filter_param = pos_profile_name
    else:
        day = getdate(target_date) if target_date else now_datetime().date()
        time_condition_so = "AND t.transaction_date = %s"
        time_condition_si = "AND t.posting_date = %s"
        date_params = [day]

    # Check which table to use for kitchen status
    # User says "in new version no Sales Order", so we prioritize Sales Invoice
    use_si_exclusively = not frappe.db.exists("DocType", "Sales Order") or True # Force True as per user request
    
    kitchen_status_col = "custom_order_in_kitchen_"
    has_kitchen_col_si = frappe.db.has_column("Sales Invoice", kitchen_status_col)
    
    if frappe.db.has_column("Sales Invoice", "custom_table_no"):
        # Prefer the human table number; fall back to the link id for older invoices.
        table_no_col_si = "COALESCE(NULLIF(t.custom_table_no, ''), t.custom_table_number)"
    elif frappe.db.has_column("Sales Invoice", "custom_table_number"):
        table_no_col_si = "t.custom_table_number"
    else:
        table_no_col_si = "NULL"
    order_type_col_si = "custom_order_type" if frappe.db.has_column("Sales Invoice", "custom_order_type") else "NULL"

    queries = []
    # frappe.throw(f"{branch_filter_sql_si}")
    # Query for Sales Invoices (All requested statuses)
    if include_completed or so_statuses:
        status_cond = ""
        if has_kitchen_col_si:
            # If status_list includes 'Completed', we might need to handle it specially 
            # if 'Completed' is not a value in custom_order_in_kitchen_ but implied by docstatus
            placeholders = ', '.join(['%s'] * len(status_list))
            status_cond = f"AND (t.{kitchen_status_col} IN ({placeholders}) OR (t.docstatus = 1 AND 'Completed' IN ({placeholders})))"
        else:
            # Fallback: if no kitchen col, use docstatus
            if "Completed" in status_list:
                status_cond = "AND (t.docstatus = 1)"
            else:
                status_cond = "AND (t.docstatus = 0)"

        queries.append(f"""
            SELECT
                IF(t.docstatus=1, 'Completed', COALESCE(t.{kitchen_status_col if has_kitchen_col_si else "status"}, 'Pending')) AS status_name,
                t.docstatus,
                t.customer_name,
                t.branch,
                t.custom_number_order,
                t.name,
                t1.item_code,
                t1.qty,
                t.{order_type_col_si} AS order_type,
                {table_no_col_si} AS table_no,
                t.posting_date AS transaction_date,
                t.custom_unique_talbat_number,
                t.driver,
                t.grand_total,
                COALESCE(cust.mobile_no, '') AS contact_mobile,
                COALESCE(cust.custom_other_mobile_no, '') AS other_mobile_no,
                D.full_name AS driver_name,
                t.creation,
                ko.status AS kds_status
            FROM
                `tabSales Invoice` t
                JOIN `tabSales Invoice Item` t1 ON t.name = t1.parent
                LEFT JOIN `tabDriver` D ON D.name = t.driver
                LEFT JOIN `tabCustomer` cust ON cust.name = t.customer
                LEFT JOIN `tabKDS Order` ko ON ko.sales_invoice = t.name
            WHERE
                t.docstatus != 2
                {status_cond}
                {time_condition_si}
                {branch_filter_sql_si}
        """)
    # frappe.throw(f"{queries}")
    if not queries:
        return []

    full_query = " UNION ALL ".join(queries) + " ORDER BY creation DESC, name DESC"
    
    # Collect all parameters
    all_params = []
    if has_kitchen_col_si:
        all_params.extend(status_list)
        all_params.extend(status_list)
    all_params.extend(date_params)
    if branch_filter_param:
        all_params.append(branch_filter_param)

    rows = frappe.db.sql(full_query, tuple(all_params), as_dict=True)
    # frappe.throw(f"{all_params}")
    # Group flat rows into orders with nested items
    orders = {}
    for row in rows:
        order_name = row["name"]
        if order_name not in orders:
            orders[order_name] = {
                "name": order_name,
                "custom_number_order": row["custom_number_order"],
                "customer_name": row["customer_name"],
                "contact_mobile": row.get("contact_mobile") or "",
                "other_mobile_no": row.get("other_mobile_no") or "",
                "branch": row["branch"],
                "status_name": row["status_name"],
                "docstatus": row["docstatus"],
                "custom_unique_talbat_number": row["custom_unique_talbat_number"],
                "items": [],
                "transaction_date": row["transaction_date"],
                "custom_so_type": row["order_type"],
                "custom_table_no": row["table_no"],
                "driver": row["driver"],
                "grand_total": row["grand_total"],
                "driver_name": row["driver_name"],
                "kds_status": row.get("kds_status"),
                "order_time": str(row["creation"]) if row.get("creation") else None,
            }
        orders[order_name]["items"].append({
            "item_code": row["item_code"],
            "qty": row["qty"]
        })

    return list(orders.values())


@frappe.whitelist()
def update_sales_order(name, status, driver=None, time=None):
    doctype = "Sales Order" if frappe.db.exists("Sales Order", name) else "Sales Invoice"
    doc = frappe.get_doc(doctype, name)
    
    if status == 'Delivery':
        doc.driver = driver
        if doctype == "Sales Order":
            sales_invoice = frappe.db.sql("""SELECT parent from `tabSales Invoice Item` where sales_order = %s """, (name,), as_dict=True)
            if sales_invoice:
                frappe.db.set_value('Sales Invoice', sales_invoice[0].parent, {'driver': driver})

    if hasattr(doc, 'custom_order_in_kitchen_'):
        doc.custom_order_in_kitchen_ = status
    doc.custom_time = time
    doc.save('Update')
    
    frappe.publish_realtime(
        event="sales_order_updated",
        message={"so": name, "status": status},
        after_commit=True
    )
    return


@frappe.whitelist()
def update_sales_order_driver(name, status, driver=None, time=None):
    doctype = "Sales Order" if frappe.db.exists("Sales Order", name) else "Sales Invoice"
    doc = frappe.get_doc(doctype, name)
    
    if status == 'Delivery':
        doc.driver = driver
        if doctype == "Sales Order":
            sales_invoice = frappe.db.sql("""SELECT parent from `tabSales Invoice Item` where sales_order = %s """, (name,), as_dict=True)
            if sales_invoice:
                frappe.db.set_value('Sales Invoice', sales_invoice[0].parent, {'driver': driver})

    if hasattr(doc, 'custom_order_in_kitchen_'):
        doc.custom_order_in_kitchen_ = "Completed"
    doc.custom_time = time
    doc.save('Update')
    
    frappe.publish_realtime(
        event="sales_order_updated",
        message={"so": name, "status": status},
        after_commit=True
    )
    return


@frappe.whitelist()
def get_items_sales_order(name):
    # Try Sales Order first
    if frappe.db.exists("Sales Order", name):
        spi = frappe.db.sql(f"""SELECT * FROM `tabSelected Packed Items` where parent = %s """, (name,), as_dict=1)
        items = frappe.db.sql(f"""SELECT * FROM `tabSales Order Item` where parent = %s """, (name,), as_dict=1)
        return [spi, items]
    # Try Sales Invoice
    elif frappe.db.exists("Sales Invoice", name):
        # Sales Invoice usually doesn't have Selected Packed Items in the same way, but let's check
        spi = frappe.db.sql(f"""SELECT * FROM `tabSelected Packed Items` where parent = %s """, (name,), as_dict=1)
        items = frappe.db.sql(f"""SELECT * FROM `tabSales Invoice Item` where parent = %s """, (name,), as_dict=1)
        return [spi, items]
    return [[], []]


@frappe.whitelist()
def get_sales_invoice_from_order(sales_order):
    # If it's already an invoice, return itself
    if frappe.db.exists("Sales Invoice", sales_order):
        return [{"parent": sales_order}]
        
    invoice = frappe.db.sql("""
        SELECT DISTINCT parent, outstanding_amount
        FROM `tabSales Invoice Item`
        Join `tabSales Invoice` ON `tabSales Invoice`.name = `tabSales Invoice Item`.parent
        WHERE sales_order = %s
        LIMIT 1
    """, sales_order, as_dict=True)
    return invoice


@frappe.whitelist()
def cancel_sales_order_and_invoices(sales_order, cancelled_by_manager=None):
    """Cancel all Sales Invoices linked to a Sales Order, then cancel the Sales Order.
       If an invoice name is passed, cancel it and its linked Sales Order.
    """
    from ecs_posnext.api.manager_approval import approved_manager
    cancelled_by_manager = approved_manager(
        cancelled_by_manager, required=True,
        order=sales_order if frappe.db.exists("Sales Invoice", sales_order) else None,
    )

    so_name = sales_order
    invoices_to_cancel = []

    if frappe.db.exists("Sales Invoice", sales_order):
        invoices_to_cancel.append(sales_order)
        # Try to find linked Sales Order
        so_name = frappe.db.get_value("Sales Invoice Item", {"parent": sales_order}, "sales_order")
    else:
        # It's a Sales Order, find all linked invoices
        linked_invoices = frappe.get_all(
            "Sales Invoice Item",
            filters={"sales_order": sales_order},
            fields=["parent"]
        )
        invoices_to_cancel = [inv.parent for inv in linked_invoices]

    # Business-day guard — check ALL invoices up front and fail cleanly before
    # cancelling any of them (the per-invoice cancel below swallows exceptions).
    from ecs_posnext.api.business_day import assert_pos_invoice_cancellable
    for inv_name in invoices_to_cancel:
        assert_pos_invoice_cancellable(inv_name)

    cancelled_invoices = 0
    for inv_name in invoices_to_cancel:
        try:
            doc_inv = frappe.get_doc("Sales Invoice", inv_name)
            if doc_inv.docstatus == 1:  # Submitted
                doc_inv.ignore_permissions = True
                doc_inv.flags.ignore_validate_update_after_submit = True
                doc_inv.flags.ignore_links = True
                doc_inv.cancel()
                cancelled_invoices += 1
                if cancelled_by_manager:
                    try:
                        frappe.db.set_value(
                            "Sales Invoice", inv_name,
                            "custom_cancelled_by_manager", cancelled_by_manager,
                            update_modified=False,
                        )
                    except Exception:
                        frappe.log_error(title="Record Cancel Manager Error", message=frappe.get_traceback())
        except Exception as e:
            frappe.log_error(f"Error cancelling Sales Invoice {inv_name}: {str(e)}")
    
    # 2. Cancel the Sales Order
    if so_name and frappe.db.exists("Sales Order", so_name):
        try:
            so_doc = frappe.get_doc("Sales Order", so_name)
            if so_doc.docstatus == 1:
                so_doc.ignore_permissions = True
                so_doc.flags.ignore_validate_update_after_submit = True
                so_doc.flags.ignore_links = True
                so_doc.cancel()
        except Exception as e:
            frappe.log_error(f"Error cancelling Sales Order {so_name}: {str(e)}")
            # Even if SO fails, we might have cancelled invoices
    
    frappe.db.commit()

    return {
        "status": "success",
        "message": f"Cancelled {cancelled_invoices} invoices and Sales Order {so_name}."
    }

@frappe.whitelist()
def get_drivers_by_branch(branch=None):
    """Get drivers by branch without permission check."""
    filters = {}
    if branch:
        filters["custom_branch"] = branch
    
    drivers = frappe.get_all(
        "Driver",
        filters=filters,
        fields=["name", "full_name", "cell_number"],
        ignore_permissions=True,
        limit=1000
    )
    return drivers


@frappe.whitelist()
def create_wastage_stock_entry_for_invoice(sales_invoice, wastage_items, stock_entry_type="Consumptions", employee=None, cancelled_by_manager=None, reason=None):
    """Create ONLY a wastage consumption stock entry for items that were returned.

    Used by All Orders after the ReturnInvoiceDialog has already created the credit-note
    Return: the returned items go back to stock via that credit note, and this consumes
    the wasted ones out again (net: refunded, not restocked). Reuses the shared helper.
    """
    from ecs_posnext.api.manager_approval import recent_manager, return_manager

    doc = frappe.get_doc("Sales Invoice", sales_invoice)
    if doc.docstatus != 1 or not doc.is_return:
        frappe.throw(_("Wastage is recorded on a submitted return only."))
    existing = _existing_wastage_entry(sales_invoice)
    if existing:
        return {"wastage_stock_entry": existing}
    # The password given for the return covers its wastage entry, once
    cancelled_by_manager = return_manager(
        doc.return_against, recent_manager(order=sales_invoice, action="wastage"), action="wastage"
    )
    wastage_items = _returned_items_only(
        doc, json.loads(wastage_items) if isinstance(wastage_items, str) else (wastage_items or [])
    )
    default_warehouse = (doc.items[0].warehouse if doc.items else None) or \
        frappe.db.get_single_value("Stock Settings", "default_warehouse")
    se = _create_wastage_stock_entry(
        doc.company, default_warehouse, wastage_items, stock_entry_type, employee, sales_invoice,
        reason=reason,
    )
    if se and stock_entry_type == LOADED_STOCK_ENTRY_TYPE and employee:
        # Charged to an employee: the order is also sold to them (receivable JE), referenced
        # to the return — the one passed in, or the latest return of this order.
        return_name = sales_invoice if doc.is_return else frappe.db.get_value(
            "Sales Invoice", {"return_against": sales_invoice, "is_return": 1, "docstatus": 1},
            "name", order_by="creation desc",
        )
        if return_name:
            ret = doc if doc.is_return else frappe.get_doc("Sales Invoice", return_name)
            _create_employee_charge_journal_entry(ret, employee)
    if cancelled_by_manager:
        try:
            frappe.db.set_value("Sales Invoice", sales_invoice, "custom_cancelled_by_manager",
                                cancelled_by_manager, update_modified=False)
        except Exception:
            frappe.log_error(title="Record Wastage Manager Error", message=frappe.get_traceback())
    return {"wastage_stock_entry": se}
