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
			<h1 class="text-lg font-semibold text-gray-900">{{ __("Return Orders") }}</h1>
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
				<!-- Type Filter -->
				<div class="flex items-center gap-2">
					<label class="text-sm font-medium text-gray-800">{{ __("Type:") }}</label>
					<select
						v-model="filterType"
						class="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none bg-white text-gray-700"
					>
						<option value="">{{ __("All") }}</option>
						<option v-for="b in typeOptions" :key="b" :value="b">{{ __(b) }}</option>
					</select>
				</div>
				<!-- Reason Filter -->
				<div class="flex items-center gap-2">
					<label class="text-sm font-medium text-gray-800">{{ __("Reason:") }}</label>
					<select
						v-model="filterReason"
						class="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none bg-white text-gray-700 max-w-[220px]"
					>
						<option value="">{{ __("All") }}</option>
						<option v-for="b in reasonOptions" :key="b" :value="b">{{ shortReason(b) }}</option>
					</select>
				</div>
			</div>

			<!-- Where the items went -->
			<div class="flex flex-wrap gap-2">
				<button
					v-for="chip in handlingSummary"
					:key="chip.value"
					@click="handlingFilter = chip.value"
					:class="[
						'px-3 py-1.5 rounded-full text-sm font-semibold transition-all flex items-center gap-2',
						handlingFilter === chip.value
							? 'bg-blue-600 text-white shadow-md'
							: 'bg-gray-100 text-gray-600 hover:bg-gray-200'
					]"
				>
					{{ chip.label }}
					<span :class="[
						'px-1.5 py-0.5 rounded-full text-xs',
						handlingFilter === chip.value ? 'bg-blue-500 text-white' : 'bg-gray-200 text-gray-500'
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
					<p class="text-base text-gray-700">{{ __("Loading returns...") }}</p>
				</div>
			</div>

			<div v-else-if="!filteredOrders.length && !loading" class="flex items-center justify-center py-20">
				<div class="text-center">
					<svg class="w-16 h-16 text-gray-500 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
						<path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
					</svg>
					<p class="text-gray-700 font-medium">{{ denied || __("No returns found") }}</p>
				</div>
			</div>

			<div v-else class="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
				<div class="overflow-x-auto">
					<table class="w-full text-base">
						<thead>
							<tr class="bg-gray-50 border-b border-gray-200">
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Return") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Original Order") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Time") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Customer") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Branch") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Type") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Items") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Reason") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Approved By") }}</th>
								<th class="px-2 py-3 text-start text-sm font-bold text-gray-800">{{ __("Refund") }}</th>
								<th class="px-2 py-3 text-end text-sm font-bold text-gray-800">{{ __("Total") }}</th>
								<th class="px-2 py-3 text-center text-sm font-bold text-gray-800">{{ __("Actions") }}</th>
							</tr>
						</thead>
						<tbody class="divide-y divide-gray-100">
							<template v-for="order in paginatedOrders" :key="order.name">
								<tr class="hover:bg-gray-50 transition-colors">
									<td class="px-2 py-3 align-top font-bold text-red-700 whitespace-nowrap">
										{{ order.custom_number_order || order.name }}
										<span v-if="order.is_addition" class="ms-1 inline-flex items-center px-1.5 py-0.5 rounded-full text-xs font-bold bg-indigo-100 text-indigo-700">{{ __("Addition") }}</span>
									</td>
									<td class="px-2 py-3 align-top text-gray-900 whitespace-nowrap">{{ order.original_number || order.return_against }}</td>
									<td class="px-2 py-3 align-top text-gray-800 whitespace-nowrap">{{ fmtTime(order.posting_date, order.posting_time) }}</td>
									<td class="px-2 py-3 align-top">
										<div class="text-gray-900 font-medium">{{ order.customer_name }}</div>
										<div v-if="isCallCenter" class="text-sm text-gray-600">{{ order.mobile_no }}</div>
									</td>
									<td class="px-2 py-3 align-top text-gray-800">{{ order.branch }}</td>
									<td class="px-2 py-3 align-top text-gray-800">{{ __(order.order_type || "-") }}</td>
									<td class="px-2 py-3 align-top">
										<div v-for="(item, i) in withContents(order.items)" :key="i" class="flex items-center justify-between gap-2 pb-1" :class="item.inside && 'ps-4'">
											<span class="text-gray-900">{{ item.item_name }}<template v-if="item.qty"> × {{ item.qty }}</template></span>
											<span v-if="item.handling" :class="handlingClass(item.handling)" class="shrink-0 px-2 py-0.5 rounded text-sm font-semibold">{{ handlingLabel(item.handling) }}</span>
											<span v-else class="text-gray-500">-</span>
										</div>
									</td>
									<td class="px-2 py-3 align-top text-gray-900">
										<template v-if="order.reason">{{ shortReason(order.reason) }}<span v-if="reasonDetails(order.reason)" class="block text-sm text-gray-700">{{ reasonDetails(order.reason) }}</span></template>
										<span v-else class="text-gray-500">-</span>
									</td>
									<td class="px-2 py-3 align-top text-gray-900">{{ order.approved_by || "-" }}</td>
									<td class="px-2 py-3 align-top text-gray-900">{{ refundLabel(order) }}</td>
									<td class="px-2 py-3 align-top text-end font-bold text-gray-900">{{ formatNumber(order.total) }}</td>
									<td class="px-2 py-3 align-top">
										<div class="flex items-center justify-center gap-1">
											<button @click="viewed = order" class="p-1 text-gray-700 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors" :title="__('View')">
												<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
												<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
												<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
											</svg>
											</button>
											<button @click="printReturn(order.name)" class="p-1 text-gray-700 hover:text-green-600 hover:bg-green-50 rounded-lg transition-colors" :title="__('Print')">
												<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
												<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z" />
											</svg>
											</button>
										</div>
									</td>
								</tr>
								<tr v-for="sup in order.supplements" :key="sup.name" class="bg-indigo-50/40 hover:bg-indigo-50 transition-colors">
									<td class="px-2 py-2 align-top ps-8 font-medium text-indigo-700 whitespace-nowrap">
										↳ {{ sup.custom_number_order || sup.name }}
									</td>
									<td class="px-2 py-2 align-top text-gray-900 whitespace-nowrap">{{ sup.original_number || sup.return_against }}</td>
									<td class="px-2 py-2 align-top text-gray-800 whitespace-nowrap">{{ fmtTime(sup.posting_date, sup.posting_time) }}</td>
									<td class="px-2 py-2 align-top">
										<span class="text-sm text-gray-600">{{ __("Addition") }}</span>
									</td>
									<td class="px-2 py-2 align-top text-gray-800">{{ sup.branch }}</td>
									<td class="px-2 py-2 align-top text-gray-800">{{ __(sup.order_type || "-") }}</td>
									<td class="px-2 py-2 align-top">
										<div v-for="(item, i) in withContents(sup.items)" :key="i" class="flex items-center justify-between gap-2 pb-1" :class="item.inside && 'ps-4'">
											<span class="text-gray-900">{{ item.item_name }}<template v-if="item.qty"> × {{ item.qty }}</template></span>
											<span v-if="item.handling" :class="handlingClass(item.handling)" class="shrink-0 px-2 py-0.5 rounded text-sm font-semibold">{{ handlingLabel(item.handling) }}</span>
											<span v-else class="text-gray-500">-</span>
										</div>
									</td>
									<td class="px-2 py-2 align-top text-gray-900">
										<template v-if="sup.reason">{{ shortReason(sup.reason) }}<span v-if="reasonDetails(sup.reason)" class="block text-sm text-gray-700">{{ reasonDetails(sup.reason) }}</span></template>
										<span v-else class="text-gray-500">-</span>
									</td>
									<td class="px-2 py-2 align-top text-gray-900">{{ sup.approved_by || "-" }}</td>
									<td class="px-2 py-2 align-top text-gray-900">{{ refundLabel(sup) }}</td>
									<td class="px-2 py-2 align-top text-end font-bold text-gray-900">{{ formatNumber(sup.total) }}</td>
									<td class="px-2 py-2 align-top">
										<div class="flex items-center justify-center gap-1">
											<button @click="viewed = sup" class="p-1 text-gray-700 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors" :title="__('View')">
												<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
												<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
												<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
											</svg>
											</button>
											<button @click="printReturn(sup.name)" class="p-1 text-gray-700 hover:text-green-600 hover:bg-green-50 rounded-lg transition-colors" :title="__('Print')">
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

		<!-- One return at a glance -->
		<teleport to="body">
			<div v-if="viewed" class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50" @click.self="viewed = null">
				<div class="bg-white rounded-xl shadow-2xl w-full max-w-2xl max-h-[85vh] flex flex-col overflow-hidden">
					<div class="flex items-center justify-between px-6 py-4 border-b border-gray-200">
						<h3 class="text-xl font-bold text-gray-900">{{ viewed.custom_number_order || viewed.name }}</h3>
						<button @click="viewed = null" :aria-label="__('Close')" class="p-1 text-gray-600 hover:text-gray-900 rounded-lg hover:bg-gray-100">
							<svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
								<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
							</svg>
						</button>
					</div>
					<div class="p-6 overflow-auto text-base text-gray-900">
						<div class="font-semibold">{{ viewed.customer_name }}</div>
						<div v-if="viewed.mobile_no" dir="ltr" class="text-start">{{ viewed.mobile_no }}</div>
						<div class="mt-3 pt-3 border-t border-gray-200">
							<div v-for="(item, i) in withContents(viewed.items)" :key="i" class="flex items-center justify-between gap-3 py-1.5" :class="item.inside && 'ps-4'">
								<span class="flex-1">{{ item.item_name }}<template v-if="item.qty"> × {{ item.qty }}</template></span>
								<span v-if="item.handling" :class="handlingClass(item.handling)" class="px-2 py-0.5 rounded text-sm font-semibold">{{ handlingLabel(item.handling) }}</span>
								<span v-if="!item.inside" class="font-medium">{{ formatNumber(item.amount) }}</span>
							</div>
						</div>
						<dl class="mt-3 pt-3 border-t border-gray-200 space-y-1.5">
							<div v-for="line in viewedLines" :key="line.label" class="flex justify-between gap-4">
								<dt class="text-gray-700 shrink-0">{{ line.label }}</dt>
								<dd class="font-medium text-end">{{ line.value }}</dd>
							</div>
						</dl>
						<div class="mt-3 pt-3 border-t border-gray-200 flex justify-between text-lg font-bold"><span>{{ __("Total") }}</span><span>{{ formatNumber(viewed.total) }}</span></div>
					</div>
				</div>
			</div>
		</teleport>
	</div>
