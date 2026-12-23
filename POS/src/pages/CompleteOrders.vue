<template>
	<div class="flex flex-col h-screen bg-gray-50">
		<!-- Header -->
		<div class="bg-white border-b border-gray-200 px-4 py-3 flex items-center gap-3 shadow-sm">
			<button
				@click="goBack"
				class="flex items-center gap-2 px-3 py-2 text-sm font-medium text-gray-700 bg-gray-100 hover:bg-gray-200 rounded-lg transition-colors"
			>
				<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
					<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
				</svg>
				{{ __("Back") }}
			</button>
			<h1 class="text-lg font-semibold text-gray-900">{{ __("Complete Orders") }}</h1>
			<div class="flex-1"></div>
			<button
				@click="fetchOrders()"
				:disabled="loading"
				class="flex items-center gap-2 px-3 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded-lg transition-colors"
			>
				<svg v-if="loading" class="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
					<circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
					<path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
				</svg>
				<svg v-else class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
					<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
				</svg>
				{{ __("Refresh") }}
			</button>
		</div>

		<!-- Filters and Status Row -->
		<div class="bg-white border-b border-gray-200 px-4 py-3 space-y-3">
			<div class="flex flex-wrap items-center gap-3">
				<!-- Search -->
				<div class="relative flex-1 min-w-[200px] max-w-md">
					<svg class="absolute start-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
						<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
					</svg>
					<input
						v-model="search"
						type="text"
						:placeholder="__('Search orders...')"
						class="w-full ps-10 pe-4 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
					/>
				</div>
				<!-- Date Filter -->
				<div class="flex items-center gap-2">
					<label class="text-sm font-medium text-gray-800">{{ __("Date:") }}</label>
					<input
						v-model="filterDate"
						type="date"
						class="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none bg-white"
					/>
				</div>
				<!-- Mobile Filter -->
				<div class="flex items-center gap-2">
					<label class="text-sm font-medium text-gray-800">{{ __("Mobile:") }}</label>
					<input
						v-model="filterMobile"
						type="text"
						:placeholder="__('Customer mobile')"
						class="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none w-36"
					/>
				</div>
				<!-- Unique Number Filter -->
				<div class="flex items-center gap-2">
					<label class="text-sm font-medium text-gray-800">{{ __("Unique No.:") }}</label>
					<input
						v-model="filterUniqueNumber"
						type="search"
						name="pos-filter-unique-no"
						autocomplete="off"
						data-lpignore="true"
						data-1p-ignore
						data-form-type="other"
						:placeholder="__('Talabat unique no.')"
						class="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none w-36"
					/>
				</div>
				<!-- Branch Filter -->
				<div class="flex items-center gap-2">
					<label class="text-sm font-medium text-gray-800">{{ __("Branch:") }}</label>
					<select
						v-model="filterBranch"
						class="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none bg-white text-gray-700"
					>
						<option value="">{{ __("All Branches") }}</option>
						<option v-for="b in branchOptions" :key="b" :value="b">{{ b }}</option>
					</select>
				</div>
			</div>

			<!-- Status Chips -->
			<div class="flex flex-wrap gap-2">
				<button
					v-for="chip in statusSummary"
					:key="chip.value"
					@click="statusFilter = chip.value"
					:class="[
						'px-3 py-1.5 rounded-full text-sm font-semibold transition-all flex items-center gap-2',
						statusFilter === chip.value
							? 'bg-blue-600 text-white shadow-md'
							: 'bg-gray-100 text-gray-600 hover:bg-gray-200'
					]"
				>
					{{ chip.label }}
					<span :class="[
						'px-1.5 py-0.5 rounded-full text-xs',
						statusFilter === chip.value ? 'bg-blue-500 text-white' : 'bg-gray-200 text-gray-500'
					]">
						{{ chip.count }}
					</span>
				</button>
			</div>
		</div>

		<!-- Table -->
		<div class="flex-1 overflow-auto px-2 py-3">
			<div v-if="loading && !orders.length" class="flex items-center justify-center py-20">
				<div class="text-center">
					<svg class="w-10 h-10 animate-spin text-blue-600 mx-auto mb-3" fill="none" viewBox="0 0 24 24">
						<circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
						<path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
					</svg>
					<p class="text-base text-gray-700">{{ __("Loading orders...") }}</p>
				</div>
			</div>

			<div v-else-if="!filteredOrders.length && !loading" class="flex items-center justify-center py-20">
				<div class="text-center">
					<svg class="w-16 h-16 text-gray-500 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
						<path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
					</svg>
					<p class="text-gray-700 font-medium">{{ __("No orders found") }}</p>
				</div>
			</div>

			<div v-else class="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
				<div class="overflow-x-auto">
					<table class="w-full text-base">
						<thead>
							<tr class="bg-gray-50 border-b border-gray-200">
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Order") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Time") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Customer") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Branch") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Type") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Unique No.") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Driver") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Status") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("KDS") }}</th>
								<th class="px-2 py-3 text-end text-sm font-bold text-gray-800">{{ __("Total") }}</th>
								<th class="px-2 py-3 text-center text-sm font-bold text-gray-800">{{ __("Actions") }}</th>
							</tr>
						</thead>
						<tbody class="divide-y divide-gray-100">
							<template v-for="order in paginatedOrders" :key="order.name">
							<tr class="hover:bg-gray-50 transition-colors">
								<td class="px-2 py-3 font-bold text-blue-700">
									{{ order.custom_number_order || order.name }}
									<span v-if="order.supplements && order.supplements.length" class="ms-1 inline-flex items-center px-1.5 py-0.5 rounded-full text-xs font-bold bg-indigo-100 text-indigo-700">+{{ order.supplements.length }}</span>
									<span v-if="order.is_addition" class="ms-1 inline-flex items-center px-1.5 py-0.5 rounded-full text-xs font-bold bg-indigo-100 text-indigo-700">{{ __("Addition") }}</span>
								</td>
								<td class="px-2 py-3 text-gray-800 whitespace-nowrap">{{ fmtOrderTime(order) }}</td>
								<td class="px-2 py-3">
									<div class="text-gray-900 font-medium">{{ order.customer_name }}</div>
									<div v-if="isCallCenter" class="text-sm text-gray-600">{{ order.mobile_no }}</div>
								</td>
								<td class="px-2 py-3 text-gray-800">{{ order.branch }}</td>
								<td class="px-2 py-3">
									<span class="inline-flex items-center px-2 py-0.5 rounded text-sm font-medium bg-gray-100 text-gray-800">
										{{ order.custom_order_type }}
									</span>
								</td>
								<td class="px-2 py-3 text-sm text-gray-800">{{ order.custom_unique_talbat_number || '-' }}</td>
								<td class="px-2 py-3">
									<div v-if="order.driver_name" class="flex flex-col">
										<span class="text-gray-900 font-medium">{{ order.driver_name }}</span>
									</div>
									<span v-else class="text-gray-600">-</span>
								</td>
								<td class="px-2 py-3">
									<span :class="getStatusClasses(orderStatus(order))" class="inline-flex items-center px-2.5 py-0.5 rounded-full text-sm font-medium">
										{{ __(orderStatus(order)) }}
									</span>
								</td>
								<td class="px-2 py-3">
									<span v-if="order.kds_status" :class="getKdsStatusClasses(order.kds_status)" class="inline-flex items-center px-2.5 py-0.5 rounded-full text-sm font-medium">
										{{ order.kds_status }}
									</span>
									<span v-else class="text-gray-500">-</span>
								</td>
								<td class="px-2 py-3 text-end font-bold text-gray-900">
									<div>{{ formatNumber(netTotal(order)) }}</div>
									<div v-if="returnedTotal(order) > 0" class="text-gray-700 font-normal line-through">{{ formatNumber(grossTotal(order)) }}</div>
								</td>
								<td class="px-2 py-3">
									<div class="flex items-center justify-center gap-2">
										<!-- View Items -->
										<button @click="viewOrder(order)" class="p-1.5 text-gray-700 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors" :title="__('View Items')">
											<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
												<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
												<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
											</svg>
										</button>
										<!-- Print -->
										<button @click="printOrder(order.name)" class="p-1.5 text-gray-700 hover:text-green-600 hover:bg-green-50 rounded-lg transition-colors" :title="__('Print Receipt')">
											<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
												<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z" />
											</svg>
										</button>
										<!-- Kitchen Print -->
										<button @click="printOrderKitchen(order.name)" class="p-1.5 text-gray-700 hover:text-orange-600 hover:bg-orange-50 rounded-lg transition-colors" :title="__('Kitchen Print')">
											<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
												<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 20H5a2 2 0 01-2-2V6a2 2 0 012-2h10a2 2 0 012 2v1m2 13a2 2 0 01-2-2V7m2 13a2 2 0 002-2V9a2 2 0 00-2-2h-2m-4-3H9M7 16h6M7 8h6v4H7V8z" />
											</svg>
										</button>
									</div>
								</td>
							</tr>

							<!-- Supplement rows (additions on the same order) stacked under the parent -->
							<tr v-for="sup in order.supplements" :key="sup.name" class="bg-indigo-50/40 hover:bg-indigo-50 transition-colors">
								<td class="px-2 py-2 ps-8 font-medium text-indigo-700">↳ {{ sup.custom_number_order || sup.name }}</td>
								<td class="px-2 py-2 text-gray-700 whitespace-nowrap">{{ fmtOrderTime(sup) }}</td>
								<td class="px-2 py-2 text-sm text-gray-600">{{ __("إضافة") }}</td>
								<td class="px-2 py-2 text-gray-700">{{ sup.branch }}</td>
								<td class="px-2 py-2">
									<span class="inline-flex items-center px-2 py-0.5 rounded text-sm font-medium bg-gray-100 text-gray-900">{{ sup.custom_order_type }}</span>
								</td>
								<td class="px-2 py-2 text-sm text-gray-700">{{ sup.custom_unique_talbat_number || '-' }}</td>
								<td class="px-2 py-2 text-gray-600">-</td>
								<td class="px-2 py-2">
									<span :class="getStatusClasses(orderStatus(sup))" class="inline-flex items-center px-2.5 py-0.5 rounded-full text-sm font-medium">{{ __(orderStatus(sup)) }}</span>
								</td>
								<td class="px-2 py-2">
									<span v-if="sup.kds_status" :class="getKdsStatusClasses(sup.kds_status)" class="inline-flex items-center px-2.5 py-0.5 rounded-full text-sm font-medium">{{ sup.kds_status }}</span>
									<span v-else class="text-gray-500">-</span>
								</td>
								<td class="px-2 py-2 text-end font-semibold text-gray-900">{{ formatNumber(netTotal(sup)) }}</td>
								<td class="px-2 py-2">
									<div class="flex items-center justify-center gap-2">
										<button @click="viewOrder(sup)" class="p-1.5 text-gray-700 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors" :title="__('View Items')">
											<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
												<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
												<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
											</svg>
										</button>
										<button @click="printOrder(sup.name)" class="p-1.5 text-gray-700 hover:text-green-600 hover:bg-green-50 rounded-lg transition-colors" :title="__('Print Receipt')">
											<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
												<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z" />
											</svg>
										</button>
									</div>
								</td>
							</tr>
							</template>
						</tbody>
					</table>
				</div>

				<!-- Pagination -->
				<div class="bg-gray-50 border-t border-gray-200 px-2 py-3 flex items-center justify-between">
					<div class="text-base text-gray-700">
						{{ __("Showing {0} to {1} of {2}", { 0: String(paginationStart), 1: String(paginationEnd), 2: String(filteredOrders.length) }) }}
					</div>
					<div class="flex items-center gap-2">
						<select v-model="perPage" class="px-2 py-1 border border-gray-300 rounded text-base bg-white">
							<option :value="10">10</option>
							<option :value="20">20</option>
							<option :value="50">50</option>
							<option :value="100">100</option>
						</select>
						<button
							@click="currentPage = Math.max(1, currentPage - 1)"
							:disabled="currentPage <= 1"
							class="px-3 py-1 border border-gray-300 rounded text-base hover:bg-gray-100 disabled:opacity-50"
						>
							{{ __("Prev") }}
						</button>
						<span class="text-base text-gray-800">{{ currentPage }} / {{ totalPages }}</span>
						<button
							@click="currentPage = Math.min(totalPages, currentPage + 1)"
							:disabled="currentPage >= totalPages"
							class="px-3 py-1 border border-gray-300 rounded text-base hover:bg-gray-100 disabled:opacity-50"
						>
							{{ __("Next") }}
						</button>
					</div>
				</div>
			</div>
		</div>

		<InvoiceDetailDialog
			v-model="showOrderView"
			:invoice-name="viewedOrder?.name"
			:status="viewedOrder ? orderStatus(viewedOrder) : ''"
			:status-class="viewedOrder ? getStatusClasses(orderStatus(viewedOrder)) : ''"
			@print-invoice="(inv) => printInvoice(inv.name, getSalesPrintFormat())"
		/>
	</div>
