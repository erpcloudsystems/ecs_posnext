# Phone Number from Customer Search Pre-fills the Mobile Field - 2026-12-14

## Summary
A cashier searching a customer by phone number who finds none presses **Add**, and the create-customer dialog used to open with the number in the **name** field. A phone number now goes in the mobile field, and anything else is still the name.

## Changes Made

### `POS/src/components/sale/CreateCustomerDialog.vue`
- Removed the `initialName` watcher that copied the search text into `customer_name` unconditionally.
- New `applyInitialText(text)`: if the trimmed text matches `^\+?[\d\s-]+$` and contains a digit, it sets `phoneNumber` with spaces and dashes removed. Otherwise it sets `customer_name`. Arabic-Indic (٠-٩) and Persian (۰-۹) digits are converted first by `toLatinDigits`.
- The `modelValue` watcher calls it on every open, except in edit mode. It then runs `updateMobileNumber()` after `loadDialogData()` resolves, in a `finally`, because the country code comes from the POS Profile and `mobile_no` is stored as `code-number`. If the code is still empty at that point, `+20` is used, the same fallback the dialog uses elsewhere.

## Decisions
- **Apply on open, not on change.** The old watcher fired only when `initialName` changed. Typing the same text twice in a row therefore opened the dialog empty the second time, since the store value had not changed.
- **No change to how the number is stored.** `+20-01xxxxxxxxx` is how every number entered in this dialog is saved (2,508 customers on the site).
- **A number typed with its country code (`+2010…`) is left as typed** in the phone box, where the cashier can see and correct it. Cashiers in Egypt search with the local `01…` form.
- `CustomerDialog.vue` opens the same dialog without `initial-name`, so its behaviour is unchanged.

## Files Modified
- `POS/src/components/sale/CreateCustomerDialog.vue`
- Built bundle: `ecs_posnext/public/pos/*` and `ecs_posnext/www/pos.html`

## Verification
- The detection logic was run under node on sample inputs. Phone: `015589853985`, `0155 898 5398`, `0155-898-5398`, `٠١٥٥٨٩٨٥٣٩٨٥`. Name: `Adel`, `عادل محمد`, `Adel 2`, `--`.
- `biome lint` reports 3 `noAssignInExpressions` errors. They are the same as on the `HEAD` version, which had a fourth in the removed watcher.
- `yarn build` passes.
- Not yet tried by hand on a till.
