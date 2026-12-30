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
     return { applyResponse, saveData, unlockScope, downloadEvidence, refreshLineTotals, statement, lines, assumptions,
       migratableFte, migratableFteConfirmed, migratableFteTouched, migratableHeaderHint, finalHeaderHint,
       migratableHeaderError, finalHeaderError,
       revisionReason, error, statusLabel, loading };`,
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
    gscOptions: ['GSC Singapore'], countryOptions: ['Singapore'],
    ambitionFte: '6', migratableFte: '6', migratableFteConfirmed: true, assumptions: '',
    lines: ['JL1', 'JL2', 'JL3', 'JL4'].map((jobLevel, index) => ({
      jobLevel, agreedFte: index === 0 ? 0 : 2, finalFte: index === 0 ? 0 : 2, lockedAt: null,
      allocations: index === 0 ? [] : [{
        gsc: 'GSC Singapore', country: 'Singapore', migratableFte: 2, finalFte: 2,
      }],
    })),
    ...overrides,
  }
}

test('Lock sends current detail values and calculated JL totals', async () => {
  const calls = []
  const initial = state()
  const axios = { post: async (url, payload) => {
    calls.push({ url, payload })
    return { data: { ...initial, assumptions: payload.assumptions, pageLocked: true, completionStatus: 'secured' } }
  } }
  const { page, notice } = workspace(initial, axios)
  assert.ok(notice.value.warnings.some(item => item.key === 'oa-unlocked'))
  page.assumptions.value = 'Unsaved current value'
  page.lines.value[1].allocations[0].finalFte = '3'
  await page.saveData('lock')
  assert.equal(calls[0].payload.action, 'lock')
  assert.equal(calls[0].payload.assumptions, 'Unsaved current value')
  assert.equal(calls[0].payload.lines.length, 4)
  assert.equal(calls[0].payload.lines[1].allocations[0].finalFte, '3')
  assert.equal('agreedFte' in calls[0].payload.lines[1], false)
  assert.equal('finalFte' in calls[0].payload.lines[1], false)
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

test('Save validates and sends the per-country FTE allocations', async () => {
  const initial = state()
  const calls = []
  const { page } = workspace(initial, { post: async (_url, payload) => {
    calls.push(payload)
    return { data: initial }
  } })
  page.lines.value[1].allocations[0].migratableFte = '1'
  page.refreshLineTotals(page.lines.value[1])
  assert.equal(page.lines.value[1].agreedFte, 1)
  await page.saveData('save')
  assert.equal(calls.length, 1)
  assert.deepEqual(calls[0].lines[1].allocations, [{
    gsc: 'GSC Singapore', country: 'Singapore', migratableFte: '1', finalFte: '2',
  }])
  assert.equal('agreedFte' in calls[0].lines[1], false)
  assert.equal('finalFte' in calls[0].lines[1], false)
})

test('A JL without GSC/Country rows totals zero, ignoring legacy manual totals', () => {
  const initial = state({
    lines: ['JL1', 'JL2', 'JL3', 'JL4'].map(jobLevel => ({
      jobLevel, agreedFte: 8, finalFte: 9, lockedAt: null, allocations: [],
    })),
  })
  const { page } = workspace(initial, { post: async () => ({ data: initial }) })
  assert.ok(page.lines.value.every(line => line.agreedFte === 0 && line.finalFte === 0))
})

test('Intake ambition does not constrain Migratable FTE while allocation errors remain visible', async () => {
  const initial = state()
  const calls = []
  const { page } = workspace(initial, { post: async (_url, payload) => {
    calls.push(payload)
    return { data: initial }
  } })
  let allocation = page.lines.value[1].allocations[0]

  allocation.migratableFte = '3'
  page.refreshLineTotals(page.lines.value[1])
  assert.match(page.migratableHeaderHint.value, /Calculated from GSC\/Country rows/)
  assert.equal(page.migratableHeaderError.value, false)
  await page.saveData('save')
  assert.equal(calls.length, 1)

  allocation = page.lines.value[1].allocations[0]
  allocation.migratableFte = '0.5'
  page.refreshLineTotals(page.lines.value[1])
  assert.match(page.migratableHeaderHint.value, /non-negative whole numbers/)

  allocation.finalFte = '-1'
  assert.match(page.finalHeaderHint.value, /non-negative whole numbers/)
  assert.equal(page.finalHeaderError.value, true)

  allocation.migratableFte = '0'
  allocation.finalFte = '0'
  page.refreshLineTotals(page.lines.value[1])
  assert.match(page.migratableHeaderHint.value, /detail pair needs at least 1 FTE/)
  assert.match(page.finalHeaderHint.value, /detail pair needs at least 1 FTE/)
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
