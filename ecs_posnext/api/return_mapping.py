import frappe


def make_return_doc_for_pos(invoice_name):
    """Map a Sales Invoice to its return (credit note), without saving it.

    ERPNext's make_sales_return -> get_mapped_doc checks "create" on Sales Invoice for the
    SESSION user and honours only its own ignore_permissions argument, which make_sales_return
    does not expose. POS cashiers and call-center staff do not hold that desk permission, so the
    mapping alone runs as Administrator and the real user is restored before anything is saved:
    the credit note is inserted and submitted by the real user, so owner and audit stay accurate.
    Every code path that builds a return should go through here.
    """
    from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

    session_user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        return make_sales_return(invoice_name)
    finally:
        frappe.set_user(session_user)
