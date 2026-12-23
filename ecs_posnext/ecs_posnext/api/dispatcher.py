from contextlib import contextmanager

import frappe
from frappe import _
from frappe.utils import now_datetime, flt, get_datetime


# ---------------------------------------------------------------------------
# Permission query — Delivery Driver sees only their own assignments
# ---------------------------------------------------------------------------

def get_delivery_assignment_permission_conditions(user):
	# Driver has no direct user link; go through Employee.user_id → Driver.employee
	employee = frappe.db.get_value("Employee", {"user_id": user}, "name")
	driver = frappe.db.get_value("Driver", {"employee": employee}, "name") if employee else None
	if driver:
		return f"`tabDelivery Assignment`.driver = {frappe.db.escape(driver)}"
	return None


# ---------------------------------------------------------------------------
# Dispatcher desk API (called from Vue page)
# ---------------------------------------------------------------------------

@frappe.whitelist()
def get_branches():
	"""Return all branches for shift opening selection."""
	return frappe.get_list("Branch", fields=["name"], order_by="name asc")


@frappe.whitelist()
def get_pos_profiles():
	"""Return POS profiles available for shift opening."""
	return frappe.get_list(
		"POS Profile",
		fields=["name", "company", "branch"],
		order_by="name asc",
	)


def _profile_currency(pos_profile):
	profile = frappe.db.get_value("POS Profile", pos_profile, ["currency", "company"], as_dict=True) or {}
	return profile.get("currency") or frappe.get_cached_value("Company", profile.get("company"), "default_currency")


@frappe.whitelist()
def open_dispatcher_shift(pos_profile):
	"""Create and submit a POS Opening Shift for the dispatcher user."""
	user = frappe.session.user

	existing = frappe.db.get_value(
		"POS Opening Shift",
		{"user": user, "status": "Open", "docstatus": 1},
		"name",
	)
	if existing:
		frappe.throw(_("You already have an open shift: {0}").format(existing))

	company = frappe.db.get_value("POS Profile", pos_profile, "company")
	if not company:
		frappe.throw(_("POS Profile {0} not found").format(pos_profile))

	payment_methods = frappe.get_all(
		"POS Payment Method",
		filters={"parent": pos_profile},
		fields=["mode_of_payment"],
	)
	if not payment_methods:
		payment_methods = [{"mode_of_payment": "Cash"}]

	shift = frappe.get_doc({
		"doctype": "POS Opening Shift",
		"pos_profile": pos_profile,
		"user": user,
		"company": company,
		"period_start_date": frappe.utils.now_datetime(),
		"posting_date": frappe.utils.today(),
		"balance_details": [
			{"mode_of_payment": pm["mode_of_payment"], "amount": 0}
			for pm in payment_methods
		],
	})
	shift.flags.from_pos = True
	shift.insert(ignore_permissions=True)
	shift.submit()

	branch = frappe.db.get_value("POS Profile", pos_profile, "branch") or None
	return {
		"name": shift.name,
		"opening_time": shift.period_start_date,
		"branch": branch,
		"pos_profile": pos_profile,
		"dispatcher": user,
		"currency": _profile_currency(pos_profile),
		"max_driver_orders": _get_max_driver_orders(shift.name),
	}


@frappe.whitelist()
def get_open_shift():
	"""Return the current user's open POS Opening Shift for dispatcher use."""
	user = frappe.session.user
	shift = frappe.db.get_value(
		"POS Opening Shift",
		{"user": user, "status": "Open", "docstatus": 1},
		["name", "pos_profile", "period_start_date"],
		as_dict=True,
	)
	if not shift:
		return None
	branch = frappe.db.get_value("POS Profile", shift.pos_profile, "branch") or None
	return {
		"name": shift.name,
		"opening_time": shift.period_start_date,
		"branch": branch,
		"pos_profile": shift.pos_profile,
		"dispatcher": user,
		"currency": _profile_currency(shift.pos_profile),
		"max_driver_orders": _get_max_driver_orders(shift.name),
	}


# ---------------------------------------------------------------------------
# Order additions (supplement invoices) — flag the existing assignment instead of
# surfacing a second, disconnected delivery card.
# ---------------------------------------------------------------------------

# Order-chain helpers live in api/order_chain.py so the dispatcher and the All Orders
# collection screen answer "what is still owed on this order?" the same way.
from ecs_posnext.api.order_chain import (  # noqa: E402
	chain_invoices_with_outstanding,
	chain_outstanding,
	collectible_for_assignment,
	order_chain_root,
)
from ecs_posnext.api.order_chain import _has_live_assignment  # noqa: E402
from ecs_posnext.api.branch_scope import assert_own_branch, own_branches  # noqa: E402


def _assert_own_assignment(assignment):
	"""Only the order's branch, or someone who covers all branches, touches its assignment."""
	order = frappe.db.get_value("Delivery Assignment", assignment, "order_reference")
	_assert_own_orders([order] if order else [])


def _assert_own_orders(orders):
	for name in orders:
		row = frappe.db.get_value("Sales Invoice", name, ["branch", "custom_number_order"], as_dict=True)
		if row:
			assert_own_branch(row.branch, row.custom_number_order or name)


def _branch_filter(asked=None):
	"""Branches a dispatcher list may show: the asked one once checked, else all of the user's.
	None means every branch."""
	own = own_branches()
	if not own:
		return asked or None
	if asked and asked not in own:
		frappe.throw(_("You can only open the orders of your own branch."), frappe.PermissionError)
	return asked or ["in", sorted(own)]


def flag_delivery_addition(parent_invoice, new_rows=None):
	"""Called (from kds.py) when a supplement invoice's items were merged into the
	original order's KDS ticket. If the original order already has a live Delivery
	Assignment (Assigned / Picked Up / Out for Delivery), flag it so the dispatcher
	sees 'Item Added' on the card they're already tracking, instead of a brand-new,
	seemingly-unrelated order. Returns the assignment name if flagged, else None."""
	assignment = frappe.db.get_value(
		"Delivery Assignment",
		{
			"order_reference": parent_invoice,
			"order_doctype": "Sales Invoice",
			"status": ["in", ["Assigned", "Picked Up", "Out for Delivery"]],
			"docstatus": ["!=", 2],
		},
		"name",
	)
	if not assignment:
		return None

	summary = ", ".join(
		f"{row.get('item_name')} x{row.get('qty')}" for row in (new_rows or []) if row.get("item_name")
	)
	updates = {
		"has_pending_addition": 1,
		"last_addition_time": now_datetime(),
		"pending_addition_summary": summary,
	}

	# The driver must collect the addition too. Without this the card keeps showing the
	# ORIGINAL amount, the driver takes only that, and the supplement invoice is left for
	# someone to remember to collect by hand later — which is how additions ended up
	# delivered but unpaid. Recomputed from the chain rather than incremented, so it is
	# idempotent and self-correcting if an addition is cancelled or paid another way.
	da = frappe.db.get_value(
		"Delivery Assignment", assignment, ["payment_mode", "amount_to_collect"], as_dict=True
	)
	if da and da.payment_mode == "Cash (COD)":
		updates["amount_to_collect"] = collectible_for_assignment(parent_invoice, exclude_assignment=assignment)

	frappe.db.set_value("Delivery Assignment", assignment, updates)
	frappe.publish_realtime(
		"dispatch_desk_refresh",
		{"source": "dispatcher", "assignment": assignment, "action": "addition_flagged"},
		after_commit=True,
	)
	return assignment


@frappe.whitelist()
def acknowledge_delivery_addition(assignment):
	"""Dispatcher checks/acknowledges an item addition on an assignment they're already
	tracking — clears the alarm badge."""
	_assert_own_assignment(assignment)
	row = frappe.db.get_value("Delivery Assignment", assignment, "has_pending_addition")
	if row:
		frappe.db.set_value("Delivery Assignment", assignment, "has_pending_addition", 0)
		frappe.publish_realtime(
			"dispatch_desk_refresh",
			{"source": "dispatcher", "assignment": assignment, "action": "addition_acknowledged"},
			after_commit=True,
		)
	return {"has_pending_addition": 0}


