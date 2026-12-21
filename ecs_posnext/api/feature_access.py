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


def features_for_user(user=None):
    """{feature_key: bool} for every known feature, for the POS front end."""
    keys = set(DEFAULT_FEATURES) | set(frappe.get_all("POS Feature Access", pluck="name"))
    return {key: has_feature_access(key, user) for key in sorted(keys)}


@frappe.whitelist()
def get_feature_access():
    return features_for_user()
