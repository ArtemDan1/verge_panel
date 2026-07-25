const GB = 1024 ** 3

export function bytesToGb(bytes) {
  return Math.round((bytes / GB) * 100) / 100
}

export function gbToBytes(gb) {
  return Math.round(gb * GB)
}

export function formatBytes(bytes) {
  if (!bytes || bytes <= 0) return '0 Б'
  const units = ['Б', 'КБ', 'МБ', 'ГБ', 'ТБ']
  let i = 0
  let v = bytes
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++ }
  const rounded = Math.round(v * 100) / 100
  return `${rounded} ${units[i]}`
}

export function formatDate(iso) {
  const d = new Date(iso)
  const p = (n) => String(n).padStart(2, '0')
  return `${p(d.getUTCDate())}.${p(d.getUTCMonth() + 1)}.${d.getUTCFullYear()}`
}

export function relativeTime(iso, now = new Date()) {
  if (!iso) return '—'
  const diff = now.getTime() - new Date(iso).getTime()
  if (diff < 0) return 'только что'
  const min = Math.floor(diff / 60000)
  if (min < 1) return 'только что'
  if (min < 60) return `${min} мин назад`
  const hours = Math.floor(min / 60)
  if (hours < 24) return `${hours} ч назад`
  if (hours < 48) return 'вчера'
  return formatDate(iso)
}

export function remainingLabel(client) {
  if (client.traffic_limit_bytes == null) return 'безлимит'
  return `осталось ${bytesToGb(client.remaining_bytes)} ГБ`
}
