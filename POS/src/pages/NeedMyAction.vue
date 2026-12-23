<template>
	<div class="flex flex-col h-screen bg-gray-50">
		<!-- Header -->
		<div class="bg-white border-b border-gray-200 px-6 py-4 flex items-center justify-between shadow-sm">
			<div class="flex items-center gap-3">
				<button
					@click="goBack"
					class="flex items-center gap-2 px-3 py-2 text-sm font-medium text-gray-700 bg-gray-100 hover:bg-gray-200 rounded-lg transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500"
				>
					<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
						<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
					</svg>
					{{ __("Back") }}
				</button>
				<div>
					<h1 class="text-xl font-bold text-gray-900">{{ __("Need My Action") }}</h1>
					<p class="text-xs text-gray-500 mt-0.5">{{ __("Draft invoices from Call Center awaiting cashier checkout") }}</p>
				</div>
			</div>
			<div class="flex items-center gap-3">
				<span class="text-sm text-gray-500 mr-2" v-if="filteredOrders.length">
					{{ __("{0} Pending Orders", { 0: String(filteredOrders.length) }) }}
				</span>
				<button
					@click="fetchOrders"
					:disabled="loading"
					class="flex items-center gap-2 px-4 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded-lg transition-all shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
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
		</div>

		<!-- Filters -->
		<div class="bg-white border-b border-gray-200 px-6 py-4 flex flex-wrap items-center gap-4">
			<!-- Search input -->
			<div class="relative flex-1 min-w-[300px] max-w-md">
				<svg class="absolute start-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
					<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
				</svg>
				<input
					v-model="search"
					type="text"
					:placeholder="__('Search by order #, customer, branch or items...')"
					class="w-full ps-10 pe-4 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none transition-all"
				/>
			</div>

			<!-- Order Type filter -->
			<div class="flex items-center gap-2">
				<label class="text-xs font-semibold text-gray-500 uppercase tracking-wider">{{ __("Order Type:") }}</label>
				<select v-model="orderTypeFilter" class="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none bg-white font-medium text-gray-700">
					<option value="all">{{ __("All Types") }}</option>
					<option v-for="type in orderTypes" :key="type" :value="type">{{ type }}</option>
				</select>
			</div>

			<!-- Branch filter -->
			<div class="flex items-center gap-2">
				<label class="text-xs font-semibold text-gray-500 uppercase tracking-wider">{{ __("Branch:") }}</label>
				<select v-model="branchFilter" class="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none bg-white font-medium text-gray-700">
					<option value="">{{ __("All Branches") }}</option>
					<option v-for="b in branchOptions" :key="b" :value="b">{{ b }}</option>
				</select>
			</div>

			<!-- Status filter -->
			<div class="flex items-center gap-2">
				<label class="text-xs font-semibold text-gray-500 uppercase tracking-wider">{{ __("Status:") }}</label>
				<select v-model="statusFilter" class="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none bg-white font-medium text-gray-700">
					<option value="">{{ __("All") }}</option>
					<option v-for="s in statusOptions" :key="s" :value="s">{{ s }}</option>
				</select>
			</div>

			<!-- User filter -->
			<div class="flex items-center gap-2">
				<label class="text-xs font-semibold text-gray-500 uppercase tracking-wider">{{ __("User:") }}</label>
				<input v-model="userFilter" type="text" :placeholder="__('user / requested by')" class="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none bg-white w-40" />
			</div>

			<!-- Date range -->
			<div class="flex items-center gap-2">
				<label class="text-xs font-semibold text-gray-500 uppercase tracking-wider">{{ __("From:") }}</label>
				<input v-model="dateFrom" type="date" class="px-2 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none bg-white" />
				<label class="text-xs font-semibold text-gray-500 uppercase tracking-wider">{{ __("To:") }}</label>
				<input v-model="dateTo" type="date" class="px-2 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none bg-white" />
			</div>

			<button v-if="branchFilter || statusFilter || userFilter || dateFrom || dateTo || search || orderTypeFilter !== 'all'"
				@click="clearFilters" class="px-3 py-2 text-sm font-medium text-gray-600 bg-gray-100 rounded-lg hover:bg-gray-200">
				{{ __("Clear") }}
			</button>
		</div>

		<!-- Main content -->
		<div class="flex-1 overflow-auto p-6">
			<!-- Loading state -->
			<div v-if="loading && !orders.length && !failedDeliveries.length" class="flex flex-col items-center justify-center py-32 bg-white rounded-2xl border border-gray-200 shadow-sm">
				<svg class="w-12 h-12 animate-spin text-blue-600 mb-4" fill="none" viewBox="0 0 24 24">
					<circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
					<path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
				</svg>
				<p class="text-gray-600 font-semibold">{{ __("Loading pending actions...") }}</p>
			</div>

			<!-- Failed Delivery Orders Section -->
			<div v-if="filteredFailedDeliveries.length" class="mb-8">
				<div class="flex items-center gap-2 mb-4">
					<span class="w-3 h-3 rounded-full bg-red-500 animate-pulse"></span>
					<h2 class="text-base font-bold text-red-700">{{ __("Failed Deliveries — Pending Cancellation") }}</h2>
					<span class="ml-1 px-2 py-0.5 bg-red-100 text-red-700 rounded-full text-xs font-bold">{{ filteredFailedDeliveries.length }}</span>
				</div>
				<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
					<div
						v-for="d in filteredFailedDeliveries"
						:key="d.name"
						class="bg-white rounded-2xl border-2 border-red-200 shadow-sm overflow-hidden flex flex-col"
					>
						<div class="px-5 py-4 border-b border-red-100 flex items-start justify-between bg-red-50">
							<div>
								<div class="text-sm font-bold text-red-900 flex items-center gap-1.5">
									❌ {{ d.custom_number_order || d.order_reference }}
								</div>
								<div class="text-xs text-red-600 mt-0.5">{{ d.custom_order_type || "Delivery" }} — {{ d.branch }}</div>
							</div>
							<span class="px-2.5 py-1 rounded-full text-xs font-bold uppercase tracking-wider bg-red-100 text-red-700">Failed</span>
						</div>
						<div class="p-4 flex-1 space-y-2">
							<div class="text-sm font-semibold text-gray-900">{{ d.customer }}</div>
							<div v-if="d.delivery_address" class="text-xs text-gray-500">📍 {{ d.delivery_address }}</div>
							<div class="text-xs text-gray-400">{{ __("Driver:") }} {{ d.driver }}</div>
							<div v-if="d.delivery_notes" class="mt-2 p-2.5 bg-red-50 rounded-lg border border-red-100">
								<div class="text-xs font-bold text-red-600 mb-0.5">{{ __("Failure Reason:") }}</div>
								<div class="text-sm text-red-800">{{ d.delivery_notes }}</div>
							</div>
							<!-- How the order was made Failed (before it is returned) -->
							<div class="text-xs text-gray-400 pt-1">
								<span class="font-semibold">{{ __("Marked Failed by:") }}</span> {{ d.marked_failed_by || "—" }}
								<span v-if="d.marked_failed_at"> · {{ formatDateTime(d.marked_failed_at) }}</span>
							</div>
						</div>
						<div class="px-4 py-3 border-t border-red-100 flex items-center justify-between bg-gray-50">
							<div class="text-sm font-bold text-gray-900 me-auto">{{ formatNumber(d.grand_total) }}</div>
							<button @click="viewOrder(d.order_reference)" :title="__('View')" :aria-label="__('View')" class="p-2 me-2 text-gray-700 bg-white border border-gray-300 hover:bg-gray-50 rounded-xl transition-colors">
								<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>
							</button>
							<button
								@click="startFailedReturn(d)"
								:disabled="returnBusy === d.name"
								class="flex items-center gap-1.5 px-4 py-2 text-sm font-bold text-white bg-red-600 hover:bg-red-700 active:bg-red-800 rounded-xl transition-all active:scale-95 disabled:opacity-50"
							>
								↩ {{ __("Return Order") }}
							</button>
						</div>
					</div>
				</div>
			</div>

			<!-- Customer Status Requests (VIP / Blacklist) -->
			<div v-if="filteredStatusRequests.length" class="mb-8">
				<div class="flex items-center gap-2 mb-4">
					<span class="w-3 h-3 rounded-full bg-amber-500 animate-pulse"></span>
					<h2 class="text-base font-bold text-amber-700">{{ __("Customer Status Requests") }}</h2>
					<span class="ml-1 px-2 py-0.5 bg-amber-100 text-amber-700 rounded-full text-xs font-bold">{{ filteredStatusRequests.length }}</span>
				</div>
				<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
					<div v-for="r in filteredStatusRequests" :key="r.name"
						:class="['bg-white rounded-2xl border-2 shadow-sm overflow-hidden flex flex-col', r.request_type === 'Blacklist' ? 'border-red-200' : 'border-amber-200']">
						<div :class="['px-5 py-4 border-b flex items-start justify-between', r.request_type === 'Blacklist' ? 'bg-red-50 border-red-100' : 'bg-amber-50 border-amber-100']">
							<div>
								<div class="text-sm font-bold text-gray-900">{{ r.customer_name || r.customer }}</div>
								<div class="text-xs text-gray-500 mt-0.5">{{ r.mobile || '' }}<span v-if="r.branch"> — {{ r.branch }}</span></div>
							</div>
							<span :class="['px-2.5 py-1 rounded-full text-xs font-bold uppercase tracking-wider', r.request_type === 'Blacklist' ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-800']">
								{{ r.request_type === 'Blacklist' ? '🚫' : '⭐' }} {{ __(r.request_type) }}
							</span>
						</div>
						<div class="p-4 flex-1 text-sm text-gray-700">
							{{ r.enable ? __('Request to set {0}', [__(r.request_type)]) : __('Request to remove {0}', [__(r.request_type)]) }}
							<div class="text-xs text-gray-400 mt-1">{{ __('By') }}: {{ r.requested_by }}</div>
						</div>
						<div class="px-4 py-3 border-t border-gray-100 flex items-center gap-2 bg-gray-50">
							<template v-if="mayApprove.customer">
								<button @click="rejectStatusRequest(r)" :disabled="statusBusy === r.name" class="flex-1 px-3 py-2 text-sm font-bold text-gray-700 bg-white border border-gray-300 rounded-xl hover:bg-gray-100 disabled:opacity-50">{{ __("Reject") }}</button>
								<button @click="approveStatusRequest(r)" :disabled="statusBusy === r.name" class="flex-1 px-3 py-2 text-sm font-bold text-white bg-green-600 rounded-xl hover:bg-green-700 disabled:opacity-50">{{ __("Approve") }}</button>
							</template>
							<span v-else class="text-xs text-gray-500">{{ __("Waiting for a user who may approve it") }}</span>
						</div>
					</div>
				</div>
			</div>

			<!-- Compensation Coupon Requests -->
			<div v-if="filteredCouponRequests.length" class="mb-8">
				<div class="flex items-center gap-2 mb-4">
					<span class="w-3 h-3 rounded-full bg-green-500 animate-pulse"></span>
					<h2 class="text-base font-bold text-green-700">{{ __("Compensation Coupon Requests") }}</h2>
					<span class="ml-1 px-2 py-0.5 bg-green-100 text-green-700 rounded-full text-xs font-bold">{{ filteredCouponRequests.length }}</span>
				</div>
				<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
					<div v-for="r in filteredCouponRequests" :key="r.name"
						class="bg-white rounded-2xl border-2 border-green-200 shadow-sm overflow-hidden flex flex-col">
						<div class="px-5 py-4 border-b border-green-100 bg-green-50 flex items-start justify-between">
							<div>
								<div class="text-sm font-bold text-gray-900">{{ r.customer_name || r.customer }}</div>
								<div class="text-xs text-gray-500 mt-0.5">{{ r.mobile || '' }}<span v-if="r.branch"> — {{ r.branch }}</span></div>
							</div>
							<span class="px-2.5 py-1 rounded-full text-xs font-bold uppercase tracking-wider bg-green-100 text-green-800">
								🎟️ {{ r.discount_type === 'Percentage' ? (r.discount_value + '%') : r.discount_value }}
							</span>
						</div>
						<div class="p-4 flex-1 text-sm text-gray-700 space-y-1">
							<div v-if="r.coupon_title" class="font-bold text-gray-900">{{ r.coupon_title }}</div>
							<div>
								{{ r.discount_type === 'Percentage'
									? __('{0}% discount coupon', [r.discount_value])
									: __('Amount coupon: {0}', [r.discount_value]) }}
							</div>
							<div v-if="r.include_fees" class="inline-block px-1.5 py-0.5 text-[11px] font-bold text-blue-700 bg-blue-100 rounded">
								🚚 {{ __("Free delivery") }}<span v-if="r.fees_amount"> · {{ __("up to {0}", [r.fees_amount]) }}</span>
								· {{ r.territory || __("Any Territory") }}
							</div>
							<div v-if="r.complaint_number" class="text-xs text-gray-400">{{ __('Complaint') }}: {{ r.complaint_number }}</div>
							<div class="text-xs text-gray-400">
								<span v-if="r.max_uses">{{ __('Max uses') }}: {{ r.max_uses }}</span>
								<span v-if="r.valid_upto"> · {{ __('Valid until') }}: {{ r.valid_upto }}</span>
							</div>
							<div class="text-xs text-gray-400">{{ __('By') }}: {{ r.requested_by }}</div>
						</div>
						<div class="px-4 py-3 border-t border-gray-100 flex items-center gap-2 bg-gray-50">
							<template v-if="mayApprove.coupon">
								<button @click="rejectCouponRequest(r)" :disabled="couponBusy === r.name" class="flex-1 px-3 py-2 text-sm font-bold text-gray-700 bg-white border border-gray-300 rounded-xl hover:bg-gray-100 disabled:opacity-50">{{ __("Reject") }}</button>
								<button @click="approveCouponRequest(r)" :disabled="couponBusy === r.name" class="flex-1 px-3 py-2 text-sm font-bold text-white bg-green-600 rounded-xl hover:bg-green-700 disabled:opacity-50">{{ __("Approve") }}</button>
							</template>
							<span v-else class="text-xs text-gray-500">{{ __("Waiting for a user who may approve it") }}</span>
						</div>
					</div>
				</div>
			</div>

			<!-- Delivery Return Requests -->
			<div v-if="filteredReturnRequests.length" class="mb-8">
				<div class="flex items-center gap-2 mb-4">
					<span class="w-3 h-3 rounded-full bg-red-500 animate-pulse"></span>
					<h2 class="text-base font-bold text-red-700">{{ __("Delivery Return Requests") }}</h2>
					<span class="ml-1 px-2 py-0.5 bg-red-100 text-red-700 rounded-full text-xs font-bold">{{ filteredReturnRequests.length }}</span>
				</div>
				<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
					<div v-for="r in filteredReturnRequests" :key="r.name"
						class="bg-white rounded-2xl border-2 border-red-200 shadow-sm overflow-hidden flex flex-col">
						<div class="px-5 py-4 border-b border-red-100 bg-red-50 flex items-start justify-between">
							<div>
								<div class="text-sm font-bold text-red-900">↩ {{ r.custom_number_order || r.sales_invoice }}</div>
								<div class="text-xs text-red-600 mt-0.5">{{ r.order_type || "Delivery" }}<span v-if="r.branch"> — {{ r.branch }}</span></div>
							</div>
							<span class="px-2.5 py-1 rounded-full text-xs font-bold uppercase tracking-wider bg-red-100 text-red-700">{{ __("Return") }}</span>
						</div>
						<div class="p-4 flex-1 space-y-1 text-sm text-gray-700">
							<div class="font-semibold text-gray-900">{{ r.customer_name || r.customer }}</div>
							<div v-if="r.mobile" class="text-xs text-gray-500">📞 {{ r.mobile }}</div>
							<div v-if="r.reason" class="mt-2 p-2.5 bg-red-50 rounded-lg border border-red-100">
								<div class="text-xs font-bold text-red-600 mb-0.5">{{ __("Reason:") }}</div>
								<div class="text-sm text-red-800">{{ r.reason }}</div>
							</div>
							<div v-if="r.requested_items && r.requested_items.length" class="mt-2 p-2.5 bg-gray-50 rounded-lg border border-gray-200">
								<div class="text-xs font-bold text-gray-600 mb-0.5">{{ __("Items to return:") }}</div>
								<div v-for="(it, i) in r.requested_items" :key="i" class="text-xs text-gray-800">{{ it.item_name }} × {{ it.qty }}<template v-if="it.is_addition"> ({{ __("Addition") }})</template></div>
								<div v-if="r.refund_amount" class="text-xs text-gray-600 mt-1">{{ __("Refund") }}: {{ formatNumber(r.refund_amount) }}</div>
							</div>
							<div v-if="r.return_handling" class="text-xs font-semibold" :class="r.return_handling === 'wastage' ? 'text-amber-700' : 'text-blue-700'">
								{{ r.return_handling === 'wastage' ? __('Wastage') : r.return_handling === 'loaded' ? __('Charge to Employee') : __('Back to Stock') }} — {{ __("branch's choice") }}
							</div>
							<div class="text-xs text-gray-400 mt-1">{{ __('By') }}: {{ r.requested_by }}</div>
						</div>
						<div class="px-4 py-3 border-t border-red-100 flex items-center gap-2 bg-gray-50">
							<div class="text-sm font-bold text-gray-900 mr-auto">{{ formatNumber(r.grand_total) }}</div>
							<button @click="viewOrder(r.sales_invoice)" :title="__('View')" :aria-label="__('View')" class="p-2 text-gray-700 bg-white border border-gray-300 hover:bg-gray-50 rounded-xl transition-colors">
								<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>
							</button>
							<template v-if="mayApprove.return">
								<button @click="rejectReturnRequest(r)" :disabled="returnBusy === r.name" class="px-3 py-2 text-sm font-bold text-gray-700 bg-white border border-gray-300 rounded-xl hover:bg-gray-100 disabled:opacity-50">{{ __("Reject") }}</button>
								<button @click="approveReturnRequest(r)" :disabled="returnBusy === r.name" class="px-3 py-2 text-sm font-bold text-white bg-green-600 rounded-xl hover:bg-green-700 disabled:opacity-50">{{ returnBusy === r.name ? __("…") : __("Approve") }}</button>
							</template>
							<span v-else class="text-xs text-gray-500">{{ __("Waiting for a user who may approve it") }}</span>
						</div>
					</div>
				</div>
			</div>

			<!-- Branch Return Approvals (past KDS grace window — Branch Manager) -->
			<div v-if="filteredBranchApprovals.length" class="mb-8">
				<div class="flex items-center gap-2 mb-4">
					<span class="w-3 h-3 rounded-full bg-orange-500 animate-pulse"></span>
					<h2 class="text-base font-bold text-orange-700">{{ __("Branch Return Approvals") }}</h2>
					<span class="ml-1 px-2 py-0.5 bg-orange-100 text-orange-700 rounded-full text-xs font-bold">{{ filteredBranchApprovals.length }}</span>
				</div>
				<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
					<div v-for="r in filteredBranchApprovals" :key="r.name"
						class="bg-white rounded-2xl border-2 border-orange-200 shadow-sm overflow-hidden flex flex-col">
						<div class="px-5 py-4 border-b border-orange-100 bg-orange-50 flex items-start justify-between">
							<div>
								<div class="text-sm font-bold text-orange-900">⛔ {{ r.custom_number_order || r.sales_invoice }}</div>
								<div class="text-xs text-orange-600 mt-0.5">{{ (r.return_source || 'User').toLowerCase().includes('call') ? 'By Call Center' : 'By User' }}<span v-if="r.branch"> — {{ r.branch }}</span></div>
							</div>
							<span v-if="r.minutes_since_kds != null" class="px-2.5 py-1 rounded-full text-xs font-bold bg-orange-100 text-orange-700">{{ r.minutes_since_kds }} min in kitchen</span>
						</div>
						<div class="p-4 flex-1 space-y-1 text-sm text-gray-700">
							<div class="font-semibold text-gray-900">{{ r.customer_name || r.customer }}</div>
							<div v-if="r.mobile" class="text-xs text-gray-500">📞 {{ r.mobile }}</div>
							<div v-if="r.reason && r.reason !== 'No Remarks'" class="mt-2 p-2.5 bg-orange-50 rounded-lg border border-orange-100">
								<div class="text-xs font-bold text-orange-600 mb-0.5">{{ __("Reason:") }}</div>
								<div class="text-sm text-orange-800">{{ r.reason }}</div>
							</div>
							<div class="text-xs text-gray-400 mt-1">{{ __('By') }}: {{ r.requested_by }}</div>
						</div>
						<div class="px-4 py-3 border-t border-orange-100 flex items-center gap-2 bg-gray-50">
							<div class="text-sm font-bold text-gray-900 mr-auto">{{ formatNumber(r.grand_total) }}</div>
							<button @click="viewOrder(r.sales_invoice)" :title="__('View')" :aria-label="__('View')" class="p-2 text-gray-700 bg-white border border-gray-300 hover:bg-gray-50 rounded-xl transition-colors">
								<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>
							</button>
							<template v-if="mayApprove.branchReturn">
								<button @click="rejectBranchReturn(r)" :disabled="branchBusy === r.name" class="px-3 py-2 text-sm font-bold text-gray-700 bg-white border border-gray-300 rounded-xl hover:bg-gray-100 disabled:opacity-50">{{ __("Reject") }}</button>
								<button @click="approveBranchReturn(r)" :disabled="branchBusy === r.name" class="px-3 py-2 text-sm font-bold text-white bg-green-600 rounded-xl hover:bg-green-700 disabled:opacity-50">{{ branchBusy === r.name ? __("…") : __("Approve Return") }}</button>
							</template>
							<span v-else class="text-xs text-gray-500">{{ __("Waiting for a user who may approve it") }}</span>
						</div>
					</div>
				</div>
			</div>

			<!-- Orders Grid -->
			<div v-else-if="!filteredOrders.length && !filteredFailedDeliveries.length && !filteredStatusRequests.length && !filteredCouponRequests.length && !filteredReturnRequests.length && !filteredBranchApprovals.length" class="flex flex-col items-center justify-center py-24 bg-white rounded-2xl border border-gray-200 shadow-sm text-center px-4">
				<div class="w-20 h-20 bg-blue-50 rounded-full flex items-center justify-center mb-6">
					<svg class="w-10 h-10 text-blue-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
						<path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4" />
					</svg>
				</div>
				<h2 class="text-xl font-bold text-gray-900 mb-2">{{ __("All Caught Up!") }}</h2>
				<p class="text-gray-500 max-w-sm mx-auto mb-6">{{ __("No pending actions at the moment.") }}</p>
				<button @click="fetchOrders" class="px-5 py-2 text-sm font-semibold text-blue-600 bg-blue-50 hover:bg-blue-100 rounded-lg transition-colors">
					{{ __("Check Again") }}
				</button>
			</div>

			<!-- Call Center Orders Grid -->
			<div v-if="filteredOrders.length" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
				<div
					v-for="order in filteredOrders"
					:key="order.name"
					class="bg-white rounded-2xl border border-gray-200 shadow-sm hover:shadow-md hover:border-blue-300 transition-all overflow-hidden flex flex-col"
				>
					<!-- Top Banner -->
					<div class="px-5 py-4 border-b border-gray-100 flex items-start justify-between bg-gradient-to-r from-gray-50 to-white">
						<div>
							<div class="text-sm font-bold text-gray-900 flex items-center gap-1.5">
								<span class="w-2 h-2 rounded-full bg-amber-500 animate-pulse"></span>
								{{ order.custom_number_order || order.name }}
							</div>
							<div v-if="order.custom_number_order" class="text-[11px] text-gray-400 mt-0.5">{{ order.name }}</div>
							<div class="text-xs text-gray-600 mt-1 font-medium">👤 {{ order.customer_name || order.customer }}</div>
							<div v-if="order.mobile_no" class="text-xs text-gray-500" dir="ltr">📞 {{ order.mobile_no }}<span v-if="order.other_mobile_no"> · {{ order.other_mobile_no }}</span></div>
							<div class="text-xs text-gray-400 mt-1 flex items-center gap-1">
								<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
									<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
								</svg>
								{{ formatTimeAgo(order.posting_date, order.posting_time) }}
							</div>
						</div>
						<span :class="getOrderTypeClass(order.custom_order_type)" class="px-2.5 py-1 rounded-full text-xs font-bold uppercase tracking-wider">
							{{ order.custom_order_type || "Pickup" }}
						</span>
					</div>

					<!-- Details Section -->
					<div class="p-5 flex-1 space-y-4">
						<!-- Customer Info -->
						<div class="flex items-start gap-3">
							<div class="w-8 h-8 rounded-full bg-blue-50 flex items-center justify-center flex-shrink-0 text-blue-600 font-bold text-sm">
								{{ (order.customer_name || "C").charAt(0).toUpperCase() }}
							</div>
							<div>
								<div class="text-sm font-semibold text-gray-900">{{ order.customer_name }}</div>
								<div v-if="order.mobile_no" class="text-xs text-gray-600 mt-0.5" dir="ltr">📞 {{ order.mobile_no }}<span v-if="order.other_mobile_no" class="text-gray-400"> · {{ order.other_mobile_no }}</span></div>
								<div class="text-xs text-gray-400 mt-0.5">{{ order.customer }}</div>
							</div>
						</div>

						<!-- Branch Info -->
						<div class="flex items-center gap-2 text-xs text-gray-500 bg-gray-50 rounded-lg p-2.5">
							<svg class="w-4 h-4 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
								<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4" />
							</svg>
							<span><strong>{{ __("Branch:") }}</strong> {{ order.branch }}</span>
						</div>

						<!-- Items List Preview -->
						<div class="border-t border-gray-100 pt-3">
							<div class="text-xs font-bold text-gray-400 uppercase tracking-wider mb-2">{{ __("Items Summary") }}</div>
							<div class="space-y-1.5 max-h-32 overflow-y-auto pr-1">
								<div v-for="(item, idx) in order.items" :key="idx" class="flex justify-between items-center text-sm">
									<span class="text-gray-700 truncate max-w-[200px]" :title="item.item_name || item.item_code">
										{{ item.item_name || item.item_code }}
									</span>
									<span class="text-gray-900 font-semibold bg-gray-100 px-2 py-0.5 rounded text-xs">
										x{{ item.qty }}
									</span>
								</div>
							</div>
						</div>
					</div>

					<!-- Bottom Action Area -->
					<div class="px-5 py-4 border-t border-gray-100 flex items-center justify-between bg-gray-50">
						<div>
							<div class="text-xs text-gray-400">{{ __("Total Value") }}</div>
							<div class="text-base font-bold text-gray-900">{{ formatNumber(order.grand_total) }}</div>
						</div>
						<div class="flex items-center gap-2">
							<button @click="viewOrder(order.name)" :title="__('View')" :aria-label="__('View')" class="p-2 text-gray-700 bg-white border border-gray-300 hover:bg-gray-50 rounded-xl transition-colors">
								<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>
							</button>
							<button
								@click="openRejectDialog(order)"
								class="flex items-center gap-1.5 px-4 py-2 text-sm font-bold text-red-600 bg-red-50 hover:bg-red-100 active:bg-red-200 border border-red-200 rounded-xl transition-all active:scale-95"
							>
								<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
									<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
								</svg>
								{{ __("Reject") }}
							</button>
							<button
								@click="takeAction(order)"
								class="flex items-center gap-1.5 px-4 py-2 text-sm font-bold text-white bg-blue-600 hover:bg-blue-700 active:bg-blue-800 rounded-xl transition-all shadow-sm shadow-blue-200 active:scale-95"
							>
								{{ __("Take Action") }}
								<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
									<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
								</svg>
							</button>
						</div>
					</div>
				</div>
			</div>
		</div>

		<!-- Reject Order Dialog -->
		<div v-if="rejectDialog.show" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm">
			<div class="bg-white rounded-2xl shadow-xl w-full max-w-md mx-4 overflow-hidden">
				<div class="px-6 py-5 border-b border-gray-100 flex items-center gap-3">
					<div class="w-10 h-10 rounded-full bg-red-50 flex items-center justify-center flex-shrink-0">
						<svg class="w-5 h-5 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
							<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
						</svg>
					</div>
					<div>
						<h3 class="text-base font-bold text-gray-900">{{ __("Reject Order Payment") }}</h3>
						<p class="text-xs text-gray-500 mt-0.5">{{ rejectDialog.order?.custom_number_order || rejectDialog.order?.name }}</p>
					</div>
				</div>
				<div class="px-6 py-5 space-y-4">
					<p class="text-sm text-gray-600">{{ __("Are you sure you want to reject this order? The invoice will be flagged and removed from the pending list.") }}</p>
					<div>
						<label class="block text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1.5">{{ __("Rejection Reason") }} <span class="text-gray-400 font-normal normal-case">({{ __("optional") }})</span></label>
						<textarea
							v-model="rejectDialog.reason"
							rows="3"
							:placeholder="__('Enter reason for rejecting this order...')"
							class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-red-400 focus:border-red-400 outline-none resize-none transition-all"
						></textarea>
					</div>
				</div>
				<div class="px-6 py-4 border-t border-gray-100 flex items-center justify-end gap-3 bg-gray-50">
					<button
						@click="rejectDialog.show = false"
						:disabled="rejectDialog.loading"
						class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 hover:bg-gray-50 rounded-lg transition-colors disabled:opacity-50"
					>
						{{ __("Cancel") }}
					</button>
					<button
						@click="confirmReject"
						:disabled="rejectDialog.loading"
						class="flex items-center gap-2 px-4 py-2 text-sm font-bold text-white bg-red-600 hover:bg-red-700 rounded-lg transition-colors disabled:opacity-50"
					>
						<svg v-if="rejectDialog.loading" class="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
							<circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
							<path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
						</svg>
						{{ __("Confirm Reject") }}
					</button>
				</div>
			</div>
		</div>

		<!-- Reject Delivery Return Request Dialog -->
		<div v-if="returnRejectDialog.show" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm">
			<div class="bg-white rounded-2xl shadow-xl w-full max-w-md mx-4 overflow-hidden">
				<div class="px-6 py-5 border-b border-gray-100 flex items-center gap-3">
					<div class="w-10 h-10 rounded-full bg-red-50 flex items-center justify-center flex-shrink-0">
						<svg class="w-5 h-5 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
							<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
						</svg>
					</div>
					<div>
						<h3 class="text-base font-bold text-gray-900">{{ __("Reject Return Request") }}</h3>
						<p class="text-xs text-gray-500 mt-0.5">{{ returnRejectDialog.request?.custom_number_order || returnRejectDialog.request?.sales_invoice }}</p>
					</div>
				</div>
				<div class="px-6 py-5 space-y-4">
					<p class="text-sm text-gray-600">{{ __("The order is left untouched. This reason is shown back on the dispatcher card so the order can be assigned again.") }}</p>
					<div>
						<label class="block text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1.5">{{ __("Reject Reason") }}</label>
						<textarea
							v-model="returnRejectDialog.reason"
							rows="3"
							:placeholder="__('Why is this return being rejected?')"
							class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-red-400 focus:border-red-400 outline-none resize-none transition-all"
						></textarea>
						<p v-if="returnRejectDialog.error" class="text-xs text-red-600 mt-1.5">{{ returnRejectDialog.error }}</p>
					</div>
				</div>
				<div class="px-6 py-4 border-t border-gray-100 flex items-center justify-end gap-3 bg-gray-50">
					<button
						@click="returnRejectDialog.show = false"
						:disabled="returnRejectDialog.loading"
						class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 hover:bg-gray-50 rounded-lg transition-colors disabled:opacity-50"
					>
						{{ __("Cancel") }}
					</button>
					<button
						@click="confirmRejectReturnRequest"
						:disabled="returnRejectDialog.loading"
						class="flex items-center gap-2 px-4 py-2 text-sm font-bold text-white bg-red-600 hover:bg-red-700 rounded-lg transition-colors disabled:opacity-50"
					>
						<svg v-if="returnRejectDialog.loading" class="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
							<circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
							<path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
						</svg>
						{{ __("Confirm Reject") }}
					</button>
				</div>
			</div>
		</div>

		<!-- Password Confirmation Dialog -->
		<div v-if="showPasswordDialog" class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50" @click.self="cancelDelete">
			<div class="bg-white rounded-xl shadow-2xl w-full max-w-sm overflow-hidden">
				<div class="px-6 py-4 border-b border-gray-200">
					<h3 class="text-lg font-semibold text-gray-900">{{ __("Confirm Password") }}</h3>
					<p v-if="orderToDelete" class="text-xs text-gray-500 mt-0.5">{{ orderToDelete.custom_number_order || orderToDelete.order_reference }}</p>
					<p v-else-if="passwordPurpose === 'returnRequest' && activeReturnRequest" class="text-xs text-gray-500 mt-0.5">{{ activeReturnRequest.custom_number_order || activeReturnRequest.sales_invoice }}</p>
				</div>
				<div class="p-6">
					<div class="relative">
						<input
							:ref="el => passwordInputRef = el"
							v-model="passwordInput"
							type="password"
							autocomplete="new-password"
							:placeholder="__('Enter Password')"
							class="w-full px-4 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none"
							@keyup.enter="confirmDelete"
						/>
					</div>
					<p v-if="passwordError" class="mt-2 text-sm text-red-600">{{ passwordError }}</p>
				</div>
				<div class="flex items-center justify-end gap-3 px-6 py-4 border-t border-gray-200 bg-gray-50">
					<button @click="cancelDelete" class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50">{{ __("Cancel") }}</button>
					<button @click="confirmDelete" class="px-4 py-2 text-sm font-medium text-white bg-red-600 rounded-lg hover:bg-red-700">{{ __("Confirm") }}</button>
				</div>
			</div>
		</div>

		<!-- Wastage Question Dialog -->
		<div v-if="showWastageQuestion" class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50" @click.self="cancelWastageQuestion">
			<div class="bg-white rounded-xl shadow-2xl w-full max-w-sm overflow-hidden">
				<div class="px-6 py-4 border-b border-gray-200">
					<h3 class="text-lg font-semibold text-gray-900">{{ __("Order Cancellation") }}</h3>
				</div>
				<div class="p-6">
					<p class="text-sm text-gray-700">{{ __("Is this order a wastage?") }}</p>
				</div>
				<div class="flex items-center justify-end gap-3 px-6 py-4 border-t border-gray-200 bg-gray-50">
					<button @click="cancelWastageQuestion" class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50">{{ __("Cancel") }}</button>
					<button @click="handleNotWastage" class="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700">{{ __("No") }}</button>
					<button @click="handleWastage" class="px-4 py-2 text-sm font-medium text-white bg-amber-500 rounded-lg hover:bg-amber-600">{{ __("Yes, Wastage") }}</button>
				</div>
			</div>
		</div>

		<!-- Wastage Items Dialog -->
		<div v-if="showWastageItems" class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50" @click.self="cancelWastageItems">
			<div class="bg-white rounded-xl shadow-2xl w-full max-w-2xl max-h-[80vh] overflow-hidden">
				<div class="px-6 py-4 border-b border-gray-200">
					<h3 class="text-lg font-semibold text-gray-900">{{ __("Select Items for Stock Return") }}</h3>
				</div>
				<div class="p-6 overflow-auto max-h-[60vh] space-y-4">
					<div class="flex items-center gap-6 pb-2">
						<label class="flex items-center gap-2 text-sm cursor-pointer">
							<input type="radio" v-model="wastageStockEntryType" value="Consumptions" class="w-4 h-4 text-amber-600" />
							<span class="font-medium">{{ __("Wastage (هالك)") }}</span>
						</label>
						<label class="flex items-center gap-2 text-sm cursor-pointer">
							<input type="radio" v-model="wastageStockEntryType" value="Loaded" class="w-4 h-4 text-blue-600" />
							<span class="font-medium">{{ __("Loaded") }}</span>
						</label>
					</div>
					<div v-if="wastageStockEntryType === 'Loaded'" class="space-y-2 pb-2">
						<label class="block text-xs font-bold text-gray-600 uppercase tracking-wider">{{ __("Select Employee") }} <span class="text-red-500">*</span></label>
						<div class="relative">
							<input v-model="employeeSearch" type="text" :placeholder="__('Search employee...')"
								class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none"
								@input="searchEmployees" />
							<div v-if="employees.length" class="absolute z-[60] left-0 right-0 mt-1 bg-white border border-gray-200 rounded-lg shadow-xl max-h-48 overflow-auto">
								<button v-for="emp in employees" :key="emp.name"
									@click="selectedEmployee = emp.name; employeeSearch = emp.employee_name; employees = []"
									class="w-full text-start px-3 py-2 text-sm hover:bg-blue-50 border-b border-gray-50 last:border-0">
									<span class="font-medium text-gray-900">{{ emp.employee_name }}</span>
									<span class="text-xs text-gray-400 ms-2">{{ emp.name }}</span>
								</button>
							</div>
						</div>
					</div>
					<p class="text-sm text-gray-600">{{ __("Select items to return to stock. Unselected items will be marked as wastage.") }}</p>
					<table class="w-full text-sm border border-gray-200 rounded-lg overflow-hidden">
						<thead class="bg-gray-50">
							<tr>
								<th class="px-3 py-2 text-start text-xs font-semibold text-gray-600"><input type="checkbox" @change="toggleAllWastageItems($event)" class="rounded" /></th>
								<th class="px-3 py-2 text-start text-xs font-semibold text-gray-600">{{ __("Item") }}</th>
								<th class="px-3 py-2 text-center text-xs font-semibold text-gray-600">{{ __("Original Qty") }}</th>
								<th class="px-3 py-2 text-center text-xs font-semibold text-gray-600">{{ __("Return Qty") }}</th>
							</tr>
						</thead>
						<tbody class="divide-y divide-gray-100">
							<tr v-for="(item, idx) in wastageItems" :key="idx">
								<td class="px-3 py-2"><input type="checkbox" v-model="item.selected" class="rounded" /></td>
								<td class="px-3 py-2 text-gray-700">{{ item.item_name || item.item_code }}</td>
								<td class="px-3 py-2 text-center text-gray-700">{{ item.original_qty }}</td>
								<td class="px-3 py-2 text-center">
									<input v-model.number="item.return_qty" type="number" :max="item.original_qty" :min="0"
										class="w-20 px-2 py-1 border border-gray-300 rounded text-sm text-center focus:ring-2 focus:ring-blue-500 outline-none" />
								</td>
							</tr>
						</tbody>
					</table>
				</div>
				<div class="flex items-center justify-end gap-3 px-6 py-4 border-t border-gray-200 bg-gray-50">
					<button @click="cancelWastageItems" class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50">{{ wastageContext === 'branch' ? __("Skip") : __("Cancel") }}</button>
					<button @click="confirmWastageItems" class="px-4 py-2 text-sm font-medium text-white bg-red-600 rounded-lg hover:bg-red-700">{{ wastageContext === 'branch' ? __("Confirm Wastage") : __("Confirm Cancellation") }}</button>
				</div>
			</div>
		</div>

		<!-- Charge Driver Fee Dialog -->
		<div v-if="showChargeDriverDialog" class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50">
			<div class="bg-white rounded-xl shadow-2xl w-full max-w-sm overflow-hidden">
				<div class="px-6 py-4 border-b border-gray-200">
					<h3 class="text-lg font-semibold text-gray-900">{{ __("Charge Driver Fee?") }}</h3>
					<p v-if="orderToDelete?.driver" class="text-xs text-gray-500 mt-0.5">{{ orderToDelete.driver }}</p>
				</div>
				<div class="p-6 space-y-4">
					<p class="text-sm text-gray-700">{{ __("Do you want to charge the driver a fee for this failed delivery?") }}</p>
					<div>
						<label class="block text-xs font-bold text-gray-600 uppercase tracking-wider mb-1">{{ __("Charge Amount") }}</label>
						<input v-model.number="chargeDriverAmount" type="number" min="0" step="0.01"
							class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-red-500 outline-none" />
					</div>
					<div>
						<label class="block text-xs font-bold text-gray-600 uppercase tracking-wider mb-1">{{ __("Notes") }}</label>
						<textarea v-model="chargeDriverNotes" rows="2"
							class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-red-500 outline-none resize-none" />
					</div>
				</div>
				<div class="flex items-center justify-end gap-3 px-6 py-4 border-t border-gray-200 bg-gray-50">
					<button @click="skipChargeDriver" class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50">
						{{ __("No Charge") }}
					</button>
					<button @click="confirmChargeDriver(true)" :disabled="!chargeDriverAmount || chargeDriverAmount <= 0"
						class="px-4 py-2 text-sm font-medium text-white bg-red-600 rounded-lg hover:bg-red-700 disabled:opacity-50">
						{{ __("Charge Driver") }}
					</button>
				</div>
			</div>
		</div>

		<!-- Payment Dialog -->
		<PaymentDialog
			v-model="showPaymentDialog"
			:grand-total="cartStore.grandTotal"
			:subtotal="cartStore.subtotal"
			:discount-eligible-subtotal="cartStore.discountEligibleSubtotal"
			:pos-profile="shiftStore.profileName"
			:currency="shiftStore.profileCurrency"
			:is-offline="offlineStore.isOffline"
			:allow-partial-payment="posSettingsStore.allowPartialPayment"
			:allow-credit-sale="posSettingsStore.allowCreditSale"
			:allow-customer-credit-payment="posSettingsStore.allowCustomerCreditPayment"
			:allow-write-off="posSettingsStore.allowWriteOffChange"
			:write-off-limit="shiftStore.writeOffLimit"
			:customer="cartStore.customer"
			:company="shiftStore.profileCompany"
			:additional-discount="cartStore.additionalDiscount"
			:items="cartStore.invoiceItems"
			:tax-amount="cartStore.totalTax"
			:discount-amount="cartStore.totalDiscount"
			:target-doctype="cartStore.targetDoctype"
			:is-submitting="cartStore.isSubmitting"
			@payment-completed="handlePaymentCompleted"
			@update-additional-discount="handleAdditionalDiscountUpdate"
		/>

		<!-- Return approval: same rich dialog as All Orders "Delete Order" -->
		<ReturnInvoiceDialog
			v-model="showReturnInvoiceDialog"
			:pos-profile="returnDialogProfile"
			:pos-opening-shift="returnDialogShift"
			:currency="returnDialogCurrency"
			:preselected-invoice="returnPreselected"
			:return-source="returnFlowMode === 'request' ? 'Call Center' : 'User'"
			:default-handling="returnFlowMode === 'request' ? activeReturnRequest?.return_handling : null"
			:default-reason-type="returnFlowMode === 'request' ? activeReturnRequest?.reason_type : null"
			:default-reason-details="returnFlowMode === 'request' ? activeReturnRequest?.reason_details : null"
			:return-request="returnFlowMode === 'request' ? activeReturnRequest?.name : null"
			:approved-manager="returnFlowMode === 'request' ? approvedManager : null"
			@return-created="handleReturnRequestReturnCreated"
		/>

		<!-- Wastage question after the return is created (Return Request flow) -->
		<div v-if="rrShowWastageQuestion" class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50">
			<div class="bg-white rounded-2xl shadow-xl max-w-sm w-full p-6">
				<h3 class="text-lg font-bold text-gray-900 mb-2">{{ __("Record wastage?") }}</h3>
				<p class="text-sm text-gray-600 mb-5">{{ __("Are the returned items wastage (consumed out of stock)? Choose No to keep them in stock.") }}</p>
				<div class="flex gap-3">
					<button @click="rrWastageNo" class="flex-1 px-4 py-2 text-sm font-bold text-gray-700 bg-gray-100 rounded-lg hover:bg-gray-200">{{ __("No, keep in stock") }}</button>
					<button @click="rrWastageYes" class="flex-1 px-4 py-2 text-sm font-bold text-white bg-red-600 rounded-lg hover:bg-red-700">{{ __("Yes, wastage") }}</button>
				</div>
			</div>
		</div>

		<!-- Failed delivery: who bears the order / delivery value? -->
		<div v-if="showFailedCostDialog" class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50">
			<div class="bg-white rounded-2xl shadow-xl max-w-sm w-full p-6">
				<h3 class="text-lg font-bold text-gray-900 mb-1">{{ __("مين هيتحمل قيمة الأوردر؟") }}</h3>
				<p class="text-sm text-gray-600 mb-4">{{ __("Who bears the value of this failed delivery — the driver or the company?") }}</p>
				<p v-if="activeFailedDelivery?.driver" class="text-xs text-gray-500 mb-4">🚗 {{ activeFailedDelivery.driver }}</p>
				<div class="mb-4">
					<label class="block text-xs font-bold text-gray-600 uppercase tracking-wider mb-1">{{ __("المبلغ / قيمة الدليفري") }}</label>
					<input v-model.number="failedChargeAmount" type="number" min="0" step="0.01"
						class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-red-500 outline-none" />
				</div>
				<div class="mb-5">
					<label class="block text-xs font-bold text-gray-600 uppercase tracking-wider mb-1">{{ __("Notes") }}</label>
					<textarea v-model="failedChargeNotes" rows="2"
						class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-red-500 outline-none resize-none" />
				</div>
				<div class="flex gap-3">
					<button @click="finaliseFailedReturn(false)" :disabled="returnBusy === activeFailedDelivery?.name"
						class="flex-1 px-4 py-2 text-sm font-bold text-gray-700 bg-gray-100 rounded-lg hover:bg-gray-200 disabled:opacity-50">
						🏢 {{ __("الشركة تتحمل") }}
					</button>
					<button @click="finaliseFailedReturn(true)" :disabled="returnBusy === activeFailedDelivery?.name || !failedChargeAmount || failedChargeAmount <= 0"
						class="flex-1 px-4 py-2 text-sm font-bold text-white bg-red-600 rounded-lg hover:bg-red-700 disabled:opacity-50">
						🚗 {{ __("الطيار يتحمل") }}
					</button>
				</div>
			</div>
		</div>

		<!-- Branch approval: manager password -->
		<div v-if="showBranchPwd" class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50">
			<div class="bg-white rounded-2xl shadow-xl max-w-sm w-full p-6">
				<h3 class="text-lg font-bold text-gray-900 mb-1">{{ __("Manager Password") }}</h3>
				<p class="text-sm text-gray-600 mb-4">{{ __("Enter the manager password to approve this return.") }}</p>
				<p v-if="pendingBranchApproval" class="text-xs text-gray-500 mb-3">⛔ {{ pendingBranchApproval.custom_number_order || pendingBranchApproval.sales_invoice }}<span v-if="pendingBranchApproval.branch"> — {{ pendingBranchApproval.branch }}</span></p>
				<input v-model="branchPwd" type="password" autocomplete="new-password" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-green-500 outline-none" @keyup.enter="confirmBranchApprovalPwd" />
				<p v-if="branchPwdError" class="mt-2 text-sm text-red-600">{{ branchPwdError }}</p>
				<div class="flex gap-3 mt-4">
					<button @click="showBranchPwd = false; pendingBranchApproval = null" class="flex-1 py-2 text-sm font-medium text-gray-700 bg-gray-100 rounded-lg hover:bg-gray-200">{{ __("Cancel") }}</button>
					<button @click="confirmBranchApprovalPwd" :disabled="!branchPwd || branchBusy" class="flex-1 py-2 text-sm font-bold text-white bg-green-600 rounded-lg hover:bg-green-700 disabled:opacity-50">{{ branchBusy ? __("…") : __("Approve") }}</button>
				</div>
			</div>
		</div>
		<InvoiceDetailDialog v-model="showOrderView" :invoice-name="viewedOrder" :can-print="false" />
	</div>
