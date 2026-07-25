<script setup>
import { ref, onMounted, onUnmounted, reactive, computed } from 'vue'
import { toast } from 'vue-sonner'
import { api } from '../api'
import { formatBytes, formatDate, relativeTime, remainingLabel, bytesToGb, gbToBytes } from '@/lib/format'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { Badge } from '@/components/ui/badge'
import { Progress } from '@/components/ui/progress'
import { Card } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@/components/ui/dialog'

const clients = ref([])

const selected = ref(new Set())
const allSelected = computed(() => clients.value.length > 0 && selected.value.size === clients.value.length)

function toggleOne(id) {
  const s = new Set(selected.value)
  s.has(id) ? s.delete(id) : s.add(id)
  selected.value = s
}
function toggleAll() {
  selected.value = allSelected.value ? new Set() : new Set(clients.value.map((c) => c.id))
}
function clearSelection() { selected.value = new Set() }

const listDialogOpen = ref(false)
const listText = ref('')
const bulkDialogOpen = ref(false)
const bulkField = ref('limit') // 'limit' | 'period'
const bulkValue = ref('')

async function afterBulk(msg) { clearSelection(); await load(); toast.success(msg) }

async function bulkDelete() {
  if (!confirm(`Удалить выбранных клиентов (${selected.value.size})?`)) return
  try { await api.bulkDeleteClients([...selected.value]); await afterBulk('Удалено') }
  catch { toast.error('Ошибка удаления') }
}
async function bulkEnable(val) {
  try { await api.bulkUpdateClients({ ids: [...selected.value], enabled: val }); await afterBulk('Готово') }
  catch { toast.error('Ошибка') }
}
function openBulkField(field) { bulkField.value = field; bulkValue.value = ''; bulkDialogOpen.value = true }
async function saveBulkField() {
  const payload = { ids: [...selected.value] }
  if (bulkField.value === 'limit') {
    payload.traffic_limit_bytes = bulkValue.value === '' ? null : gbToBytes(Number(bulkValue.value))
  } else {
    payload.period_days = Number(bulkValue.value)
  }
  try { await api.bulkUpdateClients(payload); bulkDialogOpen.value = false; await afterBulk('Сохранено') }
  catch { toast.error('Ошибка сохранения') }
}
async function submitList() {
  const labels = listText.value.split('\n').map((s) => s.trim()).filter(Boolean)
  if (!labels.length) return
  try { await api.bulkCreateClients(labels); listDialogOpen.value = false; listText.value = ''; await load(); toast.success(`Добавлено: ${labels.length}`) }
  catch { toast.error('Ошибка добавления') }
}

const dialogOpen = ref(false)
const editing = ref(null) // client id or null for create
const form = reactive({ label: '', limitGb: '', period_days: 30, auto_renew: false })

async function load() { clients.value = await api.clients() }

let refreshTimer = null
onMounted(() => {
  load()
  refreshTimer = setInterval(load, 15000)
})
onUnmounted(() => clearInterval(refreshTimer))

function openCreate() {
  editing.value = null
  Object.assign(form, { label: '', limitGb: '', period_days: 30, auto_renew: false })
  dialogOpen.value = true
}
function openEdit(c) {
  editing.value = c.id
  Object.assign(form, {
    label: c.label,
    limitGb: c.traffic_limit_bytes == null ? '' : String(bytesToGb(c.traffic_limit_bytes)),
    period_days: c.period_days,
    auto_renew: c.auto_renew,
  })
  dialogOpen.value = true
}
async function save() {
  const payload = {
    label: form.label,
    traffic_limit_bytes: form.limitGb === '' ? null : gbToBytes(Number(form.limitGb)),
    period_days: Number(form.period_days),
    auto_renew: form.auto_renew,
  }
  try {
    if (editing.value == null) await api.createClient(payload)
    else await api.updateClient(editing.value, payload)
    dialogOpen.value = false
    await load()
    toast.success('Сохранено')
  } catch { toast.error('Ошибка сохранения') }
}
async function toggle(c) { await api.updateClient(c.id, { enabled: !c.enabled }); await load() }
async function remove(c) { await api.deleteClient(c.id); await load(); toast.success('Удалён') }

function statusOf(c) {
  if (c.effective_active) return { text: 'активен', cls: 'bg-green-600 text-white' }
  if (!c.enabled) return { text: 'выкл', cls: 'bg-neutral-500 text-white' }
  if (c.traffic_limit_bytes != null && c.used_bytes >= c.traffic_limit_bytes)
    return { text: 'лимит', cls: 'bg-amber-600 text-white' }
  return { text: 'истёк', cls: 'bg-red-600 text-white' }
}
function connectionOf(c) {
  return c.online
    ? { text: 'Online', cls: 'bg-green-600 text-white' }
    : { text: 'Offline', cls: 'bg-neutral-500 text-white' }
}
function usagePct(c) {
  if (c.traffic_limit_bytes == null || c.traffic_limit_bytes === 0) return 0
  return Math.min(100, Math.round((c.used_bytes / c.traffic_limit_bytes) * 100))
}

function subUrl(c) { return `${location.origin}/sub/${c.sub_uuid}` }
</script>

