"""POS "Upgrade" on a membership ticket. Nothing is committed and no message is sent."""

import unittest
from unittest.mock import patch

import frappe

from ecs_posnext.api import tickets

SMS = "ecs_vim_ticket.ecs_vim_ticket.doctype.daz_yearly_subscription.daz_yearly_subscription.send_sms"
TICKET_SMS = "ecs_vim_ticket.ecs_vim_ticket.doctype.ticket.ticket.send_sms"


class TestTicketUpgrade(unittest.TestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        for patcher in (
            patch(SMS),
            patch(TICKET_SMS),
            patch("frappe.enqueue"),
            patch("frappe.sendmail"),
            patch("requests.Session.request", side_effect=AssertionError("a test tried to use the network")),
            patch.object(frappe.db, "commit"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(frappe.db.rollback)
        self.customer = frappe.get_doc(
            {"doctype": "Customer", "customer_name": "_Test Upgrade", "customer_type": "Individual", "mobile_no": "0509998872"}
        )
        self.customer.name = "_Test Upgrade"
        self.customer.db_insert()

    def upgrade(self, **kid):
        old = frappe.get_doc(
            {"doctype": "Ticket", "item": "DAZ 1 Month Membership", "vendor": self.customer.name, **kid}
        )
        old.flags.no_selling_sms = True
        old.insert(ignore_permissions=True, ignore_mandatory=True)
        res = tickets.upgrade_ticket_subscription(old.name, "DAZ 1 Year Membership")
        self.assertNotEqual(res["new_ticket"], old.name)
        return res, frappe.get_doc("Ticket", res["new_ticket"])

    def test_kid_name_and_photo_move_to_the_new_ticket(self):
        photo = "/private/files/kid-photo-test.jpg"
        _res, new = self.upgrade(child_name="سارة", image=photo)
        self.assertEqual((new.item, new.child_name, new.image), ("DAZ 1 Year Membership", "سارة", photo))

    def test_upgrade_without_a_photo(self):
        _res, new = self.upgrade()
        self.assertFalse(new.child_name or new.image)

    def test_customer_gets_the_upgrade_whatsapp(self):
        if "ecs_vim_communication" not in frappe.get_installed_apps():
            self.skipTest("ecs_vim_communication is not on this site")
        frappe.db.set_single_value("Communication Settings VIM", {"enabled": 1, "whatsapp_enabled": 1})
        frappe.clear_document_cache("Communication Settings VIM", "Communication Settings VIM")
        self.addCleanup(frappe.clear_document_cache, "Communication Settings VIM", "Communication Settings VIM")
        res, _new = self.upgrade(child_name="سارة")
        events = frappe.get_all(
            "Communication Log VIM",
            {"reference_name": res["subscription"], "channel": "WhatsApp"},
            pluck="event",
        )
        self.assertEqual(events, ["Membership Upgraded"])
