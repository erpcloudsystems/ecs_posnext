<template>
	<Dialog
		v-model="show"
		:options="{ title: __('Invoice Details'), size: '5xl' }"
	>
		<template #body-content>
			<div v-if="loading" class="text-center py-12">
				<div class="animate-spin rounded-full h-10 w-10 border-b-2 border-blue-500 mx-auto"></div>
				<p class="mt-3 text-sm text-gray-500">{{ __('Loading invoice details...') }}</p>
			</div>

			<div v-else-if="invoiceData" class="flex flex-col gap-6">
				<!-- Invoice Header -->
				<div class="bg-gradient-to-r from-indigo-50 to-blue-50 rounded-lg p-4 md:p-5 border border-indigo-100">
					<div class="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
						<div class="flex-1">
							<div class="flex items-center gap-3 mb-2 flex-wrap">
								<h3 class="text-lg md:text-xl font-bold text-gray-900">{{ order.number || invoiceData.name }}</h3>
								<span v-if="order.number" class="text-sm text-gray-600">{{ invoiceData.name }}</span>
								<span
									v-if="invoiceData.is_return"
									class="px-3 py-1 text-xs font-semibold rounded-full bg-red-100 text-red-800"
								>
									{{ __('Return Invoice') }}
								</span>
								<span
									v-else
									:class="[
										'px-3 py-1 text-xs font-semibold rounded-full',
										statusClass || getInvoiceStatusColor(invoiceData)
									]"
								>
									{{ __(status || invoiceData.status) }}
								</span>
							</div>
							<div class="grid grid-cols-1 sm:grid-cols-2 gap-2 text-sm">
								<div class="text-start">
									<span class="text-gray-600">{{ __('Customer:') }}</span>
									<span class="ms-2 font-semibold text-gray-900">{{ invoiceData.customer_name || invoiceData.customer }}</span>
								</div>
								<div class="text-start">
									<span class="text-gray-600">{{ __('Date:') }}</span>
									<span class="ms-2 font-medium text-gray-900">{{ formatDate(invoiceData.posting_date) }} {{ formatTime(invoiceData.posting_time) }}</span>
								</div>
								<div v-for="line in infoLines" :key="line.label" class="text-start">
									<span class="text-gray-600">{{ line.label }}:</span>
									<span class="ms-2 font-medium text-gray-900" :dir="line.ltr ? 'ltr' : undefined">{{ line.value }}</span>
								</div>
							</div>
						</div>
						<div class="text-start sm:text-end">
							<div class="text-xs text-gray-500 mb-1">{{ __('Grand Total') }}</div>
							<div class="text-xl md:text-2xl font-bold text-indigo-600">
								{{ formatCurrency(order.total ?? invoiceData.grand_total) }}
							</div>
						</div>
					</div>
				</div>

				<!-- Return Type Notice: Added to Customer Credit (no payments, negative outstanding) -->
				<div v-if="order.customer_credit" class="bg-gradient-to-r rtl:bg-gradient-to-l from-blue-50 to-indigo-50 rounded-lg p-4 border border-blue-200">
					<div class="flex items-start gap-3">
						<div class="w-8 h-8 rounded-full bg-blue-200 flex items-center justify-center flex-shrink-0">
							<svg class="w-4 h-4 text-blue-700" fill="none" stroke="currentColor" viewBox="0 0 24 24">
								<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 003-3V8a3 3 0 00-3-3H6a3 3 0 00-3 3v8a3 3 0 003 3z"/>
							</svg>
						</div>
						<div class="text-start flex-1">
							<h4 class="text-sm font-semibold text-blue-900">{{ __('Added to Customer Credit') }}</h4>
							<p class="text-xs text-blue-700 mt-1">
								{{ __('The return amount was added to the customer credit balance. No cash refund was given.') }}
							</p>
						</div>
					</div>
				</div>

				<!-- Return Type Notice: Cash Refund (has payments) -->
				<div v-else-if="invoiceData.is_return && order.payments.length" class="bg-gradient-to-r rtl:bg-gradient-to-l from-green-50 to-emerald-50 rounded-lg p-4 border border-green-200">
					<div class="flex items-start gap-3">
						<div class="w-8 h-8 rounded-full bg-green-200 flex items-center justify-center flex-shrink-0">
							<svg class="w-4 h-4 text-green-700" fill="none" stroke="currentColor" viewBox="0 0 24 24">
								<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 9V7a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2m2 4h10a2 2 0 002-2v-6a2 2 0 00-2-2H9a2 2 0 00-2 2v6a2 2 0 002 2zm7-5a2 2 0 11-4 0 2 2 0 014 0z"/>
							</svg>
						</div>
						<div class="text-start flex-1">
							<h4 class="text-sm font-semibold text-green-900">{{ __('Refunded to the customer') }}</h4>
							<p class="text-xs text-green-700 mt-1">
								{{ order.payments.map((p) => `${p.mode_of_payment}: ${formatCurrency(Math.abs(p.amount))}`).join(' + ') }}
							</p>
						</div>
					</div>
				</div>

				<!-- Pay on Account Notice (for original credit sales) -->
				<div v-else-if="order.due > 0.01" class="bg-gradient-to-r rtl:bg-gradient-to-l from-amber-50 to-orange-50 rounded-lg p-4 border border-amber-200">
					<div class="flex items-start gap-3">
						<div class="w-8 h-8 rounded-full bg-amber-200 flex items-center justify-center flex-shrink-0">
							<svg class="w-4 h-4 text-amber-700" fill="none" stroke="currentColor" viewBox="0 0 24 24">
								<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
							</svg>
						</div>
						<div class="text-start flex-1">
							<h4 class="text-sm font-semibold text-amber-900">{{ __('Not fully paid') }}</h4>
							<p class="text-xs text-amber-700 mt-1">
								{{ __('Still to collect: {0}', [formatCurrency(order.due)]) }}
							</p>
						</div>
					</div>
				</div>

				<!-- Items Section -->
				<div>
					<h4 class="text-sm font-semibold text-gray-700 mb-3 flex items-center">
						<svg class="w-4 h-4 me-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
							<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h16"/>
						</svg>
						{{ __('Items') }}
					</h4>
					<div v-for="part in parts" :key="part.key" class="mb-4 last:mb-0">
					<div v-if="part.title" class="mb-2 text-sm font-semibold text-indigo-700">{{ part.title }}</div>
					<!-- Mobile Cards View -->
					<div class="md:hidden flex flex-col gap-3">
						<div
							v-for="(item, idx) in part.items"
							:key="idx"
							class="bg-white border border-gray-200 rounded-lg p-3"
						>
							<!-- Item Name & Amount Row -->
							<div class="flex items-center justify-between gap-3 mb-2">
								<div class="flex-1 min-w-0 text-center">
									<div class="text-sm font-semibold text-gray-900">{{ item.item_name }}</div>
									<div class="text-xs text-gray-500">{{ item.item_code }}</div>
									<ComboComponentsTree :components="item.custom_selected_components" class="mt-1 text-start" />
									<span v-if="item.returned" class="inline-block mt-1 px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-xs font-semibold">{{ __('Returned') }}: {{ item.returned }}</span>
									<span v-if="item.handling && !item.contents?.length" :class="handlingOf(item.handling).class" class="inline-block mt-1 px-1.5 py-0.5 rounded text-xs font-semibold">{{ handlingOf(item.handling).label }}</span>
									<div v-for="(c, ci) in item.contents || []" :key="'c' + ci" class="mt-1 text-xs text-gray-700">
										{{ c.item_name }} × {{ c.quantity }}
										<span :class="handlingOf(c.handling).class" class="px-1.5 py-0.5 rounded font-semibold">{{ handlingOf(c.handling).label }}</span>
									</div>
								</div>
							</div>
							<!-- Details Grid -->
							<div class="grid grid-cols-3 gap-2 text-center border-t border-gray-100 pt-2">
								<div>
									<div class="text-xs text-gray-500">{{ __('Qty') }}</div>
									<div class="text-sm font-medium text-gray-900">{{ item.quantity }}</div>
								</div>
								<div>
									<div class="text-xs text-gray-500">{{ __('Rate') }}</div>
									<div class="text-sm font-medium text-gray-900">{{ formatCurrency(item.rate) }}</div>
								</div>
								<div>
									<div class="text-xs text-gray-500">{{ __('Amount') }}</div>
									<div class="text-sm font-semibold text-gray-900">{{ formatCurrency(item.amount) }}</div>
								</div>
							</div>
							<!-- Discount Row (if applicable) -->
							<div v-if="item.discount_percentage" class="text-center text-xs text-orange-600 mt-2 pt-2 border-t border-gray-100">
								{{ __('Discount:') }} {{ item.discount_percentage }}%
							</div>
						</div>
					</div>
					<!-- Desktop Table View -->
					<div class="hidden md:block border border-gray-200 rounded-lg overflow-hidden">
						<table class="min-w-full divide-y divide-gray-200">
							<thead class="bg-gray-50">
								<tr>
									<th class="px-4 py-3 text-center text-xs font-semibold text-gray-600 uppercase tracking-wider">{{ __('Item') }}</th>
									<th class="px-4 py-3 text-center text-xs font-semibold text-gray-600 uppercase tracking-wider">{{ __('Qty') }}</th>
									<th class="px-4 py-3 text-center text-xs font-semibold text-gray-600 uppercase tracking-wider">{{ __('Rate') }}</th>
									<th class="px-4 py-3 text-center text-xs font-semibold text-gray-600 uppercase tracking-wider">{{ __('Discount') }}</th>
									<th class="px-4 py-3 text-center text-xs font-semibold text-gray-600 uppercase tracking-wider">{{ __('Amount') }}</th>
								</tr>
							</thead>
							<tbody class="bg-white divide-y divide-gray-200">
								<tr v-for="(item, idx) in part.items" :key="idx" class="hover:bg-gray-50">
									<td class="px-4 py-3 text-center">
										<div class="text-sm font-medium text-gray-900">{{ item.item_name }}</div>
										<div class="text-xs text-gray-500">{{ item.item_code }}</div>
										<ComboComponentsTree :components="item.custom_selected_components" class="mt-1 text-start inline-block" />
										<span v-if="item.returned" class="inline-block mt-1 px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-xs font-semibold">{{ __('Returned') }}: {{ item.returned }}</span>
										<span v-if="item.handling && !item.contents?.length" :class="handlingOf(item.handling).class" class="inline-block mt-1 px-1.5 py-0.5 rounded text-xs font-semibold">{{ handlingOf(item.handling).label }}</span>
										<div v-for="(c, ci) in item.contents || []" :key="'c' + ci" class="mt-1 text-xs text-gray-700">
											{{ c.item_name }} × {{ c.quantity }}
											<span :class="handlingOf(c.handling).class" class="px-1.5 py-0.5 rounded font-semibold">{{ handlingOf(c.handling).label }}</span>
										</div>
									</td>
									<td class="px-4 py-3 text-center text-sm text-gray-900">{{ item.quantity }}</td>
									<td class="px-4 py-3 text-center text-sm text-gray-900">{{ formatCurrency(item.rate) }}</td>
									<td class="px-4 py-3 text-center text-sm text-gray-600">
										{{ item.discount_percentage ? `${item.discount_percentage}%` : '-' }}
									</td>
									<td class="px-4 py-3 text-center text-sm font-semibold text-gray-900">{{ formatCurrency(item.amount) }}</td>
								</tr>
							</tbody>
						</table>
					</div>
					</div>
				</div>

				<!-- Totals Section -->
				<div class="grid grid-cols-1 md:grid-cols-2 gap-4 md:gap-6">
					<!-- Payment Info -->
					<div v-if="order.payments.length">
						<h4 class="text-sm font-semibold text-gray-700 mb-3 flex items-center">
							<svg class="w-4 h-4 me-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
								<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 003-3V8a3 3 0 00-3-3H6a3 3 0 00-3 3v8a3 3 0 003 3z"/>
							</svg>
							{{ __('Payments') }}
						</h4>
						<div class="flex flex-col gap-2">
							<div
								v-for="(payment, idx) in order.payments"
								:key="idx"
								class="flex justify-between items-center p-3 bg-green-50 border border-green-200 rounded-lg"
							>
								<div class="text-start">
									<div class="text-sm font-medium text-gray-900">{{ payment.mode_of_payment }}</div>
									<div v-if="payment.account" class="text-xs text-gray-500">{{ payment.account }}</div>
								</div>
								<div class="text-sm font-semibold text-green-700">{{ formatCurrency(payment.amount) }}</div>
							</div>
						</div>
					</div>

					<!-- Summary -->
					<div>
						<h4 class="text-sm font-semibold text-gray-700 mb-3 text-start">{{ __('Summary') }}</h4>
						<div class="flex flex-col gap-2 bg-gray-50 p-4 rounded-lg border border-gray-200">
							<div class="flex justify-between text-sm">
								<span class="text-gray-600">{{ __('Net Total:') }}</span>
								<span class="font-medium text-gray-900">{{ formatCurrency(invoiceData.net_total || invoiceData.total) }}</span>
							</div>
							<div v-for="(charge, i) in order.charges" :key="'t' + i" class="flex justify-between gap-3 text-sm">
								<span class="text-gray-600">{{ __(charge.label) }}:</span>
								<span class="font-medium text-gray-900">{{ formatCurrency(charge.amount) }}</span>
							</div>
							<div v-if="invoiceData.discount_amount" class="flex justify-between text-sm">
								<span class="text-gray-600">{{ __('Discount:') }}</span>
								<span class="font-medium text-red-600">-{{ formatCurrency(invoiceData.discount_amount) }}</span>
							</div>
							<div v-for="add in order.additions || []" :key="add.name" class="flex justify-between text-sm">
								<span class="text-gray-600">{{ __('Addition') }} {{ add.number }}:</span>
								<span class="font-medium text-gray-900">{{ formatCurrency(add.grand_total) }}</span>
							</div>
							<div class="pt-2 border-t border-gray-300 flex justify-between">
								<span class="font-semibold text-gray-900">{{ __('Grand Total:') }}</span>
								<span class="font-bold text-lg text-indigo-600">{{ formatCurrency(order.total ?? invoiceData.grand_total) }}</span>
							</div>
							<div v-if="order.returned_total" class="flex justify-between text-sm">
								<span class="text-gray-600">{{ __('Returned') }}:</span>
								<span class="font-semibold text-amber-700">-{{ formatCurrency(order.returned_total) }}</span>
							</div>
							<div v-if="paidTotal" class="flex justify-between text-sm">
								<span class="text-gray-600">{{ __('Paid Amount:') }}</span>
								<span class="font-semibold text-green-600">{{ formatCurrency(paidTotal) }}</span>
							</div>
							<!-- For return invoices with negative outstanding (credit to customer) -->
							<div v-if="order.customer_credit" class="flex justify-between text-sm">
								<span class="text-gray-600">{{ __('Customer Credit:') }}</span>
								<span class="font-semibold text-blue-600">{{ formatCurrency(Math.abs(invoiceData.outstanding_amount || invoiceData.grand_total)) }}</span>
							</div>
							<!-- For regular invoices with outstanding (customer owes) -->
							<div v-else-if="order.due > 0.01" class="flex justify-between text-sm">
								<span class="text-gray-600">{{ __('Outstanding:') }}</span>
								<span class="font-semibold text-orange-600">{{ formatCurrency(order.due) }}</span>
							</div>
						</div>
					</div>
				</div>

				<!-- Additional Info -->
				<div v-for="note in notes" :key="note.label" class="bg-gray-50 p-4 rounded-lg border border-gray-200">
					<h4 class="text-sm font-semibold text-gray-700 mb-2 text-start">{{ note.label }}</h4>
					<p class="text-sm text-gray-600 text-start">{{ note.text }}</p>
				</div>
			</div>

			<div v-else class="text-center py-12">
				<svg class="mx-auto h-12 w-12 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
					<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
				</svg>
				<p class="mt-2 text-sm text-gray-500">{{ __('Failed to load invoice details') }}</p>
			</div>
		</template>
		<template #actions>
			<div class="flex justify-between items-center w-full">
				<Button variant="subtle" @click="show = false">
					{{ __('Close') }}
				</Button>
				<Button v-if="canPrint" @click="handlePrint">
					<template #prefix>
						<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
							<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z"/>
						</svg>
					</template>
					{{ __('Print') }}
				</Button>
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import ComboComponentsTree from "@/components/common/ComboComponentsTree.vue"
import { useFormatters } from "@/composables/useFormatters"
import { DEFAULT_CURRENCY, formatCurrency as formatCurrencyUtil } from "@/utils/currency"
import { getInvoiceStatusColor } from "@/utils/invoice"
import { logger } from "@/utils/logger"
import { __ } from "@/utils/translation"
import { Button, Dialog, call } from "frappe-ui"
import { ref, watch, nextTick, computed } from "vue"

