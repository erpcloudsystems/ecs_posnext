<template>
	<Dialog
		v-model="showDialog"
		:options="{ title: __('Create Return Invoice'), size: '5xl' }"
	>
		<template #body-content>
			<div class="flex flex-col gap-4">
				<!-- Offline Mode Warning -->
				<div v-if="isOffline" class="bg-amber-50 border border-amber-200 rounded-lg p-4 flex items-start gap-3">
					<div class="flex-shrink-0 w-10 h-10 rounded-full bg-amber-100 flex items-center justify-center">
						<FeatherIcon name="wifi-off" class="w-5 h-5 text-amber-600" />
					</div>
					<div class="flex-1 min-w-0 text-start">
						<h4 class="text-sm font-bold text-amber-900">{{ __('Offline Mode') }}</h4>
						<p class="text-xs text-amber-700 mt-1">
							{{ __('Return invoices cannot be processed while offline. Please connect to the internet to search for invoices and create returns.') }}
						</p>
					</div>
				</div>

				<!-- Recent Invoices List -->
				<div>
					<label class="block text-sm text-start font-medium text-gray-700 mb-3">
						{{ __('Select Invoice to Return') }}
					</label>

					<!-- Smart Search Input with Autocomplete -->
					<div class="mb-3 flex gap-2">
						<div class="flex-1 relative">
							<div class="relative">
								<FeatherIcon name="search" class="absolute start-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400 pointer-events-none" />
								<input
									ref="invoiceSearchInput"
									v-model="invoiceListFilter"
									type="text"
									:placeholder="isOffline ? __('Search unavailable offline') : __('Search by invoice, customer, or mobile...')"
									:disabled="isOffline"
									:class="[
										'w-full ps-10 pe-10 py-2 border rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500',
										isOffline ? 'bg-gray-100 border-gray-200 text-gray-400 cursor-not-allowed' : 'border-gray-300'
									]"
									@input="onSearchInput"
									@keydown.down.prevent="navigateSuggestion(1)"
									@keydown.up.prevent="navigateSuggestion(-1)"
									@keydown.enter.prevent="selectSuggestionOrSearch"
									@keydown.escape="closeSuggestions"
									@focus="showSuggestionsOnFocus"
									@blur="onSearchBlur"
									autocomplete="off"
								/>
								<button
									v-if="invoiceListFilter"
									@mousedown.prevent="clearSearch"
									class="absolute end-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
								>
									<FeatherIcon name="x" class="w-4 h-4" />
								</button>
							</div>

							<!-- Autocomplete Suggestions Dropdown -->
							<div
								v-if="showSuggestions && (searchSuggestions.length > 0 || searchInvoiceByNumberResource.loading)"
								class="absolute z-50 w-full mt-1 bg-white border border-gray-200 rounded-lg shadow-lg max-h-64 overflow-y-auto"
							>
								<!-- Loading indicator for server search -->
								<div v-if="searchInvoiceByNumberResource.loading" class="px-3 py-2 flex items-center gap-2 text-blue-600 bg-blue-50">
									<FeatherIcon name="loader" class="w-4 h-4 animate-spin" />
									<span class="text-sm font-medium">{{ __('Searching database...') }}</span>
								</div>
								<!-- Suggestion list -->
								<div
									v-for="(suggestion, index) in searchSuggestions"
									:key="suggestion.name"
									@mousedown.prevent="selectSuggestion(suggestion)"
									:class="[
										'px-3 py-2 cursor-pointer transition-colors border-b border-gray-100 last:border-b-0',
										index === selectedSuggestionIndex ? 'bg-blue-50' : 'hover:bg-gray-50'
									]"
								>
									<div class="flex items-center justify-between">
										<div class="flex-1 min-w-0">
											<div class="flex items-center gap-2">
												<span class="text-sm font-medium text-gray-900" v-html="highlightSearchMatch(suggestion.name, invoiceListFilter)"></span>
												<span :class="['px-1.5 py-0.5 text-xs font-medium rounded', getInvoiceStatusColor(suggestion)]">
													{{ __(suggestion.status) }}
												</span>
											</div>
											<p class="text-xs text-gray-500 truncate">
												<span v-html="highlightSearchMatch(suggestion.customer_name, invoiceListFilter)"></span>
												<span v-if="suggestion.contact_mobile" class="text-gray-400"> • <span v-html="highlightSearchMatch(suggestion.contact_mobile, invoiceListFilter)"></span></span>
											</p>
										</div>
										<div class="text-end ms-2">
											<p class="text-sm font-medium text-gray-900">{{ formatCurrency(suggestion.grand_total) }}</p>
											<p class="text-xs text-gray-400">{{ formatDate(suggestion.posting_date) }}</p>
										</div>
									</div>
								</div>
							</div>
						</div>
						<Button
							variant="subtle"
							@click="loadInvoicesResource.reload()"
							:loading="loadInvoicesResource.loading"
							:disabled="isOffline"
							:title="isOffline ? __('Refresh unavailable offline') : __('Refresh')"
						>
							<FeatherIcon name="refresh-cw" class="w-4 h-4" />
						</Button>
					</div>

					<!-- Loading State - Skeleton Loader -->
					<div v-if="loadInvoicesResource.loading" class="flex flex-col gap-2 pe-2">
						<div v-for="i in 4" :key="i" class="skeleton-card bg-white border border-gray-200 rounded-lg p-3">
							<div class="flex items-start gap-3">
								<!-- Avatar skeleton -->
								<div class="skeleton-pulse w-10 h-10 rounded-full bg-gray-200 flex-shrink-0"></div>
								<!-- Content skeleton -->
								<div class="flex-1 min-w-0">
									<div class="flex items-center gap-2 mb-2">
										<div class="skeleton-pulse h-4 w-32 bg-gray-200 rounded"></div>
										<div class="skeleton-pulse h-5 w-16 bg-gray-200 rounded-full"></div>
									</div>
									<div class="skeleton-pulse h-3 w-24 bg-gray-200 rounded mb-1"></div>
									<div class="skeleton-pulse h-3 w-20 bg-gray-200 rounded"></div>
								</div>
								<!-- Amount skeleton -->
								<div class="skeleton-pulse h-5 w-16 bg-gray-200 rounded flex-shrink-0"></div>
							</div>
						</div>
					</div>

					<!-- Invoice List -->
					<div v-else class="max-h-96 overflow-y-auto flex flex-col gap-2 pe-2">
						<div
							v-for="invoice in filteredInvoiceList"
							:key="invoice.name"
							@click="openReturnModal(invoice)"
							class="bg-white border border-gray-200 rounded-lg p-3 hover:border-blue-400 hover:bg-blue-50/30 cursor-pointer transition-all"
						>
							<div class="flex items-start justify-between gap-3">
								<!-- Invoice Info (Start Side) -->
								<div class="flex-1 min-w-0">
									<div class="flex items-center gap-2 flex-wrap">
										<h4 class="text-sm font-bold text-gray-900">{{ invoice.name }}</h4>
										<span :class="['px-2 py-0.5 text-xs font-semibold rounded-full whitespace-nowrap', getInvoiceStatusColor(invoice)]">
											{{ __(invoice.status) }}
										</span>
									</div>
									<p class="text-xs text-gray-600 mt-1 text-start">
										{{ invoice.customer_name }}
										<span v-if="invoice.contact_mobile" class="text-gray-400"> • {{ invoice.contact_mobile }}</span>
									</p>
									<p class="text-xs text-gray-500 text-start">{{ formatDate(invoice.posting_date) }}</p>
								</div>
								<!-- Amount (End Side) -->
								<div class="text-end flex-shrink-0">
									<p class="text-sm font-bold text-gray-900">{{ formatCurrency(invoice.grand_total) }}</p>
								</div>
							</div>
						</div>
						<!-- Searching Indicator -->
						<div v-if="searchInvoiceByNumberResource.loading && filteredInvoiceList.length === 0" class="text-center py-12">
							<div class="w-16 h-16 bg-blue-50 rounded-full flex items-center justify-center mx-auto mb-4">
								<FeatherIcon name="loader" class="w-8 h-8 text-blue-500 animate-spin" />
							</div>
							<p class="text-sm font-medium text-gray-900 mb-1">{{ __('Searching...') }}</p>
							<p class="text-xs text-gray-500">{{ __('Looking for invoice in database') }}</p>
						</div>
						<!-- Enhanced Empty State -->
						<div v-else-if="!loadInvoicesResource.loading && filteredInvoiceList.length === 0" class="text-center py-12">
							<!-- Offline Empty State -->
							<template v-if="isOffline">
								<div class="w-16 h-16 bg-amber-100 rounded-full flex items-center justify-center mx-auto mb-4">
									<FeatherIcon name="wifi-off" class="w-8 h-8 text-amber-500" />
								</div>
								<p class="text-sm font-medium text-gray-900 mb-1 text-center">{{ __('No connection') }}</p>
								<p class="text-xs text-gray-500 text-center">{{ __('Connect to the internet to load invoices') }}</p>
							</template>
							<!-- Online Empty State -->
							<template v-else>
								<div class="w-16 h-16 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
									<FeatherIcon name="file-text" class="w-8 h-8 text-gray-400" />
								</div>
								<p class="text-sm font-medium text-gray-900 mb-1 text-center">{{ __('No invoices found') }}</p>
								<p class="text-xs text-gray-500 text-center">{{ __('Try a different search term or check the invoice number') }}</p>
							</template>
						</div>
					</div>
				</div>
			</div>
		</template>
		<template #actions>
			<Button variant="subtle" @click="showDialog = false">
				{{ __('Close') }}
			</Button>
		</template>
	</Dialog>

	<!-- Return Process Modal -->
	<Dialog
		v-model="returnModal.visible"
		:options="{ title: __('Process Return'), size: '5xl' }"
	>
		<template #body-content>
			<div class="flex flex-col gap-4">
				<!-- Invoice Details -->
				<div v-if="originalInvoice" class="bg-gradient-to-r from-blue-50 to-indigo-50 rounded-xl p-4 sm:p-5 border border-blue-100 shadow-sm">
					<!-- Mobile Layout -->
					<div class="sm:hidden flex flex-col gap-3">
						<div class="flex items-start gap-2">
							<FeatherIcon name="file-text" class="w-5 h-5 text-blue-600 flex-shrink-0 mt-0.5" />
							<div class="flex-1 min-w-0">
								<h3 class="text-base font-bold text-gray-900">
									{{ originalInvoice.name }}
								</h3>
								<span :class="['inline-block mt-1 px-2 py-0.5 text-xs font-semibold rounded-full', getInvoiceStatusColor(originalInvoice)]">
									{{ __(originalInvoice.status) }}
								</span>
							</div>
						</div>
						<div class="flex flex-col gap-2">
							<div class="text-start">
								<p class="text-xs text-gray-500">{{ __('Customer') }}</p>
								<p class="text-sm font-semibold text-gray-900">{{ originalInvoice.customer_name }}</p>
							</div>
							<div class="flex items-center justify-between">
								<div class="text-start">
									<p class="text-xs text-gray-500">{{ __('Date') }}</p>
									<p class="text-sm font-semibold text-gray-900">{{ formatDate(originalInvoice.posting_date) }}</p>
								</div>
								<div class="text-end">
									<p class="text-xs text-gray-500 mb-1">{{ __('Total') }}</p>
									<p class="text-xl font-bold text-gray-900">
										{{ formatCurrency(originalInvoice.grand_total) }}
									</p>
								</div>
							</div>
						</div>
					</div>

					<!-- Desktop Layout -->
					<div class="hidden sm:flex items-start justify-between">
						<div class="flex-1">
							<div class="flex items-center gap-2">
								<FeatherIcon name="file-text" class="w-5 h-5 text-blue-600" />
								<h3 class="text-base font-bold text-gray-900">
									{{ originalInvoice.name }}
								</h3>
								<span :class="['px-2 py-0.5 text-xs font-semibold rounded-full', getInvoiceStatusColor(originalInvoice)]">
									{{ __(originalInvoice.status) }}
								</span>
							</div>
							<div class="mt-3 grid grid-cols-2 gap-6">
								<div class="text-start">
									<p class="text-xs text-gray-500 mb-1">{{ __('Customer') }}</p>
									<p class="text-sm font-semibold text-gray-900">{{ originalInvoice.customer_name }}</p>
								</div>
								<div class="text-start">
									<p class="text-xs text-gray-500 mb-1">{{ __('Date') }}</p>
									<p class="text-sm font-semibold text-gray-900">{{ formatDate(originalInvoice.posting_date) }}</p>
								</div>
							</div>
						</div>
						<div class="text-end ms-4">
							<p class="text-xs text-gray-500 mb-1">{{ __('Total Amount') }}</p>
							<p class="text-2xl font-bold text-gray-900">
								{{ formatCurrency(originalInvoice.grand_total) }}
							</p>
						</div>
					</div>
				</div>

				<!-- The order and its additions: each one is returned on its own invoice -->
				<div v-if="chainInvoices.length" class="mb-4">
					<p class="text-sm font-medium text-gray-700 mb-2 text-start">{{ __('This order has additions. Choose the invoice to return:') }}</p>
					<div class="flex flex-wrap gap-2">
						<button v-for="inv in chainInvoices" :key="inv.name" type="button" :disabled="inv.fully_returned" @click="switchChainInvoice(inv.name)" class="px-3 py-2 rounded-lg border text-sm font-semibold" :class="inv.fully_returned ? 'bg-gray-100 text-gray-400 line-through border-gray-200 cursor-not-allowed' : 'bg-white text-gray-800 border-gray-300 hover:bg-gray-50'" :style="preparedReturnDoc?.return_against === inv.name ? 'background-color: #2563eb; color: #ffffff; border-color: #2563eb' : ''">
							{{ inv.custom_number_order || inv.name }}
							<span class="font-normal">({{ inv.is_addition ? __('Addition') : __('Original') }} - {{ formatCurrency(inv.grand_total) }})</span>
						</button>
					</div>
				</div>
				<!-- Return Items -->
				<div v-if="originalInvoice">
					<div class="flex flex-col sm:flex-row sm:items-center sm:justify-between mb-3 gap-2">
						<label class="text-sm font-medium text-gray-700 text-start">
							{{ __('Select Items to Return') }}
						</label>
						<div class="flex gap-2 self-end sm:self-auto">
							<Button size="sm" variant="subtle" @click="selectAllFilteredItems">
								<span class="text-xs whitespace-nowrap">{{ __('Select All') }}</span>
							</Button>
							<Button size="sm" variant="subtle" @click="deselectAllItems">
								<span class="text-xs whitespace-nowrap">{{ __('Clear All') }}</span>
							</Button>
						</div>
					</div>

					<!-- Search bar for items (shown when more than 7 items) -->
					<div v-if="returnItems.length > 7" class="mb-3 relative">
						<input
							v-model="itemSearchFilter"
							type="text"
							:placeholder="__('Search items by name or code...')"
							class="w-full px-4 py-2.5 ps-10 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
						/>
						<FeatherIcon name="search" class="absolute start-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
					</div>

					<div class="flex flex-col gap-2 max-h-96 overflow-y-auto pe-2">
						<div
							v-for="(item, index) in filteredReturnItems"
							:key="index"
							@click="toggleItemSelection(item)"
							:class="[
								'bg-white border rounded-lg p-3 transition-all duration-200 cursor-pointer',
								item.selected
									? 'border-blue-400 shadow-md bg-blue-50/30'
									: 'border-gray-200 hover:border-gray-300 hover:shadow-sm'
							]"
						>
							<!-- Desktop Layout -->
							<div class="hidden sm:flex items-center gap-3">
								<!-- Checkbox -->
								<input
									type="checkbox"
									v-model="item.selected"
									@click.stop
									class="h-4 w-4 text-blue-600 rounded focus:ring-2 focus:ring-blue-500 cursor-pointer"
								/>

								<!-- Item Info -->
								<div class="flex-1 min-w-0 text-start">
									<h4 class="text-sm font-bold text-gray-900 truncate">
										{{ item.item_name }}
									</h4>
									<p class="text-xs text-gray-500 mt-0.5">
										{{ item.item_code }}
									</p>
									<p v-if="item.already_returned > 0" class="text-xs text-amber-600 mt-0.5">
										{{ __('⚠️ {0} already returned', [item.already_returned]) }}
									</p>
								</div>

								<!-- Quantity Controls -->
								<div class="flex items-center gap-2 bg-gray-50 rounded-lg px-3 py-1.5 border border-gray-200" @click.stop>
									<span class="text-xs font-medium text-gray-600">{{ __('Return Qty:') }}</span>
									<div class="flex items-center gap-1.5">
										<button
											type="button"
											@click.stop="decrementReturnQuantity(item)"
											:disabled="!item.selected || item.return_qty <= 1"
											class="flex-shrink-0 w-8 h-8 rounded-lg bg-gray-100 hover:bg-gray-200 active:bg-gray-300 text-gray-700 font-bold text-lg transition-colors flex items-center justify-center border border-gray-300 disabled:opacity-50 disabled:cursor-not-allowed"
										>−</button>
										<input
											v-model.number="item.return_qty"
											:max="item.quantity"
											:disabled="!item.selected"
											type="number"
											min="1"
											step="1"
											@change="normalizeItemQuantity(item)"
											@blur="normalizeItemQuantity(item)"
											class="w-12 px-1 py-1 border border-gray-300 rounded-lg text-sm text-center font-bold focus:ring-2 focus:ring-blue-500 focus:border-blue-500 [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
										/>
										<button
											type="button"
											@click.stop="incrementReturnQuantity(item)"
											:disabled="!item.selected || item.return_qty >= item.quantity"
											class="flex-shrink-0 w-8 h-8 rounded-lg bg-gray-100 hover:bg-gray-200 active:bg-gray-300 text-gray-700 font-bold text-lg transition-colors flex items-center justify-center border border-gray-300 disabled:opacity-50 disabled:cursor-not-allowed"
										>+</button>
									</div>
									<span class="text-xs font-semibold text-gray-700">{{ __('of {0}', [item.quantity], "item qty") }}</span>
								</div>

								<!-- Rate & Amount -->
								<div class="text-center min-w-[100px]">
									<p class="text-sm font-bold text-gray-900">
										{{ formatCurrency((item.rate_with_tax || item.rate) * item.return_qty) }}
									</p>
									<p class="text-xs text-gray-500 mt-0.5 flex items-center gap-1 flex-wrap justify-center">
										<span>@ {{ formatCurrency(item.price_list_rate || item.rate) }}/{{ item.uom }}</span>
										<span v-if="item.discount_per_unit > 0" class="inline-flex items-center px-1 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-700">−{{ formatCurrency(item.discount_per_unit) }}</span>
										<span v-if="item.tax_per_unit > 0 && item.tax_included_in_rate" class="inline-flex items-center px-1 py-0.5 rounded-full text-xs font-medium bg-orange-100 text-orange-700">{{ __('incl. {0} tax', [formatCurrency(item.tax_per_unit)]) }}</span>
										<span v-else-if="item.tax_per_unit > 0" class="inline-flex items-center px-1 py-0.5 rounded-full text-xs font-medium bg-orange-100 text-orange-700">+{{ formatCurrency(item.tax_per_unit) }}</span>
									</p>
								</div>
							</div>

							<!-- Mobile Layout -->
							<div class="sm:hidden flex flex-col gap-3">
								<!-- Item Header with Checkbox and Name -->
								<div class="flex items-start gap-3">
									<input
										type="checkbox"
										v-model="item.selected"
										@click.stop
										class="h-5 w-5 mt-1 text-blue-600 rounded-md focus:ring-2 focus:ring-blue-500 cursor-pointer flex-shrink-0"
									/>
									<div class="flex-1 min-w-0 text-start">
										<h4 class="text-sm font-semibold text-gray-900 leading-tight">
											{{ item.item_name }}
										</h4>
										<p class="text-xs text-gray-500 mt-1">
											{{ item.item_code }}
										</p>
										<p v-if="item.already_returned > 0" class="text-xs text-amber-600 mt-1">
											{{ __('⚠️ {0} already returned', [item.already_returned]) }}
										</p>
									</div>
								</div>

								<!-- Quantity Controls -->
								<div class="flex flex-col gap-2" @click.stop>
									<div class="flex items-center justify-between">
										<span class="text-xs font-medium text-gray-600 text-start">{{ __('Return Qty:') }}</span>
										<span class="text-xs text-gray-500 text-end">{{ __('of {0}', [item.quantity], "item qty") }}</span>
									</div>
									<div class="flex items-center gap-2">
										<button
											@click.stop="decrementReturnQuantity(item)"
											:disabled="!item.selected || item.return_qty <= 1"
											class="flex-1 h-10 rounded-lg bg-white border-2 border-gray-300 flex items-center justify-center text-gray-700 active:bg-gray-100 disabled:opacity-30 disabled:cursor-not-allowed font-bold text-xl"
										>
											−
										</button>
										<input
											v-model.number="item.return_qty"
											:max="item.quantity"
											:disabled="!item.selected"
											type="number"
											min="1"
											step="1"
											@change="normalizeItemQuantity(item)"
											@blur="normalizeItemQuantity(item)"
											class="w-16 h-10 px-2 border-2 border-gray-300 rounded-lg text-lg text-center font-bold focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
										/>
										<button
											@click.stop="incrementReturnQuantity(item)"
											:disabled="!item.selected || item.return_qty >= item.quantity"
											class="flex-1 h-10 rounded-lg bg-white border-2 border-gray-300 flex items-center justify-center text-gray-700 active:bg-gray-100 disabled:opacity-30 disabled:cursor-not-allowed font-bold text-xl"
										>
											+
										</button>
									</div>
								</div>

								<!-- Price -->
								<div class="flex items-center justify-between px-1 pt-2 border-t border-gray-100">
									<span class="text-xs text-gray-600 text-start">{{ __('Amount:') }}</span>
									<div class="text-end">
										<p class="text-base font-bold text-gray-900">
											{{ formatCurrency((item.rate_with_tax || item.rate) * item.return_qty) }}
										</p>
										<p class="text-xs text-gray-500 flex items-center gap-1 flex-wrap justify-end">
											<span>@ {{ formatCurrency(item.price_list_rate || item.rate) }}/{{ item.uom }}</span>
											<span v-if="item.discount_per_unit > 0" class="inline-flex items-center px-1 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-700">−{{ formatCurrency(item.discount_per_unit) }}</span>
											<span v-if="item.tax_per_unit > 0 && item.tax_included_in_rate" class="inline-flex items-center px-1 py-0.5 rounded-full text-xs font-medium bg-orange-100 text-orange-700">{{ __('incl. {0} tax', [formatCurrency(item.tax_per_unit)]) }}</span>
											<span v-else-if="item.tax_per_unit > 0" class="inline-flex items-center px-1 py-0.5 rounded-full text-xs font-medium bg-orange-100 text-orange-700">+{{ formatCurrency(item.tax_per_unit) }}</span>
										</p>
									</div>
								</div>
							</div>
						</div>
					</div>
					<p v-if="returnItems.length === 0" class="text-center py-8 text-gray-500">
						{{ __('No items available for return') }}
					</p>
				</div>

				<!-- Payment Methods Selection -->
				<div v-if="selectedItems.length > 0">
					<!-- Credit Sale Return Notice -->
					<div v-if="isOriginalCreditSale" class="bg-amber-50 rounded-xl p-4 border border-amber-200 mb-4 text-start">
						<h4 class="text-sm font-bold text-amber-900 mb-1">{{ __('Credit Sale Return') }}</h4>
						<p class="text-xs text-amber-800">
							{{ __('This invoice was paid on account (credit sale). The return will reverse the accounts receivable balance. No cash refund will be processed.') }}
						</p>
					</div>

					<!-- Delivery fee nobody paid: cancelled with the return, nothing to choose -->
					<div v-if="feeNotCollected" class="bg-amber-50 rounded-xl p-4 border border-amber-200 mb-4">
						<p class="text-sm font-bold text-amber-900">
							{{ __('The delivery fee was not paid. It is cancelled when the whole order is returned.') }}
							({{ formatCurrency(deliveryFee.amount) }})
						</p>
					</div>

					<!-- Delivery fee: refunded only when the user chooses to -->
					<div v-if="canRefundDeliveryFee" class="bg-amber-50 rounded-xl p-4 border border-amber-200 mb-4">
						<label class="flex items-start gap-3 cursor-pointer">
							<input
								type="checkbox"
								v-model="refundDeliveryFee"
								class="mt-0.5 w-5 h-5 rounded border-amber-300 text-amber-600 focus:ring-amber-500 cursor-pointer"
							/>
							<div class="flex-1 text-start">
								<span class="text-sm font-bold text-amber-900">
									{{ __('Refund delivery fee') }} ({{ formatCurrency(deliveryFee.amount) }})
								</span>
								<p class="text-xs text-amber-700 mt-1">
									{{ __('Not ticked: the delivery fee is kept and only the items are returned and refunded.') }}
								</p>
							</div>
						</label>
					</div>

					<!-- Add to Customer Credit Option (only for non-credit sales) -->
					<div v-if="!isOriginalCreditSale" class="bg-emerald-50 rounded-xl p-4 border border-emerald-200 mb-4">
						<label class="flex items-start gap-3 cursor-pointer">
							<input
								type="checkbox"
								v-model="addToCustomerCredit"
								class="mt-0.5 w-5 h-5 rounded border-emerald-300 text-emerald-600 focus:ring-emerald-500 cursor-pointer"
							/>
							<div class="flex-1 text-start">
								<span class="text-sm font-bold text-emerald-900">{{ __('Add to Customer Credit Balance') }}</span>
								<p class="text-xs text-emerald-700 mt-1">
									{{ __('Instead of cash refund, add the return amount to customer credit balance for future purchases.') }}
								</p>
							</div>
						</label>
					</div>

					<!-- Customer Credit Confirmation Notice -->
					<div v-if="addToCustomerCredit && !isOriginalCreditSale" class="bg-emerald-100 rounded-xl p-4 border border-emerald-300 mb-4 text-start">
						<div class="flex items-center gap-2 mb-2">
							<FeatherIcon name="credit-card" class="w-5 h-5 text-emerald-600" />
							<h4 class="text-sm font-bold text-emerald-900">{{ __('Credit Balance') }}</h4>
						</div>
						<p class="text-xs text-emerald-800 mb-2">
							{{ __('The return amount will be added to the customer credit balance. No cash refund will be given.') }}
						</p>
						<div class="flex justify-between items-center text-sm">
							<span class="text-emerald-700">{{ __('Amount to Credit:') }}</span>
							<span class="font-bold text-emerald-900">{{ formatCurrency(returnTotal) }}</span>
						</div>
					</div>

					<!-- Partially Paid Invoice Notice -->
					<div v-if="isPartiallyPaid && !isOriginalCreditSale && !addToCustomerCredit" class="bg-blue-50 rounded-xl p-4 border border-blue-200 mb-4 text-start">
						<h4 class="text-sm font-bold text-blue-900 mb-1">{{ __('Partially Paid Invoice') }}</h4>
						<p class="text-xs text-blue-800 mb-2">
							{{ __('This invoice was partially paid. The refund will be split proportionally.') }}
						</p>
						<div class="flex flex-col gap-1 text-xs">
							<div class="flex justify-between items-center">
								<span class="text-blue-700">{{ __('Cash Refund:') }}</span>
								<span class="font-bold text-blue-900">{{ formatCurrency(maxRefundableAmount) }}</span>
							</div>
							<div v-if="creditAdjustmentAmount > 0" class="flex justify-between items-center">
								<span class="text-blue-700">{{ __('Credit Adjustment:') }}</span>
								<span class="font-bold text-blue-900">{{ formatCurrency(creditAdjustmentAmount) }}</span>
							</div>
						</div>
					</div>

					<!-- Regular Payment Methods (only for non-credit sales and not adding to customer credit) -->
					<div v-if="!isOriginalCreditSale && !addToCustomerCredit">
						<div class="flex flex-col sm:flex-row sm:items-center sm:justify-between mb-3 gap-2">
							<label class="text-sm font-medium text-gray-700 text-start">
								{{ __('Refund Payment Methods') }}
							</label>
							<Button size="sm" variant="subtle" @click="addPaymentRow" class="self-end sm:self-auto">
								<span class="text-xs">{{ __('+ Add Payment') }}</span>
							</Button>
						</div>

						<div class="flex flex-col gap-3">
							<div
								v-for="(payment, index) in refundPayments"
								:key="index"
								class="bg-white border border-gray-200 rounded-xl p-3 shadow-sm"
							>
								<!-- Desktop: Single Row | Mobile: Two Rows -->
								<div class="flex flex-col sm:flex-row sm:items-center gap-3">
									<!-- Payment Method -->
									<div class="flex items-center gap-2 flex-1">
										<div class="flex-shrink-0 w-10 h-10 rounded-lg bg-gradient-to-br from-blue-50 to-indigo-100 flex items-center justify-center text-xl border border-blue-200">
											{{ payment.mode_of_payment ? getPaymentIcon(payment.mode_of_payment) : '💰' }}
										</div>
										<select
											v-model="payment.mode_of_payment"
											:style="paymentSelectStyle"
											class="payment-select flex-1 py-2.5 border border-gray-300 rounded-lg text-sm font-medium focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 bg-white appearance-none cursor-pointer hover:border-gray-400 transition-colors ps-3 pe-10"
										>
											<option value="">{{ __('Select method...') }}</option>
											<option v-for="method in paymentMethods" :key="method.mode_of_payment" :value="method.mode_of_payment">
												{{ method.mode_of_payment }}
											</option>
										</select>
									</div>
									<!-- Amount with Counter -->
									<div class="flex items-center gap-2 flex-1">
										<button
											@click="payment.amount = Math.max(0, (payment.amount || 0) - 1)"
											type="button"
											class="flex-shrink-0 w-10 h-10 sm:w-9 sm:h-9 rounded-lg bg-gray-100 hover:bg-gray-200 active:bg-gray-300 text-gray-700 font-bold text-xl transition-colors flex items-center justify-center border border-gray-300"
										>−</button>
										<input
											:value="payment.amount"
											@input="payment.amount = parseFloat($event.target.value) || 0"
											@focus="$event.target.select()"
											type="text"
											inputmode="decimal"
											:placeholder="__('Amount')"
											class="flex-1 min-w-0 px-3 py-2.5 text-base font-bold text-center border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 hover:border-gray-400 transition-colors"
										/>
										<button
											@click="payment.amount = (payment.amount || 0) + 1"
											type="button"
											class="flex-shrink-0 w-10 h-10 sm:w-9 sm:h-9 rounded-lg bg-gray-100 hover:bg-gray-200 active:bg-gray-300 text-gray-700 font-bold text-xl transition-colors flex items-center justify-center border border-gray-300"
										>+</button>
									</div>
									<!-- Delete Button -->
									<button
										v-if="refundPayments.length > 1"
										@click="removePaymentRow(index)"
										class="hidden sm:flex flex-shrink-0 w-9 h-9 items-center justify-center text-red-500 hover:text-red-700 hover:bg-red-50 active:bg-red-100 rounded-lg transition-colors"
										:title="__('Remove')"
									>
										<FeatherIcon name="trash-2" class="w-4 h-4" />
									</button>
								</div>
								<!-- Mobile Delete Button -->
								<button
									v-if="refundPayments.length > 1"
									@click="removePaymentRow(index)"
									class="sm:hidden mt-2 w-full py-2 text-sm text-red-600 hover:bg-red-50 active:bg-red-100 rounded-lg transition-colors flex items-center justify-center gap-1"
								>
									<FeatherIcon name="trash-2" class="w-4 h-4" />
									{{ __('Remove') }}
								</button>
							</div>
						</div>

						<!-- Payment Summary -->
						<div class="mt-3 p-3 bg-gray-50 rounded-lg border border-gray-200">
							<div class="flex items-center justify-between text-sm">
								<span class="text-gray-600">{{ isPartiallyPaid ? __('Refundable Amount:') : __('Total Refund:') }}</span>
								<span class="font-bold text-gray-900">{{ formatCurrency(isPartiallyPaid ? maxRefundableAmount : returnTotal) }}</span>
							</div>
							<div class="flex items-center justify-between text-sm mt-1">
								<span class="text-gray-600">{{ __('Payment Total:') }}</span>
								<span :class="[
									'font-bold',
									Math.abs(totalPaymentAmount - (isPartiallyPaid ? maxRefundableAmount : returnTotal)) < 0.01 ? 'text-green-600' : 'text-red-600'
								]">
									{{ formatCurrency(totalPaymentAmount) }}
								</span>
							</div>
							<p v-if="Math.abs(totalPaymentAmount - (isPartiallyPaid ? maxRefundableAmount : returnTotal)) >= 0.01" class="mt-2 text-xs text-amber-600 text-start">
								{{ isPartiallyPaid ? __('⚠️ Payment total must equal refundable amount') : __('⚠️ Payment total must equal refund amount') }}
							</p>
						</div>
					</div>
				</div>

				<!-- Return Summary -->
				<div v-if="selectedItems.length > 0" class="bg-gradient-to-br from-red-50 to-orange-50 rounded-xl p-4 sm:p-5 border border-red-200 shadow-sm">
					<div class="flex items-center gap-2 mb-3">
						<FeatherIcon name="corner-down-left" class="w-5 h-5 text-red-600 flex-shrink-0" />
						<h3 class="text-sm font-bold text-gray-900">{{ __('Return Summary') }}</h3>
					</div>
					<div class="flex flex-col gap-2">
						<div class="flex justify-between items-center">
							<span class="text-sm text-gray-600">{{ __('Items to Return:') }}</span>
							<span class="px-2 py-1 bg-white rounded-lg text-sm font-bold text-gray-900 border border-red-200">{{ selectedItems.length }}</span>
						</div>
						<!-- Breakdown for partially paid invoices -->
						<template v-if="showPartialBreakdown">
							<div class="flex justify-between items-center text-sm pt-2 border-t border-red-200">
								<span class="text-gray-600">{{ __('Return Value:') }}</span>
								<span class="font-medium text-gray-700">{{ formatCurrency(returnTotal) }}</span>
							</div>
							<div class="flex justify-between items-center text-sm">
								<span class="text-gray-600">{{ __('Credit Adjustment:') }}</span>
								<span class="font-medium text-gray-700">-{{ formatCurrency(creditAdjustmentAmount) }}</span>
							</div>
						</template>
						<!-- Final refund amount -->
						<div class="flex justify-between items-center pt-2 border-t border-red-200">
							<span class="text-sm sm:text-base font-semibold text-gray-700">{{ __(summaryRefundLabel) }}</span>
							<span class="text-xl sm:text-2xl font-bold text-red-600">{{ formatCurrency(summaryRefundAmount) }}</span>
						</div>
					</div>
				</div>

				<!-- Return handling: what happens to the returned items' stock. The Stock Entry
				     (wastage / charged to an employee) is posted with the return itself. -->
				<div v-if="selectedItems.length > 0">
					<label class="block text-sm font-medium text-gray-700 mb-2 text-start">{{ __('Returned Items') }}</label>
					<div class="grid grid-cols-1 sm:grid-cols-3 gap-2">
						<button
							v-for="opt in returnHandlingOptions"
							:key="opt.value"
							type="button"
							@click="returnHandling = opt.value"
							class="px-3 py-2.5 rounded-xl border-2 text-sm font-bold text-start transition-colors"
							:class="returnHandling === opt.value ? opt.activeClass : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50'"
						>
							{{ opt.label }}
							<span class="block text-[11px] font-normal opacity-80">{{ opt.hint }}</span>
						</button>
					</div>
					<!-- Wastage: choose per item — e.g. drinks / sauces back to stock, cooked food wasted -->
					<div v-if="returnHandling === 'wastage'" class="mt-2 border border-amber-200 rounded-xl divide-y divide-amber-100 bg-white">
						<p class="px-3 py-2 text-xs text-amber-800 bg-amber-50 rounded-t-xl text-start">
							{{ __('Choose for each item: Wastage or Back to Stock.') }}
						</p>
						<div
							v-for="item in selectedItems"
							:key="'h-' + item.name"
							class="flex items-center justify-between gap-2 px-3 py-2"
						>
							<span class="text-sm font-medium text-gray-900 truncate text-start">{{ item.item_name }} × {{ item.return_qty }}</span>
							<div class="flex gap-1 flex-shrink-0">
								<button
									type="button"
									@click="item.item_handling = 'wastage'"
									class="px-2.5 py-1 rounded-lg border text-xs font-bold"
									:class="item.item_handling !== 'stock' ? 'border-amber-500 bg-amber-50 text-amber-800' : 'border-gray-200 text-gray-600'"
								>{{ __('Wastage') }}</button>
								<button
									type="button"
									@click="item.item_handling = 'stock'"
									class="px-2.5 py-1 rounded-lg border text-xs font-bold"
									:class="item.item_handling === 'stock' ? 'border-blue-500 bg-blue-50 text-blue-800' : 'border-gray-200 text-gray-600'"
								>{{ __('Back to Stock') }}</button>
							</div>
						</div>
					</div>
					<div v-if="returnHandling === 'loaded'" class="relative mt-2">
						<input
							v-model="handlingEmployeeSearch"
							type="text"
							:placeholder="__('Search employee...')"
							class="w-full px-3 py-2 border rounded-lg text-sm focus:ring-2 focus:ring-blue-500 outline-none"
							:class="handlingEmployee ? 'border-green-400' : 'border-red-300'"
							@input="searchHandlingEmployees"
						/>
						<div v-if="handlingEmployees.length" class="absolute z-[60] left-0 right-0 mt-1 bg-white border border-gray-200 rounded-lg shadow-xl max-h-48 overflow-auto">
							<button
								v-for="emp in handlingEmployees"
								:key="emp.value"
								type="button"
								@click="handlingEmployee = emp.value; handlingEmployeeSearch = emp.description || emp.value; handlingEmployees = []"
								class="w-full text-start px-3 py-2 text-sm hover:bg-blue-50 border-b border-gray-50 last:border-0"
							>
								<span class="font-medium text-gray-900">{{ emp.description || emp.value }}</span>
								<span class="text-xs text-gray-400 ms-2">{{ emp.value }}</span>
							</button>
						</div>
					</div>
				</div>

				<!-- Return Reason -->
				<div v-if="selectedItems.length > 0">
					<label class="block text-sm font-medium text-gray-700 mb-2 text-start">
						{{ __('Return Reason') }} <span class="text-red-500">*</span>
					</label>
					<!-- Step 1: the reason type (mandatory) -->
					<select
						v-model="returnReasonType"
						class="w-full px-4 py-2.5 border rounded-xl text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
						:class="returnReasonType ? 'border-gray-300' : 'border-red-300'"
					>
						<option value="" disabled>{{ __('Choose the return reason') }}</option>
						<option v-for="opt in RETURN_REASON_TYPES" :key="opt" :value="opt">{{ opt }}</option>
					</select>
					<!-- Step 2: the explanation (mandatory once a type is chosen) -->
					<textarea
						v-if="returnReasonType"
						v-model="returnReasonDetails"
						rows="3"
						:placeholder="__('Explain the reason (required)...')"
						class="mt-2 w-full px-4 py-3 border rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 resize-none"
						:class="returnReasonDetails.trim() ? 'border-gray-300' : 'border-red-300'"
					></textarea>
					<p v-if="returnReasonType && !returnReasonDetails.trim()" class="mt-1 text-xs text-red-600 text-start">
						{{ __('The explanation is required.') }}
					</p>
				</div>
			</div>
		</template>
		<template #actions>
			<div class="flex flex-col w-full gap-2">
				<p v-if="submitError" class="text-xs text-red-600">{{ submitError }}</p>
				<div class="flex flex-col sm:flex-row sm:items-center sm:justify-between w-full gap-2 sm:gap-3">
					<p v-if="selectedItems.length > 0" class="text-xs text-gray-500 flex-shrink-0 order-2 sm:order-1">
						{{ __('{0} item(s) selected', [selectedItems.length]) }}
					</p>
					<div class="flex gap-2 w-full sm:w-auto sm:ms-auto flex-shrink-0 order-1 sm:order-2">
						<Button variant="subtle" @click="closeReturnModal" class="flex-1 sm:flex-initial">
							<span class="text-sm">{{ __('Cancel') }}</span>
						</Button>
						<Button
							variant="solid"
							theme="red"
							@click="handleCreateReturn"
							:disabled="!canCreateReturn || isSubmitting"
							:loading="isSubmitting"
							class="flex-1 sm:flex-initial"
						>
							<span class="text-sm whitespace-nowrap">{{ __('Create Return') }}</span>
						</Button>
					</div>
				</div>
			</div>
		</template>
	</Dialog>

	<!-- Error Dialog -->
	<Dialog
		v-model="errorDialog.visible"
		:options="{ title: errorDialog.title, size: 'sm' }"
	>
		<template #body-content>
			<div class="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 px-4 py-3">
				<FeatherIcon name="alert-triangle" class="h-5 w-5 flex-shrink-0 text-red-600" />
				<div>
					<p class="text-sm font-semibold text-red-700">{{ errorDialog.title }}</p>
					<p class="mt-1 text-sm text-red-600 whitespace-pre-line" v-html="sanitizeHtml(errorDialog.message)"></p>
				</div>
			</div>
		</template>
		<template #actions>
			<div class="flex justify-end w-full">
				<Button variant="solid" theme="red" @click="closeErrorDialog">{{ __('OK') }}</Button>
			</div>
		</template>
	</Dialog>

	<!-- Return Period Expired Dialog -->
	<Dialog
		v-model="returnExpiredDialog.visible"
		:options="{ title: __('Return Period Expired'), size: 'md' }"
	>
		<template #body-content>
			<div class="flex flex-col items-center text-center py-4">
				<!-- Clock/Calendar Icon -->
				<div class="w-16 h-16 rounded-full bg-orange-100 flex items-center justify-center mb-4">
					<FeatherIcon name="clock" class="w-8 h-8 text-orange-600" />
				</div>

				<!-- Invoice Number -->
				<h3 class="text-lg font-bold text-gray-900 mb-2">{{ returnExpiredDialog.invoiceName }}</h3>

				<!-- Main Message -->
				<p class="text-gray-600 mb-4">
					{{ __('This invoice cannot be returned because the return period has expired.') }}
				</p>

				<!-- Details Box -->
				<div class="w-full bg-gray-50 rounded-lg p-4 space-y-2">
					<div class="flex justify-between text-sm">
						<span class="text-start text-gray-500">{{ __('Invoice Date') }}</span>
						<span class="text-end font-medium text-gray-900">{{ returnExpiredDialog.invoiceDate }}</span>
					</div>
					<div class="flex justify-between text-sm">
						<span class="text-start text-gray-500">{{ __('Days Since Purchase') }}</span>
						<span class="text-end font-medium text-red-600">{{ returnExpiredDialog.daysSince }} {{ __('days') }}</span>
					</div>
					<div class="flex justify-between text-sm">
						<span class="text-start text-gray-500">{{ __('Return Allowed Within') }}</span>
						<span class="text-end font-medium text-gray-900">{{ returnExpiredDialog.allowedDays }} {{ __('days') }}</span>
					</div>
				</div>

				<!-- Help Text -->
				<p class="text-xs text-gray-500 mt-4">
					{{ __('Please contact your manager if you need to process this return.') }}
				</p>
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { useOffline } from "@/composables/useOffline"
import { useToast } from "@/composables/useToast"
import { getPaymentIcon } from "@/utils/payment"
import {
	DEFAULT_CURRENCY,
	DEFAULT_LOCALE,
	formatCurrency as formatCurrencyUtil,
	roundCurrency,
} from "@/utils/currency"
import { getInvoiceStatusColor } from "@/utils/invoice"
import { pickServerMessage } from "@/utils/errorHandler"
import { sanitizeHtml } from "@/utils/sanitizeHtml"
import { Button, Dialog, FeatherIcon, call, createResource } from "frappe-ui"
import { computed, onMounted, onUnmounted, reactive, ref, watch } from "vue"

