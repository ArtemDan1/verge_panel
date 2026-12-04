<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { toast } from 'vue-sonner'
import { api } from '../api'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'

const statusLabels = {
  pending: ['Ждёт установки', 'secondary'],
  dns_mismatch: ['DNS не туда', 'destructive'],
  unreachable: ['Нет ответа', 'destructive'],
  ok: ['Работает', 'default'],
}
const caaLabels = {
  ok: ['Настроена', 'text-green-700 dark:text-green-400', 'CAA закреплена за аккаунтом Caddy'],
  missing: ['Нет записи', 'text-amber-700 dark:text-amber-400', 'Захваченный релей может выпустить сертификат и перехватить пароли'],
  mismatch: ['Не совпадает', 'text-red-700 dark:text-red-400', 'CAA указывает на другой аккаунт или запрещает выпуск сертификата'],
}
const rows = ref([])
const record = ref(null)
const loadError = ref(false)
const loaded = ref(false)
const dialog = ref(null)
const selected = ref(null)
const installation = ref(null)
const name = ref('')
const domain = ref('')
const busy = ref(false)
let refreshId = 0
let timer

async function refresh() {
  const id = ++refreshId
  const [relays, caa] = await Promise.allSettled([api.relays(), api.relayCaa()])
  if (id !== refreshId) return
  loadError.value = relays.status === 'rejected'
  if (relays.status === 'fulfilled') {
    rows.value = relays.value
    loaded.value = true
  }
  if (caa.status === 'fulfilled') record.value = caa.value.record
}

onMounted(() => {
  refresh()
  timer = setInterval(refresh, 30000)
})
onUnmounted(() => {
  clearInterval(timer)
  ++refreshId
})

function openCreate() {
  name.value = ''
  domain.value = ''
  dialog.value = 'create'
}

async function mutate(action) {
  busy.value = true
  try {
    await action()
    await refresh()
  } catch (error) {
    const message = {
      'HTTP 409': 'Релей с таким именем или доменом уже существует',
      'HTTP 422': 'Проверьте имя и домен релея',
    }[error.message]
    toast.error(message || 'Операцию с релеем выполнить не удалось')
  } finally {
    busy.value = false
  }
}

function create() {
  return mutate(async () => {
    const relay = await api.createRelay({ name: name.value, domain: domain.value })
    selected.value = relay
    installation.value = relay
    dialog.value = 'command'
  })
}

function newCommand() {
  return mutate(async () => {
    installation.value = await api.newInstallToken(selected.value.id)
    dialog.value = 'command'
  })
}

function remove() {
  return mutate(async () => {
    await api.deleteRelay(selected.value.id)
    dialog.value = null
  })
}

async function copy(value) {
  try {
    await navigator.clipboard.writeText(value)
    toast.success('Скопировано')
  } catch {
    toast.error('Не удалось скопировать')
  }
}
</script>

