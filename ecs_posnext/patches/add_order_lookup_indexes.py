import frappe

INDEXES = (
	# Need My Action asks for the drafts every few seconds, on every open screen
	("Sales Invoice", ["docstatus", "branch"]),
	# An order and its additions
	("Sales Invoice", ["custom_parent_order", "docstatus"]),
	("Sales Invoice", ["custom_parent_invoice", "docstatus"]),
	# The delivery of an order
	("Delivery Assignment", ["order_reference", "creation"]),
	("Delivery Assignment", ["status", "modified"]),
)


def execute():
	"""These lookups read their whole table each time (All Orders, Need My Action, Dispatcher)."""
	for doctype, fields in INDEXES:
		if all(frappe.db.has_column(doctype, field) for field in fields):
			frappe.db.add_index(doctype, fields)
