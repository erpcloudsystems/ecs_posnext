<template>
	<!-- One Page mode renders this same payment body inside the cart panel, so the
	     modal shell is swapped for a plain pass-through wrapper -->
	<component
		:is="inline ? InlinePaymentShell : Dialog"
		v-model="show"
		:options="{ title: isSalesOrder ? __('Complete Sales Order') : __('Complete Payment'), size: dynamicDialogSize }"
	>
		<template #body-content>
			<!-- Two Column Layout - auto-sized on mobile, constrained on desktop -->
			<div
				:class="[
					'grid items-stretch',
					inline ? 'grid-cols-1 gap-0.5' : 'grid-cols-1 lg:grid-cols-5',
					inline ? '' : dynamicGap,
					isMobileView ? '' : 'overflow-hidden'
				]"
				:style="isMobileView ? {} : { maxHeight: dialogContentMaxHeight }"
			>
				<!-- Left Column (2/5): Invoice Summary -->
				<div
					:class="[
						'flex flex-col min-h-0',
						inline ? '' : 'lg:col-span-2',
						inline ? 'gap-0.5' : isSmallMobile ? 'gap-1' : 'gap-1.5',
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
							<input
								type="date"
								v-model="deliveryDate"
								:min="today"
								class="flex-1 h-8 border border-orange-300 rounded-lg px-2 text-sm focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-transparent bg-white"
							/>
						</div>
					</div>

					<!-- Outstanding Balance Row (full width, two columns) -->
					<div v-if="customerCreditEnabled && totalAvailableCredit !== 0" :class="[
						'rounded-lg border flex items-center justify-between',
						inline ? 'px-2 py-1' : 'p-2',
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
							'font-bold',
							inline ? 'text-sm' : 'text-base',
							totalAvailableCredit < 0 ? 'text-red-600' : 'text-emerald-600'
						]">
							{{ totalAvailableCredit < 0 ? formatCurrency(Math.abs(totalAvailableCredit)) : formatCurrency(remainingAvailableCredit) }}
						</span>
					</div>

					<!-- Invoice Summary (One Page mode drops the header, item list and the
					     amount rows the cart panel already shows right above) -->
					<div
						:class="[
							'overflow-hidden flex flex-col',
							inline
								? ''
								: 'bg-white rounded-lg border border-gray-200 flex-1 min-h-0'
						]"
					>
						<!-- Header -->
						<div v-if="!inline" :class="['px-3 border-b border-gray-200 bg-gray-50', isCompactMode ? 'py-1.5' : 'py-2']">
							<div class="flex items-center justify-between">
								<h3 :class="['text-gray-900 font-semibold text-start', dynamicTextSize.header]">{{ __('Invoice Summary') }}</h3>
								<span class="text-gray-500 text-xs text-end">{{ items.length === 1 ? __('1 item') : __('{0} items', [items.length]) }}</span>
							</div>
							<div v-if="customer" class="text-gray-600 text-xs mt-0.5 text-start">
								{{ customer?.customer_name || customer?.name || customer }}
							</div>
						</div>

						<!-- Items List (scrollable, takes available space) -->
						<div v-if="!inline && items.length > 0" class="flex-1 overflow-y-auto divide-y divide-gray-100 min-h-0">
							<div
								v-for="(item, index) in items"
								:key="index"
								class="px-3 py-2 hover:bg-gray-50"
							>
								<div class="flex items-start justify-between gap-2">
									<div class="flex-1 min-w-0 text-start">
										<div class="font-medium text-sm text-gray-900 truncate">{{ item.item_name || item.item_code }}</div>
										<div class="text-xs text-gray-500 mt-0.5">
											{{ formatCurrency(item.rate || item.price_list_rate) }} × {{ item.qty || item.quantity }}
										</div>
									</div>
									<div class="text-sm font-semibold text-gray-900 text-end">
										{{ formatCurrency(item.amount || ((item.qty || item.quantity) * (item.rate || item.price_list_rate))) }}
									</div>
								</div>
							</div>
						</div>
						<div v-else-if="!inline" class="flex-1 px-3 py-4 text-center text-gray-400 text-sm flex items-center justify-center">
							{{ __('No items') }}
						</div>

						<!-- Amounts Breakdown -->
						<div
							v-if="!inline || settingsStore.allowAdditionalDiscount"
							:class="[
								'space-y-1',
								inline ? '' : 'border-t border-gray-200 bg-gray-50 px-3 py-2'
							]"
						>
							<!-- Additional Discount Row (One Page puts the label and the
							     selector on one line to give the cart back the height) -->
							<div
								v-if="settingsStore.allowAdditionalDiscount"
								:class="
									inline
										? 'flex items-center gap-1.5'
										: 'pb-1.5 mb-1 border-b border-dashed border-orange-200'
								"
							>
								<!-- Label with calculated amount -->
								<div
									:class="[
										'flex items-center justify-between gap-2',
										inline ? 'flex-1 min-w-0' : 'mb-1.5'
									]"
								>
									<div class="flex items-center gap-1.5 min-w-0">
										<svg class="w-3.5 h-3.5 text-orange-600 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
											<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 7h.01M7 3h5c.512 0 1.024.195 1.414.586l7 7a2 2 0 010 2.828l-7 7a2 2 0 01-2.828 0l-7-7A1.994 1.994 0 013 12V7a4 4 0 014-4z"/>
										</svg>
										<span class="text-xs font-medium text-orange-700 truncate">{{ __('Additional Discount') }}</span>
									</div>
									<span v-if="calculatedAdditionalDiscount > 0" class="text-xs font-bold text-red-600">
										-{{ formatCurrency(calculatedAdditionalDiscount) }}
									</span>
								</div>
								<div :class="['flex items-center gap-1.5', inline ? 'flex-shrink-0' : 'w-full']">
									<!-- Discount type: Percentage (%) or Amount (currency) -->
									<div
										:class="[
											'flex flex-shrink-0 rounded-lg border border-orange-300 overflow-hidden bg-white',
											inline ? 'h-7' : 'h-9'
										]"
										role="group"
										:aria-label="__('Discount Type')"
									>
										<button
											v-for="opt in additionalDiscountTypeOptions"
											:key="opt.value"
											type="button"
											:title="opt.title"
											@click="setAdditionalDiscountType(opt.value)"
											:class="[
												'font-semibold transition-colors',
												inline ? 'px-1.5 text-xs' : 'px-3 text-sm',
												additionalDiscountType === opt.value
													? 'bg-orange-500 text-white'
													: 'text-orange-700 hover:bg-orange-50'
											]"
										>
											{{ opt.label }}
										</button>
									</div>
									<!-- Percentage Select: 5% to 100% in steps of 5 -->
									<select
										v-if="additionalDiscountType === 'percentage'"
										v-model.number="localAdditionalDiscount"
										@change="handleAdditionalDiscountChange"
										:class="[
											'font-semibold text-orange-700 bg-white border border-orange-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-orange-400 cursor-pointer',
											inline ? 'w-[76px] h-7 px-2 text-xs flex-shrink-0' : 'flex-1 min-w-0 h-9 px-3 text-sm'
										]"
									>
										<option v-for="pct in [0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100]" :key="pct" :value="pct">{{ pct }}%</option>
									</select>
									<!-- Amount input: a fixed discount in the invoice currency -->
									<input
										v-else
										type="number"
										inputmode="decimal"
										min="0"
										step="any"
										v-model.number="localAdditionalDiscountAmount"
										@change="handleAdditionalDiscountChange"
										@keydown.enter.prevent="handleAdditionalDiscountChange"
										:placeholder="__('Amount')"
										:class="[
											'font-semibold text-orange-700 bg-white border border-orange-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-orange-400 text-end',
											inline ? 'w-[76px] h-7 px-2 text-xs flex-shrink-0' : 'flex-1 min-w-0 h-9 px-3 text-sm'
										]"
									/>
								</div>
							</div>
							<!-- Subtotal -->
							<div v-if="!inline" class="flex items-center justify-between text-sm">
								<span class="text-gray-600 text-start">{{ __('Subtotal') }}</span>
								<span class="font-medium text-gray-900 text-end">{{ formatCurrency(subtotal) }}</span>
							</div>
							<!-- Tax -->
							<div v-if="!inline && taxAmount > 0" class="flex items-center justify-between text-sm">
								<span class="text-gray-600 text-start">{{ __('Tax') }}</span>
								<span class="font-medium text-gray-900 text-end">{{ formatCurrency(taxAmount) }}</span>
							</div>
							<!-- Discount (shows the calculated additional discount amount) -->
							<div v-if="!inline && discountAmount > 0" class="flex items-center justify-between text-sm">
								<span class="text-gray-600 text-start">{{ __('Discount') }}</span>
								<span class="font-medium text-red-600 text-end">-{{ formatCurrency(discountAmount) }}</span>
							</div>
							<!-- Grand Total -->
							<div v-if="!inline" class="flex items-center justify-between pt-2 mt-1 border-t border-gray-300">
								<span :class="['font-bold text-gray-900 text-start', isCompactMode ? 'text-sm' : 'text-base']">{{ __('Grand Total') }}</span>
								<span :class="['font-bold text-gray-900 text-end', dynamicTextSize.grandTotal]">{{ formatCurrency(grandTotal) }}</span>
							</div>
						</div>

						<!-- Payment Status - Two Equal Halves -->
						<div class="border-t border-gray-200">
							<div class="grid grid-cols-2 divide-x divide-gray-200">
								<!-- Paid (Left Half) -->
								<div :class="[
										'bg-blue-50',
										inline ? 'flex items-center justify-center gap-1.5 px-2' : 'text-center',
										inline ? '' : isCompactMode ? 'p-2' : 'p-3'
									]">
									<div :class="['font-medium uppercase tracking-wide', 'text-gray-500', inline ? 'text-[10px]' : 'text-xs mb-1']">{{ __('Paid') }}</div>
									<div :class="['font-bold', 'text-blue-600', inline ? 'text-sm' : dynamicTextSize.amount]">{{ formatCurrency(totalPaid) }}</div>
								</div>
								<!-- Remaining / Change (Right Half) -->
								<div v-if="remainingAmount > 0 && !applyWriteOff" :class="[
										'bg-orange-50',
										inline ? 'flex items-center justify-center gap-1.5 px-2' : 'text-center',
										inline ? '' : isCompactMode ? 'p-2' : 'p-3'
									]">
									<div :class="['font-medium uppercase tracking-wide', 'text-orange-600', inline ? 'text-[10px]' : 'text-xs mb-1']">{{ __('Remaining') }}</div>
									<div :class="['font-bold', 'text-orange-600', inline ? 'text-sm' : dynamicTextSize.amount]">{{ formatCurrency(remainingAmount) }}</div>
								</div>
								<!-- Write-off Applied -->
								<div v-else-if="applyWriteOff && canWriteOff" :class="[
										'bg-purple-50',
										inline ? 'flex items-center justify-center gap-1.5 px-2' : 'text-center',
										inline ? '' : isCompactMode ? 'p-2' : 'p-3'
									]">
									<div :class="['font-medium uppercase tracking-wide', 'text-purple-600', inline ? 'text-[10px]' : 'text-xs mb-1']">{{ __('Write Off') }}</div>
									<div :class="['font-bold', 'text-purple-600', inline ? 'text-sm' : dynamicTextSize.amount]">{{ formatCurrency(writeOffAmount) }}</div>
								</div>
								<div v-else-if="changeAmount > 0 && allowsOverpayment" :class="[
										'bg-green-50',
										inline ? 'flex items-center justify-center gap-1.5 px-2' : 'text-center',
										inline ? '' : isCompactMode ? 'p-2' : 'p-3'
									]">
									<div :class="['font-medium uppercase tracking-wide', 'text-green-600', inline ? 'text-[10px]' : 'text-xs mb-1']">{{ __('Change Due') }}</div>
									<div :class="['font-bold', 'text-green-600', inline ? 'text-sm' : dynamicTextSize.amount]">{{ formatCurrency(changeAmount) }}</div>
								</div>
								<!-- Exact Amount Warning (when overpayment not allowed) -->
								<div v-else-if="changeAmount > 0 && !allowsOverpayment" :class="[
										'bg-red-50',
										inline ? 'flex items-center justify-center gap-1.5 px-2' : 'text-center',
										inline ? '' : isCompactMode ? 'p-2' : 'p-3'
									]">
									<div :class="['font-medium uppercase tracking-wide', 'text-red-600', inline ? 'text-[10px]' : 'text-xs mb-1']">{{ __('Overpayment') }}</div>
									<div :class="['font-bold', 'text-red-600', inline ? 'text-sm' : dynamicTextSize.amount]">{{ formatCurrency(changeAmount) }}</div>
								</div>
								<div
									v-else
									:class="[
										'bg-green-50 flex items-center justify-center',
										inline ? 'gap-1 px-2 py-0.5' : 'flex-col',
										inline ? '' : isCompactMode ? 'p-2' : 'p-3'
									]"
								>
									<svg
										:class="['text-green-600', inline ? 'w-4 h-4' : 'w-5 h-5 mb-1']"
										fill="currentColor"
										viewBox="0 0 20 20"
									>
										<path fill-rule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clip-rule="evenodd"/>
									</svg>
									<span :class="['font-bold text-green-600', inline ? 'text-xs' : dynamicTextSize.body]">{{ __('Fully Paid') }}</span>
								</div>
							</div>
						</div>

						<!-- Write-Off Toggle -->
						<div
							v-if="canWriteOff"
							:class="[
								'border-t border-gray-200 bg-white',
								inline ? 'px-1 py-1.5' : 'px-4 py-3'
							]"
						>
							<div :class="['flex items-center justify-between', inline ? 'mb-1' : 'mb-1.5']">
								<span :class="['font-medium text-gray-500 uppercase tracking-wider', inline ? 'text-[10px]' : 'text-xs']">{{ __('Write Off') }}</span>
								<span :class="['text-gray-400', inline ? 'text-[10px]' : 'text-xs']">{{ __('Max') }}: {{ formatCurrency(writeOffLimit) }}</span>
							</div>
							<div
								:class="[
									'relative rounded-lg overflow-hidden select-none cursor-pointer border',
									inline ? 'h-9' : 'h-12',
									applyWriteOff ? 'bg-teal-500 border-teal-500' : 'bg-gray-100 border-gray-200'
								]"
								@click="applyWriteOff = !applyWriteOff"
								style="transition: all 0.25s ease"
							>
								<!-- Center Text -->
								<div class="absolute inset-0 flex items-center justify-center z-10">
									<span
										:class="[
											'font-semibold tracking-wide',
											inline ? 'text-sm' : 'text-base',
											applyWriteOff ? 'text-white' : 'text-gray-700'
										]"
									>
										{{ formatCurrency(remainingAmount) }}
									</span>
								</div>

								<!-- Toggle Handle -->
								<div
									:class="[
										'absolute rounded-md flex items-center justify-center z-20 bg-white border border-gray-200',
										inline ? 'top-1 bottom-1 w-9' : 'top-1.5 bottom-1.5 w-11'
									]"
									:style="{
										left: applyWriteOff
											? inline ? 'calc(100% - 2.5rem)' : 'calc(100% - 3rem)'
											: '0.375rem',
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
						'flex flex-col',
						inline
							? ''
							: 'bg-gray-50 rounded-lg border border-gray-200 lg:col-span-3',
						inline ? '' : isSmallMobile ? 'p-1.5' : 'p-2 lg:p-3'
					]"
					:style="isMobileView ? {} : { minHeight: rightColumnMinHeight }"
				>
					<!-- One Page mode: the cart header owns customer selection, so only the
					     "customer required" reminder is repeated here -->
					<div
						v-if="inline && customerRequired && !effectiveCustomer"
						class="rounded-lg p-2 mb-1.5 bg-red-50 border border-red-300 flex items-center gap-1.5"
					>
						<svg class="w-3.5 h-3.5 text-red-600 flex-shrink-0" fill="currentColor" viewBox="0 0 20 20">
							<path fill-rule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z" clip-rule="evenodd"/>
						</svg>
						<span class="text-xs font-medium text-red-700">{{ __('Select a customer above to complete payment') }}</span>
					</div>

					<!-- Customer Inline Search -->
					<div v-if="!inline" :class="[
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
						<!-- Birthday of a new customer typed here -->
						<div
							v-if="settingsStore.customerBirthdayRequired && !effectiveCustomer && customerNameQuery.trim()"
							class="mt-1 flex items-center gap-1"
						>
							<span class="text-xs font-medium text-blue-700 whitespace-nowrap">{{ __('Birthday') }}<span class="text-red-500 ms-0.5">*</span></span>
							<select
								v-model="customerBirthDay"
								:aria-label="__('Day')"
								class="flex-1 min-w-0 h-10 text-sm border border-blue-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white"
							>
								<option value="">{{ __('Day') }}</option>
								<option v-for="d in birthDays" :key="d" :value="d">{{ d }}</option>
							</select>
							<select
								v-model="customerBirthMonth"
								:aria-label="__('Month')"
								class="flex-1 min-w-0 h-10 text-sm border border-blue-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white"
							>
								<option value="">{{ __('Month') }}</option>
								<option v-for="m in birthMonths" :key="m.value" :value="m.value">{{ m.value }} - {{ m.name }}</option>
							</select>
						</div>
						<div v-if="customerRequired && !effectiveCustomer && !customerNameQuery.trim()" class="mt-1 text-xs text-red-600 flex items-center gap-1">
							<svg class="w-3 h-3 flex-shrink-0" fill="currentColor" viewBox="0 0 20 20">
								<path fill-rule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7 4a1 1 0 11-2 0 1 1 0 012 0zm-1-9a1 1 0 00-1 1v4a1 1 0 102 0V6a1 1 0 00-1-1z" clip-rule="evenodd"/>
							</svg>
							{{ __('Customer name is required') }}
						</div>
					</div>

					<!-- Multiple Sales Persons (per-item) — derived commission split, read-only.
					     Hidden in One Page mode: the Sales Persons panel beside the cart
					     already lists each person's amount and share. -->
					<div
						v-if="salesPersonStore.enabled && !inline"
						class="rounded-lg p-2 mb-1.5 lg:mb-2 bg-purple-50 border border-purple-200"
					>
						<div class="flex items-center justify-between mb-1.5">
							<label class="text-xs font-medium text-purple-700 flex items-center gap-1">
								<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
									<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 20h5v-2a4 4 0 00-3-3.87M9 20H4v-2a4 4 0 013-3.87m6-1.13a4 4 0 10-4 0m4 0a4 4 0 014 4M9 11a4 4 0 100-8 4 4 0 000 8z" />
								</svg>
								{{ __("Sales Persons (by item)") }}
							</label>
						</div>
						<div v-if="derivedSalesAllocations.length > 0" class="space-y-1">
							<div
								v-for="alloc in derivedSalesAllocations"
								:key="alloc.sales_person"
								class="flex items-center justify-between text-xs bg-white border border-purple-200 rounded px-2 py-1"
							>
								<span class="font-medium text-gray-900 truncate">{{ alloc.sales_person_name || alloc.sales_person }}</span>
								<span class="flex items-center gap-2 flex-shrink-0 ms-2">
									<span class="text-gray-600">{{ formatCurrency(alloc.amount) }}</span>
									<span class="text-purple-600 font-semibold min-w-[36px] text-end">{{ Math.round(alloc.allocated_percentage) }}%</span>
								</span>
							</div>
						</div>
						<p v-else class="text-[11px] text-gray-500">
							{{ __("No items assigned to a sales person yet") }}
						</p>
					</div>

					<!-- Sales Person Selection (top of right column) -->
					<div v-if="settingsStore.enableSalesPersons && !salesPersonStore.enabled" :class="[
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
					<div :class="inline ? 'mb-0.5' : isSmallMobile ? 'mb-1' : 'mb-1.5 lg:mb-3'">
						<div :class="['flex items-center justify-between', isSmallMobile ? 'mb-0.5' : 'mb-1 lg:mb-2']">
							<div :class="['text-start font-semibold text-gray-500 uppercase tracking-wide', isSmallMobile ? 'text-[10px]' : 'text-xs']">{{ __('Payment Method') }}</div>
							<!-- Split payment: type an amount, then tap a method to pay just that amount with it -->
							<input
								v-model="customAmount"
								type="number"
								inputmode="decimal"
								min="0"
								step="0.01"
								:placeholder="__('Amount')"
								:title="__('Type an amount, then tap a payment method to pay that amount with it')"
								:class="['w-24 lg:w-28 rounded-md border border-gray-300 px-2 text-end focus:outline-none focus:ring-1 focus:ring-blue-500', isSmallMobile ? 'h-6 text-[10px]' : 'h-7 text-xs']"
							/>
						</div>
						<div v-if="loadingPaymentMethods" class="flex items-center gap-2">
							<div :class="['animate-spin rounded-full border-b-2 border-blue-500', isSmallMobile ? 'h-4 w-4' : 'h-5 w-5']"></div>
							<span :class="['text-gray-500', isSmallMobile ? 'text-xs' : 'text-sm']">{{ __('Loading...') }}</span>
						</div>
						<div v-else-if="filteredPaymentMethods.length > 0" :class="['flex flex-wrap', isSmallMobile ? 'gap-1' : 'gap-1.5 lg:gap-2']">
							<div
								v-for="method in filteredPaymentMethods"
								:key="method.mode_of_payment"
								class="relative inline-flex"
							>
								<button
									@click="onPaymentMethodTap(method)"
									:disabled="isWalletPaymentMethod(method.mode_of_payment) && availableWalletBalance <= 0 && getMethodTotal(method.mode_of_payment) === 0"
									:class="[
										'inline-flex items-center rounded-lg border-2 transition-all font-medium select-none touch-manipulation',
										inline
											? 'gap-1 px-2 h-8 text-xs'
											: isSmallMobile ? 'gap-0.5 px-1.5 h-7 text-[10px]' : 'gap-1 lg:gap-2 px-2.5 lg:px-4 h-8 text-xs lg:h-11 lg:text-sm',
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
									<span :class="inline ? 'text-sm' : isSmallMobile ? 'text-xs' : 'text-sm lg:text-lg'">{{ isWalletPaymentMethod(method.mode_of_payment) ? '🎁' : getPaymentIcon(method.type) }}</span>
									<span class="truncate max-w-[80px] lg:max-w-none">{{ __(method.mode_of_payment) }}</span>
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
								<!-- Remove Payment Button -->
								<button
									v-if="getMethodTotal(method.mode_of_payment) > 0"
									@click.stop="removePaymentMethod(method.mode_of_payment)"
									:title="__('Remove payment')"
									class="absolute -top-1.5 -end-1.5 w-4 h-4 rounded-full bg-gray-500 hover:bg-red-600 text-white flex items-center justify-center shadow z-10"
								>
									<svg class="w-2.5 h-2.5" fill="currentColor" viewBox="0 0 20 20">
										<path fill-rule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clip-rule="evenodd"/>
									</svg>
								</button>
							</div>
							<!-- Credit Balance as Payment Method -->
							<div
								v-if="customerCreditEnabled && (remainingAvailableCredit > 0 || getMethodTotal('Customer Credit') > 0)"
								class="relative inline-flex"
							>
								<button
									@click="applyCustomerCredit"
									:disabled="remainingAmount === 0 || remainingAvailableCredit === 0"
									:class="[
										'inline-flex items-center rounded-lg border-2 transition-all font-medium',
										inline
											? 'gap-1 px-2 h-8 text-xs'
											: isSmallMobile ? 'gap-0.5 px-1.5 h-7 text-[10px]' : 'gap-1 lg:gap-2 px-2.5 lg:px-4 h-8 text-xs lg:h-11 lg:text-sm',
										remainingAmount === 0 || remainingAvailableCredit === 0 ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer',
										getMethodTotal('Customer Credit') > 0
											? 'border-emerald-500 bg-emerald-50 text-emerald-700'
											: 'border-emerald-300 bg-emerald-50 hover:border-emerald-500 hover:bg-emerald-100 text-emerald-700'
									]"
								>
									<span :class="inline ? 'text-sm' : isSmallMobile ? 'text-xs' : 'text-sm lg:text-lg'">💳</span>
									<span class="truncate">{{ __('Credit Balance') }}</span>
									<span v-if="getMethodTotal('Customer Credit') > 0"
										:class="['font-bold text-emerald-600 bg-emerald-100 rounded', isSmallMobile ? 'text-[8px] px-0.5 py-0.5' : 'text-xs px-1 py-0.5']">
										{{ formatCurrency(getMethodTotal('Customer Credit')) }}
									</span>
								</button>
								<!-- Remove Payment Button -->
								<button
									v-if="getMethodTotal('Customer Credit') > 0"
									@click.stop="removePaymentMethod('Customer Credit')"
									:title="__('Remove payment')"
									class="absolute -top-1.5 -end-1.5 w-4 h-4 rounded-full bg-gray-500 hover:bg-red-600 text-white flex items-center justify-center shadow z-10"
								>
									<svg class="w-2.5 h-2.5" fill="currentColor" viewBox="0 0 20 20">
										<path fill-rule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clip-rule="evenodd"/>
									</svg>
								</button>
							</div>
							<!-- Multiple Payment: share the total between the methods (part card,
							     part cash) in one popup instead of tapping and typing per method -->
							<button
								v-if="settingsStore.multiplePaymentEnabled && splitPaymentMethods.length >= 2"
								type="button"
								@click="openSplitPayment"
								:disabled="splitTotal <= 0 || isSubmitting"
								:title="__('Pay part of the invoice with each payment method')"
								:class="[
									'inline-flex items-center rounded-lg border-2 transition-all font-medium select-none touch-manipulation',
									inline
										? 'gap-1 px-2 h-8 text-xs'
										: isSmallMobile ? 'gap-0.5 px-1.5 h-7 text-[10px]' : 'gap-1 lg:gap-2 px-2.5 lg:px-4 h-8 text-xs lg:h-11 lg:text-sm',
									splitTotal <= 0 || isSubmitting
										? 'border-gray-200 bg-gray-100 text-gray-400 cursor-not-allowed opacity-60'
										: isSplitPaymentApplied
											? 'border-purple-500 bg-purple-50 text-purple-700'
											: 'border-gray-200 bg-white hover:border-purple-400 hover:bg-purple-50 text-gray-700'
								]"
							>
								<span :class="inline ? 'text-sm' : isSmallMobile ? 'text-xs' : 'text-sm lg:text-lg'">💵💳</span>
								<span class="truncate">{{ __('Multiple Payment') }}</span>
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


					<!-- Compact Payment Section (mobile + One Page) - Dynamic & Responsive -->
					<div
						class="flex flex-col"
						:class="[inline ? '' : 'lg:hidden', isSmallMobile ? 'gap-1' : 'gap-1.5']"
					>
						<!-- Mobile: Select payment method prompt -->
						<div v-if="!lastSelectedMethod && remainingAmount > 0"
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
									@click="addCustomPayment(lastSelectedMethod, remainingAmount, true)"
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
								@click="addCustomPayment(lastSelectedMethod, remainingAmount, true)"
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

							<!-- Complete / Partial Payment Button -->
							<button
								v-if="totalPaid > 0 && (remainingAmount === 0 || (applyWriteOff && canWriteOff) || allowPartialPayment)"
								@click="completePayment"
								:disabled="isSubmitting || !canComplete || isCreatingCustomer"
								:class="[
									'w-full font-bold rounded-lg flex items-center justify-center',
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
								<span>{{ isSubmitting ? __('Processing...') : paymentButtonText }}</span>
							</button>
						</div>
					</div>
					<!-- End Compact Payment Section -->

					<!-- Action Buttons (Desktop dialog only — One Page uses the compact
					     buttons above, which fit the cart panel width) -->
					<div v-if="!inline" :class="['hidden lg:flex items-center gap-2', isCompactMode ? 'mt-2' : 'mt-4']">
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
							@click="completePayment"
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
					</div>
				</div>
				<!-- End Right Column -->
			</div>
			<!-- End Two Column Layout -->

			<!-- Multiple Payment popup: how much of the total goes on each method -->
			<Dialog
				v-model="showSplitPayment"
				:options="{ title: __('Multiple Payment'), size: 'sm' }"
			>
				<template #body-content>
					<div class="flex flex-col gap-3">
						<div class="flex items-center justify-between gap-3 bg-gray-50 border border-gray-200 rounded-lg p-3">
							<span class="text-sm text-gray-600 text-start">{{ __('Grand Total') }}</span>
							<span class="text-lg font-bold text-gray-900 text-end">{{ formatCurrency(splitTotal) }}</span>
						</div>

						<p class="text-xs text-gray-500 text-start">{{ __('Type how much is paid with each method') }}</p>

						<label
							v-for="method in splitPaymentMethods"
							:key="method.mode_of_payment"
							class="flex items-center gap-3"
						>
							<span class="flex items-center gap-2 flex-1 min-w-0 text-sm font-medium text-gray-700 text-start">
								<span class="text-lg">{{ getPaymentIcon(method.type) }}</span>
								<span class="truncate">{{ __(method.mode_of_payment) }}</span>
							</span>
							<input
								:ref="(el) => setSplitInputRef(method.mode_of_payment, el)"
								:value="splitAmounts[method.mode_of_payment]"
								@input="onSplitAmountInput(method.mode_of_payment, $event.target.value)"
								@focus="$event.target.select()"
								@keydown.enter.prevent="confirmSplitPayment"
								type="number"
								inputmode="decimal"
								min="0"
								step="0.01"
								placeholder="0"
								class="w-36 h-10 rounded-lg border border-gray-300 px-3 text-end text-base font-semibold text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
							/>
						</label>

						<div
							:class="[
								'flex items-center justify-between gap-3 rounded-lg border p-2 text-sm font-medium',
								canConfirmSplit
									? 'bg-green-50 border-green-200 text-green-700'
									: splitHasNegative || splitDifference < 0
										? 'bg-red-50 border-red-200 text-red-700'
										: 'bg-amber-50 border-amber-200 text-amber-700'
							]"
						>
							<template v-if="splitHasNegative">
								<span class="text-start">{{ __('Amounts cannot be negative') }}</span>
							</template>
							<template v-else-if="splitDifference > 0">
								<span class="text-start">{{ __('Remaining') }}</span>
								<span class="font-bold text-end">{{ formatCurrency(splitDifference) }}</span>
							</template>
							<template v-else-if="splitDifference < 0">
								<span class="text-start">{{ __('Exceeds the invoice total by {0}', [formatCurrency(-splitDifference)]) }}</span>
							</template>
							<template v-else>
								<span class="text-start">{{ __('Amounts match the invoice total') }}</span>
							</template>
						</div>
					</div>
				</template>
				<template #actions>
					<div class="flex justify-end gap-2">
						<Button variant="subtle" @click="showSplitPayment = false">
							{{ __('Cancel') }}
						</Button>
						<Button variant="solid" :disabled="!canConfirmSplit" @click="confirmSplitPayment">
							{{ __('Confirm') }}
						</Button>
					</div>
				</template>
			</Dialog>
		</template>
	</component>
