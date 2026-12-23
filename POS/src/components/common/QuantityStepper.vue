<template>
	<div class="flex items-center justify-between gap-2">
		<span class="text-sm font-bold text-gray-900">{{ __('Quantity') }}</span>
		<div class="flex items-center gap-1.5">
			<button
				type="button"
				@click="set(modelValue - 1)"
				:disabled="modelValue <= 1"
				:aria-label="__('Decrease quantity')"
				class="w-10 h-10 rounded-lg border border-gray-300 bg-white text-xl font-bold text-gray-800 hover:bg-gray-100 active:bg-gray-200 disabled:opacity-40 disabled:cursor-not-allowed touch-manipulation"
			>−</button>
			<input
				:value="modelValue"
				@focus="$event.target.select()"
				@change="onTyped"
				type="text"
				inputmode="numeric"
				:aria-label="__('Quantity')"
				class="w-14 h-10 rounded-lg border border-gray-300 bg-white text-center text-lg font-bold text-gray-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
			/>
			<button
				type="button"
				@click="set(modelValue + 1)"
				:aria-label="__('Increase quantity')"
				class="w-10 h-10 rounded-lg bg-blue-600 text-xl font-bold text-white hover:bg-blue-700 active:bg-blue-800 touch-manipulation"
			>+</button>
		</div>
	</div>
</template>

<script setup>
const props = defineProps({ modelValue: { type: Number, default: 1 } })
const emit = defineEmits(["update:modelValue"])

function set(value) {
	emit("update:modelValue", Math.max(1, Math.floor(Number(value) || 1)))
}

function onTyped(event) {
	const value = Math.max(1, Math.floor(Number(event.target.value) || 1))
	set(value)
	// Show the corrected number even when it equals the current one
	event.target.value = value
}
</script>