</template>

<script setup>
import InvoiceDetailDialog from "@/components/invoices/InvoiceDetailDialog.vue"
import { grossTotal, netTotal, returnedTotal } from "@/utils/orderSummary"
import { getSalesPrintFormat } from "@/utils/printFormats"
import { ref, computed, watch, onMounted, onUnmounted } from "vue"
import { useRouter } from "vue-router"
import { call } from "@/utils/apiWrapper"
import { __ } from "@/utils/translation"

const router = useRouter()

// State
const orders = ref([])
const loading = ref(false)
const search = ref("")
const statusFilter = ref("all")
const filterDate = ref("") // the server says which business day it is
const filterMobile = ref("")
const filterUniqueNumber = ref("")
const filterBranch = ref("")
const currentPage = ref(1)
const perPage = ref(50)
const posProfile = ref(null)
const viewedOrder = ref(null)
const showOrderView = ref(false)
const viewOrder = (order) => {
	viewedOrder.value = order
	showOrderView.value = true
}

const isCallCenter = computed(() => {
	const name = posProfile.value?.name || posProfile.value
	return typeof name === "string" && name.trim() === "Call Center"
})

// Everything here is finished; what can differ is whether part of it came back
const orderStatus = (order) => (returnedTotal(order) > 0 ? "Partly Returned" : "Completed")

