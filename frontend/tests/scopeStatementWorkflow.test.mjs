import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { computed, ref } from 'vue'

const view = readFileSync(new URL('../src/views/ScopeStatement.vue', import.meta.url), 'utf8')
const script = view.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm, '')

function workspace(initial, axios) {
  let notice
  const create = new Function(
    'computed', 'ref', 'useRoute', 'axios', 'useUnsavedChanges', 'useTopbarNotice', 'watch', 'useArtefactEditSession',
    `${script}
     return { applyResponse, saveData, unlockScope, downloadEvidence, statement, lines, assumptions,
       migratableFte, migratableFteConfirmed, migratableFteTouched, revisionReason, error, statusLabel, loading };`,
  )
  const page = create(computed, ref, () => ({ params: { id: '66' } }), axios, () => {},
    value => { notice = value }, () => {}, () => ({ canEdit: ref(true), write: (method, ...args) => axios[method](...args) }))
  page.applyResponse(initial)
  page.loading.value = false
  return { page, notice }
}

function state(overrides = {}) {
  return {
    revision: 1, saved: true, canEdit: true, canEditMigratableFte: true, pageLocked: false,
    completionStatus: 'in_progress', reviewRequired: false, opportunityAssessmentLocked: false,
    ambitionFte: '6', migratableFte: '6', migratableFteConfirmed: true, assumptions: '',
    lines: ['JL1', 'JL2', 'JL3', 'JL4'].map((jobLevel, index) => ({
      jobLevel, agreedFte: index === 0 ? 0 : 2, finalFte: index === 0 ? 0 : 2, lockedAt: null,
    })),
    ...overrides,
  }
}

test('Lock sends current unsaved values and retains missing information in the top bar', async () => {
  const calls = []
  const initial = state()
  const axios = { post: async (url, payload) => {
    calls.push({ url, payload })
    return { data: { ...initial, assumptions: payload.assumptions, pageLocked: true, completionStatus: 'secured' } }
  } }
  const { page, notice } = workspace(initial, axios)
  assert.ok(notice.value.warnings.some(item => item.key === 'oa-unlocked'))
  page.assumptions.value = 'Unsaved current value'
  page.lines.value[0].finalFte = ''
  await page.saveData('lock')
  assert.equal(calls.length, 0)
  assert.ok(notice.value.blockers.some(item => item.message.includes('JL1')))
  page.lines.value[0].finalFte = 0
  await page.saveData('lock')
  assert.equal(calls[0].payload.action, 'lock')
  assert.equal(calls[0].payload.assumptions, 'Unsaved current value')
  assert.equal(calls[0].payload.lines.length, 4)
  assert.equal(page.statusLabel.value, 'Secured')
})

test('Save does not treat an untouched suggested zero as entered', async () => {
  const initial = state({
    migratableFte: null, migratableFteConfirmed: false, completionStatus: 'not_started',
    lines: ['JL1', 'JL2', 'JL3', 'JL4'].map(jobLevel => ({ jobLevel, agreedFte: null, finalFte: null, lockedAt: null })),
  })
  let payload
  const { page } = workspace(initial, { post: async (_url, data) => {
    payload = data
    return { data: initial }
  } })
  await page.saveData('save')
  assert.equal(payload.action, 'save')
  assert.equal('migratableFte' in payload, false)
  page.migratableFteTouched.value = true
  await page.saveData('save')
  assert.equal(payload.migratableFte, '0')
  assert.equal(payload.migratableFteManual, true)
})

test('Unlock requires a reason and download failures remain visible', async () => {
  const initial = state({ pageLocked: true, completionStatus: 'secured' })
  let payload
  const axios = {
    post: async (_url, data) => { payload = data; return { data: { ...initial, pageLocked: false } } },
    get: async () => { throw { response: { status: 404 } } },
  }
  const { page } = workspace(initial, axios)
  await page.unlockScope()
  assert.equal(payload, undefined)
  page.revisionReason.value = ' Update agreement '
  await page.unlockScope()
  assert.equal(payload.action, 'unlock')
  assert.equal(payload.reason, 'Update agreement')
  await page.downloadEvidence({ id: 1 })
  assert.match(page.error.value, /unavailable/)
})