</template>

<script setup>
import { isForThisDevice } from "@/composables/useBranchScope"
import { ref, computed, onMounted, onUnmounted, watch } from "vue"
import { useRouter } from "vue-router"
import { usePOSCartStore } from "@/stores/posCart"
import { usePOSUIStore } from "@/stores/posUI"
import { usePOSShiftStore } from "@/stores/posShift"
import { usePOSSettingsStore } from "@/stores/posSettings"
import { usePOSSyncStore } from "@/stores/posSync"
import { useItemSearchStore } from "@/stores/itemSearch"
import { useStockStore } from "@/stores/stock"
import { useBootstrapStore } from "@/stores/bootstrap"
import { useToast } from "@/composables/useToast"
import PaymentDialog from "@/components/sale/PaymentDialog.vue"
import InvoiceDetailDialog from "@/components/invoices/InvoiceDetailDialog.vue"
import ReturnInvoiceDialog from "@/components/sale/ReturnInvoiceDialog.vue"
import { call } from "@/utils/apiWrapper"
import { __ } from "@/utils/translation"
import {
	printInvoiceByName,
	printWithSilentFallback,
} from "@/utils/printInvoice"
import { parseError } from "@/utils/errorHandler"
import { useRealtimeOrders } from "@/composables/useRealtimeOrders"