<template>
  <div class="mb-6 flex items-center justify-between">
    <h2 class="text-2xl font-semibold tracking-tight">Клиенты</h2>
    <div class="flex gap-2">
      <Button variant="outline" @click="listDialogOpen = true">Добавить списком</Button>
      <Button @click="openCreate">Добавить</Button>
    </div>
  </div>

  <div v-if="selected.size" class="mb-3 flex flex-wrap items-center gap-2 rounded-md border bg-muted/40 p-2 text-sm">
    <span class="px-1 font-medium">{{ selected.size }} выбрано</span>
    <Button variant="ghost" size="sm" @click="clearSelection">Снять выделение</Button>
    <span class="mx-1 h-4 w-px bg-border"></span>
    <Button variant="ghost" size="sm" @click="openBulkField('limit')">Лимит трафика</Button>
    <Button variant="ghost" size="sm" @click="openBulkField('period')">Период</Button>
    <Button variant="ghost" size="sm" @click="bulkEnable(true)">Включить</Button>
    <Button variant="ghost" size="sm" @click="bulkEnable(false)">Выключить</Button>
    <Button variant="ghost" size="sm" class="text-destructive" @click="bulkDelete">Удалить</Button>
  </div>

  <Card class="overflow-x-auto p-0">
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead class="w-8">
            <input type="checkbox" :checked="allSelected" @change="toggleAll" />
          </TableHead>
          <TableHead>Имя</TableHead>
          <TableHead>Трафик</TableHead>
          <TableHead>Срок</TableHead>
          <TableHead>Статус</TableHead>
          <TableHead>Подключение</TableHead>
          <TableHead>Подписка</TableHead>
          <TableHead>Вкл</TableHead>
          <TableHead></TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        <template v-for="c in clients" :key="c.id">
          <TableRow>
            <TableCell class="w-8">
              <input type="checkbox" :checked="selected.has(c.id)" @change="toggleOne(c.id)" />
            </TableCell>
            <TableCell>
              <div class="font-medium">{{ c.label }}</div>
              <div class="font-mono text-xs text-muted-foreground">{{ c.username }}</div>
            </TableCell>
            <TableCell class="min-w-40">
              <Progress :model-value="usagePct(c)" class="h-1.5" />
              <div class="mt-1 text-xs text-muted-foreground">{{ formatBytes(c.used_bytes) }} · {{ remainingLabel(c) }}</div>
            </TableCell>
            <TableCell class="whitespace-nowrap">{{ formatDate(c.expires_at) }}</TableCell>
            <TableCell><Badge :class="statusOf(c).cls">{{ statusOf(c).text }}</Badge></TableCell>
            <TableCell class="whitespace-nowrap">
              <Badge :class="connectionOf(c).cls">{{ connectionOf(c).text }}</Badge>
              <div class="mt-1 text-xs text-muted-foreground">{{ relativeTime(c.last_seen_at) }}</div>
            </TableCell>
            <TableCell>
              <Button as-child variant="ghost" size="sm">
                <a :href="subUrl(c)" target="_blank" rel="noopener">Подписка</a>
              </Button>
            </TableCell>
            <TableCell><Switch :model-value="c.enabled" @update:model-value="toggle(c)" /></TableCell>
            <TableCell class="whitespace-nowrap text-right">
              <Button variant="ghost" size="sm" @click="openEdit(c)">Изменить</Button>
              <Button variant="ghost" size="sm" class="text-destructive" @click="remove(c)">Удалить</Button>
            </TableCell>
          </TableRow>
        </template>
        <TableRow v-if="!clients.length">
          <TableCell colspan="9" class="py-8 text-center text-muted-foreground">Пока нет клиентов — добавьте первого.</TableCell>
        </TableRow>
      </TableBody>
    </Table>
  </Card>

  <Dialog v-model:open="dialogOpen">
    <DialogContent class="sm:max-w-sm">
      <DialogHeader><DialogTitle>{{ editing == null ? 'Новый клиент' : 'Изменить клиента' }}</DialogTitle></DialogHeader>
      <div class="space-y-4">
        <div class="space-y-1.5"><Label for="lbl">Имя</Label><Input id="lbl" v-model="form.label" /></div>
        <div class="space-y-1.5"><Label for="lim">Лимит трафика, ГБ (пусто = безлимит)</Label>
          <Input id="lim" v-model="form.limitGb" type="number" min="0" step="0.1" /></div>
        <div class="space-y-1.5"><Label for="per">Период, дней</Label>
          <Input id="per" v-model="form.period_days" type="number" min="1" /></div>
        <div class="flex items-center gap-2"><Switch id="ar" v-model="form.auto_renew" /><Label for="ar">Автопродление</Label></div>
      </div>
      <DialogFooter>
        <Button variant="ghost" @click="dialogOpen = false">Отмена</Button>
        <Button @click="save">Сохранить</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>

  <Dialog v-model:open="listDialogOpen">
    <DialogContent class="sm:max-w-sm">
      <DialogHeader><DialogTitle>Добавить списком</DialogTitle></DialogHeader>
      <div class="space-y-1.5">
        <Label for="lst">Имена, по одному на строку</Label>
        <textarea id="lst" v-model="listText" rows="8"
          class="flex w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"></textarea>
      </div>
      <DialogFooter>
        <Button variant="ghost" @click="listDialogOpen = false">Отмена</Button>
        <Button @click="submitList">Добавить</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>

  <Dialog v-model:open="bulkDialogOpen">
    <DialogContent class="sm:max-w-sm">
      <DialogHeader><DialogTitle>{{ bulkField === 'limit' ? 'Лимит трафика' : 'Период' }}</DialogTitle></DialogHeader>
      <div class="space-y-1.5">
        <Label for="bv">{{ bulkField === 'limit' ? 'Лимит, ГБ (пусто = безлимит)' : 'Период, дней' }}</Label>
        <Input id="bv" v-model="bulkValue" type="number" :min="bulkField === 'limit' ? 0 : 1"
          :step="bulkField === 'limit' ? 0.1 : 1" />
      </div>
      <DialogFooter>
        <Button variant="ghost" @click="bulkDialogOpen = false">Отмена</Button>
        <Button @click="saveBulkField">Применить</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
