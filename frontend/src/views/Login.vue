<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { api, setToken } from '../api'
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import Logo from '@/components/Logo.vue'

const username = ref(''), password = ref(''), error = ref('')
const router = useRouter()
async function submit() {
  try {
    const { access_token } = await api.login(username.value, password.value)
    setToken(access_token); router.push('/')
  } catch { error.value = 'Неверный логин или пароль' }
}
</script>

<template>
  <div class="flex min-h-screen items-center justify-center px-4">
    <Card class="w-full max-w-sm">
      <CardHeader class="items-center text-center">
        <Logo :size="40" />
        <div class="mt-2 text-sm font-semibold tracking-tight">Verge&nbsp;Panel</div>
        <CardTitle class="mt-1">Вход</CardTitle>
      </CardHeader>
      <CardContent>
        <form @submit.prevent="submit" class="space-y-4">
          <div class="space-y-1.5"><Label for="u">Логин</Label><Input id="u" v-model="username" /></div>
          <div class="space-y-1.5"><Label for="p">Пароль</Label><Input id="p" type="password" v-model="password" /></div>
          <Button type="submit" class="w-full">Войти</Button>
          <p v-if="error" class="text-sm text-destructive">{{ error }}</p>
        </form>
      </CardContent>
    </Card>
  </div>
</template>