@frappe.whitelist()
def get_unassigned_orders(from_date=None, business_day=None):
	"""
	Return Delivery / Talabat Sales Invoices that are submitted and NOT already assigned.
	`from_date` (YYYY-MM-DD) hides older orders — only orders posted on/after it are shown.
	Branch is auto-detected from the current user's open POS Opening Shift → POS Profile.
	All orders are shown regardless of KDS status; kds_status and kds_ready fields indicate
	kitchen readiness so the dispatcher can see orders as soon as they are placed.
	"""
	# Auto-detect branch from the current user's open shift
	branch = None
	user = frappe.session.user
	shift = frappe.db.get_value(
		"POS Opening Shift",
		{"user": user, "status": "Open", "docstatus": 1},
		"pos_profile",
	)
	if shift:
		branch = frappe.db.get_value("POS Profile", shift, "branch") or None

	# Scope to the CURRENT business day by default: unless the caller passed an explicit
	# from_date or asked to show all (business_day=0), use the dispatcher profile's
	# business-day window start (so yesterday's undispatched orders don't linger on the
	# board). bd_start is the precise start for post-filtering.
	scope_bd = True if business_day is None else bool(frappe.utils.cint(business_day))
	bd_start = None
	if not from_date and shift and scope_bd:
		try:
			from ecs_posnext.api.business_day import get_business_day_window

			window = get_business_day_window(shift)
			if window and window.get("start_datetime"):
				bd_start = get_datetime(window.get("start_datetime"))
				from_date = str(window.get("business_date"))
		except Exception:
			bd_start = None

	# An order is "still assigned" only while an assignment holds it: in progress
	# (Assigned / Picked Up / Out for Delivery) or already Delivered. A 'Failed' or
	# 'Returned' assignment releases the order back to the pool, so those must NOT count
	# here — otherwise clicking "Return" on an assignment would never bring the order
	# back to the unassigned board for re-dispatch.
	assigned_refs = frappe.db.sql_list(
		"""
		SELECT order_reference FROM `tabDelivery Assignment`
		WHERE order_doctype = 'Sales Invoice'
		  AND status NOT IN ('Failed', 'Returned')
		  AND docstatus != 2
		"""
	)

	filters = {
		"docstatus": 1,
		"custom_order_type": ["in", ["Delivery", "Talabat"]],
		"is_return": 0,  # a returned order is not a delivery to dispatch
	}
	branch = branch or _branch_filter()
	if branch:
		filters["branch"] = branch
	if assigned_refs:
		filters["name"] = ["not in", assigned_refs]
	# Hide old data: only orders posted on/after the requested date.
	if from_date:
		filters["posting_date"] = [">=", from_date]

	invoices = frappe.get_all(
		"Sales Invoice",
		filters=filters,
		fields=["name", "customer", "customer_name", "outstanding_amount", "grand_total", "custom_so_type",
				"contact_mobile", "shipping_address_name", "customer_address", "territory",
				"custom_number_order", "custom_order_type", "payment_terms_template",
				"custom_payment_type", "custom_unique_talbat_number", "custom_third_party_referance_number",
				"custom_parent_order", "posting_date", "posting_time"],
		order_by="posting_date desc, posting_time desc",
		limit=200,
	)

	# An addition is never its own delivery. Items added to an order are billed on a
	# SEPARATE invoice, but they leave in the same bag on the same trip, so the order's
	# card carries them — amount_to_collect covers the whole chain.
	#
	# Showing the addition as a card of its own charged the customer twice over: the
	# order's card already included the addition (nothing had claimed it yet), and then the
	# addition's own card added it again. A driver seeing an 820 order with a 200 addition
	# read two cards of 1,020 and a total of 2,040.
	#
	# It is hidden while the order it belongs to is somewhere a driver can still take it —
	# on this board, or already out with someone. If the order is gone (delivered long ago,
	# cancelled), the addition stays visible so it is never stranded with no way to deliver.
	# Drop an order returned whole before its additions are matched to it: an addition the
	# customer kept must not stay hidden behind an order that is gone. A partly returned
	# order still has items to deliver, so it stays on the board.
	from ecs_posnext.ecs_posnext.api.kds import _invoice_fully_returned

	returned_originals = {
		name
		for name in set(
			frappe.get_all(
				"Sales Invoice",
				filters={
					"return_against": ["in", [inv["name"] for inv in invoices] or [""]],
					"is_return": 1,
					"docstatus": 1,
				},
				pluck="return_against",
			)
		)
		if _invoice_fully_returned(name)
	}
	invoices = [inv for inv in invoices if inv["name"] not in returned_originals]

	on_board = {inv["name"] for inv in invoices}
	covered_parents = on_board | set(assigned_refs or [])
	if covered_parents:
		invoices = [
			inv
			for inv in invoices
			if not (inv.get("custom_parent_order") and inv["custom_parent_order"] in covered_parents)
		]

	# Precise business-day lower bound: drop orders posted before the window's exact
	# start time (the SQL filter above is date-only, so trim the boundary day here).
	if bd_start:
		invoices = [
			inv for inv in invoices
			if get_datetime(f"{inv['posting_date']} {inv.get('posting_time') or '00:00:00'}") >= bd_start
		]

	if not invoices:
		return []

	invoice_names = [inv["name"] for inv in invoices]

	# Attach the LATEST return-request state per order so the board can disable a card
	# while a return is Pending, or re-enable it (with the reject reason) once Rejected.
	# Approved requests aren't handled here — a submitted credit note already dropped the
	# order above via `returned_originals`.
	# A request may be on an addition of the order: its card is the order's, so it shows there.
	additions = frappe.get_all(
		"Sales Invoice",
		filters={"custom_parent_order": ["in", invoice_names], "docstatus": 1, "is_return": 0},
		fields=["name", "custom_parent_order", "grand_total"],
	)
	card_of = {name: name for name in invoice_names}
	for a in additions:
		card_of.setdefault(a.name, a.custom_parent_order)
	rr_fields = ["sales_invoice", "status", "reason", "creation"]
	if frappe.db.has_column("Delivery Return Request", "reject_reason"):
		rr_fields.append("reject_reason")
	rr_map = {}
	for rr in frappe.get_all(
		"Delivery Return Request",
		filters={"sales_invoice": ["in", list(card_of)]},
		fields=rr_fields,
		order_by="creation asc",
	):
		card = card_of[rr["sales_invoice"]]
		# asc order → last write wins = most recent, except that a Pending one always shows
		if (rr_map.get(card) or {}).get("status") != "Pending" or rr["status"] == "Pending":
			rr_map[card] = rr
	for inv in invoices:
		rr = rr_map.get(inv["name"])
		if rr and rr["status"] not in ("Pending", "Rejected"):
			rr = None
		inv["return_request_status"] = rr["status"] if rr else None
		inv["return_request_reason"] = (rr.get("reason") if rr else None)
		inv["return_reject_reason"] = (rr.get("reject_reason") if rr else None)

	# The card is the whole order: its additions are in the bag, and what came back is not.
	returned = {
		r.return_against: flt(r.total)
		for r in frappe.db.sql(
			"""SELECT return_against, SUM(ABS(grand_total)) AS total FROM `tabSales Invoice`
			WHERE is_return = 1 AND docstatus = 1 AND return_against IN %(names)s
			GROUP BY return_against""",
			{"names": list(card_of)},
			as_dict=True,
		)
	}
	additions_of = {}
	for a in additions:
		if card_of[a.name] != a.name:
			additions_of.setdefault(card_of[a.name], []).append(flt(a.grand_total) - returned.get(a.name, 0))
	for inv in invoices:
		added = additions_of.get(inv["name"], [])
		inv["grand_total"] = flt(inv["grand_total"]) - returned.get(inv["name"], 0) + sum(added)
		if added:
			inv["outstanding_amount"] = collectible_for_assignment(inv["name"])

	# Fetch KDS status for each invoice
	kds_rows = frappe.db.sql(
		"""
		SELECT sales_invoice, status, ready_time, completed_time, expected_ready_time
		FROM `tabKDS Order`
		WHERE sales_invoice IN %(names)s
		  AND status != 'Cancelled'
		""",
		{"names": invoice_names},
		as_dict=True,
	)
	kds_map = {r.sales_invoice: r for r in kds_rows}

	# Fetch items for each invoice
	item_rows = frappe.db.sql(
		"""
		SELECT parent, item_name, SUM(qty) as qty
		FROM `tabSales Invoice Item`
		WHERE parent IN %(names)s
		GROUP BY parent, item_name
		""",
		{"names": invoice_names},
		as_dict=True,
	)
	items_map = {}
	for r in item_rows:
		items_map.setdefault(r.parent, []).append({"item_name": r.item_name, "qty": flt(r.qty)})

	# Enrich each invoice
	for inv in invoices:
		addr_name = inv.get("shipping_address_name") or inv.get("customer_address")
		if addr_name:
			addr = frappe.db.get_value("Address", addr_name, ["address_line1", "city"], as_dict=True)
			inv["delivery_address"] = f"{addr.address_line1 or ''}, {addr.city or ''}" if addr else ""
		else:
			inv["delivery_address"] = ""
		inv.pop("shipping_address_name", None)
		inv.pop("customer_address", None)

		inv["is_cod"] = flt(inv.get("outstanding_amount", 0)) > 0

		kds_row = kds_map.get(inv["name"])
		kds_status = kds_row["status"] if kds_row else None
		inv["kds_status"] = kds_status or "No KDS"
		# Kitchen is done (ready for dispatch) once the KDS order is Ready or Completed,
		# or when there is no KDS order at all (kitchen not tracked for this order).
		inv["kds_ready"] = (kds_status in ("Ready", "Completed")) if kds_status else True

		# Dispatcher waiting timer starts the moment the kitchen finished.
		# Prefer the actual ready_time, then completed_time, then the expected time.
		# Only set once the order is ready; otherwise no timer is shown yet.
		if inv["kds_ready"]:
			if kds_row and kds_row.get("ready_time"):
				inv["kitchen_ready_at"] = str(kds_row["ready_time"])
			elif kds_row and kds_row.get("completed_time"):
				inv["kitchen_ready_at"] = str(kds_row["completed_time"])
			elif kds_row and kds_row.get("expected_ready_time"):
				inv["kitchen_ready_at"] = str(kds_row["expected_ready_time"])
			else:
				# No KDS record — count from when the order was placed
				inv["kitchen_ready_at"] = str(inv["posting_date"]) + " " + str(inv["posting_time"])
		else:
			inv["kitchen_ready_at"] = None

		inv["items"] = items_map.get(inv["name"], [])

	return invoices