const { showSuccess, showError, showWarning } = useToast()
const { isOffline } = useOffline()

// ============================================
// Constants (hoisted for performance)
// ============================================
const INVOICE_PATTERN = /^(ACC-SINV|SINV|SI|INV|ACC)/i
const INVOICE_FORMAT_PATTERN = /^\d{4,}$/
const DATE_FORMAT_OPTIONS = { year: "numeric", month: "short", day: "numeric" }
const MAX_SUGGESTIONS = 8
const SEARCH_DEBOUNCE_MS = 300
const MIN_SEARCH_LENGTH = 2
const MIN_SERVER_SEARCH_LENGTH = 4

const props = defineProps({
	modelValue: Boolean,
	posProfile: String,
	posOpeningShift: String,
	currency: { type: String, default: DEFAULT_CURRENCY },
	preselectedInvoice: { type: Object, default: null },
	// Who is making the return — "User" (cashier / All Orders) or "Call Center" — used
	// for the KDS returned-order alarm label.
	returnSource: { type: String, default: "User" },
	// Manager whose password approved this return (All Orders cancel flow) — saved on
	// the return as custom_cancelled_by_manager for the audit trail.
	approvedManager: { type: String, default: null },
	// Handling to start with (e.g. the branch's choice on a return request): stock | wastage
	defaultHandling: { type: String, default: null },
	// Reason from a return request (approval keeps the branch's reason)
	defaultReasonType: { type: String, default: null },
	defaultReasonDetails: { type: String, default: null },
})

