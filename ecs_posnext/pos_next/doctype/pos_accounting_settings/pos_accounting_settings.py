import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, formatdate, getdate, nowdate

SETTINGS = "POS Accounting Settings"


class POSAccountingSettings(Document):
	def validate(self):
		if not cint(self.post_cost_of_goods_sold):
			return
		if not self.cost_start_date:
			frappe.throw(_("Choose the date the cost of goods sold is recorded from."))
		for company in self._companies():
			self._check_company(company)
		self._remind()

	def _companies(self):
		return set(frappe.get_all("POS Profile", filters={"disabled": 0}, pluck="company"))

	def _check_company(self, company):
		"""A missing account would stop every sale, so it is found here and not at the till."""
		row = frappe.db.get_value(
			"Company", company, ["enable_perpetual_inventory", "default_expense_account", "cost_center"], as_dict=True
		)
		missing = []
		if not cint(row.enable_perpetual_inventory):
			missing.append(_("Perpetual Inventory is off"))
		if not row.default_expense_account or (
			frappe.db.get_value("Account", row.default_expense_account, "report_type") != "Profit and Loss"
		):
			missing.append(_("Default Cost of Goods Sold Account"))
		if not row.cost_center:
			missing.append(_("Default Cost Center"))

		from erpnext.stock import get_warehouse_account_map

		accounts = get_warehouse_account_map(company)
		for warehouse in set(
			frappe.get_all("POS Profile", filters={"disabled": 0, "company": company}, pluck="warehouse")
		):
			if warehouse and not (accounts.get(warehouse) or {}).get("account"):
				missing.append(_("Inventory account of warehouse {0}").format(warehouse))
		if missing:
			frappe.throw(
				_("The cost of goods sold cannot be recorded for {0} yet. Complete these first:").format(company)
				+ "<br>- "
				+ "<br>- ".join(missing),
				title=_("Accounts Missing"),
			)

	def _remind(self):
		before = self.get_doc_before_save()
		if before and cint(before.post_cost_of_goods_sold) and str(before.cost_start_date) == str(self.cost_start_date):
			return
		notes = []
		no_cost = frappe.db.count("Item", {"is_stock_item": 1, "disabled": 0, "valuation_rate": ["in", [0, 1]]})
		if no_cost:
			notes.append(
				_("{0} active stock items have a cost of 0 or 1, so nobody may have entered it. Their cost is recorded as it stands in the stock.").format(no_cost)
			)
		if getdate(self.cost_start_date) < getdate(nowdate()):
			notes.append(
				_("Orders already saved from {0} on do not get a cost entry by themselves.").format(
					formatdate(self.cost_start_date)
				)
			)
		if notes:
			frappe.msgprint("<br>".join(notes), title=_("Before You Rely on the Profit Figures"), indicator="orange")


def records_cost(posting_date):
	"""Whether the stock that leaves or comes back on this date is written to the accounts."""
	# Straight from the table: with the code deployed and migrate not run yet, the till must keep working
	settings = frappe.db.get_singles_dict(SETTINGS)
	return bool(
		cint(settings.get("post_cost_of_goods_sold"))
		and settings.get("cost_start_date")
		and getdate(posting_date) >= getdate(settings.get("cost_start_date"))
	)
