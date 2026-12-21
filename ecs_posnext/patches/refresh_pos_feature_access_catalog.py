import frappe


def execute():
    """Save each POS Feature Access record again so it picks up the catalog title and flags."""
    for name in frappe.get_all("POS Feature Access", pluck="name"):
        frappe.get_doc("POS Feature Access", name).save(ignore_permissions=True)