const emit = defineEmits(["update:modelValue", "return-created"])

// Computed getter/setter for v-model pattern (per codebase standard)
const showDialog = computed({
	get: () => props.modelValue,
	set: (val) => emit("update:modelValue", val),
})

// State
const originalInvoice = ref(null)
// Last {invoice, data} payload built by the return resource — reused to send the return
// to branch-manager approval when the KDS grace window has passed.
let lastReturnParams = null
// Stores the return document created by ERPNext's make_sales_return().
// Contains sales_team, taxes, and other child tables copied from the original invoice.
const preparedReturnDoc = ref(null)
const returnItems = ref([])
const returnReason = ref("")
// Return reason in two mandatory steps: a type from this list, then the explanation.
// Same list as ecs_posnext.api.return_request.RETURN_REASON_TYPES (checked on the server).
const RETURN_REASON_TYPES = [
	"رغبة عميل في مرتجع مع توضيح السبب",
	"المرتجع بسبب خطأ في التشغيل مع توضيح السبب",
	"المرتجع تلف المنتج مع توضيح السبب",
	"المرتجع من الكول سنتر مع توضيح السبب",
]
const returnReasonType = ref("")
const returnReasonDetails = ref("")
watch([returnReasonType, returnReasonDetails], ([type, details]) => {
	returnReason.value = type && (details || "").trim() ? `${type}: ${details.trim()}` : ""
})
// What happens to the returned items' stock: back to stock, written off as wastage
// (هالك), or charged to an employee (Loaded). Sent with the return; the server posts
// the matching Stock Entry in the same request.
const returnHandling = ref("stock")
const handlingEmployee = ref(null)
const handlingEmployeeSearch = ref("")
const handlingEmployees = ref([])
const returnHandlingOptions = [
	{ value: "stock", label: __("Back to Stock"), hint: __("Items return to the shelf"), activeClass: "border-blue-500 bg-blue-50 text-blue-800" },
	{ value: "wastage", label: __("Wastage (هالك)"), hint: __("Written off — removed from stock"), activeClass: "border-amber-500 bg-amber-50 text-amber-800" },
	{ value: "loaded", label: __("Charge to Employee"), hint: __("Removed from stock, charged to an employee"), activeClass: "border-red-500 bg-red-50 text-red-800" },
]

