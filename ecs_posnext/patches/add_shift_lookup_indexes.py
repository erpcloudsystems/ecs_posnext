import frappe

INDEXES = (
	# What a shift sold and collected: each closing and each withdrawal from the drawer
	("Sales Invoice", ["posa_pos_opening_shift", "docstatus"], "pos_shift_invoices"),
	("Payment Entry", ["reference_no", "docstatus"], "pos_shift_collections"),
	# The invoice lists the sale screen loads when it opens
	("Sales Invoice", ["pos_profile", "docstatus", "posting_date"], "pos_profile_invoices"),
)


def execute():
	"""These lookups read their whole table each time."""
	for doctype, fields, name in INDEXES:
		if all(frappe.db.has_column(doctype, field) for field in fields):
			frappe.db.add_index(doctype, fields, name)