const router = useRouter()

const showOrderView = ref(false)
const viewedOrder = ref("")
const viewOrder = (name) => {
	viewedOrder.value = name
	showOrderView.value = true
}
const cartStore = usePOSCartStore()
const uiStore = usePOSUIStore()
const shiftStore = usePOSShiftStore()
const posSettingsStore = usePOSSettingsStore()
const offlineStore = usePOSSyncStore()
const itemStore = useItemSearchStore()
const stockStore = useStockStore()
const { showSuccess, showError, showWarning } = useToast()

// State
const orders = ref([])
const failedDeliveries = ref([])
const statusRequests = ref([])
const statusBusy = ref(null)
const couponRequests = ref([])
const couponBusy = ref(null)
const returnRequests = ref([])
const passwordPurpose = ref("") // "" = cancel flow, "returnRequest" = approving a return request
const returnBusy = ref(null)
const branchApprovals = ref([])
const branchBusy = ref(null)
// Branch approval: manager password + (reuses the existing wastage-items dialog)
const showBranchPwd = ref(false)
const branchPwd = ref("")
const branchPwdError = ref("")
const pendingBranchApproval = ref(null)
const branchWastageInvoice = ref(null)
const wastageContext = ref(null)  // 'branch' → wastage dialog finalises a branch-approved return
// Approval-return dialog (mirrors the All Orders "Delete Order" flow)
const showReturnInvoiceDialog = ref(false)
const returnPreselected = ref(null)       // { name } for ReturnInvoiceDialog
const returnFlowMode = ref("request")     // 'request' (Return Request) | 'failed' (Failed Delivery)
const activeReturnRequest = ref(null)     // the Delivery Return Request being approved
const activeFailedDelivery = ref(null)    // the Failed Delivery assignment being returned
const returnDialogProfile = ref(null)
const returnDialogShift = ref(null)
const returnDialogCurrency = ref(null)
const rrShowWastageQuestion = ref(false)
const rrWastageTargetInvoice = ref(null)  // created RETURN invoice name
const rrWastageItems = ref([])
// Failed delivery: who bears the order/delivery value
const showFailedCostDialog = ref(false)
const failedChargeAmount = ref(0)
const failedChargeNotes = ref("")
const loading = ref(false)
const search = ref("")
const orderTypeFilter = ref("all")
const showPaymentDialog = ref(false)
const isSubmittingSuccess = ref(false)
const rejectDialog = ref({ show: false, order: null, reason: "", loading: false })
const returnRejectDialog = ref({ show: false, request: null, reason: "", loading: false, error: "" })
const posProfile = ref(null)
// Cancel flow (mirrors AllOrders)
const orderToDelete = ref(null)
const approvedManager = ref(null)
const showPasswordDialog = ref(false)
const passwordInput = ref("")
const passwordError = ref("")
const passwordInputRef = ref(null)
const showWastageQuestion = ref(false)
const showWastageItems = ref(false)
const wastageItems = ref([])
const wastageStockEntryType = ref("Consumptions")
const selectedEmployee = ref(null)
const employeeSearch = ref("")
const employees = ref([])
const showChargeDriverDialog = ref(false)
const chargeDriverAmount = ref(0)
const chargeDriverNotes = ref("")
const pendingCancellationArgs = ref(null)

