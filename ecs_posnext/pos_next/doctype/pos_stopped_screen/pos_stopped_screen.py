import frappe
from frappe import _
from frappe.model.document import Document

from ecs_posnext.api.stopped_screens import REPLACEABLE, STOPPABLE, update_workspace


class POSStoppedScreen(Document):
	def validate(self):
		if self.reference_doctype not in (*STOPPABLE, *REPLACEABLE):
			frappe.throw(_("{0} cannot be stopped from here.").format(_(self.reference_doctype)))
		if self.stopped and not self.use_instead:
			frappe.throw(_("Write what to use instead of {0}.").format(_(self.reference_doctype)))

	def on_update(self):
		self.apply(self.stopped)

	def on_trash(self):
		self.apply(0)

	def apply(self, stopped):
		update_workspace(self.reference_doctype, stopped)
		# What each user may create, and the menus, are kept in the cache of the Desk
		frappe.clear_cache()
