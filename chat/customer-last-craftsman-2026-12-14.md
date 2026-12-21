# Customer's Last Craftsman - 2026-12-14

## Summary
Customers often ask for the craftsman who served them last time. Added a POS sidebar entry, directly below Reports, that takes the customer's mobile number and shows only that craftsman's name.

The first plan was a Script Report listed inside the Reports dialog. The user asked for its own tab under Reports instead, so it became a sidebar icon with its own dialog and endpoint.

## Changes Made

### New: `ecs_posnext/api/craftsmen.py`
`get_last_craftsman(mobile_no)` returns `{customer_found, craftsmen: [names]}`:
- **Role check:** POSNext Cashier, Branch Manager or System Manager. A whitelisted method bypasses DocType permissions, and this one reads invoices across every branch.
- **Number:** Arabic-Indic and Persian digits are converted and non-digits dropped. At least 10 digits are required. Customers are matched on `right(regexp_replace(mobile_no, '[^0-9]', ''), 10)`.
- **Last visit:** the latest submitted, non-return Sales Invoice of any matching customer that has a craftsman on an item row or in the Sales Team. A craftsman is a Sales Person whose Employee has `CRAFTSMAN_DESIGNATION`, imported from `pos_profile.py`.
- **Names:** that invoice's craftsmen, item rows first, then Sales Team, without duplicates.
- **Separate module:** it is a new module rather than part of `customers.py` because the web workers have already imported `customers.py`. A new function there needs a restart, while a new module is imported on its first call.

### New: `POS/src/components/reports/LastCraftsmanDialog.vue`
A frappe-ui `Dialog` with a phone field and a Search button; Enter also searches. It shows:
- the name(s) in a teal box when found;
- "No customer is registered with this number" or "This customer has no invoices with a craftsman" when not;
- server errors through `parseError`.

The result is cleared when the number is edited, so it is never read against a different customer. The dialog resets and focuses the field each time it opens. Calls go through `call` from `@/utils/apiWrapper`.

### `POS/src/components/pos/ManagementSlider.vue`
New `scissors` button after Reports, emitting `last-craftsman`.

### `POS/src/pages/POSSale.vue`
Imports and renders `LastCraftsmanDialog`, adds `showLastCraftsman`, and handles `last-craftsman` in `handleManagementMenuClick`.

### `ecs_posnext/translations/ar.csv`
Eight strings: the title, labels, the two empty-result messages and the two server errors.

## Decisions (agreed with the user)
- **Craftsman = `صنايعى` designation only.** A pedicure-only or shampoo-only visit is skipped and the lookup goes back to the last visit that had a craftsman.
- **All branches**, not only the cashier's.
- **Several craftsmen on the last visit:** all names are shown. This happens on about 6% of invoices.
- **Nothing from the invoice is shown**: no number, date, branch, amount or services.
- **Current designation:** the employee's designation is read as it is now, so someone who has since moved out of `صنايعى` no longer counts for older visits.

## Files Modified
- `ecs_posnext/api/craftsmen.py` (new)
- `POS/src/components/reports/LastCraftsmanDialog.vue` (new)
- `POS/src/components/pos/ManagementSlider.vue`
- `POS/src/pages/POSSale.vue`
- `ecs_posnext/translations/ar.csv`
- Built bundle: `ecs_posnext/public/pos/*` and `ecs_posnext/www/pos.html`

## Verification
Ran against the site data from a standalone script:
- **Number formats:** the plain number, `+20-` form and Arabic digits all return the same craftsman.
- **Errors:** a short number raises the 10-digit message, and an unknown number returns `customer_found: false`.
- **Last visit pedicure-only:** the lookup skips to the earlier craftsman visit.
- **Two craftsmen on the last visit:** both names come back in invoice order.
- **Only a technical manager on the invoices:** the customer is found and no craftsman is returned.
- **Permissions:** a user without the roles gets a PermissionError.
- **Speed:** about 0.1s per lookup.
- **Live server:** returns 403 for the new method as a guest, against 417 for a nonexistent one, so the workers loaded the new module without a restart.
- **Lint and build:** `biome lint` is clean on the new dialog and the sidebar, and `yarn build` passes.
- **Not yet tried by hand in the POS.**
