import frappe


def execute():
	"""POSNext bills through Sales Invoice.

	ERPNext v16 defaults the site-wide `POS Settings.invoice_type` to "POS Invoice"
	when it is empty, so set it before that patch runs. An existing value is kept.
	"""
	if frappe.db.sql(
		"""select value from `tabSingles`
		where doctype = 'POS Settings' and field = 'invoice_type' and ifnull(value, '') != ''"""
	):
		return

	frappe.db.set_single_value("POS Settings", "invoice_type", "Sales Invoice")