</template>

<script setup>
import { useCustomerSearchStore } from "@/stores/customerSearch"
import { usePOSSettingsStore } from "@/stores/posSettings"
import { usePOSSalesPersonStore } from "@/stores/posSalesPerson"
import { ARABIC_MONTH_NAMES, daysInMonth, getBirthdayError, joinBirthday } from "@/utils/customerBirthday"
import { getMobileError, mobileCheckParams } from "@/utils/customerMobile"
import { parseError } from "@/utils/errorHandler"
import {
	DEFAULT_CURRENCY,
	formatCurrency as formatCurrencyUtil,
	getCurrencySymbol,
	roundCurrency,
} from "@/utils/currency"
import { applyPaymentReduction, applyPaymentTopUp, getPaymentIcon } from "@/utils/payment"
import { enqueueOperation } from "@/utils/offline/operations"
import { offlineWorker } from "@/utils/offline/workerClient"
import { logger } from "@/utils/logger"
import { Button, Dialog, createResource, call } from "frappe-ui"
import { computed, h, onMounted, ref, watch, nextTick } from "vue"
import { useToast } from "@/composables/useToast"
import { usePaymentNumpad } from "@/composables/usePaymentNumpad"
import { useResponsivePayment } from "@/composables/useResponsivePayment"

// Pass-through shell used by One Page mode: renders the dialog's #body-content
// slot as a plain block, with no modal chrome, backdrop or title bar.
const InlinePaymentShell = (_props, { slots }) =>
	h("div", { class: "w-full" }, slots["body-content"]?.())
