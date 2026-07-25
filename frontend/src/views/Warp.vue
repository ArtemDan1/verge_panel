<script setup>
import { ref, onMounted } from 'vue'
import { toast } from 'vue-sonner'
import { api } from '../api'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Badge } from '@/components/ui/badge'

const text = ref('')
const healthy = ref(null)

async function load() {
  const { suffixes } = await api.getWarpDomains()
  text.value = suffixes.join('\n')
  try { healthy.value = (await api.getWarpStatus()).healthy } catch { healthy.value = null }
}
async function save() {
  const suffixes = text.value.split('\n').map((s) => s.trim()).filter(Boolean)
  try {
    const res = await api.putWarpDomains(suffixes)
    text.value = res.suffixes.join('\n')
    toast.success('Сохранено')
  } catch { toast.error('Ошибка сохранения') }
}
onMounted(load)
</script>

<template>
  <div class="mb-6 flex items-center justify-between">
    <h2 class="text-2xl font-semibold tracking-tight">WARP-домены</h2>
    <Badge v-if="healthy !== null" :class="healthy ? 'bg-green-600 text-white' : 'bg-red-600 text-white'">
      {{ healthy ? 'роутер активен' : 'роутер недоступен — трафик напрямую' }}
    </Badge>
  </div>
  <Card class="max-w-xl">
    <CardContent class="space-y-3 pt-6">
      <p class="text-sm text-muted-foreground">По одному домену/суффиксу на строку. Эти домены пойдут через Cloudflare WARP.</p>
      <Textarea v-model="text" :rows="10" class="font-mono text-xs" placeholder="gemini.google.com&#10;generativelanguage.googleapis.com" />
      <Button @click="save">Сохранить</Button>
    </CardContent>
  </Card>
</template>