const fmtOrderTime = (order) => {
	const at = new Date(`${order.posting_date}T${String(order.posting_time || "").split(".")[0].padStart(8, "0")}`)
	return Number.isNaN(at.getTime()) ? "-" : at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
}

// Actions
const goBack = () => router.push("/")

let lastRequest = 0
let shownDate = ""
let pickedDate = "" // empty: follow the current business day
const fetchOrders = async ({ quiet = false } = {}) => {
	const request = ++lastRequest
	if (!quiet) loading.value = true
	try {
		const r = await call("ecs_posnext.api.completed_orders.get_completed_orders", {
			target_date: pickedDate || undefined,
		})
		if (request !== lastRequest) return
		orders.value = r?.rows || []
		shownDate = r?.date || ""
		if (shownDate) filterDate.value = shownDate
	} catch (error) {
		console.error("Failed to fetch orders:", error)
		if (quiet || request !== lastRequest) return // keep what is on the screen
		window.frappe?.show_alert?.({ message: __("Failed to load orders"), indicator: "red" })
	} finally {
		if (request === lastRequest) loading.value = false
	}
}

const checkOpeningShift = async () => {
	try {
		const r = await call("ecs_posnext.api.shifts.check_opening_shift", {
			user: window.frappe?.session?.user || ""
		})
		if (r) {
			posProfile.value = r.pos_profile
		}
	} catch (error) {
		console.error("Failed to check opening shift:", error)
	}
}

