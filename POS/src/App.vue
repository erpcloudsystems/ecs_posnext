<template>
  <div>
    <router-view :key="translationVersion" />
    <Toast />
    <NeedMyActionAlert />
  </div>
</template>

<script setup>
import Toast from "@/components/common/Toast.vue"
import NeedMyActionAlert from "@/components/common/NeedMyActionAlert.vue"
import { translationVersion } from "@/utils/translation"
</script>
