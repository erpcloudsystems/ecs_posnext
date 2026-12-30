<!-- How loud the alerts are on this device, with a button to hear them. -->
<template>
	<div ref="root" class="relative">
		<button
			type="button"
			@click="open = !open"
			:title="__('Alert Volume')"
			:aria-label="__('Alert Volume')"
			:aria-expanded="open"
			class="flex items-center gap-1.5 rounded-lg px-2.5 py-2 text-sm font-semibold transition-colors"
			:class="dark ? 'bg-gray-800 text-white hover:bg-gray-700' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'"
		>
			<FeatherIcon :name="alertVolume < 50 ? 'volume-1' : 'volume-2'" class="h-4 w-4" />
			<span dir="ltr">{{ alertVolume }}%</span>
		</button>
		<div v-if="open" class="absolute end-0 top-full z-[600] mt-2 w-64 rounded-xl border border-gray-200 bg-white p-4 text-gray-900 shadow-xl">
			<p class="text-sm font-bold">{{ __("Alert Volume") }}</p>
			<p class="mt-0.5 text-xs text-gray-500">{{ __("Saved on this device only.") }}</p>
			<input
				v-model.number="alertVolume"
				type="range"
				:min="MIN_VOLUME"
				max="100"
				step="10"
				class="mt-3 w-full accent-blue-600"
				:aria-label="__('Alert Volume')"
				@change="playNewOrderTones"
			/>
			<button type="button" @click="playNewOrderTones" class="mt-3 w-full rounded-lg bg-blue-600 py-2 text-sm font-semibold text-white hover:bg-blue-700">
				{{ __("Test the Sound") }}
			</button>
		</div>
	</div>
</template>

<script setup>
import { FeatherIcon } from "frappe-ui"
import { onBeforeUnmount, onMounted, ref } from "vue"
import { alertVolume, MIN_VOLUME, playNewOrderTones } from "@/utils/alertSound"

defineProps({ dark: Boolean })

const root = ref(null)
const open = ref(false)
const closeOutside = (event) => {
	if (open.value && !root.value?.contains(event.target)) open.value = false
}
onMounted(() => document.addEventListener("click", closeOutside))
onBeforeUnmount(() => document.removeEventListener("click", closeOutside))
</script>
