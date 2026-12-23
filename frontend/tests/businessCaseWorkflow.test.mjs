import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { computed, ref } from 'vue'
import { isPendingBudgetReview } from '../src/utils/budgetReview.js'

test('BPM lists submitted cases awaiting recheck but not drafts or downstream approvals', () => {
  const submitted = { currentRole:'bpm', businessCaseStatus:'submitted', businessCaseSubmittedAt:'2026-12-01', businessCaseBlocked:false }
  const recheck = { ...submitted, businessCaseStatus:'needs_review', businessCaseBlocked:true }
  assert.equal(isPendingBudgetReview(submitted), true)
  assert.equal(isPendingBudgetReview(recheck), true)
  assert.equal(isPendingBudgetReview({ ...recheck, businessCaseSubmittedAt:null }), false)
  assert.equal(isPendingBudgetReview({ ...recheck, businessCaseStatus:'returned' }), false)
  assert.equal(isPendingBudgetReview({ ...recheck, currentRole:'elt' }), false)
})

const source = readFileSync(new URL('../src/composables/useBusinessCase.js', import.meta.url), 'utf8')
  .replace(/^import .*$/gm, '')
  .replaceAll('export ', '')

function workspace(axios) {
  const create = new Function('computed', 'ref', 'axios', `${source}\nreturn useBusinessCase()`)
  return create(computed, ref, axios)
}

test('save and submit send distinct actions with current revision and sources', async () => {
  const calls = []
  const data = {
    projectId: 66, revision: 1, intakeVersion: 'intake', sourceVersion: 'source',
    details: { rationale: 'Draft' }, financialInputs: { oneTimeCost: '0', adjustment: '0' },
  }
  const page = workspace({
    get: async () => ({ data }),
    post: async (_url, payload) => { calls.push(payload); return { data: { ...data, revision: 2 } } },
  })
  await page.load(66)
  await page.save('save')
  await page.save('submit')
  assert.deepEqual(calls.map(call => call.action), ['save', 'submit'])
  assert.equal(calls[0].revision, 1)
  assert.equal(calls[1].revision, 2)
  assert.equal(calls[1].sourceVersion, 'source')
})

test('unlock sends the reason without validating locked financial inputs', async () => {
  let payload
  const data = {
    projectId: 66, revision: 3, intakeVersion: 'intake', sourceVersion: 'source',
    details: {}, financialInputs: { oneTimeCost: 'legacy invalid', adjustment: '0' },
  }
  const page = workspace({
    get: async () => ({ data }),
    post: async (_url, value) => { payload = value; return { data } },
  })
  await page.load(66)
  assert.equal(await page.save('unlock', { reason: 'Correct source' }), true)
  assert.equal(payload.action, 'unlock')
  assert.equal(payload.reason, 'Correct source')
  assert.match(page.success.value, /approval reset/i)
})
