<template>
	<Dialog
		v-model="show"
		:options="{ title: __(`Customer's Last Craftsman`), size: 'md' }"
	>
		<template #body-content>
			<!-- One visit's invoice, to look at only: no print, no cancel, no edit -->
			<div v-if="openVisit" class="flex flex-col gap-3" data-testid="visit-invoice">
				<div class="flex items-center justify-between gap-2">
					<Button variant="subtle" @click="closeVisit">{{ __('Back') }}</Button>
					<span class="text-sm font-semibold text-gray-600" dir="ltr">{{ formatVisitDate(openVisit.date) }}</span>
				</div>

				<p v-if="invoiceLoading" class="py-8 text-center text-sm text-gray-500">{{ __('Loading...') }}</p>
				<div
					v-else-if="invoiceError"
					class="bg-red-50 border border-red-200 rounded-lg p-3 text-sm text-red-700 text-start"
				>
					{{ invoiceError }}
				</div>

				<template v-else-if="invoice">
					<div class="text-start">
						<p class="text-base font-bold text-gray-900">{{ invoice.customer_name }}</p>
						<p class="text-xs text-gray-500">
							<span dir="ltr">{{ invoice.invoice }}</span>
							<span v-if="invoice.branch"> · {{ invoice.branch }}</span>
						</p>
					</div>

					<div
						:class="[
							'rounded-lg border p-3 text-sm font-semibold text-start',
							invoice.total_discount > 0
								? 'bg-orange-50 border-orange-200 text-orange-800'
								: 'bg-gray-50 border-gray-200 text-gray-700'
						]"
					>
						{{
							invoice.total_discount > 0
								? __('This invoice has a discount: {0}', [money(invoice.total_discount)])
								: __('No discount on this invoice')
						}}
					</div>

					<div>
						<p class="mb-1 text-xs font-medium text-gray-500 text-start">{{ __('Services') }}</p>
						<div class="border border-gray-200 rounded-lg divide-y divide-gray-200 max-h-[40vh] overflow-y-auto">
							<div
								v-for="(item, index) in invoice.items"
								:key="index"
								class="flex items-start justify-between gap-3 p-3"
							>
								<div class="min-w-0 text-start">
									<p class="text-sm font-semibold text-gray-900">
										{{ item.item_name }}
										<span v-if="item.qty !== 1" class="text-gray-500" dir="ltr">× {{ item.qty }}</span>
									</p>
									<p v-if="item.craftsman" class="text-xs text-gray-500">{{ item.craftsman }}</p>
									<p v-if="item.discount > 0" class="text-xs font-medium text-orange-700">
										{{ __('Discount') }}: {{ money(item.discount) }}
									</p>
								</div>
								<div class="flex-shrink-0 text-end">
									<p class="text-sm font-semibold text-gray-900">{{ money(item.amount) }}</p>
									<p v-if="item.discount > 0" class="text-xs text-gray-400 line-through">
										{{ money(item.price * item.qty) }}
									</p>
								</div>
							</div>
						</div>
					</div>

					<div class="flex flex-col gap-1 rounded-lg bg-gray-50 border border-gray-200 p-3 text-sm">
						<div v-for="line in totals" :key="line.label" class="flex justify-between gap-3">
							<span class="text-gray-600">{{ line.label }}</span>
							<span :class="line.discount ? 'font-medium text-orange-700' : 'font-medium text-gray-900'">
								{{ money(line.value) }}
							</span>
						</div>
						<div class="flex justify-between gap-3 border-t border-gray-300 pt-1 text-base font-bold text-gray-900">
							<span>{{ __('Grand Total') }}</span>
							<span>{{ money(invoice.grand_total) }}</span>
						</div>
					</div>
				</template>
			</div>

			<div v-else class="flex flex-col gap-3">
				<label for="last-craftsman-mobile" class="block text-start text-sm font-medium text-gray-700">
					{{ __('Customer Mobile Number') }}
				</label>
				<div class="flex gap-2">
					<input
						id="last-craftsman-mobile"
						ref="mobileInput"
						v-model="mobileNo"
						type="tel"
						inputmode="tel"
						dir="ltr"
						autocomplete="off"
						placeholder="01xxxxxxxxx"
						class="flex-1 min-w-0 h-11 px-3 border border-gray-300 rounded-lg text-base text-start focus:outline-none focus:ring-2 focus:ring-blue-500"
						@keydown.enter.prevent="search"
					/>
					<Button variant="solid" size="lg" :loading="loading" :disabled="!mobileNo.trim()" @click="search">
						{{ __('Search') }}
					</Button>
				</div>

				<div
					v-if="error"
					class="bg-red-50 border border-red-200 rounded-lg p-3 text-sm text-red-700 text-start"
				>
					{{ error }}
				</div>

				<template v-else-if="result">
					<!-- A craftsman's name opens that visit's invoice -->
					<div v-if="result.visits.length" class="flex flex-col gap-2">
						<p class="text-xs font-medium text-gray-500 text-start">{{ __('Last Visits') }}</p>
						<div
							v-for="(visit, index) in result.visits"
							:key="index"
							:class="[
								'flex items-center justify-between gap-3 rounded-lg border p-3',
								index === 0 ? 'bg-teal-50 border-teal-200' : 'bg-white border-gray-200'
							]"
						>
							<div class="min-w-0 text-start">
								<button
									v-for="name in visit.craftsmen"
									:key="name"
									type="button"
									:title="__('View Invoice')"
									:class="[
										'block text-start font-bold text-blue-700 underline underline-offset-4 hover:text-blue-900 focus:outline-none focus:ring-2 focus:ring-blue-500 rounded',
										index === 0 ? 'text-lg' : 'text-base'
									]"
									@click="viewVisit(visit)"
								>
									{{ name }}
								</button>
								<p v-if="index === 0" class="text-xs font-medium text-teal-700">{{ __('Last Visit') }}</p>
							</div>
							<span class="flex-shrink-0 text-sm font-semibold text-gray-600" dir="ltr">
								{{ formatVisitDate(visit.date) }}
							</span>
						</div>
					</div>
					<div
						v-else
						class="bg-amber-50 border border-amber-200 rounded-lg p-3 text-sm text-amber-800 text-start"
					>
						{{
							result.customer_found
								? __('This customer has no invoices with a craftsman')
								: __('No customer is registered with this number')
						}}
					</div>
				</template>
			</div>
		</template>
	</Dialog>
