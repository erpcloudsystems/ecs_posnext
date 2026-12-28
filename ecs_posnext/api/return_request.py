# -*- coding: utf-8 -*-
"""
Delivery Return Requests.

A dispatcher raises a return request against an undispatched Delivery / Talabat
order from the dispatch board. The request is created as Pending and shown on the
Need My Action page, where a user allowed by POS Feature Access
("call_center_return_approval") approves it — which creates a Sales Return (credit note) reversing the original invoice — or rejects it.

Mirrors the Customer Status Request flow (request -> Need My Action -> approve/reject).
"""

import json

import frappe
from frappe import _
from frappe.utils import cint, flt

from ecs_posnext.api.order_chain import order_chain_root
from ecs_posnext.api import manager_approval as approval
from ecs_posnext.api.feature_access import require_feature

# The reasons POS Return Reason starts with, and the list used while it is empty
RETURN_REASON_TYPES = (
	"رغبة عميل في مرتجع مع توضيح السبب",
	"المرتجع بسبب خطأ في التشغيل مع توضيح السبب",
	"المرتجع تلف المنتج مع توضيح السبب",
	"المرتجع من الكول سنتر مع توضيح السبب",
)
RETURN_HANDLING = ("stock", "wastage")

REQUEST_EVENT = "delivery_return_request_changed"


def _publish_change():
	"""Tell Need My Action and the dispatch board that a request was made or decided."""
	frappe.publish_realtime(REQUEST_EVENT, {}, after_commit=True)
	frappe.publish_realtime("dispatch_desk_refresh", {"source": "return_request"}, after_commit=True)


@frappe.whitelist()
def get_return_reasons():
	"""Enabled return reasons, in their order (POS Return Reason, edited from the Desk)."""
	rows = []
	if frappe.db.exists("DocType", "POS Return Reason"):
		rows = frappe.get_all(
			"POS Return Reason",
			filters={"enabled": 1},
			fields=["reason", "reason_en"],
			order_by="sort_order asc, creation asc",
		)
	return rows or [{"reason": reason, "reason_en": None} for reason in RETURN_REASON_TYPES]


def _require_approver():
	require_feature("call_center_return_approval", _("You are not permitted to approve return requests."))


@frappe.whitelist()
def request_delivery_return(
	sales_invoice, reason=None, reason_type=None, reason_details=None, return_handling=None,
	invoice_payload=None, data_payload=None,
):
	"""Create (or refresh) a Pending return request for an undispatched order.

	Needs a reason type (one of get_return_reasons), a written explanation, and the
	branch's handling choice (stock / wastage), applied automatically at approval.
	"""
	reason_type = (reason_type or "").strip()
	reason_details = (reason_details or "").strip()
	if reason_type not in [row["reason"] for row in get_return_reasons()]:
		frappe.throw(_("Please choose the return reason."))
	if not reason_details:
		frappe.throw(_("Please write the explanation of the return reason."))
	# A return prepared in the return dialog may also be "charged to an employee" (loaded):
	# that choice travels in its payload.
	if return_handling not in RETURN_HANDLING and not (invoice_payload and return_handling == "loaded"):
		frappe.throw(_("Please choose Wastage or Back to Stock."))
	if return_handling not in RETURN_HANDLING:
		return_handling = None
	reason = f"{reason_type}: {reason_details}"
	if not frappe.db.exists("Sales Invoice", sales_invoice):
		frappe.throw(_("Sales Invoice {0} not found.").format(sales_invoice))

	inv = frappe.db.get_value(
		"Sales Invoice",
		sales_invoice,
		[
			"docstatus", "is_return", "customer", "customer_name", "contact_mobile",
			"branch", "custom_order_type", "custom_number_order", "grand_total",
		],
		as_dict=True,
	)
	if inv.docstatus != 1:
		frappe.throw(_("Only a submitted order can be returned."))
	if inv.is_return:
		frappe.throw(_("{0} is itself a return.").format(sales_invoice))

	# Already returned? Nothing to request. A prepared (partial) return from the branch's
	# return dialog may follow an earlier partial return: ERPNext checks the quantities left.
	if not invoice_payload and frappe.db.exists(
		"Sales Invoice", {"return_against": sales_invoice, "is_return": 1, "docstatus": 1}
	):
		frappe.throw(_("Order {0} has already been returned.").format(sales_invoice))
	if invoice_payload and not isinstance(invoice_payload, str):
		invoice_payload = json.dumps(invoice_payload)
	if data_payload and not isinstance(data_payload, str):
		data_payload = json.dumps(data_payload)
	if invoice_payload:
		from ecs_posnext.api.charge_employee import check_request
		check_request(data_payload, sales_invoice)
		# The password given for this return is spent by sending it
		approval.approved_manager(
			(frappe.parse_json(data_payload) or {}).get("cancelled_by_manager"), order=sales_invoice
		)
		parsed = json.loads(invoice_payload)
		if not parsed.get("is_return") or parsed.get("return_against") != sales_invoice:
			frappe.throw(_("The prepared return does not belong to order {0}.").format(sales_invoice))
		from ecs_posnext.ecs_posnext.api.kds import _invoice_fully_returned

		if _invoice_fully_returned(sales_invoice):
			frappe.throw(_("Order {0} has already been returned.").format(sales_invoice))

	# Reuse an existing pending request instead of duplicating.
	existing = frappe.db.exists(
		"Delivery Return Request", {"sales_invoice": sales_invoice, "status": "Pending"}
	)
	if existing:
		doc = frappe.get_doc("Delivery Return Request", existing)
		doc.reason = reason
		doc.reason_type = reason_type
		doc.reason_details = reason_details
		doc.return_handling = return_handling
		doc.invoice_payload = invoice_payload or None
		doc.data_payload = data_payload or None
		doc.requested_by = frappe.session.user
		doc.save(ignore_permissions=True)
	else:
		doc = frappe.get_doc({
			"doctype": "Delivery Return Request",
			"sales_invoice": sales_invoice,
			"custom_number_order": inv.custom_number_order,
			"order_type": inv.custom_order_type,
			"customer": inv.customer,
			"customer_name": inv.customer_name,
			"mobile": inv.contact_mobile,
			"branch": inv.branch,
			"grand_total": flt(inv.grand_total),
			"reason": reason,
			"reason_type": reason_type,
			"reason_details": reason_details,
			"return_handling": return_handling,
			"invoice_payload": invoice_payload or None,
			"data_payload": data_payload or None,
			"status": "Pending",
			"requested_by": frappe.session.user,
		}).insert(ignore_permissions=True)
	_publish_change()
	frappe.db.commit()
	return {"name": doc.name, "status": "Pending"}