// Actions
const goBack = () => router.push("/")

// Who may approve each kind of request is set in POS Feature Access; the server checks the same.
const bootstrapStore = useBootstrapStore()
const mayApprove = computed(() => ({
	return: bootstrapStore.hasFeature("call_center_return_approval"),
	branchReturn: bootstrapStore.hasFeature("branch_return_approval"),
	coupon: bootstrapStore.hasFeature("coupon_approval"),
	customer: bootstrapStore.hasFeature("customer_status_approval"),
}))

const openRejectDialog = (order) => {
	rejectDialog.value = { show: true, order, reason: "", loading: false }
}

const confirmReject = async () => {
	rejectDialog.value.loading = true
	try {
		await call("ecs_posnext.api.invoices.reject_order_payment", {
			invoice_name: rejectDialog.value.order.name,
			reason: rejectDialog.value.reason,
		})
		rejectDialog.value.show = false
		showSuccess(__("Order {0} has been rejected", [rejectDialog.value.order.custom_number_order || rejectDialog.value.order.name]))
		await fetchOrders()
	} catch (error) {
		console.error("Failed to reject order:", error)
		showError(__("Failed to reject order"))
	} finally {
		rejectDialog.value.loading = false
	}
}

const fetchOrders = async ({ quiet = false } = {}) => {
	if (!quiet) loading.value = true
	try {
		const [r, fd, sr, cr, rr, br] = await Promise.all([
			call("ecs_posnext.api.invoices.get_need_my_action_orders"),
			call("ecs_posnext.ecs_posnext.api.dispatcher.get_failed_delivery_orders"),
			call("ecs_posnext.api.customer_status.get_pending_customer_status_requests"),
			call("ecs_posnext.api.customers.get_pending_coupon_requests"),
			call("ecs_posnext.api.return_request.get_pending_delivery_return_requests"),
			call("ecs_posnext.api.branch_return_approval.get_pending_branch_return_approvals"),
		])
		orders.value = r || []
		failedDeliveries.value = fd || []
		statusRequests.value = sr || []
		couponRequests.value = cr || []
		returnRequests.value = rr || []
		branchApprovals.value = br || []
		// Loaded with nothing waiting: the next one is new and must sound
		if (prevPendingCount < 0 && !pendingCount.value) prevPendingCount = 0
	} catch (error) {
		console.error("Failed to fetch need action orders:", error)
		if (quiet) return
		window.frappe?.show_alert?.({
			message: __("Failed to load pending actions"),
			indicator: "red",
		})
	} finally {
		loading.value = false
	}
}

