# Copyright (c) 2026, ECS and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, now_datetime

from ecs_posnext.api.business_day import (
	collected_on_original,
	get_business_day_window,
	log_pos_event,
)

NON_CLOSED_STATES = ("Open", "Closing Required", "Closing Overdue", "Ready to Close")


class POSBusinessDay(Document):
	def validate(self):
		if self.is_new():
			self._block_while_previous_day_open()
		self._enforce_single_open_day()

	def _block_while_previous_day_open(self):
		"""A new POS Business Day cannot be opened while the branch still has an unclosed one.

		Enforced here (not only in `get_or_create_for`) so it holds for every insert path —
		POS opening, invoice stamping, Desk, REST / `frappe.client.insert`. Existing open
		days are never closed automatically; the user must close them first.
		"""
		if self.status == "Closed" or not self.pos_profile:
			return
		prev = frappe.db.get_all(
			"POS Business Day",
			filters={"pos_profile": self.pos_profile, "status": ["in", NON_CLOSED_STATES]},
			fields=["name", "business_date", "status"],
			order_by="business_date asc",
			limit=1,
		)
		if prev:
			prev = prev[0]
			frappe.throw(
				_(
					"Cannot open a new POS Business Day for {0}: the previous Business Day {1} "
					"({2}) is still {3}. Close it before opening a new one."
				).format(
					frappe.bold(self.pos_profile),
					frappe.utils.get_link_to_form("POS Business Day", prev.name),
					frappe.utils.formatdate(prev.business_date),
					frappe.bold(_(prev.status)),
				),
				title=_("Previous Business Day Still Open"),
			)

	def _enforce_single_open_day(self):
		"""At most one non-Closed POS Business Day per (POS Profile, business date)."""
		if self.status == "Closed":
			return
		existing = frappe.db.get_all(
			"POS Business Day",
			filters={
				"pos_profile": self.pos_profile,
				"business_date": self.business_date,
				"status": ["in", NON_CLOSED_STATES],
				"name": ["!=", self.name or ""],
			},
			pluck="name",
		)
		if existing:
			frappe.throw(
				_("A POS Business Day ({0}) already exists for {1} on {2}.").format(
					existing[0], frappe.bold(self.pos_profile), self.business_date
				)
			)

	# ------------------------------------------------------------------
	# Summary aggregation
	# ------------------------------------------------------------------
	def refresh_summary(self, save=False):
		self._refresh_cashier_shifts()
		self._refresh_sales_summary()
		if save:
			self.save(ignore_permissions=True)

	def _refresh_cashier_shifts(self):
		if not frappe.db.exists("DocType", "POS Cashier Shift"):
			return
		self.set("cashier_shifts", [])
		shifts = frappe.db.get_all(
			"POS Cashier Shift",
			filters={"pos_business_day": self.name},
			fields=["name", "cashier_user", "employee", "opening_cash", "status", "cashier_shift_closing"],
		)
		for s in shifts:
			row = {
				"cashier": s.cashier_user,
				"employee": s.employee,
				"cashier_shift": s.name,
				"cashier_shift_closing": s.cashier_shift_closing,
				"opening_cash": flt(s.opening_cash),
				"status": s.status,
			}
			if s.cashier_shift_closing and frappe.db.exists("POS Cashier Shift Closing", s.cashier_shift_closing):
				closing = frappe.db.get_value(
					"POS Cashier Shift Closing",
					s.cashier_shift_closing,
					["cash_sales", "call_center_cash_collected", "expected_cash", "actual_counted_cash", "difference", "status"],
					as_dict=True,
				)
				row.update(
					{
						"pos_cash_sales": flt(closing.cash_sales),
						"call_center_cash_collected": flt(closing.call_center_cash_collected),
						"expected_cash": flt(closing.expected_cash),
						"actual_cash": flt(closing.actual_counted_cash),
						"difference": flt(closing.difference),
						"status": closing.status or s.status,
					}
				)
			self.append("cashier_shifts", row)

	def _refresh_sales_summary(self):
		# Reset
		for f in (
			"total_sales", "pos_sales", "call_center_sales", "cash_sales", "visa_sales",
			"online_payments", "aggregator_sales", "returns", "refunds", "discounts", "net_sales",
		):
			self.set(f, 0)

		if "custom_pos_business_day" not in frappe.get_meta("Sales Invoice").get_valid_columns():
			return

		invoices = frappe.db.get_all(
			"Sales Invoice",
			filters={"custom_pos_business_day": self.name, "docstatus": 1},
			fields=[
				"name", "grand_total", "net_total", "base_grand_total", "is_return",
				"discount_amount", "pos_profile", "custom_order_type",
			],
		)
		call_center_profiles = self._call_center_profiles()
		for inv in invoices:
			gt = flt(inv.grand_total)
			if inv.is_return:
				self.returns += abs(gt)
			else:
				self.total_sales += gt
				self.discounts += flt(inv.discount_amount)
				if inv.pos_profile in call_center_profiles:
					self.call_center_sales += gt
				else:
					self.pos_sales += gt

		self._summarise_payments(call_center_profiles)
		self._summarise_refunds()
		self._summarise_call_center_cash()
		self.net_sales = flt(self.total_sales) - flt(self.returns)

	def _summarise_call_center_cash(self):
		"""Cash the branch's cashiers collected to settle routed (Call Center) orders.

		Reported separately from Cash Sales: the SALE belongs to the day, but the MONEY
		belongs to whichever cashier took it. It arrives as a Payment Entry against that
		cashier's shift, not as a payment row on the invoice — which is why it is
		invisible to the invoice-based totals.
		"""
		shifts = frappe.get_all(
			"POS Cashier Shift", filters={"pos_business_day": self.name}, pluck="pos_opening_shift"
		)
		shifts = [s for s in shifts if s]
		if not shifts:
			self.call_center_cash_collected = 0
			return

		rows = frappe.get_all(
			"Payment Entry",
			filters={"docstatus": 1, "payment_type": "Receive", "reference_no": ["in", shifts]},
			fields=["mode_of_payment", "paid_amount"],
		)
		total = 0
		for r in rows:
			if frappe.get_cached_value("Mode of Payment", r.mode_of_payment, "type") == "Cash":
				total += flt(r.paid_amount)
		self.call_center_cash_collected = total

	def _summarise_refunds(self):
		"""Money actually handed back on returns.

		This is deliberately NOT the same as `returns`: `returns` is the value of the
		goods credited (the credit notes), while `refunds` is the cash/card actually
		paid back to customers. A credit note left unsettled (no payment rows) counts
		towards returns but not refunds — the difference is what is still owed.

		A refund is capped at what the ORIGINAL invoice actually collected: a return of an
		order that took in nothing cannot have handed money back, even if a stray refund
		payment row exists (legacy data from before the return fix). Without this cap those
		phantom rows inflate `refunds`.
		"""
		returns = frappe.get_all(
			"Sales Invoice",
			filters={"custom_pos_business_day": self.name, "docstatus": 1, "is_return": 1},
			fields=["name", "return_against"],
		)
		total = 0.0
		for r in returns:
			refunded = abs(
				flt(
					frappe.db.sql(
						"select ifnull(sum(amount), 0) from `tabSales Invoice Payment` where parent = %s",
						(r.name,),
					)[0][0]
				)
			)
			if not refunded:
				continue
			if r.return_against:
				refunded = min(refunded, collected_on_original(r.return_against))
			total += refunded
		self.refunds = total

	def _summarise_payments(self, call_center_profiles):
		"""Split submitted-invoice payments by mode-of-payment classification."""
		rows = frappe.db.sql(
			"""
			select sip.mode_of_payment as mop, sum(sip.amount) as amount
			from `tabSales Invoice Payment` sip
			inner join `tabSales Invoice` si on si.name = sip.parent
			where si.custom_pos_business_day = %s and si.docstatus = 1 and ifnull(si.is_return,0) = 0
			group by sip.mode_of_payment
			""",
			(self.name,),
			as_dict=True,
		)
		for r in rows:
			amt = flt(r.amount)
			mop_type = frappe.db.get_value("Mode of Payment", r.mop, "type") or ""
			name_l = (r.mop or "").lower()
			if mop_type == "Cash":
				self.cash_sales += amt
			elif any(k in name_l for k in ("visa", "card", "mastercard", "credit")):
				self.visa_sales += amt
			elif any(k in name_l for k in ("talabat", "aggregator", "elmenus", "breadfast")):
				self.aggregator_sales += amt
			else:
				self.online_payments += amt

	@staticmethod
	def _call_center_profiles():
		return set(
			frappe.db.get_all("POS Profile", filters={"name": ["like", "%Call Center%"]}, pluck="name")
		)

	# ------------------------------------------------------------------
	# Closing validations (filled in Phase 5)
	# ------------------------------------------------------------------
	def evaluate_closing_issues(self):
		from ecs_posnext.api.business_day_closing import collect_closing_issues

		issues = collect_closing_issues(self)
		self.set("closing_issues", [])
		for issue in issues:
			self.append("closing_issues", issue)
		return issues

	def close(self, force=False, reason=None):
		if self.status == "Closed":
			frappe.throw(_("Business Day is already closed."))

		# Call Center shifts auto-balance — close any open ones automatically so they
		# never block the day (no manual count needed for Call Center).
		from ecs_posnext.api.cashier_shift import auto_close_call_center_shifts

		if auto_close_call_center_shifts(self.name):
			# Closing a shift saves this day too: go on from what it saved
			self.reload()

		# A submitted end-of-day Blind Inventory Count is mandatory before closing (unless the
		# close is force-overridden by a manager).
		if not force:
			from ecs_posnext.pos_next.doctype.blind_inventory_count.blind_inventory_count import (
				assert_business_day_counted,
			)

			assert_business_day_counted(self.name)

		self.refresh_summary()
		issues = self.evaluate_closing_issues()
		if issues and not force:
			self.save(ignore_permissions=True)
			# frappe.throw rolls the request back: commit first so the Closing Issues stay saved
			# and show on the form right away.
			frappe.db.commit()
			frappe.throw(
				_("Business Day cannot be closed: {0} unresolved issue(s). See Closing Issues.").format(len(issues))
			)

		old_status = self.status
		self.status = "Closed"
		self.closed_by = frappe.session.user
		self.closing_datetime = now_datetime()
		if force and reason:
			self.override_reason = reason
		self.save(ignore_permissions=True)

		log_pos_event(
			action="Override" if force else "Business Day Closing",
			reference_doctype=self.doctype,
			reference_name=self.name,
			pos_profile=self.pos_profile,
			pos_business_day=self.name,
			old_value=old_status,
			new_value="Closed",
			reason=reason,
		)
		return self