@frappe.whitelist()
def get_pending_delivery_return_requests():
	"""Pending return requests for the Need My Action page (branch-scoped)."""
	filters = {"status": "Pending"}
	# Call Center Managers / Deputies (and System Managers) oversee every branch — no scope.
	overseer = bool(
		{"Call center manager", "Deputy Call Center Manager", "System Manager"} & set(frappe.get_roles())
	)
	if not overseer:
		try:
			from ecs_posnext.api.invoices import _get_user_branch_filter_info

			branch, is_cc = _get_user_branch_filter_info()
			if not is_cc and branch:
				filters["branch"] = branch
		except Exception:
			pass
	rows = frappe.get_all(
		"Delivery Return Request",
		filters=filters,
		fields=[
			"name", "sales_invoice", "custom_number_order", "order_type", "customer",
			"customer_name", "mobile", "branch", "grand_total", "reason",
			"requested_by", "creation", "reason_type", "reason_details", "return_handling",
			"invoice_payload", "data_payload",
		],
		order_by="creation desc",
	)
	# Enrich with the original invoice's POS context so the approval dialog can build the
	# return on the same profile / shift / currency as the sale.
	for r in rows:
		ctx = frappe.db.get_value(
			"Sales Invoice", r["sales_invoice"],
			["pos_profile", "posa_pos_opening_shift", "currency"], as_dict=True,
		) or {}
		r["pos_profile"] = ctx.get("pos_profile")
		r["pos_opening_shift"] = ctx.get("posa_pos_opening_shift")
		r["currency"] = ctx.get("currency")
		# A return the branch prepared in its return dialog: approve it as is (show what it
		# returns, keep the payload itself on the server).
		payload = r.pop("invoice_payload", None)
		data_payload = r.pop("data_payload", None)
		r["has_payload"] = 1 if payload else 0
		r["requested_items"] = []
		if payload:
			try:
				data = json.loads(data_payload or "{}")
				if (frappe.parse_json(data.get("return_handling")) or {}).get("method") == "loaded":
					r["return_handling"] = "loaded"
				# The additions returned with the order are approved with it: show them too
				invoices = [json.loads(payload)]
				invoices += [frappe.parse_json(a.get("invoice")) for a in data.get("addition_returns") or []]
				r["requested_items"] = [
					{
						"item_name": i.get("item_name") or i.get("item_code"),
						"qty": abs(flt(i.get("qty"))),
						"is_addition": 1 if order_chain_root(inv.get("return_against")) != inv.get("return_against") else 0,
					}
					for inv in invoices
					for i in inv.get("items") or []
				]
				r["refund_amount"] = sum(
					abs(flt(p.get("amount"))) for inv in invoices for p in inv.get("payments") or []
				)
			except Exception:
				pass
	return rows


