# Copyright (c) 2026, ECS and contributors
# For license information, please see license.txt
"""Cashier-shift layer for the POS Business Day system (additive / layered).

The live POS keeps creating `POS Opening Shift` / `POS Closing Shift`. This module
mirrors an opening shift into a `POS Cashier Shift` attached to a `POS Business Day`,
and drives the blind `POS Cashier Shift Closing` (single Expected Cash + shortage/overage).
Cash figures are derived by REUSING the mature reconciliation helpers in
`pos_closing_shift.py` — nothing is re-implemented from scratch.
"""

import frappe
from frappe import _
from frappe.utils import flt, now_datetime

from ecs_posnext.api.business_day import collected_on_original, is_business_day_enabled, log_pos_event
from ecs_posnext.pos_next.doctype.pos_business_day.pos_business_day import get_or_create_for
from ecs_posnext.pos_next.doctype.pos_closing_shift.pos_closing_shift import (
	_get_cash_mode_of_payment,
	get_base_value,
	get_payments_entries,
	get_pos_invoices,
)

_cash_type_cache = {}


def _is_cash_mode(mode):
	if not mode:
		return False
	if mode not in _cash_type_cache:
		_cash_type_cache[mode] = frappe.db.get_value("Mode of Payment", mode, "type") == "Cash"
	return _cash_type_cache[mode]


# ----------------------------------------------------------------------------
# Opening: mirror POS Opening Shift -> POS Cashier Shift + attach Business Day
# ----------------------------------------------------------------------------
def sync_cashier_shift_on_opening(opening_shift, method=None):
	"""doc_event hook on POS Opening Shift.on_submit."""
	if not is_business_day_enabled(opening_shift.pos_profile):
		return
	if frappe.db.exists("POS Cashier Shift", {"pos_opening_shift": opening_shift.name}):
		return

	bday = get_or_create_for(
		opening_shift.pos_profile,
		at_datetime=opening_shift.period_start_date,
		company=opening_shift.company,
		opened_by=opening_shift.user,
	)

	employee = frappe.db.get_value("Employee", {"user_id": opening_shift.user}, "name")
	opening_cash = _opening_cash_amount(opening_shift.name)

	shift = frappe.get_doc(
		{
			"doctype": "POS Cashier Shift",
			"pos_opening_shift": opening_shift.name,
			"pos_business_day": bday.name,
			"pos_profile": opening_shift.pos_profile,
			"company": opening_shift.company,
			"cashier_user": opening_shift.user,
			"employee": employee,
			"opening_datetime": opening_shift.period_start_date,
			"opening_cash": opening_cash,
			"status": "Open",
		}
	)
	shift.flags.ignore_permissions = True
	shift.insert(ignore_permissions=True)

	bday.refresh_summary(save=True)
	log_pos_event(
		action="Opening Shift",
		reference_doctype="POS Cashier Shift",
		reference_name=shift.name,
		pos_profile=opening_shift.pos_profile,
		pos_business_day=bday.name,
		new_value="Open",
	)
	return shift.name


def void_cashier_shift_on_opening_cancel(opening_shift, method=None):
	"""doc_event hook on POS Opening Shift.on_cancel.

	If the underlying opening shift is cancelled, its mirrored POS Cashier Shift must
	not be left dangling as "Open" — it would block its POS Business Day from ever
	closing (and can't be closed itself, since a closing can't link a cancelled doc).
	"""
	shift = frappe.db.get_value(
		"POS Cashier Shift", {"pos_opening_shift": opening_shift.name}, ["name", "status", "pos_business_day"], as_dict=True
	)
	if not shift or shift.status == "Cancelled":
		return

	frappe.db.set_value("POS Cashier Shift", shift.name, "status", "Cancelled")
	log_pos_event(
		action="Override",
		reference_doctype="POS Cashier Shift",
		reference_name=shift.name,
		pos_profile=opening_shift.pos_profile,
		pos_business_day=shift.pos_business_day,
		old_value=shift.status,
		new_value="Cancelled",
		reason=f"POS Opening Shift {opening_shift.name} was cancelled",
	)
	if shift.pos_business_day and frappe.db.exists("POS Business Day", shift.pos_business_day):
		frappe.get_doc("POS Business Day", shift.pos_business_day).refresh_summary(save=True)


