import frappe

from ecs_posnext.api.stopped_screens import STOPPABLE


def execute():
	"""Stop the screens that do what another one does. A record that is there already is kept as it is."""
	for doctype, (use_instead, reason) in STOPPABLE.items():
		if not frappe.db.exists("DocType", doctype) or frappe.db.exists("POS Stopped Screen", doctype):
			continue
		frappe.get_doc(
			{
				"doctype": "POS Stopped Screen",
				"reference_doctype": doctype,
				"stopped": 1,
				"use_instead": use_instead,
				"reason": reason,
			}
		).insert(ignore_permissions=True)