def _create_return_credit_note(sales_invoice, refund_delivery_fee=0, return_handling=None, manager=None):
	"""Build + submit a full Sales Return (credit note) for the order. Runs privileged
	because approval is a manager action and the credit-note mapping enforces POS
	create permissions the approver may not personally hold."""
	from ecs_posnext.api.invoices import prepare_return_invoice, submit_invoice

	orig = frappe.db.get_value(
		"Sales Invoice", sales_invoice,
		["posa_pos_opening_shift", "pos_profile", "company", "customer"], as_dict=True,
	)
	original_user = frappe.session.user
	frappe.set_user("Administrator")
	try:
		# Keep the return on the SAME shift/day as the original sale.
		data = prepare_return_invoice(sales_invoice, pos_opening_shift=orig.posa_pos_opening_shift)
		data.pop("_original_invoice", None)
		payload = {
			"doctype": "Sales Invoice",
			"pos_profile": orig.pos_profile,
			"customer": data.get("customer") or orig.customer,
			"company": data.get("company") or orig.company,
			"is_return": 1,
			"return_against": sales_invoice,
			"is_pos": 1,
			"update_stock": 1,
			# Kept fee (default): the return is for the items only; refunded: items + fee.
			"refund_delivery_fee": 1 if cint(refund_delivery_fee) else 0,
			"payments": [],  # undispatched order — no cash handed back (matches return fix)
			"items": [
				{
					"item_code": i["item_code"],
					"qty": -abs(flt(i["qty"])),
					"rate": i["rate"],
					"warehouse": i.get("warehouse"),
					"uom": i.get("uom"),
					"conversion_factor": i.get("conversion_factor", 1),
					"sales_invoice_item": i.get("sales_invoice_item"),
				}
				for i in data.get("items", [])
			],
			# Carry the original's tax rows (negated by make_sales_return) so the credit
			# note reverses tax too — submit_invoice recomputes percentage charges.
			"taxes": [
				{
					"charge_type": t.get("charge_type"),
					"account_head": t.get("account_head"),
					"description": t.get("description"),
					"rate": t.get("rate"),
					"cost_center": t.get("cost_center"),
					"included_in_print_rate": t.get("included_in_print_rate"),
					"row_id": t.get("row_id"),
					"tax_amount": t.get("tax_amount"),
				}
				for t in data.get("taxes", [])
			],
		}
		res = submit_invoice(invoice=payload, data=json.dumps({
			"force_submit": 1,
			"branch_approved": 1,  # the Call Center's approval covers the kitchen grace check too
			"return_handling": return_handling,
			"cancelled_by_manager": manager,
		}))
		return res["name"]
	finally:
		frappe.set_user(original_user)


