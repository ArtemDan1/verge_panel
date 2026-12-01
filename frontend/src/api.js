const tokenKey = 'token'
export function setToken(t) { localStorage.setItem(tokenKey, t) }
export function getToken() { return localStorage.getItem(tokenKey) }
export function logout() { localStorage.removeItem(tokenKey) }

async function req(method, url, body) {
  const headers = { 'Content-Type': 'application/json' }
  const t = getToken()
  if (t) headers['Authorization'] = `Bearer ${t}`
  const res = await fetch(url, { method, headers, body: body ? JSON.stringify(body) : undefined })
  if (res.status === 401) { logout(); location.hash = '#/login' }
  if (!res.ok && res.status !== 204) throw new Error(`HTTP ${res.status}`)
  return res.status === 204 ? null : res.json()
}

export const api = {
  login: (u, p) => req('POST', 'api/auth/login', { username: u, password: p }),
  clients: () => req('GET', 'api/clients'),
  createClient: (payload) => req('POST', 'api/clients', payload),
  updateClient: (id, patch) => req('PATCH', `api/clients/${id}`, patch),
  deleteClient: (id) => req('DELETE', `api/clients/${id}`),
  bulkCreateClients: (labels) => req('POST', 'api/clients/bulk', { labels }),
  bulkUpdateClients: (payload) => req('PATCH', 'api/clients/bulk', payload),
  bulkDeleteClients: (ids) => req('POST', 'api/clients/bulk-delete', { ids }),
  getWarpDomains: () => req('GET', 'api/warp/domains'),
  putWarpDomains: (suffixes) => req('PUT', 'api/warp/domains', { suffixes }),
  getWarpStatus: () => req('GET', 'api/warp/status'),
  relays: () => req('GET', 'api/relays'),
  createRelay: (payload) => req('POST', 'api/relays', payload),
  updateRelay: (id, patch) => req('PATCH', `api/relays/${id}`, patch),
  deleteRelay: (id) => req('DELETE', `api/relays/${id}`),
  newInstallToken: (id) => req('POST', `api/relays/${id}/install-token`),
  relayCaa: () => req('GET', 'api/relays/caa'),
  panelMeta: () => req('GET', 'api/panel/meta'),
  exportBackup: () => downloadBlob('api/backup/export'),
  importBackup: (file) => uploadDump('api/backup/import', file),
}

async function downloadBlob(url) {
  const t = getToken()
  const res = await fetch(url, { headers: t ? { Authorization: `Bearer ${t}` } : {} })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  const cd = res.headers.get('content-disposition') || ''
  const m = cd.match(/filename="([^"]+)"/)
  const name = m ? m[1] : 'backup.dump'
  const blob = await res.blob()
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = name
  a.click()
  URL.revokeObjectURL(a.href)
}

async function uploadDump(url, file) {
  const t = getToken()
  const fd = new FormData()
  fd.append('dump', file)
  fd.append('confirm', 'true')
  const res = await fetch(url, {
    method: 'POST',
    headers: t ? { Authorization: `Bearer ${t}` } : {},
    body: fd,
  })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return res.json()
}