const log = logger.create('InvoiceDetailDialog')
const { formatDate, formatTime } = useFormatters()

const props = defineProps({
	modelValue: Boolean,
	invoiceName: String,
	posProfile: String,
	currency: {
		type: String,
		default: DEFAULT_CURRENCY,
	},
	// The screen's own wording of the order's state, when it has one
	status: { type: String, default: "" },
	statusClass: { type: String, default: "" },
	canPrint: { type: Boolean, default: true },
})

function formatCurrency(amount) {
	return formatCurrencyUtil(Number.parseFloat(amount || 0), invoiceData.value?.currency || props.currency)
}

const emit = defineEmits(["update:modelValue", "print-invoice"])

const show = ref(props.modelValue)
const loading = ref(false)
const invoiceData = ref(null)

const EMPTY_ORDER = { payments: [], charges: [], additions: [] }
const order = computed(() => invoiceData.value?.order || EMPTY_ORDER)
const paidTotal = computed(() => order.value.payments.reduce((sum, p) => sum + (p.amount || 0), 0))

const infoLines = computed(() => {
	const o = order.value
	return [
		{ label: invoiceData.value?.is_return ? __("Original Order") : __("Added To"), value: o.original },
		{ label: __("Order Type"), value: o.type && __(o.type) },
		{ label: __("Table No."), value: o.table },
		{ label: __("Branch"), value: o.branch },
		{ label: __("Mobile"), value: o.mobile, ltr: true },
		{ label: __("Unique No."), value: o.unique_number },
		{ label: __("Driver"), value: o.driver },
		{ label: __("Made By"), value: o.made_by },
		{ label: __("Approved By"), value: o.approved_by },
		{ label: __("Charge to Employee"), value: o.employee },
	].filter((line) => line.value)
})