def get_or_create_for(pos_profile, at_datetime=None, company=None, opened_by=None):
	"""Return the open POS Business Day for a profile/time, creating one if needed."""
	window = get_business_day_window(pos_profile, at_datetime)

	# A day already exists for this exact (profile, business date) -> reuse it.
	same_date = frappe.db.get_all(
		"POS Business Day",
		filters={
			"pos_profile": pos_profile,
			"business_date": window.business_date,
			"status": ["in", NON_CLOSED_STATES],
		},
		pluck="name",
		limit=1,
	)
	if same_date:
		return frappe.get_doc("POS Business Day", same_date[0])

	# The day for this date was already CLOSED. Never silently create a second day for
	# the same business date — that would split one day's takings across two records and
	# let transactions land after the books were signed off. A manager must reopen it.
	closed_same_date = frappe.db.get_value(
		"POS Business Day",
		{"pos_profile": pos_profile, "business_date": window.business_date, "status": "Closed"},
		"name",
	)
	if closed_same_date:
		frappe.throw(
			_(
				"The POS Business Day for {0} ({1}) is already closed, so this transaction "
				"cannot be recorded. A manager must reopen that business day first."
			).format(window.business_date, closed_same_date),
			title=_("Business Day Closed"),
		)

	# Opening while a previous day is still unclosed is blocked in POSBusinessDay.validate.
	company = company or frappe.db.get_value("POS Profile", pos_profile, "company")
	doc = frappe.get_doc(
		{
			"doctype": "POS Business Day",
			"company": company,
			"pos_profile": pos_profile,
			"business_date": window.business_date,
			"start_datetime": window.start_datetime,
			"sales_cutoff_datetime": window.sales_cutoff_datetime,
			"mandatory_closing_deadline": window.mandatory_closing_deadline,
			"status": "Open",
			"opened_by": opened_by or frappe.session.user,
		}
	)
	doc.flags.ignore_permissions = True
	doc.insert(ignore_permissions=True)
	log_pos_event(
		action="Opening Shift",
		reference_doctype="POS Business Day",
		reference_name=doc.name,
		pos_profile=pos_profile,
		pos_business_day=doc.name,
		new_value="Open",
	)
	return doc


@frappe.whitelist()
def refresh_business_day_summary(business_day):
	doc = frappe.get_doc("POS Business Day", business_day)
	doc.refresh_summary(save=True)
	return doc.as_dict()