// Filters
const filteredOrders = computed(() => {
	let data = orders.value.slice()
	
	if (statusFilter.value !== "all") {
		data = data.filter(o => orderStatus(o) === statusFilter.value)
	}

	// Date scoping is handled server-side by the business day (get_completed_orders
	// target_date), so we no longer filter by calendar date here — that would
	// drop after-midnight invoices whose posting_date is the next calendar day.
	
	if (search.value) {
		const s = search.value.toLowerCase()
		data = data.filter(o =>
			[o, ...o.supplements].some((inv) => `${inv.custom_number_order || ""} ${inv.name}`.toLowerCase().includes(s)) ||
			(o.driver_name || "").toLowerCase().includes(s) ||
			(o.customer_name || "").toLowerCase().includes(s) ||
			(o.mobile_no || "").toLowerCase().includes(s) ||
			(o.custom_unique_talbat_number || "").toLowerCase().includes(s) ||
			(o.branch || "").toLowerCase().includes(s)
		)
	}

	if (filterMobile.value) {
		const m = filterMobile.value.toLowerCase()
		data = data.filter(o =>
			(o.mobile_no || "").toLowerCase().includes(m) ||
			(o.other_mobile_no || "").toLowerCase().includes(m)
		)
	}

	if (filterUniqueNumber.value) {
		const u = filterUniqueNumber.value.toLowerCase()
		data = data.filter(o => (o.custom_unique_talbat_number || "").toLowerCase().includes(u))
	}

	if (filterBranch.value) {
		data = data.filter(o => o.branch === filterBranch.value)
	}

	return data
})

