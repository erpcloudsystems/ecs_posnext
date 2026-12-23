import frappe

REASONS = [
	("رغبة عميل في مرتجع مع توضيح السبب", "Customer request"),
	("المرتجع بسبب خطأ في التشغيل مع توضيح السبب", "Operation mistake"),
	("المرتجع تلف المنتج مع توضيح السبب", "Damaged product"),
	("المرتجع من الكول سنتر مع توضيح السبب", "From the Call Center"),
]


def execute():
	"""Fill POS Return Reason with the reasons that were fixed in the code. Only when it is
	empty: later changes made from the screen are never touched."""
	if frappe.db.count("POS Return Reason"):
		return
	for index, (reason, reason_en) in enumerate(REASONS, start=1):
		frappe.get_doc(
			{
				"doctype": "POS Return Reason",
				"reason": reason,
				"reason_en": reason_en,
				"enabled": 1,
				"sort_order": index,
			}
		).insert(ignore_permissions=True)
