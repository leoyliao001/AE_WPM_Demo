import assert from 'node:assert/strict'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import axios from 'axios'
import { createRenderer, h, nextTick, reactive, ref, ssrContextKey } from 'vue'
import { matchedRouteKey, routeLocationKey, routerKey } from 'vue-router'
import { createServer } from 'vite'
import vue from '@vitejs/plugin-vue'

test('knowledge transfer requires a session and retains drafts when the session is lost', async () => {
  const server = await createServer({
    root: fileURLToPath(new URL('..', import.meta.url)), configFile: false,
    plugins: [vue()], server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom',
  })
  const original = {
    window: globalThis.window, localStorage: globalThis.localStorage,
    get: axios.get, post: axios.post, put: axios.put,
  }
  const status = locked => ({
    locked, ownerEmail: locked ? 'editor@example.test' : undefined,
    serverTime: new Date().toISOString(), expiresAt: new Date(Date.now() + 600000).toISOString(),
    heartbeatExpiresAt: new Date(Date.now() + 75000).toISOString(),
  })
  let locked = false
  let app
  let payload
  try {
    globalThis.localStorage = { getItem: () => null }
    globalThis.window = {
      setInterval: () => 1, clearInterval: () => {}, setTimeout, clearTimeout,
      addEventListener: () => {}, removeEventListener: () => {}, confirm: () => true,
    }
    axios.get = async url => {
      if (url.includes('/edit-lease/')) return { data: status(locked) }
      if (url.includes('/resources/')) return { data: { projectName: 'Test', migrationRequestId: 'TEST', rows: [], source: { population: 0 } } }
      if (url.includes('/task-scope/')) return { data: { state: {} } }
      if (url.includes('/learning-capability/')) return { data: { saved: true, revision: 0, state: {}, permissions: { edit: true } } }
      throw new Error(`Unexpected request: ${url}`)
    }
    axios.post = async (url, body) => {
      locked = body.action === 'acquire'
      return { data: { ...status(locked), ...(locked ? { token: 'token' } : {}) } }
    }
    axios.put = async (url, body) => {
      payload = body
      locked = false
      throw { response: { data: { code: 'edit_lease_lost', error: 'Session revoked.' } } }
    }
    const component = (await server.ssrLoadModule('/src/views/LearningCapabilityProject.vue')).default
    component.render = () => h('div')
    const renderer = createRenderer({
      createElement: type => ({ type, children: [] }), insert: (node, parent) => parent.children.push(node),
      remove: () => {}, createText: text => ({ text }), createComment: text => ({ text }),
      setText: () => {}, setElementText: () => {}, parentNode: () => null,
      nextSibling: () => null, patchProp: () => {},
    })
    app = renderer.createApp(component)
    app.provide(ssrContextKey, { modules: new Set() })
    app.provide(routeLocationKey, reactive({ params: { id: '123' }, query: {} }))
    app.provide(routerKey, { push: () => {} })
    app.provide(matchedRouteKey, ref({ leaveGuards: new Set(), updateGuards: new Set() }))
    const vm = app.mount({ children: [] }).$.setupState
    await new Promise(resolve => setImmediate(resolve))
    await nextTick()
    assert.equal(vm.canEdit, false)
    await vm.startEditing()
    assert.equal(vm.canEdit, true)
    vm.training.plans = { Wave1: { trainer: 'Draft' } }
    vm.dirty = true
    await vm.saveProject()
    assert.equal(payload.get('editToken'), 'token')
    assert.equal(vm.canEdit, false)
    assert.equal(vm.dirty, true)
    assert.equal(vm.training.plans.Wave1.trainer, 'Draft')
    assert.match(vm.leaseError, /revoked/)
  } finally {
    if (app) app.unmount()
    axios.get = original.get
    axios.post = original.post
    axios.put = original.put
    globalThis.window = original.window
    globalThis.localStorage = original.localStorage
    await server.close()
  }
})