@frappe.whitelist()
def get_live_orders(branch=None):
	"""
	Return all 'live' Sales Invoices from today for the given branch.
	An order stays live until it reaches a terminal state:
	  - Delivery/Talabat : terminal when DA status in (Delivered, Returned, Failed)
	  - Dine In/Pickup   : terminal when KDS status = Completed, or no KDS record exists
	Results sorted by: late orders first, then newest first.
	"""
	from frappe.utils import get_datetime

	# Step 1 — fetch today's submitted invoices for all 4 order types
	filters = {
		"docstatus": 1,
		"is_return": 0,
		"status": ["not in", ["Return", "Credit Note Issued"]],
		"posting_date": frappe.utils.today(),
		"custom_order_type": ["in", ["Delivery", "Talabat", "Dine In", "Pickup"]],
	}
	branch = _branch_filter(branch)
	if branch:
		filters["branch"] = branch

	invoices = frappe.get_all(
		"Sales Invoice",
		filters=filters,
		fields=[
			"name", "customer", "customer_name", "grand_total", "outstanding_amount",
			"custom_number_order", "custom_order_type", "contact_mobile",
			"posting_date", "posting_time", "branch", "owner",
		],
		order_by="posting_date desc, posting_time desc",
		limit=500,
	)
	if not invoices:
		return []

	# Fully returned orders (return invoices cover the whole grand total) are not live:
	# they would otherwise show as Ready/late forever. Partial returns stay live.
	returned_rows = frappe.db.sql(
		"""
		SELECT return_against, SUM(ABS(grand_total)) AS returned_total
		FROM `tabSales Invoice`
		WHERE docstatus = 1 AND is_return = 1
		  AND return_against IN %(names)s
		GROUP BY return_against
		""",
		{"names": [inv["name"] for inv in invoices]}, as_dict=True,
	)
	fully_returned = {
		r.return_against for r in returned_rows
		for inv in invoices
		if inv["name"] == r.return_against and flt(r.returned_total) >= flt(inv["grand_total"]) - 0.01
	}
	invoices = [inv for inv in invoices if inv["name"] not in fully_returned]
	if not invoices:
		return []

	invoice_names = [inv["name"] for inv in invoices]

	# Step 2 — 6 batch queries; no N+1

	# Q1: KDS Order status + timing
	kds_rows = frappe.db.sql(
		"""
		SELECT sales_invoice, status AS kds_status,
		       order_time AS kds_order_time, target_minutes, expected_ready_time,
		       has_pending_addition, last_addition_time
		FROM `tabKDS Order`
		WHERE sales_invoice IN %(names)s AND status != 'Cancelled'
		""",
		{"names": invoice_names}, as_dict=True,
	)
	kds_map = {r.sales_invoice: r for r in kds_rows}

	# Q2: KDS Order Items (for detail modal)
	kds_item_rows = frappe.db.sql(
		"""
		SELECT ko.sales_invoice, koi.item_name, koi.qty, koi.kds_station,
		       koi.station_status, koi.is_component, koi.special_notes,
		       koi.removed_ingredients, koi.combo_group_id
		FROM `tabKDS Order Item` koi
		JOIN `tabKDS Order` ko ON ko.name = koi.parent
		WHERE ko.sales_invoice IN %(names)s AND ko.status != 'Cancelled'
		ORDER BY koi.idx ASC
		""",
		{"names": invoice_names}, as_dict=True,
	)
	kds_items_map = {}
	for r in kds_item_rows:
		kds_items_map.setdefault(r.sales_invoice, []).append(r)

	# Q3: Latest non-cancelled Delivery Assignment per invoice
	da_rows = frappe.db.sql(
		"""
		SELECT da.order_reference, da.name AS assignment_name, da.driver,
		       da.status AS da_status, da.payment_mode,
		       da.amount_to_collect, da.amount_collected,
		       da.delivery_address, da.assigned_time,
		       da.has_pending_addition, da.last_addition_time, da.pending_addition_summary
		FROM `tabDelivery Assignment` da
		INNER JOIN (
		    SELECT order_reference, MAX(creation) AS max_creation
		    FROM `tabDelivery Assignment`
		    WHERE order_reference IN %(names)s
		      AND order_doctype = 'Sales Invoice'
		      AND docstatus != 2
		    GROUP BY order_reference
		) latest ON da.order_reference = latest.order_reference
		        AND da.creation = latest.max_creation
		WHERE da.docstatus != 2
		""",
		{"names": invoice_names}, as_dict=True,
	)
	da_map = {r.order_reference: r for r in da_rows}

	# Enrich driver names in one query
	driver_ids = list({r.driver for r in da_rows if r.driver})
	driver_name_map = {}
	if driver_ids:
		driver_rows = frappe.get_all(
			"Driver", filters={"name": ["in", driver_ids]}, fields=["name", "full_name"]
		)
		driver_name_map = {d["name"]: d["full_name"] for d in driver_rows}

	# Q4: Payment rows from Sales Invoice Payment child table
	payment_rows = frappe.db.sql(
		"""
		SELECT parent, mode_of_payment, amount
		FROM `tabSales Invoice Payment`
		WHERE parent IN %(names)s ORDER BY idx ASC
		""",
		{"names": invoice_names}, as_dict=True,
	)
	payment_map = {}
	for r in payment_rows:
		payment_map.setdefault(r.parent, []).append({"mode_of_payment": r.mode_of_payment, "amount": flt(r.amount)})

	# Q5: Invoice item summary
	item_rows = frappe.db.sql(
		"""
		SELECT parent, item_name, SUM(qty) AS qty, custom_selected_components
		FROM `tabSales Invoice Item`
		WHERE parent IN %(names)s
		GROUP BY parent, item_name, custom_selected_components
		ORDER BY parent, MIN(idx)
		""",
		{"names": invoice_names}, as_dict=True,
	)
	items_map = {}
	for r in item_rows:
		# Combos with different picks stay on separate lines so their components can be shown
		items_map.setdefault(r.parent, []).append({
			"item_name": r.item_name,
			"qty": flt(r.qty),
			"custom_selected_components": r.custom_selected_components or "",
		})

	# Q6: Owner full names
	owner_ids = list({inv["owner"] for inv in invoices})
	user_rows = frappe.get_all("User", filters={"name": ["in", owner_ids]}, fields=["name", "full_name"])
	owner_name_map = {u["name"]: u["full_name"] or u["name"] for u in user_rows}

	# Step 3 — terminal filter + enrich
	live = []
	for inv in invoices:
		kds = kds_map.get(inv["name"])
		da  = da_map.get(inv["name"])
		kds_status = kds["kds_status"] if kds else None
		da_status  = da["da_status"]   if da  else None
		is_delivery = inv["custom_order_type"] in ("Delivery", "Talabat")

		# Skip terminal orders
		if is_delivery:
			if da_status in ("Delivered", "Returned", "Failed"):
				continue
		else:
			# Dine In / Pickup: done when KDS Completed or no KDS record
			if kds_status == "Completed" or kds_status is None:
				continue

		posting_dt = str(inv["posting_date"]) + " " + str(inv["posting_time"])

		inv["unified_status"]    = _compute_unified_status(inv["custom_order_type"], kds_status, da_status)
		inv["kds_status"]        = kds_status or "No KDS"
		inv["kds_order_time"]    = str(kds["kds_order_time"])  if kds and kds.get("kds_order_time") else None
		inv["target_minutes"]    = kds["target_minutes"]  if kds else None
		inv["expected_ready_time"] = str(kds["expected_ready_time"]) if kds and kds.get("expected_ready_time") else None
		inv["kds_items"]         = kds_items_map.get(inv["name"], [])
		inv["da_status"]         = da_status
		inv["driver_name"]       = driver_name_map.get(da["driver"]) if da and da.get("driver") else None
		inv["payment_mode"]      = da.get("payment_mode") if da else None
		inv["amount_to_collect"] = flt(da.get("amount_to_collect", 0)) if da else 0
		inv["delivery_address"]  = da.get("delivery_address") if da else None
		inv["is_cod"]            = flt(inv.get("outstanding_amount", 0)) > 0
		inv["payments"]          = payment_map.get(inv["name"], [])
		inv["items"]             = items_map.get(inv["name"], [])
		inv["owner_name"]        = owner_name_map.get(inv["owner"], inv["owner"])
		inv["posting_datetime"]  = posting_dt
		inv["has_pending_addition"] = bool((kds and kds.get("has_pending_addition")) or (da and da.get("has_pending_addition")))
		inv["pending_addition_summary"] = (da.get("pending_addition_summary") if da else None)
		live.append(inv)

	# Step 4 — sort: late orders first, then newest first
	def _is_late(inv):
		ot = inv.get("kds_order_time") or inv.get("posting_datetime")
		if not ot or not inv.get("target_minutes"):
			return False
		try:
			elapsed_min = (now_datetime() - get_datetime(ot)).total_seconds() / 60
			return elapsed_min > inv["target_minutes"]
		except Exception:
			return False

	def _sort_ts(inv):
		try:
			return get_datetime(inv["posting_datetime"]).timestamp()
		except Exception:
			return 0

	live.sort(key=lambda inv: (0 if _is_late(inv) else 1, -_sort_ts(inv)))
	return live


