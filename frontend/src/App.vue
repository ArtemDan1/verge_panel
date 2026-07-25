<template>
  <div class="min-h-screen bg-background text-foreground">
    <nav v-if="$route.path !== '/login'" class="border-b">
      <div class="mx-auto flex max-w-5xl items-center gap-1 px-4 py-3">
        <span class="mr-3 flex items-center gap-2 font-semibold tracking-tight">
          <Logo :size="24" />Verge&nbsp;Panel
        </span>
        <Button as-child variant="ghost" size="sm"><router-link to="/">Клиенты</router-link></Button>
        <Button as-child variant="ghost" size="sm"><router-link to="/warp">WARP</router-link></Button>
        <Button as-child variant="ghost" size="sm"><router-link to="/backup">Бэкап</router-link></Button>
        <Button variant="ghost" size="sm" class="ml-auto" @click="doLogout">Выйти</Button>
      </div>
    </nav>
    <main class="mx-auto max-w-5xl px-4 py-8"><router-view /></main>
    <Toaster />
  </div>
</template>

<script setup>
import { useRouter } from 'vue-router'
import { logout } from './api'
import { Button } from '@/components/ui/button'
import { Toaster } from '@/components/ui/sonner'
import Logo from '@/components/Logo.vue'

const router = useRouter()
function doLogout() { logout(); router.push('/login') }
</script>
