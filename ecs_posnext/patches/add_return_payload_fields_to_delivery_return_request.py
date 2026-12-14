# Copyright (c) 2026, ECS and contributors
"""Delivery Return Request: keep the branch's whole return (items, refund, handling) so the
Call Center approves exactly what the branch prepared (idempotent)."""

import frappe

FIELDS = [
	{"fieldname": "invoice_payload", "label": "Return Invoice Payload", "fieldtype": "Long Text",
	 "read_only": 1, "hidden": 1,
	 "description": "المرتجع كما جهّزه الفرع (الأصناف والمبلغ المردود)، يُنفَّذ كما هو عند موافقة الكول سنتر"},
	{"fieldname": "data_payload", "label": "Return Options Payload", "fieldtype": "Long Text",
	 "read_only": 1, "hidden": 1,
	 "description": "اختيارات الفرع للمرتجع (هالك أو رجوع للمخزون لكل صنف)"},
]


def execute():
	if not frappe.db.exists("DocType", "Delivery Return Request"):
		return
	doc = frappe.get_doc("DocType", "Delivery Return Request")
	existing = {f.fieldname for f in doc.fields}
	added = False
	for f in FIELDS:
		if f["fieldname"] not in existing:
			doc.append("fields", f)
			added = True
	if added:
		doc.save(ignore_permissions=True)
		frappe.db.commit()