InlinePaymentShell.props = ["modelValue", "options"]
InlinePaymentShell.emits = ["update:modelValue"]

const log = logger.create("PaymentDialog")
const settingsStore = usePOSSettingsStore()
const salesPersonStore = usePOSSalesPersonStore()
const customerSearchStore = useCustomerSearchStore()
const { showWarning, showInfo } = useToast()

// Derived commission split for Multiple Sales Persons mode (read-only here:
// the allocation comes from per-item assignment on the sale screen)
const derivedSalesAllocations = computed(() =>
	salesPersonStore.computeAllocations(props.items || []),
)

const props = defineProps({
	modelValue: Boolean,
	// One Page mode: render inline (inside the cart panel) instead of as a modal.
	// The section stays mounted, so it initialises on mount and resets whenever
	// the cart is emptied rather than on dialog open/close.
	inline: {
		type: Boolean,
		default: false,
	},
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

const show = computed({
	get: () => props.modelValue,
	set: (val) => emit("update:modelValue", val),
})

const paymentMethods = ref([])
const loadingPaymentMethods = ref(false)
const lastSelectedMethod = ref(null)
const customAmount = ref("")
// Multiple Payment popup: amount typed per mode of payment, keyed by its name
const showSplitPayment = ref(false)
const splitAmounts = ref({})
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
// Birthday of a customer typed here (day + month), asked for where the site's app
// turns on posnext_customer_birthday_required
const customerBirthDay = ref("")
const customerBirthMonth = ref("")
const birthMonths = ARABIC_MONTH_NAMES.map((name, i) => ({ value: String(i + 1).padStart(2, "0"), name }))
const birthDays = computed(() => daysInMonth(customerBirthMonth.value))
watch(birthDays, (days) => {
	if (customerBirthDay.value && !days.includes(customerBirthDay.value)) customerBirthDay.value = ""
})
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
const today = new Date().toISOString().split("T")[0]
const isSalesOrder = computed(() => props.targetDoctype === "Sales Order")

// Customer is required when cart has no customer AND POS profile has no default customer
const customerRequired = computed(() => {
	const hasCartCustomer = !!(props.customer?.name || (typeof props.customer === "string" && props.customer))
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
	isMobileView: viewportIsMobile,
	dialogContentMaxHeight,
	dynamicLeftColumnHeight,
	isCompactMode: viewportIsCompact,
	isSmallMobile: viewportIsSmall,
	dynamicGap,
	dynamicTextSize,
	dynamicButtonHeight,
	mobileButtonSize: viewportMobileButtonSize,
	dynamicNumpadSize,
} = useResponsivePayment()

// One Page mode renders inside the cart panel (~420px wide, sharing its height
// with the item list), so the body uses the tightest layout available whatever
// the viewport says — every row it saves goes back to the cart items.
const isMobileView = computed(() => props.inline || viewportIsMobile.value)
const isCompactMode = computed(() => props.inline || viewportIsCompact.value)
const isSmallMobile = computed(() => props.inline || viewportIsSmall.value)

// Pay / Complete buttons stay touch-sized inline, just shorter than the dialog's
const mobileButtonSize = computed(() =>
	props.inline
		? { height: "h-9", text: "text-xs", icon: "w-4 h-4", gap: "gap-1.5" }
		: viewportMobileButtonSize.value,
)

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
	if (value > 0 && lastSelectedMethod.value) {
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
	// Only enabled when the dialog is open, and not while the Multiple Payment
	// popup is: Enter on its buttons would otherwise complete the sale underneath
	isEnabled: computed(() => props.modelValue && !showSplitPayment.value),
	onEnter: handleNumpadEnter,
})

function numpadAddPayment() {
	if (numpadValue.value > 0 && lastSelectedMethod.value) {
		addCustomPayment(lastSelectedMethod.value, numpadValue.value)
		numpadClear()
	}
}

// Additional discount state
// Percentage mode keeps the 0-100% selector; amount mode takes a flat
// discount in the invoice currency. The cart always stores the result as a
// currency amount (sent to the server as discount_amount).
const localAdditionalDiscount = ref(0)
const localAdditionalDiscountAmount = ref(0)
const additionalDiscountType = ref("percentage")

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
		// Set first method as last selected for quick amounts
		if (paymentMethods.value.length > 0) {
			const defaultMethod = paymentMethods.value.find((m) => m.default)
			lastSelectedMethod.value = defaultMethod || paymentMethods.value[0]
		}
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

// Is this payment entry cash - i.e. may it legitimately be over-tendered and
// give change back? Wallet and customer credit are never cash regardless of
// what the mode of payment is called.
function isCashEntry(entry) {
	if (entry.is_customer_credit || entry.is_wallet_payment) return false
	const method = paymentMethods.value.find(
		(m) => m.mode_of_payment === entry.mode_of_payment,
	)
	return isCashPaymentMethod(method)
}

// May this entry be pulled back down when the invoice total drops?
//
// Only a cash amount the cashier typed on the numpad is protected: that is
// money physically handed over, and it has to stay put and show as Change.
// Everything else was filled in from the total - tapping a method, the Pay
// button, applying credit - so it was never a tender and must follow the
// total down. Card, bank and wallet entries follow it down regardless of how
// they were entered, since none of them can hand change back.
function isReducibleEntry(entry) {
	if (!isCashEntry(entry)) return true
	return entry.auto_filled === true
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
	// Per-item Multiple Sales Persons mode handles assignment on the sale screen,
	// so the manual selector validation does not apply here.
	if (salesPersonStore.enabled) {
		return true
	}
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
	person.include_in_commission =
		person.include_in_commission === 0 ? 1 : 0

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
		// Always use the shared customer store (same as InvoiceCart)
		// so the search works offline and stays consistent across the app
		customerNameResults.value = _searchCachedCustomers(query, "name")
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
		// Always use the shared customer store (same as InvoiceCart)
		customerMobileResults.value = _searchCachedCustomers(query, "mobile")
	} catch (err) {
		log.error("[PaymentDialog] Customer mobile search error:", err)
		customerMobileResults.value = []
	}
}

// Search cached customers from shared store (offline mode)
function _searchCachedCustomers(query, field = "name") {
	try {
		const term = query.toLowerCase().trim()
		const allResults = customerSearchStore.allCustomers || []

		// Filter to match the online behavior per field
		const filtered = allResults.filter((cust) => {
			if (!cust) return false
			const name = (cust.customer_name || "").toLowerCase()
			const mobile = (cust.mobile_no || "").toLowerCase()
			const id = (cust.name || "").toLowerCase()

			if (field === "mobile") {
				return mobile.includes(term)
			}
			return name.includes(term) || id.includes(term)
		})

		return filtered.slice(0, 10)
	} catch (err) {
		log.error("[PaymentDialog] Cached customer search error:", err)
		return []
	}
}

function handleCustomerNameInput() {
	selectedCustomer.value = null
	clearTimeout(_nameSearchTimer)
	_nameSearchTimer = setTimeout(() => _searchCustomersByName(customerNameQuery.value), 300)
}

function handleCustomerMobileInput() {
	selectedCustomer.value = null
	clearTimeout(_mobileSearchTimer)
	_mobileSearchTimer = setTimeout(() => _searchCustomersByMobile(customerMobileQuery.value), 300)
}

function selectCustomerFromSearch(cust) {
	selectedCustomer.value = cust
	customerNameQuery.value = cust.customer_name
	customerMobileQuery.value = cust.mobile_no || ""
	customerBirthDay.value = ""
	customerBirthMonth.value = ""
	customerNameResults.value = []
	customerMobileResults.value = []
	customerNameDropdownOpen.value = false
	customerMobileDropdownOpen.value = false
}

function handleCustomerNameBlur() {
	setTimeout(() => { customerNameDropdownOpen.value = false }, 150)
}

function handleCustomerMobileBlur() {
	setTimeout(() => { customerMobileDropdownOpen.value = false }, 150)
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
				if (paymentMethods.value.length > 0) {
					const defaultMethod = paymentMethods.value.find((m) => m.default)
					lastSelectedMethod.value = defaultMethod || paymentMethods.value[0]
				}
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
const discountBase = computed(() => props.discountEligibleSubtotal ?? props.subtotal)

const calculatedAdditionalDiscount = computed(() => {
	if (additionalDiscountType.value === "amount") {
		return roundCurrency(Math.max(0, Number(localAdditionalDiscountAmount.value) || 0))
	}
	return roundCurrency((discountBase.value * localAdditionalDiscount.value) / 100)
})

const additionalDiscountTypeOptions = computed(() => [
	{ value: "percentage", label: "%", title: __("Percentage") },
	{ value: "amount", label: currencySymbol.value || props.currency, title: __("Amount") },
])

const remainingAmount = computed(() => {
	const remaining = roundCurrency(props.grandTotal) - totalPaid.value
	return remaining > 0 ? roundCurrency(remaining) : 0
})

const changeAmount = computed(() => {
	const change = totalPaid.value - roundCurrency(props.grandTotal)
	return change > 0 ? roundCurrency(change) : 0
})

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
	return totalPaid.value <= roundCurrency(props.grandTotal)
})

