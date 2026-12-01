import { describe, it, expect, vi, beforeEach } from 'vitest'
import { api, setToken } from './api'

beforeEach(() => {
  const store = {}
  global.localStorage = {
    getItem: (k) => store[k] || null,
    setItem: (k, v) => { store[k] = v },
    removeItem: (k) => { delete store[k] },
  }
  setToken('T')
  global.fetch = vi.fn()
})

function jsonRes(body) {
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) })
}

describe('api', () => {
  it('createClient posts payload with auth', async () => {
    fetch.mockReturnValue(jsonRes({ id: 1 }))
    await api.createClient({ label: 'a', traffic_limit_bytes: 1000, period_days: 30, auto_renew: true })
    const [url, opts] = fetch.mock.calls[0]
    expect(url).toBe('api/clients')
    expect(opts.method).toBe('POST')
    expect(JSON.parse(opts.body)).toEqual({ label: 'a', traffic_limit_bytes: 1000, period_days: 30, auto_renew: true })
    expect(opts.headers.Authorization).toBe('Bearer T')
  })

  it('putWarpDomains sends suffixes', async () => {
    fetch.mockReturnValue(jsonRes({ suffixes: ['a.com'] }))
    await api.putWarpDomains(['a.com'])
    const [url, opts] = fetch.mock.calls[0]
    expect(url).toBe('api/warp/domains')
    expect(opts.method).toBe('PUT')
    expect(JSON.parse(opts.body)).toEqual({ suffixes: ['a.com'] })
  })

  it('getWarpStatus GETs status', async () => {
    fetch.mockReturnValue(jsonRes({ healthy: true }))
    const r = await api.getWarpStatus()
    expect(fetch.mock.calls[0][0]).toBe('api/warp/status')
    expect(r).toEqual({ healthy: true })
  })

  it('importBackup posts multipart with confirm', async () => {
    fetch.mockReturnValue(jsonRes({ status: 'restored' }))
    const file = new File(['x'], 'b.dump')
    await api.importBackup(file)
    const [url, opts] = fetch.mock.calls[0]
    expect(url).toBe('api/backup/import')
    expect(opts.method).toBe('POST')
    expect(opts.body).toBeInstanceOf(FormData)
    expect(opts.body.get('confirm')).toBe('true')
    expect(opts.body.get('dump')).toBe(file)
  })
})


it('lists clients relative to the panel prefix', async () => {
  fetch.mockReturnValue(jsonRes([]))
  await api.clients()
  expect(fetch.mock.calls[0][0]).toBe('api/clients')
})

it.each([
  ['relays', [], 'GET', 'api/relays'],
  ['createRelay', [{ name: 'Relay', domain: 'relay.example.net' }], 'POST', 'api/relays'],
  ['updateRelay', [3, { enabled: false }], 'PATCH', 'api/relays/3'],
  ['deleteRelay', [3], 'DELETE', 'api/relays/3'],
  ['newInstallToken', [3], 'POST', 'api/relays/3/install-token'],
  ['relayCaa', [], 'GET', 'api/relays/caa'],
  ['panelMeta', [], 'GET', 'api/panel/meta'],
])('%s uses the panel API prefix', async (method, args, verb, url) => {
  fetch.mockReturnValue(jsonRes({}))
  await api[method](...args)
  expect(fetch).toHaveBeenCalledWith(url, expect.objectContaining({ method: verb }))
})
