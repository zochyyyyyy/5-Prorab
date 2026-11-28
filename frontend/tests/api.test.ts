import test from 'node:test'
import assert from 'node:assert/strict'
import { connectApi, createLiveApi, RadarError } from '../src/radar/api.ts'
import { createFixtures } from '../src/radar/fixtures.ts'

const fixture = createFixtures(new Date('2026-11-28T14:00:00Z'))
const json = (value: unknown, status = 200) =>
  new Response(JSON.stringify(value), { status, headers: { 'Content-Type': 'application/json' } })

test('only the compatible health contract enables live mode', async () => {
  const old = await connectApi({ fetcher: async () => json({ status: 'ok', model: 'old' }) })
  assert.equal(old.mode, 'demo')
  const live = await connectApi({
    fetcher: async () => json({ status: 'ok', version: '0.2.0', model: 'test', simulator: 'ok' }),
  })
  assert.equal(live.mode, 'live')
  const newer = await connectApi({ fetcher: async () => json({ status: 'ok', version: '0.10.0' }) })
  assert.equal(newer.mode, 'live')
})

test('live failed writes remain failed and never switch to a demo workspace or retry automatically', async () => {
  let calls = 0
  const api = createLiveApi('/api', async () => {
    calls++
    throw new TypeError('offline')
  })
  await assert.rejects(
    api.patchTask('demo_rest', { status: 'confirmed' }),
    (error) => error instanceof RadarError && error.code === 'network_error',
  )
  assert.equal(api.mode, 'live')
  assert.equal(calls, 1)
})

test('task changes and conflict decisions use the exact v2 methods and payloads', async () => {
  const calls: { url: string; method?: string; body?: string | null }[] = []
  const api = createLiveApi('/api/', async (url, options) => {
    calls.push({ url: String(url), method: options?.method, body: options?.body as string })
    return json(fixture.tasks[0])
  })
  await api.patchTask('id/with space', { status: 'confirmed' })
  await api.resolveConflict('demo_rest', 'src_mail')
  assert.equal(calls[0].url, '/api/tasks/id%2Fwith%20space')
  assert.equal(calls[0].method, 'PATCH')
  assert.deepEqual(JSON.parse(calls[0].body!), { status: 'confirmed' })
  assert.equal(calls[1].url, '/api/tasks/demo_rest/resolve-conflict')
  assert.deepEqual(JSON.parse(calls[1].body!), { source_id: 'src_mail' })
})

test('contract errors are shown and incomplete task data is rejected instead of becoming a success', async () => {
  const failed = createLiveApi('/api', async () =>
    json({ error: 'Source denied', code: 'source_denied' }, 403),
  )
  await assert.rejects(
    failed.sources(),
    (error) =>
      error instanceof RadarError && error.status === 403 && error.message === 'Source denied',
  )
  const wrong = createLiveApi('/api', async () => json({ tasks: [{ id: 'partial' }] }))
  await assert.rejects(
    wrong.tasks(),
    (error) => error instanceof RadarError && error.code === 'invalid_response',
  )
  const empty = createLiveApi('/api', async () => json({ wrong: [] }))
  await assert.rejects(
    empty.tasks(),
    (error) => error instanceof RadarError && error.code === 'invalid_response',
  )
})

test('204 operations work and calendar rejects HTML fallback pages', async () => {
  const api = createLiveApi('/api', async () => new Response(null, { status: 204 }))
  assert.equal(await api.deleteSource('source'), undefined)
  assert.equal(await api.markSeen(['change']), undefined)
  const html = createLiveApi(
    '/api',
    async () =>
      new Response('<html>not a calendar</html>', { headers: { 'Content-Type': 'text/html' } }),
  )
  await assert.rejects(html.calendar(), /could not be exported/)
})
