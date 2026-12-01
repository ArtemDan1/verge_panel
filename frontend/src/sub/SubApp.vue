<script setup>
import { ref, onMounted } from 'vue'
import QRCode from 'qrcode'
import { formatBytes, formatDate, remainingLabel } from '@/lib/format'

const sub = window.__SUB__ || { label: '', sub_url: '', platform: 'desktop', deeplinks: {}, usage: null }
const usage = sub.usage || null
const qr = ref('')
const copied = ref(false)

function usagePct() {
  if (!usage || usage.traffic_limit_bytes == null || usage.traffic_limit_bytes === 0) return 0
  return Math.min(100, Math.round((usage.used_bytes / usage.traffic_limit_bytes) * 100))
}

async function copyLink() {
  await navigator.clipboard.writeText(sub.sub_url)
  copied.value = true
  setTimeout(() => (copied.value = false), 1500)
}

onMounted(async () => {
  if (sub.sub_url) qr.value = await QRCode.toDataURL(sub.sub_url, { width: 240, margin: 1 })
})
</script>

<template>
  <main class="mx-auto max-w-md px-4 py-10">
    <div class="card text-center">
      <h1 class="text-xl font-semibold">{{ sub.label }}</h1>
      <p class="mt-1 text-sm text-neutral-500">Подписка для подключения</p>

      <div v-if="usage" class="mt-4 space-y-1 text-left">
        <div class="h-1.5 w-full overflow-hidden rounded bg-neutral-200 dark:bg-neutral-800">
          <div class="h-full bg-indigo-600" :style="{ width: usagePct() + '%' }"></div>
        </div>
        <div class="flex justify-between text-xs text-neutral-500">
          <span>{{ formatBytes(usage.used_bytes) }} · {{ remainingLabel(usage) }}</span>
          <span>до {{ formatDate(usage.expires_at) }}</span>
        </div>
      </div>

      <img v-if="qr" :src="qr" alt="QR" class="mx-auto mt-6 rounded-lg bg-white p-2" />

      <div class="mt-6 flex flex-col gap-2">
        <a class="btn" :href="sub.deeplinks.verge">Импорт в Verge</a>
        <a v-if="sub.alt_sub_url" class="btn-ghost" :href="sub.alt_sub_url">Запасная ссылка через релей</a>
        <button class="btn-ghost mt-1" @click="copyLink">
          {{ copied ? 'Скопировано!' : 'Скопировать ссылку' }}
        </button>
      </div>
    </div>
  </main>
</template>