async function searchHandlingEmployees() {
	handlingEmployee.value = null
	const txt = (handlingEmployeeSearch.value || "").trim()
	if (txt.length < 2) {
		handlingEmployees.value = []
		return
	}
	try {
		handlingEmployees.value = (await call("frappe.desk.search.search_link", {
			txt, doctype: "Employee", ignore_user_permissions: 0,
			reference_doctype: "Sales Invoice", filters: JSON.stringify({ status: "Active" }), page_length: 20,
		})) || []
	} catch {
		handlingEmployees.value = []
	}
}
const paymentMethods = ref([])
const refundPayments = ref([])
// How the original was ACTUALLY collected, per mode — includes Call Center / COD
// Payment Entries, which never appear in the invoice's own payment rows.
const originalCollection = ref({ total_collected: 0, payments: [] })
const invoiceList = ref([])
const invoiceListFilter = ref("")
const itemSearchFilter = ref("")
const submitError = ref("")
const isSubmitting = ref(false)
// When true, return amount is added to customer credit balance instead of cash refund
const addToCustomerCredit = ref(false)
// Delivery fee of the original order ({description, amount, already_refunded}) - null when it
// had none. It is a tax row, not an item, so the user chooses whether to refund it (default:
// the fee is kept and the return is for the goods only).
const deliveryFee = ref(null)
const refundDeliveryFee = ref(false)
const canRefundDeliveryFee = computed(
	() =>
		!!deliveryFee.value &&
		!deliveryFee.value.already_refunded &&
		deliveryFee.value.collected !== false,
)
const refundDeliveryFeeActive = computed(
	() => canRefundDeliveryFee.value && refundDeliveryFee.value,
)
const feeNotCollected = computed(
	() =>
		!!deliveryFee.value &&
		!deliveryFee.value.already_refunded &&
		deliveryFee.value.collected === false,
)