async function approveStatusRequest(r) {
	if (statusBusy.value) return
	statusBusy.value = r.name
	try {
		await call("ecs_posnext.api.customer_status.approve_customer_status_request", { name: r.name })
		statusRequests.value = statusRequests.value.filter((x) => x.name !== r.name)
		window.frappe?.show_alert?.({ message: __("Approved"), indicator: "green" })
	} catch (e) {
		window.frappe?.show_alert?.({ message: e.message || __("Failed to approve"), indicator: "red" })
	} finally {
		statusBusy.value = null
	}
}

async function rejectStatusRequest(r) {
	if (statusBusy.value) return
	statusBusy.value = r.name
	try {
		await call("ecs_posnext.api.customer_status.reject_customer_status_request", { name: r.name })
		statusRequests.value = statusRequests.value.filter((x) => x.name !== r.name)
		window.frappe?.show_alert?.({ message: __("Rejected"), indicator: "orange" })
	} catch (e) {
		window.frappe?.show_alert?.({ message: e.message || __("Failed to reject"), indicator: "red" })
	} finally {
		statusBusy.value = null
	}
}

async function approveCouponRequest(r) {
	if (couponBusy.value) return
	couponBusy.value = r.name
	try {
		const res = await call("ecs_posnext.api.customers.approve_coupon_request", { name: r.name })
		couponRequests.value = couponRequests.value.filter((x) => x.name !== r.name)
		window.frappe?.show_alert?.({ message: __("Coupon approved: {0}", [res.coupon_code || ""]), indicator: "green" })
	} catch (e) {
		window.frappe?.show_alert?.({ message: e.message || __("Failed to approve"), indicator: "red" })
	} finally {
		couponBusy.value = null
	}
}

async function rejectCouponRequest(r) {
	if (couponBusy.value) return
	couponBusy.value = r.name
	try {
		await call("ecs_posnext.api.customers.reject_coupon_request", { name: r.name })
		couponRequests.value = couponRequests.value.filter((x) => x.name !== r.name)
		window.frappe?.show_alert?.({ message: __("Rejected"), indicator: "orange" })
	} catch (e) {
		window.frappe?.show_alert?.({ message: e.message || __("Failed to reject"), indicator: "red" })
	} finally {
		couponBusy.value = null
	}
}

// Approve opens the rich ReturnInvoiceDialog (item selection), exactly like the
// All Orders "Delete Order" flow, then offers the wastage step, and only then
// finalises the request (which links the created credit note + marks it Approved).
function approveReturnRequest(r) {
	if (returnBusy.value) return
	// The approver confirms with their password first (same dialog as cancel / return).
	returnFlowMode.value = "request"
	activeReturnRequest.value = r
	activeFailedDelivery.value = null
	orderToDelete.value = null
	passwordPurpose.value = "returnRequest"
	passwordInput.value = ""
	passwordError.value = ""
	showPasswordDialog.value = true
}

async function approvePreparedReturnRequest(r) {
	returnBusy.value = r.name
	try {
		const res = await call("ecs_posnext.api.return_request.approve_delivery_return_request", {
			name: r.name,
			approved_manager: approvedManager.value,
		})
		returnRequests.value = returnRequests.value.filter((x) => x.name !== r.name)
		showSuccess(__("Return {0} created for order {1}", [res?.return_invoice || "", r.custom_number_order || r.sales_invoice]))
	} catch (e) {
		showError(e?.messages?.[0] || e?.message || __("Could not approve the return request"))
	} finally {
		returnBusy.value = null
		activeReturnRequest.value = null
	}
}

