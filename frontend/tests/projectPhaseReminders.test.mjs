import assert from 'node:assert/strict'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import axios from 'axios'
import { createRenderer, h, nextTick, reactive, ref, ssrContextKey } from 'vue'
import { matchedRouteKey, routeLocationKey, routerKey } from 'vue-router'
import { createServer } from 'vite'
import vue from '@vitejs/plugin-vue'

test('project phase reminders follow page state and clear on navigation', async () => {
  const server = await createServer({
    root: fileURLToPath(new URL('..', import.meta.url)), configFile: false,
    plugins: [vue()], server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom',
  })

  const original = { window: globalThis.window, localStorage: globalThis.localStorage, get: axios.get }
  const renderer = createRenderer({
    createElement: type => ({ type, children: [] }),
    insert: (node, parent) => parent.children.push(node), remove: () => {},
    createText: text => ({ text }), createComment: text => ({ text }),
    setText: () => {}, setElementText: () => {}, parentNode: () => null,
    nextSibling: () => null, patchProp: () => {},
  })
  let app
  try {
    globalThis.localStorage = { getItem: key => key === 'wpm_kt_v2_TEST' ? '{}' : null }
    globalThis.window = {
      setInterval: () => 1, clearInterval: () => {}, setTimeout, clearTimeout,
      addEventListener: () => {}, removeEventListener: () => {},
    }
    axios.get = async url => {
      if (url.includes('/edit-lease/')) return { data: { locked: true, ownerEmail: 'editor@example.test', serverTime: new Date().toISOString() } }
      if (url.includes('/baseline-kpis/')) return { data: {
        projectName: 'Test', migrationRequestId: 'TEST', mode: 'individual', groups: [], cohorts: [],
        processOptions: [], permissions: { setup: true, weekly: false, unlock: false, extend: false, people: {} },
      } }
      if (url.includes('/lessons-learnt/')) return { data: { lessons: [] } }
      if (url.includes('/bau-controls/')) return { data: { project: { projectName: 'Test', products: [] }, agreement: null } }
      if (url.includes('/resources/')) return { data: { projectName: 'Test', migrationRequestId: 'TEST', rows: [], source: { population: 0 } } }
      if (url.includes('/task-scope/')) return { data: { state: {} } }
      if (url.includes('/learning-capability/')) return { data: { saved: false, state: {}, permissions: { edit: false } } }
      throw new Error(`Unexpected request: ${url}`)
    }
    const { topbarNotice } = await server.ssrLoadModule('/src/composables/useTopbarNotice.js')
    async function mount(path) {
      const component = (await server.ssrLoadModule(path)).default
      component.render = () => h('div')
      app = renderer.createApp(component)
      app.provide(ssrContextKey, { modules: new Set() })
      app.provide(routeLocationKey, reactive({ params: { id: '123' }, query: { from: 'toll-gates', project: '123' } }))
      app.provide(routerKey, { push: () => {} })
      app.provide(matchedRouteKey, ref({ leaveGuards: new Set(), updateGuards: new Set() }))
      const instance = app.mount({ children: [] })
      await new Promise(resolve => setImmediate(resolve))
      await nextTick()
      return instance.$.setupState
    }
    function unmount() {
      app.unmount()
      app = null
      assert.equal(topbarNotice.value, null)
    }

    let vm = await mount('/src/views/LearningCapabilityProject.vue')
    assert.deepEqual(topbarNotice.value.warnings.map(item => item.key), ['permission', 'legacy-draft'])
    vm.ignoreLegacyDraft()
    await nextTick()
    assert.deepEqual(topbarNotice.value.warnings.map(item => item.key), ['permission'])
    vm.learningAccess.edit = true
    await nextTick()
    assert.equal(topbarNotice.value, null)
    unmount()

    vm = await mount('/src/views/BaselineKpis.vue')
    assert.deepEqual(topbarNotice.value.warnings.map(item => item.key), ['cohorts', 'locked'])
    assert.match(topbarNotice.value.warnings[0].to, /\/123\/resources/)
    vm.leaseStatus.locked = false
    vm.record.cohorts.push({ name: 'A', countries: [], kpis: [] })
    await nextTick()
    assert.deepEqual(topbarNotice.value.warnings.map(item => item.key), ['processes'])
    vm.record.processOptions.push('Process')
    await nextTick()
    assert.equal(topbarNotice.value, null)
    unmount()

    vm = await mount('/src/views/LessonsLearnt.vue')
    assert.deepEqual(topbarNotice.value.blockers.map(item => item.key), ['happened', 'learned', 'next-time'])
    Object.assign(vm.form, { happened: 'Context', learned: 'Insight', nextTime: 'Action' })
    await nextTick()
    assert.equal(topbarNotice.value, null)
    vm.savedLesson = { happened: 'Context' }
    await nextTick()
    assert.equal(topbarNotice.value.warnings[0].key, 'submitted')
    unmount()

    vm = await mount('/src/views/BAUControls.vue')
    assert.equal(topbarNotice.value.blockers.length, 3)
    for (const field of ['areaOwner', 'gscOwner', 'scopeCovered', 'kpiReference', 'reportingSource', 'performanceOwner', 'bauForumChannel', 'areaOperationalContact', 'gscOperationalContact', 'normalIssueRoute', 'leadershipRoute', 'areaNameRole', 'gscNameRole']) vm.form[field] = 'Value'
    Object.assign(vm.form, { migrationName: 'M', product: 'P', area: 'A', effectiveFrom: '2027-01-01', areaAcceptanceDate: '2027-01-01', gscAcceptanceDate: '2027-01-01', areaAccepted: true })
    await nextTick()
    assert.deepEqual(topbarNotice.value.blockers.map(item => item.message), ['GSC must accept the agreement.'])
    vm.form.gscAccepted = true
    await nextTick()
    assert.equal(topbarNotice.value, null)
    vm.form.gscAccepted = false
    vm.agreementStatus = 'confirmed'
    await nextTick()
    assert.equal(topbarNotice.value, null)
    unmount()
  } finally {
    if (app) app.unmount()
    axios.get = original.get
    globalThis.window = original.window
    globalThis.localStorage = original.localStorage
    await server.close()
  }
})
