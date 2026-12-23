import frappe
from frappe.utils import now_datetime


@frappe.whitelist()
def get_server_time():
	"""The time every order, shift and business day is stamped with. The POS screens count from
	it (utils/serverTime.js) and never from the clock of the device they run on."""
	return str(now_datetime())