</template>

<script setup>
import { getSalesPrintFormat } from "@/utils/printFormats"
import { ref, computed, watch, onMounted, onUnmounted } from "vue"
import { useRouter } from "vue-router"
import { call } from "@/utils/apiWrapper"
import { __ } from "@/utils/translation"

const router = useRouter()
const goBack = () => router.push("/")

// State
const orders = ref([])
const loading = ref(false)
const denied = ref("")
const search = ref("")
const handlingFilter = ref("all")
const filterDate = ref("") // the server says which business day it is
const filterMobile = ref("")
const filterBranch = ref("")
const filterType = ref("")
const filterReason = ref("")
const currentPage = ref(1)
const perPage = ref(50)
const posProfile = ref(null)
const viewed = ref(null)

const isCallCenter = computed(() => {
	const name = posProfile.value?.name || posProfile.value
	return typeof name === "string" && name.trim() === "Call Center"
})

// Loading
let lastRequest = 0
let shownDate = ""
let pickedDate = "" // empty: follow the current business day
const fetchOrders = async ({ quiet = false } = {}) => {
	const request = ++lastRequest
	if (!quiet) loading.value = true
	try {
		const r = await call("ecs_posnext.api.return_orders.get_return_orders", { target_date: pickedDate || undefined })
		if (request !== lastRequest) return
		denied.value = ""
		orders.value = r?.rows || []
		shownDate = r?.date || ""
		if (shownDate) filterDate.value = shownDate
	} catch (error) {
		console.error("Failed to fetch returns:", error)
		if (quiet || request !== lastRequest) return // keep what is on the screen
		if (error?.httpStatus === 403 || /PermissionError/.test(`${error?.exc_type} ${error?.exc} ${error?.message}`)) {
			orders.value = []
			denied.value = __("You are not allowed to use this feature.")
			return
		}
		window.frappe?.show_alert?.({ message: __("Failed to load returns"), indicator: "red" })
	} finally {
		if (request === lastRequest) loading.value = false
	}
}