function openReturnRequestDialog(r) {
	returnPreselected.value = { name: r.sales_invoice }
	returnDialogProfile.value = r.pos_profile || shiftStore.profileName
	returnDialogShift.value = r.pos_opening_shift || shiftStore.currentShift?.name
	returnDialogCurrency.value = r.currency || shiftStore.profileCurrency
	showReturnInvoiceDialog.value = true
}

// Failed delivery → create a RETURN (credit note) via the same dialog, instead of a
// hard cancel. The card shows why / who failed it before this is opened.
function startFailedReturn(d) {
	if (returnBusy.value) return
	returnFlowMode.value = "failed"
	activeFailedDelivery.value = d
	activeReturnRequest.value = null
	returnPreselected.value = { name: d.order_reference }
	returnDialogProfile.value = d.pos_profile || shiftStore.profileName
	returnDialogShift.value = d.pos_opening_shift || shiftStore.currentShift?.name
	returnDialogCurrency.value = d.currency || shiftStore.profileCurrency
	showReturnInvoiceDialog.value = true
}

function handleReturnRequestReturnCreated(returnInvoice) {
	rrWastageTargetInvoice.value = returnInvoice?.name || null
	showReturnInvoiceDialog.value = false
	if (returnInvoice?.request_approved) {
		// The return, its stock and the approval were saved together
		const r = activeReturnRequest.value
		returnRequests.value = returnRequests.value.filter((x) => x.name !== r?.name)
		showSuccess(__("Return {0} created for order {1}", [returnInvoice.name, r?.custom_number_order || r?.sales_invoice || ""]))
		return
	}
	if (returnFlowMode.value === "failed") {
		// Failed delivery: ask WHO bears the order value (driver vs company), not wastage.
		failedChargeAmount.value = Math.abs(activeFailedDelivery.value?.grand_total || 0)
		failedChargeNotes.value = activeFailedDelivery.value?.delivery_notes || ""
		showFailedCostDialog.value = true
	} else if (returnInvoice?.return_handling_applied) {
		// The approver already chose Wastage / Back to Stock per item in the return dialog
		// and its Stock Entry was posted with the return - writing everything off here
		// again would override that choice.
		finaliseReturnRequestApproval()
	} else if (rrWastageTargetInvoice.value && activeReturnRequest.value?.return_handling === "wastage") {
		// The branch already chose wastage when it raised the request - no question.
		rrWastageYes()
	} else if (rrWastageTargetInvoice.value && activeReturnRequest.value?.return_handling === "stock") {
		// Back to stock chosen by the branch: nothing to record.
		finaliseReturnRequestApproval()
	} else if (rrWastageTargetInvoice.value) {
		// Older request without a stored choice: ask as before.
		rrShowWastageQuestion.value = true
	} else {
		finaliseReturnRequestApproval()
	}
}

// Failed delivery: record who bears the order/delivery value, then close out the return.
async function finaliseFailedReturn(chargeDriver) {
	showFailedCostDialog.value = false
	const d = activeFailedDelivery.value
	if (!d) return
	returnBusy.value = d.name
	try {
		if (chargeDriver && failedChargeAmount.value > 0) {
			await call("ecs_posnext.ecs_posnext.api.dispatcher.record_driver_charge", {
				assignment: d.name,
				amount: failedChargeAmount.value,
				notes: failedChargeNotes.value || __("Driver bears failed delivery value"),
			})
		}
		await call("ecs_posnext.ecs_posnext.api.dispatcher.mark_assignment_returned", { assignment: d.name })
		failedDeliveries.value = failedDeliveries.value.filter((x) => x.name !== d.name)
		window.frappe?.show_alert?.({
			message: chargeDriver
				? __("Returned — driver charged {0}", [formatNumber(failedChargeAmount.value)])
				: __("Returned — company bears the value"),
			indicator: "green",
		})
	} catch (e) {
		window.frappe?.show_alert?.({ message: e.message || __("Failed to finalise return"), indicator: "red" })
	} finally {
		returnBusy.value = null
		activeFailedDelivery.value = null
		rrWastageTargetInvoice.value = null
		failedChargeAmount.value = 0
		failedChargeNotes.value = ""
	}
}

async function loadReturnRequestWastageItems() {
	try {
		const items = await call("ecs_posnext.api.kitchen_order.get_stock_items_for_wastage", {
			sales_invoice: rrWastageTargetInvoice.value,
		})
		rrWastageItems.value = (items || []).map((i) => ({ ...i, selected: true, wastage_qty: Math.abs(i.qty || i.stock_qty || 0) }))
	} catch (e) {
		rrWastageItems.value = []
	}
}

async function rrWastageYes() {
	rrShowWastageQuestion.value = false
	await loadReturnRequestWastageItems()
	const list = rrWastageItems.value
		.filter((i) => i.selected)
		.map((i) => ({ item_code: i.item_code, item_name: i.item_name, qty: Math.abs(i.wastage_qty || i.qty), warehouse: i.warehouse, uom: i.uom }))
	try {
		if (list.length && rrWastageTargetInvoice.value) {
			await call("ecs_posnext.api.kitchen_order.create_wastage_stock_entry_for_invoice", {
				sales_invoice: rrWastageTargetInvoice.value,
				wastage_items: JSON.stringify(list),
			})
		}
	} catch (e) {
		window.frappe?.show_alert?.({ message: e.message || __("Wastage entry failed"), indicator: "orange" })
	}
	await finaliseReturnRequestApproval()
}

async function rrWastageNo() {
	rrShowWastageQuestion.value = false
	await finaliseReturnRequestApproval()
}

async function finaliseReturnRequestApproval() {
	try {
		if (returnFlowMode.value === "failed") {
			// Failed delivery: the return credit note was just created; now close out the
			// assignment as Returned so it leaves the Failed list.
			const d = activeFailedDelivery.value
			if (!d) return
			returnBusy.value = d.name
			await call("ecs_posnext.ecs_posnext.api.dispatcher.mark_assignment_returned", { assignment: d.name })
			failedDeliveries.value = failedDeliveries.value.filter((x) => x.name !== d.name)
			window.frappe?.show_alert?.({ message: __("Returned: {0}", [rrWastageTargetInvoice.value || ""]), indicator: "green" })
		} else {
			const r = activeReturnRequest.value
			if (!r) return
			returnBusy.value = r.name
			// Credit note already exists (created by the dialog) — link it + mark Approved.
			const res = await call("ecs_posnext.api.return_request.approve_delivery_return_request", { name: r.name })
			returnRequests.value = returnRequests.value.filter((x) => x.name !== r.name)
			window.frappe?.show_alert?.({ message: __("Return approved: {0}", [res.return_invoice || ""]), indicator: "green" })
		}
	} catch (e) {
		window.frappe?.show_alert?.({ message: e.message || __("Failed to finalise return"), indicator: "red" })
	} finally {
		returnBusy.value = null
		activeReturnRequest.value = null
		activeFailedDelivery.value = null
		rrWastageTargetInvoice.value = null
		rrWastageItems.value = []
	}
}

// Ask WHY — the reason is shown back on the dispatcher card when it re-enables.
// This used frappe.prompt, which only exists in Frappe's desk bundle; the POS SPA
// never loads it, so the optional call silently did nothing and the button looked
// dead. Use the app's own dialog, like the other reject flows on this page.
function rejectReturnRequest(r) {
	if (returnBusy.value) return
	returnRejectDialog.value = { show: true, request: r, reason: "", loading: false, error: "" }
}

async function confirmRejectReturnRequest() {
	const r = returnRejectDialog.value.request
	if (!r) return
	const reason = (returnRejectDialog.value.reason || "").trim()
	if (!reason) {
		returnRejectDialog.value.error = __("Please enter a reason.")
		return
	}
	returnRejectDialog.value.error = ""
	returnRejectDialog.value.loading = true
	returnBusy.value = r.name
	try {
		await call("ecs_posnext.api.return_request.reject_delivery_return_request", { name: r.name, reason })
		returnRequests.value = returnRequests.value.filter((x) => x.name !== r.name)
		returnRejectDialog.value.show = false
		window.frappe?.show_alert?.({ message: __("Rejected"), indicator: "orange" })
	} catch (e) {
		returnRejectDialog.value.error = e.message || __("Failed to reject")
	} finally {
		returnRejectDialog.value.loading = false
		returnBusy.value = null
	}
}

// Approve flow: manager password → approve (creates the return) → wastage dialog with
// the returned items' composition loaded, so the manager marks what is wastage.
function approveBranchReturn(r) {
	if (branchBusy.value) return
	pendingBranchApproval.value = r
	branchPwd.value = ""
	branchPwdError.value = ""
	showBranchPwd.value = true
}

async function confirmBranchApprovalPwd() {
	const r = pendingBranchApproval.value
	if (!r) return
	branchPwdError.value = ""
	try {
		const v = await call("ecs_posnext.api.kitchen_order.verify_cancel_manager", {
			pos_profile: posProfile.value?.name || posProfile.value || "",
			password: branchPwd.value,
		})
		if (!v || !v.valid) {
			branchPwdError.value = v?.message || __("Password is incorrect. Please try again.")
			return
		}
		branchBusy.value = r.name
		const res = await call("ecs_posnext.api.branch_return_approval.approve_branch_return_approval", { name: r.name })
		branchApprovals.value = branchApprovals.value.filter((x) => x.name !== r.name)
		showBranchPwd.value = false
		window.frappe?.show_alert?.({ message: __("Approved — return {0} created", [res.return_invoice || ""]), indicator: "green" })
		// The handling (stock / wastage / charged) was chosen in the return dialog and its
		// Stock Entry posted with the return — nothing left to ask.
		if (res.return_handling_applied) {
			fetchOrders()
			return
		}
		// Older requests: open the SAME (old) wastage dialog, loaded with the returned items' composition.
		branchWastageInvoice.value = res.return_invoice
		wastageContext.value = "branch"
		const items = await call("ecs_posnext.api.kitchen_order.get_stock_items_for_wastage", { sales_invoice: res.return_invoice })
		wastageItems.value = (items || []).map((i) => ({
			item_code: i.item_code || "",
			item_name: i.item_name || i.item_code || "",
			qty: i.qty || 0,
			original_qty: i.original_qty || i.qty || 0,
			return_qty: i.qty || 0,
			uom: i.uom || "Nos",
			warehouse: i.warehouse || "",
			selected: false,
		}))
		wastageStockEntryType.value = "Consumptions"
		selectedEmployee.value = null
		showWastageItems.value = true
	} catch (e) {
		branchPwdError.value = e.message || __("Failed to approve")
	} finally {
		branchBusy.value = null
	}
}

async function rejectBranchReturn(r) {
	if (branchBusy.value) return
	branchBusy.value = r.name
	try {
		await call("ecs_posnext.api.branch_return_approval.reject_branch_return_approval", { name: r.name })
		branchApprovals.value = branchApprovals.value.filter((x) => x.name !== r.name)
		window.frappe?.show_alert?.({ message: __("Rejected"), indicator: "orange" })
	} catch (e) {
		window.frappe?.show_alert?.({ message: e.message || __("Failed to reject"), indicator: "red" })
	} finally {
		branchBusy.value = null
	}
}

const loadPosProfile = async () => {
	try {
		const result = await call("ecs_posnext.api.shifts.check_opening_shift", {
			user: window.frappe?.session?.user || "",
		})
		if (result && result.pos_profile) posProfile.value = result.pos_profile
	} catch {}
}

