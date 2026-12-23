import json

import frappe

from ecs_posnext.api.stopped_screens import stopped_targets

WORKSPACE = "POSNext"

# (section title, [(shortcut label, type, target)]).  URL targets are relative on purpose:
# an absolute production host sends Dev and test users to production.
SECTIONS = [
    ("Daily Operations", [
        ("Start POS", "URL", "/pos/"),
        ("Pos Super Opening", "Page", "pos_super_opening"),
        ("Pos Super Closing", "Page", "pos_super_closing"),
        ("Business Day Closing", "Page", "business-day-closing"),
        ("POS Business Day", "DocType", "POS Business Day"),
        ("POS Cashier Shift", "DocType", "POS Cashier Shift"),
        ("POS Cashier Shift Closing", "DocType", "POS Cashier Shift Closing"),
        ("POS Branch Expenses", "Page", "pos-branch-expenses"),
    ]),
    ("Orders and Returns", [
        ("All Orders", "URL", "/pos/all-orders"),
        ("Complete Orders", "URL", "/pos/complete-orders"),
        ("Return Orders", "URL", "/pos/return-orders"),
        ("Need My Action", "URL", "/pos/need-my-action"),
        ("Complaints", "URL", "/pos/complaints"),
        ("Branch Return Approval", "DocType", "Branch Return Approval"),
        ("Delivery Return Request", "DocType", "Delivery Return Request"),
    ]),
    ("Kitchen and Delivery", [
        ("Kitchen Stations", "URL", "/pos/kds/stations"),
        ("Assembly", "URL", "/pos/kds/assembly"),
        ("KDS Totals", "URL", "/pos/kds/totals"),
        ("Live Orders", "URL", "/pos/live-orders"),
        ("Dispatcher", "URL", "/pos/dispatcher"),
        ("KDS Order", "DocType", "KDS Order"),
        ("Dispatch Shift", "DocType", "Dispatch Shift"),
        ("Delivery Assignment", "DocType", "Delivery Assignment"),
    ]),
    ("Setup", [
        ("POS Profile", "DocType", "POS Profile"),
        ("POS Settings", "DocType", "POS Settings"),
        ("POS Return Settings", "DocType", "POS Return Settings"),
        ("POS Accounting Settings", "DocType", "POS Accounting Settings"),
        ("POS Return Reason", "DocType", "POS Return Reason"),
        ("KDS Settings", "DocType", "KDS Settings"),
        ("KDS Station", "DocType", "KDS Station"),
        ("Dispatch Settings", "DocType", "Dispatch Settings"),
        ("All Orders Settings", "DocType", "All Orders Settings"),
        ("Delivery Charges", "DocType", "Delivery Charges"),
        ("Delivery Charge Rule", "DocType", "Delivery Charge Rule"),
        ("POS Offer", "DocType", "POS Offer"),
        ("POS Coupon", "DocType", "POS Coupon"),
        ("POS Packaging Rule", "DocType", "POS Packaging Rule"),
        ("POS Feature Access", "DocType", "POS Feature Access"),
        ("Stopped Screens", "DocType", "POS Stopped Screen"),
    ]),
    ("Products", [
        ("Product Editor", "URL", "/pos/product-editor"),
        ("Item", "DocType", "Item"),
        ("Item Group", "DocType", "Item Group"),
        ("Code Families", "DocType", "Mumo Item Family"),
        ("Item Settings", "DocType", "Mumo Item Settings"),
    ]),
    ("Reports", [
        ("Sales by Branch", "Page", "sales_by_branch"),
        ("Sales by Date Range", "Page", "sales_by_date_range"),
        ("Sales by Working Day", "Page", "sales_by_working_day"),
        ("Daily Item Sales Summary", "Page", "daily_item_sales_summary"),
        ("Call Center per Hour", "Page", "call_center_per_hour"),
        ("Delivery per Hour", "Page", "delivery_per_hour"),
        ("Restaurant Dashboard", "Page", "restaurant_dashboard"),
        ("Daily Operation Planning", "Page", "daily_operation_planning"),
    ]),
]


def _block(kind, data):
    return {"id": frappe.generate_hash(length=10), "type": kind, "data": data}


def _shortcut(label, kind, target):
    row = {"label": label, "type": kind, "color": "Grey"}
    if kind == "URL":
        row["url"] = target
    else:
        row["link_to"] = target
    if kind == "DocType" and not frappe.get_meta(target).issingle:
        row["doc_view"] = "List"
    return row


def execute():
    """Rebuild the POSNext workspace from SECTIONS (replaces its shortcuts and layout)."""
    if not frappe.db.exists("Workspace", WORKSPACE):
        return
    ws = frappe.get_doc("Workspace", WORKSPACE)
    shortcuts, blocks, skipped = [], [], []
    stopped = stopped_targets()
    for title, items in SECTIONS:
        section = []
        for label, kind, target in items:
            if kind in ("DocType", "Page") and not frappe.db.exists(kind, target):
                skipped.append(f"{kind} {target}")
                continue
            if target in stopped:
                continue
            shortcuts.append(_shortcut(label, kind, target))
            section.append(_block("shortcut", {"shortcut_name": label, "col": 3}))
        if section:
            blocks.append(_block("header", {"text": f'<span class="h4"><b>{title}</b></span>', "col": 12}))
            blocks += section
            blocks.append(_block("spacer", {"col": 12}))
    ws.set("shortcuts", shortcuts)
    ws.content = json.dumps(blocks)
    if not ws.type:
        ws.type = "Workspace"
    ws.flags.ignore_permissions = True
    ws.save()
    if skipped:
        frappe.log_error("Skipped missing targets: " + ", ".join(skipped), "POSNext workspace")