@frappe.whitelist()
def backfill_open_shifts(pos_profile=None):
	"""Create the missing POS Cashier Shift + POS Business Day for shifts that were
	already Open before business-day control was enabled (or before this hook shipped).

	Idempotent — skips shifts that already have a Cashier Shift. Returns a summary.
	"""
	filters = {"docstatus": 1, "status": "Open", "pos_closing_shift": ["is", "not set"]}
	if pos_profile:
		filters["pos_profile"] = pos_profile

	created, skipped = [], []
	for row in frappe.get_all("POS Opening Shift", filters=filters, fields=["name", "pos_profile"]):
		if not is_business_day_enabled(row.pos_profile):
			continue
		if frappe.db.exists("POS Cashier Shift", {"pos_opening_shift": row.name}):
			skipped.append(row.name)
			continue
		opening = frappe.get_doc("POS Opening Shift", row.name)
		name = sync_cashier_shift_on_opening(opening)
		created.append({"opening_shift": row.name, "cashier_shift": name})
	frappe.db.commit()
	return {"created": created, "skipped": skipped}


def _opening_cash_amount(opening_shift_name):
	rows = frappe.get_all(
		"POS Opening Shift Detail",
		filters={"parent": opening_shift_name},
		fields=["mode_of_payment", "amount"],
	)
	return sum(flt(r.amount) for r in rows if _is_cash_mode(r.mode_of_payment))


def is_opening_shift_open(opening_shift):
	"""True only while a POS Opening Shift can still take money.

	Mirrors check_opening_shift: submitted, status Open, and no closing attached.
	"""
	if not opening_shift:
		return False
	row = frappe.db.get_value(
		"POS Opening Shift", opening_shift, ["docstatus", "status", "pos_closing_shift"], as_dict=True
	)
	return bool(row and row.docstatus == 1 and row.status == "Open" and not row.pos_closing_shift)


def open_shift_for_profile(pos_profile, prefer_user=None):
	"""The POS Opening Shift currently taking money on a profile, if any.

	Prefers the collecting user's own shift; otherwise the most recently opened one, so a
	branch running a single drawer resolves unambiguously.
	"""
	if not pos_profile:
		return None
	rows = frappe.get_all(
		"POS Opening Shift",
		filters={
			"pos_profile": pos_profile,
			"status": "Open",
			"docstatus": 1,
			"pos_closing_shift": ["is", "not set"],
		},
		fields=["name", "user"],
		order_by="period_start_date desc",
	)
	if not rows:
		return None
	if prefer_user:
		for r in rows:
			if r.user == prefer_user:
				return r.name
	return rows[0].name


def on_open_shift(invoice_payload, requested_by=None):
	"""A return that waited for approval, on the shift that is open now.

	The request keeps the shift it was sent from. When that shift is counted and closed before the
	approval, the return belongs to whoever is on the drawer at the approval, like a collection does.
	"""
	payload = frappe.parse_json(invoice_payload)
	shift = payload.get("posa_pos_opening_shift")
	if isinstance(shift, dict):
		shift = shift.get("name")
	if not shift:
		return payload
	sent_from = frappe.db.get_value(
		"POS Opening Shift", shift, ["pos_profile", "status", "pos_closing_shift"], as_dict=True
	)
	if not sent_from or (sent_from.status == "Open" and not sent_from.pos_closing_shift):
		return payload

	current = open_shift_for_profile(sent_from.pos_profile, prefer_user=requested_by)
	if not current:
		frappe.throw(
			_("The shift this return was sent from is closed, and {0} has no open shift. Approve it after the branch opens a shift.").format(
				sent_from.pos_profile
			),
			title=_("Shift Already Closed"),
		)
	payload["posa_pos_opening_shift"] = current
	return payload