// Cancel flow — mirrors AllOrders exactly
const deleteDeliveryOrder = (delivery) => {
	orderToDelete.value = delivery
	passwordInput.value = ""
	passwordError.value = ""
	showPasswordDialog.value = true
}

const confirmDelete = async () => {
	passwordError.value = ""
	try {
		const res = await call("ecs_posnext.api.kitchen_order.verify_cancel_manager", {
			pos_profile: posProfile.value?.name || posProfile.value || "",
			password: passwordInput.value,
		})
		if (res && res.valid && passwordPurpose.value === "returnRequest") {
			approvedManager.value = res.manager || null
			showPasswordDialog.value = false
			passwordPurpose.value = ""
			if (activeReturnRequest.value?.has_payload) {
				// The branch prepared the return itself (items, refund, Wastage / Back to
				// Stock): approving creates exactly that return.
				await approvePreparedReturnRequest(activeReturnRequest.value)
			} else {
				openReturnRequestDialog(activeReturnRequest.value)
			}
		} else if (res && res.valid) {
			approvedManager.value = res.manager || null
			showPasswordDialog.value = false
			showWastageQuestion.value = true
		} else {
			passwordError.value = res?.message || __("Password is incorrect. Please try again.")
		}
	} catch (error) {
		console.error("Manager verification failed:", error)
		passwordError.value = __("Password is incorrect. Please try again.")
	}
}

const cancelDelete = () => {
	if (passwordPurpose.value === "returnRequest") activeReturnRequest.value = null
	passwordPurpose.value = ""
	showPasswordDialog.value = false
	passwordInput.value = ""
	passwordError.value = ""
	orderToDelete.value = null
}

const cancelWastageQuestion = () => {
	showWastageQuestion.value = false
	orderToDelete.value = null
}

const handleNotWastage = () => {
	showWastageQuestion.value = false
	pendingCancellationArgs.value = { isWastage: false, itemsToReturn: [], wastageItemsList: [] }
	chargeDriverAmount.value = 0
	chargeDriverNotes.value = ""
	showChargeDriverDialog.value = true
}

const handleWastage = async () => {
	showWastageQuestion.value = false
	await loadOrderItemsForWastage()
}

const loadOrderItemsForWastage = async () => {
	try {
		const result = await call("ecs_posnext.api.kitchen_order.get_stock_items_for_wastage", {
			sales_invoice: orderToDelete.value?.order_reference,
		})
		const items = result || []
		wastageItems.value = items.map(i => ({
			item_code: i.item_code || "",
			item_name: i.item_name || i.item_code || "",
			qty: i.qty || 0,
			original_qty: i.original_qty || i.qty || 0,
			return_qty: i.qty || 0,
			uom: i.uom || "Nos",
			warehouse: i.warehouse || "",
			selected: false,
		}))
		wastageStockEntryType.value = "Consumptions"
		selectedEmployee.value = null
		showWastageItems.value = true
	} catch {
		showError(__("Failed to load items for wastage"))
	}
}

const cancelWastageItems = () => {
	showWastageItems.value = false
	wastageItems.value = []
	if (wastageContext.value === "branch") {
		// The return was already created on approval; cancelling here just skips wastage.
		wastageContext.value = null
		branchWastageInvoice.value = null
		pendingBranchApproval.value = null
		fetchOrders()
		return
	}
	orderToDelete.value = null
}

const toggleAllWastageItems = (event) => {
	wastageItems.value.forEach(item => { item.selected = event.target.checked })
}

const confirmWastageItems = async () => {
	const selectedItems = wastageItems.value.filter(i => i.selected)
	const selectedCodes = new Set(selectedItems.map(i => i.item_code))
	const wastageItemsList = wastageItems.value
		.filter(item => !selectedCodes.has(item.item_code))
		.map(item => ({ item_code: item.item_code, qty: item.qty, uom: item.uom, warehouse: item.warehouse }))
	selectedItems.forEach(item => {
		const wastageQty = item.original_qty - (item.return_qty || 0)
		if (wastageQty > 0) wastageItemsList.push({ item_code: item.item_code, qty: wastageQty, uom: item.uom, warehouse: item.warehouse })
	})
	showWastageItems.value = false

	// Branch-approval context: the return already exists — just post the wastage stock
	// entry for the selected (unselected = wastage) items against the return invoice.
	if (wastageContext.value === "branch") {
		try {
			if (wastageItemsList.length && branchWastageInvoice.value) {
				await call("ecs_posnext.api.kitchen_order.create_wastage_stock_entry_for_invoice", {
					sales_invoice: branchWastageInvoice.value,
					wastage_items: JSON.stringify(wastageItemsList),
					stock_entry_type: wastageStockEntryType.value,
					employee: selectedEmployee.value,
				})
				window.frappe?.show_alert?.({ message: __("Wastage recorded"), indicator: "green" })
			}
		} catch (e) {
			window.frappe?.show_alert?.({ message: e.message || __("Wastage entry failed"), indicator: "orange" })
		}
		wastageContext.value = null
		branchWastageInvoice.value = null
		pendingBranchApproval.value = null
		wastageItems.value = []
		fetchOrders()
		return
	}

	const itemsToReturn = selectedItems
		.map(item => ({ item_code: item.item_code, qty: item.return_qty || item.qty, uom: item.uom }))
		.filter(item => item.qty > 0)
	pendingCancellationArgs.value = { isWastage: true, itemsToReturn, wastageItemsList }
	chargeDriverAmount.value = 0
	chargeDriverNotes.value = ""
	showChargeDriverDialog.value = true
}

const confirmChargeDriver = async (charge) => {
	showChargeDriverDialog.value = false
	const assignmentName = orderToDelete.value?.name
	const { isWastage, itemsToReturn, wastageItemsList } = pendingCancellationArgs.value
	await proceedWithCancellation(isWastage, itemsToReturn, wastageItemsList)
	if (charge && chargeDriverAmount.value > 0 && assignmentName) {
		try {
			await call("ecs_posnext.ecs_posnext.api.dispatcher.record_driver_charge", {
				assignment: assignmentName,
				amount: chargeDriverAmount.value,
				notes: chargeDriverNotes.value,
			})
		} catch {}
	}
	pendingCancellationArgs.value = null
}

const skipChargeDriver = () => {
	showChargeDriverDialog.value = false
	confirmChargeDriver(false)
}

const proceedWithCancellation = async (isWastage, itemsToReturn = [], wastageItemsList = []) => {
	try {
		await call("ecs_posnext.api.kitchen_order.cancel_sales_invoice_with_wastage", {
			sales_invoice: orderToDelete.value?.order_reference,
			is_wastage: isWastage,
			items_to_return: JSON.stringify(itemsToReturn),
			wastage_items: JSON.stringify(wastageItemsList),
			stock_entry_type: wastageStockEntryType.value,
			employee: selectedEmployee.value,
			cancelled_by_manager: approvedManager.value,
		})
		// Mark the Delivery Assignment as Returned
		await call("ecs_posnext.ecs_posnext.api.dispatcher.mark_assignment_returned", {
			assignment: orderToDelete.value?.name,
		})
		let msg = __("Order cancelled successfully.")
		if (isWastage && wastageItemsList.length > 0) msg += " " + __("Stock entry created for wastage items.")
		window.frappe?.msgprint?.(msg)
		await fetchOrders()
	} catch (error) {
		showError(__("Error cancelling order."))
	} finally {
		wastageItems.value = []
		orderToDelete.value = null
		approvedManager.value = null
		wastageStockEntryType.value = "Consumptions"
		selectedEmployee.value = null
	}
}

const searchEmployees = async () => {
	if (!employeeSearch.value || employeeSearch.value.length < 2) { employees.value = []; return }
	try {
		const result = await call("frappe.desk.search.search_link", {
			txt: employeeSearch.value, doctype: "Employee", ignore_user_permissions: 0,
			reference_doctype: "Sales Invoice", filters: JSON.stringify({ status: "Active" }), page_length: 20,
		})
		employees.value = (result || []).map(r => ({ name: r.value, employee_name: r.description || r.value }))
	} catch { employees.value = [] }
}

const takeAction = async (order) => {
	loading.value = true
	try {
		// Fetch full invoice details from backend to ensure we have all values
		const fullInvoice = await call("ecs_posnext.api.invoices.get_invoice", {
			invoice_name: order.name,
		})

		if (fullInvoice) {
			await cartStore.resumeInvoice(fullInvoice)
			showPaymentDialog.value = true
		} else {
			window.frappe?.show_alert?.({
				message: __("Could not fetch draft details"),
				indicator: "red",
			})
		}
	} catch (error) {
		console.error("Failed to resume invoice:", error)
		window.frappe?.show_alert?.({
			message: __("Failed to resume invoice"),
			indicator: "red",
		})
	} finally {
		loading.value = false
	}
}

const handlePaymentCompleted = async (paymentData) => {
	try {
		const customerValue = cartStore.customer?.name || cartStore.customer
		if (!customerValue && !shiftStore.profileCustomer) {
			showWarning(__("Please select a customer before proceeding"))
			showPaymentDialog.value = false
			return
		}

		cartStore.payments = []
		if (paymentData.payments && Array.isArray(paymentData.payments)) {
			paymentData.payments.forEach((p) => {
				cartStore.payments.push({
					mode_of_payment: p.mode_of_payment,
					amount: p.amount,
					type: p.type,
				})
			})
		}

		// Store sales team data if provided
		if (paymentData.sales_team && Array.isArray(paymentData.sales_team)) {
			cartStore.salesTeam = paymentData.sales_team
		} else {
			cartStore.salesTeam = []
		}

		// Set delivery date for Sales Orders
		if (paymentData.delivery_date) {
			cartStore.setDeliveryDate(paymentData.delivery_date)
		}

		// Set write-off amount if provided
		if (paymentData.write_off_amount && paymentData.write_off_amount > 0) {
			cartStore.setWriteOffAmount(paymentData.write_off_amount)
		}

		// Custom Fields
		cartStore.setCustomReceiptNumber(paymentData.custom_receipt_number || "")
		cartStore.setCustomUniqueTalbatNumber(
			paymentData.custom_unique_talbat_number || "",
		)
		cartStore.setCustomThirdPartyReferanceNumber(
			paymentData.custom_third_party_referance_number || "",
		)
		cartStore.setCustomPaymentType(paymentData.custom_payment_type || "")

		// Get item codes from cart before clearing
		const soldItemCodes = cartStore.invoiceItems.map((item) => item.item_code)

		isSubmittingSuccess.value = true
		const result = await cartStore.submitInvoice(true)

		if (result) {
			const invoiceName = result.name || result.message?.name || __("Unknown")
			const invoiceTotal = result.grand_total || result.total || 0
			// Real figures from the saved invoice (not the grand total)
			const savedInvoice = result.message || result
			const outstandingAmount = Math.max(Number(savedInvoice.outstanding_amount || 0), 0)
			const paidAmount = Math.max(
				Number(savedInvoice.paid_amount || 0) - Number(savedInvoice.change_amount || 0),
				0,
			)

			showPaymentDialog.value = false
			cartStore.clearCart()

			// Refresh stock
			try {
				await stockStore.refresh(soldItemCodes, shiftStore.profileWarehouse)
			} catch (stockErr) {
				console.error("Failed to refresh stock:", stockErr)
			}

			// Print if auto-print or silent print is enabled
			if (shiftStore.autoPrintEnabled || posSettingsStore.silentPrint) {
				try {
					await handlePrintInvoice({ name: invoiceName })
					showSuccess(
						__("Invoice {0} created and sent to printer", [invoiceName]),
					)
				} catch (error) {
					console.error("Auto-print error:", error)
					showWarning(__("Invoice {0} created but print failed", [invoiceName]))
				}
			} else {
				showSuccess(
					outstandingAmount > 0
						? __("Invoice {0} created successfully. Paid: {1} - Remaining: {2}", [
								invoiceName,
								paidAmount.toFixed(2),
								outstandingAmount.toFixed(2),
							])
						: __("Invoice {0} created successfully", [invoiceName]),
				)
			}

			// Refresh the pending actions list
			await fetchOrders()
		}
	} catch (error) {
		console.error("Error submitting invoice:", error)
		showPaymentDialog.value = false
		cartStore.clearCart()

		const errorContext = parseError(error)
		if (errorContext.type === "error") {
			showError(errorContext.message)
		} else if (errorContext.type === "warning") {
			showWarning(errorContext.message)
		} else {
			showWarning(errorContext.message)
		}
	} finally {
		isSubmittingSuccess.value = false
	}
}