@frappe.whitelist()
def approve_delivery_return_request(
	name, refund_delivery_fee=0, approved_manager=None, invoice_payload=None, data_payload=None
):
	"""Approve a request: create its return and close it, together or not at all.

	The return is the one the branch prepared. A request without one (made before the
	dispatch board sent the items) is prepared by the approver in the return dialog and
	comes here as invoice_payload / data_payload. With neither, the whole order is returned,
	keeping the delivery fee unless refund_delivery_fee."""
	_require_approver()
	order = frappe.db.get_value("Delivery Return Request", name, "sales_invoice")
	approved_manager = approval.approved_manager(
		approved_manager or approval.recent_manager(order=order), required=True, order=order
	)
	# Two approvers pressing at the same time: the second waits, then finds it approved
	frappe.db.get_value("Delivery Return Request", name, "name", for_update=True)
	req = frappe.get_doc("Delivery Return Request", name)
	if req.status != "Pending":
		frappe.throw(_("This request is already {0}.").format(req.status))

	if frappe.db.get_value("Sales Invoice", req.sales_invoice, "docstatus") != 1:
		frappe.throw(_("Order {0} is no longer a valid submitted invoice.").format(req.sales_invoice))

	if invoice_payload and not req.get("invoice_payload"):
		prepared = frappe.parse_json(invoice_payload)
		if not prepared.get("is_return") or order_chain_root(prepared.get("return_against")) != order_chain_root(
			req.sales_invoice
		):
			frappe.throw(_("The prepared return does not belong to order {0}.").format(req.sales_invoice))
		req.invoice_payload = json.dumps(prepared)
		req.data_payload = json.dumps(frappe.parse_json(data_payload) or {})

	handling_applied = False
	if req.get("invoice_payload"):
		# The branch prepared the return in its return dialog (items, refund, Wastage or
		# Back to Stock per item): create exactly that, as approved by the Call Center.
		with approval.approval_checked():
			return_invoice = _replay_branch_return(req, approved_manager)
		handling_applied = bool(json.loads(req.get("data_payload") or "{}").get("return_handling"))
	else:
		# If the whole order was already returned in the meantime, just link + close the request.
		from ecs_posnext.ecs_posnext.api.kds import _invoice_fully_returned

		existing_return = frappe.db.get_value(
			"Sales Invoice", {"return_against": req.sales_invoice, "is_return": 1, "docstatus": 1}, "name"
		)
		if existing_return and not _invoice_fully_returned(req.sales_invoice):
			# Closing the request on a partial return would leave the rest standing unnoticed
			frappe.throw(
				_("Part of order {0} has already been returned. Choose the remaining items on the return screen.").format(
					req.sales_invoice
				)
			)
		handling_applied = bool(req.return_handling) and not existing_return
		with approval.approval_checked():
			return_invoice = existing_return or _create_return_credit_note(
				req.sales_invoice,
				refund_delivery_fee,
				{"method": req.return_handling, "reason": req.reason} if req.return_handling else None,
				approved_manager,
			)

	req.return_invoice = return_invoice
	req.status = "Approved"
	req.approved_by = frappe.session.user
	req.save(ignore_permissions=True)
	_publish_change()
	frappe.db.commit()
	return {"status": "Approved", "return_invoice": return_invoice, "return_handling_applied": handling_applied}


def _replay_branch_return(req, manager=None):
	"""Submit the branch's stored return with the Call Center's approval (server-side flag,
	never taken from the browser)."""
	from ecs_posnext.api.cashier_shift import on_open_shift
	from ecs_posnext.api.invoices import submit_invoice

	data = json.loads(req.get("data_payload") or "{}")
	data["branch_approved"] = 1  # the Call Center's approval covers the kitchen grace check too
	data["return_source"] = data.get("return_source") or "User"
	if manager:
		data["cancelled_by_manager"] = manager
	reason = req.get("reason") or ""
	if reason and isinstance(data.get("return_handling"), dict):
		data["return_handling"]["reason"] = reason
	frappe.flags.call_center_return_approved = json.loads(req.invoice_payload).get("return_against")
	try:
		res = submit_invoice(
			invoice=json.dumps(on_open_shift(req.invoice_payload, req.requested_by)), data=json.dumps(data)
		)
	finally:
		frappe.flags.call_center_return_approved = None
	return res["name"]


def call_center_order_return_blocked(original_invoice, return_pos_profile=None):
	"""A branch may not return a Call Center order by itself: it sends a return request and
	the Call Center approves it. True when this return (made on return_pos_profile) must be
	sent as a request. Decided by the POS Profile the return is made on, not by the user's
	roles: the same manager may work a branch POS and the Call Center POS."""
	if frappe.flags.get("call_center_return_approved") == original_invoice:
		return False
	profile = frappe.db.get_value("Sales Invoice", original_invoice, "pos_profile") or ""
	if "call center" not in profile.lower():
		return False
	if not return_pos_profile:
		# No POS Profile (system-made return, e.g. a full credit note on approval)
		return False
	return "call center" not in return_pos_profile.lower()


@frappe.whitelist()
def reject_delivery_return_request(name, reason=None):
	"""Reject a request without touching the order. The reason is shown back on the
	dispatcher card so the order becomes assignable again with context."""
	_require_approver()
	req = frappe.get_doc("Delivery Return Request", name)
	if req.status != "Pending":
		frappe.throw(_("This request is already {0}.").format(req.status))
	req.status = "Rejected"
	req.approved_by = frappe.session.user
	if req.meta.has_field("reject_reason"):
		req.reject_reason = reason
	req.save(ignore_permissions=True)
	_publish_change()
	frappe.db.commit()
	return {"status": "Rejected"}