def _compute_unified_status(order_type, kds_status, da_status):
	"""Map order type + KDS + DA statuses to a single frontend display token."""
	if order_type in ("Delivery", "Talabat") and da_status:
		if da_status in ("Returned", "Failed"):      return "da_problem"
		if da_status == "Out for Delivery":           return "da_out"
		if da_status in ("Assigned", "Picked Up"):   return "da_assigned"
	if kds_status == "Completed": return "kds_completed"
	if kds_status == "Ready":     return "kds_ready"
	if kds_status == "Preparing": return "kds_preparing"
	if kds_status == "Pending":   return "kds_pending"
	return "no_kds"


@frappe.whitelist()
def get_available_drivers(branch=None):
	"""
	Return drivers who can still take an order: Active, not Off Duty, matching the
	branch, and still under their capacity (max orders per the shift's POS Profile).

	A driver stays in the list — even while On Delivery — until their capacity is
	full, so the dispatcher can keep loading them up to the limit.
	"""
	filters = {"status": "Active", "dispatch_current_status": ["!=", "Off Duty"]}
	if branch:
		filters["custom_branch"] = branch
	drivers = frappe.get_all(
		"Driver",
		filters=filters,
		fields=["name", "full_name", "cell_number", "dispatch_current_status", "dispatch_active_shift", "custom_branch as branch"],
		order_by="full_name asc",
	)

	# Capacity from the dispatcher's open shift POS Profile
	user = frappe.session.user
	shift = frappe.db.get_value(
		"POS Opening Shift", {"user": user, "status": "Open", "docstatus": 1}, "name"
	)
	max_orders = _get_max_driver_orders(shift)

	# Keep only drivers still under capacity, enriched with their current load
	result = []
	for driver in drivers:
		driver["active_load"] = frappe.db.count(
			"Delivery Assignment",
			{
				"driver": driver["name"],
				"status": ["in", ["Assigned", "Picked Up", "Out for Delivery"]],
				"docstatus": ["!=", 2],
			},
		)
		driver["max_orders"] = max_orders
		if driver["active_load"] < max_orders:
			result.append(driver)
	return result


@frappe.whitelist()
def get_active_assignments(shift=None):
	"""
	Return all non-terminal assignments, optionally filtered by shift.
	Scoped to the current user's branch (auto-detected from their open POS Opening
	Shift → POS Profile) so each branch only sees its own delivery assignments.
	"""
	filters = {
		"status": ["in", ["Assigned", "Picked Up", "Out for Delivery"]],
		"docstatus": ["!=", 2],
	}
	if shift:
		filters["shift"] = shift
	assignments = frappe.get_all(
		"Delivery Assignment",
		filters=filters,
		fields=[
			"name", "driver", "delivery_channel", "order_reference", "customer", "delivery_address",
			"contact_phone", "payment_mode", "amount_to_collect", "amount_collected", "status",
			"creation as assigned_at", "out_for_delivery_time",
			"has_pending_addition", "last_addition_time", "pending_addition_summary",
		],
		order_by="driver asc, creation asc",
	)

	# Restrict to the branch of the current user's open shift. Each assignment is
	# tied to a Sales Invoice (order_reference) that carries the branch.
	branch = None
	user = frappe.session.user
	open_shift = frappe.db.get_value(
		"POS Opening Shift",
		{"user": user, "status": "Open", "docstatus": 1},
		"pos_profile",
	)
	if open_shift:
		branch = frappe.db.get_value("POS Profile", open_shift, "branch") or None

	branch = branch or _branch_filter()
	if branch and assignments:
		ref_names = list({a["order_reference"] for a in assignments if a.get("order_reference")})
		branch_refs = set(
			frappe.get_all(
				"Sales Invoice",
				filters={"name": ["in", ref_names], "branch": branch, "is_return": 0},
				pluck="name",
			)
		) if ref_names else set()
		# Keep branch orders; drop assignments whose invoice belongs to another branch.
		# Assignments with no order_reference are kept (nothing to scope them by).
		assignments = [
			a for a in assignments
			if not a.get("order_reference") or a["order_reference"] in branch_refs
		]

	# Enrich with driver name (Talabat assignments have no internal driver)
	driver_names = {}
	for a in assignments:
		if not a.driver:
			a["driver_name"] = None
			continue
		if a.driver not in driver_names:
			driver_names[a.driver] = frappe.db.get_value("Driver", a.driver, "full_name") or a.driver
		a["driver_name"] = driver_names[a.driver]

	# Enrich with KDS status + the human order number (custom_number_order) per invoice
	invoice_names = [a["order_reference"] for a in assignments if a.get("order_reference")]
	kds_map = {}
	number_order_map = {}
	if invoice_names:
		kds_rows = frappe.db.sql(
			"""SELECT sales_invoice, status FROM `tabKDS Order`
			   WHERE sales_invoice IN %(names)s AND status != 'Cancelled'""",
			{"names": invoice_names}, as_dict=True,
		)
		kds_map = {r.sales_invoice: r.status for r in kds_rows}

		number_order_map = {
			r.name: r
			for r in frappe.get_all(
				"Sales Invoice",
				filters={"name": ["in", invoice_names]},
				fields=["name", "custom_number_order", "customer_name"],
			)
		}

	for a in assignments:
		kds_status = kds_map.get(a.get("order_reference"))
		a["kds_status"] = kds_status or "No KDS"
		# Kitchen is done once the KDS order is Ready or Completed (or no KDS order exists)
		a["kds_ready"] = (kds_status in ("Ready", "Completed")) if kds_status else True
		# Order number + customer name shown on the dispatch board
		inv_row = number_order_map.get(a.get("order_reference"))
		a["custom_number_order"] = inv_row.custom_number_order if inv_row else None
		a["customer_name"] = inv_row.customer_name if inv_row else None

	return assignments