def redirect_collection_from_closed_shift(doc, method=None):
	"""doc_event on Payment Entry.validate — never let money land on a counted shift.

	POS collection screens send the shift as `reference_no` from CLIENT state (see
	create_pos_payment_entry / process_pos_payment, which take
	`data.pos_opening_shift_name` straight off the payload). A terminal whose page was
	loaded before a handover keeps sending the PREVIOUS cashier's shift, so cash collected
	after that shift was counted gets booked onto it.

	Money booked there is invisible to every reconciliation: the closing that owns the
	shift was computed before the collection existed and never recomputes, and the drawer
	physically holding the cash filters strictly by reference_no and so never sees it.

	This is the single choke point for every path that creates a collection — POS screens,
	dispatcher COD, background jobs — so the guard lives here rather than in any one
	caller.
	"""
	if doc.get("payment_type") != "Receive" or not doc.is_new():
		return
	if doc.flags.get("ignore_closed_shift_guard"):
		return

	shift = doc.get("reference_no")
	# reference_no is also used for non-shift references (closing names, invoice names).
	if not shift or not frappe.db.exists("POS Opening Shift", shift):
		return
	if is_opening_shift_open(shift):
		return

	pos_profile = frappe.db.get_value("POS Opening Shift", shift, "pos_profile")
	current = open_shift_for_profile(pos_profile, prefer_user=frappe.session.user)
	if not current:
		frappe.throw(
			_(
				"Shift {0} has already been counted and closed, and there is no open shift on "
				"{1} to receive this collection. Open a shift and retry — the money must land "
				"in the drawer that is actually receiving it."
			).format(shift, pos_profile or _("this POS Profile")),
			title=_("Shift Already Closed"),
		)

	doc.reference_no = current
	# Re-stamp the POS links so they follow the corrected shift.
	cs = frappe.db.get_value(
		"POS Cashier Shift", {"pos_opening_shift": current}, ["name", "pos_business_day"], as_dict=True
	)
	if cs:
		if doc.meta.has_field("custom_pos_cashier_shift"):
			doc.custom_pos_cashier_shift = cs.name
		if doc.meta.has_field("custom_pos_business_day"):
			doc.custom_pos_business_day = cs.pos_business_day

	# The audit row is written in after_insert, not here: at validate time the Payment
	# Entry does not exist yet, so POS Audit Log's Dynamic Link to it fails validation and
	# log_pos_event swallows the error — the re-route would go unrecorded.
	doc.flags.shift_redirect = {
		"from": shift,
		"to": current,
		"pos_profile": pos_profile,
		"pos_business_day": cs.pos_business_day if cs else None,
		"amount": flt(doc.get("paid_amount")),
	}
	frappe.msgprint(
		_("Shift {0} is already closed. This collection was recorded on the open shift {1}.").format(
			shift, current
		),
		indicator="orange",
		alert=True,
	)


def log_shift_redirect(doc, method=None):
	"""doc_event on Payment Entry.after_insert — record a re-route once the PE exists."""
	info = doc.flags.get("shift_redirect")
	if not info:
		return
	log_pos_event(
		action="Override",
		reference_doctype="Payment Entry",
		reference_name=doc.name,
		pos_profile=info.get("pos_profile"),
		pos_business_day=info.get("pos_business_day"),
		old_value=info.get("from"),
		new_value=info.get("to"),
		reason=_("Collection of {0} was sent to closed shift {1}; re-routed to the open shift {2}.").format(
			info.get("amount"), info.get("from"), info.get("to")
		),
	)


def _cod_returned_amount(invoice_name, collected_at):
	"""Collected money handed back by returns made after the collection.

	A return made before it had already lowered what the driver collected, so the whole
	collection is in the drawer. A return that records its own refund is counted with the
	refunds of the shift that paid it. Taking either off the collection too made a shift
	read an overage equal to the return.
	"""
	return flt(
		frappe.db.sql(
			"""
			select ifnull(sum(-si.grand_total), 0)
			from `tabSales Invoice` si
			where si.return_against = %s and si.docstatus = 1 and si.is_return = 1
			  and si.creation > %s
			  and not exists (
				select 1 from `tabSales Invoice Payment` sip
				where sip.parent = si.name and sip.parenttype = 'Sales Invoice' and sip.amount != 0
			  )
			""",
			(invoice_name, collected_at),
		)[0][0]
	)