const checkOpeningShift = async () => {
	try {
		const r = await call("ecs_posnext.api.shifts.check_opening_shift", { user: window.frappe?.session?.user || "" })
		if (r) posProfile.value = r.pos_profile
	} catch (error) {
		console.error("Failed to check opening shift:", error)
	}
}

// Labels
const HANDLING = {
	wastage: { label: __("Wastage"), class: "bg-amber-100 text-amber-800" },
	stock: { label: __("Back to Stock"), class: "bg-blue-100 text-blue-800" },
	loaded: { label: __("Charge to Employee"), class: "bg-red-100 text-red-800" },
	mixed: { label: __("Mixed"), class: "bg-gray-100 text-gray-800" },
}
const handlingLabel = (value) => HANDLING[value]?.label || value
// A meal whose contents went different ways: its contents are listed under it, each with its own
const withContents = (items) =>
	items.flatMap((item) =>
		item.contents?.length
			? [{ ...item, handling: "mixed" }, ...item.contents.map((c) => ({ ...c, qty: c.quantity, inside: true }))]
			: [item],
	)
const handlingClass = (value) => HANDLING[value]?.class || "bg-gray-100 text-gray-800"

// Saved as "type: explanation"
const reasonType = (reason) => String(reason || "").split(":")[0].trim()
const reasonDetails = (reason) => String(reason || "").split(":").slice(1).join(":").trim()
const shortReason = (reason) => reasonType(reason).replace(/\s*مع توضيح السبب\s*$/, "")