</template>

<script setup>
/**
 * LastCraftsmanDialog - who served a customer on their latest visits.
 *
 * The cashier types the customer's mobile number; the server returns the
 * customer's last 5 visits with a craftsman, each with its date and the
 * craftsman name(s). Pressing a name shows that visit's invoice - services and
 * discount - inside the same dialog. It is a view only: nothing here prints,
 * edits or cancels an invoice.
 */
import { call } from "@/utils/apiWrapper"
import { formatCurrency } from "@/utils/currency"
import { parseError } from "@/utils/errorHandler"
import { Button, Dialog } from "frappe-ui"
import { computed, nextTick, ref, watch } from "vue"

const props = defineProps({
	modelValue: Boolean,
})

const emit = defineEmits(["update:modelValue"])

const show = computed({
	get: () => props.modelValue,
	set: (val) => emit("update:modelValue", val),
})

const mobileNo = ref("")
const result = ref(null)
const error = ref("")
const loading = ref(false)
const mobileInput = ref(null)

// The visit whose invoice is open, and what the server returned for it
const openVisit = ref(null)
const invoice = ref(null)
const invoiceError = ref("")
const invoiceLoading = ref(false)

const money = (amount) => formatCurrency(amount, invoice.value?.currency)

// Lines above the grand total; a line that is zero is left out
const totals = computed(() => {
	const inv = invoice.value
	// Without a discount or taxes the grand total alone says it all
	if (!inv || !(inv.total_discount || inv.taxes)) return []
	return [
		{ label: __("Total Before Discount"), value: inv.subtotal },
		{ label: __("Discount on Services"), value: inv.item_discount, discount: true },
		{ label: __("Discount on Invoice"), value: inv.invoice_discount, discount: true },
		{ label: __("Taxes"), value: inv.taxes },
	].filter((line) => line.value)
})

async function viewVisit(visit) {
	openVisit.value = visit
	invoice.value = null
	invoiceError.value = ""
	invoiceLoading.value = true
	try {
		const data = await call("ecs_posnext.api.craftsmen.get_visit_invoice", {
			invoice: visit.invoice,
			mobile_no: mobileNo.value.trim(),
		})
		// Ignore an answer that arrives after Back or after another visit was opened
		if (openVisit.value === visit) invoice.value = data
	} catch (err) {
		if (openVisit.value === visit) invoiceError.value = parseError(err).message
	} finally {
		if (openVisit.value === visit) invoiceLoading.value = false
	}
}

function closeVisit() {
	openVisit.value = null
	invoice.value = null
	invoiceError.value = ""
	invoiceLoading.value = false
}

// "2026-10-21" -> "21/10/2026", the way dates are written in the branches
function formatVisitDate(date) {
	const [year, month, day] = String(date || "").split("-")
	return day && month && year ? `${day}/${month}/${year}` : date
}

async function search() {
	if (loading.value || !mobileNo.value.trim()) return

	loading.value = true
	error.value = ""
	result.value = null
	try {
		result.value = await call("ecs_posnext.api.craftsmen.get_last_craftsman", {
			mobile_no: mobileNo.value.trim(),
		})
	} catch (err) {
		error.value = parseError(err).message
	} finally {
		loading.value = false
	}
}

// A result belongs to the number it was searched for: clear it once the
// number is edited, so it is never read against a different customer
watch(mobileNo, () => {
	result.value = null
	error.value = ""
})

// Start clean on every open, with the cursor in the number field
watch(
	() => props.modelValue,
	(isOpen) => {
		closeVisit()
		if (!isOpen) return
		mobileNo.value = ""
		result.value = null
		error.value = ""
		nextTick(() => setTimeout(() => mobileInput.value?.focus(), 50))
	},
)
</script>