# ----------------------------------------------------------------------------
# Cash figures for the blind close (reusing pos_closing_shift helpers)
# ----------------------------------------------------------------------------
def compute_cash_figures(opening_shift_name):
	"""Return the cash-drawer figures + per-mode reconciliation for a shift."""
	opening = frappe.get_doc("POS Opening Shift", opening_shift_name)
	pos_profile = opening.pos_profile
	cash_mode = _get_cash_mode_of_payment(pos_profile)

	opening_cash = _opening_cash_amount(opening_shift_name)
	cash_sales = cash_refunds = 0.0
	payments = {}
	pos_transactions = []

	invoices = get_pos_invoices(opening_shift_name, "Sales Invoice")
	for inv in invoices:
		cr = inv.get("conversion_rate")
		is_return = inv.get("is_return")
		# Phantom-refund guard: a return of an original that collected nothing must not
		# register any money paid back (cash OR credit). Such a return may still carry a
		# refund payment row from before the return fix; counting it would understate the
		# expected drawer and fake an overage. The transaction line is still recorded.
		if is_return and collected_on_original(inv.get("return_against")) <= 0:
			pos_transactions.append(
				{
					"sales_invoice": inv.name,
					"custom_number_order": inv.get("custom_number_order"),
					"customer": inv.get("customer"),
					"grand_total": flt(inv.get("grand_total")),
					"posting_date": inv.get("posting_date"),
					"is_return": 1 if is_return else 0,
					# Blank on purpose: no money moved, so this line adds nothing to any
					# mode. Stated explicitly rather than left unset, so an empty cell
					# reads as "nothing collected" and not as missing data.
					"mode_of_payment": "",
					"paid_amount": 0,
				}
			)
			continue
		# How this invoice was paid, kept alongside the per-mode totals. `amount` (not
		# p.amount) is what lands here: company currency, and net of the change handed
		# back on cash — the same figure that feeds expected_amount, so the transaction
		# rows add up to the reconciliation instead of merely resembling it.
		inv_modes = []
		inv_paid = 0.0
		for p in inv.get("payments", []):
			amount = get_base_value(p, "amount", "base_amount", cr)
			if p.mode_of_payment == cash_mode:
				amount -= get_base_value(inv, "change_amount", "base_change_amount", cr)
			payments[p.mode_of_payment] = flt(payments.get(p.mode_of_payment, 0)) + amount
			inv_modes.append(p.mode_of_payment)
			inv_paid += amount
			if _is_cash_mode(p.mode_of_payment):
				if is_return:
					cash_refunds += abs(amount)
				else:
					cash_sales += amount
		# A split payment names every mode it used — collapsing it to one would quietly
		# attribute the whole invoice to whichever row happened to come first.
		pos_transactions.append(
			{
				"sales_invoice": inv.name,
				"custom_number_order": inv.get("custom_number_order"),
				"customer": inv.get("customer"),
				"grand_total": flt(inv.get("grand_total")),
				"posting_date": inv.get("posting_date"),
				"is_return": 1 if is_return else 0,
				"mode_of_payment": " + ".join(dict.fromkeys(inv_modes)),
				"paid_amount": flt(inv_paid),
			}
		)

	# Payment Entries settled on this shift (COD / Call Center collections)
	call_center_cash_collected = 0.0
	pos_payment_entries = []
	for py in get_payments_entries(opening_shift_name):
		amount = get_base_value(py, "paid_amount", "base_paid_amount")
		if _is_cash_mode(py.mode_of_payment):
			# A COD order returned/credit-noted after the driver already collected cash
			# never stays in the drawer — it went back to the customer. Without this,
			# the collection still counts in full and manufactures a phantom shortage
			# equal to the returned amount (mirrors the phantom-refund guard above).
			refs = frappe.get_all(
				"Payment Entry Reference",
				filters={"parent": py.name, "reference_doctype": "Sales Invoice"},
				fields=["reference_name", "allocated_amount"],
			)
			collected_at = frappe.db.get_value("Payment Entry", py.name, "creation")
			amount -= sum(
				min(flt(r.allocated_amount), _cod_returned_amount(r.reference_name, collected_at)) for r in refs
			)
		payments[py.mode_of_payment] = flt(payments.get(py.mode_of_payment, 0)) + amount
		if _is_cash_mode(py.mode_of_payment):
			call_center_cash_collected += amount
		# Line-by-line evidence for the closing screen. paid_amount here is the amount that
		# ACTUALLY counted toward expected_amount — i.e. after the COD-return deduction above
		# — not the Payment Entry's face value, so the table sums to the per-mode expected
		# figure the supervisor is reconciling against.
		pos_payment_entries.append(
			{
				"payment_entry": py.name,
				"posting_date": py.posting_date,
				"customer": py.party,
				"paid_amount": flt(amount),
				"mode_of_payment": py.mode_of_payment,
			}
		)

	# Seed opening balances into the per-mode reconciliation
	reconciliation = {}
	for r in frappe.get_all(
		"POS Opening Shift Detail",
		filters={"parent": opening_shift_name},
		fields=["mode_of_payment", "amount"],
	):
		reconciliation[r.mode_of_payment] = {
			"mode_of_payment": r.mode_of_payment,
			"opening_amount": flt(r.amount),
			"expected_amount": flt(r.amount),
			"closing_amount": 0,
			"difference": 0,
		}
	for mode, amt in payments.items():
		row = reconciliation.setdefault(
			mode,
			{"mode_of_payment": mode, "opening_amount": 0, "expected_amount": 0, "closing_amount": 0, "difference": 0},
		)
		row["expected_amount"] = flt(row["expected_amount"]) + flt(amt)

	# Cash a manager took from the drawer during the shift is not there to be counted
	from ecs_posnext.api.drawer import cash_taken_out

	cash_withdrawals = cash_taken_out(opening_shift_name)
	cash_withdrawn = sum(flt(r.get("amount")) for r in cash_withdrawals)
	if cash_withdrawn:
		row = reconciliation.setdefault(
			cash_mode,
			{"mode_of_payment": cash_mode, "opening_amount": 0, "expected_amount": 0, "closing_amount": 0, "difference": 0},
		)
		row["expected_amount"] = flt(row["expected_amount"]) - cash_withdrawn

	return frappe._dict(
		{
			"pos_profile": pos_profile,
			"company": opening.company,
			"shift_start": opening.period_start_date,
			"opening_cash": flt(opening_cash),
			"cash_sales": flt(cash_sales),
			"cash_refunds": flt(cash_refunds),
			"call_center_cash_collected": flt(call_center_cash_collected),
			"cash_withdrawn": flt(cash_withdrawn),
			"cash_withdrawals": cash_withdrawals,
			"payment_reconciliation": list(reconciliation.values()),
			"pos_transactions": pos_transactions,
			"pos_payment_entries": pos_payment_entries,
		}
	)