const branchOptions = computed(() =>
	[...new Set(orders.value.map(o => o.branch).filter(Boolean))].sort()
)

const statusSummary = computed(() =>
	["all", "Completed", "Partly Returned"]
		.map((value) => ({
			value,
			label: value === "all" ? __("All") : __(value),
			count: value === "all" ? orders.value.length : orders.value.filter((o) => orderStatus(o) === value).length,
		}))
		.filter((chip) => chip.value === "all" || chip.count > 0),
)

// Pagination
const totalPages = computed(() => Math.max(1, Math.ceil(filteredOrders.value.length / perPage.value)))
const paginationStart = computed(() => Math.min((currentPage.value - 1) * perPage.value + 1, filteredOrders.value.length))
const paginationEnd = computed(() => Math.min(currentPage.value * perPage.value, filteredOrders.value.length))
const paginatedOrders = computed(() => {
	const start = (currentPage.value - 1) * perPage.value
	return filteredOrders.value.slice(start, start + perPage.value)
})

// Reset to page 1 whenever any filter changes
watch([search, statusFilter, filterMobile, filterUniqueNumber, filterBranch], () => { currentPage.value = 1 })
watch(totalPages, (pages) => { currentPage.value = Math.min(currentPage.value, pages) })

// Another day was picked: the server scopes by its business day, after-midnight hours too.
watch(filterDate, (day) => {
	if (day === shownDate) return
	pickedDate = day
	fetchOrders()
})

// Status colors
const getStatusClasses = (status) =>
	status === "Partly Returned" ? "bg-amber-100 text-amber-800" : "bg-green-100 text-green-800"

const getKdsStatusClasses = (status) => {
	switch (status) {
		case "Pending":   return "bg-gray-100 text-gray-700"
		case "Preparing": return "bg-blue-100 text-blue-700"
		case "Ready":     return "bg-green-100 text-green-700"
		case "Completed": return "bg-emerald-100 text-emerald-700"
		case "Cancelled": return "bg-red-100 text-red-700"
		default:          return "bg-gray-100 text-gray-600"
	}
}

// Printing
const printInvoice = (name, format) => {
	window.open(
		`/printview?doctype=Sales Invoice&name=${encodeURIComponent(name)}&trigger_print=1&format=${encodeURIComponent(format)}&no_letterhead=0`,
		"_blank",
		"noopener,noreferrer",
	)
}
const printOrder = (name) => printInvoice(name, getSalesPrintFormat())
const printOrderKitchen = (name) => printInvoice(name, "Kitchen Receipt")

const formatNumber = (val) => {
	return new Intl.NumberFormat(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(val)
}

// Orders finish while the screen is open: refresh quietly, without a live connection
const POLL_MS = 30000
let pollTimer = null

onMounted(() => {
	checkOpeningShift()
	fetchOrders()
	pollTimer = setInterval(() => {
		if (!document.hidden && !loading.value) fetchOrders({ quiet: true })
	}, POLL_MS)
})

onUnmounted(() => clearInterval(pollTimer))
</script>

<style scoped>
/* Custom transitions for a premium feel */
.transition-all {
	transition-property: all;
	transition-timing-function: cubic-bezier(0.4, 0, 0.2, 1);
	transition-duration: 200ms;
}
</style>