@frappe.whitelist()
def get_pos_payment_modes(shift=None):
	"""
	Return the mode-of-payment options for the dispatcher's POS Profile so the
	collect screen can offer more than cash and support split payment.
	"""
	user = frappe.session.user
	if not shift:
		shift = frappe.db.get_value(
			"POS Opening Shift", {"user": user, "status": "Open", "docstatus": 1}, "name"
		)
	pos_profile = frappe.db.get_value("POS Opening Shift", shift, "pos_profile") if shift else None

	modes = []
	if pos_profile:
		rows = frappe.get_all(
			"POS Payment Method",
			filters={"parent": pos_profile},
			fields=["mode_of_payment"],
			order_by="idx asc",
		)
		for r in rows:
			mtype = frappe.get_cached_value("Mode of Payment", r.mode_of_payment, "type")
			modes.append({"mode_of_payment": r.mode_of_payment, "type": mtype})

	if not modes:
		modes = [{"mode_of_payment": "Cash", "type": "Cash"}]
	return modes


@frappe.whitelist()
def update_assignment_status(assignment, status, amount_collected=None, payments=None):
	"""
	Update a Delivery Assignment status from the dispatcher desk.

	payments: optional JSON list of {mode_of_payment, amount} — lets the dispatcher
	collect a COD invoice across one or more payment modes (cash, card, …). When
	provided it takes precedence over amount_collected.
	"""
	_assert_own_assignment(assignment)
	import json

	if isinstance(payments, str):
		payments = json.loads(payments) if payments else None
	if payments:
		payments = [p for p in payments if flt(p.get("amount")) > 0]

	doc = frappe.get_doc("Delivery Assignment", assignment)
	if doc.status in ("Delivered", "Returned", "Failed"):
		frappe.throw(_("Assignment {0} is already in a terminal state.").format(assignment))
	doc.status = status
	if payments:
		doc.amount_collected = sum(flt(p.get("amount")) for p in payments)
	elif amount_collected is not None:
		doc.amount_collected = flt(amount_collected)
	doc.save(ignore_permissions=True)

	# Create Payment Entry(ies) immediately when COD delivery is collected
	if status == "Delivered" and doc.payment_mode == "Cash (COD)" and doc.order_reference:
		_create_cod_payment_entries(doc, payments)

	return {"status": doc.status}


@frappe.whitelist()
def mark_delivery_failed(assignment, reason=""):
	"""
	Mark a Delivery Assignment as Failed and record the reason.
	The linked Sales Invoice will appear in Need My Action for cancellation.
	"""
	_assert_own_assignment(assignment)
	doc = frappe.get_doc("Delivery Assignment", assignment)
	if doc.status in ("Delivered", "Returned", "Failed"):
		frappe.throw(_("Assignment {0} is already in a terminal state.").format(assignment))
	doc.status = "Failed"
	doc.delivery_notes = reason or doc.delivery_notes
	doc.save(ignore_permissions=True)
	return {"status": "Failed", "order_reference": doc.order_reference}


@frappe.whitelist()
def return_to_unassigned(assignment, reason=""):
	"""
	Send an order back to Unassigned so it can be reassigned to a different driver.

	This is distinct from:
	- mark_delivery_failed: the delivery attempt itself actually failed.
	- Delivery Return Request: a problem with the order requiring a normal return.

	Use this when the assigned driver has a problem (unavailable, vehicle issue, etc.)
	and the order itself is still fine to deliver — it just needs a different driver.
	Cancels the current Delivery Assignment so the order reappears on the unassigned
	board with no live assignment against it.
	"""
	_assert_own_assignment(assignment)
	doc = frappe.get_doc("Delivery Assignment", assignment)
	if doc.status in ("Delivered", "Returned", "Failed"):
		frappe.throw(_("Assignment {0} is already in a terminal state.").format(assignment))
	doc.delivery_notes = reason or doc.delivery_notes
	doc.flags.ignore_permissions = True

	# Release the order by putting the assignment in a state the board treats as over.
	# Assignments are created as drafts and never submitted — every one of the ~17k in the
	# system sits at docstatus 0 — so cancelling was impossible and this action always
	# failed: cancel() rejects a draft, and it takes no arguments either. "Returned" is
	# what get_unassigned_orders already reads as "this assignment no longer holds the
	# order", and the reason stays on the record instead of the row disappearing.
	if doc.docstatus == 1:
		doc.save(ignore_permissions=True)
		doc.cancel()
	else:
		doc.status = "Returned"
		doc.save(ignore_permissions=True)

	from ecs_posnext.api.business_day import log_pos_event

	log_pos_event(
		action="Override",
		reference_doctype="Delivery Assignment",
		reference_name=doc.name,
		old_value=doc.driver,
		new_value="Unassigned",
		reason=_("Returned to unassigned: {0}").format(reason or _("no reason given")),
	)
	frappe.publish_realtime("dispatch_desk_refresh", {"shift": doc.shift})
	return {"status": "Unassigned", "order_reference": doc.order_reference}


@frappe.whitelist()
def cancel_failed_delivery_order(assignment):
	"""
	Cancel the Sales Invoice linked to a Failed delivery assignment.
	Called from Need My Action after the dispatcher reviews the failure.
	"""
	_assert_own_assignment(assignment)
	doc = frappe.get_doc("Delivery Assignment", assignment)
	if doc.status != "Failed":
		frappe.throw(_("Only Failed assignments can be cancelled this way."))
	if not doc.order_reference:
		frappe.throw(_("No Sales Invoice linked to assignment {0}.").format(assignment))

	inv = frappe.get_doc("Sales Invoice", doc.order_reference)
	if inv.docstatus == 2:
		frappe.throw(_("Invoice {0} is already cancelled.").format(doc.order_reference))
	if inv.docstatus == 1:
		inv.cancel()

	frappe.db.set_value("Delivery Assignment", assignment, "status", "Returned")
	return {"cancelled": doc.order_reference}


@frappe.whitelist()
def get_failed_delivery_orders():
	"""
	Return Failed delivery assignments with their invoice details for Need My Action.
	Only returns assignments whose invoice is not yet cancelled.
	"""
	# Branch must be resolved the SAME way as the rest of the dispatcher desk — from the
	# current user's open POS Opening Shift → POS Profile → branch. Using Employee.branch
	# here (as before) silently hid Failed orders whenever the dispatcher's Employee branch
	# differed from the branch they are actually operating (e.g. Employee=Smouha but the
	# open shift's profile is Miami), and showed ALL branches when Employee.branch was empty.
	user = frappe.session.user
	# Call Center Managers / Deputies oversee every branch and usually have no open
	# dispatcher shift — give them (and System Managers) unscoped, all-branch visibility.
	overseer = bool(
		{"Call center manager", "Deputy Call Center Manager", "System Manager"} & set(frappe.get_roles(user))
	)
	if overseer:
		branch = ""
	else:
		open_shift = frappe.db.get_value(
			"POS Opening Shift",
			{"user": user, "status": "Open", "docstatus": 1},
			"pos_profile",
		)
		branch = (frappe.db.get_value("POS Profile", open_shift, "branch") if open_shift else "") or ""

	assignments = frappe.db.sql("""
		SELECT
			da.name,
			da.order_reference,
			da.customer,
			da.delivery_address,
			da.delivery_notes,
			da.driver,
			da.shift,
			da.assigned_time,
			da.modified_by AS marked_failed_by,
			da.modified AS marked_failed_at,
			si.grand_total,
			si.custom_order_type,
			si.custom_number_order,
			si.posting_date,
			si.posting_time,
			si.branch,
			si.pos_profile,
			si.posa_pos_opening_shift AS pos_opening_shift,
			si.currency
		FROM `tabDelivery Assignment` da
		INNER JOIN `tabSales Invoice` si ON si.name = da.order_reference
		WHERE da.status = 'Failed'
		  AND da.docstatus != 2
		  AND si.docstatus = 1
		  {branch_cond}
		ORDER BY da.assigned_time DESC
	""".format(
		branch_cond="AND si.branch = %(branch)s" if branch else ""
	), {"branch": branch} if branch else {}, as_dict=True)

	return assignments


