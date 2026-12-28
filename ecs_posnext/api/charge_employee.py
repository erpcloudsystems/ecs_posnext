"""The employee a returned order is charged to.

The cashier picks from the people of the order's branch. Somebody from another branch needs the
manager's password once more, and the manager is written on the return. A user's own Employee
permission does not limit the choice: only the name and the number are shown.
"""

import frappe
from frappe import _

PURPOSE = "other_branch_employee"

_IN_BRANCH = """(
	e.branch = %(branch)s
	or e.user_id in (
		select u.user from `tabPOS Profile User` u
		join `tabPOS Profile` p on p.name = u.parent
		where u.parenttype = 'POS Profile' and p.branch = %(branch)s and ifnull(p.disabled, 0) = 0
	)
)"""


def _order_branch(sales_invoice=None):
	branch = sales_invoice and frappe.db.get_value("Sales Invoice", sales_invoice, "branch")
	if branch:
		return branch
	from ecs_posnext.api.branch_scope import own_branches

	own = own_branches()
	return next(iter(own)) if own and len(own) == 1 else None


def _sees_all():
	from ecs_posnext.api.branch_scope import own_branches

	return own_branches() is None


def _approver(sales_invoice=None):
	from ecs_posnext.api.manager_approval import recent_manager

	return recent_manager(PURPOSE, order=sales_invoice)


@frappe.whitelist()
def search(txt=None, sales_invoice=None, other_branches=0):
	from ecs_posnext.api.branch_scope import own_branches

	if frappe.utils.cint(other_branches):
		if not (_sees_all() or _approver(sales_invoice)):
			frappe.throw(_("An employee of another branch needs the manager password."), frappe.PermissionError)
		branch = None
	else:
		branch = _order_branch(sales_invoice)
		own = own_branches()
		if own and branch not in own:
			branch = next(iter(own))
	return frappe.db.sql(
		f"""select e.name, e.employee_name, e.branch from `tabEmployee` e
		where e.status = 'Active' and (e.name like %(txt)s or e.employee_name like %(txt)s)
			{"and " + _IN_BRANCH if branch else ""}
		order by e.employee_name limit 20""",
		{"txt": f"%{(txt or '').strip()}%", "branch": branch},
		as_dict=True,
	)


@frappe.whitelist(methods=["POST"])
def approve_other_branch(password, pos_profile=None):
	from ecs_posnext.api.manager_approval import verify

	return verify(password, pos_profile, purpose=PURPOSE)


def check(employee, sales_invoice):
	"""Refuse an employee the user could not have picked. Returns the manager who approved an
	employee of another branch, if one was needed."""
	from ecs_posnext.api.manager_approval import is_checked

	if not frappe.db.exists("Employee", {"name": employee, "status": "Active"}):
		frappe.throw(_("Employee {0} is not active.").format(employee))
	branch = _order_branch(sales_invoice)
	if not branch or frappe.db.sql(
		f"select 1 from `tabEmployee` e where e.name = %(employee)s and {_IN_BRANCH}",
		{"employee": employee, "branch": branch},
	):
		return None
	# A request approved later was checked when the branch sent it
	if is_checked() or _sees_all():
		return None
	manager = _approver(sales_invoice)
	if not manager:
		frappe.throw(
			_("{0} works in another branch. Choose Employee of Another Branch and enter the manager password.").format(employee),
			title=_("Approval Needed"),
		)
	from ecs_posnext.api.manager_approval import use_approval

	use_approval(sales_invoice, purpose=PURPOSE)
	return manager


def check_request(data_payload, sales_invoice):
	"""A return sent for approval names its employee now: the approver only says yes or no."""
	data = frappe.parse_json(data_payload) if isinstance(data_payload, str) else (data_payload or {})
	handling = frappe.parse_json((data or {}).get("return_handling") or {})
	if handling.get("method") == "loaded" and handling.get("employee"):
		manager = check(handling["employee"], sales_invoice)
		if manager:
			frappe.get_doc("Sales Invoice", sales_invoice).add_comment(
				"Info",
				_("Return asked to be charged to {0}, an employee of another branch. Approved by {1}.").format(
					handling["employee"], manager
				),
			)
