# Site Switches for Client-Specific POS Screens - 2026-12-21

## Summary
ecs_posnext is shared by several clients (carnielli's customisations were moved out for that reason). Four screens made for Hesham Rabea had been pushed to `develop` without a switch, so every client deploying `develop` would get them, including a Customer's Last Craftsman icon that depends on HRG's custom field and designation. The user wants them on Hesham Rabea only. Each is now behind a hook, following the `posnext_disable_returns` switch (TASK-2026-02052), and `ecs_heshamrabea/hooks.py` turns the four on.

## Changes Made

### `ecs_posnext/api/utilities.py`
- `SITE_FEATURE_HOOKS`: feature -> hook name (`posnext_last_craftsman`, `posnext_multiple_payment`, `posnext_search_number_to_mobile`, `posnext_arabic_birthday_months`).
- `site_feature_enabled(feature)`: `any(frappe.get_hooks(hook))`.
- `site_feature_settings()`: `{"enable_<feature>": 0/1}` for all of them.

### Settings sent to the screen
`bootstrap._get_pos_settings` and `pos_settings.get_pos_settings` add `site_feature_settings()` next to `disable_returns`.

### `ecs_posnext/api/craftsmen.py`
`get_last_craftsman` raises `PermissionError` ("Customer's Last Craftsman is not enabled on this site.") when the switch is off, before the role check. Translation added to `ar.csv`.

### Screen
- `stores/posSettings.js`: `lastCraftsmanEnabled`, `multiplePaymentEnabled`, `searchNumberToMobile`, `arabicBirthdayMonths`.
- `ManagementSlider.vue`: the scissors button has `v-if="settingsStore.lastCraftsmanEnabled"`.
- `PaymentDialog.vue`: the Multiple Payment button also needs `settingsStore.multiplePaymentEnabled`.
- `CreateCustomerDialog.vue`:
  - Switch off: the earlier Month `<select>` (month names through `__()`), and the earlier `initialName` watcher that puts the search text in the name.
  - Switch on: the month grid, and `applyInitialText` on every open (number -> mobile field).
  - `MONTHS` now carries both `label` (translated English name) and `name` (Arabic name).

## Decisions / Notes
- Off by default, so other clients get exactly the POS they had before these four screens.
- No server change was needed for Multiple Payment: it only hides the button.
- Running web workers keep the old `bootstrap.py` / `pos_settings.py` until they are restarted. The new screen reads missing flags as off, so on a server with the new bundle and old workers the four screens are hidden until `bench restart`.
- Deploy ecs_posnext and ecs_heshamrabea together. New ecs_posnext with old ecs_heshamrabea hides the four screens on HRG.

## Files Modified
- `ecs_posnext/api/utilities.py`, `ecs_posnext/api/bootstrap.py`, `ecs_posnext/pos_next/doctype/pos_settings/pos_settings.py`, `ecs_posnext/api/craftsmen.py`, `ecs_posnext/translations/ar.csv`
- `POS/src/stores/posSettings.js`, `POS/src/components/pos/ManagementSlider.vue`, `POS/src/components/sale/PaymentDialog.vue`, `POS/src/components/sale/CreateCustomerDialog.vue`
- Built bundle: `ecs_posnext/public/pos/*` and `ecs_posnext/www/pos.html`
- `ecs_heshamrabea/hooks.py` (the four hooks)

## Verification
- On the site data, from a fresh console: HRG gets all four flags as 1 from `site_feature_settings()`, `get_pos_settings()` and `bootstrap._get_pos_settings()` (the last one swallows errors, so it was checked on its own). `get_last_craftsman` returns 5 visits.
- With `frappe.get_hooks` patched to return nothing (another client): all four flags are 0 and `get_last_craftsman` is refused.
- A temporary vitest/jsdom test (deleted after the run) mounted `CreateCustomerDialog` and `ManagementSlider` in both states:
  - Off: a number typed in the search lands in the name, the Month field is a dropdown with January … December and no Arabic names, and there is no scissors icon.
  - On: the number lands in the mobile field, there is no Month dropdown, the grid shows يناير … ديسمبر, and the scissors icon is there.
- Existing vitest suite: 8 files, 57 tests pass. `biome lint` counts on the four screen files are back to what they were. The build passes.
- Not tried by hand in the POS.
