import frappe
from frappe.utils import add_days, nowdate


def execute():
    """Kitchen screens are now limited to their branch. A kitchen login that has no POS Profile
    (so no branch of its own) is listed on the branch it has been finishing orders for, or its
    screen would stop."""
    for name, branch in frappe.get_all("KDS Settings", fields=["name", "branch"], as_list=True):
        doc = frappe.get_doc("KDS Settings", name)
        listed = {row.user for row in doc.screen_users}
        users = frappe.get_all(
            "KDS Order",
            filters={"branch": branch, "status": "Completed", "creation": [">", add_days(nowdate(), -60)]},
            pluck="modified_by",
            distinct=True,
            order_by="modified_by asc",
        )
        for user in users:
            if user in listed or user in ("Administrator", "Guest"):
                continue
            if not frappe.db.get_value("User", user, "enabled"):
                continue
            if frappe.db.exists("POS Profile User", {"user": user, "parenttype": "POS Profile"}):
                continue
            row = doc.append("screen_users", {"user": user})
            row.db_insert()
