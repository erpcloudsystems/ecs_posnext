frappe.ui.form.on("POS Feature Access", {
    onload(frm) {
        frappe.call({ method: "ecs_posnext.api.feature_access.get_feature_catalog" }).then((r) => {
            const catalog = r.message || []
            frm.feature_catalog = catalog
            const options = [{ label: "", value: "" }].concat(
                catalog.map((c) => ({ label: c.title, value: c.key })),
            )
            frm.set_df_property("feature_key", "options", options)
            frm.refresh_field("feature_key")
        })
    },
    feature_key(frm) {
        const entry = (frm.feature_catalog || []).find((c) => c.key === frm.doc.feature_key)
        if (!entry) return
        frm.set_value({ title: entry.title, description: entry.description, enforced: entry.enforced })
    },
})
