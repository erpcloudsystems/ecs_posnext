import frappe

INDEXES = (
	# The last invoices of the profile, already in the order of the list
	(["pos_profile", "docstatus", "is_pos", "posting_date", "posting_time"], "pos_profile_latest"),
	# Its unpaid invoices: a few rows of many thousands
	(["pos_profile", "docstatus", "is_pos", "is_return", "outstanding_amount"], "pos_profile_unpaid"),
)


def execute():
	"""The invoice lists the sale screen loads when it opens. The first index made for them left
	is_pos out, so the database still read every invoice of the site."""
	for fields, name in INDEXES:
		frappe.db.add_index("Sales Invoice", fields, name)
	if frappe.db.has_index("tabSales Invoice", "pos_profile_invoices"):
		frappe.db.sql_ddl("alter table `tabSales Invoice` drop index `pos_profile_invoices`")
