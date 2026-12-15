<template>
	<Dialog v-model="show" :options="{ title: isSalesOrder ? __('Complete Sales Order') : __('Complete Payment'), size: dynamicDialogSize }">
		<template #body-content>
			<!-- Two Column Layout - auto-sized on mobile, constrained on desktop -->
			<div
				:class="[
					'grid grid-cols-1 lg:grid-cols-5 items-stretch',
					dynamicGap,
					isMobileView ? '' : 'overflow-hidden'
				]"
				:style="isMobileView ? {} : { maxHeight: dialogContentMaxHeight }"
			>
				<!-- Left Column (2/5): Invoice Summary -->
				<div
					:class="[
						'lg:col-span-2 flex flex-col min-h-0',
						isSmallMobile ? 'gap-1' : 'gap-1.5',
						isMobileView ? 'overflow-visible' : 'overflow-hidden'
					]"
					:style="{ maxHeight: isMobileView ? 'none' : dynamicLeftColumnHeight }"
				>
					<!-- Delivery Date for Sales Orders -->
					<div v-if="isSalesOrder" class="bg-orange-50 border border-orange-200 rounded-lg p-2">
						<div class="flex items-center gap-2">
							<svg class="w-4 h-4 text-orange-600 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
								<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"/>
							</svg>
							<label class="text-xs font-medium text-orange-700 flex-shrink-0">{{ __("Delivery Date") }}</label>
							<!-- Always the server's current date (set again by the server on submit). -->
							<div
								class="flex-1 h-8 flex items-center border border-orange-300 rounded-lg px-2 text-sm bg-orange-100 text-gray-800"
								:title="__('Server date')"
							>
								{{ deliveryDate || __("Loading...") }}
							</div>
						</div>
					</div>

					<!-- Outstanding Balance Row (full width, two columns) -->
					<div v-if="customerCreditEnabled && totalAvailableCredit !== 0" :class="[
						'rounded-lg border p-2 flex items-center justify-between',
						totalAvailableCredit < 0
							? 'bg-red-50 border-red-200'
							: 'bg-emerald-50 border-emerald-200'
					]">
						<span :class="[
							'text-xs font-semibold',
							totalAvailableCredit < 0 ? 'text-red-700' : 'text-emerald-700'
						]">
							{{ totalAvailableCredit < 0 ? __('Outstanding Balance') : __('Credit Balance') }}
						</span>
						<!-- Show remaining credit (after used amount is deducted) for positive balance -->
						<span :class="[
							'text-base font-bold',
							totalAvailableCredit < 0 ? 'text-red-600' : 'text-emerald-600'
						]">
							{{ totalAvailableCredit < 0 ? formatCurrency(Math.abs(totalAvailableCredit)) : formatCurrency(remainingAvailableCredit) }}
						</span>
					</div>

					<!-- Invoice Summary -->
					<div class="bg-white rounded-lg border border-gray-200 overflow-hidden flex flex-col flex-1 min-h-0">
						<!-- Header -->
						<div :class="['px-3 border-b border-gray-200 bg-gray-50', isCompactMode ? 'py-1.5' : 'py-2']">
							<div class="flex items-center justify-between">
								<h3 :class="['text-gray-900 font-semibold text-start', dynamicTextSize.header]">{{ __('Invoice Summary') }}</h3>
								<span class="text-gray-500 text-xs text-end">{{ items.length === 1 ? __('1 item') : __('{0} items', [items.length]) }}</span>
							</div>
							<div v-if="customer" class="text-gray-600 text-xs mt-0.5 text-start">
								{{ customer?.customer_name || customer?.name || customer }}
							</div>
						</div>

						<!-- Items List (scrollable, takes available space) -->
						<div v-if="items.length > 0" class="flex-1 overflow-y-auto divide-y divide-gray-100 min-h-0">
							<div
								v-for="(item, index) in items"
								:key="index"
								class="px-3 py-2 hover:bg-gray-50"
							>
								<div class="flex items-start justify-between gap-2">
									<div class="flex-1 min-w-0 text-start">
										<div class="font-medium text-sm text-gray-900 truncate">{{ item.item_name || item.item_code }}</div>
										<div class="text-xs text-gray-500 mt-0.5">
											{{ formatCurrency(item.rate ?? item.price_list_rate) }} × {{ item.qty || item.quantity }}
										</div>
									</div>
									<div class="text-sm font-semibold text-gray-900 text-end">
										{{ formatCurrency(item.amount ?? ((item.qty || item.quantity) * (item.rate ?? item.price_list_rate))) }}
									</div>
								</div>
							</div>
						</div>
						<div v-else class="flex-1 px-3 py-4 text-center text-gray-400 text-sm flex items-center justify-center">
							{{ __('No items') }}
						</div>

						<!-- Amounts Breakdown -->
						<div class="border-t border-gray-200 bg-gray-50 px-3 py-2 space-y-1">
							<!-- Additional Discount Row -->
							<div v-if="settingsStore.allowAdditionalDiscount" class="pb-1.5 mb-1 border-b border-dashed border-orange-200">
								<!-- Label with calculated amount -->
								<div class="flex items-center justify-between gap-2 mb-1.5">
									<div class="flex items-center gap-1.5 min-w-0">
										<svg class="w-3.5 h-3.5 text-orange-600 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
											<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 7h.01M7 3h5c.512 0 1.024.195 1.414.586l7 7a2 2 0 010 2.828l-7 7a2 2 0 01-2.828 0l-7-7A1.994 1.994 0 013 12V7a4 4 0 014-4z"/>
										</svg>
										<span class="text-xs font-medium text-orange-700">{{ __('Additional Discount') }}</span>
									</div>
									<span v-if="localAdditionalDiscount > 0" class="text-xs font-bold text-red-600">
										-{{ formatCurrency(calculatedAdditionalDiscount) }}
									</span>
								</div>
								<!-- Percentage Select: 0% to 100% in steps of 10 -->
								<!-- A grand-total coupon / gift card owns the additional discount;
								     picking a % here would overwrite it (and its balance deduction). -->
								<p v-if="couponOwnsAdditionalDiscount" class="text-[11px] text-orange-700 mb-1">
									{{ __('Coupon {0} applied - remove it to use a checkout discount', [cartStore.appliedCoupon.code || cartStore.appliedCoupon.name]) }}
								</p>
								<select
									v-model.number="localAdditionalDiscount"
									@change="handleAdditionalDiscountChange"
									:disabled="couponOwnsAdditionalDiscount"
									class="w-full h-9 px-3 text-sm font-semibold text-orange-700 bg-white border border-orange-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-orange-400 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
								>
									<option v-for="pct in [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]" :key="pct" :value="pct">{{ pct }}%</option>
								</select>
							</div>
							<!-- Subtotal -->
							<div class="flex items-center justify-between text-sm">
								<span class="text-gray-600 text-start">{{ __('Subtotal') }}</span>
								<span class="font-medium text-gray-900 text-end">{{ formatCurrency(subtotal) }}</span>
							</div>
							<!-- Tax -->
							<div v-if="taxAmount > 0" class="flex items-center justify-between text-sm">
								<span class="text-gray-600 text-start">{{ __('Tax') }}</span>
								<span class="font-medium text-gray-900 text-end">{{ formatCurrency(taxAmount) }}</span>
							</div>
							<!-- Discount (shows the calculated additional discount amount) -->
							<div v-if="discountAmount > 0" class="flex items-center justify-between text-sm">
								<span class="text-gray-600 text-start">{{ __('Discount') }}</span>
								<span class="font-medium text-red-600 text-end">-{{ formatCurrency(discountAmount) }}</span>
							</div>
							<!-- Grand Total -->
							<div class="flex items-center justify-between pt-2 mt-1 border-t border-gray-300">
								<span :class="['font-bold text-gray-900 text-start', isCompactMode ? 'text-sm' : 'text-base']">{{ __('Grand Total') }}</span>
								<span :class="['font-bold text-gray-900 text-end', dynamicTextSize.grandTotal]">{{ formatCurrency(grandTotal) }}</span>
							</div>
							<!-- Deposit already paid (party reservation) -->
							<div v-if="reservationDeposit > 0" class="flex items-center justify-between text-sm mt-1">
								<span class="text-gray-600 text-start">{{ __('Deposit paid') }}</span>
								<span class="font-medium text-green-600 text-end">-{{ formatCurrency(reservationDeposit) }}</span>
							</div>

							<!-- Loyalty redemption (points + cashback) -->
							<div v-if="loyaltyStore.enabled && customer" class="mt-2 pt-2 border-t border-gray-200">
								<div class="flex items-center justify-between mb-1">
									<span class="text-[11px] font-semibold text-purple-700">{{ __('Loyalty') }}</span>
									<span class="text-[10px] text-gray-500">
										{{ __('Points') }}: {{ formatCurrency(loyaltyStore.availablePointsValue) }} ·
										{{ __('Cashback') }}: {{ formatCurrency(loyaltyStore.availableCashback) }}
									</span>
								</div>
								<div v-if="!loyaltyStore.hasBalance" class="text-[10px] text-gray-400">
									{{ __('No loyalty balance for this customer') }}
								</div>
								<div class="flex items-center gap-2">
									<button
										v-if="loyaltyStore.availablePointsValue > 0"
										type="button"
										class="flex-1 text-[11px] font-medium rounded-lg py-1.5 border transition-colors"
										:class="(cartStore.loyaltyPointsToRedeem > 0)
											? 'bg-purple-600 text-white border-purple-600'
											: 'bg-white text-purple-700 border-purple-300 hover:bg-purple-50'"
										@click="toggleRedeemPoints"
									>
										{{ (cartStore.loyaltyPointsToRedeem > 0) ? __('Points applied') : __('Redeem points') }}
									</button>
									<button
										v-if="loyaltyStore.availableCashback > 0"
										type="button"
										class="flex-1 text-[11px] font-medium rounded-lg py-1.5 border transition-colors"
										:class="(cartStore.loyaltyCashbackToUse > 0)
											? 'bg-purple-600 text-white border-purple-600'
											: 'bg-white text-purple-700 border-purple-300 hover:bg-purple-50'"
										@click="toggleRedeemCashback"
									>
										{{ (cartStore.loyaltyCashbackToUse > 0) ? __('Cashback applied') : __('Redeem cashback') }}
									</button>
								</div>
							</div>

							<!-- Loyalty applied amount -->
							<div v-if="loyaltyRedemptionValue > 0" class="flex items-center justify-between text-sm mt-1">
								<span class="text-gray-600 text-start">{{ __('Loyalty redeemed') }}</span>
								<span class="font-medium text-purple-600 text-end">-{{ formatCurrency(loyaltyRedemptionValue) }}</span>
							</div>

							<!-- To Collect (when any reduction applies) -->
							<div
								v-if="reservationDeposit > 0 || loyaltyRedemptionValue > 0"
								class="flex items-center justify-between pt-2 mt-1 border-t border-gray-300"
							>
								<span :class="['font-bold text-orange-700 text-start', isCompactMode ? 'text-sm' : 'text-base']">{{ __('To Collect') }}</span>
								<span :class="['font-bold text-orange-700 text-end', dynamicTextSize.grandTotal]">{{ formatCurrency(payableTotal) }}</span>
							</div>
						</div>

						<!-- Payment Status - Two Equal Halves -->
						<div class="border-t border-gray-200">
							<div class="grid grid-cols-2 divide-x divide-gray-200">
								<!-- Paid (Left Half) -->
								<div :class="['bg-blue-50 text-center', isCompactMode ? 'p-2' : 'p-3']">
									<div class="text-xs font-medium text-gray-500 uppercase tracking-wide mb-1">{{ __('Paid') }}</div>
									<div :class="['font-bold text-blue-600', dynamicTextSize.amount]">{{ formatCurrency(totalPaid) }}</div>
								</div>
								<!-- Remaining / Change (Right Half) -->
								<div v-if="remainingAmount > 0 && !applyWriteOff" :class="['bg-orange-50 text-center', isCompactMode ? 'p-2' : 'p-3']">
									<div class="text-xs font-medium text-orange-600 uppercase tracking-wide mb-1">{{ __('Remaining') }}</div>
									<div :class="['font-bold text-orange-600', dynamicTextSize.amount]">{{ formatCurrency(remainingAmount) }}</div>
								</div>
								<!-- Write-off Applied -->
								<div v-else-if="applyWriteOff && canWriteOff" :class="['bg-purple-50 text-center', isCompactMode ? 'p-2' : 'p-3']">
									<div class="text-xs font-medium text-purple-600 uppercase tracking-wide mb-1">{{ __('Write Off') }}</div>
									<div :class="['font-bold text-purple-600', dynamicTextSize.amount]">{{ formatCurrency(writeOffAmount) }}</div>
								</div>
								<div v-else-if="changeAmount > 0 && allowsOverpayment" :class="['bg-green-50 text-center', isCompactMode ? 'p-2' : 'p-3']">
									<div class="text-xs font-medium text-green-600 uppercase tracking-wide mb-1">{{ __('Change Due') }}</div>
									<div :class="['font-bold text-green-600', dynamicTextSize.amount]">{{ formatCurrency(changeAmount) }}</div>
								</div>
								<!-- Exact Amount Warning (when overpayment not allowed) -->
								<div v-else-if="changeAmount > 0 && !allowsOverpayment" :class="['bg-red-50 text-center', isCompactMode ? 'p-2' : 'p-3']">
									<div class="text-xs font-medium text-red-600 uppercase tracking-wide mb-1">{{ __('Overpayment') }}</div>
									<div :class="['font-bold text-red-600', dynamicTextSize.amount]">{{ formatCurrency(changeAmount) }}</div>
								</div>
								<div v-else :class="['bg-green-50 flex flex-col items-center justify-center', isCompactMode ? 'p-2' : 'p-3']">
									<svg class="w-5 h-5 text-green-600 mb-1" fill="currentColor" viewBox="0 0 20 20">
										<path fill-rule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clip-rule="evenodd"/>
									</svg>
									<span :class="['font-bold text-green-600', dynamicTextSize.body]">{{ __('Fully Paid') }}</span>
								</div>
							</div>
						</div>

						<!-- Write-Off Toggle -->
						<div v-if="canWriteOff" class="border-t border-gray-200 px-4 py-3 bg-white">
							<div class="flex items-center justify-between mb-1.5">
								<span class="text-xs font-medium text-gray-500 uppercase tracking-wider">{{ __('Write Off') }}</span>
								<span class="text-xs text-gray-400">{{ __('Max') }}: {{ formatCurrency(writeOffLimit) }}</span>
							</div>
							<div
								class="relative h-12 rounded-lg overflow-hidden select-none cursor-pointer border"
								:class="applyWriteOff ? 'bg-teal-500 border-teal-500' : 'bg-gray-100 border-gray-200'"
								@click="applyWriteOff = !applyWriteOff"
								style="transition: all 0.25s ease"
							>
								<!-- Center Text -->
								<div class="absolute inset-0 flex items-center justify-center z-10">
									<span
										class="text-base font-semibold tracking-wide"
										:class="applyWriteOff ? 'text-white' : 'text-gray-700'"
									>
										{{ formatCurrency(remainingAmount) }}
									</span>
								</div>

								<!-- Toggle Handle -->
								<div
									class="absolute top-1.5 bottom-1.5 w-11 rounded-md flex items-center justify-center z-20 bg-white border border-gray-200"
									:style="{
										left: applyWriteOff ? 'calc(100% - 3rem)' : '0.375rem',
										transition: 'left 0.25s cubic-bezier(0.4, 0, 0.2, 1)',
										boxShadow: '0 1px 3px rgba(0,0,0,0.1)'
									}"
								>
									<svg v-if="applyWriteOff" class="w-5 h-5 text-teal-500" fill="currentColor" viewBox="0 0 20 20">
										<path fill-rule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clip-rule="evenodd"/>
									</svg>
									<svg v-else class="w-5 h-5 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
										<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"/>
									</svg>
								</div>
							</div>
						</div>
					</div>
				</div>
				<!-- End Left Column -->

				<!-- Right Column (3/5): Sales Person + Payment Methods + Quick Amounts + Numpad -->
				<div
					ref="rightColumnRef"
					:class="[
						'lg:col-span-3 bg-gray-50 rounded-lg border border-gray-200 flex flex-col',
						isSmallMobile ? 'p-1.5' : 'p-2 lg:p-3'
					]"
					:style="isMobileView ? {} : { minHeight: rightColumnMinHeight }"
				>
					<!-- Customer Inline Search -->
					<div :class="[
						'rounded-lg p-2 mb-1.5 lg:mb-2',
						customerRequired && !effectiveCustomer && !customerNameQuery.trim() ? 'bg-red-50 border-2 border-red-300' : 'bg-blue-50 border border-blue-200'
					]">
						<div class="flex items-center gap-1 mb-1">
							<svg class="w-3.5 h-3.5 text-blue-600 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
								<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/>
							</svg>
							<span class="text-xs font-medium text-blue-700">{{ __('Customer') }}<span v-if="customerRequired" class="text-red-500 ms-0.5">*</span></span>
							<a
								v-if="selectedCustomer?.name"
								:href="`/app/customer/${encodeURIComponent(selectedCustomer.name)}`"
								target="_blank"
								class="ms-auto text-blue-500 hover:text-blue-700 p-0.5 rounded hover:bg-blue-100"
								:title="__('Open customer record')"
							>
								<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
									<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"/>
								</svg>
							</a>
						</div>
						<!-- Customer Name field with search dropdown -->
						<div class="relative mb-1">
							<input
								v-model="customerNameQuery"
								type="text"
								:placeholder="__('Customer name...')"
								@input="handleCustomerNameInput"
								@focus="customerNameDropdownOpen = true"
								@blur="handleCustomerNameBlur"
								class="w-full h-10 px-3 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white"
								:class="customerRequired && !effectiveCustomer && !customerNameQuery.trim() ? 'border-red-300' : 'border-blue-300'"
							/>
							<div v-if="customerSearchLoading" class="absolute end-2 top-1/2 -translate-y-1/2">
								<div class="w-3 h-3 border-2 border-blue-400 border-t-transparent rounded-full animate-spin"></div>
							</div>

							<div
								v-if="customerNameDropdownOpen && customerNameResults.length > 0"
								class="absolute z-50 mt-1 w-full max-h-40 overflow-y-auto border border-blue-200 rounded-lg bg-white shadow-lg"
							>
								<div
									v-for="cust in customerNameResults"
									:key="cust.name"
									@mousedown.prevent="selectCustomerFromSearch(cust)"
									class="flex flex-col px-2 py-1.5 hover:bg-blue-50 cursor-pointer border-b border-blue-100 last:border-b-0"
								>
									<span class="text-xs font-medium text-gray-900">{{ cust.customer_name }}</span>
									<span v-if="cust.mobile_no" class="text-[10px] text-gray-500">📱 {{ cust.mobile_no }}</span>
								</div>
							</div>
						</div>
						<!-- Customer Mobile field with search dropdown -->
						<div class="relative">
							<input
								v-model="customerMobileQuery"
								type="text"
								:placeholder="__('Mobile number...')"
								@input="handleCustomerMobileInput"
								@focus="customerMobileDropdownOpen = true"
								@blur="handleCustomerMobileBlur"
								class="w-full h-10 px-3 text-sm border border-blue-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white"
							/>
							<div
								v-if="customerMobileDropdownOpen && customerMobileResults.length > 0"
								class="absolute z-50 mt-1 w-full max-h-40 overflow-y-auto border border-blue-200 rounded-lg bg-white shadow-lg"
							>
								<div
									v-for="cust in customerMobileResults"
									:key="cust.name"
									@mousedown.prevent="selectCustomerFromSearch(cust)"
									class="flex flex-col px-2 py-1.5 hover:bg-blue-50 cursor-pointer border-b border-blue-100 last:border-b-0"
								>
									<span class="text-xs font-medium text-gray-900">{{ cust.customer_name }}</span>
									<span v-if="cust.mobile_no" class="text-[10px] text-gray-500">📱 {{ cust.mobile_no }}</span>
								</div>
							</div>
						</div>
						<div v-if="customerRequired && !effectiveCustomer && !customerNameQuery.trim()" class="mt-1 text-xs text-red-600 flex items-center gap-1">
							<svg class="w-3 h-3 flex-shrink-0" fill="currentColor" viewBox="0 0 20 20">
								<path fill-rule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z" clip-rule="evenodd"/>
							</svg>
							{{ __('Customer name is required') }}
						</div>
					</div>

					<!-- Sales Person Selection (top of right column) -->
					<div v-if="settingsStore.enableSalesPersons" :class="[
							'rounded-lg p-2 mb-1.5 lg:mb-2',
							!isSalesPersonValid ? 'bg-red-50 border-2 border-red-300' : 'bg-purple-50 border border-purple-200'
						]">
						<!-- Single Mode: Show selected person or dropdown -->
						<template v-if="settingsStore.isSingleSalesPerson">
							<!-- Show selected person as a nice display -->
							<div v-if="selectedSalesPersons.length > 0" class="flex items-center justify-between">
								<div class="flex items-center gap-2">
									<svg class="w-4 h-4 text-purple-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
										<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/>
									</svg>
									<span class="text-sm font-medium text-gray-900">{{ selectedSalesPersons[0].sales_person_name || selectedSalesPersons[0].sales_person }}</span>
								</div>
								<button
									@click="clearSalesPersons"
									class="text-purple-500 hover:text-purple-700 p-1 rounded hover:bg-purple-100"
									:title="__('Change sales person')"
								>
									<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
										<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 7h12m0 0l-4-4m4 4l-4 4m0 6H4m0 0l4 4m-4-4l4-4"/>
									</svg>
								</button>
							</div>
							<!-- Show dropdown when no selection -->
							<div v-else ref="salesPersonDropdownRef">
								<label class="text-xs font-medium text-purple-700 flex items-center gap-1 mb-1">
									<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
										<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/>
									</svg>
									{{ __('Sales Person') }}
									<span class="text-red-500">*</span>
								</label>
								<div class="relative">
									<input
										v-model="salesPersonSearch"
										type="text"
										:placeholder="__('Select sales person...')"
										@focus="salesPersonDropdownOpen = true"
										@blur="handleSalesPersonBlur"
										class="w-full px-3 py-2 ps-3 pe-8 text-xs border rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-transparent bg-white"
										:class="!isSalesPersonValid ? 'border-red-300' : 'border-purple-300'"
									/>
									<svg
										class="w-4 h-4 text-purple-500 absolute end-2 top-1/2 -translate-y-1/2 pointer-events-none transition-transform"
										:class="{ 'rotate-180': salesPersonDropdownOpen }"
										fill="none" stroke="currentColor" viewBox="0 0 24 24"
									>
										<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"/>
									</svg>
									<!-- Dropdown -->
									<div
										v-if="salesPersonDropdownOpen && availableSalesPersons.length > 0"
										class="absolute z-50 mt-1 w-full max-h-40 overflow-y-auto border border-purple-200 rounded-lg bg-white shadow-lg"
									>
										<div
											v-for="person in availableSalesPersons"
											:key="person.name"
											@mousedown.prevent="addSalesPerson(person)"
											class="flex items-center justify-between p-2 hover:bg-purple-50 cursor-pointer border-b border-purple-100 last:border-b-0 text-xs"
										>
											<span class="font-medium text-gray-900">{{ person.sales_person_name || person.name }}</span>
											<span v-if="person.commission_rate" class="text-purple-500 text-[10px]">
												{{ person.commission_rate }}% {{ __('comm.') }}
											</span>
										</div>
									</div>
									<!-- No Results -->
									<div
										v-if="salesPersonDropdownOpen && availableSalesPersons.length === 0 && !loadingSalesPersons"
										class="absolute z-50 mt-1 w-full border border-purple-200 rounded-lg bg-white shadow-lg"
									>
										<div class="text-center py-3 text-xs text-gray-500">
											{{ __('No sales persons available') }}
										</div>
									</div>
								</div>
								<!-- Validation message -->
								<div v-if="!isSalesPersonValid" class="mt-1 text-xs text-red-600 flex items-center gap-1">
									<svg class="w-3 h-3" fill="currentColor" viewBox="0 0 20 20">
										<path fill-rule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z" clip-rule="evenodd"/>
									</svg>
									{{ __('Sales person is required') }}
								</div>
							</div>
						</template>

						<!-- Multiple Mode: Show label, dropdown, and chips -->
						<template v-else>
							<!-- Label with required indicator -->
							<div class="flex items-center justify-between mb-1.5">
								<label class="text-xs font-medium text-purple-700 flex items-center gap-1">
									<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
										<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/>
									</svg>
									{{ __('Sales Persons') }}
									<span class="text-red-500">*</span>
								</label>
								<span v-if="selectedSalesPersons.length > 0" class="text-[10px] text-purple-600">
									{{ __('Total: {0}%', [Math.round(totalSalesAllocation)]) }}
								</span>
							</div>

							<!-- Search Input with dropdown -->
							<div class="relative" ref="salesPersonDropdownRef">
								<input
									v-model="salesPersonSearch"
									type="text"
									:placeholder="selectedSalesPersons.length > 0
										? __('Add another...')
										: __('Select sales person...')"
									@focus="salesPersonDropdownOpen = true"
									@blur="handleSalesPersonBlur"
									class="w-full px-3 py-2 ps-3 pe-8 text-xs border rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-transparent bg-white"
									:class="!isSalesPersonValid ? 'border-red-300' : 'border-purple-300'"
								/>
								<svg
									class="w-4 h-4 text-purple-500 absolute end-2 top-1/2 -translate-y-1/2 pointer-events-none transition-transform"
									:class="{ 'rotate-180': salesPersonDropdownOpen }"
									fill="none" stroke="currentColor" viewBox="0 0 24 24"
								>
									<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"/>
								</svg>

								<!-- Dropdown Results -->
								<div
									v-if="salesPersonDropdownOpen && availableSalesPersons.length > 0"
									class="absolute z-50 mt-1 w-full max-h-40 overflow-y-auto border border-purple-200 rounded-lg bg-white shadow-lg"
								>
									<div
										v-for="person in availableSalesPersons"
										:key="person.name"
										@mousedown.prevent="addSalesPerson(person)"
										class="flex items-center justify-between p-2 hover:bg-purple-50 cursor-pointer border-b border-purple-100 last:border-b-0 text-xs"
									>
										<span class="font-medium text-gray-900">{{ person.sales_person_name || person.name }}</span>
										<span v-if="person.commission_rate" class="text-purple-500 text-[10px]">
											{{ person.commission_rate }}% {{ __('comm.') }}
										</span>
									</div>
								</div>

								<!-- No Results -->
								<div
									v-if="salesPersonDropdownOpen && availableSalesPersons.length === 0 && !loadingSalesPersons"
									class="absolute z-50 mt-1 w-full border border-purple-200 rounded-lg bg-white shadow-lg"
								>
									<div class="text-center py-3 text-xs text-gray-500">
										{{ salesPersons.length === 0 ? __('No sales persons available') : __('All sales persons selected') }}
									</div>
								</div>
							</div>

							<!-- Validation messages -->
							<div v-if="!isSalesPersonValid" class="mt-1 text-xs text-red-600 flex items-center gap-1">
								<svg class="w-3 h-3" fill="currentColor" viewBox="0 0 20 20">
									<path fill-rule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z" clip-rule="evenodd"/>
								</svg>
								<span v-if="selectedSalesPersons.length === 0">{{ __('Sales person is required') }}</span>
								<span v-else>{{ __('At least one salesperson must have commission enabled') }}</span>
							</div>

							<!-- Selected Sales Persons (chips with commission checkboxes) -->
							<div v-if="selectedSalesPersons.length > 0" class="mt-2 flex flex-wrap gap-1">
								<div
									v-for="person in selectedSalesPersons"
									:key="person.sales_person"
									class="inline-flex items-center gap-1 px-2 py-1 bg-purple-100 border border-purple-300 rounded text-xs"
									:class="{ 'opacity-50': person.include_in_commission === 0 }"
								>
									<!-- Commission Checkbox -->
									<input
										type="checkbox"
										:checked="person.include_in_commission !== 0"
										@change="toggleCommissionInclusion(person.sales_person)"
										class="w-3.5 h-3.5 rounded border-purple-300 text-purple-600 focus:ring-purple-500 cursor-pointer"
									/>
									<span class="font-medium text-gray-900 truncate max-w-[100px]" :class="{ 'line-through text-gray-500': person.include_in_commission === 0 }">
										{{ person.sales_person_name || person.sales_person }}
									</span>
									<span class="text-purple-600 font-semibold" :class="{ 'text-gray-400': person.include_in_commission === 0 }">
										{{ Math.round(person.allocated_percentage) }}%
									</span>
									<button
										@click="removeSalesPerson(person.sales_person)"
										class="text-purple-500 hover:text-purple-700"
									>
										<svg class="w-3 h-3" fill="currentColor" viewBox="0 0 20 20">
											<path fill-rule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clip-rule="evenodd"/>
										</svg>
									</button>
								</div>
								<!-- Clear all button -->
								<button
									v-if="selectedSalesPersons.length > 1"
									@click="clearSalesPersons"
									class="inline-flex items-center gap-1 px-2 py-1 text-xs text-red-600 hover:text-red-700"
								>
									<svg class="w-3 h-3" fill="currentColor" viewBox="0 0 20 20">
										<path fill-rule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clip-rule="evenodd"/>
									</svg>
									{{ __('Clear all') }}
								</button>
							</div>
						</template>
					</div>

					<!-- Payment Methods -->
					<div :class="isSmallMobile ? 'mb-1' : 'mb-1.5 lg:mb-3'">
						<div :class="['flex items-center justify-between', isSmallMobile ? 'mb-0.5' : 'mb-1 lg:mb-2']">
							<div :class="['text-start font-semibold text-gray-500 uppercase tracking-wide', isSmallMobile ? 'text-[10px]' : 'text-xs']">{{ __('Payment Method') }}</div>
							<!-- Clear All Payments Button -->
							<button
								v-if="paymentEntries.length > 0"
								@click="clearAll"
								:class="['text-red-500 hover:text-red-700 hover:bg-red-50 rounded-lg transition-colors', isSmallMobile ? 'p-1' : 'p-1.5']"
								:title="__('Clear all payments')"
							>
								<svg :class="isSmallMobile ? 'w-4 h-4' : 'w-5 h-5'" fill="none" stroke="currentColor" viewBox="0 0 24 24">
									<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/>
								</svg>
							</button>
						</div>
						<div v-if="loadingPaymentMethods" class="flex items-center gap-2">
							<div :class="['animate-spin rounded-full border-b-2 border-blue-500', isSmallMobile ? 'h-4 w-4' : 'h-5 w-5']"></div>
							<span :class="['text-gray-500', isSmallMobile ? 'text-xs' : 'text-sm']">{{ __('Loading...') }}</span>
						</div>
						<div v-else-if="filteredPaymentMethods.length > 0" :class="['flex flex-wrap', isSmallMobile ? 'gap-1' : 'gap-1.5 lg:gap-2']">
							<button
								v-for="method in filteredPaymentMethods"
								:key="method.mode_of_payment"
								@pointerdown="onPaymentMethodDown(method, $event)"
								@pointerup="onPaymentMethodUp(method)"
								@pointerleave="onPaymentMethodCancel"
								@pointercancel="onPaymentMethodCancel"
								:disabled="isWalletPaymentMethod(method.mode_of_payment) && availableWalletBalance <= 0 && getMethodTotal(method.mode_of_payment) === 0"
								:class="[
									'inline-flex items-center rounded-lg border-2 transition-all font-medium select-none touch-none',
									isSmallMobile ? 'gap-0.5 px-1.5 h-7 text-[10px]' : 'gap-1 lg:gap-2 px-2.5 lg:px-4 h-8 text-xs lg:h-11 lg:text-sm',
									lastSelectedMethod?.mode_of_payment === method.mode_of_payment
										? isWalletPaymentMethod(method.mode_of_payment)
											? 'border-amber-500 bg-amber-50 text-amber-700'
											: 'border-blue-500 bg-blue-50 text-blue-700'
										: isWalletPaymentMethod(method.mode_of_payment)
											? availableWalletBalance > 0
												? 'border-amber-300 bg-amber-50 hover:border-amber-500 hover:bg-amber-100 text-amber-700'
												: 'border-gray-200 bg-gray-100 text-gray-400 cursor-not-allowed opacity-60'
											: 'border-gray-200 bg-white hover:border-blue-400 hover:bg-blue-50 text-gray-700'
								]"
							>
								<span :class="isSmallMobile ? 'text-xs' : 'text-sm lg:text-lg'">{{ isWalletPaymentMethod(method.mode_of_payment) ? '🎁' : getPaymentIcon(method.type) }}</span>
								<span class="truncate max-w-[80px] lg:max-w-none">{{ paymentModeLabel(method.mode_of_payment) }}</span>
								<!-- Wallet Balance Badge -->
								<span v-if="isWalletPaymentMethod(method.mode_of_payment) && walletInfo.wallet_enabled"
									:class="['font-bold rounded', isSmallMobile ? 'text-[8px] px-1 py-0.5' : 'text-[10px] px-1.5 py-0.5', availableWalletBalance > 0 ? 'text-amber-700 bg-amber-100' : 'text-gray-500 bg-gray-200']">
									{{ formatCurrency(availableWalletBalance) }}
								</span>
								<!-- Payment Amount Badge -->
								<span v-if="getMethodTotal(method.mode_of_payment) > 0"
									:class="['font-bold rounded', isSmallMobile ? 'text-[8px] px-0.5 py-0.5' : 'text-xs px-1 py-0.5', isWalletPaymentMethod(method.mode_of_payment) ? 'text-amber-600 bg-amber-200' : 'text-blue-600 bg-blue-100']">
									{{ formatCurrency(getMethodTotal(method.mode_of_payment)) }}
								</span>
							</button>
							<!-- Credit Balance as Payment Method -->
							<button
								v-if="customerCreditEnabled && (remainingAvailableCredit > 0 || getMethodTotal('Customer Credit') > 0)"
								@click="applyCustomerCredit"
								:disabled="remainingAmount === 0 || remainingAvailableCredit === 0"
								:class="[
									'inline-flex items-center rounded-lg border-2 transition-all font-medium',
									isSmallMobile ? 'gap-0.5 px-1.5 h-7 text-[10px]' : 'gap-1 lg:gap-2 px-2.5 lg:px-4 h-8 text-xs lg:h-11 lg:text-sm',
									remainingAmount === 0 || remainingAvailableCredit === 0 ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer',
									getMethodTotal('Customer Credit') > 0
										? 'border-emerald-500 bg-emerald-50 text-emerald-700'
										: 'border-emerald-300 bg-emerald-50 hover:border-emerald-500 hover:bg-emerald-100 text-emerald-700'
								]"
							>
								<span :class="isSmallMobile ? 'text-xs' : 'text-sm lg:text-lg'">💳</span>
								<span class="truncate">{{ __('Credit Balance') }}</span>
								<span v-if="getMethodTotal('Customer Credit') > 0"
									:class="['font-bold text-emerald-600 bg-emerald-100 rounded', isSmallMobile ? 'text-[8px] px-0.5 py-0.5' : 'text-xs px-1 py-0.5']">
									{{ formatCurrency(getMethodTotal('Customer Credit')) }}
								</span>
							</button>
						</div>
						<div v-else :class="['text-gray-500', isSmallMobile ? 'text-xs' : 'text-sm']">{{ __('No payment methods available') }}</div>

						<!-- Exact Amount Mode Info Banner -->
						<div v-if="isExactAmountModeActive && paymentEntries.length > 0 && hasNonCashPayment"
							:class="['mt-2 p-2 rounded-lg border', !isExactAmountValid ? 'bg-red-50 border-red-200' : 'bg-green-50 border-green-200']">
							<div class="flex items-center gap-2">
								<svg v-if="!isExactAmountValid" class="w-4 h-4 flex-shrink-0 text-red-500" fill="currentColor" viewBox="0 0 20 20">
									<path fill-rule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clip-rule="evenodd"/>
								</svg>
								<svg v-else class="w-4 h-4 flex-shrink-0 text-green-500" fill="currentColor" viewBox="0 0 20 20">
									<path fill-rule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clip-rule="evenodd"/>
								</svg>
								<span :class="['text-xs font-medium', !isExactAmountValid ? 'text-red-700' : 'text-green-700']">
									{{ !isExactAmountValid ? __('Total must equal invoice amount') : __('Payment amount is correct') }}
								</span>
							</div>
						</div>
					</div>

					<!-- Desktop: custom amount entry (enables split payments) -->
					<div v-if="lastSelectedMethod && remainingAmount > 0" class="hidden lg:flex items-center gap-2 mt-3">
						<div class="relative flex-1">
							<span class="absolute start-3 top-1/2 -translate-y-1/2 text-sm text-gray-400">{{ currencySymbol }}</span>
							<input
								v-model="mobileCustomAmount"
								type="number"
								inputmode="decimal"
								min="0"
								step="0.01"
								:placeholder="isExactAmountModeActive && !isCashPaymentMethod(lastSelectedMethod) ? __('Exact amount only') : __('Amount for {0}', [__(lastSelectedMethod.mode_of_payment)])"
								:disabled="isExactAmountModeActive && !isCashPaymentMethod(lastSelectedMethod)"
								class="w-full h-11 ps-7 pe-3 text-sm font-semibold border border-gray-200 rounded-lg bg-white focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:bg-gray-50 disabled:text-gray-300 disabled:cursor-not-allowed"
								@keyup.enter="addMobileCustomPayment"
							/>
						</div>
						<button
							type="button"
							@click="addMobileCustomPayment"
							:disabled="(isExactAmountModeActive && !isCashPaymentMethod(lastSelectedMethod)) || !mobileCustomAmount || mobileCustomAmount <= 0"
							class="h-11 px-5 text-sm font-semibold rounded-lg transition-colors bg-blue-500 text-white hover:bg-blue-600 disabled:bg-gray-200 disabled:text-gray-400 disabled:cursor-not-allowed"
						>
							{{ __('Add') }}
						</button>
						<button
							type="button"
							@click="addCustomPayment(lastSelectedMethod, remainingAmount)"
							class="h-11 px-5 text-sm font-semibold rounded-lg transition-colors bg-green-500 text-white hover:bg-green-600"
						>
							{{ __('Pay') }} {{ formatCurrency(remainingAmount) }}
						</button>
					</div>
					<div v-else-if="!lastSelectedMethod && remainingAmount > 0 && !loadingPaymentMethods"
						class="hidden lg:block mt-3 p-2 rounded-lg bg-blue-50 text-center">
						<p class="text-sm text-blue-600">{{ __('Select a payment method to continue') }}</p>
					</div>

					<!-- Cash received: quick amounts; anything above the due amount shows as Change Due -->
					<div v-if="cashTenderOptions.length" class="mt-2 mb-2">
						<div class="text-[11px] font-medium text-gray-500 mb-1">{{ __('Cash Received') }}</div>
						<div class="flex flex-wrap gap-2">
							<button
								v-for="amt in cashTenderOptions"
								:key="amt"
								type="button"
								@click="addCustomPayment(lastSelectedMethod, amt)"
								class="h-10 px-4 text-sm font-semibold rounded-lg border border-green-300 bg-green-50 text-green-700 hover:bg-green-100"
							>
								{{ formatCurrency(amt) }}
							</button>
						</div>
					</div>

					<!-- Mobile Payment Section - Dynamic & Responsive -->
					<div class="lg:hidden flex flex-col" :class="isSmallMobile ? 'gap-1' : 'gap-1.5'">
						<!-- Mobile Custom Input -->
						<div v-if="lastSelectedMethod && remainingAmount > 0" :class="['space-y-1 flex-shrink-0', isSmallMobile ? 'mb-1' : 'mb-1.5']">
							<!-- Custom Amount Row (disabled for non-cash when exact amount mode is active) -->
							<div :class="['flex', isSmallMobile ? 'gap-0.5' : 'gap-1']">
								<div class="relative flex-1">
									<span :class="[
										'absolute start-2 top-1/2 -translate-y-1/2',
										isSmallMobile ? 'text-[10px]' : 'text-xs',
										isExactAmountModeActive && !isCashPaymentMethod(lastSelectedMethod) ? 'text-gray-300' : 'text-gray-400'
									]">{{ currencySymbol }}</span>
									<input
										v-model="mobileCustomAmount"
										type="number"
										inputmode="decimal"
										:placeholder="isExactAmountModeActive && !isCashPaymentMethod(lastSelectedMethod) ? __('Exact amount only') : __('Custom')"
										min="0"
										step="0.01"
										:disabled="isExactAmountModeActive && !isCashPaymentMethod(lastSelectedMethod)"
										:class="[
											'w-full border rounded focus:outline-none font-semibold',
											isSmallMobile ? 'h-7 ps-5 pe-1.5 text-xs' : 'h-8 ps-6 pe-2 text-sm',
											isExactAmountModeActive && !isCashPaymentMethod(lastSelectedMethod)
												? 'bg-gray-50 border-gray-100 text-gray-300 cursor-not-allowed'
												: 'bg-white border-gray-200 focus:ring-1 focus:ring-blue-500'
										]"
									/>
								</div>
								<button
									@click="addMobileCustomPayment"
									:disabled="(isExactAmountModeActive && !isCashPaymentMethod(lastSelectedMethod)) || !mobileCustomAmount || mobileCustomAmount <= 0"
									:class="[
										'font-semibold rounded transition-all flex-shrink-0',
										isSmallMobile ? 'h-7 px-2 text-[10px]' : 'h-8 px-3 text-xs',
										(isExactAmountModeActive && !isCashPaymentMethod(lastSelectedMethod)) || !mobileCustomAmount || mobileCustomAmount <= 0
											? 'bg-gray-100 text-gray-400'
											: 'bg-blue-500 text-white active:bg-blue-600'
									]"
								>
									{{ __('Add') }}
								</button>
							</div>
						</div>

						<!-- Mobile: Select payment method prompt -->
						<div v-else-if="!lastSelectedMethod && remainingAmount > 0"
							:class="['bg-blue-50 rounded text-center', isSmallMobile ? 'p-1.5 mb-1' : 'p-2 mb-1.5']">
							<p :class="isSmallMobile ? 'text-[10px]' : 'text-xs'" class="text-blue-600">{{ __('Select a payment method') }}</p>
						</div>

						<!-- Mobile Action Buttons - Always visible at bottom -->
						<div :class="['flex-shrink-0', isSmallMobile ? 'space-y-1' : 'space-y-1.5']">
							<!-- Two buttons side by side when both needed -->
							<div v-if="lastSelectedMethod && remainingAmount > 0 && allowCreditSale && paymentEntries.length === 0"
								class="grid grid-cols-2" :class="isSmallMobile ? 'gap-1' : 'gap-1.5'">
								<!-- Pay Full Amount Button -->
								<button
									@click="addCustomPayment(lastSelectedMethod, remainingAmount)"
									:class="[
										'font-bold rounded-lg bg-green-500 text-white active:bg-green-600 flex items-center justify-center',
										mobileButtonSize.height, mobileButtonSize.text, mobileButtonSize.gap
									]"
								>
									<svg :class="mobileButtonSize.icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
										<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 9V7a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2m2 4h10a2 2 0 002-2v-6a2 2 0 00-2-2H9a2 2 0 00-2 2v6a2 2 0 002 2zm7-5a2 2 0 11-4 0 2 2 0 014 0z"/>
									</svg>
									<span class="truncate">{{ formatCurrency(remainingAmount) }}</span>
								</button>
								<!-- Pay on Account Button -->
								<button
									@click="addCreditAccountPayment"
									:disabled="isSubmitting"
									:class="[
										'font-semibold rounded-lg flex items-center justify-center',
										isSubmitting
											? 'bg-orange-300 text-white cursor-not-allowed'
											: 'bg-orange-500 text-white active:bg-orange-600',
										mobileButtonSize.height, mobileButtonSize.text, mobileButtonSize.gap
									]"
								>
									<svg v-if="isSubmitting" :class="mobileButtonSize.icon" class="animate-spin" fill="none" viewBox="0 0 24 24">
										<circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
										<path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
									</svg>
									<svg v-else :class="mobileButtonSize.icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
										<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
									</svg>
									<span class="truncate">{{ isSubmitting ? __('Processing...') : __('On Account') }}</span>
								</button>
							</div>

							<!-- Single Pay button (when no credit sale option) -->
							<button
								v-else-if="lastSelectedMethod && remainingAmount > 0"
								@click="addCustomPayment(lastSelectedMethod, remainingAmount)"
								:disabled="isSubmitting"
								:class="[
									'w-full font-bold rounded-lg flex items-center justify-center',
									isSubmitting
										? 'bg-green-300 text-white cursor-not-allowed'
										: 'bg-green-500 text-white active:bg-green-600',
									mobileButtonSize.height, mobileButtonSize.text, mobileButtonSize.gap
								]"
							>
								<svg :class="mobileButtonSize.icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
									<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 9V7a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2m2 4h10a2 2 0 002-2v-6a2 2 0 00-2-2H9a2 2 0 00-2 2v6a2 2 0 002 2zm7-5a2 2 0 11-4 0 2 2 0 014 0z"/>
								</svg>
								<span>{{ __('Pay') }} {{ formatCurrency(remainingAmount) }}</span>
							</button>

							<!-- Complete Payment Buttons -->
							<div
								v-if="(remainingAmount === 0 || (applyWriteOff && canWriteOff)) && (totalPaid > 0 || loyaltyRedemptionValue > 0 || reservationDeposit > 0)"
								class="grid grid-cols-2" :class="isSmallMobile ? 'gap-1' : 'gap-1.5'"
							>
								<button
									@click="completePayment(false)"
									:disabled="isSubmitting || !canComplete || isCreatingCustomer"
									:class="[
										'font-bold rounded-lg flex items-center justify-center',
										isSubmitting
											? 'bg-blue-300 text-white cursor-not-allowed'
											: 'bg-blue-500 text-white active:bg-blue-600',
										mobileButtonSize.height, mobileButtonSize.text, mobileButtonSize.gap
									]"
								>
									<svg v-if="isSubmitting" :class="mobileButtonSize.icon" class="animate-spin" fill="none" viewBox="0 0 24 24">
										<circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
										<path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
									</svg>
									<svg v-else :class="mobileButtonSize.icon" fill="currentColor" viewBox="0 0 20 20">
										<path fill-rule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clip-rule="evenodd"/>
									</svg>
									<span class="truncate">{{ isSubmitting ? __('Processing...') : __('Complete Payment') }}</span>
								</button>
								<button
									@click="completePayment(true)"
									:disabled="isSubmitting || !canComplete || isCreatingCustomer"
									:class="[
										'font-bold rounded-lg flex items-center justify-center',
										isSubmitting
											? 'bg-blue-200 text-white cursor-not-allowed'
											: 'bg-blue-600 text-white active:bg-blue-700',
										mobileButtonSize.height, mobileButtonSize.text, mobileButtonSize.gap
									]"
								>
									<svg :class="mobileButtonSize.icon" fill="none" stroke="currentColor" viewBox="0 0 24 24">
										<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 9V2h12v7M6 18H4a2 2 0 01-2-2v-5a2 2 0 012-2h16a2 2 0 012 2v5a2 2 0 01-2 2h-2m-8 0h8v4H8v-4z"/>
									</svg>
									<span class="truncate">{{ isSubmitting ? __('Processing...') : __('Complete & Print') }}</span>
								</button>
							</div>
						</div>
					</div>
					<!-- End Mobile Payment Section -->

					<!-- Action Buttons (Desktop only) -->
					<div :class="['hidden lg:flex items-center gap-2', isCompactMode ? 'mt-2' : 'mt-4']">
						<!-- Pay on Account Button (if credit sales enabled) -->
						<button
							v-if="allowCreditSale"
							@click="addCreditAccountPayment"
							:disabled="paymentEntries.length > 0 || isSubmitting"
							:class="[
								'flex-1 inline-flex items-center justify-center gap-2 transition-colors focus:outline-none',
								dynamicButtonHeight, 'text-sm font-semibold px-4 rounded-lg',
								paymentEntries.length > 0 || isSubmitting
									? 'bg-orange-300 text-white cursor-not-allowed'
									: 'bg-orange-500 text-white hover:bg-orange-600 active:bg-orange-700 focus-visible:ring-2 focus-visible:ring-orange-400'
							]"
						>
							<svg v-if="isSubmitting" class="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
								<circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
								<path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
							</svg>
							<svg v-else class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
								<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
							</svg>
							<span>{{ isSubmitting ? __('Processing...') : __('Pay on Account') }}</span>
						</button>

						<!-- Complete/Partial Payment Button -->
						<button
							@click="completePayment(false)"
							:disabled="!canComplete || isSubmitting || isCreatingCustomer"
							:class="[
								'flex-1 inline-flex items-center justify-center gap-2 transition-colors focus:outline-none',
								dynamicButtonHeight, 'text-sm font-semibold px-5 rounded-lg',
								!canComplete || isSubmitting
									? 'bg-blue-300 text-white cursor-not-allowed'
									: 'bg-blue-600 text-white hover:bg-blue-700 active:bg-blue-800 focus-visible:ring-2 focus-visible:ring-blue-400'
							]"
						>
							<svg v-if="isSubmitting" class="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
								<circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
								<path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
							</svg>
							<svg v-else class="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
								<path fill-rule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clip-rule="evenodd"/>
							</svg>
							<span>{{ isSubmitting ? __('Processing...') : paymentButtonText }}</span>
						</button>

						<!-- Complete Payment & Print Button -->
						<button
							@click="completePayment(true)"
							:disabled="!canComplete || isSubmitting || isCreatingCustomer"
							:class="[
								'flex-1 inline-flex items-center justify-center gap-2 transition-colors focus:outline-none',
								dynamicButtonHeight, 'text-sm font-semibold px-5 rounded-lg',
								!canComplete || isSubmitting
									? 'bg-blue-200 text-white cursor-not-allowed'
									: 'bg-blue-700 text-white hover:bg-blue-800 active:bg-blue-900 focus-visible:ring-2 focus-visible:ring-blue-400'
							]"
						>
							<svg v-if="isSubmitting" class="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
								<circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
								<path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
							</svg>
							<svg v-else class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
								<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 9V2h12v7M6 18H4a2 2 0 01-2-2v-5a2 2 0 012-2h16a2 2 0 012 2v5a2 2 0 01-2 2h-2m-8 0h8v4H8v-4z"/>
							</svg>
							<span>{{ isSubmitting ? __('Processing...') : __('Complete & Print') }}</span>
						</button>
					</div>
				</div>
				<!-- End Right Column -->
			</div>
			<!-- End Two Column Layout -->
		</template>
	</Dialog>

	<!-- Discount authorization (OTP / password) -->
	<DiscountOtpDialog
		v-model="showDiscountOtp"
		context="discount"
		:pos-profile="posProfile"
		:reference="discountDescription"
		@authorized="onDiscountAuthorized"
	/>

	<!-- Loyalty redemption (OTP to the customer's mobile) -->
	<DiscountOtpDialog
		v-model="showLoyaltyOtp"
		context="loyalty"
		:pos-profile="posProfile"
		:customer="customer?.name || customer"
		@authorized="onLoyaltyOtpAuthorized"
	/>

	<!-- Credit card terminal approval (Geidea Web ECR) -->
	<CardApprovalDialog
		v-model="showCardApproval"
		:pos-profile="posProfile"
		:card-amounts="cardAmounts"
		:approved-charges="cardCharges"
		@charge-approved="(charge) => cardCharges.push(charge)"
		@approved="onCardApproved"
	/>
</template>

<script setup>
import { usePOSSettingsStore } from "@/stores/posSettings"
import { usePOSShiftStore } from "@/stores/posShift"
import { usePOSCartStore } from "@/stores/posCart"
import { useLoyaltyStore } from "@/stores/loyalty"
import { cashAfterRedemption } from "@/utils/payment"
import DiscountOtpDialog from "./DiscountOtpDialog.vue"
import CardApprovalDialog from "./CardApprovalDialog.vue"
import {
	DEFAULT_CURRENCY,
	formatCurrency as formatCurrencyUtil,
	getCurrencySymbol,
	roundCurrency,
} from "@/utils/currency"
import { getPaymentIcon } from "@/utils/payment"
import { offlineWorker } from "@/utils/offline/workerClient"
import { logger } from "@/utils/logger"
import { Dialog, createResource, call } from "frappe-ui"
import { computed, ref, watch, nextTick } from "vue"
import { useToast } from "@/composables/useToast"
import { useLongPress } from "@/composables/useLongPress"
import { usePaymentNumpad } from "@/composables/usePaymentNumpad"
import { useResponsivePayment } from "@/composables/useResponsivePayment"

const log = logger.create("PaymentDialog")
const settingsStore = usePOSSettingsStore()
const shiftStore = usePOSShiftStore()
const cartStore = usePOSCartStore()
const loyaltyStore = useLoyaltyStore()
const { showWarning, showInfo } = useToast()

const props = defineProps({
	modelValue: Boolean,
	grandTotal: {
		type: Number,
		default: 0,
	},
	subtotal: {
		type: Number,
		default: 0,
	},
	discountEligibleSubtotal: {
		type: Number,
		default: 0,
	},
	posProfile: String,
	currency: {
		type: String,
		default: DEFAULT_CURRENCY,
	},
	isOffline: {
		type: Boolean,
		default: false,
	},
	allowPartialPayment: {
		type: Boolean,
		default: false,
	},
	allowCreditSale: {
		type: Boolean,
		default: false,
	},
	allowCustomerCreditPayment: {
		type: Boolean,
		default: false,
	},
	customer: {
		type: [String, Object],
		default: null,
	},
	items: {
		type: Array,
		default: () => [],
	},
	taxAmount: {
		type: Number,
		default: 0,
	},
	discountAmount: {
		type: Number,
		default: 0,
	},
	company: {
		type: String,
		default: "",
	},
	additionalDiscount: {
		type: Number,
		default: 0,
	},
	targetDoctype: {
		type: String,
		default: "Sales Invoice",
	},
	isSubmitting: {
		type: Boolean,
		default: false,
	},
	writeOffLimit: {
		type: Number,
		default: 0,
	},
	allowWriteOff: {
		type: Boolean,
		default: false,
	},
	profileCustomer: {
		type: String,
		default: null,
	},
})

const emit = defineEmits([
	"update:modelValue",
	"payment-completed",
	"update-additional-discount",
])

// When closing a party reservation, the deposit already paid reduces the amount
// the cashier must collect now (full - deposit).
const reservationDeposit = computed(() => cartStore.reservationDeposit || 0)

// ----- Loyalty redemption (loyalty_engine) -----
// The currency value of redeemed points + cashback. loyalty_engine posts this as a
// payment + debits the wallet on submit, so it reduces what the cashier collects now.
const loyaltyRedemptionValue = computed(() =>
	roundCurrency(
		(Number(cartStore.loyaltyPointsToRedeem) || 0) * loyaltyStore.exchangeRate +
			(Number(cartStore.loyaltyCashbackToUse) || 0),
	),
)

// Due before loyalty (grand total minus any reservation deposit).
const baseDue = computed(() =>
	roundCurrency(
		Math.max((props.grandTotal || 0) - reservationDeposit.value, 0),
	),
)

// The amount actually payable now (after deposit + loyalty redemption).
const payableTotal = computed(() =>
	roundCurrency(Math.max(baseDue.value - loyaltyRedemptionValue.value, 0)),
)

function clearLoyaltyRedemption() {
	cartStore.loyaltyPointsToRedeem = 0
	cartStore.loyaltyCashbackToUse = 0
}

// Redeeming needs an OTP sent to the customer's mobile, once per dialog opening,
// when the POS Profile has "Enable OTP for Points & Cashback" checked.
const showLoyaltyOtp = ref(false)
const loyaltyOtpVerified = ref(false)
let pendingLoyaltyApply = null

const loyaltyOtpEnabled = computed(
	() => !!shiftStore.currentProfile?.custom_enable_otp_for_points__cashback,
)

function requireLoyaltyOtp(apply) {
	if (!loyaltyOtpEnabled.value || loyaltyOtpVerified.value) {
		apply()
		return
	}
	pendingLoyaltyApply = apply
	showLoyaltyOtp.value = true
}

function onLoyaltyOtpAuthorized() {
	loyaltyOtpVerified.value = true
	showLoyaltyOtp.value = false
	const apply = pendingLoyaltyApply
	pendingLoyaltyApply = null
	apply?.()
}

function toggleRedeemPoints() {
	if ((cartStore.loyaltyPointsToRedeem || 0) > 0) {
		cartStore.loyaltyPointsToRedeem = 0
		return
	}
	requireLoyaltyOtp(applyRedeemPoints)
}

function applyRedeemPoints() {
	const rate = loyaltyStore.exchangeRate || 1
	const cap = roundCurrency(
		(props.grandTotal || 0) * (loyaltyStore.maxPointsPercent / 100),
	)
	const cashbackValue = Number(cartStore.loyaltyCashbackToUse) || 0
	const room = Math.max(baseDue.value - cashbackValue, 0)
	const value = Math.min(loyaltyStore.availablePointsValue, cap, room)
	cartStore.loyaltyPointsToRedeem = value > 0 ? roundCurrency(value / rate) : 0
}

function toggleRedeemCashback() {
	if ((cartStore.loyaltyCashbackToUse || 0) > 0) {
		cartStore.loyaltyCashbackToUse = 0
		return
	}
	requireLoyaltyOtp(applyRedeemCashback)
}

function applyRedeemCashback() {
	const cap = roundCurrency(
		(props.grandTotal || 0) * (loyaltyStore.maxCashbackPercent / 100),
	)
	const pointsValue =
		(Number(cartStore.loyaltyPointsToRedeem) || 0) * loyaltyStore.exchangeRate
	const room = Math.max(baseDue.value - pointsValue, 0)
	const value = Math.min(loyaltyStore.availableCashback, cap, room)
	cartStore.loyaltyCashbackToUse = value > 0 ? roundCurrency(value) : 0
}

// Load the customer's wallet whenever the dialog opens OR the customer changes.
// Immediate so it also runs if the dialog is already open on mount.
watch(
	[() => props.modelValue, () => props.customer],
	([open]) => {
		if (open) {
			clearLoyaltyRedemption()
			loyaltyOtpVerified.value = false
			pendingLoyaltyApply = null
			const cust = props.customer?.name || props.customer || null
			loyaltyStore.loadLoyalty(cust)
		}
	},
	{ immediate: true },
)

const show = computed({
	get: () => props.modelValue,
	set: (val) => emit("update:modelValue", val),
})

const paymentMethods = ref([])
const loadingPaymentMethods = ref(false)
const lastSelectedMethod = ref(null)
const customAmount = ref("")
const paymentEntries = ref([])
const customerCredit = ref([])
const customerBalance = ref({
	total_outstanding: 0,
	total_credit: 0,
	net_balance: 0,
})
const loadingCredit = ref(false)

// Customer inline search state
const customerNameQuery = ref("")
const customerMobileQuery = ref("")
const customerNameResults = ref([])
const customerMobileResults = ref([])
const customerSearchLoading = ref(false)
const selectedCustomer = ref(null)
const customerNameDropdownOpen = ref(false)
const customerMobileDropdownOpen = ref(false)
const isCreatingCustomer = ref(false)

// Wallet state
const walletInfo = ref({
	wallet_enabled: false,
	wallet_exists: false,
	wallet_balance: 0,
	wallet_name: null,
})
const loadingWallet = ref(false)
const walletPaymentMethods = ref(new Set()) // Set of mode_of_payment names that are wallet payments

// Delivery date for Sales Orders
const deliveryDate = ref("")
// Local calendar date as a fallback (toISOString() would give the UTC date,
// i.e. yesterday between midnight and 3 AM in Saudi Arabia).
const today = (() => {
	const d = new Date()
	return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`
})()

async function loadServerDeliveryDate() {
	try {
		const res = await call("ecs_posnext.api.utilities.get_server_now")
		const date = (res?.message || res)?.date
		if (date && isSalesOrder.value) deliveryDate.value = date
	} catch (e) {
		// Offline / error: keep the local date; the server sets its own date on submit anyway.
		log.warn?.("Could not load server date", e)
	}
}
const isSalesOrder = computed(() => props.targetDoctype === "Sales Order")

// Customer is required when cart has no customer AND POS profile has no default customer
const customerRequired = computed(() => {
	const hasCartCustomer = !!(
		props.customer?.name ||
		(typeof props.customer === "string" && props.customer)
	)
	const hasProfileCustomer = !!props.profileCustomer
	return !hasCartCustomer && !hasProfileCustomer
})

// Resolved customer: from search selection (initialized on open), null if typing without selecting
const effectiveCustomer = computed(() => {
	if (selectedCustomer.value?.name) return selectedCustomer.value
	return null
})

// Column refs for height matching
const rightColumnRef = ref(null)
const rightColumnMinHeight = ref("auto")

// Use responsive payment composable for viewport tracking and dynamic sizing
const {
	dynamicDialogSize,
	isMobileView,
	dialogContentMaxHeight,
	dynamicLeftColumnHeight,
	isCompactMode,
	isSmallMobile,
	dynamicGap,
	dynamicTextSize,
	dynamicButtonHeight,
	mobileButtonSize,
	dynamicNumpadSize,
} = useResponsivePayment()

// Calculate and sync column heights when dialog opens
function syncColumnHeights() {
	nextTick(() => {
		if (rightColumnRef.value) {
			const rightHeight = rightColumnRef.value.offsetHeight
			// Preserve initial height to prevent shrinking when Quick Amounts is hidden
			rightColumnMinHeight.value = `${rightHeight}px`
		}
	})
}

// Watch for dialog open to sync heights
watch(
	() => props.modelValue,
	(isOpen) => {
		if (isOpen) {
			// Reset min height when dialog opens so we can measure fresh
			rightColumnMinHeight.value = "auto"
			// Small delay to ensure DOM is rendered
			setTimeout(syncColumnHeights, 100)
		}
	},
)

// Handle Enter key from numpad keyboard input
function handleNumpadEnter(value) {
	// Fully paid: Enter completes the sale; never re-add the stale numpad value
	// (that used to post the same card payment twice, e.g. SINV-26-331165)
	if (value > 0 && lastSelectedMethod.value && remainingAmount.value > 0) {
		numpadAddPayment()
	} else if (
		remainingAmount.value === 0 &&
		totalPaid.value > 0 &&
		canComplete.value
	) {
		// If fully paid and can complete, trigger complete payment
		completePayment()
	}
}

// Use numpad composable for keypad input handling with keyboard support
const {
	numpadDisplay,
	numpadValue,
	numpadInput,
	numpadBackspace,
	numpadClear,
	setNumpadValue,
} = usePaymentNumpad({
	isEnabled: computed(() => props.modelValue), // Only enabled when dialog is open
	onEnter: handleNumpadEnter,
})

// Mobile custom amount state
const mobileCustomAmount = ref("")

function addMobileCustomPayment() {
	const amount = Number.parseFloat(mobileCustomAmount.value)
	if (amount > 0 && lastSelectedMethod.value) {
		addCustomPayment(lastSelectedMethod.value, amount)
		mobileCustomAmount.value = ""
	}
}

function numpadAddPayment() {
	if (numpadValue.value > 0 && lastSelectedMethod.value) {
		addCustomPayment(lastSelectedMethod.value, numpadValue.value)
		numpadClear()
	}
}

// Additional discount state
const localAdditionalDiscount = ref(0)
const additionalDiscountType = "percentage"

const paymentMethodsResource = createResource({
	url: "ecs_posnext.api.pos_profile.get_payment_methods",
	makeParams() {
		return {
			pos_profile: props.posProfile,
		}
	},
	auto: false,
	onSuccess(data) {
		paymentMethods.value = data?.message || data || []
		// Identify wallet payment methods
		identifyWalletPaymentMethods()
	},
})

const customerCreditResource = createResource({
	url: "ecs_posnext.api.credit_sales.get_available_credit",
	makeParams() {
		const customerName = props.customer?.name || props.customer
		log.debug("[PaymentDialog] Fetching credit for customer:", customerName)
		return {
			customer: customerName,
			company: props.company,
			pos_profile: props.posProfile,
		}
	},
	auto: false,
	onSuccess(data) {
		log.debug("[PaymentDialog] Customer credit loaded:", data)
		customerCredit.value = data || []
		// Note: loadingCredit is managed by customerBalanceResource since it provides the net_balance for UI
		log.debug(
			"[PaymentDialog] Total available credit:",
			totalAvailableCredit.value,
		)
	},
	onError(error) {
		log.error("[PaymentDialog] Error loading customer credit:", error)
		customerCredit.value = []
		// Note: loadingCredit is managed by customerBalanceResource since it provides the net_balance for UI
	},
})

const customerBalanceResource = createResource({
	url: "ecs_posnext.api.credit_sales.get_customer_balance",
	makeParams() {
		const customerName = props.customer?.name || props.customer
		log.debug("[PaymentDialog] Fetching balance for customer:", customerName)
		return {
			customer: customerName,
			company: props.company,
		}
	},
	auto: false,
	onSuccess(data) {
		log.debug("[PaymentDialog] Customer balance loaded:", data)
		customerBalance.value = data || {
			total_outstanding: 0,
			total_credit: 0,
			net_balance: 0,
		}
		log.debug("[PaymentDialog] Net balance:", customerBalance.value.net_balance)
		loadingCredit.value = false
	},
	onError(error) {
		log.error("[PaymentDialog] Error loading customer balance:", error)
		customerBalance.value = {
			total_outstanding: 0,
			total_credit: 0,
			net_balance: 0,
		}
		loadingCredit.value = false
	},
})

// Wallet resource
const walletInfoResource = createResource({
	url: "ecs_posnext.api.wallet.get_wallet_info",
	makeParams() {
		const customerName = props.customer?.name || props.customer
		log.debug(
			"[PaymentDialog] Fetching wallet info for customer:",
			customerName,
		)
		return {
			customer: customerName,
			company: props.company,
			pos_profile: props.posProfile,
		}
	},
	auto: false,
	onSuccess(data) {
		log.debug("[PaymentDialog] Wallet info loaded:", data)
		walletInfo.value = data || {
			wallet_enabled: false,
			wallet_exists: false,
			wallet_balance: 0,
			wallet_name: null,
		}
		loadingWallet.value = false
	},
	onError(error) {
		log.error("[PaymentDialog] Error loading wallet info:", error)
		walletInfo.value = {
			wallet_enabled: false,
			wallet_exists: false,
			wallet_balance: 0,
			wallet_name: null,
		}
		loadingWallet.value = false
	},
})

// Identify which payment methods are wallet payments (batch query)
async function identifyWalletPaymentMethods() {
	walletPaymentMethods.value = new Set()

	if (paymentMethods.value.length === 0) return

	try {
		// Single batch API call instead of N individual calls
		const methodNames = paymentMethods.value.map((m) => m.mode_of_payment)
		const result = await call(
			"ecs_posnext.api.pos_profile.get_wallet_payment_flags",
			{
				methods: methodNames,
			},
		)

		if (result) {
			for (const [methodName, isWallet] of Object.entries(result)) {
				if (isWallet) {
					walletPaymentMethods.value.add(methodName)
					log.debug(
						"[PaymentDialog] Wallet payment method identified:",
						methodName,
					)
				}
			}
		}
	} catch (error) {
		log.error("[PaymentDialog] Error checking wallet payment methods:", error)
	}
}

// Check if a payment method is a wallet payment
function isWalletPaymentMethod(methodName) {
	return walletPaymentMethods.value.has(methodName)
}

// Check if a payment method is a cash payment (allows overpayment/change)
function isCashPaymentMethod(method) {
	if (!method) return false
	// Check by account_type first (most reliable - from linked Account)
	const accountType = (method.account_type || "").toLowerCase()
	if (accountType === "cash") return true
	// Fallback to Mode of Payment type
	const type = (method.type || "").toLowerCase()
	if (type === "cash") return true
	// Check by mode_of_payment name as fallback
	const name = (method.mode_of_payment || "").toLowerCase()
	return name.includes("cash") || name.includes("نقد") || name.includes("نقدي")
}

// Get available wallet balance for payment (considering already added wallet payments)
const availableWalletBalance = computed(() => {
	const totalWalletPayments = paymentEntries.value
		.filter((p) => isWalletPaymentMethod(p.mode_of_payment))
		.reduce((sum, p) => sum + (p.amount || 0), 0)
	return Math.max(0, walletInfo.value.wallet_balance - totalWalletPayments)
})

// Filter payment methods - hide wallet methods when loyalty is not enabled
const filteredPaymentMethods = computed(() => {
	return paymentMethods.value.filter((method) => {
		// If it's a wallet payment method, only show when loyalty/wallet is enabled
		if (isWalletPaymentMethod(method.mode_of_payment)) {
			return walletInfo.value.wallet_enabled
		}
		return true
	})
})

// Sales Persons state
const salesPersons = ref([])
const selectedSalesPersons = ref([])
const salesPersonSearch = ref("")
const loadingSalesPersons = ref(false)
const salesPersonDropdownOpen = ref(false)
const salesPersonDropdownRef = ref(null)

const salesPersonsResource = createResource({
	url: "ecs_posnext.api.pos_profile.get_sales_persons",
	makeParams() {
		return {
			pos_profile: props.posProfile,
		}
	},
	auto: false,
	onSuccess(data) {
		log.debug("[PaymentDialog] Sales persons loaded:", data)
		salesPersons.value = data?.message || data || []
		loadingSalesPersons.value = false
	},
	onError(error) {
		log.error("[PaymentDialog] Error loading sales persons:", error)
		salesPersons.value = []
		loadingSalesPersons.value = false
	},
})

// Computed: Available sales persons (exclude already selected, filter by search)
const availableSalesPersons = computed(() => {
	const selectedIds = selectedSalesPersons.value.map((p) => p.sales_person)
	const searchLower = (salesPersonSearch.value || "").toLowerCase()

	return salesPersons.value
		.filter((person) => {
			// Exclude already selected
			if (selectedIds.includes(person.name)) {
				return false
			}
			// Filter by search term if provided
			if (searchLower) {
				const name = (
					person.sales_person_name ||
					person.name ||
					""
				).toLowerCase()
				return name.includes(searchLower)
			}
			return true
		})
		.slice(0, 10) // Limit to 10 results for performance
})

// Computed: Total allocation percentage
const totalSalesAllocation = computed(() => {
	return selectedSalesPersons.value.reduce(
		(sum, p) => sum + (p.allocated_percentage || 0),
		0,
	)
})

// Computed: Validation - sales person is required when enabled
const isSalesPersonValid = computed(() => {
	// If sales persons feature is disabled, always valid
	if (!settingsStore.enableSalesPersons) {
		return true
	}
	// At least one sales person must be selected
	if (selectedSalesPersons.value.length === 0) {
		return false
	}
	// At least one sales person must have include_in_commission === 1 (or not set to 0)
	const hasActivePerson = selectedSalesPersons.value.some(
		(p) => p.include_in_commission !== 0,
	)
	return hasActivePerson
})

// Helper functions for sales persons
function addSalesPerson(person) {
	// For Single mode, replace the existing selection with 100%
	if (settingsStore.isSingleSalesPerson) {
		selectedSalesPersons.value = [
			{
				sales_person: person.name,
				sales_person_name: person.sales_person_name || person.name,
				allocated_percentage: 100,
				commission_rate: person.commission_rate,
				include_in_commission: 1,
			},
		]
		// Close dropdown after single selection
		salesPersonSearch.value = ""
		salesPersonDropdownOpen.value = false
	} else {
		// For Multiple mode, add to the list and redistribute evenly
		selectedSalesPersons.value.push({
			sales_person: person.name,
			sales_person_name: person.sales_person_name || person.name,
			allocated_percentage: 0, // Will be recalculated
			commission_rate: person.commission_rate,
			include_in_commission: 1,
		})
		// Redistribute commission evenly among all selected
		redistributeCommission()
		// Keep dropdown open for multiple selection, just clear search
		salesPersonSearch.value = ""
		// Keep dropdown open so user can continue selecting
	}
}

function removeSalesPerson(personName) {
	const index = selectedSalesPersons.value.findIndex(
		(p) => p.sales_person === personName,
	)
	if (index > -1) {
		selectedSalesPersons.value.splice(index, 1)
		// Redistribute commission among remaining
		if (selectedSalesPersons.value.length > 0) {
			redistributeCommission()
		}
	}
}

function clearSalesPersons() {
	selectedSalesPersons.value = []
	salesPersonSearch.value = ""
}

// Redistribute commission evenly among all selected sales persons
function redistributeCommission() {
	const activePersons = selectedSalesPersons.value.filter(
		(p) => p.include_in_commission !== 0,
	)
	const count = activePersons.length
	if (count === 0) return

	const evenShare = 100 / count
	selectedSalesPersons.value.forEach((person) => {
		if (person.include_in_commission !== 0) {
			person.allocated_percentage = evenShare
		} else {
			person.allocated_percentage = 0
		}
	})
}

function toggleCommissionInclusion(personName) {
	const person = selectedSalesPersons.value.find(
		(p) => p.sales_person === personName,
	)
	if (!person) return

	// Toggle inclusion: 1 -> 0, or 0 -> 1
	person.include_in_commission = person.include_in_commission === 0 ? 1 : 0

	// Recalculate percentages after toggling
	redistributeCommission()
}

// Handle blur event for dropdown
function handleSalesPersonBlur() {
	// Delay closing to allow click events on dropdown items
	setTimeout(() => {
		salesPersonDropdownOpen.value = false
	}, 150)
}

// ===========================================
// Customer Inline Search
// ===========================================
let _nameSearchTimer = null
let _mobileSearchTimer = null

async function _searchCustomersByName(query) {
	if (!query || query.length < 2) {
		customerNameResults.value = []
		return
	}
	customerSearchLoading.value = true
	try {
		const results = await call("frappe.client.get_list", {
			doctype: "Customer",
			fields: ["name", "customer_name", "mobile_no"],
			filters: [["customer_name", "like", `%${query}%`]],
			limit_page_length: 10,
			order_by: "customer_name asc",
		})
		customerNameResults.value = results || []
	} catch (err) {
		log.error("[PaymentDialog] Customer name search error:", err)
		customerNameResults.value = []
	} finally {
		customerSearchLoading.value = false
	}
}

async function _searchCustomersByMobile(query) {
	if (!query || query.length < 3) {
		customerMobileResults.value = []
		return
	}
	try {
		const results = await call("frappe.client.get_list", {
			doctype: "Customer",
			fields: ["name", "customer_name", "mobile_no"],
			filters: [["mobile_no", "like", `%${query}%`]],
			limit_page_length: 10,
			order_by: "customer_name asc",
		})
		customerMobileResults.value = results || []
	} catch (err) {
		log.error("[PaymentDialog] Customer mobile search error:", err)
		customerMobileResults.value = []
	}
}

function handleCustomerNameInput() {
	selectedCustomer.value = null
	clearTimeout(_nameSearchTimer)
	_nameSearchTimer = setTimeout(
		() => _searchCustomersByName(customerNameQuery.value),
		300,
	)
}

function handleCustomerMobileInput() {
	selectedCustomer.value = null
	clearTimeout(_mobileSearchTimer)
	_mobileSearchTimer = setTimeout(
		() => _searchCustomersByMobile(customerMobileQuery.value),
		300,
	)
}

function selectCustomerFromSearch(cust) {
	selectedCustomer.value = cust
	customerNameQuery.value = cust.customer_name
	customerMobileQuery.value = cust.mobile_no || ""
	customerNameResults.value = []
	customerMobileResults.value = []
	customerNameDropdownOpen.value = false
	customerMobileDropdownOpen.value = false
}

function handleCustomerNameBlur() {
	setTimeout(() => {
		customerNameDropdownOpen.value = false
	}, 150)
}

function handleCustomerMobileBlur() {
	setTimeout(() => {
		customerMobileDropdownOpen.value = false
	}, 150)
}

// Load payment methods - from cache if offline, from server if online
async function loadPaymentMethods() {
	// Guard: Don't load if posProfile is not set or already loading
	if (!props.posProfile) {
		log.warn(
			"PaymentDialog: Cannot load payment methods - posProfile is not set",
		)
		return
	}

	// Skip if already loading or already loaded for this profile
	if (loadingPaymentMethods.value) {
		return
	}

	loadingPaymentMethods.value = true

	try {
		if (props.isOffline) {
			// Load from cache when offline using worker
			const cached = await offlineWorker.getCachedPaymentMethods(
				props.posProfile,
			)
			if (cached && cached.length > 0) {
				paymentMethods.value = cached
			}
		} else {
			// Load from server when online
			await paymentMethodsResource.fetch()
		}
	} catch (error) {
		log.error("Error loading payment methods:", error)
	} finally {
		loadingPaymentMethods.value = false
	}
}

// Currency symbol for display
const currencySymbol = computed(() => getCurrencySymbol(props.currency))

const totalPaid = computed(() => {
	const sum = paymentEntries.value.reduce(
		(sum, entry) => sum + (entry.amount || 0),
		0,
	)
	return roundCurrency(sum)
})

// Customer credit payment is enabled if either:
// - allowCreditSale is enabled (allows going into debt AND using credit)
// - allowCustomerCreditPayment is enabled (only allows using positive credit)
const customerCreditEnabled = computed(() => {
	return props.allowCreditSale || props.allowCustomerCreditPayment
})

const totalAvailableCredit = computed(() => {
	// Use net_balance: negative means customer has credit, positive means they owe
	// Return negative of net_balance so positive = credit available, negative = outstanding
	return roundCurrency(-customerBalance.value.net_balance)
})

// Remaining credit after deducting what's already been applied as payment
const remainingAvailableCredit = computed(() => {
	const usedCredit = getMethodTotal("Customer Credit")
	const remaining = totalAvailableCredit.value - usedCredit
	return remaining > 0 ? roundCurrency(remaining) : 0
})

// Calculate the actual discount amount based on type (percentage or fixed amount)
// Use discount-eligible subtotal (excludes items with custom_not_included=1) as base
const discountBase = computed(
	() => props.discountEligibleSubtotal ?? props.subtotal,
)

const calculatedAdditionalDiscount = computed(() => {
	return roundCurrency(
		(discountBase.value * localAdditionalDiscount.value) / 100,
	)
})

const remainingAmount = computed(() => {
	const remaining = payableTotal.value - totalPaid.value
	return remaining > 0 ? roundCurrency(remaining) : 0
})

const changeAmount = computed(() => {
	const change = totalPaid.value - payableTotal.value
	return change > 0 ? roundCurrency(change) : 0
})

// Quick "cash received" amounts for the selected cash method: the due amount rounded up,
// then the next round notes above it. Paying more than due shows as Change Due.
const cashTenderOptions = computed(() => {
	const due = remainingAmount.value
	if (!due || !isCashPaymentMethod(lastSelectedMethod.value)) return []
	// Mixed cash + non-cash in exact amount mode can't overpay, so no change to offer
	if (isExactAmountModeActive.value && hasNonCashPayment.value) return []
	const options = [10, 50, 100, 200, 500].map((note) => Math.ceil(due / note) * note)
	options.unshift(Math.ceil(due))
	return [...new Set(options)].sort((a, b) => a - b).slice(0, 5)
})

// Cut the given kind of payment by `excess`, last entry first.
function trimPayments(matches, excess) {
	for (let i = paymentEntries.value.length - 1; i >= 0 && excess > 0; i--) {
		const entry = paymentEntries.value[i]
		if (!matches(entry)) continue
		const cut = Math.min(entry.amount || 0, excess)
		entry.amount = roundCurrency((entry.amount || 0) - cut)
		excess = roundCurrency(excess - cut)
		if (entry.amount <= 0) paymentEntries.value.splice(i, 1)
	}
}

// Non-cash payments give no change. When the payable total drops after they were
// entered (checkout discount, coupon, loyalty redemption), trim them back to the
// new total, last entry first — otherwise the card is charged the pre-discount
// amount (e.g. SINV-26-328920: paid 129 on a 116.10 invoice).
// Cash is trimmed only for a loyalty redemption: the redeemed value must not come
// back to the customer as change (e.g. SINV-26-44733: cash 12 + loyalty 12 on 12).
watch(
	[payableTotal, loyaltyRedemptionValue],
	([payable, redeemed], [oldPayable, oldRedeemed]) => {
		const isCash = (entry) =>
			isCashPaymentMethod(
				paymentMethods.value.find((m) => m.mode_of_payment === entry.mode_of_payment),
			)
		const isNonCash = (entry) => !isCash(entry)
		const total = (matches) =>
			roundCurrency(
				paymentEntries.value
					.filter(matches)
					.reduce((sum, entry) => sum + (entry.amount || 0), 0),
			)

		const oldNonCash = total(isNonCash)
		const excess = roundCurrency(oldNonCash - payable)
		if (excess > 0) {
			trimPayments(isNonCash, excess)
			showInfo(__("Total changed: non-cash payments adjusted to {0}", [formatCurrency(payable)]))
		}

		if (redeemed <= oldRedeemed) return
		const cash = total(isCash)
		const keep = roundCurrency(
			cashAfterRedemption(
				cash,
				roundCurrency(oldPayable - oldNonCash),
				roundCurrency(payable - total(isNonCash)),
			),
		)
		if (keep < cash) {
			trimPayments(isCash, roundCurrency(cash - keep))
			showInfo(__("Loyalty applied: cash adjusted to {0}", [formatCurrency(keep)]))
		}
	},
)

// ===========================================
// Write-Off Logic
// When enabled, allows small remaining amounts to be written off
// ===========================================

// Check if write-off is possible for the current remaining amount
const canWriteOff = computed(() => {
	// Write-off is only possible if:
	// 1. Write-off is allowed (setting enabled and limit > 0)
	// 2. There is a remaining amount to write off
	// 3. Remaining amount is within the write-off limit
	// 4. There is at least one payment entry
	return (
		props.allowWriteOff &&
		props.writeOffLimit > 0 &&
		remainingAmount.value > 0 &&
		remainingAmount.value <= props.writeOffLimit &&
		paymentEntries.value.length > 0
	)
})

// State to track if user wants to write off
const applyWriteOff = ref(false)

// Slide track ref for write-off slider
const slideTrack = ref(null)

// Slide position (0-100%)
const slidePosition = ref(0)
const isDragging = ref(false)

// Watch applyWriteOff to sync with slidePosition
watch(applyWriteOff, (newVal) => {
	if (!isDragging.value) {
		slidePosition.value = newVal ? 100 : 0
	}
})

// Smooth slide to activate write-off
const startSlide = (e) => {
	e.preventDefault()
	const track = slideTrack.value
	if (!track) return

	isDragging.value = true
	const rect = track.getBoundingClientRect()
	const trackWidth = rect.width
	const handleWidth = 48 // w-12 = 3rem = 48px

	const getX = (event) => {
		if (event.touches && event.touches.length > 0) {
			return event.touches[0].clientX - rect.left
		}
		return event.clientX - rect.left
	}

	const startX = getX(e)
	const startPosition = slidePosition.value

	const onMove = (event) => {
		event.preventDefault()
		const currentX = event.touches
			? event.touches[0].clientX - rect.left
			: event.clientX - rect.left
		const deltaX = currentX - startX
		const deltaPercent = (deltaX / (trackWidth - handleWidth)) * 100

		let newPosition = startPosition + deltaPercent
		newPosition = Math.max(0, Math.min(100, newPosition))
		slidePosition.value = newPosition
	}

	const onEnd = () => {
		isDragging.value = false

		// Snap to activated or deactivated based on threshold
		if (slidePosition.value > 40) {
			slidePosition.value = 100
			applyWriteOff.value = true
		} else {
			slidePosition.value = 0
			applyWriteOff.value = false
		}

		document.removeEventListener("mousemove", onMove)
		document.removeEventListener("mouseup", onEnd)
		document.removeEventListener("touchmove", onMove)
		document.removeEventListener("touchend", onEnd)
	}

	document.addEventListener("mousemove", onMove)
	document.addEventListener("mouseup", onEnd)
	document.addEventListener("touchmove", onMove, { passive: false })
	document.addEventListener("touchend", onEnd)
}

// The amount to be written off (0 if not applying write-off)
const writeOffAmount = computed(() => {
	if (canWriteOff.value && applyWriteOff.value) {
		return remainingAmount.value
	}
	return 0
})

// Effective remaining amount after write-off
const effectiveRemainingAmount = computed(() => {
	if (applyWriteOff.value && canWriteOff.value) {
		return 0
	}
	return remainingAmount.value
})

// ===========================================
// Exact Amount Validation Logic
// When useExactAmount is enabled:
// - Cash only: allows overpayment (change)
// - Non-cash only: must be exact amount
// - Mixed (cash + non-cash): must be exact total
// ===========================================

// Check if exact amount mode is active
// Note: Backend validation in POS Settings already prevents enabling use_exact_amount
// together with allow_credit_sale or allow_partial_payment
const isExactAmountModeActive = computed(() => {
	return settingsStore.useExactAmount
})

// Check if payment entries contain any cash payments
const hasCashPayment = computed(() => {
	return paymentEntries.value.some((entry) => {
		const method = paymentMethods.value.find(
			(m) => m.mode_of_payment === entry.mode_of_payment,
		)
		return isCashPaymentMethod(method)
	})
})

// Check if payment entries contain any non-cash payments
const hasNonCashPayment = computed(() => {
	return paymentEntries.value.some((entry) => {
		const method = paymentMethods.value.find(
			(m) => m.mode_of_payment === entry.mode_of_payment,
		)
		return method && !isCashPaymentMethod(method) && !entry.is_customer_credit
	})
})

// Check if current payment scenario allows overpayment (change)
const allowsOverpayment = computed(() => {
	// If exact amount mode is not active, allow overpayment
	if (!isExactAmountModeActive.value) return true

	// If no payments yet, default to allowing overpayment
	if (paymentEntries.value.length === 0) return true

	// Cash only: allows overpayment
	if (hasCashPayment.value && !hasNonCashPayment.value) return true

	// Non-cash or mixed: no overpayment allowed
	return false
})

// Check if current payment is valid according to exact amount rules
const isExactAmountValid = computed(() => {
	if (!isExactAmountModeActive.value) return true

	// If no payments, it's valid (nothing to validate yet)
	if (paymentEntries.value.length === 0) return true

	// Cash only: always valid (allows overpayment)
	if (hasCashPayment.value && !hasNonCashPayment.value) return true

	// Non-cash or mixed: total paid must not exceed grand total
	return totalPaid.value <= payableTotal.value
})

const canComplete = computed(() => {
	// Check customer (required when no cart/profile customer and nothing entered)
	if (
		customerRequired.value &&
		!customerNameQuery.value.trim() &&
		!selectedCustomer.value
	) {
		return false
	}
	// Check sales person validation first (mandatory when enabled)
	if (!isSalesPersonValid.value) {
		return false
	}

	// Check exact amount validation
	if (!isExactAmountValid.value) {
		return false
	}

	// Nothing to pay at all (free/comped invoice) — always completable once the
	// checks above pass, regardless of partial-payment/write-off mode.
	if (payableTotal.value === 0) {
		return true
	}

	// If partial payment is allowed, can complete with any amount > 0
	if (props.allowPartialPayment) {
		return totalPaid.value > 0 && paymentEntries.value.length > 0
	}

	// If write-off is applied and covers the remaining amount, can complete
	if (applyWriteOff.value && canWriteOff.value) {
		return paymentEntries.value.length > 0
	}

	// Otherwise require full payment. The invoice may be fully covered by a loyalty
	// redemption and/or reservation deposit, in which case no cash entry is needed.
	const coveredByNonCash =
		loyaltyRedemptionValue.value > 0 || reservationDeposit.value > 0
	return (
		remainingAmount.value === 0 &&
		(paymentEntries.value.length > 0 || coveredByNonCash)
	)
})

const paymentButtonText = computed(() => {
	// Show "Complete Payment" if fully paid or write-off covers remaining
	if (
		remainingAmount.value === 0 ||
		(applyWriteOff.value && canWriteOff.value)
	) {
		return __("Complete Payment")
	}
	if (props.allowPartialPayment && totalPaid.value > 0) {
		return __("Partial Payment")
	}
	return __("Complete Payment")
})

// Preload payment methods when posProfile is set (before dialog opens)
watch(
	() => props.posProfile,
	(newProfile) => {
		if (newProfile) {
			log.debug(
				"[PaymentDialog] Preloading payment methods for profile:",
				newProfile,
			)
			loadPaymentMethods()
			// Also preload sales persons if enabled
			if (settingsStore.enableSalesPersons && salesPersons.value.length === 0) {
				loadingSalesPersons.value = true
				salesPersonsResource.fetch()
			}
		}
	},
	{ immediate: true }, // Load immediately if posProfile is already set
)

// Pre-fetch customer balance when customer changes (before dialog opens)
// This ensures data is available immediately when dialog opens
watch(
	() => [
		props.customer,
		props.company,
		props.allowCreditSale,
		props.allowCustomerCreditPayment,
	],
	([customer, company, allowCreditSale, allowCustomerCreditPayment]) => {
		const creditEnabled = allowCreditSale || allowCustomerCreditPayment
		if (creditEnabled && customer && company) {
			log.debug("[PaymentDialog] Pre-fetching customer balance for:", customer)
			customerBalanceResource.fetch()
			customerCreditResource.fetch()
		}
	},
	{ immediate: true },
)

watch(show, (newVal) => {
	if (newVal) {
		// Reset state when dialog opens (but NOT customerBalance - it's pre-fetched)
		paymentEntries.value = []
		cardCharges.value = []
		customAmount.value = ""
		numpadClear()
		mobileCustomAmount.value = ""
		lastSelectedMethod.value = null
		customerCredit.value = []
		// Note: Don't reset customerBalance here - it's pre-fetched when customer changes
		selectedSalesPersons.value = []
		salesPersonSearch.value = ""
		applyWriteOff.value = false // Reset write-off state
		// Initialize customer inline search fields from current cart customer
		selectedCustomer.value = null
		isCreatingCustomer.value = false
		customerNameResults.value = []
		customerMobileResults.value = []
		if (props.customer) {
			const custObj =
				typeof props.customer === "object"
					? props.customer
					: { name: props.customer, customer_name: props.customer }
			customerNameQuery.value = custObj.customer_name || custObj.name || ""
			customerMobileQuery.value = custObj.mobile_no || ""
			selectedCustomer.value = custObj
		} else {
			customerNameQuery.value = ""
			customerMobileQuery.value = ""
		}
		// Sales Order delivery date = the server's current date (not the PC clock).
		deliveryDate.value = isSalesOrder.value ? today : ""
		if (isSalesOrder.value) loadServerDeliveryDate()

		// Debug logging
		log.debug("[PaymentDialog] Dialog opened with props:", {
			allowCreditSale: props.allowCreditSale,
			allowCustomerCreditPayment: props.allowCustomerCreditPayment,
			allowWriteOff: props.allowWriteOff,
			writeOffLimit: props.writeOffLimit,
			customer: props.customer,
			company: props.company,
			posProfile: props.posProfile,
		})

		// Customer credit and balance is pre-fetched when customer changes (see watcher above)
		// Just log for debugging
		const creditEnabled =
			props.allowCreditSale || props.allowCustomerCreditPayment
		if (creditEnabled) {
			log.debug(
				"[PaymentDialog] Customer credit/balance should be pre-loaded, current balance:",
				customerBalance.value,
			)
		}

		if (
			settingsStore.enableSalesPersons &&
			props.posProfile &&
			salesPersons.value.length === 0
		) {
			loadingSalesPersons.value = true
			salesPersonsResource.fetch()
		}

		// Load wallet info if customer is selected
		if (props.customer && props.company) {
			log.debug("[PaymentDialog] Loading wallet info...")
			loadingWallet.value = true
			walletInfoResource.fetch()
		} else {
			// Reset wallet info only if no customer
			walletInfo.value = {
				wallet_enabled: false,
				wallet_exists: false,
				wallet_balance: 0,
				wallet_name: null,
			}
		}
	}
})

watch(
	() => [settingsStore.enableSalesPersons, props.posProfile],
	([enabled, posProfile]) => {
		if (
			enabled &&
			posProfile &&
			salesPersons.value.length === 0 &&
			!loadingSalesPersons.value
		) {
			loadingSalesPersons.value = true
			salesPersonsResource.fetch()
		}
	},
	{ immediate: true },
)

// ===========================================
// Payment Method Press Handler (Long Press Support)
// Uses composable for clean, reusable press handling
// ===========================================

// Select payment method (tap action)
function selectPaymentMethod(method) {
	lastSelectedMethod.value = method
	log.debug("[PaymentDialog] Selected payment method:", method.mode_of_payment)
	if (remainingAmount.value > 0) {
		const isCash = isCashPaymentMethod(method)
		const exactAmt = isCash
			? Math.ceil(remainingAmount.value)
			: roundCurrency(remainingAmount.value)
		setNumpadValue(exactAmt)
		mobileCustomAmount.value = exactAmt.toFixed(2)
	}
}

// Helper to get default non-wallet payment method
function getDefaultNonWalletMethod() {
	// First try to find the default method that's not a wallet payment
	const defaultMethod = paymentMethods.value.find(
		(m) => m.default && !isWalletPaymentMethod(m.mode_of_payment),
	)
	if (defaultMethod) return defaultMethod

	// Otherwise, find any non-wallet method (preferably Cash)
	const cashMethod = paymentMethods.value.find(
		(m) =>
			!isWalletPaymentMethod(m.mode_of_payment) &&
			(m.mode_of_payment.toLowerCase().includes("cash") ||
				m.type?.toLowerCase() === "cash"),
	)
	if (cashMethod) return cashMethod

	// Fall back to first non-wallet method
	return paymentMethods.value.find(
		(m) => !isWalletPaymentMethod(m.mode_of_payment),
	)
}

// Helper to switch to next payment method after partial wallet payment
function switchToNextPaymentMethod(partialAmount) {
	const nextMethod = getDefaultNonWalletMethod()
	if (nextMethod) {
		lastSelectedMethod.value = nextMethod
		// Pre-fill numpad with remaining amount for convenience
		const newRemaining = roundCurrency(remainingAmount.value)
		if (newRemaining > 0) {
			setNumpadValue(newRemaining)
			// Also set mobile custom amount
			mobileCustomAmount.value = newRemaining.toFixed(2)
		}
		showInfo(
			__("Points applied: {0}. Please pay remaining {1} with {2}", [
				formatCurrency(partialAmount),
				formatCurrency(newRemaining),
				__(nextMethod.mode_of_payment),
			]),
		)
	}
}

// Add payment for the full remaining amount on method click
function addPayment(method) {
	quickAddPayment(method)
}

// Quick add payment (long press action)
function quickAddPayment(method) {
	if (remainingAmount.value <= 0) return

	lastSelectedMethod.value = method

	let amt = remainingAmount.value
	let isPartialWalletPayment = false

	// Wallet payment validation: limit to available balance
	if (isWalletPaymentMethod(method.mode_of_payment)) {
		const walletAvailable = availableWalletBalance.value
		if (walletAvailable <= 0) {
			showWarning(__("No redeemable points available"))
			return
		}
		if (amt > walletAvailable) {
			// Limit payment to available redeemable points
			amt = walletAvailable
			isPartialWalletPayment = true
		}
	}

	// Exact amount validation for non-cash payments
	if (isExactAmountModeActive.value && !isCashPaymentMethod(method)) {
		const currentNonCashTotal = paymentEntries.value
			.filter((entry) => {
				const m = paymentMethods.value.find(
					(pm) => pm.mode_of_payment === entry.mode_of_payment,
				)
				return m && !isCashPaymentMethod(m) && !entry.is_customer_credit
			})
			.reduce((sum, entry) => sum + (entry.amount || 0), 0)

		const maxAllowed = payableTotal.value - currentNonCashTotal

		if (maxAllowed <= 0) {
			showWarning(
				__("Cannot add more non-cash payments. Use cash for overpayment."),
			)
			return
		}

		// For quick add (long press), always use exact remaining amount
		amt = maxAllowed
	}

	// For mixed payments in exact amount mode, validate total doesn't exceed grand total
	if (
		isExactAmountModeActive.value &&
		hasNonCashPayment.value &&
		isCashPaymentMethod(method)
	) {
		const maxAllowed = payableTotal.value - totalPaid.value
		if (maxAllowed <= 0) {
			showInfo(__("Invoice fully paid. No additional payment needed."))
			return
		}
		// For quick add (long press), use exact remaining to complete payment
		amt = maxAllowed
	}

	paymentEntries.value.push({
		mode_of_payment: method.mode_of_payment,
		amount: roundCurrency(amt),
		type: method.type || __("Cash"),
		is_wallet_payment: isWalletPaymentMethod(method.mode_of_payment),
	})
	log.debug("[PaymentDialog] Long press payment added:", method.mode_of_payment)

	// If this was a partial wallet payment, switch to another payment method
	if (isPartialWalletPayment) {
		nextTick(() => {
			switchToNextPaymentMethod(amt)
		})
	}
}

// Initialize long press composable with callbacks
const {
	onPointerDown: handlePointerDown,
	onPointerUp: handlePointerUp,
	onPointerCancel: handlePointerCancel,
} = useLongPress({
	duration: 500,
	onTap: selectPaymentMethod,
	onLongPress: quickAddPayment,
})

// Wrapper handlers to pass method to composable
function onPaymentMethodDown(method, event) {
	handlePointerDown(event, method)
}

function onPaymentMethodUp(method) {
	handlePointerUp(method)
}

function onPaymentMethodCancel() {
	handlePointerCancel()
}

// Add custom amount for a method
function addCustomPayment(method, amount) {
	log.debug("[PaymentDialog] Add custom payment:", {
		method: method.mode_of_payment,
		amount: amount,
		currentEntries: paymentEntries.value.length,
	})

	let amt = Number.parseFloat(amount)
	if (!amt || amt <= 0) return

	// Non-cash methods give no change: block duplicates / overpayment
	if (!isCashPaymentMethod(method)) {
		if (remainingAmount.value <= 0) {
			showInfo(__("Invoice fully paid. No additional payment needed."))
			numpadClear()
			return
		}
		if (amt > remainingAmount.value) {
			amt = remainingAmount.value
		}
	}

	let isPartialWalletPayment = false

	// Wallet payment validation: limit to available balance
	if (isWalletPaymentMethod(method.mode_of_payment)) {
		const walletAvailable = availableWalletBalance.value
		if (walletAvailable <= 0) {
			showWarning(__("No redeemable points available"))
			return
		}
		if (amt > walletAvailable) {
			// Limit payment to available redeemable points
			amt = walletAvailable
			isPartialWalletPayment = true
		}
	}

	// Exact amount validation for non-cash payments
	if (isExactAmountModeActive.value && !isCashPaymentMethod(method)) {
		// Calculate the remaining amount after ALL existing payments (cash + non-cash)
		// Non-cash payments in exact amount mode must equal the remaining balance exactly
		const maxAllowed = roundCurrency(payableTotal.value - totalPaid.value)

		if (maxAllowed <= 0) {
			showWarning(
				__("Cannot add more non-cash payments. Use cash for overpayment."),
			)
			return
		}

		// Warn and reject if amount doesn't match exact remaining (use rounded comparison to avoid floating-point issues)
		if (roundCurrency(amt) !== maxAllowed) {
			showWarning(
				__("Non-cash payment must equal {0} exactly", [
					formatCurrency(maxAllowed),
				]),
			)
			return
		}

		// Use the maxAllowed value to ensure exact match
		amt = maxAllowed
	}

	// For mixed payments in exact amount mode, validate total doesn't exceed grand total
	if (
		isExactAmountModeActive.value &&
		hasNonCashPayment.value &&
		isCashPaymentMethod(method)
	) {
		const newTotal = totalPaid.value + amt
		if (newTotal > payableTotal.value) {
			showWarning(
				__("Mixed payment cannot exceed invoice total. Limit: {0}", [
					formatCurrency(payableTotal.value - totalPaid.value),
				]),
			)
			return
		}
	}

	paymentEntries.value.push({
		mode_of_payment: method.mode_of_payment,
		amount: amt,
		type: method.type || __("Cash"),
		is_wallet_payment: isWalletPaymentMethod(method.mode_of_payment),
	})

	log.debug("[PaymentDialog] Payment added, new entries:", paymentEntries.value)
	customAmount.value = ""
	numpadClear()
	mobileCustomAmount.value = ""

	// If this was a partial wallet payment, switch to another payment method
	if (isPartialWalletPayment) {
		nextTick(() => {
			switchToNextPaymentMethod(amt)
		})
	}
}

// Apply existing customer credit to payment
function applyCustomerCredit() {
	log.debug("[PaymentDialog] Apply customer credit:", {
		totalCredit: totalAvailableCredit.value,
		remainingAmount: remainingAmount.value,
		currentEntries: paymentEntries.value.length,
	})

	if (remainingAmount.value === 0 || totalAvailableCredit.value === 0) return

	// Calculate how much credit to apply (min of remaining amount and available credit)
	const creditToApply = Math.min(
		remainingAmount.value,
		totalAvailableCredit.value,
	)

	// Add credit as a payment entry
	paymentEntries.value.push({
		mode_of_payment: "Customer Credit",
		amount: roundCurrency(creditToApply),
		type: "Credit",
		is_customer_credit: true,
		credit_details: customerCredit.value.map((credit) => ({
			...credit,
			credit_to_redeem: 0, // Will be calculated on backend
		})),
	})

	log.debug(
		"[PaymentDialog] Existing credit applied, new entries:",
		paymentEntries.value,
	)
}

// Add "Pay on Account" - Credit Sale (invoice with outstanding amount)
function addCreditAccountPayment() {
	log.debug("[PaymentDialog] Add credit account payment (Pay Later):", {
		grandTotal: props.grandTotal,
		currentPaid: totalPaid.value,
		remainingAmount: remainingAmount.value,
	})

	// Close dialog and complete as credit sale (0 payment)
	// The backend will create an invoice with outstanding amount
	const paymentData = {
		payments: [], // No payments - full amount on credit
		change_amount: 0,
		is_partial_payment: false,
		is_credit_sale: true, // Mark as credit sale
		paid_amount: 0,
		outstanding_amount: props.grandTotal,
	}

	log.debug(
		"[PaymentDialog] Emitting credit sale payment-completed:",
		paymentData,
	)
	emit("payment-completed", paymentData)
	show.value = false
}

function clearAll() {
	paymentEntries.value = []
	customAmount.value = ""
}

// ---- Discount authorization (OTP / password) ----
const showDiscountOtp = ref(false)
const discountAuthorized = ref(false)

// Items whose rate was manually lowered below the original price — a discount
// that never shows up in discount_amount.
const manualRateCutItems = computed(() =>
	(props.items || []).filter(
		(item) =>
			item.is_rate_manually_edited === 1 &&
			Number(item.rate) < Number(item.original_rate || item.price_list_rate || 0),
	),
)

// Items given a discount by hand in the item edit dialog (offers and coupons
// never set this flag).
const manualDiscountItems = computed(() =>
	(props.items || []).filter(
		(item) =>
			item.is_discount_manually_edited === 1 &&
			((Number(item.discount_percentage) || 0) > 0 || (Number(item.discount_amount) || 0) > 0),
	),
)

// Authorization is required for discounts the cashier gives by hand: the
// checkout Additional Discount % and manual item discounts / rate reductions.
// Automatic offers and coupons go through without authorization.
const discountRequiresAuth = computed(
	() =>
		(Number(localAdditionalDiscount.value) || 0) > 0 ||
		manualDiscountItems.value.length > 0 ||
		manualRateCutItems.value.length > 0,
)

// A short description for the supervisors' Telegram message.
const discountDescription = computed(() => {
	const parts = []
	const pct = Number(localAdditionalDiscount.value) || 0
	if (pct > 0) parts.push(`Checkout: ${pct}%`)
	for (const i of manualDiscountItems.value) {
		const value = Number(i.discount_percentage) > 0
			? `${i.discount_percentage}%`
			: formatCurrency(i.discount_amount)
		parts.push(`${i.item_name || i.item_code}: ${value}`)
	}
	for (const i of manualRateCutItems.value) {
		parts.push(`${i.item_name || i.item_code}: ${i.original_rate || i.price_list_rate} -> ${i.rate}`)
	}
	return parts.join(" | ")
})

// Any change to the discount invalidates a prior authorization.
watch(
	[
		localAdditionalDiscount,
		() => props.additionalDiscount,
		() => props.discountAmount,
		() => props.items,
	],
	() => {
		discountAuthorized.value = false
	},
	{ deep: true },
)

function onDiscountAuthorized() {
	discountAuthorized.value = true
	showDiscountOtp.value = false
	completePayment()
}

// ---- Credit card (Geidea Web ECR) approval + Tabby ----
const showCardApproval = ref(false)
const cardApproved = ref(false)
// Every charge the terminal has approved during this payment session, as
// { approval_code, amount }. Kept apart from cardApproved so a Retry, Cancel or
// edit of another card's amount reuses these instead of charging the card again.
// Reset only when the payment dialog opens for a new payment.
const cardCharges = ref([])
// Whether this POS Profile has an active card terminal. Only then is the
// terminal-approval flow enforced; otherwise card payments complete normally.
const hasCardTerminal = ref(false)

async function loadCardTerminal() {
	if (!props.posProfile) {
		hasCardTerminal.value = false
		return
	}
	try {
		const res = await call("ecs_posnext.api.payments.has_card_terminal", {
			pos_profile: props.posProfile,
		})
		hasCardTerminal.value = Boolean(res?.message ?? res)
	} catch (e) {
		console.error("has_card_terminal failed", e)
		hasCardTerminal.value = false
	}
}

watch(
	() => [show.value, props.posProfile],
	([isOpen]) => {
		if (isOpen) loadCardTerminal()
	},
	{ immediate: true },
)

// Card payment amounts (one terminal transaction each). Matches "Credit Card ..."
// methods only — NOT "Credit Sales" / "Credit for ..." (on-account credit).
function isCardMethod(name) {
	return (name || "").toLowerCase().includes("credit card")
}
const cardAmounts = computed(() =>
	paymentEntries.value
		.filter((p) => isCardMethod(p.mode_of_payment) && Number(p.amount) > 0)
		.map((p) => Number(p.amount)),
)

const isTabbySelected = computed(() =>
	paymentEntries.value.some((p) => (p.mode_of_payment || "") === "Tabby"),
)

// "Paymob" is the "Send Payment Link" method: the invoice is kept as a draft and
// submitted once the customer pays the link (ecs_posnext.api.payment_links).
const PAYMENT_LINK_MODE = "Paymob"
function paymentModeLabel(mode) {
	return mode === PAYMENT_LINK_MODE ? __("Send Payment Link") : __(mode)
}
const isPaymentLinkSelected = computed(() =>
	paymentEntries.value.some(
		(p) => [PAYMENT_LINK_MODE, "Tabby"].includes(p.mode_of_payment || "") && Number(p.amount) > 0,
	),
)

// Re-require card approval whenever payments change.
watch(
	paymentEntries,
	() => {
		cardApproved.value = false
	},
	{ deep: true },
)

// Receives one { approval_code, amount } entry per approved terminal transaction.
function onCardApproved(approvals) {
	cartStore.cardApprovalCodes = approvals || []
	cardApproved.value = true
	showCardApproval.value = false
	completePayment()
}

// Print intent survives the OTP/card-approval gates below, which close this
// dialog's sub-dialogs and re-call completePayment() with no argument once
// the cashier clears them.
const printAfterComplete = ref(false)

async function completePayment(print) {
	if (print !== undefined) printAfterComplete.value = print

	// Gate: any applied discount needs OTP/password authorization.
	if (discountRequiresAuth.value && !discountAuthorized.value) {
		showDiscountOtp.value = true
		return
	}

	// Gate: credit-card payments must be approved on the terminal first — but only
	// when this POS Profile actually has an active card terminal. Otherwise card
	// payments complete normally (no approval code).
	if (
		hasCardTerminal.value &&
		cardAmounts.value.length &&
		!cardApproved.value
	) {
		showCardApproval.value = true
		return
	}

	// A payment link needs the server (to create the link and hold the invoice).
	if (props.isOffline && isPaymentLinkSelected.value) {
		showWarning(__("Payment links need an internet connection. Choose another payment method."))
		return
	}

	// Flag Tabby so the backend keeps the invoice pending + returns a payment link.
	// ("Send Payment Link" is detected on the server from the Paymob payment row.)
	cartStore.isTabbyPayment = isTabbySelected.value

	log.debug("[PaymentDialog] Complete payment called:", {
		canComplete: canComplete.value,
		totalPaid: totalPaid.value,
		grandTotal: props.grandTotal,
		allowPartialPayment: props.allowPartialPayment,
		paymentEntries: paymentEntries.value,
		salesPersons: selectedSalesPersons.value,
		writeOff: {
			canWriteOff: canWriteOff.value,
			applyWriteOff: applyWriteOff.value,
			writeOffAmount: writeOffAmount.value,
		},
	})

	if (!canComplete.value) {
		log.warn("[PaymentDialog] Cannot complete - validation failed")
		return
	}

	// Resolve customer: auto-create if name typed but not selected from search
	let resolvedCustomer = effectiveCustomer.value
	if (!resolvedCustomer && customerNameQuery.value.trim()) {
		isCreatingCustomer.value = true
		try {
			const newCust = await call("ecs_posnext.api.customers.create_customer", {
				customer_name: customerNameQuery.value.trim(),
				// Backend resolves a valid Customer Group from the POS Profile region
				territory: "All Territories",
				mobile_no: customerMobileQuery.value.trim() || "",
				pos_profile: props.posProfile || "",
			})
			resolvedCustomer = newCust
			selectedCustomer.value = newCust
			log.debug("[PaymentDialog] New customer created:", newCust)
		} catch (err) {
			log.error("[PaymentDialog] Failed to create customer:", err)
			showWarning(
				__("Failed to create customer: {0}", [err.message || "Unknown error"]),
			)
			isCreatingCustomer.value = false
			return
		} finally {
			isCreatingCustomer.value = false
		}
	}

	// Calculate if this is a partial payment (considering write-off)
	const effectivePaid = totalPaid.value + writeOffAmount.value
	const isPartial = effectivePaid < payableTotal.value

	// Collapse repeat taps on the same method into one row per mode of payment.
	// Sending a row per tap creates duplicate Sales Invoice Payment rows, which the
	// backend settles per mode - so the extra rows either double the payment or drop
	// part of it. The on-screen entry list is left untouched.
	const mergedPayments = []
	const paymentsByMode = new Map()
	for (const entry of paymentEntries.value) {
		const existing = paymentsByMode.get(entry.mode_of_payment)
		if (existing) {
			existing.amount = roundCurrency(
				(existing.amount || 0) + (entry.amount || 0),
			)
			if (entry.credit_details?.length) {
				existing.credit_details = [
					...(existing.credit_details || []),
					...entry.credit_details,
				]
			}
			continue
		}
		const merged = { ...entry }
		paymentsByMode.set(entry.mode_of_payment, merged)
		mergedPayments.push(merged)
	}

	const paymentData = {
		payments: mergedPayments,
		change_amount: changeAmount.value,
		is_partial_payment: isPartial,
		paid_amount: totalPaid.value,
		outstanding_amount: isPartial
			? remainingAmount.value - writeOffAmount.value
			: 0,
		sales_team:
			selectedSalesPersons.value.length > 0 ? selectedSalesPersons.value : null,
		delivery_date: isSalesOrder.value ? deliveryDate.value : null,
		// Write-off data
		write_off_amount: writeOffAmount.value,
		is_write_off: writeOffAmount.value > 0,
		// Customer resolved from inline fields (null if using existing cart/profile customer)
		customer: resolvedCustomer,
		print: printAfterComplete.value,
	}

	log.debug("[PaymentDialog] Emitting payment-completed:", paymentData)

	emit("payment-completed", paymentData)

	show.value = false
	printAfterComplete.value = false
}

function formatCurrency(amount) {
	return formatCurrencyUtil(Number.parseFloat(amount || 0), props.currency)
}

// Get total amount for a specific payment method
function getMethodTotal(methodName) {
	return paymentEntries.value
		.filter((entry) => entry.mode_of_payment === methodName)
		.reduce((sum, entry) => sum + (entry.amount || 0), 0)
}

// A grand-total coupon (incl. gift cards) stores its amount in the same
// additionalDiscount the checkout % writes to (loyalty / item-scoped coupons
// don't touch it).
const couponOwnsAdditionalDiscount = computed(() => {
	const coupon = cartStore.appliedCoupon
	return !!coupon && !["loyalty", "items"].includes(coupon.scope)
})

// Additional discount handlers
function handleAdditionalDiscountChange() {
	if (couponOwnsAdditionalDiscount.value) {
		localAdditionalDiscount.value = 0
		return
	}
	let discountValue = localAdditionalDiscount.value

	// A discount above the allowed limit is NOT clamped — it is permitted but will
	// require OTP/password authorization at "Complete Payment" (discount gate).

	if (discountValue > 100) {
		localAdditionalDiscount.value = 100
		discountValue = 100
	}

	if (discountValue < 0) {
		localAdditionalDiscount.value = 0
		discountValue = 0
	}

	const discountAmount = roundCurrency(
		(discountBase.value * discountValue) / 100,
	)
	emit("update-additional-discount", discountAmount)
}

// Watch for dialog open to sync additional discount from parent
watch(
	() => props.modelValue,
	(isOpen) => {
		if (isOpen) {
			// Only sync when dialog opens, not continuously.
			// props.additionalDiscount is an AMOUNT shared with grand-total coupons:
			// convert it back to the checkout % and ignore it when a coupon put it
			// there (loyalty / item-scoped coupons don't touch it).
			const amount = Number(props.additionalDiscount) || 0
			localAdditionalDiscount.value =
				!couponOwnsAdditionalDiscount.value && amount > 0 && discountBase.value > 0
					? Math.round((amount / discountBase.value) * 100)
					: 0
		}
	},
)
</script>
