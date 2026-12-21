import frappe
from frappe import _
from frappe.model.document import Document

from ecs_posnext.api.feature_access import get_catalog


class POSFeatureAccess(Document):
    def validate(self):
        entry = next((c for c in get_catalog() if c["key"] == self.feature_key), None)
        if not entry:
            frappe.throw(_("Unknown POS feature: {0}").format(self.feature_key))
        self.title = entry["title"]
        self.description = entry["description"]
        self.enforced = entry["enforced"]