# ----------------------------------------------------------------------------
# Whitelisted API for the blind-close UI
# ----------------------------------------------------------------------------
@frappe.whitelist()
def prepare_cashier_shift_closing(pos_cashier_shift):
	"""Create (or fetch) a draft closing for a cashier shift, WITHOUT revealing
	expected figures. Only the non-blind fields are returned."""
	_assert_may_close(pos_cashier_shift)
	return _prepare_closing(pos_cashier_shift)


def _assert_may_close(pos_cashier_shift):
	"""Whoever approves cash differences closes the shifts of the branch. A Call Center shift has
	no drawer: it balances by itself and its agent may close it."""
	from ecs_posnext.api.feature_access import require_feature
	from ecs_posnext.api.shift_owner import is_call_center_shift

	if not is_call_center_shift(pos_cashier_shift):
		require_feature("cash_difference_approval", _("You are not allowed to close a cashier shift."))


def _prepare_closing(pos_cashier_shift):
	shift = frappe.get_doc("POS Cashier Shift", pos_cashier_shift)
	if shift.status == "Closed":
		frappe.throw(_("This cashier shift is already closed."))

	existing = frappe.db.exists(
		"POS Cashier Shift Closing", {"pos_cashier_shift": pos_cashier_shift, "docstatus": ["<", 2]}
	)
	if existing:
		doc = frappe.get_doc("POS Cashier Shift Closing", existing)
	else:
		# Blind: create an EMPTY draft. Figures + expected cash are computed by the
		# controller only after the drawer count is entered and saved.
		doc = frappe.new_doc("POS Cashier Shift Closing")
		doc.pos_cashier_shift = pos_cashier_shift
		doc.supervisor_employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")
		doc.shift_end = now_datetime()
		doc.status = "Awaiting Count"
		doc.flags.ignore_permissions = True
		doc.insert(ignore_permissions=True)
	return doc.as_dict()