// The order's own items, then those of each addition
const parts = computed(() => {
	const o = order.value
	const own = (invoiceData.value?.items || []).map((item, i) => ({
		...item,
		returned: o.returned?.[item.name],
		...(o.handling?.[i] || {}),
	}))
	const quantity = (item) => ({ ...item, quantity: item.qty })
	return [
		{ key: "own", items: own },
		...(o.additions || []).map((add) => ({
			key: add.name,
			title: `${__("Addition")} ${add.number || add.name}`,
			items: add.items.map(quantity),
		})),
	]
})

const notes = computed(() => {
	const remarks = invoiceData.value?.is_return ? order.value.reason : invoiceData.value?.remarks
	const note = order.value.note
	return [
		{ label: __("Order Note"), text: note },
		{ label: __("Remarks"), text: remarks !== "No Remarks" && remarks !== note ? remarks : "" },
	].filter((n) => n.text)
})

const HANDLING = {
	wastage: { label: __("Wastage"), class: "bg-amber-100 text-amber-800" },
	stock: { label: __("Back to Stock"), class: "bg-blue-100 text-blue-800" },
	loaded: { label: __("Charge to Employee"), class: "bg-red-100 text-red-800" },
}
const handlingOf = (value) => HANDLING[value] || { label: value, class: "bg-gray-100 text-gray-800" }

