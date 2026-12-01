import { createRouter, createWebHashHistory } from 'vue-router'
import Login from './views/Login.vue'
import Clients from './views/Clients.vue'
import Warp from './views/Warp.vue'
import Relays from './views/Relays.vue'
import Backup from './views/Backup.vue'
import { getToken } from './api'

const routes = [
  { path: '/login', component: Login },
  { path: '/', component: Clients },
  { path: '/warp', component: Warp },
  { path: '/relays', component: Relays },
  { path: '/backup', component: Backup },
]

const router = createRouter({ history: createWebHashHistory(), routes })
router.beforeEach((to) => {
  if (to.path !== '/login' && !getToken()) return '/login'
})
export default router
