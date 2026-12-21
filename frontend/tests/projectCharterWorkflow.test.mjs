import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { computed, ref } from 'vue'

const view = readFileSync(new URL('../src/views/ProjectCharter.vue', import.meta.url), 'utf8')
const script = view.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm, '')

function workspace(initial, confirm = () => true) {
  const calls = []
  let reloads = 0
  let notice
  const axios = {
    get: async () => {
      reloads += 1
      return { data: initial }
    },
    post: async (_url, payload) => {
      calls.push(payload)
      return { data: { ...initial, saved: true, revision: initial.revision + 1, locked: payload.action === 'submit', canEdit: payload.action !== 'submit' } }
    },
  }
  const create = new Function(
    'computed', 'ref', 'useRoute', 'axios', 'useTopbarNotice', 'onBeforeRouteLeave',
    'onBeforeRouteUpdate', 'watch', 'onMounted', 'onBeforeUnmount', 'window', 'useArtefactEditSession',
    `${script}\nreturn { applyData, save, submit, regenerate, reload, vision, notes, criteria, error, success, charter, loading };`,
  )
  const page = create(computed, ref, () => ({ params: { id: '66' }, query: {} }), axios,
    value => { notice = value }, () => {}, () => {}, () => {}, () => {}, () => {},
    { confirm }, () => ({ canEdit: ref(true), write: (method, ...args) => axios[method](...args) }))
  page.applyData(initial)
  page.loading.value = false
  return { page, calls, notice, reloads: () => reloads }
}

function record() {
  return {
    saved: true, locked: false, canEdit: true, canSubmit: true, revision: 1,
    sourceVersion: 'source', sourceUpdated: false, vision: 'Vision',
    deliverableNotes: { initiating: 'Note' }, extraSuccessCriteria: ['Criterion'],
    sources: {
      draftVision: 'Generated vision',
      deliverables: [{ id: 'initiating', phase: 'Initiate' }, { id: 'planning', phase: 'Plan' }],
      completeness: [{ label: 'Business Case approved', complete: false }],
    },
  }
}

test('submit reports missing conditions and does not lock or send a request', async () => {
  const { page, calls, notice } = workspace(record())
  await page.submit()
  assert.equal(calls.length, 0)
  assert.match(page.error.value, /Business Case approved/)
  assert.match(page.error.value, /Plan note/)
  assert.ok(notice.value.blockers.some(item => item.message === 'Plan note'))
})

test('reload asks before discarding changes and loads current sources on confirmation', async () => {
  let approved = false
  const { page, reloads } = workspace(record(), () => approved)
  page.vision.value = 'Unsaved change'
  await page.reload()
  assert.equal(reloads(), 0)
  assert.equal(page.vision.value, 'Unsaved change')
  approved = true
  await page.reload()
  assert.equal(reloads(), 1)
  assert.equal(page.vision.value, 'Vision')
})

test('regenerate stays local and submit requires a saved and current draft', async () => {
  const initial = record()
  initial.sources.completeness[0].complete = true
  initial.deliverableNotes.planning = 'Plan note'
  const { page, calls } = workspace(initial)
  page.regenerate()
  assert.equal(page.vision.value, 'Generated vision')
  assert.equal(calls.length, 0)
  await page.submit()
  assert.match(page.error.value, /Save your changes/)
  await page.save('save')
  assert.equal(calls[0].action, 'save')
  assert.equal(calls[0].sourceVersion, 'source')
})