watch(
	() => props.modelValue,
	(val) => {
		show.value = val
		if (val && props.invoiceName) {
			loadInvoiceDetails()
		}
	},
)

watch(show, async (val) => {
	emit("update:modelValue", val)
	if (!val) {
		// Clear data when closing
		invoiceData.value = null
	} else {
		// Ensure dialog appears above other dialogs
		await nextTick()
		const dialogs = document.querySelectorAll('.modal-container, .modal-backdrop')
		dialogs.forEach(dialog => {
			const title = dialog.querySelector('[class*="title"]')
			if (title && title.textContent?.includes('Invoice Details')) {
				dialog.style.zIndex = '400'
			}
		})
	}
})

async function loadInvoiceDetails() {
	if (!props.invoiceName) return

	loading.value = true
	try {
		const result = await call("ecs_posnext.api.order_view.get_order_view", {
			invoice_name: props.invoiceName,
		})

		// Map server 'qty' to 'quantity' for internal consistency
		if (result && result.items) {
			result.items = result.items.map((item) => ({
				...item,
				quantity: item.qty,
			}))
		}
		invoiceData.value = result
	} catch (error) {
		log.error("Error loading invoice details:", error)
		invoiceData.value = null
	} finally {
		loading.value = false
	}
}

function handlePrint() {
	if (!invoiceData.value) return
	emit("print-invoice", invoiceData.value)
}
</script>

