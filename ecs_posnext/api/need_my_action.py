"""What waits on Need My Action, for the number on its icon and for the alert.

The page itself loads each list with its details. This is asked for every few seconds on every
screen, so it reads names only."""

import frappe
from frappe.utils import add_days, cint, now_datetime

from ecs_posnext.api.feature_access import has_feature_access

SETTINGS, DAYS = "POS Return Settings", 2
OVERSEERS = {"Call center manager", "Deputy Call Center Manager", "System Manager"}


def _since():
	"""Old requests nobody closed must not keep the alert on for ever."""
	row = frappe.db.sql(
		"SELECT `value` FROM `tabSingles` WHERE `doctype` = %s AND `field` = 'alert_request_days'", SETTINGS
	)
	value = row[0][0] if row else None
	days = DAYS if value in (None, "") else cint(value)
	return add_days(now_datetime(), -days) if days > 0 else None


@frappe.whitelist()
def get_waiting():
	"""[{kind, name, label}] of everything this user is asked to act on, newest first."""
	if not has_feature_access("need_my_action"):
		return []
	from ecs_posnext.api.invoices import _get_user_branch_filter_info

	branch, is_call_center = _get_user_branch_filter_info()
	roles = set(frappe.get_roles())
	mine = None if is_call_center else branch or "___NONE___"
	oversees = bool(OVERSEERS & roles)
	# The same scope the page gives each list
	waiting = _orders(mine)
	since = _since()
	waiting += _failed_deliveries(None if oversees else branch, since)
	all_branches = is_call_center or bool({"System Manager", "POSNext Operations Manager"} & roles)
	center = None if is_call_center else branch
	# A request counts only for a user who may approve it (POS Feature Access)
	for feature, kind, doctype, scope in (
		("call_center_return_approval", "return", "Delivery Return Request", None if oversees else center),
		("branch_return_approval", "branch_return", "Branch Return Approval", None if all_branches else branch),
		("customer_status_approval", "customer", "Customer Status Request", center),
		("coupon_approval", "coupon", "Compensation Coupon Request", center),
	):
		if has_feature_access(feature):
			waiting += _requests(kind, doctype, scope, since)
	return waiting


def _orders(branch):
	"""Call Center orders waiting for their payment to be confirmed."""
	rows = frappe.db.sql(
		"""SELECT si.name, si.custom_number_order AS label FROM `tabSales Invoice` si
		WHERE si.docstatus = 0 AND COALESCE(si.custom_is_rejected, 0) = 0
			AND COALESCE(si.custom_order_type, '') != 'Talabat'
			AND (LOWER(si.pos_profile) LIKE '%%call center%%' OR EXISTS(
				SELECT 1 FROM `tabTag Link` tl WHERE tl.document_type = 'Sales Invoice'
				AND tl.document_name = si.name AND tl.tag = 'Call Center'))
			AND (%(branch)s IS NULL OR si.branch = %(branch)s)
		ORDER BY si.creation DESC""",
		{"branch": branch},
		as_dict=True,
	)
	return [{"kind": "order", "name": r.name, "label": r.label or r.name} for r in rows]


def _failed_deliveries(branch, since):
	rows = frappe.db.sql(
		"""SELECT da.name, si.custom_number_order AS label, si.name AS invoice
		FROM `tabDelivery Assignment` da JOIN `tabSales Invoice` si ON si.name = da.order_reference
		WHERE da.status = 'Failed' AND da.docstatus != 2 AND si.docstatus = 1
			AND (%(branch)s IS NULL OR si.branch = %(branch)s)
			AND (%(since)s IS NULL OR da.modified >= %(since)s)
		ORDER BY da.modified DESC""",
		{"branch": branch or None, "since": since},
		as_dict=True,
	)
	return [{"kind": "failed", "name": r.name, "label": r.label or r.invoice} for r in rows]


def _requests(kind, doctype, branch, since):
	if not frappe.db.exists("DocType", doctype):
		return []
	filters = {"status": "Pending"}
	if branch:
		filters["branch"] = branch
	if since:
		filters["creation"] = [">=", since]
	label = "custom_number_order" if frappe.get_meta(doctype).has_field("custom_number_order") else "customer_name"
	rows = frappe.get_all(doctype, filters=filters, fields=["name", f"{label} as label"], order_by="creation desc")
	return [{"kind": kind, "name": r.name, "label": r.label or r.name} for r in rows]
