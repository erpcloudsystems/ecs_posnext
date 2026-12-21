import frappe

from ecs_posnext.patches.rebuild_posnext_workspace import SECTIONS, WORKSPACE

SIDEBAR = "POS Next"


def _item(label, item_type, **extra):
    row = {"label": label, "item_type": item_type, "type": "Link", "child": 0, "indent": 0, "collapsible": 1}
    row.update(extra)
    return row


def execute():
    """Show the POS Next sidebar as the same sections as the POSNext workspace."""
    if not frappe.db.exists("Workspace", WORKSPACE):
        return
    items = [_item("Home", "Workspace", link_type="Workspace", link_doctype="Workspace", link_to=WORKSPACE)]
    skipped = []
    for title, rows in SECTIONS:
        section = []
        for label, kind, target in rows:
            if kind in ("DocType", "Page") and not frappe.db.exists(kind, target):
                skipped.append(f"{kind} {target}")
                continue
            if kind == "URL":
                section.append(_item(label, "URL", link_type="URL", url=target))
            else:
                section.append(_item(label, kind, link_type=kind, link_doctype=kind, link_to=target))
        if section:
            items.append({"label": title, "item_type": "Section", "type": "Section Break", "child": 0, "indent": 0, "collapsible": 1})
            items += section
    if frappe.db.exists("Sidebar", SIDEBAR):
        doc = frappe.get_doc("Sidebar", SIDEBAR)
    else:
        doc = frappe.new_doc("Sidebar")
        doc.update({"title": SIDEBAR, "module": "POS Next", "app": "ecs_posnext"})
    doc.set("items", items)
    doc.flags.ignore_permissions = True
    doc.save()
    if skipped:
        frappe.log_error("Skipped missing targets: " + ", ".join(skipped), "POSNext sidebar")
