import frappe
from frappe.tests.utils import FrappeTestCase

from ecs_posnext.api.customers import get_customer_profile


class TestCustomerProfile(FrappeTestCase):
    def test_profile_matches_customer_record(self):
        meta = frappe.get_meta("Customer")
        if not meta.has_field("customer_family_detail"):
            self.skipTest("customer_family_detail is not on this site")
        parent = frappe.db.get_value(
            "Customer Family Detail",
            {"parenttype": "Customer", "parentfield": "customer_family_detail", "child": 1},
            "parent",
        )
        if not parent:
            self.skipTest("no customer with a registered kid on this site")

        res = get_customer_profile(parent)
        expected = frappe.get_all(
            "Customer Family Detail",
            filters={"parent": parent, "parentfield": "customer_family_detail"},
            fields=["child", "adult"],
        )
        expected = [r for r in expected if not (r.adult and not r.child)]
        self.assertEqual(res["customer"], parent)
        self.assertLessEqual(res["kids_count"], len(expected))
        self.assertEqual(res["kids_count"], len(res["kids"]))
        self.assertGreaterEqual(res["kids_count"], 1)

    def test_unknown_customer_throws(self):
        with self.assertRaises(frappe.ValidationError):
            get_customer_profile("_no_such_customer_")