// Autocomplete state
const invoiceSearchInput = ref(null)
const showSuggestions = ref(false)
const selectedSuggestionIndex = ref(-1)

// Invoice payment tracking
const isOriginalCreditSale = ref(false)
const isPartiallyPaid = ref(false)
const originalPaidAmount = ref(0)
const originalOutstandingAmount = ref(0)

// UI state
const errorDialog = reactive({
	visible: false,
	title: __("Validation Error"),
	message: "",
})
const returnModal = reactive({ visible: false })
const returnExpiredDialog = reactive({
	visible: false,
	invoiceName: "",
	invoiceDate: "",
	daysSince: 0,
	allowedDays: 0,
})

// Resource for loading recent invoices (only those with items available for return)
const loadInvoicesResource = createResource({
	url: "ecs_posnext.api.invoices.get_returnable_invoices",
	makeParams() {
		return {
			limit: 50,
			pos_profile: props.posProfile,
		}
	},
	auto: false,
	onSuccess(data) {
		if (data) {
			invoiceList.value = data
		}
	},
	onError(error) {
		console.error("Error loading invoices:", error)
		showError(__("Failed to load recent invoices"))
	},
})

// Resource for searching a specific invoice by number (searches entire database)
const searchInvoiceByNumberResource = createResource({
	url: "ecs_posnext.api.invoices.search_invoice_by_number",
	auto: false,
	onSuccess(data) {
		if (data && data.length > 0) {
			// Merge search results with existing invoice list, avoiding duplicates
			const existingNames = new Set(invoiceList.value.map((inv) => inv.name))
			const newInvoices = data.filter((inv) => !existingNames.has(inv.name))
			if (newInvoices.length > 0) {
				// Add to the beginning of the list so they appear first
				invoiceList.value = [...newInvoices, ...invoiceList.value]
			}
		}
	},
	onError(error) {
		console.error("Error searching invoice:", error)
	},
})

// Resource for loading payment methods from POS Profile
const loadPaymentMethodsResource = createResource({
	url: "frappe.client.get",
	makeParams() {
		return {
			doctype: "POS Profile",
			name: props.posProfile,
			fields: JSON.stringify(["name", "payments"]),
		}
	},
	auto: false,
	onSuccess(data) {
		if (data && data.payments) {
			paymentMethods.value = data.payments
		}
	},
	onError(error) {
		console.error("Error loading payment methods:", error)
	},
})

// The original order and its additions, so the cashier can switch between them.
const chainInvoices = ref([])
const orderChainResource = createResource({
	url: "ecs_posnext.api.order_chain.get_order_chain_for_return",
	auto: false,
	onSuccess(data) {
		chainInvoices.value = Array.isArray(data) && data.length > 1 ? data : []
	},
	onError() {
		chainInvoices.value = []
	},
})
function switchChainInvoice(name) {
	if (!name || name === preparedReturnDoc.value?.return_against) return
	submitError.value = ""
	fetchInvoiceResource.fetch({ invoice_name: name, pos_opening_shift: props.posOpeningShift })
}

// Resource for fetching a prepared return invoice.
// Uses ERPNext's make_sales_return() which creates a properly structured return document
// with all child tables (sales_team, taxes, etc.) copied from the original invoice.
// This ensures sales commissions are correctly reversed when processing returns.
const fetchInvoiceResource = createResource({
	url: "ecs_posnext.api.invoices.prepare_return_invoice",
	auto: false,
	onSuccess(data) {
		if (data) {
			// Store the complete return document from make_sales_return.
			// This includes sales_team entries needed for commission reversal.
			preparedReturnDoc.value = data
			orderChainResource.fetch({ invoice: data.return_against })

			// The API returns original invoice data in _original_invoice for reference
			const origInvoice = data._original_invoice || {}
			// Real inflow per mode (invoice rows + COD / Call Center Payment Entries).
			originalCollection.value = data._original_collection || {
				total_collected: 0,
				payments: [],
			}

			deliveryFee.value = data._delivery_fee || null
			refundDeliveryFee.value = false

			// Filter items that still have quantity available for return.
			// The API calculates remaining_qty by subtracting previously returned quantities.
			const availableItems = data.items.filter((item) => item.remaining_qty > 0)

			if (availableItems.length === 0) {
				showWarning(
					__("All items from this invoice have already been returned"),
				)
				originalInvoice.value = null
				preparedReturnDoc.value = null
				returnItems.value = []
				return
			}

			// Store original invoice data for display in the UI
			originalInvoice.value = {
				name: data.return_against,
				customer: data.customer,
				customer_name: origInvoice.customer_name || data.customer_name,
				company: data.company,
				posting_date: origInvoice.posting_date,
				grand_total: origInvoice.grand_total,
				paid_amount: origInvoice.paid_amount,
				outstanding_amount: origInvoice.outstanding_amount,
				payments: origInvoice.payments || [],
				docstatus: 1, // Already validated by backend
				is_return: 0,
			}

			// Map items for UI display and selection.
			// - sales_invoice_item: links to original item row for accurate return tracking
			// - remaining_qty: maximum quantity user can return for this item
			returnItems.value = availableItems.map((item) => ({
				...item,
				name: item.sales_invoice_item,
				quantity: item.remaining_qty,
				selected: false,
				return_qty: item.remaining_qty,
				original_qty: item.original_qty,
				// Per-item handling when the return is Wastage: wastage | stock
				item_handling: "wastage",
			}))
			returnItems.value.forEach(normalizeItemQuantity)
			if (["stock", "wastage"].includes(props.defaultHandling)) {
				returnHandling.value = props.defaultHandling
			}
			if (props.defaultReasonType && RETURN_REASON_TYPES.includes(props.defaultReasonType)) {
				returnReasonType.value = props.defaultReasonType
				returnReasonDetails.value = props.defaultReasonDetails || ""
			}

			// Calculate payment totals from original invoice for refund handling
			const totalPaidFromPayments =
				origInvoice.payments?.reduce(
					(sum, p) => sum + Math.abs(p.amount || 0),
					0,
				) || 0
			originalPaidAmount.value =
				Number(originalCollection.value.total_collected || 0) ||
				origInvoice.paid_amount ||
				totalPaidFromPayments ||
				0
			originalOutstandingAmount.value = origInvoice.outstanding_amount || 0

			// Detect credit sale (Pay on Account): no payments recorded OR full amount outstanding.
			// Credit sales don't require cash refund - they reverse the accounts receivable.
			// A credit sale is one that collected NOTHING. Absence of payment rows is
			// not that test: COD / Call Center orders collect through Payment Entries
			// and carry no rows, yet the customer is owed a real refund.
			const totalCollected = Number(
				originalCollection.value?.total_collected || 0,
			)
			isOriginalCreditSale.value = totalCollected < 0.01

			// Detect partial payment: some amount paid but still has outstanding balance.
			// Partial payments require proportional refund calculation.
			isPartiallyPaid.value =
				originalPaidAmount.value > 0 && originalOutstandingAmount.value > 0

			// Load payment methods if not already loaded
			if (paymentMethods.value.length === 0 && props.posProfile) {
				loadPaymentMethodsResource.reload()
			}

			// Set up refund payment rows based on original invoice payments
			initializePaymentsFromInvoice()
		}
	},
	onError(error) {
		console.error("Error fetching invoice:", error)
		// Close the return modal since we can't proceed
		returnModal.visible = false
		// Extract and show the actual error message (e.g., return period expired)
		const errorMsg = extractErrorMessage(
			error,
			__("Failed to load invoice details"),
		)
		showError(errorMsg)
	},
})