@frappe.whitelist()
def mark_assignment_returned(assignment):
	"""Mark a Failed Delivery Assignment as Returned after the invoice has been cancelled."""
	_assert_own_assignment(assignment)
	frappe.db.set_value("Delivery Assignment", assignment, "status", "Returned")
	return {"status": "Returned"}


@frappe.whitelist()
def record_driver_charge(assignment, amount, notes=""):
	"""Record a charge against the driver for a failed delivery."""
	_assert_own_assignment(assignment)
	frappe.db.set_value("Delivery Assignment", assignment, {
		"driver_charge_amount": flt(amount),
		"driver_charge_notes": notes or "",
	})
	return {"charged": flt(amount)}


def _stamp_pos_links(pe, opening_shift):
	"""Stamp the POS Business Day / Cashier Shift links on a Payment Entry, resolved from
	its POS Opening Shift, so COD collections are linkable/filterable directly."""
	if not opening_shift:
		return
	cs = frappe.db.get_value(
		"POS Cashier Shift", {"pos_opening_shift": opening_shift},
		["name", "pos_business_day"], as_dict=True,
	)
	if not cs:
		return
	if pe.meta.has_field("custom_pos_cashier_shift"):
		pe.custom_pos_cashier_shift = cs.name
	if pe.meta.has_field("custom_pos_business_day"):
		pe.custom_pos_business_day = cs.pos_business_day


def _resolve_shift_for_invoice(assignment_doc):
	"""Return the POS Opening Shift name to stamp on the Payment Entry.

	The collection belongs to the user who is collecting — the one sending this
	request — so the cash lands in their own open drawer. Neither the dispatch-time
	shift on the Delivery Assignment nor the invoice's shift is used: either may belong
	to someone else (the dispatcher who assigned the order, the Call Center agent who
	took it) or already be counted and closed.

	Returns None when the collecting user has no open shift; the caller refuses then.
	"""
	from ecs_posnext.api.cashier_shift import is_opening_shift_open

	user = frappe.session.user
	for name in frappe.get_all(
		"POS Opening Shift",
		filters={"user": user, "status": "Open", "docstatus": 1},
		order_by="period_start_date desc",
		pluck="name",
	):
		if is_opening_shift_open(name):
			return name
	return None


def _assert_collects_own_branch(assignment_doc, shift):
	"""The collection is booked without a Payment Entry permission, so the shift it lands in
	must belong to the order's branch. A shift with no branch (Call Center) sees them all."""
	profile = frappe.db.get_value("POS Opening Shift", shift, "pos_profile")
	branch = frappe.db.get_value("POS Profile", profile, "branch") if profile else None
	order_branch = frappe.db.get_value("Sales Invoice", assignment_doc.order_reference, "branch")
	if branch and order_branch and branch != order_branch:
		frappe.throw(
			_("Order {0} belongs to {1}. Only that branch can collect it.").format(
				assignment_doc.order_reference, order_branch
			)
		)


@contextmanager
def _booked_by_system():
	"""Book a collection for a branch manager who has no Payment Entry permission.

	ERPNext checks the user's own permission on Payment Entry and Customer inside
	get_payment_entry() and again on save, with no way to skip it. Only the user name is
	switched, never the session itself, and it is always switched back."""
	user = frappe.session.user
	frappe.session.user = "Administrator"
	frappe.local.user_perms = None
	try:
		yield user
	finally:
		frappe.session.user = user
		frappe.local.user_perms = None


def _save_collection(pe):
	"""Insert and submit a collection, kept in the name of the user who collected it."""
	with _booked_by_system() as user:
		pe.insert(ignore_permissions=True)
		pe.submit()
	frappe.db.set_value(
		"Payment Entry", pe.name, {"owner": user, "modified_by": user}, update_modified=False
	)


def _create_cod_payment_entries(assignment_doc, payments=None):
	"""
	Create Payment Entry(ies) for a COD delivery so they appear in POS Closing Shift
	payment reconciliation (filtered by reference_no = shift name).

	payments: optional list of {mode_of_payment, amount}. When omitted, a single
	cash Payment Entry is created (legacy behaviour). Multiple entries — one per
	mode of payment — support split payment on a single invoice.
	"""
	if not assignment_doc.order_reference:
		frappe.throw(_("Cannot create payment entry: Delivery Assignment {0} has no linked Sales Invoice.").format(
			assignment_doc.name
		))

	# Resolve shift — mandatory for the PE to appear in POS Closing Shift
	shift = _resolve_shift_for_invoice(assignment_doc)
	if not shift:
		# Never fall back to another user's or a closed shift: cash booked there is lost
		# to every reconciliation. Refuse instead, so the collector opens a drawer first.
		frappe.throw(_(
			"Cannot record COD payment for {0}: you have no OPEN POS Opening Shift. Open "
			"your shift and retry — the collection lands in the drawer of the user "
			"collecting it."
		).format(assignment_doc.name))

	_assert_collects_own_branch(assignment_doc, shift)

	# Save shift back onto the assignment if it was missing
	if not assignment_doc.shift:
		frappe.db.set_value("Delivery Assignment", assignment_doc.name, "shift", shift)

	# Settle what THIS assignment was sent to collect. For the order's own assignment that
	# is the whole chain — the original AND its additions, which allocating only against
	# order_reference used to leave outstanding even though the driver had the money in
	# hand. An addition that went out on its own card settles only itself, so the two
	# assignments never collect the same money twice.
	reference = assignment_doc.order_reference
	if order_chain_root(reference) == reference:
		targets = [
			t
			for t in chain_invoices_with_outstanding(reference)
			if t.name == reference or not _has_live_assignment(t.name, assignment_doc.name)
		]
	else:
		own = flt(frappe.db.get_value("Sales Invoice", reference, "outstanding_amount"))
		targets = [frappe._dict({"name": reference, "outstanding": own})] if own > 0 else []
	if not targets:
		return
	outstanding = flt(sum(t.outstanding for t in targets))

	pos_profile = frappe.db.get_value("POS Opening Shift", shift, "pos_profile")
	company = frappe.db.get_value("Sales Invoice", assignment_doc.order_reference, "company")
	settings = frappe.get_single("Dispatch Settings")

	# Build the list of (mode, amount) splits
	if payments:
		if any(flt(p.get("amount")) > 0 and not p.get("mode_of_payment") for p in payments):
			frappe.throw(_("Choose how the amount was collected."))
		splits = [
			{"mode_of_payment": p.get("mode_of_payment"),
			 "amount": flt(p.get("amount"))}
			for p in payments if flt(p.get("amount")) > 0
		]
	else:
		collected = flt(assignment_doc.amount_collected or assignment_doc.amount_to_collect)
		splits = [{"mode_of_payment": _resolve_cash_mode(pos_profile), "amount": collected}]

	if not splits or sum(s["amount"] for s in splits) <= 0:
		frappe.throw(_("Collected amount is zero for {0}.").format(assignment_doc.name))

	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	# Oldest invoice first, so the original order is cleared before its additions.
	unpaid = {t.name: t.outstanding for t in targets}
	chain_order = [t.name for t in targets]

	for split in splits:
		mode_of_payment = split["mode_of_payment"]
		amount = split["amount"]

		paid_to = _resolve_cash_account(mode_of_payment, company) or settings.driver_cash_clearing_account
		if not paid_to:
			frappe.throw(_(
				"Cannot create payment entry for {0}: no GL account found "
				"(POS Profile: {1}, Mode of Payment: {2}). "
				"Configure an account for this Mode of Payment or a clearing account in Dispatch Settings."
			).format(assignment_doc.name, pos_profile, mode_of_payment))

		# Spread this split across the chain; any excess stays unallocated, as before.
		allocations = []
		left = flt(amount)
		for inv_name in chain_order:
			if left <= 0:
				break
			available = flt(unpaid.get(inv_name))
			if available <= 0:
				continue
			take = min(left, available)
			allocations.append((inv_name, take))
			unpaid[inv_name] = available - take
			left -= take

		anchor = allocations[0][0] if allocations else chain_order[0]
		with _booked_by_system():
			pe = get_payment_entry("Sales Invoice", anchor)
		pe.mode_of_payment = mode_of_payment
		pe.paid_to = paid_to
		pe.paid_amount = amount
		pe.received_amount = amount
		pe.set("references", [])
		for inv_name, alloc in allocations:
			pe.append("references", {
				"reference_doctype": "Sales Invoice",
				"reference_name": inv_name,
				"allocated_amount": alloc,
			})
		# reference_no = shift name → picked up by get_payments_entries() in POS Closing Shift
		pe.reference_no = shift
		pe.reference_date = frappe.utils.today()
		settles = ", ".join(n for n, _a in allocations)
		# ERPNext regenerates remarks on validate unless custom_remarks is set, which would
		# drop the record of which invoices of the chain this collection settled.
		pe.custom_remarks = 1
		pe.remarks = _("COD Collection — Delivery Assignment {0}, Driver {1}, {2} — settles {3}").format(
			assignment_doc.name, assignment_doc.driver or _("Talabat"), mode_of_payment, settles or anchor
		)
		_stamp_pos_links(pe, shift)
		_save_collection(pe)


