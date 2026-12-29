import assert from 'node:assert/strict'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import axios from 'axios'
import { createRenderer, h, nextTick, reactive, ref, ssrContextKey } from 'vue'
import { matchedRouteKey, routeLocationKey, routerKey } from 'vue-router'
import { createServer } from 'vite'
import vue from '@vitejs/plugin-vue'

test('Baseline edit session gates source and countries and retains drafts after revocation', async () => {
  const server = await createServer({
    root: fileURLToPath(new URL('..', import.meta.url)), configFile: false,
    plugins: [vue()], server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom',
  })
  const original = {
    window: globalThis.window, localStorage: globalThis.localStorage,
    get: axios.get, post: axios.post, put: axios.put,
  }
  const kpi = () => ({
    id: 'kpi-1', process: [], dimension: '', kpi: '', definition: '', frequency: 'Weekly',
    globalTarget: '', areaBaseline: '', measure: '>=', targetBaseline: 'Area',
    weeklyValues: [null, null, null, null], additionalComments: '',
  })
  const cohort = (name, countries) => ({
    name, countries, startDate: '', weeks: 4, setupSubmitted: false, setupLocked: false,
    kpis: [kpi()], extensionReasons: [], setupUnlockHistory: [],
  })
  const data = {
    revision: 0, projectName: 'Test', migrationRequestId: 'TEST', mode: 'group',
    groups: [{ id: '1', name: 'Group', members: ['A', 'B'], source: 'A' }],
    countries: ['China', 'Mongolia'], processOptions: [],
    permissions: { setup: true, weekly: true, unlock: true, extend: true, complete: true, people: {} },
    cohorts: [cohort('A', ['China']), cohort('B', ['Mongolia'])],
  }
  let locked = false
  let confirm = false
  let posted
  let revoke = false
  const status = () => ({
    locked, canEdit: true, ownerEmail: locked ? 'editor@example.com' : undefined,
    serverTime: new Date().toISOString(),
    expiresAt: new Date(Date.now() + 600000).toISOString(),
    heartbeatExpiresAt: new Date(Date.now() + 75000).toISOString(),
  })
  try {
    globalThis.localStorage = { getItem: () => null }
    globalThis.window = {
      setInterval: () => 1, clearInterval: () => {}, addEventListener: () => {},
      removeEventListener: () => {}, confirm: () => confirm,
    }
    axios.get = async url => ({ data: url.includes('/edit-lease/') ? status() : structuredClone(data) })
    axios.post = async (url, body) => {
      locked = body.action === 'acquire'
      return { data: { ...status(), ...(locked ? { token: 'token' } : {}) } }
    }
    axios.put = async (url, body) => {
      posted = body
      if (!revoke) {
        data.revision += 1
        if (body.action === 'draft') {
          data.cohorts = data.cohorts.map((item, index) => ({
            ...item, countries: [...body.cohorts[index].countries], kpis: structuredClone(body.cohorts[index].kpis),
          }))
        }
        if (body.action === 'complete_artefact') data.artefactCompletion = { at: new Date().toISOString(), by: 'editor@example.com' }
        return { data: structuredClone(data) }
      }
      locked = false
      throw { response: { data: { code: 'edit_lease_lost', error: 'Session revoked.' } } }
    }
    const component = (await server.ssrLoadModule('/src/views/BaselineKpis.vue')).default
    component.render = () => h('div')
    const renderer = createRenderer({
      createElement: type => ({ type, children: [] }),
      insert: (node, parent) => parent.children.push(node),
      remove: () => {}, createText: text => ({ text }), createComment: text => ({ text }),
      setText: () => {}, setElementText: () => {}, parentNode: () => null,
      nextSibling: () => null, patchProp: () => {},
    })
    const app = renderer.createApp(component)
    app.provide(ssrContextKey, { modules: new Set() })
    app.provide(routeLocationKey, reactive({ params: { id: '1' }, query: {} }))
    app.provide(routerKey, { push: () => {} })
    app.provide(matchedRouteKey, ref({ leaveGuards: new Set(), updateGuards: new Set() }))
    const instance = app.mount({ children: [] })
    await new Promise(resolve => setImmediate(resolve))
    await nextTick()
    const vm = instance.$.setupState
    assert.equal(vm.canEditCountry(), false)
    assert.equal(vm.canEditDefinitions(vm.record.cohorts[0]), false)
    await vm.session.start()
    assert.equal(vm.dirty, false)
    assert.equal(vm.canEditCountry(), true)
    assert.equal(vm.canEditDefinitions(vm.record.cohorts[0]), true)
    assert.equal(vm.canEditDefinitions(vm.record.cohorts[1]), false)
    vm.openGroup()
    assert.equal(vm.groupDraft.name, 'Group1')
    assert.equal(vm.dirty, false)
    vm.openGroup(vm.record.groups[0])
    assert.equal(vm.groupDraft.name, 'Group')
    vm.groupDialogOpen = false

    vm.record.cohorts[0].kpis[0].kpi = 'Unsaved'
    vm.syncGroupDraft(vm.record, vm.record.cohorts[0], 'kpis')
    assert.equal(vm.dirty, true)
    await vm.saveDraft()
    assert.equal(posted.action, 'draft')
    assert.equal(posted.cohorts[1].kpis[0].kpi, 'Unsaved')
    assert.equal(vm.record.cohorts[1].kpis[0].kpi, 'Unsaved')
    assert.equal(vm.dirty, false)
    vm.record.cohorts[0].kpis[0].kpi = 'Unsaved again'
    assert.equal(vm.dirty, true)
    await vm.session.finish()
    assert.equal(locked, true)
    confirm = true
    revoke = true
    await vm.saveSetup(vm.record.cohorts[0])
    assert.equal(posted.editToken, 'token')
    assert.equal(vm.canEditCountry(), false)
    assert.equal(vm.record.cohorts[0].kpis[0].kpi, 'Unsaved again')
    assert.match(vm.session.error.value, /revoked/)
    await vm.session.start()
    assert.equal(vm.canEditCountry(), true)
    assert.equal(vm.record.cohorts[0].kpis[0].kpi, 'Unsaved')
    vm.record.cohorts[0].kpis[0].kpi = 'Discard on finish'
    await vm.session.finish()
    assert.equal(locked, false)
    assert.equal(vm.dirty, false)
    assert.equal(vm.canEditCountry(), false)
    revoke = false
    await vm.session.start()
    await vm.updateArtefactCompletion('complete_artefact')
    assert.equal(posted.action, 'complete_artefact')
    assert.ok(vm.artefactCompletion)
    assert.equal(vm.canEditCountry(), false)
    assert.equal(vm.canEditDefinitions(vm.record.cohorts[0]), false)
    await vm.session.finish()
    app.unmount()
  } finally {
    axios.get = original.get
    axios.post = original.post
    axios.put = original.put
    globalThis.window = original.window
    globalThis.localStorage = original.localStorage
    await server.close()
  }
})