// Resource for the new cancel-and-recreate return flow
const cancelAndRecreateResource = createResource({
	url: "ecs_posnext.api.invoices.process_return_by_cancel",
	auto: false,
	makeParams() {
		return {
			invoice_name: originalInvoice.value.name,
			returned_items: JSON.stringify(
				selectedItems.value.map((item) => ({
					sales_invoice_item: item.name,
					item_code: item.item_code,
					return_qty: item.return_qty,
				})),
			),
			pos_opening_shift: props.posOpeningShift,
			pos_profile: props.posProfile,
			return_reason: returnReason.value,
		}
	},
	onSuccess(data) {
		isSubmitting.value = false
		if (data.new_invoice) {
			showSuccess(
				__("Invoice cancelled and recreated as {0}", [data.new_invoice]),
			)
		} else {
			showSuccess(
				__("Invoice {0} cancelled successfully", [data.cancelled_invoice]),
			)
		}
		emit("return-created", data)
		loadInvoicesResource.reload()
		closeReturnModal()
	},
	onError(error) {
		isSubmitting.value = false
		const errorMsg = extractErrorMessage(
			error,
			__("Failed to process return"),
		)
		submitError.value = errorMsg
		openErrorDialog(errorMsg)
	},
})

// Resource for submitting the return invoice to the server
const createReturnResource = createResource({
	url: "ecs_posnext.api.invoices.submit_invoice",
	makeParams() {
		// Use the prepared return document as the base.
		// This document was created by ERPNext's make_sales_return() and contains
		// the sales_team entries from the original invoice.
		const baseDoc = preparedReturnDoc.value || {}

		const invoiceData = {
			doctype: "Sales Invoice",
			pos_profile: props.posProfile,
			posa_pos_opening_shift: props.posOpeningShift,
			customer: baseDoc.customer || originalInvoice.value.customer,
			company: baseDoc.company || originalInvoice.value.company,
			is_return: 1,
			return_against: baseDoc.return_against || originalInvoice.value.name,
			// Setting to 0 ensures GL entries point to original invoice,
			// which reduces its outstanding amount and updates its status
			update_outstanding_for_self: 0,
			is_pos: 1,
			update_stock: 1,
			// Include sales_team from the prepared document.
			// This ensures sales commission is reversed for the returned items.
			sales_team:
				baseDoc.sales_team?.map((member) => ({
					sales_person: member.sales_person,
					allocated_percentage: member.allocated_percentage || 0,
				})) || [],
			// Build items array from user's selection with negative quantities for return
			items: selectedItems.value.map((item) => ({
				item_code: item.item_code,
				item_name: item.item_name,
				qty: -Math.abs(item.return_qty),
				rate: item.rate,
				warehouse: item.warehouse,
				uom: item.uom,
				conversion_factor: item.conversion_factor || 1,
				// Link to original invoice item row for accurate return tracking in ERPNext
				sales_invoice_item: item.name,
			})),
			// Carry the tax structure from the original (copied + negated by make_sales_return).
			// Without this the credit note is created with NO taxes and under-reverses the
			// original by the whole tax amount. submit_invoice runs calculate_taxes_and_totals,
			// so percentage charges (On Net Total, …) are recomputed against the actually
			// selected items (correct for partial returns); Actual fixed fees keep their amount.
			refund_delivery_fee: refundDeliveryFeeActive.value ? 1 : 0,
			taxes: (baseDoc.taxes || [])
				.filter(
					(t) =>
						refundDeliveryFeeActive.value ||
						!deliveryFee.value ||
						t.description !== deliveryFee.value.description,
				)
				.map((t) => ({
				charge_type: t.charge_type,
				account_head: t.account_head,
				description: t.description,
				rate: t.rate,
				cost_center: t.cost_center,
				included_in_print_rate: t.included_in_print_rate,
				row_id: t.row_id,
				tax_amount: t.tax_amount,
			})),
			// Payment amounts are negative for refunds.
			// Send NO refund payment when either the user chose "add to customer credit"
			// OR the original was never paid (credit / unpaid sale) — you cannot refund
			// cash that was never collected. With update_outstanding_for_self=0 the
			// credit note then simply clears the original invoice's outstanding.
			payments: (addToCustomerCredit.value || isOriginalCreditSale.value)
				? []
				: refundPayments.value
						.filter((payment) => Number(payment.amount) > 0)
						.map((payment) => ({
						mode_of_payment: payment.mode_of_payment,
						amount: -Math.abs(payment.amount),
				  })),
			remarks:
				returnReason.value ||
				__("Return against {0}", [originalInvoice.value.name]),
		}

		// Return in the correct format: invoice as JSON string
		const params = {
			invoice: JSON.stringify(invoiceData),
			data: JSON.stringify({
				return_handling: {
					method: returnHandling.value,
					employee: returnHandling.value === "loaded" ? handlingEmployee.value : null,
					reason: returnReason.value || "",
					// Wastage: each item's own choice (item_code -> wastage | stock)
					item_methods: returnHandling.value === "wastage"
						? Object.fromEntries(
								selectedItems.value.map((i) => [i.item_code, i.item_handling === "stock" ? "stock" : "wastage"]),
							)
						: null,
				},
				return_source: props.returnSource || "User",
				branch_approved: branchApproved.value ? 1 : 0,
				cancelled_by_manager: props.approvedManager || null,
			}),
		}
		lastReturnParams = params
		return params
	},
	auto: false,
	transform(data) {
		// Check if the response contains an error even on "success"
		if (data && data.exc) {
			throw data
		}
		return data
	},
	onSuccess(data) {
		submitError.value = ""
		isSubmitting.value = false
		emit("return-created", data)

		// Reload the invoice list to remove fully returned invoices
		loadInvoicesResource.reload()

		// Close return modal and go back to invoice list
		closeReturnModal()
		showSuccess(__("Return invoice {0} created successfully", [data.name]))
	},
	onError(error) {
		isSubmitting.value = false
		const errorMsg = extractErrorMessage(error)
		// Grace window expired → the order is already in the kitchen. Do NOT create the
		// return now; send it to the BRANCH MANAGER for approval on Need My Action.
		if (String(errorMsg).includes("RETURN_NEEDS_CALL_CENTER_APPROVAL")) {
			sendCallCenterReturnRequest()
			return
		}
		if (String(errorMsg).includes("RETURN_NEEDS_BRANCH_APPROVAL")) {
			sendBranchApprovalRequest()
			return
		}
		submitError.value = errorMsg
		console.error("Error creating return - full error object:", error)
		openErrorDialog(errorMsg)
	},
})

// Page-based branch-manager approval when the KDS grace window has passed.
const branchApproved = ref(false)  // payload flag; the real sign-off happens server-side on approval
const showBranchApprovalDialog = ref(false)  // legacy (unused) — kept to avoid template churn
const branchApprovalPassword = ref("")
const branchApprovalError = ref("")

const requestBranchApprovalResource = createResource({
	url: "ecs_posnext.api.branch_return_approval.request_branch_return_approval",
	auto: false,
})

// A Call Center order returned by a branch: the prepared return (items, refund, Wastage /
// Back to Stock) goes to the Call Center as a request; it is created when they approve it.
async function sendCallCenterReturnRequest() {
	if (!lastReturnParams) {
		openErrorDialog(__("Could not prepare the return request. Please retry."))
		return
	}
	try {
		await call("ecs_posnext.api.return_request.request_delivery_return", {
			sales_invoice: originalInvoice.value?.name,
			reason_type: returnReasonType.value,
			reason_details: returnReasonDetails.value.trim(),
			return_handling: returnHandling.value,
			invoice_payload: lastReturnParams.invoice,
			data_payload: lastReturnParams.data,
		})
		closeReturnModal()
		window.frappe?.msgprint?.({
			title: __("Sent to the Call Center"),
			indicator: "orange",
			message: __(
				"This order was placed by the Call Center, so the return was sent to the Call Center for approval (Need My Action). It is created when they approve it."
			),
		})
		showSuccess(__("Return request sent to the Call Center."))
	} catch (e) {
		openErrorDialog(extractErrorMessage(e))
	}
}

async function sendBranchApprovalRequest() {
	if (!lastReturnParams) {
		openErrorDialog(__("Could not prepare the return for branch approval. Please retry."))
		return
	}
	try {
		await requestBranchApprovalResource.submit({
			sales_invoice: originalInvoice.value?.name,
			invoice_payload: lastReturnParams.invoice,
			data_payload: lastReturnParams.data,
			reason: returnReason.value || "",
			return_source: props.returnSource || "User",
		})
		closeReturnModal()
		// A clear modal (not just a toast) so it's obvious the return didn't fail — it was
		// routed to the Branch Manager because the order is already in the kitchen.
		window.frappe?.msgprint?.({
			title: __("Sent for Branch Approval"),
			indicator: "orange",
			message: __(
				"This order has been in the kitchen longer than the return grace window, so the return needs Branch Manager approval. It has been sent to Need My Action → Branch Return Approvals."
			),
		})
		showSuccess(__("Sent to the Branch Manager for approval."))
	} catch (e) {
		openErrorDialog(extractErrorMessage(e))
	}
}

// Lifecycle hooks
onMounted(() => {
	if (props.posProfile) {
		loadPaymentMethodsResource.reload()
	}
	document.addEventListener("keydown", handleKeyboardShortcuts)
})

onUnmounted(() => {
	document.removeEventListener("keydown", handleKeyboardShortcuts)
	// Clean up any pending debounced search
	if (serverSearchTimeout) {
		clearTimeout(serverSearchTimeout)
		serverSearchTimeout = null
	}
})