@frappe.whitelist()
def submit_cashier_shift_closing(
	pos_cashier_shift_closing, counts=None, actual_credit=0, difference_reason=None, actual_amounts=None
):
	"""Post the counted cash + actual non-cash amounts, compute + reveal reconciliation, and submit.

	``actual_amounts`` is {mode_of_payment: amount} for each non-cash mode. ``actual_credit``
	(a single total) is only accepted when the shift has one non-cash mode.
	"""
	_assert_may_close(
		frappe.db.get_value("POS Cashier Shift Closing", pos_cashier_shift_closing, "pos_cashier_shift")
	)
	return _submit_closing(
		pos_cashier_shift_closing, counts, actual_credit, difference_reason, actual_amounts
	)


def _submit_closing(
	pos_cashier_shift_closing, counts=None, actual_credit=0, difference_reason=None, actual_amounts=None
):
	counts = frappe.parse_json(counts) if isinstance(counts, str) else (counts or {})
	actual_amounts = frappe.parse_json(actual_amounts) if isinstance(actual_amounts, str) else (actual_amounts or {})
	doc = frappe.get_doc("POS Cashier Shift Closing", pos_cashier_shift_closing)
	for denom in ("cash_200_egp", "cash_100_egp", "cash_50_egp", "cash_20_egp", "cash_10_egp", "cash_5_egp", "cash_1_egp"):
		if denom in counts:
			doc.set(denom, counts.get(denom) or 0)
	if actual_amounts:
		rows = {r.mode_of_payment: r for r in doc.get("credit_counts") or []}
		for mode, amount in actual_amounts.items():
			if mode in rows:
				rows[mode].amount = flt(amount)
			else:
				doc.append("credit_counts", {"mode_of_payment": mode, "amount": flt(amount)})
		doc.actual_credit = sum(flt(r.amount) for r in doc.credit_counts)
	else:
		doc.actual_credit = flt(actual_credit)
	doc.cash_counted = 1  # submitting through the API means the count was entered
	if difference_reason:
		doc.difference_reason = difference_reason
	doc.flags.ignore_permissions = True
	doc.save(ignore_permissions=True)
	doc.submit()
	return doc.as_dict()


def auto_close_call_center_shifts(business_day=None):
	"""Close every OPEN Call Center cashier shift (optionally scoped to one business day).

	Call Center agents hold no physical drawer and the closing auto-balances
	(Actual = Expected), so there is nothing to count — these shifts can be closed with no
	human step. Safe + idempotent: skips non-Call-Center and already-closed shifts, and
	logs (never raises) on a per-shift failure so one bad shift can't block the rest.
	"""
	filters = {"status": "Open", "pos_profile": ["like", "%Call Center%"]}
	if business_day:
		filters["pos_business_day"] = business_day

	closed = []
	for name in frappe.get_all("POS Cashier Shift", filters=filters, pluck="name"):
		try:
			doc = _prepare_closing(name)
			_submit_closing(doc["name"], counts={}, actual_credit=0)
			closed.append(name)
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"Auto-close Call Center shift {name} failed")
	return closed


