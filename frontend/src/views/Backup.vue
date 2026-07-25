<script setup>
import { ref } from 'vue'
import { toast } from 'vue-sonner'
import { api } from '../api'
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@/components/ui/dialog'

const file = ref(null)
const busy = ref(false)
const confirmOpen = ref(false)

function pick(e) { file.value = e.target.files[0] || null }
async function doExport() {
  busy.value = true
  try { await api.exportBackup() } catch { toast.error('Ошибка экспорта') }
  busy.value = false
}
async function doImport() {
  confirmOpen.value = false
  if (!file.value) return
  busy.value = true
  try { await api.importBackup(file.value); toast.success('База восстановлена') }
  catch { toast.error('Ошибка импорта') }
  busy.value = false
}
</script>

<template>
  <h2 class="mb-6 text-2xl font-semibold tracking-tight">Бэкап / переезд</h2>

  <Card class="mb-4 max-w-xl">
    <CardHeader><CardTitle>Экспорт</CardTitle></CardHeader>
    <CardContent class="space-y-3">
      <p class="text-sm text-muted-foreground">Скачать полную копию базы (клиенты, настройки).</p>
      <Button :disabled="busy" @click="doExport">Скачать .dump</Button>
    </CardContent>
  </Card>

  <Card class="max-w-xl">
    <CardHeader><CardTitle>Импорт</CardTitle></CardHeader>
    <CardContent class="space-y-3">
      <p class="text-sm text-destructive">Внимание: импорт полностью перезапишет текущую базу.</p>
      <Input type="file" accept=".dump" @change="pick" />
      <Button variant="destructive" :disabled="!file || busy" @click="confirmOpen = true">Восстановить из файла</Button>
      <p v-if="busy" class="text-sm text-muted-foreground">Выполняется…</p>
    </CardContent>
  </Card>

  <Dialog v-model:open="confirmOpen">
    <DialogContent class="sm:max-w-sm">
      <DialogHeader><DialogTitle>Перезаписать базу?</DialogTitle></DialogHeader>
      <p class="text-sm text-muted-foreground">Текущие данные будут заменены содержимым файла. Действие необратимо.</p>
      <DialogFooter>
        <Button variant="ghost" @click="confirmOpen = false">Отмена</Button>
        <Button variant="destructive" @click="doImport">Да, восстановить</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
