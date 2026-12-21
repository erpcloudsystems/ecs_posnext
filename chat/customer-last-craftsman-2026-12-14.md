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
- **Nothing from the invoice is shown**: no number, date, branch, amount or services. (Superseded by the update below: the date is now shown.)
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

## Update: last 5 visits with the date
Asked on 2026-12-14 after the first version: show the invoice date next to the craftsman and list the customer's last 5 invoices. The code was written that day, but the session ended (usage limit) while it was being tested. It stayed on the Development bench only until it was tested, documented and pushed on 2026-12-21.

### What changed
- **`ecs_posnext/api/craftsmen.py`:** `get_last_craftsman` now returns `{customer_found, visits: [{date, craftsmen}]}`, newest first, at most `VISITS_SHOWN` (5) visits with a craftsman. Same rules as before: submitted, non-return Sales Invoices in any branch, craftsmen from item rows then Sales Team, invoices of every customer sharing the number taken together.
- **`LastCraftsmanDialog.vue`:** a "Last Visits" list. Each row shows the craftsman name(s) and the invoice date as `DD/MM/YYYY`; the newest row is highlighted and marked "Last Visit". Two invoices on the same day are two rows.
- **`ar.csv`:** "Last Visits" (آخر الزيارات) and "Last Visit" (آخر زيارة).

### Decisions (agreed with the user)
- Only the date and the name(s) come from each invoice: still no number, amount, branch or services.
- Fewer than 5 visits shows what there is.

### Verification (2026-12-21)
Called on the site data as Administrator:
- `+20-01020848432` and `01222138076` (the two numbers with the most invoices): 5 visits each, newest first, with dates and one craftsman per visit.
- `01000000000`: `customer_found: false`, no visits.
- The current bundle (built 2026-12-21) contains the new dialog. Still not tried by hand in the POS.