<template>
  <div class="mb-6 flex items-center justify-between gap-4">
    <h2 class="text-2xl font-semibold tracking-tight">Релеи</h2>
    <Button :disabled="busy" @click="openCreate">Добавить релей</Button>
  </div>

  <div v-if="record" class="mb-4 flex flex-wrap items-center gap-2 text-sm">
    <span>CAA</span>
    <code class="break-all rounded bg-muted px-2 py-1">{{ record }}</code>
    <Button variant="outline" size="sm" @click="copy(record)">Скопировать CAA</Button>
  </div>
  <p v-else class="mb-4 text-sm text-muted-foreground">CAA-запись появится после регистрации аккаунта Caddy в Let's Encrypt.</p>
  <p v-if="loadError" role="alert" class="mb-4 text-sm text-destructive">Не удалось обновить список релеев.</p>
  <p v-else-if="!loaded" class="text-sm text-muted-foreground">Загрузка релеев…</p>
  <p v-else-if="!rows.length" class="text-sm text-muted-foreground">Релеев пока нет.</p>

  <div v-if="rows.length" class="rounded-md border">
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Имя и домен</TableHead>
          <TableHead>Статус</TableHead>
          <TableHead>IP</TableHead>
          <TableHead>Задержка</TableHead>
          <TableHead>Проверено</TableHead>
          <TableHead>CAA</TableHead>
          <TableHead>Включён</TableHead>
          <TableHead><span class="sr-only">Действия</span></TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        <TableRow v-for="relay in rows" :key="relay.id">
          <TableCell>
            <div class="font-medium">{{ relay.name }}</div>
            <div class="text-xs text-muted-foreground">{{ relay.domain }}</div>
          </TableCell>
          <TableCell>
            <Badge :variant="statusLabels[relay.status]?.[1]" :class="relay.status === 'ok' ? 'bg-green-600 text-white' : ''">
              {{ statusLabels[relay.status]?.[0] || relay.status }}
            </Badge>
            <p v-if="relay.last_error" class="mt-1 whitespace-normal text-xs text-muted-foreground">{{ relay.last_error }}</p>
          </TableCell>
          <TableCell class="whitespace-normal font-mono text-xs">{{ relay.resolved_ips.split(',').filter(Boolean).join(', ') || '—' }}</TableCell>
          <TableCell>{{ relay.latency_ms == null ? '—' : relay.latency_ms + ' мс' }}</TableCell>
          <TableCell>{{ relay.last_check_at ? new Date(relay.last_check_at).toLocaleString('ru-RU') : '—' }}</TableCell>
          <TableCell>
            <Badge v-if="relay.caa_status" variant="outline" :class="caaLabels[relay.caa_status]?.[1]" :title="caaLabels[relay.caa_status]?.[2]">
              {{ caaLabels[relay.caa_status]?.[0] }}
            </Badge>
            <span v-else title="CAA ещё не проверялась">—</span>
          </TableCell>
          <TableCell>
            <Switch :model-value="relay.enabled" :disabled="busy" :aria-label="'Включён · ' + relay.name"
              @update:model-value="enabled => mutate(() => api.updateRelay(relay.id, { enabled }))" />
          </TableCell>
          <TableCell>
            <Button variant="ghost" size="sm" :disabled="busy" @click="selected = relay; dialog = 'actions'">Действия</Button>
          </TableCell>
        </TableRow>
      </TableBody>
    </Table>
  </div>

  <Dialog :open="dialog !== null" @update:open="open => { if (!open && !busy) dialog = null }">
    <DialogContent :class="dialog === 'command' ? 'max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-2xl' : ''">
      <template v-if="dialog === 'create'">
        <DialogHeader>
          <DialogTitle>Добавить релей</DialogTitle>
          <DialogDescription>Лучше отдельный домен, чем поддомен основного. Сертификаты публичны и связывают релей с сервером.</DialogDescription>
        </DialogHeader>
        <form class="space-y-4" @submit.prevent="create">
          <div class="space-y-2">
            <Label for="relay-name">Имя</Label>
            <Input id="relay-name" v-model="name" maxlength="32" required placeholder="Москва-1" :disabled="busy" />
          </div>
          <div class="space-y-2">
            <Label for="relay-domain">Домен</Label>
            <Input id="relay-domain" v-model="domain" maxlength="253" required placeholder="relay.example.net" :disabled="busy" />
          </div>
          <DialogFooter><Button type="submit" :disabled="busy">Добавить</Button></DialogFooter>
        </form>
      </template>

      <template v-else-if="dialog === 'command'">
        <DialogHeader>
          <DialogTitle>Установка релея</DialogTitle>
          <DialogDescription>Запустите на VPS от root. Для SSH только по ключам добавьте ключ и замените <code>bash</code> на <code>bash -s -- --harden</code>.</DialogDescription>
        </DialogHeader>
        <pre class="whitespace-pre-wrap break-all rounded bg-muted p-3 text-sm">{{ installation.install_command }}</pre>
        <Button class="justify-self-start" @click="copy(installation.install_command)">Скопировать команду</Button>
        <details class="min-w-0 space-y-3">
          <summary class="cursor-pointer font-medium">Показать скрипт установки</summary>
          <p class="text-sm text-muted-foreground">
            Если VPS не может скачать скрипт с панели, скопируйте его в файл <code>install.sh</code>
            на VPS и запустите от root командой <code>bash install.sh</code>.
            Для SSH только по ключам сначала добавьте ключ и запустите <code>bash install.sh --harden</code>.
          </p>
          <pre class="max-h-64 overflow-auto rounded bg-muted p-3 text-xs" tabindex="0" aria-label="Скрипт установки">{{ installation.install_script }}</pre>
          <Button variant="outline" @click="copy(installation.install_script)">Скопировать скрипт</Button>
        </details>
        <p class="text-sm">Поставьте A-запись <strong>{{ selected.domain }}</strong> на IP релея.</p>
        <p v-if="record" class="break-all text-sm">CAA-запись для этого домена <code>{{ record }}</code></p>
      </template>

      <template v-else-if="dialog === 'actions'">
        <DialogHeader>
          <DialogTitle>{{ selected.name }}</DialogTitle>
          <DialogDescription>{{ selected.domain }}</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" :disabled="busy" @click="newCommand">Новая команда установки</Button>
          <Button variant="destructive" :disabled="busy" @click="dialog = 'delete'">Удалить</Button>
        </DialogFooter>
      </template>

      <template v-else-if="dialog === 'delete'">
        <DialogHeader>
          <DialogTitle>Удалить {{ selected.name }}?</DialogTitle>
          <DialogDescription>Релей исчезнет из подписок при следующем обновлении.</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" :disabled="busy" @click="dialog = null">Отмена</Button>
          <Button variant="destructive" :disabled="busy" @click="remove">Удалить релей</Button>
        </DialogFooter>
      </template>
    </DialogContent>
  </Dialog>
</template>
