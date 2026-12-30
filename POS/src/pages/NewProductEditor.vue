<template>
	<div class="min-h-screen bg-gray-100 flex flex-col text-start" :dir="dir">

		<!-- ===== LIST MODE ===== -->
		<template v-if="mode==='list'">
			<!-- Header -->
			<div class="bg-[#f4f6fb] px-5 sm:px-8 pt-6 pb-2 flex items-center justify-between">
				<div class="flex items-center gap-3">
					<button @click="goBack" class="p-2 rounded-lg hover:bg-gray-200 transition-colors">
						<svg class="w-5 h-5 text-gray-600" :class="!isRTL && 'rotate-180'" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7"/></svg>
					</button>
					<h1 class="text-2xl font-bold text-[#1a1a2e] tracking-tight">{{ __('Product Editor') }}</h1>
				</div>
				<div class="flex items-center gap-3">
				<LanguageSwitcher/>
				<button @click="router.push({ name: 'NewProductEditor', params: { itemId: 'new' } })" class="px-5 py-2.5 rounded-lg bg-[#1a1a2e] text-white text-sm font-semibold hover:bg-[#2d2d4e] flex items-center gap-2 shadow-sm">
					<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"/></svg>
					{{ __('Add New Item') }}
				</button>
				</div>
			</div>

			<main class="flex-1 overflow-y-auto px-5 sm:px-8 pb-6 bg-[#f4f6fb]">
				<!-- Card Wrapper -->
				<div class="bg-white rounded-xl border border-[#e0e6f0] shadow-sm p-5 mt-2">
					<!-- Search & Filters Row -->
					<div class="flex flex-col sm:flex-row items-start sm:items-center gap-3 mb-5">
						<div class="relative flex-1 max-w-sm">
							<svg class="w-4 h-4 text-gray-400 absolute top-1/2 -translate-y-1/2 start-3 pointer-events-none" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/></svg>
							<input v-model="listSearch" @input="onListSearch" :placeholder="__('Search')" class="w-full bg-[#f4f6fb] border-none rounded-full ps-10 pe-4 py-2 text-sm focus:ring-2 focus:ring-blue-500 placeholder-gray-400"/>
						</div>
						<div class="flex items-center gap-2 ms-auto">
							<div class="relative">
								<svg class="w-3.5 h-3.5 text-gray-400 absolute top-1/2 -translate-y-1/2 start-2.5 pointer-events-none" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 4a1 1 0 011-1h16a1 1 0 011 1v2.586a1 1 0 01-.293.707l-6.414 6.414a1 1 0 00-.293.707V17l-4 4v-6.586a1 1 0 00-.293-.707L3.293 7.293A1 1 0 013 6.586V4z"/></svg>
								<select v-model="listFilterGroup" @change="refreshList" class="appearance-none border border-gray-300 rounded-lg ps-8 pe-8 py-1.5 text-xs bg-white focus:ring-2 focus:ring-blue-500 focus:border-transparent cursor-pointer">
									<option value="">{{ __('Item Group') }}</option>
									<option v-for="c in categories" :key="c.name" :value="c.name">{{ groupName(c) }}</option>
								</select>
							</div>
							<div class="relative">
								<svg class="w-3.5 h-3.5 text-gray-400 absolute top-1/2 -translate-y-1/2 start-2.5 pointer-events-none" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z"/></svg>
								<select v-model="listFilterClassification" @change="refreshList" class="appearance-none border border-gray-300 rounded-lg ps-8 pe-8 py-1.5 text-xs bg-white focus:ring-2 focus:ring-blue-500 focus:border-transparent cursor-pointer">
									<option value="">{{ __('Classification') }}</option>
									<option v-for="cl in classifications" :key="cl.name" :value="cl.name">{{ cl.name }}</option>
								</select>
							</div>
							<div class="relative">
								<svg class="w-3.5 h-3.5 text-gray-400 absolute top-1/2 -translate-y-1/2 start-2.5 pointer-events-none" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 3H5a2 2 0 00-2 2v4m6-6h10a2 2 0 012 2v4M9 3v18m0 0h10a2 2 0 002-2V9M9 21H5a2 2 0 01-2-2V9m0 0h18"/></svg>
								<select v-model="listFilterType" @change="refreshList" class="appearance-none border border-gray-300 rounded-lg ps-8 pe-8 py-1.5 text-xs bg-white focus:ring-2 focus:ring-blue-500 focus:border-transparent cursor-pointer">
									<option value="">{{ __('Type') }}{{ typeCount('all') }}</option>
									<option value="normal">{{ __('Normal') }}{{ typeCount('normal') }}</option>
									<option value="bundle">{{ __('Bundle') }}{{ typeCount('bundle') }}</option>
									<option value="stock">{{ __('Stock Item') }}{{ typeCount('stock') }}</option>
									<option value="template">{{ __('Template') }}{{ typeCount('template') }}</option>
									<option value="variant">{{ __('Variant') }}{{ typeCount('variant') }}</option>
								</select>
							</div>
							<select v-model="listPriceList" @change="rememberPriceList" :title="__('Price List')" class="border border-gray-300 rounded-lg px-3 py-1.5 text-xs bg-white focus:ring-2 focus:ring-blue-500 focus:outline-none">
								<option v-for="pl in priceLists" :key="pl.name" :value="pl.name">{{ pl.name }}</option>
							</select>
							<label class="flex items-center gap-1.5 text-xs text-gray-700 cursor-pointer whitespace-nowrap"><input v-model="listShowDisabled" @change="refreshList" type="checkbox" class="toggle-cb"/>{{ __('Show disabled') }}</label>
							<button @click="refreshList" :disabled="listLoading" class="flex items-center gap-1.5 border border-gray-300 rounded-lg px-3 py-1.5 text-xs text-gray-600 hover:bg-gray-50 disabled:opacity-40">
								<svg :class="['w-3.5 h-3.5',listLoading?'animate-spin':'']" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"/></svg>
								{{ __('Refresh') }}
							</button>
						</div>
					</div>

					<!-- Loading -->
					<div v-if="listLoading" class="py-16 text-center"><div class="inline-block w-6 h-6 border-2 border-blue-500 border-t-transparent rounded-full animate-spin"></div></div>

					<!-- Data Table -->
					<div v-else-if="listItems.length>0" class="overflow-x-auto">
						<table class="w-full text-sm">
							<thead>
								<tr class="border-b border-[#e0e6f0]">
									<th class="tbl-th w-[50px]"></th>
									<th class="tbl-th text-start">{{ __('ITEM CODE') }}</th>
									<th class="tbl-th text-start" style="min-width:220px">{{ __('ITEM NAME') }}</th>
									<th class="tbl-th text-start">{{ __('GROUP') }}</th>
									<th class="tbl-th text-start">{{ __('CLASSIFICATION') }}</th>
									<th class="tbl-th text-end">{{ __('PRICE') }}</th>
									<th class="tbl-th text-center">{{ __('TYPE') }}</th>
									<th class="tbl-th text-center" style="width:120px">{{ __('ACTIONS') }}</th>
								</tr>
							</thead>
							<tbody>
								<tr v-for="item in listItems" :key="item.name" class="border-b border-[#f0f2f8] hover:bg-[#f0f4ff] transition-colors">
									<!-- Image -->
									<td class="tbl-td">
										<div class="w-9 h-9 rounded-full bg-[#f4f6fb] flex items-center justify-center overflow-hidden">
											<img v-if="item.image && !brokenImages[item.image]" :src="item.image" @error="brokenImages[item.image] = true" class="w-full h-full object-cover"/>
											<svg v-else class="w-4 h-4 text-gray-300" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z"/></svg>
										</div>
									</td>
									<!-- Item Code -->
									<td class="tbl-td text-gray-600">{{ item.item_code }}</td>
									<!-- Item Name -->
									<td class="tbl-td">
										<ItemName :item="{ item_code: item.item_code, item_name: item.item_name, english: item.custom_item_name_english }"/>
									</td>
									<!-- Group -->
									<td class="tbl-td text-gray-700">{{ groupName(item.item_group) }}</td>
									<!-- Classification -->
									<td class="tbl-td text-gray-600">{{ item.custom_item_classification || '' }}</td>
									<!-- Price -->
									<td class="tbl-td text-end font-medium">{{ item.price == null ? "—" : formatCurrency(item.price) }}</td>
									<!-- Type -->
									<td class="tbl-td text-center">
										<span v-if="item.has_variants" class="inline-block px-2.5 py-0.5 rounded text-[11px] font-medium bg-amber-50 text-amber-700">{{ __('Template') }}</span>
										<span v-else-if="item.variant_of" class="inline-block px-2.5 py-0.5 rounded text-[11px] font-medium bg-blue-50 text-blue-700">{{ __('Variant') }}</span>
										<span v-else-if="item.enabled_item_bundle" class="inline-block px-2.5 py-0.5 rounded text-[11px] font-medium bg-purple-50 text-purple-700">{{ __('Bundle') }}</span>
										<span v-else class="inline-block px-2.5 py-0.5 rounded text-[11px] font-medium bg-gray-100 text-[#8a94a6]">{{ __('Normal') }}</span>
										<span v-if="item.is_stock_item" class="ms-1 inline-block px-2 py-0.5 rounded text-[11px] font-medium bg-emerald-50 text-emerald-700">{{ __('Stock Item') }}</span>
										<span v-if="item.disabled" class="ms-1 inline-block px-2 py-0.5 rounded text-[11px] font-medium bg-red-50 text-red-700">{{ __('Disabled') }}</span>
									</td>
									<!-- Actions -->
									<td class="tbl-td text-center">
										<div class="flex items-center justify-center gap-0.5">
											<button @click="router.push({ name: 'NewProductEditor', params: { itemId: item.item_code || item.name } })" class="p-1.5 rounded hover:bg-gray-100 text-[#8a94a6] hover:text-[#3a3a4a] transition-colors" :title="__('Edit')">
												<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"/></svg>
											</button>
											<button @click="duplicateItem(item)" class="p-1.5 rounded hover:bg-gray-100 text-[#8a94a6] hover:text-[#3a3a4a] transition-colors" :title="__('Duplicate')">
												<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"/></svg>
											</button>
										</div>
									</td>
								</tr>
							</tbody>
						</table>
					</div>
					<div v-else class="py-16 text-center text-sm text-gray-400">{{ __('No items found') }}</div>

					<!-- Pagination -->
					<div v-if="listTotal>listPageLength" class="flex items-center justify-between mt-4 pt-3 border-t border-[#e0e6f0] text-xs text-gray-500">
						<span>{{ listStart+1 }}-{{ Math.min(listStart+listPageLength, listTotal) }} {{ __('of') }} {{ listTotal }}</span>
						<div class="flex gap-2">
							<button @click="listStart=Math.max(0,listStart-listPageLength);loadListItems()" :disabled="listStart===0" class="px-3 py-1.5 rounded-lg border border-gray-300 hover:bg-gray-50 disabled:opacity-40">{{ __('Previous') }}</button>
							<button @click="listStart+=listPageLength;loadListItems()" :disabled="listStart+listPageLength>=listTotal" class="px-3 py-1.5 rounded-lg border border-gray-300 hover:bg-gray-50 disabled:opacity-40">{{ __('Next') }}</button>
						</div>
					</div>
				</div>
			</main>
		</template>

		<!-- ===== EDITOR MODE ===== -->
		<template v-else>
		<header class="bg-[#1a1a2e] px-4 sm:px-6 py-3 flex flex-wrap items-center gap-3 sticky top-0 z-30">
			<button @click="leaveEditor" class="p-2 rounded-lg hover:bg-[#2d2d4e] flex-shrink-0 text-white" :title="__('Back to the list')" :aria-label="__('Back to the list')"><FeatherIcon :name="isRTL ? 'arrow-right' : 'arrow-left'" class="w-5 h-5"/></button>
			<div v-if="product.image && !brokenImages[product.image]" class="w-10 h-10 rounded-lg overflow-hidden flex-shrink-0 bg-white"><img :src="product.image" @error="brokenImages[product.image] = true" class="w-full h-full object-cover" alt=""/></div>
			<div class="flex-1 min-w-[160px]">
				<h1 class="text-lg font-bold text-white break-words">{{ (!isRTL && product.custom_item_name_english) || product.item_name || __("New Item") }}</h1>
				<p class="text-sm text-gray-200"><bdi v-if="product.item_code">{{ product.item_code }}</bdi><template v-if="product.item_code"> · </template>{{ productTypeLabel }}</p>
			</div>
			<LanguageSwitcher/>
			<span v-if="unsaved" class="px-3 py-1 rounded-full bg-amber-400 text-amber-950 text-xs font-bold">{{ __("Not saved yet") }}</span>
			<ToolButton v-if="isEditing && !hasVariants" icon="copy" @click="duplicateItem({ name: product.item_code })">{{ __("Copy this item") }}</ToolButton>
			<button @click="saveProduct" :disabled="saving || loading || !canSave" class="h-10 px-6 rounded-lg bg-blue-500 text-white text-sm font-bold hover:bg-blue-400 disabled:opacity-50 flex-shrink-0">{{ saving ? __("Please wait...") : __("Review and Save") }}</button>
		</header>

		<div v-if="loading" class="p-16 text-center text-gray-700">{{ __("Loading...") }}</div>
		<div v-if="savingInBackground" class="px-4 py-2 bg-amber-600 text-white text-sm font-medium">{{ __("The variants are being saved, please wait...") }}</div>

		<main v-if="!loading" class="flex-1 p-3 sm:p-5">
			<div class="max-w-[1500px] mx-auto grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
				<!-- The item itself, and its prices -->
				<aside class="lg:col-span-4 xl:col-span-3 space-y-4">
					<section class="card space-y-4">
						<h2 class="card-title">{{ __("Item Details") }}</h2>
						<div>
							<span class="form-lbl">{{ __("Item Type") }}</span>
							<div class="grid grid-cols-2 rounded-lg border border-gray-300 overflow-hidden text-sm font-semibold">
								<button @click="setType('standard')" :aria-pressed="product.product_type === 'standard'" class="h-10" :class="product.product_type === 'standard' ? 'bg-[#1a1a2e] text-white' : 'bg-white text-gray-800 hover:bg-gray-50'">{{ __("Normal Item") }}</button>
								<button @click="setType('combo')" :aria-pressed="product.product_type === 'combo'" class="h-10 border-s border-gray-300" :class="product.product_type === 'combo' ? 'bg-[#1a1a2e] text-white' : 'bg-white text-gray-800 hover:bg-gray-50'">{{ __("Combo") }}</button>
							</div>
						</div>
						<label class="block"><span class="form-lbl">{{ __("Arabic Name") }} *</span><input v-model="product.item_name" type="text" class="form-input" dir="rtl"/></label>
						<label class="block"><span class="form-lbl">{{ __("English Name") }}</span><input v-model="product.custom_item_name_english" type="text" class="form-input" dir="ltr"/></label>
						<label class="block"><span class="form-lbl">{{ __("Item Group") }} *</span><select v-model="product.item_group" @change="codeFamily = ''; suggestCode()" class="form-input"><option value="">{{ __("Choose the group") }}</option><option v-for="c in categories.filter((g) => !g.is_group || g.name === product.item_group)" :key="c.name" :value="c.name">{{ groupName(c) }}</option></select></label>
						<label v-if="codeFamilies.length" class="block"><span class="form-lbl">{{ __("Code Family") }}</span><select v-model="codeFamily" @change="suggestCode" class="form-input"><option value=""></option><option v-for="f in codeFamilies" :key="f.name" :value="f.name">{{ f.name }} — {{ f.family_name }}</option></select></label>
						<label class="block"><span class="form-lbl">{{ __("Item Code") }}<template v-if="!isEditing"> *</template></span><input v-model="product.item_code" :disabled="isEditing" type="text" class="form-input" dir="ltr"/></label>
						<label v-if="classifications.length" class="block"><span class="form-lbl">{{ __("Classification") }}</span><select v-model="product.custom_item_classification" class="form-input"><option value=""></option><option v-for="cl in classifications" :key="cl.name" :value="cl.name">{{ cl.name }}</option></select></label>
						<label v-if="kdsStations.length" class="block"><span class="form-lbl">{{ __("Kitchen Station") }}</span><select v-model="product.kds_station" class="form-input"><option value=""></option><option v-for="st in kdsStations" :key="st.name" :value="st.name">{{ st.name }}</option></select></label>
						<label v-if="!isVariantTemplate" class="block"><span class="form-lbl">{{ __("Stock Unit") }}</span><select v-model="product.stock_uom" :disabled="isEditing" class="form-input"><option v-if="product.stock_uom && !uoms.some((u) => u.name === product.stock_uom)" :value="product.stock_uom">{{ product.stock_uom }}</option><option v-for="u in uoms" :key="u.name" :value="u.name">{{ u.name }}</option></select></label>
						<div class="space-y-3 pt-1">
							<label v-if="product.product_type==='standard' && !hasVariants" class="flex items-start gap-2.5 text-sm text-gray-900" :class="isEditing ? 'opacity-70' : 'cursor-pointer'"><input v-model="product.is_stock_item" :disabled="isEditing" type="checkbox" class="toggle-cb"/>{{ __("Stock item: counted and received in the warehouse") }}</label>
							<label class="flex items-start gap-2.5 text-sm text-gray-900 cursor-pointer"><input v-model="product.custom_fast_sell" type="checkbox" class="toggle-cb"/>{{ __("Quick Sale") }}</label>
							<label v-if="product.product_type==='combo'" class="flex items-start gap-2.5 text-sm text-gray-900 cursor-pointer"><input v-model="product.ask_choices" type="checkbox" class="toggle-cb"/>{{ __("Show the choice screen to the cashier") }}</label>
							<label v-if="isEditing" class="flex items-start gap-2.5 text-sm cursor-pointer" :class="product.disabled ? 'text-red-700 font-bold' : 'text-gray-900'"><input v-model="product.disabled" type="checkbox" class="toggle-cb"/>{{ __("Disabled: not sold anywhere") }}</label>
						</div>
					</section>

					<section class="card">
						<h2 class="card-title">{{ __("Prices") }}</h2>
						<p v-if="isVariantTemplate" class="text-sm text-gray-700 mt-1">{{ __("Each variant has its own prices, from the price button beside it.") }}</p>
						<template v-else>
							<p class="text-sm text-gray-700 mt-1 mb-3">{{ __("Leave a price list empty when the item has no price on it.") }}</p>
							<label v-for="(row, i) in itemPrices" :key="row.price_list + i" class="flex items-center justify-between gap-3 mb-2 text-sm font-semibold text-gray-900"><bdi>{{ row.price_list }}</bdi><input v-model="row.price" type="number" min="0" step="any" dir="ltr" placeholder="—" class="w-28 h-10 px-3 rounded-lg border border-gray-300 text-center text-base font-bold text-gray-900 focus:ring-2 focus:ring-blue-500"/></label>
						</template>
					</section>
				</aside>

				<!-- What it is made of -->
				<div class="lg:col-span-8 xl:col-span-9 space-y-4">
					<section v-if="product.product_type==='combo'" class="card">
						<ComboSections :sections="product.sections" :items="itemInfo" :price-lists="usedPriceLists" :item-code="product.item_code || ''" :read-sections="readSections" :load-variants="variantsOf" @items="learn"/>
					</section>

					<ItemRows v-if="hasRecipe" :title="__('Recipe')" :hint="__('What leaves the stock when one of this item is sold.')" :empty="__('No recipe: selling this item takes nothing out of stock.')" :rows="recipeRows" :items="itemInfo" materials
						@add="addRows(recipeRows, 'stock', __('Add materials to the recipe'))" @copy="copyRecipe" @replace="replaceRow($event, 'stock')">
						<template #row="{ row }">
							<label class="flex items-center gap-2 text-sm text-gray-800 cursor-pointer" :title="__('The cashier sees it in the item and can ask for the item without it.')"><input v-model="row.show_in_pos" type="checkbox" class="toggle-cb"/>{{ __("Shown in the POS") }}</label>
							<label class="flex items-center gap-2 text-sm text-gray-800 cursor-pointer" :title="__('A basic part: the cashier cannot remove it.')"><input v-model="row.custom_is_fixed" type="checkbox" class="toggle-cb"/>{{ __("Fixed") }}</label>
							<ToolButton v-if="itemInfo[row.item_code]?.uom && row.uom && row.uom !== itemInfo[row.item_code].uom" icon="check" @click="row.uom = itemInfo[row.item_code].uom">{{ __("Write it in {0}", [itemInfo[row.item_code].uom]) }}</ToolButton>
						</template>
					</ItemRows>

					<section v-if="product.product_type==='standard' && !product.is_stock_item && !recipeRows.length" class="card">
					<div class="flex items-center justify-between mb-5 pb-2 border-b-2 border-gray-200">
						<span class="text-sm font-bold text-gray-900">{{ __('Variants') }}</span>
						<label class="flex items-center gap-2" dir="ltr"><input v-model="hasVariants" type="checkbox" class="toggle-cb"/></label>
					</div>
					<template v-if="hasVariants">
						<!-- Attributes -->
						<div class="rounded-xl border border-gray-200 mb-4">
							<div class="flex items-center justify-between px-4 py-3 border-b border-gray-100 text-xs font-semibold text-gray-900"><span>{{ __('Attributes') }}</span><button @click="showAddAttributeDialog=true" class="p-1 rounded text-blue-600 hover:bg-blue-50"><svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"/></svg></button></div>
							<div class="p-3">
								<div v-if="product.attributes.length===0" class="text-center text-xs text-gray-400 py-4">{{ __('No attributes yet') }}</div>
								<div v-for="(attr,idx) in product.attributes" :key="attr.attribute" class="bg-gray-50 rounded-lg border border-gray-200 p-3 mb-2">
									<div class="flex items-center gap-2"><span class="w-5 h-5 rounded-full bg-blue-500 text-white text-[10px] flex items-center justify-center font-bold">{{ idx+1 }}</span><strong class="text-xs">{{ attr.attribute }}</strong><button @click="removeAttribute(attr)" class="ms-auto p-1 text-red-500 hover:bg-red-50 rounded"><svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg></button></div>
									<div class="mt-2 flex flex-wrap gap-1"><span v-for="val in attr.values" :key="val" class="px-2 py-0.5 rounded-full border border-gray-300 text-[10px] text-gray-600">{{ val }}</span></div>
								</div>
							</div>
						</div>
						<!-- Combinations Counter -->
						<div v-if="product.attributes.length >= 2 && expectedVariantsCount > 0" class="bg-blue-50 border border-blue-200 rounded-lg px-3 py-2 mb-4 flex items-center gap-2 text-xs text-blue-700">
							<svg class="w-4 h-4 text-blue-500 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
							{{ __('This will make') }} {{ expectedVariantsCount }} {{ __('variants from the attributes') }}
						</div>
						<!-- Variants List -->
						<div class="rounded-xl border border-gray-200 mb-4">
							<div class="flex items-center justify-between px-4 py-3 border-b border-gray-100 text-xs font-semibold text-gray-900">
								<div class="flex items-center gap-2">
									<span>{{ __('Variants') }}</span>
									<span v-if="product.variants.length" class="bg-gray-100 text-gray-500 text-[10px] font-medium px-1.5 py-0.5 rounded-full">{{ product.variants.length }}</span>
								</div>
								<button @click="generateAllVariants" :disabled="product.attributes.length===0" class="px-2 py-1 rounded text-xs text-blue-600 hover:bg-blue-50 disabled:opacity-40" :title="isEditing ? __('Adds only the variants that are missing') : ''">{{ isEditing ? __('Make the missing ones') : __('Make all') }}</button>
							</div>
							<div class="p-2">
								<div v-if="product.variants.length===0" class="text-center text-xs text-gray-400 py-6">{{ __('Add the attributes, then click Make all') }}</div>

								<!-- Nested attribute tree -->
								<template v-if="product.variants.length > 0">
									<div v-for="(row, idx) in flatVariantTree" :key="idx">

										<!-- ── Group header ── -->
										<div v-if="row.type==='group'"
											@click="toggleGroup(row.key)"
											:style="`margin-inline-start: ${row.level * 16}px`"
											:class="['flex items-center gap-2 px-2 py-1.5 rounded-lg cursor-pointer select-none mt-1.5 mb-0.5 border',
												row.level===0 ? 'bg-[#1a1a2e]/5 border-[#1a1a2e]/10' :
												row.level===1 ? 'bg-blue-50/60 border-blue-100' :
												'bg-gray-50 border-gray-100']"
										>
											<svg :class="['w-3 h-3 flex-shrink-0 text-gray-400 transition-transform duration-150', row.collapsed ? '-rotate-90' : '']" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M19 9l-7 7-7-7"/></svg>
											<span :class="['text-[10px] font-semibold px-1.5 py-0.5 rounded-full leading-none',
												row.level===0 ? 'bg-[#1a1a2e] text-white' :
												row.level===1 ? 'bg-blue-500 text-white' :
												'bg-gray-400 text-white']">{{ row.attr }}</span>
											<span :class="['text-xs font-semibold truncate',
												row.level===0 ? 'text-[#1a1a2e]' :
												row.level===1 ? 'text-blue-800' :
												'text-gray-700']">{{ row.label }}</span>
											<span class="ms-auto text-[10px] text-gray-400 bg-white border border-gray-200 rounded-full px-1.5 leading-5 flex-shrink-0">{{ row.count }}</span>
										</div>

										<!-- ── Leaf variant row ── -->
										<div v-else-if="row.type==='leaf'"
											:style="`margin-inline-start: ${row.level * 16}px`"
											:class="['flex items-center gap-2 bg-white rounded-lg border border-gray-200 px-2.5 py-2 mb-0.5 hover:border-blue-200 hover:bg-blue-50/30 transition-colors', row.variant.disabled ? 'opacity-50' : '']"
										>
											<!-- Attribute chip + value -->
											<div class="flex-1 min-w-0 flex items-center gap-1.5">
												<span class="text-[9px] font-semibold bg-gray-100 text-gray-500 px-1.5 py-0.5 rounded-full flex-shrink-0 whitespace-nowrap">{{ row.attrName }}</span>
												<span class="text-xs font-medium text-gray-800 truncate">{{ row.label }}</span>
											</div>
											<!-- New variant: code input -->
											<input v-if="!row.variant.isExisting" v-model="row.variant.item_code" class="form-input !py-1 text-xs w-24 flex-shrink-0" dir="ltr" :placeholder="__('Code')"/>
											<!-- Prices (read-only): one rate per price list, edited
											     only via the prices dialog so a single number can
											     never be stamped across every list. -->
											<div class="flex items-center gap-1 flex-shrink-0 max-w-[190px] overflow-hidden" dir="ltr">
												<span v-if="!variantPriceSummary(row.variant)" class="text-[10px] text-amber-600 italic whitespace-nowrap">{{ __('No price') }}</span>
												<span v-else class="text-[10px] text-gray-600 font-medium truncate" :title="variantPriceSummary(row.variant)">{{ variantPriceSummary(row.variant) }}</span>
											</div>
											<!-- Actions -->
											<div class="flex items-center gap-0.5 flex-shrink-0">
												<button @click="openVariantPricesDialog(row.variant)" class="p-1.5 rounded-lg hover:bg-green-50 text-green-600" :title="__('Prices')">
													<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
												</button>
												<!-- Packaging: amber = own packaging (replaces the template's), grey = follows the template -->
												<button v-if="row.variant.isExisting" @click="openVariantPackagingDialog(row.variant)"
													:class="['p-1.5 rounded-lg relative', row.variant.pkgOwn ? 'text-amber-600 bg-amber-50 hover:bg-amber-100' : 'text-gray-400 hover:text-gray-600 hover:bg-gray-100']"
													:title="row.variant.pkgOwn ? __('Packaging: its own') : __('Packaging: same as the main item')">
													<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 11V7a4 4 0 00-8 0v4M5 9h14l1 12H4L5 9z"/></svg>
													<span v-if="row.variant.pkgDirty" class="absolute -top-0.5 -end-0.5 w-1.5 h-1.5 rounded-full bg-blue-500"></span>
												</button>
												<button @click="openRecipeDialog(row.variant)" :disabled="!row.variant.item_code" class="p-1.5 rounded-lg hover:bg-blue-50 text-blue-500 disabled:opacity-30" :title="__('Recipe')">
													<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19.428 15.428a2 2 0 00-1.022-.547l-2.387-.477a6 6 0 00-3.86.517l-.318.158a6 6 0 01-3.86.517L6.05 15.21a2 2 0 00-1.806.547M8 4h8l-1 1v5.172a2 2 0 00.586 1.414l5 5c1.26 1.26.367 3.414-1.415 3.414H4.828c-1.782 0-2.674-2.154-1.414-3.414l5-5A2 2 0 009 10.172V5L8 4z"/></svg>
												</button>
												<button @click="row.variant.show_bundle=!row.variant.show_bundle"
													:class="['p-1.5 rounded-lg', row.variant.show_bundle ? 'text-amber-500 bg-amber-50' : 'text-gray-300 hover:text-gray-500 hover:bg-gray-100']"
													:title="__('Show in the POS')">
													<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4"/></svg>
												</button>
												<!-- Disable / enable existing variant -->
											<button v-if="row.variant.isExisting" @click="row.variant.disabled = !row.variant.disabled"
												:class="['p-1.5 rounded-lg', row.variant.disabled ? 'text-red-500 bg-red-50' : 'text-gray-300 hover:text-gray-500 hover:bg-gray-100']"
												:title="row.variant.disabled ? __('Disabled: click to enable') : __('Enabled: click to disable')">
												<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M18.364 5.636a9 9 0 11-12.728 0M12 3v9"/></svg>
											</button>
											<button v-if="!row.variant.isExisting" @click="removeVariantByName(row.variant.name)" class="p-1.5 rounded-lg hover:bg-red-50 text-red-400 hover:text-red-600" :title="__('Delete')">
													<svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg>
												</button>
											</div>
										</div>

									</div>
								</template>

								<button @click="addVariantManually" class="mt-3 w-full py-1.5 border border-dashed border-gray-300 rounded-lg text-xs text-gray-500 hover:text-blue-600 hover:border-blue-300 transition-colors">+ {{ __('Add a variant') }}</button>
							</div>
						</div>
					</template>
					<p v-else class="text-sm text-gray-700">{{ __("Switch this on for an item with sizes or types.") }}</p>

					</section>

					<div v-if="!product.is_stock_item" class="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
						<ItemRows v-for="pt in packagingTypes" :key="pt.key" :title="`${__('Packaging')}: ${pt.label}`" :empty="__('No packaging for these orders.')" :rows="getPackagingList(pt.key)" :items="itemInfo"
							@add="addRows(getPackagingList(pt.key), 'stock', `${__('Packaging')}: ${pt.label}`)" @copy="copyPackaging(pt)" @replace="replacePackaging(pt, $event)">
							<template #tools><ToolButton v-if="getPackagingList(pt.key).length" icon="corner-up-left" @click="copyToOther(pt)">{{ __("Copy to {0}", [otherPackaging(pt).label]) }}</ToolButton></template>
						</ItemRows>
					</div>
					<div v-if="hasVariants && variantsWithOwnPackaging.length" class="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">
						<p class="font-bold">{{ __("{0} variants have their own packaging, the packaging above is not used for them.", [variantsWithOwnPackaging.length]) }}</p>
						<p class="my-2">{{ variantsWithOwnPackaging.map((v) => v.name).join("، ") }}</p>
						<ToolButton @click="makeAllVariantsFollowTemplate">{{ __("Use this packaging for all the variants") }}</ToolButton>
					</div>

					<!-- Extras the cashier can add, each at its own price and with its own recipe -->
					<section v-if="!product.is_stock_item" class="card">
						<h2 class="card-title">{{ __("Add-ons") }} <span v-if="product.addons.length" class="text-sm font-semibold text-gray-600">({{ product.addons.length }})</span></h2>
						<p class="text-sm text-gray-700 mt-0.5 mb-3">{{ __("Extras the cashier can add to this item, each at its own price.") }}</p>
						<label v-if="product.addons.length || product.addons_label" class="block mb-3 max-w-md"><span class="form-lbl">{{ __("Title of the add-ons") }}</span><input v-model="product.addons_label" type="text" class="form-input"/></label>
						<div v-for="(a, i) in product.addons" :key="a.item_code + i" class="py-3 border-t border-gray-100 flex flex-wrap items-center gap-x-4 gap-y-2">
							<div class="flex-1 min-w-[180px]"><ItemName :item="itemInfo[a.item_code] || a"/></div>
							<label class="flex items-center gap-2 text-sm text-gray-800">{{ __("Price") }}<input v-model.number="a.price" type="number" min="0" step="any" dir="ltr" class="w-24 h-9 px-2 rounded-lg border border-gray-300 text-center text-sm font-semibold text-gray-900"/></label>
							<template v-if="hasVariants">
								<select v-model="a.applicable_attribute" class="form-input !w-40"><option value="">{{ __("All sizes") }}</option><option v-for="at in product.attributes" :key="at.attribute" :value="at.attribute">{{ at.attribute }}</option></select>
								<select v-if="a.applicable_attribute" v-model="a.applicable_value" class="form-input !w-40"><option value="">{{ __("All values") }}</option><option v-for="av in (product.attributes.find((at) => at.attribute === a.applicable_attribute)?.values || [])" :key="av" :value="av">{{ av }}</option></select>
							</template>
							<ToolButton icon="trash-2" danger :title="__('Delete')" :aria-label="__('Delete')" @click="product.addons.splice(i, 1)"/>
						</div>
						<ToolButton icon="plus" primary @click="addAddons">{{ __("Add") }}</ToolButton>
					</section>
				</div>
			</div>
		</main>
		</template>

		<!-- DIALOGS -->
		<!-- Recipe -->
		<div v-if="showRecipeDialog" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
			<div class="w-full max-w-xl bg-white rounded-xl shadow-2xl">
				<div class="flex items-center justify-between border-b px-5 py-3"><h3 class="text-sm font-bold">{{ __('Recipe of:') }} {{ currentRecipeItem }}</h3><button @click="showRecipeDialog=false" class="p-1 rounded-lg text-gray-500 hover:bg-gray-100"><svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg></button></div>
				<div class="p-5 max-h-[60vh] overflow-y-auto">
					<div v-for="(ing,i) in recipe.ingredients" :key="i" class="mb-2 rounded-lg border border-gray-100 bg-gray-50/60 p-2">
						<!-- Item (searchable, full width) -->
						<div class="mb-1.5">
							<SelectInput
								v-model="ing.item_code"
								:options="rawMaterialOptions"
								:searchable="true"
								:search-placeholder="__('Search for a material')"
								:placeholder="__('Choose')"
								:no-results-text="__('No results')"
								@change="onIngredientSelect(ing)"
							/>
						</div>
						<!-- Qty + UOM + POS + delete -->
						<div class="flex items-center gap-2">
							<input v-model.number="ing.qty" type="number" min="0.01" step="0.01" class="form-input !py-1 text-xs w-20" dir="ltr"/>
							<select v-model="ing.uom" class="form-input !py-1 text-xs w-24"><option v-for="u in uoms" :key="u.name" :value="u.name">{{ u.name }}</option></select>
							<label class="flex items-center gap-1 text-[10px] whitespace-nowrap"><input v-model="ing.show_in_pos" type="checkbox" class="toggle-cb"/>POS</label>
							<label class="flex items-center gap-1 text-[10px] whitespace-nowrap" :title="__('A basic part: the cashier cannot remove it.')"><input v-model="ing.custom_is_fixed" type="checkbox" class="toggle-cb"/>{{ __('Fixed') }}</label>
							<button @click="recipe.ingredients.splice(i,1)" class="ms-auto p-1 text-red-500 hover:bg-red-50 rounded"><svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg></button>
						</div>
					</div>
					<button @click="recipe.ingredients.push({item_code:'',item_name:'',qty:1,uom:'Unit',show_in_pos:true})" class="mt-2 text-xs text-blue-600 hover:underline">+ {{ __('Add a material') }}</button>
				</div>
				<div class="flex items-center gap-2 border-t px-5 py-3">
					<button v-if="canDuplicateRecipe" @click="duplicateRecipeToAllVariants" :disabled="savingRecipe" class="px-3 py-2 rounded-lg text-sm font-medium text-indigo-600 bg-indigo-50 hover:bg-indigo-100 disabled:opacity-50" :title="__('Copy this recipe to every variant')">⧉ {{ __('Copy to all variants') }}</button>
					<div class="flex-1"></div>
					<button @click="showRecipeDialog=false" class="px-4 py-2 rounded-lg text-sm text-gray-600 hover:bg-gray-100">{{ __('Cancel') }}</button>
					<button @click="saveRecipe" :disabled="savingRecipe" class="px-4 py-2 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600 disabled:opacity-50">{{ __('Save Recipe') }}</button>
				</div>
			</div>
		</div>
		<!-- Add Attribute -->
		<div v-if="showAddAttributeDialog" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
			<div class="w-full max-w-sm bg-white rounded-xl shadow-2xl">
				<div class="border-b px-5 py-3"><h3 class="text-sm font-bold">{{ __('Add an attribute') }}</h3></div>
				<div class="p-5 space-y-4">
					<div><label class="form-lbl">{{ __('Attribute Name') }}</label><select v-model="newAttribute.name" @change="onAttrNameSelect" class="form-input"><option value="">{{ __('Choose...') }}</option><option v-for="n in availableAttributeNames" :key="n" :value="n">{{ n }}</option></select></div>
					<div><label class="form-lbl">{{ __('Values (separated by commas)') }}</label><input v-model="newAttribute.values" type="text" :placeholder="__('Small, Medium, Large')" class="form-input"/></div>
				</div>
				<div class="flex justify-end gap-2 border-t px-5 py-3"><button @click="showAddAttributeDialog=false" class="px-4 py-2 rounded-lg text-sm text-gray-600 hover:bg-gray-100">{{ __('Cancel') }}</button><button @click="addAttribute" class="px-4 py-2 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600">{{ __('Add') }}</button></div>
			</div>
		</div>
		<!-- Add New Variant (pick one value per attribute) -->
		<div v-if="showNewVariantDialog" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
			<div class="w-full max-w-sm bg-white rounded-xl shadow-2xl">
				<div class="border-b px-5 py-3"><h3 class="text-sm font-bold">{{ __('Add a new variant') }}</h3></div>
				<div class="p-5 space-y-3">
					<div v-for="(a, ai) in product.attributes" :key="a.attribute">
						<label class="form-lbl">{{ a.attribute }}</label>
						<input v-model="newVariantSelections[a.attribute]" :list="'attrvals-' + ai" class="form-input" :placeholder="__('Write a value or choose one')" />
						<datalist :id="'attrvals-' + ai">
							<option v-for="val in a.values" :key="val" :value="val"></option>
						</datalist>
					</div>
				</div>
				<div class="flex justify-end gap-2 border-t px-5 py-3"><button @click="showNewVariantDialog=false" class="px-4 py-2 rounded-lg text-sm text-gray-600 hover:bg-gray-100">{{ __('Cancel') }}</button><button @click="confirmNewVariant" class="px-4 py-2 rounded-lg bg-blue-500 text-white text-sm font-medium hover:bg-blue-600">{{ __('Add') }}</button></div>
			</div>
		</div>

		<!-- Variant Prices Dialog -->
		<div v-if="showVariantPricesDialog" class="fixed inset-0 z-[60] flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
			<div class="bg-white rounded-2xl shadow-2xl w-full max-w-md overflow-hidden animate-in fade-in zoom-in duration-200 text-right" dir="rtl">
				<div class="bg-[#1a1a2e] p-5 flex items-center justify-between text-white">
					<div class="flex items-center gap-3">
						<div class="w-10 h-10 rounded-full bg-green-500/20 flex items-center justify-center">
							<svg class="w-5 h-5 text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
						</div>
						<div>
							<h3 class="font-bold">{{ __('Variant Prices') }}</h3>
							<p class="text-[10px] text-gray-300 uppercase tracking-wider text-left" dir="ltr">{{ currentVariantForPrices?.name }}</p>
						</div>
					</div>
					<button @click="showVariantPricesDialog=false" class="p-2 hover:bg-[#2d2d4e] rounded-full transition-colors"><svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg></button>
				</div>
				<div class="p-6 max-h-[60vh] overflow-y-auto">
					<div v-if="currentVariantPrices.length===0" class="text-center py-8 text-gray-400 text-sm italic">{{ __('Click + to add a price') }}</div>
					<div v-for="(p,idx) in currentVariantPrices" :key="idx" class="flex items-center gap-2 mb-3 bg-gray-50 p-3 rounded-xl border border-gray-100">
						<select v-model="p.price_list" class="form-input flex-1 !py-2 text-xs">
							<option v-for="pl in priceLists" :key="pl.name" :value="pl.name">{{ pl.name }}</option>
						</select>
						<div class="flex items-center gap-1 w-28">
							<input v-model.number="p.price" type="number" min="0" class="form-input !py-2 text-xs text-center font-bold text-blue-600" dir="ltr"/>
							<span class="text-[9px] text-gray-400 font-bold">{{ getCurrencySymbol("EGP") }}</span>
						</div>
						<button @click="removeVariantPriceRow(idx)" class="p-1.5 text-red-500 hover:bg-red-50 rounded-lg transition-colors"><svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg></button>
					</div>
					<button @click="addVariantPriceRow" class="mt-2 w-full py-2 border-2 border-dashed border-gray-200 rounded-xl text-xs font-semibold text-gray-500 hover:border-blue-400 hover:text-blue-500 transition-all flex items-center justify-center gap-2">
						<svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4"/></svg>
						{{ __('Add a price on another list') }}
					</button>
				</div>
				<div class="p-4 bg-gray-50 border-t border-gray-100 flex justify-end gap-3">
					<button @click="showVariantPricesDialog=false" class="px-5 py-2 text-sm font-semibold text-gray-600 hover:bg-gray-200 rounded-xl transition-colors">{{ __('Cancel') }}</button>
					<button @click="saveVariantPrices" class="px-6 py-2 bg-[#1a1a2e] text-white text-sm font-semibold rounded-xl hover:bg-[#2d2d4e] shadow-lg transition-all">{{ __('Save Prices') }}</button>
				</div>
			</div>
		</div>

		<!-- Variant Packaging Dialog -->
		<div v-if="showVariantPackagingDialog" class="fixed inset-0 z-[60] flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
			<div class="bg-white rounded-2xl shadow-2xl w-full max-w-md overflow-hidden text-right" dir="rtl">
				<div class="bg-[#1a1a2e] p-5 flex items-center justify-between text-white">
					<div>
						<h3 class="font-bold">{{ __('Variant Packaging') }}</h3>
						<p class="text-[11px] text-gray-200">{{ currentVariantForPackaging?.name }} <span dir="ltr" class="text-gray-300">({{ currentVariantForPackaging?.item_code }})</span></p>
					</div>
					<button @click="showVariantPackagingDialog=false" class="p-2 hover:bg-[#2d2d4e] rounded-full"><svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg></button>
				</div>
				<div class="p-5 max-h-[60vh] overflow-y-auto">
					<!-- Follow template / own -->
					<label class="flex items-start gap-2 mb-2 cursor-pointer">
						<input type="radio" :checked="!variantPackagingDraft.own" @change="setVariantPackagingOwn(false)" class="mt-0.5"/>
						<span class="text-xs">
							<span class="font-semibold text-gray-800">{{ __('Same as the main item') }}</span>
							<span class="block text-[11px] text-gray-500">{{ __('The POS uses the packaging of the main item for this variant') }}</span>
						</span>
					</label>
					<label class="flex items-start gap-2 mb-4 cursor-pointer">
						<input type="radio" :checked="variantPackagingDraft.own" @change="setVariantPackagingOwn(true)" class="mt-0.5"/>
						<span class="text-xs">
							<span class="font-semibold text-gray-800">{{ __('Its own packaging') }}</span>
							<span class="block text-[11px] text-gray-500">{{ __('For example a box of another size. It replaces the packaging of the main item.') }}</span>
						</span>
					</label>

					<!-- Template packaging (read-only) when following it -->
					<div v-if="!variantPackagingDraft.own" class="rounded-lg border border-gray-200 bg-gray-50 p-3 text-xs space-y-1.5">
						<div v-for="pt in packagingTypes" :key="pt.key">
							<span class="font-semibold text-gray-700">{{ pt.icon }} {{ pt.label }}:</span>
							<span class="text-gray-600"> {{ packagingSummary(getPackagingList(pt.key)) || __('None') }}</span>
						</div>
					</div>

					<!-- Own packaging lists -->
					<template v-else>
						<div v-for="pt in packagingTypes" :key="pt.key" class="mb-3">
							<div class="text-xs font-semibold text-gray-700 mb-1.5">{{ pt.icon }} {{ pt.label }}</div>
							<div v-for="(pkg,idx) in variantPackagingList(pt.key)" :key="idx" class="mb-2 rounded-lg border border-gray-100 bg-gray-50/60 p-2">
								<div class="mb-1.5">
									<SelectInput
										v-model="pkg.item_code"
										:options="packagingOptions"
										:searchable="true"
										:search-placeholder="__('Search for an item')"
										:placeholder="__('Choose')"
										:no-results-text="__('No results')"
									/>
								</div>
								<div class="flex items-center gap-2">
									<span class="text-[10px] text-gray-400">{{ __('Quantity') }}</span>
									<input v-model.number="pkg.qty" type="number" min="1" class="form-input !py-1 text-xs w-16" dir="ltr"/>
									<button @click="variantPackagingList(pt.key).splice(idx,1)" class="ms-auto p-1 text-red-500 hover:bg-red-50 rounded"><svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg></button>
								</div>
							</div>
							<button @click="variantPackagingList(pt.key).push({ item_code: '', qty: 1 })" class="text-xs text-blue-600 hover:underline">+ {{ __('Add') }}</button>
						</div>
					</template>
				</div>
				<div class="p-4 bg-gray-50 border-t border-gray-100 flex items-center justify-between gap-3">
					<span class="text-[10px] text-gray-400">{{ __('Saved together with the item') }}</span>
					<div class="flex gap-2">
						<button @click="showVariantPackagingDialog=false" class="px-4 py-2 text-sm font-semibold text-gray-600 hover:bg-gray-200 rounded-xl">{{ __('Cancel') }}</button>
						<button @click="applyVariantPackaging" class="px-5 py-2 bg-[#1a1a2e] text-white text-sm font-semibold rounded-xl hover:bg-[#2d2d4e]">{{ __('Done') }}</button>
					</div>
				</div>
			</div>
		</div>

		<EditorDialogs/>

		<!-- Review before saving -->
		<div v-if="review.show" class="fixed inset-0 z-[70] flex items-center justify-center p-4 bg-black/50">
			<div class="bg-white rounded-2xl shadow-2xl w-full max-w-2xl max-h-[85vh] flex flex-col overflow-hidden">
				<div class="px-6 py-4 border-b border-gray-200">
					<h3 class="text-lg font-bold text-gray-900">{{ __('Review before saving') }}</h3>
					<p class="text-sm text-gray-700">{{ product.item_name }} <span dir="ltr">({{ product.item_code }})</span></p>
				</div>
				<div class="p-6 overflow-y-auto space-y-3 text-sm">
					<div v-for="(m,i) in review.errors" :key="'e'+i" class="px-3 py-2 rounded-lg bg-red-50 border border-red-200 text-red-800 font-semibold">{{ m }}</div>
					<div v-for="(m,i) in review.warnings" :key="'w'+i" class="px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-amber-900">{{ m }}</div>
					<table v-if="review.changes.length" class="w-full text-sm text-gray-900">
						<thead><tr class="border-b border-gray-200 text-gray-600"><th class="py-2 text-start">{{ __('Field') }}</th><th v-if="isEditing" class="py-2 text-start">{{ __('Before') }}</th><th class="py-2 text-start">{{ isEditing ? __("After") : __("Value") }}</th></tr></thead>
						<tbody>
							<tr v-for="(c,i) in review.changes" :key="'c'+i" class="border-b border-gray-100 align-top">
								<td class="py-2 pe-3"><div class="text-xs text-gray-500">{{ c.area }}</div>{{ c.label }}</td>
								<td v-if="isEditing" class="py-2 pe-3 text-gray-600">{{ c.from || '—' }}</td>
								<td class="py-2 font-semibold">{{ c.to || '—' }}</td>
							</tr>
						</tbody>
					</table>
				</div>
				<div class="px-6 py-4 border-t border-gray-200 flex justify-end gap-3">
					<button @click="review.show=false" class="px-4 py-2 rounded-lg text-sm font-medium text-gray-800 border border-gray-300 hover:bg-gray-50">{{ __('Back to editing') }}</button>
					<button @click="confirmReview" :disabled="review.errors.length>0" class="px-5 py-2 rounded-lg text-sm font-bold text-white bg-[#1a1a2e] hover:bg-[#2d2d4e] disabled:opacity-40">{{ __('Save') }}</button>
				</div>
			</div>
		</div>

		<!-- Toast -->
		<div v-if="toast.show" :class="['fixed bottom-6 start-1/2 -translate-x-1/2 z-[60] px-5 py-3 rounded-xl shadow-lg text-sm font-medium text-white transition-all',toast.color==='error'?'bg-red-500':toast.color==='warning'?'bg-amber-500':'bg-emerald-500']">{{ toast.message }}</div>
	</div>
</template>

<script setup>
import { call, FeatherIcon } from "frappe-ui"
import { ref, reactive, computed, onBeforeUnmount, onMounted, shallowRef, watch } from "vue"
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from "vue-router"
import LanguageSwitcher from "@/components/common/LanguageSwitcher.vue"
import SelectInput from "@/components/common/SelectInput.vue"
import ComboSections from "@/components/product-editor/ComboSections.vue"
import EditorDialogs from "@/components/product-editor/EditorDialogs.vue"
import ItemName from "@/components/product-editor/ItemName.vue"
import ItemRows from "@/components/product-editor/ItemRows.vue"
import ToolButton from "@/components/product-editor/ToolButton.vue"
import { ask, keptQuantity, pickItems } from "@/components/product-editor/useEditorDialogs"
import { getCurrencySymbol } from "@/utils/currency"
import { useLocale } from "@/composables/useLocale"
import { extraPriceText, extraPrices, toRows } from "@/utils/comboSections"
import { listChanges } from "@/utils/itemChanges"

// Wrapper: converts frappeCall({ method, args }) → frappe-ui call(method, args)
async function frappeCall({ method, args }) {
	const result = await call(method, args || {})
	return { message: result }
}

const route = useRoute()
const router = useRouter()
const { dir, isRTL } = useLocale()
const brokenImages = reactive({}) // pictures whose file is gone

// =========================================================================
// State
// =========================================================================
const loading = ref(false)
const saving = ref(false)
const savingInBackground = ref(false)
const isEditing = ref(false)
const hasVariants = ref(false)
const itemId = computed(() => route.params.itemId || null)
const isDeskMode = new URLSearchParams(window.location.search).get("desk") === "1"

// List state
const listItems = ref([])
const listLoading = ref(false)
const listSearch = ref("")
const listFilterGroup = ref("")
const listFilterClassification = ref("")
const listFilterType = ref("")
const listShowDisabled = ref(false)
const listCounts = ref({})
const PRICE_LIST_KEY = "product_editor_price_list"
const listPriceList = ref(readPriceList())
function readPriceList() {
	try { return localStorage.getItem(PRICE_LIST_KEY) || "" } catch { return "" }
}
function rememberPriceList() {
	try { localStorage.setItem(PRICE_LIST_KEY, listPriceList.value) } catch { /* storage blocked */ }
	loadListItems()
}
const typeCount = (type) => (listCounts.value[type] === undefined ? "" : ` (${listCounts.value[type]})`)
const listStart = ref(0)
const listPageLength = 20
const listTotal = ref(0)
let listSearchTimer = null

const mode = ref("list") // 'list' | 'editor'

const product = reactive({
	item_code: null, item_name: "", custom_item_name_arabic: "", item_group: "",
	standard_rate: 0, image: "", product_type: "standard",
	custom_item_name_english: "", custom_fast_sell: false, disabled: false,
	kds_station: "", is_stock_item: false, stock_uom: "", ask_choices: true,
	attributes: [], variants: [], sections: [], addons: [], addons_label: "",
	packaging_dinein: [], packaging_takeaway: [],
	custom_item_classification: "",
})

const kdsStations = ref([])
const recipeRows = ref([])
const itemInfo = ref({}) // every item used on the page: {code: what the server knows, or null}
const review = reactive({ show: false, errors: [], warnings: [], changes: [] })
let suggestedCode = ""
// Some groups (packaging) have several code series: the user picks one of these families
const codeFamilies = ref([])
const codeFamily = ref("")
let loadedItem = null // as the server had it: { modified, item_name, isCombo }
const loadedState = shallowRef(null) // the item as it was opened, to tell what changed
let saved = false // the page may be left: what was on it is saved
const COPY_MARK = __("(copy)")

const packagingItems = ref([])
const packagingOptions = computed(() => packagingItems.value.map((pi) => ({
	value: pi.item_code,
	label: (pi.item_name || pi.item_code) + (pi.enabled_item_bundle ? " 📦" : ""),
	subtitle: pi.item_code,
})))
// Takeaway, delivery and Talabat share one list, saved to both packaging_takeaway and packaging_delivery
const packagingTypes = computed(() => [
	{ key: "takeaway", label: __("Takeaway, delivery and Talabat") },
	{ key: "dinein", label: __("Dine In") },
])

const priceLists = ref([])
const itemPrices = ref([])
const categories = ref([])
const classifications = ref([])
const availableAttributes = ref([])

const showAddAttributeDialog = ref(false)
const newAttribute = reactive({ name: "", values: "" })

const showVariantPricesDialog = ref(false)
const currentVariantForPrices = ref(null)
const currentVariantPrices = ref([])

const showRecipeDialog = ref(false)
const savingRecipe = ref(false)
const currentRecipeItem = ref(null)
const recipe = reactive({ bundle_name: null, ingredients: [] })
const rawMaterials = ref([])
const rawMaterialOptions = computed(() => rawMaterials.value.map((rm) => ({
	value: rm.item_code,
	label: rm.item_name || rm.item_code,
	subtitle: rm.item_code,
})))
const uoms = ref([])
let defaultUom = ""

const showNewVariantDialog = ref(false)
const newVariantSelections = reactive({})
const toast = reactive({ show: false, message: "", color: "success" })

// =========================================================================
// Computed
// =========================================================================
const productTypeLabel = computed(() => {
	if (product.product_type === "combo") return __("Combo")
	if (hasVariants.value) return __("Item with variants")
	return product.is_stock_item ? __("Stock Item") : __("Normal Item")
})

const canSave = computed(() => !!(product.item_name && product.item_group))

const isVariantTemplate = computed(() => product.product_type === "standard" && hasVariants.value)
const hasRecipe = computed(() => product.product_type === "standard" && !hasVariants.value && !product.is_stock_item)
// The lists on sale, and any other one the item already has a price on
const usedPriceLists = computed(() => [...new Set([...priceLists.value.map((p) => p.name), ...itemPrices.value.map((p) => p.price_list)])].map((name) => ({ name })))
const unsaved = computed(() => {
	if (mode.value !== "editor" || loading.value) return false
	if (!isEditing.value) return !!product.item_name
	return !!loadedState.value && (listChanges(snapshot(loadedState.value), snapshot(currentState())).length > 0 || product.variants.some((v) => v.pkgDirty || !v.isExisting))
})

function groupName(group) {
	const g = typeof group === "string" ? categories.value.find((c) => c.name === group) : group
	return (g && (isRTL.value ? g.ar : g.en)) || g?.name || group
}

// "Mumo 35 · Talabat 40" — empty string when the variant has no price at all.
function variantPriceSummary(variant) {
	return (variant.prices || [])
		.filter((p) => p.price_list)
		.map((p) => `${p.price_list} ${p.price ?? 0}`)
		.join(" · ")
}

const availableAttributeNames = computed(() => availableAttributes.value.map((a) => a.name))

const collapsedGroups = reactive({})

function toggleGroup(key) {
	collapsedGroups[key] = !collapsedGroups[key]
}

const flatVariantTree = computed(() => {
	if (!product.variants.length) return []
	const attrs = product.attributes
	if (!attrs.length) return product.variants.map(v => ({ type: 'leaf', variant: v, level: 0, label: v.name }))

	const rows = []

	function buildRows(variants, attrIdx, pathKey) {
		if (!variants.length) return
		const attr = attrs[attrIdx]
		if (!attr) {
			variants.forEach(v => rows.push({ type: 'leaf', variant: v, level: attrIdx, label: v.name }))
			return
		}
		const isLastAttr = attrIdx === attrs.length - 1
		const groups = {}
		const order = []
		variants.forEach(v => {
			const val = (v.attributes && v.attributes[attr.attribute]) || v.name || '?'
			if (!groups[val]) { groups[val] = []; order.push(val) }
			groups[val].push(v)
		})
		const sortedVals = attr.values
			? [...attr.values.filter(val => groups[val]), ...order.filter(val => !(attr.values || []).includes(val))]
			: order
		sortedVals.forEach(val => {
			const groupKey = `${pathKey}/${val}`
			if (isLastAttr) {
				groups[val].forEach(v => rows.push({ type: 'leaf', variant: v, level: attrIdx, label: val, attrName: attr.attribute }))
			} else {
				const collapsed = !!collapsedGroups[groupKey]
				rows.push({ type: 'group', label: val, attr: attr.attribute, level: attrIdx, count: groups[val].length, key: groupKey, collapsed })
				if (!collapsed) buildRows(groups[val], attrIdx + 1, groupKey)
			}
		})
	}

	buildRows(product.variants, 0, '')
	return rows
})

const expectedVariantsCount = computed(() => {
	if (product.attributes.length === 0) return 0
	return product.attributes.reduce((total, attr) => total * (attr.values.length || 1), 1)
})

// =========================================================================
// Helpers
// =========================================================================
function goBack() {
	if (isDeskMode) { window.location.href = "/app"; return }
	router.push({ name: "POSSale" })
}

function goBackToList() {
	if (route.params.itemId) {
		router.push({ name: "NewProductEditor" })
		return
	}
	resetEditor()
	mode.value = "list"
	loadListItems()
}

function leaveEditor() {
	goBackToList()
}

// Leaving with changes that were not saved asks first, whatever button was used
async function mayLeave() {
	if (saved || !unsaved.value) return true
	return !!(await ask({
		title: __("Leave without saving?"),
		text: __("What you changed on this item will be lost."),
		choices: [{ value: true, label: __("Leave without saving"), danger: true }],
	}))
}
onBeforeRouteLeave(mayLeave)
onBeforeRouteUpdate(mayLeave)
function warnOnClose(event) { if (unsaved.value) event.preventDefault() }
window.addEventListener("beforeunload", warnOnClose)
onBeforeUnmount(() => window.removeEventListener("beforeunload", warnOnClose))

async function setType(type) {
	if (type === product.product_type) return
	const contents = product.product_type === "combo" ? product.sections.length : recipeRows.value.length || product.variants.length
	if (contents && !(await ask({
		title: type === "combo" ? __("Turn this item into a combo?") : __("Turn this combo into a normal item?"),
		text: type === "combo" ? __("A combo takes its contents out of stock from its sections, its own recipe is not used.") : __("The sections of the combo are removed when you save."),
		choices: [{ value: true, label: __("Continue"), danger: true }],
	}))) return
	product.product_type = type
}

function duplicateItem(item) {
	if (item.has_variants) { showMessage(__("An item with variants cannot be copied."), "error"); return }
	router.push({ name: "NewProductEditor", params: { itemId: "new" }, query: { copy: item.name } })
}

// The loaded item becomes a new one: everything is kept but its identity
async function turnIntoCopy() {
	isEditing.value = false
	loadedItem = null
	loadedState.value = null
	product.item_code = ""
	product.item_name = `${product.item_name} ${COPY_MARK}`
	product.custom_item_name_english = ""
	product.disabled = false
	itemPrices.value = itemPrices.value.map(({ price_list, price }) => ({ price_list, price }))
	await suggestCode()
}

// A code is suggested from the group (and its code family) until the user types one
async function suggestCode() {
	if (isEditing.value) return
	const group = product.item_group, family = codeFamily.value
	if (!family) codeFamilies.value = []
	if (!group || (product.item_code && product.item_code !== suggestedCode)) return
	try {
		const res = await call("ecs_posnext.api.product_editor.suggest_item_code", { item_group: group, family: family || undefined })
		if (group !== product.item_group || family !== codeFamily.value) return
		if (!family) codeFamilies.value = res?.families || []
		product.item_code = suggestedCode = res?.code || ""
	} catch (e) { console.error(e) }
}

async function loadRecipe(code) {
	recipeRows.value = await readRecipe(await call("ecs_posnext.api.product_editor.get_recipe", { item_code: code }))
}

async function readRecipe(rows) {
	const read = (rows || []).map((r) => ({ item_code: r.item_code, item_name: r.item_name, qty: r.qty, uom: r.uom || "", description: r.description, show_in_pos: !!r.show_in_pos, custom_is_fixed: !!r.custom_is_fixed }))
	await loadInfo(read.map((r) => r.item_code))
	return read
}

// Items used on the page: is each one sellable, what is its unit, does it take something out of stock?
function learn(items) {
	itemInfo.value = { ...itemInfo.value, ...Object.fromEntries(items.map((i) => [i.item_code, i])) }
}

async function loadInfo(codes) {
	const missing = [...new Set(codes)].filter((c) => c && !(c in itemInfo.value))
	if (!missing.length) return
	const state = (await call("ecs_posnext.api.product_editor.get_items_state", { item_codes: JSON.stringify(missing) })) || {}
	itemInfo.value = { ...itemInfo.value, ...Object.fromEntries(missing.map((c) => [c, state[c] || null])) }
}

const nameOf = (code) => itemInfo.value[code]?.item_name || code

// ── Recipe and packaging tools ───────────────────────────────────────────────
async function addRows(rows, kind, title) {
	const items = await pickItems({ title, kinds: [kind, "all"], multiple: true, taken: [...rows.map((r) => r.item_code), product.item_code].filter(Boolean) })
	learn(items)
	rows.push(...items.map((i) => ({ item_code: i.item_code, item_name: i.item_name, qty: 1, uom: i.uom || "", show_in_pos: true, custom_is_fixed: false })))
}

async function replaceRow(row, kind) {
	const [item] = await pickItems({
		title: __("Replace: {0}", [nameOf(row.item_code)]),
		hint: __("The quantity stays as it is when the new item has the same unit."),
		kinds: [kind, "all"],
		taken: [row.item_code, product.item_code].filter(Boolean),
	})
	if (!item) return null
	learn([item])
	const old = row.item_code
	const qty = (row.uom || "") === (item.uom || "") ? row.qty : await keptQuantity(row.qty, item.item_name)
	if (qty === null) return null
	Object.assign(row, { item_code: item.item_code, item_name: item.item_name, description: item.item_name, uom: item.uom || "", qty })
	return { old, item }
}

/** Puts copied rows into a list: in place of what is there, or only what is missing. */
async function takeRows(rows, copied) {
	if (!copied.length) { showMessage(__("The other item has nothing to copy."), "warning"); return false }
	let how = "replace"
	if (rows.length) how = await ask({
		title: __("There is already a list here"),
		text: __("Copied: {0}", [copied.map((r) => nameOf(r.item_code)).join("، ")]),
		choices: [{ value: "add", label: __("Add what is missing") }, { value: "replace", label: __("Replace the list"), danger: true }],
	})
	if (!how) return false
	if (how === "replace") rows.splice(0, rows.length, ...copied.map((r) => ({ ...r })))
	else rows.push(...copied.filter((r) => !rows.some((x) => x.item_code === r.item_code)).map((r) => ({ ...r })))
	return true
}

async function pickSource(title) {
	const [item] = await pickItems({ title, kinds: ["all"], taken: [product.item_code].filter(Boolean) })
	return item ? call("ecs_posnext.api.product_editor.get_copy_source", { item_code: item.item_code }) : null
}

async function copyRecipe() {
	try {
		const source = await pickSource(__("Copy the recipe of"))
		if (source) await takeRows(recipeRows.value, await readRecipe(source.recipe))
	} catch (e) { showError(e) }
}

const otherPackaging = (type) => packagingTypes.value.find((t) => t.key !== type.key)
async function copyPackaging(type) {
	try {
		const source = await pickSource(`${__("Copy the packaging of")} (${type.label})`)
		if (!source) return
		await loadInfo(source[type.key].map((r) => r.item_code))
		await takeRows(getPackagingList(type.key), source[type.key])
	} catch (e) { showError(e) }
}

async function copyToOther(type) {
	const other = otherPackaging(type)
	if (await takeRows(getPackagingList(other.key), getPackagingList(type.key))) showMessage(__("Copied to {0}", [other.label]))
}

async function replacePackaging(type, row) {
	const done = await replaceRow(row, "stock")
	if (!done) return
	const other = otherPackaging(type)
	const same = getPackagingList(other.key).filter((r) => r.item_code === done.old)
	if (same.length && (await ask({
		title: __("Replace it in {0} too?", [other.label]),
		text: __("{0} is there too.", [nameOf(done.old)]),
		choices: [{ value: true, label: __("Replace it there too") }],
	}))) for (const r of same) Object.assign(r, { item_code: done.item.item_code, item_name: done.item.item_name, uom: done.item.uom || "" })
}

async function addAddons() {
	const items = await pickItems({ title: __("Add-ons"), kinds: ["sale", "all"], multiple: true, taken: [...product.addons.map((a) => a.item_code), product.item_code].filter(Boolean) })
	learn(items)
	product.addons.push(...items.map((i) => ({ item_code: i.item_code, item_name: i.item_name, price: 0, applicable_attribute: "", applicable_value: "" })))
}

async function variantsOf(template) {
	const rows = (await call("frappe.client.get_list", { doctype: "Item", fields: ["item_code", "item_name"], filters: { variant_of: template, disabled: 0 }, limit_page_length: 0 })) || []
	await loadInfo(rows.map((r) => r.item_code))
	return rows
}

async function readSections(code) {
	try {
		const source = await call("ecs_posnext.api.product_editor.get_copy_source", { item_code: code })
		return (await buildSections(source.combo_components)).map(({ was, ...section }) => section)
	} catch (e) { showError(e); return null }
}

function showError(e) {
	console.error(e)
	showMessage(e.messages?.[0] || e.message || __("Something went wrong. Try again."), "error")
}

function resetEditor() {
	isEditing.value = false; hasVariants.value = false; saving.value = false
	product.item_code = null; product.item_name = ""; product.custom_item_name_arabic = ""
	product.item_group = ""; product.standard_rate = 0; product.image = ""
	product.product_type = "standard"; product.custom_fast_sell = false
	product.custom_item_name_english = ""; product.custom_item_classification = ""; product.kds_station = ""
	product.disabled = false; product.is_stock_item = false; product.stock_uom = ""; product.ask_choices = true
	recipeRows.value = []; itemInfo.value = {}; saved = false; suggestedCode = ""; codeFamilies.value = []; codeFamily.value = ""; loadedItem = null; loadedState.value = null
	review.show = false
	product.attributes = []; product.variants = []; product.sections = []
	product.addons = []; product.addons_label = ""
	product.packaging_dinein = []; product.packaging_takeaway = []
	itemPrices.value = []
}

// =========================================================================
// List
// =========================================================================
function onListSearch() {
	if (listSearchTimer) clearTimeout(listSearchTimer)
	listSearchTimer = window.setTimeout(() => { listStart.value = 0; loadListItems() }, 300)
}

function refreshList() { listStart.value = 0; loadListItems() }

function formatCurrency(value) { return parseFloat(value || 0).toFixed(2) }

async function loadListItems() {
	listLoading.value = true
	try {
		const res = await frappeCall({
			method: "ecs_posnext.api.item_manager.get_item_manager_items",
			args: {
				search_term: listSearch.value || "",
				start: listStart.value,
				page_length: listPageLength,
				item_group: listFilterGroup.value || "",
				item_classification: listFilterClassification.value || "",
				item_type: listFilterType.value || "",
				price_list: listPriceList.value || "",
				show_disabled: listShowDisabled.value ? 1 : 0,
			},
		})
		const data = res.message || {}
		listItems.value = data.items || []
		listTotal.value = data.total || 0
		listCounts.value = data.counts || {}
		if (!listPriceList.value) listPriceList.value = data.price_list || ""
	} catch (e) { console.error(e) }
	listLoading.value = false
}

let toastTimer = null
function showMessage(msg, color = "success") {
	toast.show = true; toast.message = msg; toast.color = color
	clearTimeout(toastTimer)
	toastTimer = window.setTimeout(() => { toast.show = false }, color === "error" ? 8000 : 3500)
}

function getPackagingList(key) {
	if (key === "dinein") return product.packaging_dinein
	return product.packaging_takeaway
}

// ── Variant packaging ────────────────────────────────────────────────────────
// A variant with its own packaging rows does NOT get the template's packaging in
// the POS. Sizes often need different containers, so nothing is copied onto
// variants automatically — the editor shows which variants have their own and lets
// the user switch each one (or all) to follow the template.
const variantsWithOwnPackaging = computed(() =>
	product.variants.filter((v) => v.isExisting && v.pkgOwn)
)

function packagingRowsPayload(rows) {
	return (rows || []).filter((p) => p.item_code).map((p) => ({ item_code: p.item_code, qty: p.qty || 1, uom: p.uom || null }))
}

function packagingSummary(rows) {
	return (rows || []).filter((p) => p.item_code).map((p) => {
		const pi = packagingItems.value.find((i) => i.item_code === p.item_code)
		return `${pi?.item_name || p.item_code} ×${p.qty || 1}`
	}).join("، ")
}

function makeAllVariantsFollowTemplate() {
	const n = variantsWithOwnPackaging.value.length
	if (!n) return
	if (!window.confirm(__("The packaging of {0} variants is removed and they use the packaging of the main item. It is applied when you save. Continue?").replace("{0}", n))) return
	for (const v of variantsWithOwnPackaging.value) {
		v.pkgOwn = false; v.pkgDinein = []; v.pkgTakeaway = []; v.pkgDirty = true
	}
	showMessage(__("It is applied when you save."))
}

const showVariantPackagingDialog = ref(false)
const currentVariantForPackaging = ref(null)
const variantPackagingDraft = reactive({ own: false, dinein: [], takeaway: [] })

function openVariantPackagingDialog(variant) {
	currentVariantForPackaging.value = variant
	variantPackagingDraft.own = !!variant.pkgOwn
	variantPackagingDraft.dinein = (variant.pkgDinein || []).map((p) => ({ ...p }))
	variantPackagingDraft.takeaway = (variant.pkgTakeaway || []).map((p) => ({ ...p }))
	showVariantPackagingDialog.value = true
}

function setVariantPackagingOwn(own) {
	variantPackagingDraft.own = own
	// Switching to its own packaging starts from the template's rows, so the user
	// only changes what differs (e.g. the container size).
	if (own && !variantPackagingDraft.dinein.length && !variantPackagingDraft.takeaway.length) {
		variantPackagingDraft.dinein = product.packaging_dinein.filter((p) => p.item_code).map((p) => ({ item_code: p.item_code, qty: p.qty || 1 }))
		variantPackagingDraft.takeaway = product.packaging_takeaway.filter((p) => p.item_code).map((p) => ({ item_code: p.item_code, qty: p.qty || 1 }))
	}
}

function variantPackagingList(key) {
	return key === "dinein" ? variantPackagingDraft.dinein : variantPackagingDraft.takeaway
}

function applyVariantPackaging() {
	const v = currentVariantForPackaging.value
	if (!v) return
	const dinein = variantPackagingDraft.own ? variantPackagingDraft.dinein.filter((p) => p.item_code) : []
	const takeaway = variantPackagingDraft.own ? variantPackagingDraft.takeaway.filter((p) => p.item_code) : []
	// "Own" with no rows at all is the same as following the template.
	v.pkgOwn = !!(dinein.length || takeaway.length)
	v.pkgDinein = dinein
	v.pkgTakeaway = takeaway
	v.pkgDirty = true
	showVariantPackagingDialog.value = false
}

// =========================================================================
// Attributes
// =========================================================================
function onAttrNameSelect() {
	const attr = availableAttributes.value.find((a) => a.name === newAttribute.name)
	if (attr && attr.values) {
		newAttribute.values = attr.values.map((v) => v.attribute_value || v.value || v).join(", ")
	}
}

function addAttribute() {
	if (!newAttribute.name || !newAttribute.values) { showMessage(__("Write the attribute name and its values"), "warning"); return }
	const values = newAttribute.values.split(",").map((v) => v.trim()).filter((v) => v)
	// If the attribute already exists, merge new values into it (lets the user
	// add a new value to an existing attribute, then re-generate to add combos).
	const existing = product.attributes.find((a) => a.attribute === newAttribute.name)
	if (existing) {
		for (const val of values) if (!existing.values.includes(val)) existing.values.push(val)
	} else {
		product.attributes.push({ attribute: newAttribute.name, values })
	}
	newAttribute.name = ""; newAttribute.values = ""
	showAddAttributeDialog.value = false
}

function removeAttribute(attr) {
	const i = product.attributes.indexOf(attr)
	if (i > -1) {
		product.attributes.splice(i, 1)
		// In create mode clear the generated list; when editing keep existing
		// variants intact so we never wipe saved data from the UI.
		if (!isEditing.value) product.variants = []
	}
}

// =========================================================================
// Variants
// =========================================================================
function _variantBaseCode() {
	if (product.item_code) return product.item_code
	return (product.item_name || "ITEM").toUpperCase().replace(/[^A-Z0-9]/g, "").substring(0, 6) || "ITEM"
}

// Stable signature for a variant's attribute combination. Handles both shapes:
// existing variants store attributes as an object {attr: value}; freshly
// generated ones as an array [{attribute, value}].
function _variantAttrSig(variant) {
	const attrs = variant.attributes
	let pairs = []
	if (Array.isArray(attrs)) pairs = attrs.map((a) => [a.attribute, a.value])
	else if (attrs && typeof attrs === "object") pairs = Object.entries(attrs)
	return pairs.map(([k, v]) => `${k}=${v}`).sort().join("|")
}

function generateAllVariants() {
	if (product.attributes.length === 0) return
	const arrays = product.attributes.map((a) => a.values)
	let combos = [[]]
	for (const arr of arrays) { const n = []; combos.forEach((c) => { arr.forEach((v) => { n.push([...c, v]) }) }); combos = n }
	const baseCode = _variantBaseCode()
	// Preserve already-saved variants (keyed by attribute combination) so that
	// re-generating while EDITING only ADDS the missing combos and never wipes
	// existing variants (with their prices / disabled state).
	const existingBySig = {}
	for (const v of product.variants) {
		if (v.isExisting) existingBySig[_variantAttrSig(v)] = v
	}
	// Track codes — Arabic/short values can truncate to the same suffix, so
	// disambiguate collisions to keep every code unique.
	const usedCodes = new Set(product.variants.map((v) => v.item_code).filter(Boolean))
	product.variants = combos.map((combo) => {
		const sig = product.attributes.map((a, i) => `${a.attribute}=${combo[i]}`).sort().join("|")
		if (existingBySig[sig]) return existingBySig[sig] // keep the existing variant as-is
		const suffix = combo.join(" - ")
		const codeSuffix = combo.map((v) => v.replace(/\s+/g, "").substring(0, 4).toUpperCase()).join("-")
		let code = `${baseCode}-${codeSuffix}`
		if (usedCodes.has(code)) {
			let i = 2
			while (usedCodes.has(`${code}-${i}`)) i++
			code = `${code}-${i}`
		}
		usedCodes.add(code)
		return {
			name: suffix,
			attributes: product.attributes.map((a, i) => ({ attribute: a.attribute, value: combo[i] })),
			price: 0,
			// Priced explicitly per list from the variant's prices dialog.
			prices: [],
			item_code: code,
			isExisting: false,
			show_bundle: false,
		}
	})
}

function addVariantManually() {
	// Template with attributes → open a dialog to pick one value per attribute
	// so the new variant has a valid attribute combination (otherwise it renders
	// as an empty/broken row and fails variant validation on save).
	if (product.attributes.length > 0) {
		Object.keys(newVariantSelections).forEach((k) => delete newVariantSelections[k])
		for (const a of product.attributes) newVariantSelections[a.attribute] = a.values[0] || ""
		showNewVariantDialog.value = true
		return
	}
	// No attributes → simple "Type"-based blank row.
	const base = _variantBaseCode()
	const num = String(product.variants.length + 1).padStart(2, "0")
	product.variants.push({ name: "", price: 0, prices: [], item_code: `${base}-V${num}`, isExisting: false, show_bundle: false, attributes: [] })
}

function confirmNewVariant() {
	const combo = product.attributes.map((a) => ({ attribute: a.attribute, value: (newVariantSelections[a.attribute] || "").trim() }))
	if (combo.some((c) => !c.value)) { showMessage(__("Write a value for every attribute"), "warning"); return }
	const sig = combo.map((c) => `${c.attribute}=${c.value}`).sort().join("|")
	if (product.variants.some((v) => _variantAttrSig(v) === sig)) {
		showMessage(__("This variant is already there"), "warning"); return
	}
	// Register any newly-typed value on its attribute so it gets added to the
	// Item Attribute's allowed values on save (otherwise variant validation fails).
	for (const c of combo) {
		const attr = product.attributes.find((a) => a.attribute === c.attribute)
		if (attr && !attr.values.includes(c.value)) attr.values.push(c.value)
	}
	const baseCode = _variantBaseCode()
	const usedCodes = new Set(product.variants.map((v) => v.item_code).filter(Boolean))
	const codeSuffix = combo.map((c) => String(c.value).replace(/\s+/g, "").substring(0, 4).toUpperCase()).join("-")
	let code = `${baseCode}-${codeSuffix}`
	if (usedCodes.has(code)) { let i = 2; while (usedCodes.has(`${code}-${i}`)) i++; code = `${code}-${i}` }
	product.variants.push({
		name: combo.map((c) => c.value).join(" - "),
		attributes: combo,
		price: 0,
		// Priced explicitly per list from the variant's prices dialog.
		prices: [],
		item_code: code,
		isExisting: false,
		show_bundle: false,
	})
	showNewVariantDialog.value = false
}

function removeVariantByName(name) {
	const i = product.variants.findIndex((v) => v.name === name)
	if (i > -1) product.variants.splice(i, 1)
}

// =========================================================================
// Recipe
// =========================================================================
async function openRecipeDialog(variant = null) {
	currentRecipeItem.value = variant ? variant.item_code : product.item_code
	recipe.bundle_name = null; recipe.ingredients = []
	await Promise.all([loadRawMaterials(), loadUOMs()])
	await loadExistingBundle()
	showRecipeDialog.value = true
}

async function loadRawMaterials() {
	const res = await frappeCall({ method: "frappe.client.get_list", args: { doctype: "Item", fields: ["item_code", "item_name", "stock_uom"], filters: { is_stock_item: 1, disabled: 0 }, limit_page_length: 0 } })
	rawMaterials.value = res.message || []
}

async function loadUOMs() {
	const res = await frappeCall({ method: "frappe.client.get_list", args: { doctype: "UOM", fields: ["name"], filters: { enabled: 1 }, limit_page_length: 0 } })
	uoms.value = res.message || []
	defaultUom = (await call("ecs_posnext.api.product_editor.get_default_uom").catch(() => "")) || uoms.value[0]?.name || ""
}

async function loadExistingBundle() {
	const res = await frappeCall({ method: "frappe.client.get_list", args: { doctype: "Product Bundle", filters: { new_item_code: currentRecipeItem.value }, fields: ["name"], limit_page_length: 1 } })
	if (res.message && res.message.length > 0) {
		recipe.bundle_name = res.message[0].name
		const b = await frappeCall({ method: "frappe.client.get", args: { doctype: "Product Bundle", name: recipe.bundle_name } })
		if (b.message && b.message.items) {
			recipe.ingredients = b.message.items.map((r) => ({ item_code: r.item_code, item_name: r.description || r.item_code, qty: r.qty, uom: r.uom || "Unit", show_in_pos: r.show_in_pos !== 0, custom_is_fixed: r.custom_is_fixed === 1 }))
		}
	}
}

function onIngredientSelect(ing) {
	const item = rawMaterials.value.find((i) => i.item_code === ing.item_code)
	if (item) { ing.item_name = item.item_name; ing.uom = item.stock_uom || "Unit" }
}

async function saveRecipe() {
	if (recipe.ingredients.length === 0) { showMessage(__("Add at least one material"), "error"); return }
	savingRecipe.value = true
	try {
		const validItems = recipe.ingredients.filter((ing) => ing.item_code)
		if (validItems.length === 0) { showMessage(__("Add at least one material"), "error"); savingRecipe.value = false; return }
		// Update the bundle IN PLACE (never delete) so editing ingredients works even
		// when the item has already been sold (a linked bundle cannot be deleted).
		const res = await frappeCall({
			method: "ecs_posnext.api.item_manager.upsert_product_bundle",
			args: {
				new_item_code: currentRecipeItem.value,
				items: validItems.map((ing) => ({ item_code: ing.item_code, qty: ing.qty, uom: ing.uom, description: ing.item_name, show_in_pos: ing.show_in_pos ? 1 : 0, custom_is_fixed: ing.custom_is_fixed ? 1 : 0 })),
			},
		})
		recipe.bundle_name = res.message.name
		showMessage(__("Recipe saved"))
		showRecipeDialog.value = false
	} catch (e) { showMessage(e.message || __("Something went wrong. Try again."), "error") }
	savingRecipe.value = false
}

// Show "duplicate to all variants" only when editing a variant's recipe and
// the template has more than one variant.
const canDuplicateRecipe = computed(() =>
	product.variants.filter((v) => v.item_code).length > 1 &&
	product.variants.some((v) => v.item_code === currentRecipeItem.value)
)

// Copy the current recipe components to EVERY variant of the template.
async function duplicateRecipeToAllVariants() {
	if (recipe.ingredients.length === 0) { showMessage(__("Add at least one material"), "error"); return }
	const targets = product.variants.filter((v) => v.item_code)
	if (targets.length === 0) return
	const items = recipe.ingredients
		.filter((ing) => ing.item_code)
		.map((ing) => ({
			item_code: ing.item_code, qty: ing.qty, uom: ing.uom,
			description: ing.item_name, show_in_pos: ing.show_in_pos ? 1 : 0,
			custom_is_fixed: ing.custom_is_fixed ? 1 : 0,
		}))
	if (items.length === 0) { showMessage(__("Add at least one material"), "error"); return }
	savingRecipe.value = true
	try {
		for (const v of targets) {
			await frappeCall({
				method: "ecs_posnext.api.item_manager.upsert_product_bundle",
				args: { new_item_code: v.item_code, items },
			})
		}
		showMessage(__("Recipe copied to {0} variants", [targets.length]))
		showRecipeDialog.value = false
	} catch (e) {
		console.error(e)
		showMessage(e.message || __("The recipe could not be copied"), "error")
	} finally {
		savingRecipe.value = false
	}
}

// Watch for route changes to handle direct item editing via URL
watch(
	() => route.params.itemId,
	(newId) => {
		if (newId) {
			loadData()
		} else if (mode.value !== "list") {
			goBackToList()
		}
	},
)

// =========================================================================
// Data Loading
// =========================================================================
async function loadData() {
	loading.value = true
	try {
		await Promise.all([loadCategories(), loadClassifications(), loadKdsStations(), loadUOMs(), loadAvailableAttributes(), loadPackagingItems(), fetchPriceLists()])
		const id = itemId.value
		if (id && id !== "new") {
			resetEditor()
			mode.value = "editor"
			await loadProduct(id)
		} else if (id === "new") {
			resetEditor()
			mode.value = "editor"
			if (route.query.copy) {
				await loadProduct(route.query.copy)
				await turnIntoCopy()
			}
			if (!uoms.value.some((u) => u.name === product.stock_uom)) product.stock_uom = defaultUom || ""
			addPriceRows()
		} else {
			mode.value = "list"
			await loadListItems()
		}
	} catch (e) { console.error(e); showMessage(__("The data could not be loaded"), "error") }
	loading.value = false
}

async function loadCategories() {
	categories.value = (await call("ecs_posnext.api.product_editor.get_item_groups")) || []
}

async function loadClassifications() {
	try {
		const res = await frappeCall({ method: "frappe.client.get_list", args: { doctype: "Item Classification", fields: ["name"], limit_page_length: 0 } })
		classifications.value = res.message || []
	} catch (e) { classifications.value = [] }
}

async function loadKdsStations() {
	try {
		kdsStations.value = (await call("frappe.client.get_list", { doctype: "KDS Station", fields: ["name"], filters: { is_active: 1 }, limit_page_length: 0 })) || []
	} catch (e) { kdsStations.value = [] }
}

async function loadAvailableAttributes() {
	const res = await frappeCall({ method: "ecs_posnext.api.item_manager.get_item_attributes", args: {} })
	availableAttributes.value = res.message || []
}

async function loadPackagingItems() {
	// Show ALL items (not only stock items). Exclude disabled items and
	// templates (a template itself can't be used as a packaging material).
	const res = await frappeCall({ method: "frappe.client.get_list", args: {
		doctype: "Item",
		fields: ["item_code", "item_name", "enabled_item_bundle"],
		filters: { disabled: 0, has_variants: 0 },
		limit_page_length: 0,
	} })
	packagingItems.value = res.message || []
}

async function loadProduct(id) {
	isEditing.value = true
	const res = await frappeCall({ method: "frappe.client.get", args: { doctype: "Item", name: id } })
	if (!res.message) return
	const item = res.message
	product.item_code = item.item_code; product.item_name = item.item_name
	product.custom_item_name_arabic = item.custom_item_name_arabic || ""
	product.item_group = item.item_group; product.standard_rate = item.standard_rate || 0
	product.image = item.image || ""
	product.custom_item_name_english = item.custom_item_name_english || ""
	product.custom_item_classification = item.custom_item_classification || ""
	product.kds_station = item.kds_station || ""
	product.disabled = item.disabled === 1
	product.is_stock_item = item.is_stock_item === 1
	product.stock_uom = item.stock_uom || ""
	loadedItem = { modified: item.modified, item_name: item.item_name, isCombo: false }
	product.custom_fast_sell = item.custom_fast_sell === 1
	// A combo stays one when its choice screen is switched off: its contents still leave the stock
	const isCombo = item.enabled_item_bundle === 1 || (item.combo_components || []).length > 0
	loadedItem.isCombo = isCombo
	product.product_type = isCombo ? "combo" : "standard"
	product.ask_choices = item.enabled_item_bundle === 1
	hasVariants.value = item.has_variants === 1

	const packagingRow = (p) => ({ item_code: p.item_code, qty: p.qty || 1, uom: p.uom || "" })
	product.packaging_dinein = (item.packaging_dinein || []).map(packagingRow)
	// Takeaway / Delivery is one list; fall back to the delivery rows for items saved before the merge.
	const takeawayRows = item.packaging_takeaway?.length ? item.packaging_takeaway : (item.packaging_delivery || [])
	product.packaging_takeaway = takeawayRows.map(packagingRow)
	// Keep the size/attribute an add-on applies to, or the next save would drop it
	product.addons = (item.custom_addons || []).map((a) => ({ item_code: a.item_code, item_name: a.item_name, price: a.price || 0, applicable_attribute: a.applicable_attribute || "", applicable_value: a.applicable_value || "" }))
	product.addons_label = item.custom_addons_label || ""
	await loadInfo([...product.packaging_dinein, ...product.packaging_takeaway, ...product.addons].map((r) => r.item_code))

	if (item.combo_components?.length) product.sections = await buildSections(item.combo_components)
	if (item.has_variants) {
		// loadVariants handles variants, their attributes, and their per-list prices.
		// A template has no prices of its own — reading them off the first variant
		// only ever misrepresented every other variant.
		itemPrices.value = []
		await loadVariants()
	} else {
		await loadItemPrices(item.item_code)
	}
	if (!isCombo && !item.has_variants && !item.is_stock_item) await loadRecipe(item.item_code)
	addPriceRows()
	loadedState.value = currentState()
}

async function loadItemPrices(code) {
	const res = await frappeCall({ method: "frappe.client.get_list", args: { doctype: "Item Price", fields: ["name", "price_list", "price_list_rate"], filters: { item_code: code, selling: 1 }, limit_page_length: 0 } })
	itemPrices.value = (res.message || []).map((p) => ({ name: p.name, price_list: p.price_list, price: p.price_list_rate }))
}

// One line for every price list; an empty one means the item has no price on it
function addPriceRows() {
	if (hasVariants.value) return
	const has = new Set(itemPrices.value.map((p) => p.price_list))
	itemPrices.value.push(...priceLists.value.filter((p) => !has.has(p.name)).map((p) => ({ price_list: p.name, price: "" })))
}

async function buildSections(components) {
	const codes = components.map((c) => c.item_code)
	const r = await frappeCall({ method: "frappe.client.get_list", args: { doctype: "Item", fields: ["item_code", "item_name", "variant_of"], filters: { item_code: ["in", codes] }, limit_page_length: 0 } })
	const map = {}; (r.message || []).forEach((i) => { map[i.item_code] = i })
	const sectionsMap = {}; const templateGroups = {}
	components.forEach((c) => {
		const sn = c.section_name || "Default"
		if (!sectionsMap[sn]) sectionsMap[sn] = { name: sn, was: sn, section_type: c.section_type || "Component", is_required: c.is_required === 1, min_qty: c.min_qty || 0, max_qty: c.max_qty || 1, paused: c.section_paused === 1, options: [] }
		const info = map[c.item_code] || {}; const tpl = info.variant_of
		
		const optData = {
			item_code: c.item_code,
			item_name: info.item_name || c.item_code,
			extra_price: c.extra_price || 0,
			extra_prices: extraPrices(c.extra_prices),
			default_selected: c.default_selected === 1,
			is_fixed: c.is_fixed === 1,
			allow_without: c.allow_without !== 0,
			qty: c.qty || 1,
			locked_attributes: c.locked_attributes || "[]",
			lock_group: c.lock_group || "",
			paused: c.paused === 1,
			show_bundle_in_pos: c.show_bundle_in_pos,
		}

		if (tpl && c.is_standalone !== 1) {
			const key = `${sn}__${tpl}`
			if (!templateGroups[key]) templateGroups[key] = { sn, tpl, variants: [] }
			templateGroups[key].variants.push({ ...optData })
		} else { 
			sectionsMap[sn].options.push({ ...optData, has_variants: false }) 
		}
	})
	const tplCodes = [...new Set(Object.values(templateGroups).map(g => g.tpl))]
	const tplMap = {}
	if (tplCodes.length) {
		const tplRes = await frappeCall({ method: "frappe.client.get_list", args: {
			doctype: "Item", fields: ["item_code", "item_name"],
			filters: { item_code: ["in", tplCodes] }, limit_page_length: 0,
		}})
		;(tplRes.message || []).forEach(t => { tplMap[t.item_code] = t.item_name })
	}

	// Fetch variant attributes for all variant items so the locked-attributes UI can show them
	const variantCodes = Object.values(templateGroups).flatMap(g => g.variants.map(v => v.item_code))
	const attrMap = {}
	if (variantCodes.length) {
		const attrRes = await frappeCall({ method: "ecs_posnext.api.items.get_variant_attributes", args: { item_codes: variantCodes } })
		;(attrRes.message || []).forEach(a => {
			if (!attrMap[a.parent]) attrMap[a.parent] = []
			attrMap[a.parent].push({ attribute: a.attribute, value: a.value })
		})
	}
	// Attach attributes to each variant
	Object.values(templateGroups).forEach(g => {
		g.variants.forEach(vr => { vr.attributes = attrMap[vr.item_code] || [] })
	})

	for (const key in templateGroups) {
		const g = templateGroups[key]
		const la = (() => { try { return JSON.parse(g.variants[0]?.locked_attributes || "[]") } catch { return [] } })()
		sectionsMap[g.sn].options.push({ item_code: g.tpl, item_name: tplMap[g.tpl] || g.tpl, has_variants: true, expanded: false, variants: g.variants, qty: g.variants[0]?.qty || 1, locked_attributes: la, paused: g.variants.every((v) => v.paused) })
	}
	await loadInfo([...codes, ...tplCodes])
	return Object.values(sectionsMap)
}

async function loadVariants() {
	const res = await frappeCall({
		method: "ecs_posnext.api.item_manager.get_editor_variants",
		args: { template_item: product.item_code },
	})
	const data = res.message || {}
	const variants = data.variants || []

	product.attributes = data.attributes || []

	product.variants = variants.map((v) => {
		let cleanName = v.item_name
		if (cleanName.startsWith(product.item_name)) {
			cleanName = cleanName.slice(product.item_name.length).replace(/^[\s-(]+/, "").replace(/\)$/, "")
		}
		return {
			item_code: v.item_code,
			name: cleanName || v.item_name,
			price: v.standard_rate || 0,
			// Every price list this variant is priced on, loaded up-front. Blanking
			// this was what made save fall back to stamping one number onto every
			// price list, wiping per-list rates (and zeroing unpriced variants).
			prices: (v.prices || []).map((p) => ({ ...p })),
			isExisting: true,
			attributes: v.attributes || {},
			show_bundle: v.enabled_item_bundle === 1,
			disabled: !!v.disabled,
			// Own packaging: when the variant has rows, they REPLACE the template's
			// packaging in the POS; with none, the POS uses the template's.
			pkgOwn: !!((v.packaging?.dinein || []).length || (v.packaging?.takeaway || []).length),
			pkgDinein: (v.packaging?.dinein || []).map((p) => ({ ...p })),
			pkgTakeaway: (v.packaging?.takeaway || []).map((p) => ({ ...p })),
			pkgDirty: false,
		}
	})
}

// =========================================================================
// Save
// =========================================================================
async function checkItemCodeExists(code) {
	try {
		const res = await frappeCall({ method: "frappe.client.get_value", args: { doctype: "Item", filters: { item_code: code }, fieldname: "name" } })
		return !!(res.message && res.message.name)
	} catch { return false }
}

const currentState = () => JSON.parse(JSON.stringify({ product, prices: itemPrices.value, recipe: recipeRows.value, variants: hasVariants.value }))

// One flat picture of an item, so the review can show what is about to change. Made from a copy of the
// page and not kept as text: its words follow the language of the screen.
const LIST = "، "
function snapshot({ product: p, prices, recipe: materials, variants }) {
	const yes = (v) => (v ? __("Yes") : __("No"))
	const lines = (rows, text) => {
		const area = {}
		for (const row of rows.filter((r) => r.item_code)) {
			const name = itemInfo.value[row.item_code]?.item_name || row.item_name || row.item_code
			area[name in area ? `${name} (${row.item_code})` : name] = text(row)
		}
		return { ...area, [__("Order of the list")]: Object.keys(area).join(LIST) }
	}
	const amount = (r) => `${r.qty} ${r.uom || itemInfo.value[r.item_code]?.uom || ""}`.trim()
	const item = {
		[__("Item Type")]: p.product_type === "combo" ? __("Combo") : __("Normal Item"),
		[__("Arabic Name")]: p.item_name,
		[__("English Name")]: p.custom_item_name_english,
		[__("Item Group")]: groupName(p.item_group),
		[__("Classification")]: p.custom_item_classification,
		[__("Kitchen Station")]: p.kds_station,
		[__("Quick Sale")]: yes(p.custom_fast_sell),
		[__("Disabled")]: yes(p.disabled),
	}
	const result = { [__("Item")]: item }
	if (p.product_type === "combo") {
		item[__("Choice Screen")] = yes(p.ask_choices)
		result[__("Combo Sections")] = { [__("Order of the list")]: p.sections.map((s) => s.name).join(LIST) }
		p.sections.forEach((s, i) => {
			const options = s.options.flatMap((o) => (o.has_variants ? (o.variants || []).map((v) => ({ ...v, qty: o.qty, paused: o.paused || v.paused })) : [o]))
			const area = `${__("Section")}: ${s.was || s.name || i + 1}`
			result[area in result ? `${area} (${i + 1})` : area] = {
				[__("Section Name")]: s.name,
				[__("Choice")]: `${s.is_required ? __("Must choose") : __("Optional")} · ${s.min_qty}–${s.max_qty}`,
				[__("Section Paused")]: yes(s.paused),
				...lines(options, (o) => [
					`×${o.qty}`, extraPriceText(o, __), o.is_fixed && __("Added automatically"), o.is_fixed && o.allow_without !== false && __("Can be removed"),
					!o.is_fixed && o.default_selected && __("Chosen by default"), o.lock_group, o.paused && __("Paused"),
				].filter(Boolean).join(" · ")),
			}
		})
	}
	if (variants) {
		result[__("Variants")] = Object.fromEntries(p.variants.map((v) => [v.name, `${variantPriceSummary(v) || "—"}${v.disabled ? ` · ${__("Disabled")}` : ""}`]))
	} else {
		result[__("Prices")] = Object.fromEntries(prices.filter((r) => r.price !== "" && r.price !== null).map((r) => [r.price_list, Number(r.price)]))
		if (p.product_type !== "combo" && !p.is_stock_item)
			result[__("Recipe")] = lines(materials, (r) => [amount(r), r.show_in_pos && __("Shown in the POS"), r.custom_is_fixed && __("Fixed")].filter(Boolean).join(" · "))
	}
	result[__("Add-ons")] = { [__("Title of the add-ons")]: p.addons_label, ...lines(p.addons, (a) => [a.price, a.applicable_attribute, a.applicable_value].filter((v) => v !== "").join(" · ")) }
	for (const type of packagingTypes.value) result[`${__("Packaging")}: ${type.label}`] = lines(p[`packaging_${type.key}`], amount)
	return result
}

// Changes for the review. "Order" is worth a line only when the same names were put in another order.
function reviewChanges() {
	const sorted = (text) => text.split(LIST).sort().join(LIST)
	return listChanges(snapshot(loadedState.value), snapshot(currentState())).filter((c) => c.label !== __("Order of the list") || sorted(c.from) === sorted(c.to))
}

const filled = (price) => price !== "" && price !== null && price !== undefined

/** The item as the server checks it and saves it: all in one request, so it is never half saved. */
function payload() {
	const combo = product.product_type === "combo"
	const packaging = (rows) => rows.map((p) => ({ item_code: p.item_code, qty: p.qty, uom: p.uom || null }))
	const takeaway = packaging(product.packaging_takeaway)
	const dinein = packaging(product.packaging_dinein)
	const nameChanged = product.item_name !== loadedItem?.item_name
	const recipe = recipeRows.value.map((r) => ({ item_code: r.item_code, qty: r.qty, uom: r.uom || null, description: r.description || r.item_name, show_in_pos: r.show_in_pos ? 1 : 0, custom_is_fixed: r.custom_is_fixed ? 1 : 0 }))
	return {
		is_new: isEditing.value ? 0 : 1,
		modified: loadedItem?.modified,
		item_code: product.item_code,
		item_name: product.item_name,
		product_type: product.product_type,
		has_variants: hasVariants.value ? 1 : 0,
		is_stock_item: product.is_stock_item ? 1 : 0,
		stock_uom: product.stock_uom,
		ask_choices: product.ask_choices ? 1 : 0,
		prices: itemPrices.value.filter((p) => filled(p.price)).map(({ name, price_list, price }) => ({ name, price_list, price: Number(price) })),
		removed_prices: itemPrices.value.filter((p) => p.name && !filled(p.price)).map((p) => p.name),
		recipe: hasRecipe.value ? recipe : null,
		recipe_changed: hasRecipe.value && (!isEditing.value || JSON.stringify(recipeRows.value) !== JSON.stringify(loadedState.value?.recipe)) ? 1 : 0,
		packaging: { takeaway, dinein },
		addons: product.addons,
		sections: combo ? product.sections.map((s) => ({
			name: s.name, paused: s.paused ? 1 : 0, min_qty: s.min_qty, max_qty: s.max_qty,
			items: toRows([s]).map((r) => ({ ...r, extra_price: Math.min(r.extra_price, ...extraPrices(r.extra_prices).map((p) => p.price)) })),
		})) : [],
		fields: {
			item_name: product.item_name,
			...(nameChanged ? { custom_item_name_arabic: product.item_name } : {}),
			custom_item_name_english: product.custom_item_name_english,
			item_group: product.item_group,
			custom_item_classification: product.custom_item_classification || null,
			kds_station: product.kds_station || null,
			image: product.image,
			custom_fast_sell: product.custom_fast_sell ? 1 : 0,
			disabled: product.disabled ? 1 : 0,
			packaging_takeaway: takeaway,
			packaging_delivery: takeaway,
			packaging_dinein: dinein,
			custom_addons: product.addons,
			custom_addons_label: product.addons_label || "",
			...(combo ? { enabled_item_bundle: product.ask_choices ? 1 : 0, combo_components: toRows(product.sections) }
				: !isEditing.value || loadedItem?.isCombo ? { enabled_item_bundle: 0, combo_components: [] } : {}),
		},
	}
}

// Save always goes through the review: what changes, what is wrong, what to look at
async function saveProduct() {
	product.item_code = (product.item_code || "").trim()
	product.item_name = product.item_name.trim()
	const errors = []
	if (!product.item_code) errors.push(__("Write the item code."))
	if (product.item_name.includes(COPY_MARK)) errors.push(__("Change the name of the copy."))
	const lists = itemPrices.value.filter((p) => filled(p.price)).map((p) => p.price_list)
	if (new Set(lists).size !== lists.length) errors.push(__("The same price list is written twice."))
	if (itemPrices.value.some((p) => filled(p.price) && !(Number(p.price) >= 0))) errors.push(__("A price cannot be negative."))
	const changes = isEditing.value ? reviewChanges() : listChanges({}, snapshot(currentState())).filter((c) => c.label !== __("Order of the list"))
	if (isEditing.value && !unsaved.value && !errors.length) { showMessage(__("Nothing was changed.")); return }
	saving.value = true
	try {
		if (isEditing.value) {
			const now = await call("frappe.client.get_value", { doctype: "Item", filters: { name: product.item_code }, fieldname: "modified" })
			if (now?.modified !== loadedItem?.modified) errors.push(__("Someone else changed this item. Open it again before you save."))
		}
		const check = await call("ecs_posnext.api.product_editor.check_item", { item: JSON.stringify(payload()) })
		Object.assign(review, { show: true, changes, errors: [...errors, ...check.errors], warnings: check.warnings })
	} catch (e) { showError(e) }
	saving.value = false
}

function confirmReview() {
	review.show = false
	writeProduct()
}

async function writeProduct() {
	saving.value = true
	savingInBackground.value = false
	try {
		if (hasVariants.value && product.product_type === "standard") {
			await saveStandardWithVariants()
			if (!savingInBackground.value) await bulkSaveVariantPrices()
		} else {
			await call("ecs_posnext.api.product_editor.save_item", { item: JSON.stringify(payload()) })
		}
		saved = true
		if (savingInBackground.value) waitForVariants()
		else {
			showMessage(__("Saved."))
			// The item stays open, read again from the server
			if (isEditing.value) await loadData()
			else router.replace({ name: "NewProductEditor", params: { itemId: product.item_code } })
		}
	} catch (e) { showError(e) }
	if (!savingInBackground.value) saving.value = false
}

// New variants are made in the background. The answer may never arrive (the socket is not connected),
// so the page stops waiting after a while: the variants are still being made.
function waitForVariants() {
	showMessage(__("The variants are being saved, please wait..."))
	let timer = null
	const finish = (data) => {
		window.clearTimeout(timer)
		window.frappe?.realtime?.off?.("variants_save_done", finish)
		if (data?.success === false) showMessage(data.error || __("The variants could not be saved."), "error")
		else showMessage(data ? __("Saved.") : __("The variants are still being made, they will show in the list soon."))
		saving.value = false
		savingInBackground.value = false
		window.setTimeout(goBackToList, 1000)
	}
	window.frappe?.realtime?.on?.("variants_save_done", finish)
	timer = window.setTimeout(() => finish(null), 12000)
}

async function saveStandardWithVariants() {
	if (!isEditing.value) product.custom_item_name_arabic = product.item_name
	if (!isEditing.value) {
		if (!product.item_code) throw new Error(__("Write the item code."))
		if (await checkItemCodeExists(product.item_code)) throw new Error(__("This item code is already used."))
	}

	if (product.attributes.length === 0 && product.variants.length > 0) {
		product.attributes.push({ attribute: "Type", values: product.variants.map((v) => v.name).filter(Boolean) })
		product.variants.forEach((v) => { v.attributes = [{ attribute: "Type", value: v.name }] })
	}

	for (const attr of product.attributes) await ensureAttributeExists(attr.attribute, attr.values)

	const packagingPayload = {
		packaging_delivery: product.packaging_takeaway.filter((p) => p.item_code).map((p) => ({ item_code: p.item_code, qty: p.qty })),
		packaging_dinein: product.packaging_dinein.filter((p) => p.item_code).map((p) => ({ item_code: p.item_code, qty: p.qty })),
		packaging_takeaway: product.packaging_takeaway.filter((p) => p.item_code).map((p) => ({ item_code: p.item_code, qty: p.qty })),
	}
	if (!isEditing.value) {
		const tplDoc = {
			doctype: "Item", item_code: product.item_code, item_name: product.item_name,
			custom_item_name_arabic: product.custom_item_name_arabic, item_group: product.item_group,
			image: product.image, custom_item_name_english: product.custom_item_name_english,
			custom_fast_sell: product.custom_fast_sell, has_variants: 1, is_stock_item: 0,
			stock_uom: product.stock_uom || defaultUom, include_item_in_manufacturing: 0,
			attributes: product.attributes.map((a) => ({ attribute: a.attribute })),
			custom_addons: product.addons.filter((a) => a.item_code),
			custom_addons_label: product.addons_label || "",
			...packagingPayload,
		}
		const res = await frappeCall({ method: "frappe.client.insert", args: { doc: tplDoc } })
		product.item_code = res.message.item_code
	} else {
		await frappeCall({ method: "frappe.client.set_value", args: { doctype: "Item", name: product.item_code, fieldname: { custom_addons: product.addons.filter((a) => a.item_code), custom_addons_label: product.addons_label || "", ...packagingPayload } } })
	}

	// Separate existing vs new variants
	const existingToUpdate = []
	const newVariants = []
	for (const v of product.variants) {
		if (!v.name) continue
		if (v.isExisting) {
			existingToUpdate.push({ item_code: v.item_code, price: v.price, disabled: v.disabled ? 1 : 0 })
		} else {
			if (!v.attributes || !v.attributes.length) v.attributes = [{ attribute: "Type", value: v.name }]
			if (!v.item_code) throw new Error(__("Write the code of every variant."))
			newVariants.push({
				item_code: v.item_code,
				name: v.name,
				price: v.price,
				// This variant's own rates, set in its prices dialog before save.
				prices: (v.prices || []).filter((p) => p.price_list).map((p) => ({
					price_list: p.price_list,
					price: Number(p.price) || 0,
				})),
				attributes: v.attributes.map((a) => ({ attribute: a.attribute, value: a.value })),
			})
		}
	}

	// Enqueue new variant creation as a background job (returns immediately)
	if (newVariants.length > 0) {
		await frappeCall({
			method: "ecs_posnext.api.item_manager.bulk_create_variants",
			args: {
				template_code: product.item_code,
				variants: newVariants,
				template_name: product.item_name,
				template_name_arabic: product.custom_item_name_arabic || "",
				item_group: product.item_group,
			},
		})
		savingInBackground.value = true
	}

	// Bulk-update existing variant rates synchronously (fast, no new variants needed)
	if (existingToUpdate.length > 0) {
		await frappeCall({
			method: "ecs_posnext.api.item_manager.bulk_update_variant_rates",
			args: { variants: existingToUpdate },
		})
	}

	// Packaging of existing variants that was changed in the variant packaging dialog
	// (or by "make all follow the template"). Untouched variants are not sent.
	const pkgChanged = product.variants.filter((v) => v.isExisting && v.pkgDirty)
	if (pkgChanged.length > 0) {
		await frappeCall({
			method: "ecs_posnext.api.item_manager.save_variant_packaging",
			args: {
				template_item: product.item_code,
				variants: pkgChanged.map((v) => ({
					item_code: v.item_code,
					follow_template: v.pkgOwn ? 0 : 1,
					dinein: v.pkgOwn ? packagingRowsPayload(v.pkgDinein) : [],
					takeaway: v.pkgOwn ? packagingRowsPayload(v.pkgTakeaway) : [],
				})),
			},
		})
		pkgChanged.forEach((v) => { v.pkgDirty = false })
	}
}

async function bulkSaveVariantPrices() {
	// Write back ONLY the rates a variant actually has, on the lists it actually
	// has them for. A list a variant isn't priced on is left alone rather than
	// being filled with a fallback number — there is no template-level price list
	// and no default list to fall back to.
	const entries = []
	for (const v of product.variants) {
		if (!v.item_code) continue
		for (const p of (v.prices || [])) {
			if (!p.price_list) continue
			entries.push({ item_code: v.item_code, price_list: p.price_list, price: Number(p.price) || 0 })
		}
	}
	if (entries.length === 0) return
	await frappeCall({
		method: "ecs_posnext.api.item_manager.bulk_upsert_item_prices",
		args: { entries },
	})
}

// =========================================================================
// Variant Prices Dialog
// =========================================================================
function openVariantPricesDialog(variant) {
	currentVariantForPrices.value = variant
	// variant.prices is already authoritative — loaded with the variant list.
	currentVariantPrices.value = (variant.prices || []).map((p) => ({ ...p }))

	if (currentVariantPrices.value.length === 0 && priceLists.value.length > 0) {
		addVariantPriceRow()
	}

	showVariantPricesDialog.value = true
}

function addVariantPriceRow() {
	// No default price list and no inherited price: the user picks both, so a
	// rate can never land on a list they didn't choose.
	currentVariantPrices.value.push({ price_list: "", price: 0 })
}

function removeVariantPriceRow(idx) {
	currentVariantPrices.value.splice(idx, 1)
}

async function saveVariantPrices() {
	const variant = currentVariantForPrices.value
	if (!variant) return

	const rows = currentVariantPrices.value.filter((p) => p.price_list)
	const lists = rows.map((p) => p.price_list)
	if (new Set(lists).size !== lists.length) {
		showMessage(__("The same price list is written twice."), "error")
		return
	}

	// Not saved yet: hold the rates on the variant; they're created with it.
	if (!variant.isExisting) {
		variant.prices = rows.map((p) => ({ ...p }))
		showVariantPricesDialog.value = false
		return
	}

	saving.value = true
	try {
		// Delete only the rows the user actually removed — never clear everything
		// first, which would lose the rates if a later write failed.
		const removed = (variant.prices || []).filter(
			(old) => old.name && !rows.some((p) => p.name === old.name),
		)
		for (const p of removed) {
			await frappeCall({ method: "frappe.client.delete", args: { doctype: "Item Price", name: p.name } })
		}
		if (rows.length > 0) {
			await frappeCall({
				method: "ecs_posnext.api.item_manager.bulk_upsert_item_prices",
				args: {
					entries: rows.map((p) => ({
						item_code: variant.item_code,
						price_list: p.price_list,
						price: Number(p.price) || 0,
					})),
				},
			})
		}
		variant.prices = rows.map((p) => ({ ...p }))
		showMessage(__("The prices of the variant were saved"))
		showVariantPricesDialog.value = false
	} catch (e) {
		console.error(e)
		showMessage(e.message || __("The prices could not be saved"), "error")
	}
	saving.value = false
}

function _uniqueAbbr(value, usedAbbrs) {
	let base = value.replace(/[^A-Za-z0-9]/g, "").toUpperCase()
	// Non-Latin values (e.g. Arabic) strip down to an empty base — fall back to
	// a safe placeholder so we still produce a usable, unique abbreviation
	// instead of looping forever.
	if (!base) base = "V"
	// Try lengths 2, 3, 4 … up to the base length, then append a counter.
	for (let len = 2; len <= base.length; len++) {
		const candidate = base.substring(0, len)
		if (!usedAbbrs.has(candidate)) { usedAbbrs.add(candidate); return candidate }
	}
	// All prefix lengths collide — append a numeric suffix
	let i = 1
	while (true) {
		const candidate = base.substring(0, 3) + i
		if (!usedAbbrs.has(candidate)) { usedAbbrs.add(candidate); return candidate }
		i++
	}
}

async function ensureAttributeExists(name, values) {
	const chk = await frappeCall({ method: "frappe.client.get_value", args: { doctype: "Item Attribute", filters: { name }, fieldname: "name" } })
	const exists = !!(chk.message && chk.message.name)
	if (!exists) {
		const usedAbbrs = new Set()
		await frappeCall({ method: "frappe.client.insert", args: { doc: { doctype: "Item Attribute", attribute_name: name, item_attribute_values: values.map((v) => ({ attribute_value: v, abbr: _uniqueAbbr(v, usedAbbrs) })) } } })
	} else {
		const d = await frappeCall({ method: "frappe.client.get", args: { doctype: "Item Attribute", name } })
		const ev = (d.message.item_attribute_values || []).map((v) => v.attribute_value)
		const nv = values.filter((v) => !ev.includes(v))
		if (nv.length) {
			const doc = d.message
			// Seed usedAbbrs from already-saved values to avoid clashing with them
			const usedAbbrs = new Set((doc.item_attribute_values || []).map((v) => v.abbr))
			for (const v of nv) doc.item_attribute_values.push({ attribute_value: v, abbr: _uniqueAbbr(v, usedAbbrs) })
			await frappeCall({ method: "frappe.client.save", args: { doc } })
		}
	}
}

async function fetchPriceLists() {
	try {
		const res = await frappeCall({ method: "frappe.client.get_list", args: { doctype: "Price List", fields: ["name"], filters: { enabled: 1, selling: 1 }, limit_page_length: 0 } })
		// Hide the "El Menus" price list from the product editor selectors.
		priceLists.value = (res.message || []).filter((pl) => (pl.name || "").trim().toLowerCase() !== "el menus")
	} catch (e) { console.error(e) }
}

// =========================================================================
// Lifecycle
// =========================================================================
onMounted(loadData)
</script>

<style scoped>
.card{@apply rounded-xl border border-gray-200 bg-white p-4}
.card-title{@apply text-base font-bold text-gray-900}
.form-input{@apply w-full h-10 border border-gray-300 rounded-lg px-3 text-sm bg-white text-gray-900 focus:ring-2 focus:ring-blue-500 focus:border-blue-500 disabled:bg-gray-100 disabled:text-gray-700}
[dir="rtl"] select.form-input{background-position:left 0.5rem center;padding-left:2rem;padding-right:0.75rem}
.form-lbl{@apply block text-sm font-semibold text-gray-800 mb-1}
.toggle-cb{@apply w-[18px] h-[18px] mt-0.5 flex-shrink-0 rounded border-gray-400 text-blue-600 focus:ring-blue-500}
.tbl-th{@apply bg-gray-50 text-gray-700 font-semibold text-xs py-3 px-3 whitespace-nowrap}
.tbl-td{@apply py-3 px-3 text-sm text-gray-900 align-middle}
</style>