// Watchers
watch(
	() => props.modelValue,
	(val) => {
		if (val) {
			// If a preselected invoice is provided, skip showing the invoice list dialog
			// and go directly to the Process Return modal
			if (props.preselectedInvoice?.name) {
				// Don't show the main dialog with invoice list - go directly to return modal
				showDialog.value = false
				checkValidityAndOpenModal(props.preselectedInvoice.name, true)
			} else {
				// Normal flow - show the invoice selection dialog
				loadInvoicesResource.reload()
			}
		} else {
			resetForm()
		}
	},
)

// Watch for preselectedInvoice changes to handle subsequent return requests
// This handles the case when the dialog is opened again with a different invoice
watch(
	() => props.preselectedInvoice,
	(newInvoice, oldInvoice) => {
		// Only trigger if modelValue is true and we have a new invoice
		if (
			props.modelValue &&
			newInvoice?.name &&
			newInvoice.name !== oldInvoice?.name
		) {
			showDialog.value = false
			checkValidityAndOpenModal(newInvoice.name, true)
		}
	},
)

// Clear search input when expired dialog closes
watch(
	() => returnExpiredDialog.visible,
	(val) => {
		if (!val) {
			invoiceListFilter.value = ""
		}
	},
)

// Computed properties
const selectedItems = computed(() =>
	returnItems.value.filter((item) => item.selected && item.return_qty > 0),
)

const filteredReturnItems = computed(() => {
	if (!itemSearchFilter.value) return returnItems.value
	const searchTerm = itemSearchFilter.value.toLowerCase()
	return returnItems.value.filter(
		(item) =>
			item.item_name?.toLowerCase().includes(searchTerm) ||
			item.item_code?.toLowerCase().includes(searchTerm),
	)
})

const hasOpenShift = computed(() => Boolean(props.posOpeningShift))

// Use rate_with_tax (includes tax) for accurate refund calculation
const returnTotal = computed(() =>
	roundCurrency(
		selectedItems.value.reduce(
			(sum, item) =>
				sum +
				roundCurrency(item.return_qty * (item.rate_with_tax || item.rate)),
			0,
		) + (refundDeliveryFeeActive.value ? Number(deliveryFee.value.amount) || 0 : 0),
	),
)

const totalPaymentAmount = computed(() =>
	roundCurrency(
		refundPayments.value.reduce(
			(sum, payment) => sum + (Number(payment.amount) || 0),
			0,
		),
	),
)

const maxRefundableAmount = computed(() => {
	if (!originalInvoice.value) return 0
	if (!isPartiallyPaid.value && !isOriginalCreditSale.value)
		return returnTotal.value

	const grandTotal = Math.abs(originalInvoice.value.grand_total) || 1
	const returnRatio = returnTotal.value / grandTotal
	return roundCurrency(
		Math.min(returnTotal.value, originalPaidAmount.value * returnRatio),
	)
})

// Amount that goes toward credit balance (for partially paid invoices)
const creditAdjustmentAmount = computed(() =>
	isPartiallyPaid.value
		? roundCurrency(Math.max(0, returnTotal.value - maxRefundableAmount.value))
		: 0,
)

// Summary display helpers for the Return Summary section
const showPartialBreakdown = computed(
	() => isPartiallyPaid.value && !isOriginalCreditSale.value,
)
const summaryRefundLabel = computed(() =>
	showPartialBreakdown.value ? "Cash Refund:" : "Refund Amount:",
)
const summaryRefundAmount = computed(() =>
	showPartialBreakdown.value ? maxRefundableAmount.value : returnTotal.value,
)

// Cache RTL direction check (only needs to run once per session)
const isRTL = document.documentElement.dir === "rtl"
const paymentSelectStyle = {
	backgroundPosition: isRTL ? "left 12px center" : "right 12px center",
}

const canCreateReturn = computed(() => {
	const hasSelectedItems = selectedItems.value.length > 0
	if (!hasSelectedItems || !hasOpenShift.value) return false
	// Both steps of the return reason are mandatory
	if (!returnReasonType.value || !returnReasonDetails.value.trim()) return false
	// Credit sale returns and "add to customer credit" returns don't need payment validation
	if (isOriginalCreditSale.value || addToCustomerCredit.value) return true

	const payments = refundPayments.value
	if (isPartiallyPaid.value) {
		if (!payments.length) return true
		const hasValidPayments = payments.every(
			(payment) => payment.mode_of_payment && payment.amount >= 0,
		)
		return (
			hasValidPayments &&
			Math.abs(totalPaymentAmount.value - maxRefundableAmount.value) < 0.01
		)
	}

	if (!payments.length) return false
	const hasValidPayments = payments.every(
		(payment) => payment.mode_of_payment && payment.amount >= 0,
	)
	return (
		hasValidPayments &&
		Math.abs(totalPaymentAmount.value - returnTotal.value) < 0.01
	)
})

// New flow: cancel original invoice and recreate with remaining items.
// Only requires items to be selected and a POS shift to be open.
const canProcessReturn = computed(() => {
	// Charging to an employee needs the employee
	if (returnHandling.value === "loaded" && !handlingEmployee.value) return false
	return selectedItems.value.length > 0 && hasOpenShift.value
})

// Shared filter function to avoid duplicate code
const filterInvoicesByTerm = (invoices, searchTerm) => {
	if (!searchTerm) return invoices
	const term = searchTerm.toLowerCase()
	return invoices.filter(
		(invoice) =>
			invoice.name.toLowerCase().includes(term) ||
			invoice.customer_name?.toLowerCase().includes(term) ||
			invoice.contact_mobile?.toLowerCase().includes(term),
	)
}

// Memoized search term to avoid recalculating in multiple computeds
const normalizedSearchTerm = computed(
	() => invoiceListFilter.value?.trim() || "",
)

const filteredInvoiceList = computed(() => {
	return filterInvoicesByTerm(invoiceList.value, normalizedSearchTerm.value)
})

// Autocomplete suggestions - reuses filtered list, just limits results
const searchSuggestions = computed(() => {
	if (normalizedSearchTerm.value.length < MIN_SEARCH_LENGTH) return []
	return filteredInvoiceList.value.slice(0, MAX_SUGGESTIONS)
})

// Debounce timer for server search (will be cleaned up on unmount)
let serverSearchTimeout = null

// Helper to check if search term looks like an invoice number
const looksLikeInvoiceNumber = (term) =>
	INVOICE_PATTERN.test(term) ||
	INVOICE_FORMAT_PATTERN.test(term) ||
	term.includes("-")

// Watch for search input changes and auto-search server when no local matches
watch(normalizedSearchTerm, (searchTerm) => {
	// Clear any pending search
	if (serverSearchTimeout) {
		clearTimeout(serverSearchTimeout)
		serverSearchTimeout = null
	}

	// Early exit conditions
	if (!searchTerm || searchTerm.length < MIN_SERVER_SEARCH_LENGTH) return
	if (!looksLikeInvoiceNumber(searchTerm)) return

	// Check if we already have this in local results (reuse filtered list)
	if (filteredInvoiceList.value.length > 0) return

	// Debounce server search
	serverSearchTimeout = setTimeout(() => {
		searchInvoiceByNumberResource.submit({
			search_term: searchTerm,
			pos_profile: props.posProfile,
		})
	}, SEARCH_DEBOUNCE_MS)
})

// Auto-populate payment amount when return total changes (single payment only)
// The refund is the value of the selected items (plus the delivery fee only when its box is
// ticked), never the whole amount paid, and never more than was collected. With several
// payment rows it is spread over them in order, each capped at what was collected in that mode.
function autoFillRefundAmounts() {
	if (isOriginalCreditSale.value || addToCustomerCredit.value) return
	const rows = refundPayments.value
	if (!rows.length) return
	const paid = Number(originalPaidAmount.value) || 0
	let remaining = isPartiallyPaid.value
		? roundCurrency(maxRefundableAmount.value)
		: roundCurrency(
				paid > 0 ? Math.min(returnTotal.value, paid) : returnTotal.value,
			)
	const collected = {}
	;(originalCollection.value?.payments || []).forEach((p) => {
		collected[p.mode_of_payment] = Math.abs(Number(p.amount) || 0)
	})
	rows.forEach((row, index) => {
		const cap =
			row.mode_of_payment in collected ? collected[row.mode_of_payment] : Infinity
		const isLast = index === rows.length - 1
		const take = isLast ? remaining : Math.min(remaining, cap)
		row.amount = roundCurrency(Math.max(0, take))
		remaining = roundCurrency(remaining - row.amount)
	})
}

watch([returnTotal, addToCustomerCredit], () => {
	if (!returnModal.visible || !showDialog.value) return
	autoFillRefundAmounts()
})

// Methods
function extractErrorMessage(
	error,
	fallbackMessage = __("Failed to create return invoice"),
) {
	if (!error) return fallbackMessage
	const serverMessage = pickServerMessage(error)
	if (serverMessage) return serverMessage.message
	if (error.messages?.length) return error.messages.join(", ")

	if (error._server_messages) {
		try {
			const serverMessages = JSON.parse(error._server_messages)
			const firstMessage = serverMessages[0] && JSON.parse(serverMessages[0])
			if (firstMessage?.message) return firstMessage.message
		} catch (parseError) {
			// Ignore JSON parse errors, continue to other extraction methods
		}
	}

	if (typeof error.exc === "string") {
		const validationMatch = error.exc.match(/ValidationError: (.+?)\\n/)
		if (validationMatch) return validationMatch[1]
	}

	if (error.httpStatusText && error.httpStatusText !== "Expectation Failed")
		return error.httpStatusText
	if (error.message && error.message !== "ValidationError") return error.message
	return fallbackMessage
}

function openErrorDialog(message, title = __("Validation Error")) {
	Object.assign(errorDialog, { visible: true, title, message })
}

function closeErrorDialog() {
	errorDialog.visible = false
}

function normalizeItemQuantity(item) {
	const maxQuantity = Number(item.quantity) || 0
	const currentQuantity = Number(item.return_qty)
	const validQuantity = Number.isFinite(currentQuantity) ? currentQuantity : 1
	item.return_qty = Math.max(
		1,
		Math.min(validQuantity, maxQuantity || validQuantity),
	)
}

function validateSelectedItems() {
	const invalidItems = selectedItems.value.filter(
		(item) => item.return_qty > item.quantity,
	)
	if (!invalidItems.length) return true

	invalidItems.forEach(normalizeItemQuantity)
	const errorDetails = invalidItems
		.map((item) =>
			__("{0}: maximum {1}", [item.item_name || item.item_code, item.quantity]),
		)
		.join("\n")
	const errorMessage = __(
		"Adjust return quantities before submitting.\n\n{0}",
		[errorDetails],
	)
	submitError.value = errorMessage
	openErrorDialog(errorMessage)
	return false
}

function addPaymentRow() {
	refundPayments.value.push({ mode_of_payment: "", amount: 0 })
}

function removePaymentRow(paymentIndex) {
	refundPayments.value.splice(paymentIndex, 1)
}

function initializePaymentsFromInvoice() {
	if (isOriginalCreditSale.value) {
		refundPayments.value = []
		return
	}

	// Refund goes back the way the money came in. Seed from the real collection —
	// a COD order has no invoice payment rows, only Payment Entries, and reading
	// only the rows seeds the refund at 0 while real cash leaves the drawer.
	const collected = originalCollection.value?.payments
	if (collected?.length) {
		refundPayments.value = collected.map((payment) => ({
			mode_of_payment: payment.mode_of_payment,
			// Filled by autoFillRefundAmounts() from the returned items - never the
			// whole amount paid.
			amount: 0,
		}))
	} else {
		refundPayments.value = [
			{
				mode_of_payment: paymentMethods.value[0]?.mode_of_payment || "",
				amount: 0,
			},
		]
	}
}