def _resolve_cash_mode(pos_profile):
	"""Return the Cash mode of payment for a POS Profile."""
	if pos_profile:
		# Custom field shortcut
		cash_mode = frappe.db.get_value("POS Profile", pos_profile, "posa_cash_mode_of_payment")
		if cash_mode:
			return cash_mode
		# Walk payment methods
		for p in frappe.get_all("POS Payment Method", filters={"parent": pos_profile}, fields=["mode_of_payment"]):
			if frappe.get_cached_value("Mode of Payment", p.mode_of_payment, "type") == "Cash":
				return p.mode_of_payment
	return "Cash"


def _resolve_cash_account(mode_of_payment, company):
	"""Return the GL account for a cash mode of payment in the given company."""
	return frappe.db.get_value(
		"Mode of Payment Account",
		{"parent": mode_of_payment, "company": company},
		"default_account",
	)


def _get_max_driver_orders(shift):
	"""Max concurrent orders a driver may carry, configured on the shift's POS Profile."""
	max_orders = None
	if shift:
		pos_profile = frappe.db.get_value("POS Opening Shift", shift, "pos_profile")
		if pos_profile:
			max_orders = frappe.db.get_value("POS Profile", pos_profile, "custom_max_driver_orders")
	return int(max_orders) if max_orders and int(max_orders) > 0 else 2


def _driver_active_load(driver):
	"""Count a driver's non-terminal assignments across all shifts."""
	return frappe.db.count(
		"Delivery Assignment",
		{
			"driver": driver,
			"status": ["in", ["Assigned", "Picked Up", "Out for Delivery"]],
			"docstatus": ["!=", 2],
		},
	)


def _assert_dispatchable(orders):
	"""Refuse an order that must not leave: the board may be showing an older picture."""
	from ecs_posnext.ecs_posnext.api.kds import _invoice_fully_returned

	if len(set(orders)) != len(orders):
		frappe.throw(_("The same order was sent twice."))
	for name in orders:
		# Locked until this request ends, so two dispatchers cannot take the same order
		inv = frappe.db.get_value(
			"Sales Invoice", name, ["docstatus", "is_return", "custom_number_order"], as_dict=True, for_update=True
		)
		number = (inv and inv.custom_number_order) or name
		if not inv or inv.docstatus != 1 or inv.is_return:
			frappe.throw(_("Order {0} is no longer valid. Refresh the screen.").format(number))
		if frappe.db.exists(
			"Delivery Assignment",
			{
				"order_reference": name,
				"order_doctype": "Sales Invoice",
				"status": ["not in", ["Failed", "Returned"]],
				"docstatus": ["!=", 2],
			},
		):
			frappe.throw(_("Order {0} has already been assigned. Refresh the screen.").format(number))
		if _invoice_fully_returned(name):
			frappe.throw(_("Order {0} has already been returned.").format(number))
		chain = [name] + frappe.get_all(
			"Sales Invoice", filters={"custom_parent_order": name, "docstatus": 1, "is_return": 0}, pluck="name"
		)
		if frappe.db.exists("Delivery Return Request", {"sales_invoice": ["in", chain], "status": "Pending"}):
			frappe.throw(_("Order {0} is waiting for the Call Center to decide its return request.").format(number))


@frappe.whitelist()
def create_assignments(driver, orders, shift=None):
	"""
	Bulk-create Delivery Assignments.
	orders: JSON list of Sales Invoice names.
	shift: optional POS Opening Shift name; auto-detected from current user if omitted.
	"""
	import json

	if isinstance(orders, str):
		orders = json.loads(orders)

	_assert_own_orders(orders)
	_assert_dispatchable(orders)

	# Auto-detect shift if not provided
	if not shift:
		user = frappe.session.user
		open_shift = frappe.db.get_value(
			"POS Opening Shift",
			{"user": user, "status": "Open", "docstatus": 1},
			"name",
		)
		shift = open_shift or ""

	# Enforce the per-driver order cap (configurable on the POS Profile)
	max_orders = _get_max_driver_orders(shift)
	current_load = _driver_active_load(driver)
	if current_load + len(orders) > max_orders:
		driver_name = frappe.db.get_value("Driver", driver, "full_name") or driver
		frappe.throw(
			_("{0} already has {1} active order(s); the limit is {2}. Cannot assign {3} more.").format(
				driver_name, current_load, max_orders, len(orders)
			)
		)

	settings = frappe.get_single("Dispatch Settings")
	created = []

	for invoice_name in orders:
		inv = frappe.get_doc("Sales Invoice", invoice_name)
		# Includes additions made before dispatch, minus any already on their own card.
		chain_out = collectible_for_assignment(invoice_name)
		is_cod = chain_out > 0
		da = frappe.get_doc(
			{
				"doctype": "Delivery Assignment",
				"shift": shift,
				"driver": driver,
				"order_doctype": "Sales Invoice",
				"order_reference": invoice_name,
				"payment_mode": "Cash (COD)" if is_cod else "Prepaid",
				"amount_to_collect": chain_out if is_cod else 0,
				"status": "Assigned",
			}
		)
		da.insert(ignore_permissions=True)
		created.append(da.name)

	# Driver stays "Available" until they physically leave (Out for Delivery)
	# Status is updated to "On Delivery" when update_assignment_status sets "Out for Delivery"

	frappe.publish_realtime("dispatch_desk_refresh", {"shift": shift})
	return created


@frappe.whitelist()
def handover_to_talabat(orders, shift=None):
	"""
	Hand Talabat orders over to the Talabat platform's own driver.

	Creates a driverless Delivery Assignment on the 'Talabat' channel, straight to
	'Out for Delivery', so the order leaves the unassigned board and is tracked as
	"with Talabat driver" until the dispatcher confirms the customer received it
	(marking it Delivered). Talabat is prepaid — nothing to collect, no driver touched.
	"""
	import json

	if isinstance(orders, str):
		orders = json.loads(orders)

	_assert_own_orders(orders)
	_assert_dispatchable(orders)

	if not shift:
		user = frappe.session.user
		shift = frappe.db.get_value(
			"POS Opening Shift",
			{"user": user, "status": "Open", "docstatus": 1},
			"name",
		) or ""

	created = []
	for invoice_name in orders:
		# Cash Talabat orders: dispatcher collects from the Talabat driver on return.
		# Prepaid Talabat orders: nothing to collect — just confirm receipt.
		outstanding = collectible_for_assignment(invoice_name)
		is_cod = outstanding > 0
		da = frappe.get_doc(
			{
				"doctype": "Delivery Assignment",
				"shift": shift,
				"delivery_channel": "Talabat",
				"order_doctype": "Sales Invoice",
				"order_reference": invoice_name,
				"payment_mode": "Cash (COD)" if is_cod else "Prepaid",
				"amount_to_collect": outstanding if is_cod else 0,
				"status": "Out for Delivery",
			}
		)
		da.insert(ignore_permissions=True)
		created.append(da.name)

	frappe.publish_realtime("dispatch_desk_refresh", {"shift": shift})
	return created


