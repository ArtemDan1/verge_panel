<script setup>
defineProps({ size: { type: Number, default: 24 } })

// Bound (not literal) attributes: these files live in public/ and are served
// at ./branding/... at runtime, so Vite must not try to resolve them
// as module imports at build time.
const dark = './branding/verge-app-icon-dark.svg'
const light = './branding/verge-app-icon-light.svg'
</script>

<template>
  <picture>
    <source :srcset="light" media="(prefers-color-scheme: dark)" />
    <img :src="dark" alt="Verge Panel" :width="size" :height="size" class="rounded-[22%]" />
  </picture>
</template>