// Resource for checking invoice return validity (defined early for use in helpers)
const checkInvoiceValidityResource = createResource({
	url: "ecs_posnext.api.invoices.check_invoice_return_validity",
	auto: false,
})

/**
 * Shared validity handler - processes validity response and shows appropriate UI
 * Returns true if invoice is valid, false otherwise
 */
function handleValidityResponse(validity) {
	if (validity.valid) return true

	if (validity.error_type === "return_period_expired") {
		Object.assign(returnExpiredDialog, {
			invoiceName: validity.invoice_name,
			invoiceDate: validity.invoice_date,
			daysSince: validity.days_since,
			allowedDays: validity.allowed_days,
			visible: true,
		})
	} else if (validity.error_type === "not_found") {
		showError(validity.message || __("Invoice not found"))
	} else {
		showError(validity.message || __("Cannot process return for this invoice"))
	}
	return false
}

/**
 * Opens return modal after fetching invoice details
 */
function openReturnModal(invoice) {
	submitError.value = ""
	fetchInvoiceResource.fetch({
		invoice_name: invoice.name,
		pos_opening_shift: props.posOpeningShift,
	})
	returnModal.visible = true
}

/**
 * Check validity and open return modal if valid
 * @param {string} invoiceName - Invoice name to check
 * @param {boolean} fallbackOnError - If true, opens modal directly on validity check error
 */
async function checkValidityAndOpenModal(invoiceName, fallbackOnError = false) {
	try {
		const validity = await checkInvoiceValidityResource.fetch({
			invoice_name: invoiceName,
		})
		if (handleValidityResponse(validity)) {
			fetchInvoiceResource.fetch({
				invoice_name: invoiceName,
				pos_opening_shift: props.posOpeningShift,
			})
			returnModal.visible = true
		}
	} catch (error) {
		console.error("Error checking invoice validity:", error)
		if (fallbackOnError) {
			// Fallback to direct open if validity check fails
			openReturnModal({ name: invoiceName })
		} else {
			showError(__("Failed to check invoice"))
		}
	}
}

/**
 * Search for an invoice directly by invoice number.
 */
async function searchInvoiceDirectly() {
	const searchTerm = normalizedSearchTerm.value
	if (!searchTerm || !looksLikeInvoiceNumber(searchTerm)) return
	await checkValidityAndOpenModal(searchTerm, false)
}

function closeReturnModal() {
	returnModal.visible = false
	resetForm()
	// Notify parent that the return dialog is closed
	emit("update:modelValue", false)
}

function selectAllFilteredItems() {
	filteredReturnItems.value.forEach((item) => {
		item.selected = true
		item.return_qty = item.quantity
	})
}

function deselectAllItems() {
	returnItems.value.forEach((item) => {
		item.selected = false
	})
}

function toggleItemSelection(item) {
	item.selected = !item.selected
	if (item.selected && item.return_qty === 0) {
		item.return_qty = item.quantity
	}
}

function handleKeyboardShortcuts(event) {
	if (!returnModal.visible) return

	const isModifierPressed = event.ctrlKey || event.metaKey

	// Ctrl/Cmd+A selects all filtered items (respects search filter)
	if (isModifierPressed && event.key === "a") {
		event.preventDefault()
		selectAllFilteredItems()
	}
	if (
		isModifierPressed &&
		event.key === "Enter" &&
		canCreateReturn.value &&
		!isSubmitting.value
	) {
		event.preventDefault()
		handleCreateReturn()
	}
	if (event.key === "Escape") closeReturnModal()
}

function incrementReturnQuantity(item) {
	if (item.return_qty < item.quantity) {
		item.return_qty++
	}
}

function decrementReturnQuantity(item) {
	if (item.return_qty > 1) {
		item.return_qty--
	}
}

async function handleCreateReturn() {
	if (!canCreateReturn.value || isSubmitting.value) return
	if (!hasOpenShift.value) {
		const message = __("Open a shift before creating a return invoice.")
		submitError.value = message
		openErrorDialog(message)
		return
	}

	if (!validateSelectedItems()) {
		return
	}

	submitError.value = ""
	isSubmitting.value = true

	try {
		const result = await createReturnResource.submit()

		// Check if result contains an error (HTTP 417 might return error in response body)
		if (result && result.exc) {
			throw result
		}
	} catch (error) {
		console.error("Caught error in handleCreateReturn:", error)
		if (!submitError.value) {
			const errorMsg = extractErrorMessage(error)
			submitError.value = errorMsg
			openErrorDialog(errorMsg)
		}
	} finally {
		isSubmitting.value = false
	}
}

async function handleCancelAndRecreate() {
	if (!canProcessReturn.value || isSubmitting.value) return
	if (!hasOpenShift.value) {
		const message = __("Open a shift before processing a return.")
		submitError.value = message
		openErrorDialog(message)
		return
	}

	if (!validateSelectedItems()) {
		return
	}

	submitError.value = ""
	isSubmitting.value = true

	try {
		await cancelAndRecreateResource.submit()
	} catch (error) {
		console.error("Caught error in handleCancelAndRecreate:", error)
		if (!submitError.value) {
			const errorMsg = extractErrorMessage(error)
			submitError.value = errorMsg
			openErrorDialog(errorMsg)
		}
	} finally {
		isSubmitting.value = false
	}
}

function resetForm() {
	// Reset invoice and return document state
	originalInvoice.value = null
	preparedReturnDoc.value = null
	returnItems.value = []
	returnReason.value = ""
	returnReasonType.value = ""
	returnReasonDetails.value = ""
	returnHandling.value = "stock"
	handlingEmployee.value = null
	handlingEmployeeSearch.value = ""
	handlingEmployees.value = []
	refundPayments.value = []
	branchApproved.value = false
	showBranchApprovalDialog.value = false
	branchApprovalPassword.value = ""
	branchApprovalError.value = ""

	// Reset list and search state
	invoiceList.value = []
	invoiceListFilter.value = ""
	itemSearchFilter.value = ""

	// Reset submission state
	submitError.value = ""
	isSubmitting.value = false

	// Reset modal/dialog state
	returnModal.visible = false
	errorDialog.visible = false
	errorDialog.message = ""

	// Reset payment tracking state
	isOriginalCreditSale.value = false
	isPartiallyPaid.value = false
	originalPaidAmount.value = 0
	originalCollection.value = { total_collected: 0, payments: [] }
	originalOutstandingAmount.value = 0

	// Reset customer credit option
	addToCustomerCredit.value = false
	deliveryFee.value = null
	refundDeliveryFee.value = false
}

// Date formatter instance (reused for performance)
const dateFormatter = new Intl.DateTimeFormat(DEFAULT_LOCALE, DATE_FORMAT_OPTIONS)

function formatDate(dateStr) {
	if (!dateStr) return ""
	return dateFormatter.format(new Date(dateStr))
}

function formatCurrency(amount) {
	return formatCurrencyUtil(Number.parseFloat(amount || 0), props.currency)
}

// Autocomplete handler functions
function onSearchInput() {
	showSuggestions.value = true
	selectedSuggestionIndex.value = -1
}

function showSuggestionsOnFocus() {
	if (normalizedSearchTerm.value.length >= MIN_SEARCH_LENGTH) {
		showSuggestions.value = true
	}
}

function onSearchBlur() {
	// Delay to allow click on suggestion to register
	setTimeout(() => {
		showSuggestions.value = false
		selectedSuggestionIndex.value = -1
	}, 200)
}

function navigateSuggestion(direction) {
	if (!showSuggestions.value || searchSuggestions.value.length === 0) return

	const maxIndex = searchSuggestions.value.length - 1
	let newIndex = selectedSuggestionIndex.value + direction

	if (newIndex < -1) newIndex = maxIndex
	if (newIndex > maxIndex) newIndex = -1

	selectedSuggestionIndex.value = newIndex
}

function selectSuggestionOrSearch() {
	if (
		selectedSuggestionIndex.value >= 0 &&
		selectedSuggestionIndex.value < searchSuggestions.value.length
	) {
		// Select the highlighted suggestion
		selectSuggestion(searchSuggestions.value[selectedSuggestionIndex.value])
	} else if (invoiceListFilter.value?.trim()) {
		// No suggestion selected, try direct search
		closeSuggestions()
		searchInvoiceDirectly()
	}
}

async function selectSuggestion(invoice) {
	closeSuggestions()
	invoiceListFilter.value = invoice.name
	// Check validity first, with fallback to direct open on error
	await checkValidityAndOpenModal(invoice.name, true)
}

function closeSuggestions() {
	showSuggestions.value = false
	selectedSuggestionIndex.value = -1
}

function clearSearch() {
	invoiceListFilter.value = ""
	closeSuggestions()
	invoiceSearchInput.value?.focus()
}

// ============================================
// UX Enhancement Helper Functions
// ============================================

/**
 * Escape special regex characters in a string
 */
function escapeRegex(str) {
	return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")
}

/**
 * Highlight search matches in text with yellow background
 */
function highlightSearchMatch(text, searchTerm) {
	if (!text || !searchTerm) return text
	const escaped = escapeRegex(searchTerm.trim())
	if (!escaped) return text
	const regex = new RegExp(`(${escaped})`, "gi")
	return text.replace(regex, '<mark class="search-highlight">$1</mark>')
}
</script>

<style scoped>
/* Custom scrollbar for items list */
.overflow-y-auto::-webkit-scrollbar {
	width: 8px;
}

.overflow-y-auto::-webkit-scrollbar-track {
	background: #f1f1f1;
	border-radius: 4px;
}

.overflow-y-auto::-webkit-scrollbar-thumb {
	background: #cbd5e1;
	border-radius: 4px;
}

.overflow-y-auto::-webkit-scrollbar-thumb:hover {
	background: #94a3b8;
}

/* Smooth transitions */
input[type="number"]::-webkit-inner-spin-button,
input[type="number"]::-webkit-outer-spin-button {
	opacity: 1;
}

/* Payment select dropdown - arrow icon via background-image, position handled by inline style */
.payment-select {
	background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%236B7280'%3E%3Cpath stroke-linecap='round' stroke-linejoin='round' stroke-width='2' d='M19 9l-7 7-7-7'/%3E%3C/svg%3E");
	background-repeat: no-repeat;
	background-size: 20px;
}

/* Skeleton loading animation */
.skeleton-pulse {
	animation: skeleton-pulse 1.5s ease-in-out infinite;
}

@keyframes skeleton-pulse {
	0%, 100% {
		opacity: 1;
	}
	50% {
		opacity: 0.4;
	}
}

.skeleton-card {
	animation: skeleton-fade-in 0.3s ease-out;
}

@keyframes skeleton-fade-in {
	from {
		opacity: 0;
		transform: translateY(4px);
	}
	to {
		opacity: 1;
		transform: translateY(0);
	}
}

/* Search highlight styling */
:deep(.search-highlight) {
	background-color: #fef08a;
	padding: 0 2px;
	border-radius: 2px;
	font-weight: 600;
}

</style>