@frappe.whitelist()
def deliver_talabat(order, payments=None, shift=None):
	"""
	Deliver a Talabat order in a single step — no assign, no tracking.

	Paid orders are marked Delivered immediately. Unpaid (cash) orders record the
	collected payment(s) first, then deliver. The driverless Talabat assignment is
	created and finalised within the same request, so it never lingers in an
	'Out for Delivery' / assigned state.
	"""
	if not payments and collectible_for_assignment(order) > 0:
		frappe.throw(_("Order {0} is not fully paid. Collect the amount first.").format(order))
	names = handover_to_talabat([order], shift)
	da_name = names[0]
	update_assignment_status(da_name, "Delivered", payments=payments)
	return {"assignment": da_name, "status": "Delivered"}


# ---------------------------------------------------------------------------
# Shift close + accounting
# ---------------------------------------------------------------------------

@frappe.whitelist()
def close_dispatch_shift(shift_name, force_close=False):
	"""Finalize COD accounting for all delivery assignments under this POS Opening Shift."""
	# 1. Validate all assignments are in a terminal state
	pending_list = frappe.get_all(
		"Delivery Assignment",
		filters={
			"shift": shift_name,
			"status": ["in", ["Assigned", "Picked Up", "Out for Delivery"]],
			"docstatus": ["!=", 2],
		},
		fields=["name", "order_reference", "status"],
	)
	if pending_list:
		if not force_close:
			names = ", ".join(f"{p.name} ({p.status})" for p in pending_list[:5])
			frappe.throw(
				_("Cannot close shift — {0} assignment(s) still in progress: {1}. "
				  "Use 'Return' on each or force-close.").format(len(pending_list), names)
			)
		# Force-close: mark all pending as Returned
		for p in pending_list:
			frappe.db.set_value("Delivery Assignment", p.name, {
				"status": "Returned",
				"amount_collected": 0,
			})

	settings = frappe.get_single("Dispatch Settings")

	# 2. Compute summary
	assignments = frappe.get_all(
		"Delivery Assignment",
		filters={"shift": shift_name, "docstatus": ["!=", 2]},
		fields=["name", "status", "payment_mode", "amount_to_collect", "amount_collected", "order_reference"],
	)

	total = len(assignments)
	delivered = [a for a in assignments if a.status == "Delivered"]
	returned = [a for a in assignments if a.status == "Returned"]
	failed = [a for a in assignments if a.status == "Failed"]

	cash_expected = sum(
		flt(a.amount_to_collect)
		for a in delivered
		if a.payment_mode == "Cash (COD)"
	)
	cash_collected = sum(
		flt(a.amount_collected)
		for a in delivered
		if a.payment_mode == "Cash (COD)"
	)
	cash_difference = flt(cash_collected - cash_expected, 2)

	if not settings.allow_collection_mismatch and cash_difference != 0:
		frappe.throw(
			_("Cash difference of {0} detected. Set 'Allow Collection Mismatch' to proceed.").format(
				cash_difference
			)
		)

	company = frappe.db.get_single_value("Global Defaults", "default_company")

	# 3. Create Payment Entries for delivered COD Sales Invoices (only those not yet settled)
	if settings.auto_create_payment_entry:
		from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

		shift_pos_profile = frappe.db.get_value("POS Opening Shift", shift_name, "pos_profile")

		for da in delivered:
			if da.payment_mode != "Cash (COD)" or not da.order_reference:
				continue
			# Skip if the Sales Invoice is already fully settled (PE was created on collect)
			outstanding = flt(frappe.db.get_value("Sales Invoice", da.order_reference, "outstanding_amount"))
			if outstanding <= 0:
				continue
			try:
				da_company = frappe.db.get_value("Sales Invoice", da.order_reference, "company")
				mode_of_payment = _resolve_cash_mode(shift_pos_profile)
				paid_to = _resolve_cash_account(mode_of_payment, da_company) or settings.driver_cash_clearing_account
				if not paid_to:
					continue
				with _booked_by_system():
					pe = get_payment_entry("Sales Invoice", da.order_reference)
				pe.mode_of_payment = mode_of_payment
				pe.paid_to = paid_to
				pe.paid_amount = flt(da.amount_collected or da.amount_to_collect)
				pe.received_amount = pe.paid_amount
				pe.reference_no = shift_name
				pe.reference_date = frappe.utils.today()
				pe.remarks = _("COD Collection — Delivery Assignment {0}").format(da.name)
				_stamp_pos_links(pe, shift_name)
				_save_collection(pe)
			except Exception as e:
				frappe.log_error(
					f"PE creation failed for DA {da.name}: {e}",
					"Dispatch Close Shift",
				)

	# 4. Short/Over Journal Entry
	if cash_difference != 0 and settings.cash_short_over_account and settings.driver_cash_clearing_account:
		je_diff = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"voucher_type": "Journal Entry",
				"posting_date": frappe.utils.today(),
				"company": company,
				"remark": _("Cash short/over for POS Shift {0}").format(shift_name),
				"accounts": _build_diff_je_lines(
					cash_difference,
					settings.cash_short_over_account,
					settings.driver_cash_clearing_account,
					company,
				),
			}
		)
		je_diff.insert(ignore_permissions=True)
		je_diff.submit()

	# 5. Handover Journal Entry
	if cash_collected and settings.default_cash_in_hand_account and settings.driver_cash_clearing_account:
		je_handover = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"voucher_type": "Cash Entry",
				"posting_date": frappe.utils.today(),
				"company": company,
				"remark": _("Cash handover for POS Shift {0}").format(shift_name),
				"accounts": [
					{
						"account": settings.default_cash_in_hand_account,
						"debit_in_account_currency": flt(cash_collected),
						"credit_in_account_currency": 0,
						"cost_center": frappe.db.get_single_value("Global Defaults", "default_cost_center"),
					},
					{
						"account": settings.driver_cash_clearing_account,
						"debit_in_account_currency": 0,
						"credit_in_account_currency": flt(cash_collected),
						"cost_center": frappe.db.get_single_value("Global Defaults", "default_cost_center"),
					},
				],
			}
		)
		je_handover.insert(ignore_permissions=True)
		je_handover.submit()

	frappe.publish_realtime("dispatch_desk_refresh", {"shift": shift_name})
	return {
		"status": "Closed",
		"total_assignments": total,
		"delivered_count": len(delivered),
		"returned_count": len(returned),
		"failed_count": len(failed),
		"cash_expected": flt(cash_expected, 2),
		"cash_collected": flt(cash_collected, 2),
		"cash_difference": flt(cash_difference, 2),
	}


def _build_diff_je_lines(cash_difference, short_over_account, clearing_account, company):
	"""Build JE account lines for short/over posting."""
	cost_center = frappe.db.get_single_value("Global Defaults", "default_cost_center")
	if cash_difference > 0:
		# Over: collected more than expected → Dr Clearing / Cr Short-Over (income)
		return [
			{"account": clearing_account, "debit_in_account_currency": flt(cash_difference), "credit_in_account_currency": 0, "cost_center": cost_center},
			{"account": short_over_account, "debit_in_account_currency": 0, "credit_in_account_currency": flt(cash_difference), "cost_center": cost_center},
		]
	else:
		# Short: collected less than expected → Dr Short-Over (expense) / Cr Clearing
		amt = abs(cash_difference)
		return [
			{"account": short_over_account, "debit_in_account_currency": flt(amt), "credit_in_account_currency": 0, "cost_center": cost_center},
			{"account": clearing_account, "debit_in_account_currency": 0, "credit_in_account_currency": flt(amt), "cost_center": cost_center},
		]