const refundLabel = (order) => {
	if (order.refunds.length) return order.refunds.map((r) => `${r.mode} ${formatNumber(r.amount)}`).join(" + ")
	return order.customer_credit ? __("Customer credit") : __("No refund")
}
const fmtTime = (date, time) => {
	const at = new Date(`${date}T${String(time || "").split(".")[0].padStart(8, "0")}`)
	return Number.isNaN(at.getTime()) ? "-" : at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
}
const formatNumber = (value) =>
	new Intl.NumberFormat(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value || 0)

const viewedLines = computed(() => {
	const r = viewed.value
	if (!r) return []
	const approvedAt = String(r.approved_at || "").split(" ")
	return [
		{ label: __("Original Order"), value: r.original_number || r.return_against },
		{ label: __("Branch"), value: r.branch },
		{ label: __("Type"), value: __(r.order_type || "-") },
		{ label: __("Unique No."), value: r.unique_number },
		{ label: __("Time"), value: `${r.posting_date} ${fmtTime(r.posting_date, r.posting_time)}` },
		{ label: __("Reason"), value: [shortReason(r.reason), reasonDetails(r.reason)].filter(Boolean).join(": ") },
		{ label: __("Employee"), value: r.employee },
		{ label: __("Made By"), value: r.made_by },
		{
			label: __("Approved By"),
			value: r.approved_by && [r.approved_by, approvedAt[1] && fmtTime(approvedAt[0], approvedAt[1])].filter(Boolean).join(" · "),
		},
		{ label: __("Refund"), value: refundLabel(r) },
	].filter((line) => line.value)
})

