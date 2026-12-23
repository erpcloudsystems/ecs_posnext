import frappe
from frappe import _

# Used only while a feature has no POS Feature Access record. The seed patch creates the
# records from this table; after that the record is the single source of truth.
DEFAULT_FEATURES = {
    "need_my_action": {
        "title": "Need My Action",
        "description": "Open the Need My Action page and act on orders waiting for a decision.",
        "roles": ["Call center manager", "Deputy Call Center Manager", "Call center supervisor"],
    },
    "return_orders": {
        "title": "Return Orders",
        "description": "Open the Return Orders page. Call Center and management see every branch, others their own.",
        "roles": [
            "Bransh Manager",
            "POSNext Branch Manager",
            "Assistant branch manager",
            "Branch supervisor",
            "Call center manager",
            "Deputy Call Center Manager",
            "Call center supervisor",
            "CallCenterAgent",
            "POSNext Operations Manager",
        ],
    },
    "item_manager": {
        "title": "Item Manager",
        "description": "Open the Item Manager page, and add or change items and prices from it.",
        "roles": ["Item Manager", "Mumo Item Manager", "POSNext Operations Manager"],
    },
    "product_editor": {
        "title": "Product Editor",
        "description": "Open the Product Editor page, and add or change items and prices from it.",
        "roles": ["Item Manager", "Mumo Item Manager", "POSNext Operations Manager"],
    },
    "cash_difference_approval": {
        "title": "Cash Difference Approval",
        "description": "Approve the cash difference of a cashier shift closing.",
        "roles": [
            "Bransh Manager",
            "POSNext Branch Manager",
            "Assistant branch manager",
            "Branch supervisor",
            "Call center manager",
            "Deputy Call Center Manager",
            "Call center supervisor",
            "POSNext Operations Manager",
        ],
    },
}

ALWAYS_ALLOWED = ("System Manager", "POSNext Administrator")


def _allowed_roles(feature):
    if frappe.db.exists("POS Feature Access", feature):
        return set(
            frappe.get_all(
                "Has Role",
                filters={"parent": feature, "parenttype": "POS Feature Access"},
                pluck="role",
            )
        )
    return set(DEFAULT_FEATURES.get(feature, {}).get("roles", []))


def has_feature_access(feature, user=None):
    """True if the user holds one of the roles allowed for this POS feature."""
    user = user or frappe.session.user
    if user == "Administrator":
        return True
    roles = set(frappe.get_roles(user))
    return bool(roles & (_allowed_roles(feature) | set(ALWAYS_ALLOWED)))


def require_feature(feature):
    if not has_feature_access(feature):
        frappe.throw(_("You are not allowed to use this feature."), frappe.PermissionError)


def require_any_feature(*features):
    """For an action that more than one page offers."""
    if not any(has_feature_access(feature) for feature in features):
        frappe.throw(_("You are not allowed to use this feature."), frappe.PermissionError)


def features_for_user(user=None):
    """{feature_key: bool} for every known feature, for the POS front end."""
    keys = set(DEFAULT_FEATURES) | set(frappe.get_all("POS Feature Access", pluck="name"))
    return {key: has_feature_access(key, user) for key in sorted(keys)}


@frappe.whitelist()
def get_feature_access():
    return features_for_user()


# POS pages and features that can be given to roles. "enforced" means the code already checks the
# feature (it is in DEFAULT_FEATURES); the others are listed so they can be set up, and they are
# wired to the code one by one.
_OTHER_FEATURES = [
    ("all_orders", "All Orders"),
    ("complete_orders", "Complete Orders"),
    ("complaints", "Complaints"),
    ("dispatcher", "Dispatcher"),
    ("live_orders", "Live Orders"),
    ("kds_stations", "Kitchen Stations"),
    ("kds_assembly", "Assembly"),
    ("kds_totals", "KDS Totals"),
    ("branch_return_approval", "Branch Return Approval"),
    ("call_center_return_approval", "Call Center Return Approval"),
    ("coupon_approval", "Coupon Approval"),
]


def get_catalog():
    catalog = [
        {"key": key, "title": data["title"], "description": data["description"], "enforced": 1}
        for key, data in DEFAULT_FEATURES.items()
    ]
    for key, title in _OTHER_FEATURES:
        if key not in DEFAULT_FEATURES:
            catalog.append(
                {"key": key, "title": title, "description": f"Use {title}.", "enforced": 0}
            )
    return catalog


@frappe.whitelist()
def get_feature_catalog():
    return get_catalog()
