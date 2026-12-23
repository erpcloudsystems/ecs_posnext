import frappe


def execute():
    """Give Table Number status one meaning: Disabled = this table is not in use.

    The POS used to write Disabled on every Dine In order and almost never took it back, so all
    the tables ended up Disabled. They all go back to Active once; from now on only the person
    who manages the tables changes it.
    """
    if not frappe.db.exists("DocType", "Table Number"):
        return
    frappe.db.sql("UPDATE `tabTable Number` SET status = 'Active' WHERE status = 'Disabled'")
