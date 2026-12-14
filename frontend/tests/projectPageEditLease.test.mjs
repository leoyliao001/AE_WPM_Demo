import assert from 'node:assert/strict'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import axios from 'axios'
import { createRenderer, h, nextTick, ref } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { createServer } from 'vite'

test('phase edit session reloads before enabling fields, sends the token, and keeps drafts after lease loss', async () => {
  const server = await createServer({
    root: fileURLToPath(new URL('..', import.meta.url)), configFile: false,
    server: { middlewareMode: true, hmr: false, ws: false, watch: null }, appType: 'custom',
  })
  const original = { window: globalThis.window, get: axios.get, post: axios.post }
  const now = Date.now()
  const calls = []
  let releaseReload
  let invalid = false
  let app
  let session
  const dirty = ref(false)
  let discard = false
  try {
    globalThis.window = {
      setInterval: () => 1, clearInterval() {},
      addEventListener() {}, removeEventListener() {},
      confirm: () => discard,
    }
    axios.get = async () => ({ data: { locked: false, canEdit: true, serverTime: new Date(now).toISOString() } })
    axios.post = async (url, body, config) => {
      calls.push({ url, body, config })
      if (body.action === 'acquire') return { data: {
        locked: true, token: 'phase-token', ownerEmail: 'owner@example.test',
        serverTime: new Date(now).toISOString(), expiresAt: new Date(now + 600000).toISOString(),
        heartbeatExpiresAt: new Date(now + 75000).toISOString(),
      } }
      if (invalid) throw Object.assign(new Error('Lost'), { response: { status: 409, data: { code: 'edit_lease_lost', error: 'Session revoked.' } } })
      return { data: { saved: true } }
    }
    const { useArtefactEditSession } = await server.ssrLoadModule('/src/composables/useArtefactEditSession.js')
    const view = { setup() {
      session = useArtefactEditSession('scope-statement', {
        dirty, pending: ref(false), reload: () => new Promise(resolve => { releaseReload = resolve }),
      })
      return () => h('div')
    } }
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/projects/:id', component: view }] })
    const renderer = createRenderer({
      createElement: type => ({ type, children: [] }), insert: (node, parent) => parent.children.push(node),
      remove: () => {}, createText: text => ({ text }), createComment: text => ({ text }),
      setText: () => {}, setElementText: () => {}, parentNode: () => null,
      nextSibling: () => null, patchProp: () => {},
    })
    await router.push('/projects/66')
    app = renderer.createApp({ render: () => h(RouterView) }).use(router)
    app.mount({ children: [] })
    await new Promise(resolve => setImmediate(resolve))
    await assert.rejects(() => session.write('post', '/save', {}), /Start an edit session/)
    const starting = session.start()
    await new Promise(resolve => setImmediate(resolve))
    assert.equal(session.canEdit.value, false)
    releaseReload(true)
    await starting
    assert.equal(session.canEdit.value, true)
    assert.deepEqual((await session.write('post', '/save', { assumptions: 'Draft' })).data, { saved: true })
    assert.equal(calls.at(-1).config.headers['X-Project-Edit-Token'], 'phase-token')
    dirty.value = true
    invalid = true
    await assert.rejects(() => session.write('post', '/save', {}), /Lost/)
    assert.equal(session.canEdit.value, false)
    assert.equal(session.error.value, 'Session revoked.')
    assert.equal(dirty.value, true)
    const before = calls.length
    await session.start()
    assert.equal(calls.length, before, 'reacquisition must not discard the retained draft without confirmation')
  } finally {
    app?.unmount()
    globalThis.window = original.window
    axios.get = original.get
    axios.post = original.post
    await server.close()
  }
})

test('viewer refresh defaults to 45 seconds, supports manual reset and 10-second mode', async () => {
  const server = await createServer({
    root: fileURLToPath(new URL('..', import.meta.url)), configFile: false,
    server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom',
    appType: 'custom',
  })
  const original = {
    window: globalThis.window, localStorage: globalThis.localStorage,
    get: axios.get, now: Date.now,
  }
  let time = Date.parse('2026-01-01T00:00:00Z')
  let timer
  let calls = 0
  let locked = true
  let fail = false
  try {
    Date.now = () => time
    globalThis.localStorage = { getItem: () => null }
    globalThis.window = {
      setInterval: fn => { timer = fn; return 1 }, clearInterval: () => {},
      addEventListener: () => {}, removeEventListener: () => {},
    }
    axios.get = async () => {
      calls += 1
      if (fail) throw new Error('offline')
      return { data: { locked, serverTime: new Date(time).toISOString() } }
    }
    const { useProjectPageEditLease } = await server.ssrLoadModule('/src/composables/useProjectPageEditLease.js')
    const renderer = createRenderer({
      createElement: type => ({ type, children: [] }),
      insert: (node, parent) => parent.children.push(node),
      remove: () => {}, createText: text => ({ text }), createComment: text => ({ text }),
      setText: () => {}, setElementText: () => {}, parentNode: () => null,
      nextSibling: () => null, patchProp: () => {},
    })
    let lease
    const app = renderer.createApp({
      setup() {
        lease = useProjectPageEditLease(ref('1'), 'baseline-kpis')
        return () => h('div')
      },
    })
    app.mount({ children: [] })
    await nextTick()
    await new Promise(resolve => setImmediate(resolve))
    const advance = async seconds => {
      for (let i = 0; i < seconds; i++) { time += 1000; timer() }
      await new Promise(resolve => setImmediate(resolve))
    }
    assert.equal(lease.autoRefresh.value, false)
    assert.equal(calls, 1)
    await advance(44)
    assert.equal(calls, 1)
    locked = false
    await advance(1)
    assert.equal(calls, 2)
    assert.equal(lease.status.value.locked, false)
    await advance(20)
    locked = true
    await lease.refresh()
    assert.equal(calls, 3)
    assert.equal(lease.status.value.locked, true)
    await advance(44)
    assert.equal(calls, 3)
    await advance(1)
    assert.equal(calls, 4)

    lease.autoRefresh.value = true
    await advance(9)
    assert.equal(calls, 4)
    await advance(1)
    assert.equal(calls, 5)
    await advance(10)
    assert.equal(calls, 6)
    lease.autoRefresh.value = false
    fail = true
    await advance(45)
    assert.equal(calls, 7)
    assert.match(lease.error.value, /Unable to check/)
    fail = false
    await advance(44)
    assert.equal(calls, 7)
    await advance(1)
    assert.equal(calls, 8)
    assert.equal(lease.error.value, '')
    app.unmount()
  } finally {
    axios.get = original.get
    Date.now = original.now
    globalThis.window = original.window
    globalThis.localStorage = original.localStorage
    await server.close()
  }
})