# ----------------------------------------------------------------------------
# Returns landing on an ALREADY-CLOSED shift
# ----------------------------------------------------------------------------
def flag_stale_closing_on_return(doc, method=None):
	"""Flag a return whose money was collected in a shift that is already closed.

	compute_cash_figures() already nets returns out of the drawer expectation (see the
	phantom-refund guard and _cod_returned_amount above) — but it only runs WHEN THE
	SHIFT IS COUNTED. A return submitted after that closing was submitted changes the
	numbers it was built on, and nothing recomputes it: the collection stays in that
	shift's expected cash forever.

	That is how 45 collections worth ~13,942 EGP came to sit on credit-noted invoices
	across all four branches, and why several shifts closed with a shortage almost
	exactly equal to a reversed collection (Smouha 23-Jul: 700 collected, shift closed
	at -692.25).

	Returns are operationally urgent, so this does NOT block them. It makes them
	visible instead: the person doing the return sees which closing just went stale,
	and finance gets a POS Audit Log row naming the closing, the amount and the mode.
	"""
	if not doc.get("is_return") or not doc.get("return_against"):
		return

	from ecs_posnext.api.business_day import log_pos_event

	original = doc.return_against
	# (shift, amount, mode_of_payment, source) for every collection on the original
	collections = []

	# 1) Money taken as separate Payment Entries (COD / Call Center collections).
	for row in frappe.db.sql(
		"""
		SELECT pe.name, pe.mode_of_payment, pe.reference_no, per.allocated_amount
		FROM `tabPayment Entry` pe
		INNER JOIN `tabPayment Entry Reference` per ON per.parent = pe.name
		WHERE pe.docstatus = 1
		  AND per.reference_doctype = 'Sales Invoice'
		  AND per.reference_name = %s
		""",
		original,
		as_dict=True,
	):
		collections.append((row.reference_no, flt(row.allocated_amount), row.mode_of_payment, row.name))

	# 2) Money taken on the invoice itself (ordinary POS payment rows).
	inv_shift = frappe.db.get_value("Sales Invoice", original, "posa_pos_opening_shift")
	if inv_shift:
		for row in frappe.db.sql(
			"""
			SELECT mode_of_payment, amount
			FROM `tabSales Invoice Payment`
			WHERE parent = %s AND amount > 0
			""",
			original,
			as_dict=True,
		):
			collections.append((inv_shift, flt(row.amount), row.mode_of_payment, original))

	stale = []
	for shift, amount, mode, source in collections:
		if not shift or amount <= 0:
			continue
		closing = _submitted_closing_for_opening_shift(shift)
		if not closing:
			# Shift still open — it will be counted with this return already netted out.
			continue
		stale.append(
			{
				"closing": closing.name,
				"amount": amount,
				"mode": mode,
				"is_cash": _is_cash_mode(mode),
				"source": source,
				"business_day": closing.pos_business_day,
				"pos_profile": closing.pos_profile,
			}
		)

	if not stale:
		return

	for s in stale:
		log_pos_event(
			action="Return",
			reference_doctype="POS Cashier Shift Closing",
			reference_name=s["closing"],
			pos_profile=s["pos_profile"],
			pos_business_day=s["business_day"],
			old_value=s["amount"],
			reason=(
				f"Return {doc.name} reverses {s['amount']} ({s['mode']}) collected on "
				f"{original} via {s['source']}, but closing {s['closing']} was already "
				f"submitted. Its expected "
				f"{'cash' if s['is_cash'] else 'credit'} is overstated by {s['amount']} "
				f"and will NOT be recomputed — reconcile manually."
			),
		)

	lines = "".join(
		"<li>{0}: <b>{1}</b> ({2}) — closing <b>{3}</b></li>".format(
			_("Cash") if s["is_cash"] else _("Credit"), s["amount"], s["mode"], s["closing"]
		)
		for s in stale
	)
	frappe.msgprint(
		_(
			"This return reverses money collected in a shift that is <b>already closed</b>."
			" Those closings were counted before this return existed, so their expected"
			" totals are now overstated and will not recompute:<ul>{0}</ul>"
			"Logged for finance — reconcile manually."
		).format(lines),
		title=_("Closed Shift Affected"),
		indicator="orange",
	)


def _submitted_closing_for_opening_shift(opening_shift):
	"""The submitted cashier-shift closing covering an opening shift, if any."""
	cashier_shift = frappe.db.get_value(
		"POS Cashier Shift", {"pos_opening_shift": opening_shift}, "name"
	)
	if not cashier_shift:
		return None
	return frappe.db.get_value(
		"POS Cashier Shift Closing",
		{"pos_cashier_shift": cashier_shift, "docstatus": 1},
		["name", "pos_business_day", "pos_profile"],
		as_dict=True,
	)
