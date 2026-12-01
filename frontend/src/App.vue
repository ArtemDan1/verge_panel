<template>
  <div class="min-h-screen bg-background text-foreground">
    <nav v-if="$route.path !== '/login'" class="border-b">
      <div class="mx-auto flex max-w-5xl items-center gap-1 px-4 py-3">
        <span class="mr-3 flex items-center gap-2 font-semibold tracking-tight">
          <Logo :size="24" />Verge&nbsp;Panel
        </span>
        <Button as-child variant="ghost" size="sm"><router-link to="/">Клиенты</router-link></Button>
        <Button as-child variant="ghost" size="sm"><router-link to="/warp">WARP</router-link></Button>
        <Button as-child variant="ghost" size="sm"><router-link to="/relays">Релеи</router-link></Button>
        <Button as-child variant="ghost" size="sm"><router-link to="/backup">Бэкап</router-link></Button>
        <Button variant="ghost" size="sm" class="ml-auto" @click="doLogout">Выйти</Button>
      </div>
    </nav>
    <main class="mx-auto max-w-5xl px-4 py-8">
      <p v-if="showPathBanner" role="status" class="mb-6 rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm">
        Панель доступна по /admin/ и видна при зондировании. Задайте PANEL_PATH в .env.
      </p>
      <router-view />
    </main>
    <Toaster />
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, logout } from './api'
import { Button } from '@/components/ui/button'
import { Toaster } from '@/components/ui/sonner'
import Logo from '@/components/Logo.vue'

const router = useRouter()
const route = useRoute()
const showPathBanner = ref(false)

watch(() => route.matched.length > 0 && route.path !== '/login', async (authenticatedView, _, onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  showPathBanner.value = false
  if (!authenticatedView) return
  try {
    const meta = await api.panelMeta()
    if (active) showPathBanner.value = meta.panel_path_set === false
  } catch {
    // The rest of the panel remains usable if metadata is temporarily unavailable.
  }
}, { immediate: true })
function doLogout() { logout(); router.push('/login') }
</script>