// Filters: an order matches when it, or an addition returned with it, does
const chainOf = (order) => [order, ...order.supplements]
const matches = (order, test) => chainOf(order).some(test)
const beforeHandling = computed(() => {
	const text = search.value.trim().toLowerCase()
	const mobile = filterMobile.value.trim()
	return orders.value.filter(
		(o) =>
			(!text ||
				matches(o, (r) =>
					[r.custom_number_order, r.name, r.original_number, r.return_against, r.customer_name, r.mobile_no, r.unique_number, r.reason, r.approved_by, r.employee, ...r.items.map((i) => i.item_name)]
						.join(" ")
						.toLowerCase()
						.includes(text),
				)) &&
			(!mobile || (o.mobile_no || "").includes(mobile)) &&
			(!filterBranch.value || o.branch === filterBranch.value) &&
			(!filterType.value || o.order_type === filterType.value) &&
			(!filterReason.value || matches(o, (r) => reasonType(r.reason) === filterReason.value)),
	)
})
const went = (order, handling) => matches(order, (r) => r.items.some((i) => (i.contents?.length ? i.contents : [i]).some((x) => x.handling === handling)))
const filteredOrders = computed(() =>
	handlingFilter.value === "all" ? beforeHandling.value : beforeHandling.value.filter((o) => went(o, handlingFilter.value)),
)
const handlingSummary = computed(() =>
	["all", ...Object.keys(HANDLING)].map((value) => ({
		value,
		label: value === "all" ? __("All") : handlingLabel(value),
		count: value === "all" ? beforeHandling.value.length : beforeHandling.value.filter((o) => went(o, value)).length,
	})),
)
const optionsOf = (pick) => computed(() => [...new Set(orders.value.flatMap(chainOf).map(pick).filter(Boolean))].sort())
const branchOptions = optionsOf((r) => r.branch)
const typeOptions = optionsOf((r) => r.order_type)
const reasonOptions = optionsOf((r) => reasonType(r.reason))

// Pagination
const totalPages = computed(() => Math.max(1, Math.ceil(filteredOrders.value.length / perPage.value)))
const paginationStart = computed(() => Math.min((currentPage.value - 1) * perPage.value + 1, filteredOrders.value.length))
const paginationEnd = computed(() => Math.min(currentPage.value * perPage.value, filteredOrders.value.length))
const paginatedOrders = computed(() => filteredOrders.value.slice((currentPage.value - 1) * perPage.value, currentPage.value * perPage.value))
watch([search, handlingFilter, filterMobile, filterBranch, filterType, filterReason], () => { currentPage.value = 1 })
watch(totalPages, (pages) => { currentPage.value = Math.min(currentPage.value, pages) })

watch(filterDate, (day) => {
	if (day === shownDate) return
	pickedDate = day
	fetchOrders()
})

const printReturn = (name) => {
	window.open(
		`/printview?doctype=Sales Invoice&name=${encodeURIComponent(name)}&trigger_print=1&format=${encodeURIComponent(getSalesPrintFormat())}&no_letterhead=0`,
		"_blank",
		"noopener,noreferrer",
	)
}

// Refresh quietly, without a live connection
const POLL_MS = 30000
let pollTimer = null
onMounted(() => {
	checkOpeningShift()
	fetchOrders()
	pollTimer = setInterval(() => {
		if (!document.hidden && !loading.value && !denied.value) fetchOrders({ quiet: true })
	}, POLL_MS)
})
onUnmounted(() => clearInterval(pollTimer))
</script>