const canComplete = computed(() => {
	// Check customer (required when no cart/profile customer and nothing entered)
	if (customerRequired.value && !customerNameQuery.value.trim() && !selectedCustomer.value) {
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

	// If partial payment is allowed, can complete with any amount > 0
	if (props.allowPartialPayment) {
		return totalPaid.value > 0 && paymentEntries.value.length > 0
	}

	// If write-off is applied and covers the remaining amount, can complete
	if (applyWriteOff.value && canWriteOff.value) {
		return paymentEntries.value.length > 0
	}

	// Otherwise require full payment
	return remainingAmount.value === 0 && paymentEntries.value.length > 0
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
	() => [props.customer, props.company, props.allowCreditSale, props.allowCustomerCreditPayment],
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

// Reset to a clean payment state. Runs when the dialog opens and, in One Page
// mode, on mount and after every sale (the parent clears the cart).
function initPaymentState() {
	// Reset state (but NOT customerBalance - it's pre-fetched)
	paymentEntries.value = []
	customAmount.value = ""
	showSplitPayment.value = false
	numpadClear()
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
	// Load customer cache (offline-first, same as InvoiceCart)
	if (props.posProfile) {
		customerSearchStore.loadAllCustomers(props.posProfile)
	}
	if (props.customer) {
		const custObj = typeof props.customer === "object"
			? props.customer
			: { name: props.customer, customer_name: props.customer }
		customerNameQuery.value = custObj.customer_name || custObj.name || ""
		customerMobileQuery.value = custObj.mobile_no || ""
		customerBirthDay.value = ""
		customerBirthMonth.value = ""
		selectedCustomer.value = custObj
	} else {
		customerNameQuery.value = ""
		customerMobileQuery.value = ""
		customerBirthDay.value = ""
		customerBirthMonth.value = ""
	}
	// Set default delivery date to today for Sales Orders
	deliveryDate.value = isSalesOrder.value ? today : ""
	// Mirror the additional discount already applied to the cart. It's stored
	// on the cart as a flat currency amount, but this dialog's selector works
	// in percentage terms, so convert it back before assigning.
	localAdditionalDiscount.value = discountBase.value > 0
		? Math.min(100, Math.round(((props.additionalDiscount || 0) / discountBase.value) * 10000) / 100)
		: 0
	localAdditionalDiscountAmount.value = roundCurrency(props.additionalDiscount || 0)
	// A cart discount that is not one of the selector's 5% steps was typed as
	// an amount: reopen the dialog in amount mode so it shows as typed.
	if ((props.additionalDiscount || 0) > 0 && localAdditionalDiscount.value % 5 !== 0) {
		additionalDiscountType.value = "amount"
	} else if (!(props.additionalDiscount > 0)) {
		additionalDiscountType.value = "percentage"
	}

	// Debug logging
	log.debug("[PaymentDialog] Payment state initialised with props:", {
		allowCreditSale: props.allowCreditSale,
		allowCustomerCreditPayment: props.allowCustomerCreditPayment,
		allowWriteOff: props.allowWriteOff,
		writeOffLimit: props.writeOffLimit,
		customer: props.customer,
		company: props.company,
		posProfile: props.posProfile,
	})

	// Set default payment method if already loaded
	if (paymentMethods.value.length > 0 && !lastSelectedMethod.value) {
		const defaultMethod = paymentMethods.value.find((m) => m.default)
		lastSelectedMethod.value = defaultMethod || paymentMethods.value[0]
	}

	// Customer credit and balance is pre-fetched when customer changes (see watcher above)
	// Just log for debugging
	const creditEnabled = props.allowCreditSale || props.allowCustomerCreditPayment
	if (creditEnabled) {
		log.debug("[PaymentDialog] Customer credit/balance should be pre-loaded, current balance:", customerBalance.value)
	}

	if (settingsStore.enableSalesPersons && props.posProfile && salesPersons.value.length === 0) {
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

watch(show, (newVal) => {
	if (newVal) {
		initPaymentState()
	}
})

// One Page mode stays mounted alongside the cart, so it initialises once here
// instead of on every open.
onMounted(() => {
	if (props.inline) {
		initPaymentState()
	}
})

// One Page mode: an emptied cart means the sale went through (or was cleared),
// so drop the payments collected for it. A failed submit keeps the cart — and
// therefore the entered payments — so the cashier can retry.
watch(
	() => props.items.length,
	(count, previousCount) => {
		if (props.inline && count === 0 && previousCount > 0) {
			initPaymentState()
		}
	},
)

// Keep the payment entries in step when the grand total moves after payments
// were entered.
//
// Down (an additional discount picked after the payment method was tapped):
// the non-cash entries were auto-filled from the old total, and a card or
// wallet cannot hand change back, so they follow the total down. A cash
// over-tender is money the customer actually handed over, so it stays and
// stays visible as Change. Not gated on One Page mode - the discount selector
// sits in the dialog too.
//
// Up (One Page only: an item added after the payment method was tapped): add
// the difference onto the last regular payment so the invoice stays fully paid
// instead of showing a Remaining amount. Only applies when the invoice was
// fully covered before the change - a deliberately partial payment is left
// alone.
watch(
	() => props.grandTotal,
	(newTotal, oldTotal) => {
		if (props.isSubmitting) return
		if (paymentEntries.value.length === 0) return

		const rounded = roundCurrency(newTotal)

		if (rounded < roundCurrency(oldTotal)) {
			const overpay = roundCurrency(totalPaid.value - rounded)
			if (overpay > 0) {
				log.debug(
					"[PaymentDialog] Grand total dropped, pulling",
					overpay,
					"off the payments that were filled in from it",
				)
				applyPaymentReduction(paymentEntries.value, overpay, isReducibleEntry)
			}
			return
		}

		if (!props.inline) return

		// paymentEntries are untouched by a total change, so the pre-change
		// remainder is the old total minus what has been paid so far.
		const prevRemaining = roundCurrency(oldTotal) - totalPaid.value
		const wasFullyPaid =
			prevRemaining <= 0 ||
			(applyWriteOff.value && prevRemaining <= props.writeOffLimit)
		if (!wasFullyPaid) return

		// Grow the payment by the uncovered part of the increase only: an
		// overpayment already visible as Change absorbs the first part of it.
		const topUp = roundCurrency(
			roundCurrency(newTotal) -
				roundCurrency(oldTotal) -
				Math.max(0, -prevRemaining),
		)
		if (topUp <= 0) return

		log.debug("[PaymentDialog] Grand total grew, topping up payment by", topUp)
		applyPaymentTopUp(paymentEntries.value, topUp)
	},
)

// One Page mode: the cart header owns customer selection, so follow it here
watch(
	() => props.customer,
	(cust) => {
		if (!props.inline) return
		if (cust) {
			const custObj =
				typeof cust === "object"
					? cust
					: { name: cust, customer_name: cust }
			customerNameQuery.value = custObj.customer_name || custObj.name || ""
			customerMobileQuery.value = custObj.mobile_no || ""
			customerBirthDay.value = ""
			customerBirthMonth.value = ""
			selectedCustomer.value = custObj
			if (props.company) {
				loadingWallet.value = true
				walletInfoResource.fetch()
			}
		} else {
			customerNameQuery.value = ""
			customerMobileQuery.value = ""
			customerBirthDay.value = ""
			customerBirthMonth.value = ""
			selectedCustomer.value = null
			walletInfo.value = {
				wallet_enabled: false,
				wallet_exists: false,
				wallet_balance: 0,
				wallet_name: null,
			}
		}
	},
)

watch(
	() => [settingsStore.enableSalesPersons, props.posProfile],
	([enabled, posProfile]) => {
		if (enabled && posProfile && salesPersons.value.length === 0 && !loadingSalesPersons.value) {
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

// Move the single existing payment to another method.
// Returns false when the switch is rejected (caller keeps the current entry).
function switchPaymentMethod(method) {
	const current = paymentEntries.value[0]
	let amt = current.amount || 0

	// Wallet target: cap at redeemable points. The entry being replaced no longer
	// counts against the balance, so use the raw wallet balance here.
	if (isWalletPaymentMethod(method.mode_of_payment)) {
		const walletAvailable = roundCurrency(walletInfo.value.wallet_balance || 0)
		if (walletAvailable <= 0) {
			showWarning(__("No redeemable points available"))
			return false
		}
		if (amt > walletAvailable) amt = walletAvailable
	}

	// Non-cash payments must match the invoice total exactly in exact amount mode
	// (drops any change the previous cash payment carried)
	let autoFilled = current.auto_filled === true
	if (isExactAmountModeActive.value && !isCashPaymentMethod(method)) {
		amt = roundCurrency(props.grandTotal)
		autoFilled = true
	}

	paymentEntries.value.splice(0, 1, {
		mode_of_payment: method.mode_of_payment,
		amount: roundCurrency(amt),
		type: method.type || __("Cash"),
		is_wallet_payment: isWalletPaymentMethod(method.mode_of_payment),
		auto_filled: autoFilled,
	})
	log.debug(
		"[PaymentDialog] Switched payment method:",
		current.mode_of_payment,
		"->",
		method.mode_of_payment,
	)
	return true
}

// Select payment method (tap action)
function selectPaymentMethod(method) {
	// Invoice already covered by a single method: tapping another one moves the
	// payment over instead of requiring the entry to be cleared first
	if (
		remainingAmount.value <= 0 &&
		paymentEntries.value.length === 1 &&
		!paymentEntries.value[0].is_customer_credit &&
		paymentEntries.value[0].mode_of_payment !== method.mode_of_payment
	) {
		if (!switchPaymentMethod(method)) return
	}

	lastSelectedMethod.value = method
	log.debug("[PaymentDialog] Selected payment method:", method.mode_of_payment)
	if (remainingAmount.value > 0) {
		const isCash = isCashPaymentMethod(method)
		const exactAmt = isCash ? Math.ceil(remainingAmount.value) : roundCurrency(remainingAmount.value)
		setNumpadValue(exactAmt)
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

// Split payment. With an amount typed in the field next to "Payment Method",
// tapping a method records just that amount with it and takes the same amount
// off the payments that were auto-filled from the total (One Page mode fills
// the default method with the whole total up front). Without an amount it is
// the usual tap: the whole remaining amount goes to the method.
function onPaymentMethodTap(method) {
	const amt = roundCurrency(Number.parseFloat(customAmount.value) || 0)
	if (amt <= 0) {
		quickAddPayment(method)
		return
	}

	const snapshot = paymentEntries.value.map((entry) => ({ ...entry }))
	const over = roundCurrency(totalPaid.value + amt - roundCurrency(props.grandTotal))
	if (over > 0) {
		applyPaymentReduction(paymentEntries.value, over, (entry) => entry.auto_filled === true)
		paymentEntries.value = paymentEntries.value.filter(
			(entry) => roundCurrency(entry.amount || 0) > 0,
		)
	}

	const countBefore = paymentEntries.value.length
	lastSelectedMethod.value = method
	addCustomPayment(method, amt)
	if (paymentEntries.value.length === countBefore) {
		// Rejected (wallet balance, exact-amount rules...): put the payments back
		paymentEntries.value = snapshot
	}
}

// Add payment for the full remaining amount on method click
function addPayment(method) {
	quickAddPayment(method)
}

// Adds the whole remaining amount for a method. Bound to a single tap on
// the method button - it used to require a long press.
function quickAddPayment(method) {
	if (remainingAmount.value <= 0) {
		// Nothing left to add — treat it as a method switch (no-op if not applicable)
		selectPaymentMethod(method)
		return
	}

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

		const maxAllowed = roundCurrency(props.grandTotal) - currentNonCashTotal

		if (maxAllowed <= 0) {
			showWarning(
				__("Cannot add more non-cash payments. Use cash for overpayment."),
			)
			return
		}

		// Quick add always commits the exact remaining amount
		amt = maxAllowed
	}

	// For mixed payments in exact amount mode, validate total doesn't exceed grand total
	if (
		isExactAmountModeActive.value &&
		hasNonCashPayment.value &&
		isCashPaymentMethod(method)
	) {
		const maxAllowed = roundCurrency(props.grandTotal) - totalPaid.value
		if (maxAllowed <= 0) {
			showInfo(__("Invoice fully paid. No additional payment needed."))
			return
		}
		// Quick add uses the exact remaining to complete the payment
		amt = maxAllowed
	}

	paymentEntries.value.push({
		mode_of_payment: method.mode_of_payment,
		amount: roundCurrency(amt),
		type: method.type || __("Cash"),
		is_wallet_payment: isWalletPaymentMethod(method.mode_of_payment),
		// Taken from the invoice total, not counted out by the cashier
		auto_filled: true,
	})
	log.debug("[PaymentDialog] Quick payment added:", method.mode_of_payment)

	// If this was a partial wallet payment, switch to another payment method
	if (isPartialWalletPayment) {
		nextTick(() => {
			switchToNextPaymentMethod(amt)
		})
	}
}

// Add custom amount for a method. `autoFilled` marks an amount that was taken
// from the invoice total (the Pay buttons) rather than typed on the numpad -
// only the former should follow the total when a discount is applied later.
function addCustomPayment(method, amount, autoFilled = false) {
	log.debug("[PaymentDialog] Add custom payment:", {
		method: method.mode_of_payment,
		amount: amount,
		currentEntries: paymentEntries.value.length,
	})

	let amt = Number.parseFloat(amount)
	if (!amt || amt <= 0) return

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
		const maxAllowed = roundCurrency(props.grandTotal - totalPaid.value)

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
		if (newTotal > roundCurrency(props.grandTotal)) {
			showWarning(
				__("Mixed payment cannot exceed invoice total. Limit: {0}", [
					formatCurrency(roundCurrency(props.grandTotal) - totalPaid.value),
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
		auto_filled: autoFilled,
	})

	log.debug("[PaymentDialog] Payment added, new entries:", paymentEntries.value)
	customAmount.value = ""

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
		auto_filled: true,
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

async function completePayment() {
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
		if (settingsStore.customerMobileCheck) {
			const mobileError = getMobileError(
				customerMobileQuery.value,
				props.isOffline ? customerSearchStore.allCustomers : [],
			)
			if (mobileError) return showWarning(mobileError)
		}
		if (settingsStore.customerBirthdayRequired) {
			const birthdayError = getBirthdayError(customerBirthDay.value, customerBirthMonth.value)
			if (birthdayError) return showWarning(birthdayError)
		}
		const birthday = joinBirthday(customerBirthDay.value, customerBirthMonth.value)
		isCreatingCustomer.value = true
		try {
			const trimmedName = customerNameQuery.value.trim()
			const mobile = customerMobileQuery.value.trim() || ""

			let newCust
			if (props.isOffline) {
				// Offline: queue a customer operation and cache the customer under a
				// temporary name. The queued invoice references this temp name; the
				// customer op syncs first and remaps invoices to the real name.
				const { op_id } = await enqueueOperation("customer", {
					customer_name: trimmedName,
					mobile_no: mobile,
					custom_birthday: birthday,
					customer_type: "Individual",
					customer_group: "أفراد",
					territory: "All Territories",
				})
				const localName = `OFFLINE-CUST-${op_id}`
				newCust = {
					name: localName,
					customer_name: trimmedName,
					mobile_no: mobile,
					custom_birthday: birthday,
					customer_type: "Individual",
					customer_group: "أفراد",
					territory: "All Territories",
					offline_created: true,
					_op_id: op_id,
				}
				await customerSearchStore.addCustomerToCache(newCust)
				log.debug("[PaymentDialog] Offline customer queued + cached:", newCust)
			} else {
				newCust = await call("frappe.client.insert", {
					...mobileCheckParams(settingsStore.customerMobileCheck),
					doc: {
						doctype: "Customer",
						customer_name: trimmedName,
						customer_type: "Individual",
						customer_group: "أفراد",
						territory: "All Territories",
						mobile_no: mobile,
						...(birthday ? { custom_birthday: birthday } : {}),
					},
				})
				log.debug("[PaymentDialog] New customer created:", newCust)
			}
			resolvedCustomer = newCust
			selectedCustomer.value = newCust
		} catch (err) {
			log.error("[PaymentDialog] Failed to create customer:", err)
			const reason = parseError(err).message || "Unknown error"
			showWarning(
				settingsStore.customerMobileCheck
					? `تعذر حفظ العميل: ${reason}`
					: __("Failed to create customer: {0}", [reason]),
			)
			isCreatingCustomer.value = false
			return
		} finally {
			isCreatingCustomer.value = false
		}
	}

	// Calculate if this is a partial payment (considering write-off)
	const effectivePaid = totalPaid.value + writeOffAmount.value
	const isPartial = effectivePaid < props.grandTotal

	const paymentData = {
		payments: paymentEntries.value,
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
	}

	log.debug("[PaymentDialog] Emitting payment-completed:", paymentData)

	emit("payment-completed", paymentData)

	// Inline (One Page) mode has no dialog to close; the section resets itself
	// once the parent clears the cart.
	if (!props.inline) {
		show.value = false
	}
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

// Remove all payment entries for a given method (X button on a payment chip)
function removePaymentMethod(methodName) {
	paymentEntries.value = paymentEntries.value.filter(
		(entry) => entry.mode_of_payment !== methodName,
	)
	if (lastSelectedMethod.value?.mode_of_payment === methodName) {
		lastSelectedMethod.value = null
	}
	log.debug("[PaymentDialog] Removed payment method:", methodName)
}

// ===========================================
// Multiple Payment
// One popup to pay the invoice part with one method and part with another
// (part card, part cash): the cashier types how much goes on each, and the
// amounts replace whatever payment was there. Each becomes its own row in
// the invoice's payments table.
// ===========================================

// The regular tenders. Wallet points are capped by the customer's balance
// and Customer Credit by their credit, so neither fits a "type how much goes
// on each" split.
const splitPaymentMethods = computed(() =>
	filteredPaymentMethods.value.filter(
		(method) => !isWalletPaymentMethod(method.mode_of_payment),
	),
)

const splitTotal = computed(() => roundCurrency(props.grandTotal))

function parseSplitAmount(value) {
	const amount = Number.parseFloat(value)
	return Number.isFinite(amount) ? roundCurrency(amount) : 0
}

const splitHasNegative = computed(() =>
	splitPaymentMethods.value.some(
		(method) => parseSplitAmount(splitAmounts.value[method.mode_of_payment]) < 0,
	),
)

// Positive: still to be placed on a method. Negative: typed more than the total.
const splitDifference = computed(() => {
	const entered = splitPaymentMethods.value.reduce(
		(sum, method) => sum + parseSplitAmount(splitAmounts.value[method.mode_of_payment]),
		0,
	)
	return roundCurrency(splitTotal.value - entered)
})

// The amounts must cover the total exactly: a card cannot give change, and
// a split that falls short would leave the invoice part unpaid.
const canConfirmSplit = computed(
	() => splitTotal.value > 0 && !splitHasNegative.value && splitDifference.value === 0,
)

// Highlights the button while the invoice is paid with more than one method
const isSplitPaymentApplied = computed(() => {
	const modes = new Set(
		paymentEntries.value
			.filter((entry) => !entry.is_customer_credit && (entry.amount || 0) > 0)
			.map((entry) => entry.mode_of_payment),
	)
	return modes.size > 1
})

const splitInputRefs = {}
function setSplitInputRef(mode, el) {
	if (el) splitInputRefs[mode] = el
	else delete splitInputRefs[mode]
}

function openSplitPayment() {
	if (splitPaymentMethods.value.length < 2 || splitTotal.value <= 0) return

	// Start from what is already on each method, so re-opening the popup edits
	// the current split. In One Page mode that is the whole total on the
	// default method: typing the card part then leaves the rest on cash.
	const amounts = {}
	for (const method of splitPaymentMethods.value) {
		const current = roundCurrency(getMethodTotal(method.mode_of_payment))
		amounts[method.mode_of_payment] = current > 0 ? current : ""
	}
	splitAmounts.value = amounts
	showSplitPayment.value = true

	// The usual case is "this much on the card, the rest in cash", so put the
	// cursor on the first non-cash method once the popup has rendered
	const focusMethod =
		splitPaymentMethods.value.find((method) => !isCashPaymentMethod(method)) ||
		splitPaymentMethods.value[0]
	nextTick(() => {
		setTimeout(() => splitInputRefs[focusMethod.mode_of_payment]?.focus(), 50)
	})
}

// With two methods, typing one amount fills the other with what is left of
// the total. With more, the remainder is shown and the cashier places it.
function onSplitAmountInput(mode, value) {
	splitAmounts.value[mode] = value

	const methods = splitPaymentMethods.value
	if (methods.length !== 2) return

	const other = methods.find((method) => method.mode_of_payment !== mode)
	const rest = roundCurrency(splitTotal.value - parseSplitAmount(value))
	splitAmounts.value[other.mode_of_payment] = rest > 0 ? rest : 0
}

function confirmSplitPayment() {
	if (!canConfirmSplit.value) return

	const entries = []
	for (const method of splitPaymentMethods.value) {
		const amount = parseSplitAmount(splitAmounts.value[method.mode_of_payment])
		if (amount <= 0) continue
		entries.push({
			mode_of_payment: method.mode_of_payment,
			amount,
			type: method.type || __("Cash"),
			is_wallet_payment: false,
			// Typed by the cashier, not taken from the total: if a discount is
			// applied afterwards it comes off the card part, and the cash
			// handed over stays put (see isReducibleEntry)
			auto_filled: false,
		})
	}

	// Set directly rather than through addCustomPayment: in exact amount mode
	// that refuses a card amount below the remaining total, which is exactly
	// what a split needs to record first
	paymentEntries.value = entries
	lastSelectedMethod.value = null
	customAmount.value = ""
	numpadClear()
	showSplitPayment.value = false
	log.debug("[PaymentDialog] Multiple payment applied:", entries)
}

// Additional discount handlers
function setAdditionalDiscountType(type) {
	if (additionalDiscountType.value === type) return
	additionalDiscountType.value = type
	// Start the new type from zero so the cashier never keeps a discount they
	// did not enter in this mode.
	localAdditionalDiscount.value = 0
	localAdditionalDiscountAmount.value = 0
	emit("update-additional-discount", 0)
}

function handleAdditionalDiscountChange() {
	const maxPct = settingsStore.maxDiscountAllowed

	if (additionalDiscountType.value === "amount") {
		let amount = roundCurrency(Number(localAdditionalDiscountAmount.value) || 0)
		if (amount < 0) amount = 0
		// The amount may not exceed max_discount_allowed % of the discount base
		if (maxPct > 0) {
			const maxAmount = roundCurrency((discountBase.value * maxPct) / 100)
			if (amount > maxAmount) {
				amount = maxAmount
				showWarning(
					__("Maximum allowed discount is {0}% ({1})", [maxPct, formatCurrency(maxAmount)]),
				)
			}
		}
		if (amount > discountBase.value) {
			amount = roundCurrency(discountBase.value)
		}
		localAdditionalDiscountAmount.value = amount
		emit("update-additional-discount", amount)
		return
	}

	let discountValue = localAdditionalDiscount.value

	// Clamp to max allowed
	if (maxPct > 0 && discountValue > maxPct) {
		localAdditionalDiscount.value = maxPct
		discountValue = maxPct
		showWarning(
			__("Maximum allowed discount is {0}%", [maxPct]),
		)
	}

	if (discountValue > 100) {
		localAdditionalDiscount.value = 100
		discountValue = 100
	}

	if (discountValue < 0) {
		localAdditionalDiscount.value = 0
		discountValue = 0
	}

	const discountAmount = roundCurrency((discountBase.value * discountValue) / 100)
	emit("update-additional-discount", discountAmount)
}
</script>
