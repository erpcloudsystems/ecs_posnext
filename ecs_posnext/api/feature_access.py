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
    "dispatcher_shortcut": {
        "title": "Dispatcher Shortcut",
        "description": "Show the Dispatcher in the side bar of the sale screen. It does not stop anyone "
        "who opens the page by its link.",
        "roles": [
            "Cashier",
            "Bransh Manager",
            "POSNext Branch Manager",
            "Assistant branch manager",
            "Branch supervisor",
            "Dispatcher",
            "Dispatch Manager",
            "Delivery Manager",
            "Call center manager",
            "Deputy Call Center Manager",
            "Call center supervisor",
            "POSNext Operations Manager",
        ],
    },
    "kitchen_shortcut": {
        "title": "Kitchen Shortcut",
        "description": "Show the kitchen screen (Assembly) in the side bar of the sale screen. It does not "
        "stop anyone who opens the page by its link.",
        "roles": [
            "Cashier",
            "Bransh Manager",
            "POSNext Branch Manager",
            "Assistant branch manager",
            "Branch supervisor",
            "Kitchen",
            "POSNext Operations Manager",
        ],
    },
    "return_to_desk": {
        "title": "Return To Desk",
        "description": "Show Return To Desk in the user menu of the POS.",
        "roles": [
            "Bransh Manager",
            "POSNext Branch Manager",
            "Assistant branch manager",
            "Branch supervisor",
            "Call center manager",
            "Deputy Call Center Manager",
            "Call center supervisor",
            "Mumo Accounts Manager",
            "POSNext Operations Manager",
        ],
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
    "close_own_shift": {
        "title": "Close Own Shift",
        "description": "Count and close a cashier shift opened under the same user, and approve its cash difference. "
        "Without it somebody else has to close the shift.",
        "roles": [],
    },
    "call_center_return_approval": {
        "title": "Call Center Return Approval",
        "description": "Approve or reject the return requests that branches send to the Call Center.",
        "roles": ["Call center manager", "Deputy Call Center Manager"],
    },
    "branch_return_approval": {
        "title": "Branch Return Approval",
        "description": "Approve or reject a branch return made after the time the kitchen allows.",
        "roles": ["POSNext Branch Manager", "Bransh Manager"],
    },
    "coupon_approval": {
        "title": "Coupon Approval",
        "description": "Approve or reject the compensation coupons asked for from Complaints.",
        "roles": ["Call center manager", "Deputy Call Center Manager"],
    },
    "customer_status_approval": {
        "title": "Customer Status Approval",
        "description": "Approve or reject a request to make a customer VIP or blacklisted.",
        "roles": ["Bransh Manager", "Deputy Call Center Manager"],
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


def require_feature(feature, message=None):
    if not has_feature_access(feature):
        frappe.throw(message or _("You are not allowed to use this feature."), frappe.PermissionError)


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
