import { describe, it, expect } from 'vitest'
import { bytesToGb, gbToBytes, formatBytes, formatDate, relativeTime, remainingLabel } from './format'

const GB = 1024 ** 3
describe('format', () => {
  it('bytesToGb', () => { expect(bytesToGb(GB * 1.5)).toBe(1.5) })
  it('gbToBytes', () => { expect(gbToBytes(2)).toBe(2 * GB) })
  it('formatBytes', () => {
    expect(formatBytes(0)).toBe('0 Б')
    expect(formatBytes(800 * 1024)).toBe('800 КБ')
    expect(formatBytes(GB * 1.5)).toBe('1.5 ГБ')
  })
  it('formatDate', () => { expect(formatDate('2026-02-01T00:00:00+00:00')).toBe('01.02.2026') })
  it('remainingLabel unlimited', () => {
    expect(remainingLabel({ traffic_limit_bytes: null, remaining_bytes: null })).toBe('безлимит')
  })
  it('relativeTime null', () => {
    expect(relativeTime(null)).toBe('—')
    expect(relativeTime(undefined)).toBe('—')
  })
  it('relativeTime buckets', () => {
    const now = new Date('2026-07-25T12:00:00Z')
    const ago = (ms) => new Date(now.getTime() - ms).toISOString()
    expect(relativeTime(ago(10 * 1000), now)).toBe('только что')
    expect(relativeTime(ago(5 * 60 * 1000), now)).toBe('5 мин назад')
    expect(relativeTime(ago(3 * 3600 * 1000), now)).toBe('3 ч назад')
    expect(relativeTime(ago(30 * 3600 * 1000), now)).toBe('вчера')
    expect(relativeTime(ago(5 * 24 * 3600 * 1000), now)).toBe('20.07.2026')
  })
  it('remainingLabel limited', () => {
    expect(remainingLabel({ traffic_limit_bytes: GB, remaining_bytes: GB / 2 })).toBe('осталось 0.5 ГБ')
  })
})