test('edit session pauses on connection loss, resumes, expires and releases on exit', async () => {
  const server = await createServer({
    root: fileURLToPath(new URL('..', import.meta.url)),
    configFile: false,
    server: { middlewareMode: true, hmr: false, ws: false },
    appType: 'custom',
  })
  const original = {
    window: globalThis.window, localStorage: globalThis.localStorage, fetch: globalThis.fetch,
    get: axios.get, post: axios.post, now: Date.now,
  }
  let time = Date.parse('2026-01-01T00:00:00Z')
  let timer
  let exit
  let sent
  let failHeartbeat = false
  let active = false
  let expiresAt
  let heartbeatExpiresAt
  const state = () => active && time < expiresAt && time < heartbeatExpiresAt
    ? { locked: true, ownerEmail: 'editor@example.com', expiresAt: new Date(expiresAt).toISOString(),
        heartbeatExpiresAt: new Date(heartbeatExpiresAt).toISOString(), serverTime: new Date(time).toISOString() }
    : { locked: false, serverTime: new Date(time).toISOString() }
  try {
    Date.now = () => time
    globalThis.localStorage = { getItem: () => null }
    globalThis.window = {
      setInterval: fn => { timer = fn; return 1 },
      clearInterval: () => {},
      addEventListener: (name, fn) => { if (name === 'pagehide') exit = fn },
      removeEventListener: () => {},
    }
    globalThis.fetch = async (url, options) => { sent = { url, options }; return { ok: true } }
    axios.get = async () => ({ data: state() })
    axios.post = async (url, data) => {
      if (data.action === 'acquire') {
        active = true
        expiresAt = time + 600000
        heartbeatExpiresAt = time + 75000
        return { data: { ...state(), token: 'test-token' } }
      }
      if (data.action === 'heartbeat') {
        if (failHeartbeat) throw new Error('offline')
        heartbeatExpiresAt = Math.min(time + 75000, expiresAt)
        return { data: state() }
      }
      active = false
      return { data: state() }
    }
    const { useProjectPageEditLease } = await server.ssrLoadModule('/src/composables/useProjectPageEditLease.js')
    const renderer = createRenderer({
      createElement: type => ({ type, children: [] }),
      insert: (node, parent) => parent.children.push(node),
      remove: () => {},
      createText: text => ({ text }),
      createComment: text => ({ text }),
      setText: () => {},
      setElementText: () => {},
      parentNode: () => null,
      nextSibling: () => null,
      patchProp: () => {},
    })
    let lease
    const app = renderer.createApp({
      setup() {
        lease = useProjectPageEditLease(ref('1'), 'baseline-kpis')
        return () => h('div')
      },
    })
    app.mount({ children: [] })
    await nextTick()
    assert.equal(await lease.acquire(), true)
    assert.equal(lease.canEdit.value, true)
    assert.equal(lease.remaining.value, 600)

    failHeartbeat = true
    for (let i = 0; i < 20; i++) { time += 1000; timer() }
    await new Promise(resolve => setImmediate(resolve))
    assert.equal(lease.canEdit.value, false)
    assert.match(lease.error.value, /Connection lost/)
    failHeartbeat = false
    for (let i = 0; i < 20; i++) { time += 1000; timer() }
    await new Promise(resolve => setImmediate(resolve))
    assert.equal(lease.canEdit.value, true)
    assert.equal(lease.remaining.value, 560)

    time = expiresAt
    timer()
    await new Promise(resolve => setImmediate(resolve))
    assert.equal(lease.canEdit.value, false)
    assert.match(lease.error.value, /expired/)
    assert.equal(await lease.acquire(), true)
    exit()
    assert.equal(lease.canEdit.value, false)
    assert.equal(JSON.parse(sent.options.body).action, 'release')
    assert.equal(sent.options.keepalive, true)
    app.unmount()
    assert.equal(await lease.acquire(), false)
  } finally {
    axios.get = original.get
    axios.post = original.post
    Date.now = original.now
    globalThis.window = original.window
    globalThis.localStorage = original.localStorage
    globalThis.fetch = original.fetch
    await server.close()
  }
})