const handleAdditionalDiscountUpdate = (discountAmount) => {
	cartStore.additionalDiscount = discountAmount
	cartStore.rebuildIncrementalCache()
}

const handlePrintInvoice = async (invoiceData) => {
	try {
		if (posSettingsStore.silentPrint) {
			await printWithSilentFallback(invoiceData)
			return
		}
		await printInvoiceByName(invoiceData.name)
	} catch (error) {
		console.error("Error printing invoice:", error)
		window.frappe?.msgprint({
			title: "Error",
			message: "Failed to print invoice",
			indicator: "red",
		})
	}
}

watch(showPaymentDialog, (val) => {
	if (!val && !isSubmittingSuccess.value) {
		cartStore.clearCart()
	}
})

// Filters & Helpers
// ── Dynamic filters (Branch / User / Date / Status) ────────────────────────
const _todayStr = () => new Date().toLocaleDateString("en-CA")  // local YYYY-MM-DD
const branchFilter = ref("")
const statusFilter = ref("")
const userFilter = ref("")
const dateFrom = ref(_todayStr())  // default: today
const dateTo = ref("")

function clearFilters() {
	branchFilter.value = ""
	statusFilter.value = ""
	userFilter.value = ""
	dateFrom.value = _todayStr()  // reset to the default (today), not empty
	dateTo.value = ""
	search.value = ""
	orderTypeFilter.value = "all"
}

// Branch/User/Date filter shared across the main list AND the request/approval sections.
function passCommonFilters(row, dateField, userFields) {
	if (branchFilter.value && (row.branch || "") !== branchFilter.value) return false
	const d = (row[dateField] || "").toString().slice(0, 10)
	if (dateFrom.value && d && d < dateFrom.value) return false
	if (dateTo.value && d && d > dateTo.value) return false
	if (userFilter.value) {
		const u = userFilter.value.toLowerCase()
		const hit = (userFields || []).some((f) => (row[f] || "").toString().toLowerCase().includes(u))
		if (!hit) return false
	}
	return true
}

// Branch options gathered from everything currently loaded.
const branchOptions = computed(() => {
	const set = new Set()
	for (const arr of [orders.value, failedDeliveries.value, statusRequests.value, couponRequests.value, returnRequests.value, branchApprovals.value]) {
		for (const r of arr || []) if (r.branch) set.add(r.branch)
	}
	return Array.from(set).sort()
})

const statusOptions = computed(() => {
	const set = new Set()
	for (const o of orders.value || []) {
		const s = o.display_status || o.status
		if (s) set.add(s)
	}
	return Array.from(set).sort()
})

const filteredOrders = computed(() => {
	let data = orders.value.slice()

	if (orderTypeFilter.value !== "all") {
		data = data.filter((o) => o.custom_order_type === orderTypeFilter.value)
	}
	if (statusFilter.value) {
		data = data.filter((o) => (o.display_status || o.status) === statusFilter.value)
	}
	data = data.filter((o) => passCommonFilters(o, "posting_date", ["owner", "customer", "customer_name", "contact_mobile"]))

	if (search.value) {
		const s = search.value.toLowerCase()
		data = data.filter(
			(o) =>
				(o.custom_number_order || o.name).toLowerCase().includes(s) ||
				(o.customer_name || "").toLowerCase().includes(s) ||
				(o.customer || "").toLowerCase().includes(s) ||
				(o.branch || "").toLowerCase().includes(s) ||
				o.items.some((item) =>
					(item.item_name || item.item_code || "").toLowerCase().includes(s),
				),
		)
	}

	return data
})

// Filtered views of each section (Branch / User / Date apply; sections are all "Pending").
const filteredFailedDeliveries = computed(() =>
	failedDeliveries.value.filter((d) => passCommonFilters(d, "marked_failed_at", ["marked_failed_by", "customer", "driver"])))
const filteredStatusRequests = computed(() =>
	statusRequests.value.filter((r) => passCommonFilters(r, "creation", ["requested_by", "customer", "customer_name", "mobile"])))
const filteredCouponRequests = computed(() =>
	couponRequests.value.filter((r) => passCommonFilters(r, "creation", ["requested_by", "customer", "customer_name", "mobile"])))
const filteredReturnRequests = computed(() =>
	returnRequests.value.filter((r) => passCommonFilters(r, "creation", ["requested_by", "customer", "customer_name", "mobile"])))
const filteredBranchApprovals = computed(() =>
	branchApprovals.value.filter((r) => passCommonFilters(r, "creation", ["requested_by", "customer", "customer_name", "mobile"])))

const orderTypes = computed(() => {
	const set = new Set(
		orders.value.map((o) => o.custom_order_type).filter(Boolean),
	)
	return Array.from(set).sort()
})

const getOrderTypeClass = (type) => {
	const t = (type || "").toLowerCase()
	if (t.includes("delivery")) return "bg-teal-100 text-teal-800"
	if (t.includes("talabat")) return "bg-pink-100 text-pink-800"
	return "bg-blue-100 text-blue-800"
}

const formatNumber = (val) => {
	return new Intl.NumberFormat(undefined, {
		style: "currency",
		currency: "EGP",
	}).format(val)
}

const formatDateTime = (val) => {
	if (!val) return ""
	try {
		const d = new Date(String(val).replace(" ", "T"))
		if (isNaN(d.getTime())) return String(val)
		return d.toLocaleString(undefined, { dateStyle: "short", timeStyle: "short" })
	} catch {
		return String(val)
	}
}

const formatTimeAgo = (dateStr, timeStr) => {
	if (!dateStr || !timeStr) return ""
	try {
		const dateObj = new Date(`${dateStr}T${timeStr}`)
		const diffMs = new Date() - dateObj
		const diffMins = Math.floor(diffMs / 60000)

		if (diffMins < 1) return __("Just now")
		if (diffMins < 60) return __("{0}m ago", { 0: String(diffMins) })

		const diffHours = Math.floor(diffMins / 60)
		if (diffHours < 24) return __("{0}h ago", { 0: String(diffHours) })

		return dateStr
	} catch (e) {
		return `${dateStr} ${timeStr}`
	}
}

// ── New-action alert (sound + notification) ────────────────────────────────────
// Total number of items currently awaiting the cashier's action.
const pendingCount = computed(
	() =>
		orders.value.length +
		failedDeliveries.value.length +
		(mayApprove.value.customer ? statusRequests.value.length : 0) +
		(mayApprove.value.return ? returnRequests.value.length : 0),
)

function playNewActionSound() {
	try {
		const ctx = new (window.AudioContext || window.webkitAudioContext)()
		;[{ freq: 880, start: 0, dur: 0.12 }, { freq: 1100, start: 0.13, dur: 0.12 }, { freq: 1320, start: 0.26, dur: 0.2 }].forEach(({ freq, start, dur }) => {
			const osc = ctx.createOscillator(), gain = ctx.createGain()
			osc.connect(gain); gain.connect(ctx.destination)
			osc.type = "sine"; osc.frequency.value = freq
			gain.gain.setValueAtTime(0.4, ctx.currentTime + start)
			gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + start + dur)
			osc.start(ctx.currentTime + start); osc.stop(ctx.currentTime + start + dur + 0.05)
		})
	} catch {}
}

// Watch the pending count; alert (sound + toast) whenever new work arrives so
// orders are not left waiting. First load (prev = -1) is silent.
let prevPendingCount = -1
watch(pendingCount, (count) => {
	if (prevPendingCount >= 0 && count > prevPendingCount) {
		playNewActionSound()
		const added = count - prevPendingCount
		showWarning(
			added > 1
				? __("{0} new orders need your action", [String(added)])
				: __("New order needs your action"),
		)
	}
	prevPendingCount = count
})

// ── Realtime ──────────────────────────────────────────────────────────────────
const { onOrderChanged, playNewOrderSound } = useRealtimeOrders()

// A past-grace return creates a Branch Return Approval (not an order change), so it
// won't fire pos_order_changed. Listen to kds_update and refresh + chime when one lands.
function onNeedsActionUpdate(data) {
	if (data?.action === "order_needs_action" && isForThisDevice(data)) {
		try { playNewOrderSound() } catch { /* noop */ }
		scheduleRealtimeRefresh()
	}
}
function bindNeedsActionListener() {
	if (!window.frappe?.realtime) {
		setTimeout(bindNeedsActionListener, 400)
		return
	}
	window.frappe.realtime.on("kds_update", onNeedsActionUpdate)
}

const COUPON_EVENT = "coupon_request_changed"
const RETURN_REQUEST_EVENT = "delivery_return_request_changed"
let realtimeRefreshTimer = null
let pollTimer = null
let unsubscribeOrders = null
let couponListenerBound = false
let couponRetryTimer = null

function scheduleRealtimeRefresh() {
	clearTimeout(realtimeRefreshTimer)
	realtimeRefreshTimer = setTimeout(() => fetchOrders(), 800)
}

// Compensation coupon requests aren't part of pos_order_changed, so subscribe
// to their own broadcast event. Retry until the socket is ready (bootstrap is
// async, exactly like useRealtimeOrders does for orders).
function bindCouponListener() {
	if (couponListenerBound) return
	if (!window.frappe?.realtime) {
		clearTimeout(couponRetryTimer)
		couponRetryTimer = setTimeout(bindCouponListener, 400)
		return
	}
	clearTimeout(couponRetryTimer)
	couponRetryTimer = null
	window.frappe.realtime.on(COUPON_EVENT, scheduleRealtimeRefresh)
	window.frappe.realtime.on(RETURN_REQUEST_EVENT, scheduleRealtimeRefresh)
	couponListenerBound = true
}

onMounted(async () => {
	await shiftStore.checkShift()
	fetchOrders()
	loadPosProfile()
	if (!cartStore.posProfile && shiftStore.profileName) {
		cartStore.posProfile = shiftStore.profileName
		cartStore.posOpeningShift = shiftStore.currentShift?.name
	}
	unsubscribeOrders = onOrderChanged(scheduleRealtimeRefresh)
	bindCouponListener()
	bindNeedsActionListener()
	// Requests must not wait for someone to press Refresh when the live connection is down
	pollTimer = setInterval(() => { if (!loading.value) fetchOrders({ quiet: true }) }, 15000)
})

onUnmounted(() => {
	unsubscribeOrders?.()
	clearTimeout(realtimeRefreshTimer)
	clearTimeout(couponRetryTimer)
	clearInterval(pollTimer)
	try { window.frappe?.realtime?.off?.(RETURN_REQUEST_EVENT, scheduleRealtimeRefresh) } catch { /* noop */ }
	try { window.frappe?.realtime?.off?.(COUPON_EVENT, scheduleRealtimeRefresh) } catch { /* noop */ }
	try { window.frappe?.realtime?.off?.("kds_update", onNeedsActionUpdate) } catch { /* noop */ }
})
</script>

<style scoped>
.grid {
	display: grid;
}
.transition-all {
	transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
}
</style>
