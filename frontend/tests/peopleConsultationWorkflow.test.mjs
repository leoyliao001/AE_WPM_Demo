import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { computed, ref } from 'vue'

const view = readFileSync(new URL('../src/views/PeopleConsultationCompliance.vue', import.meta.url), 'utf8')
const script = view.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm, '')

function workspace(confirm) {
  const calls = []
  const item = {
    id: 'hr', label: 'HR', applicable: true, status: 'not_started',
    statusDate: '', evidenceFileName: '', evidenceUrl: '', outcomeNote: '', confirmedAt: '',
  }
  const data = { projectName: 'Test', revision: 1, locked: false, started: true, items: [item] }
  const axios = { post: async (_url, payload) => {
    calls.push(payload)
    return { data: { ...data, locked: true, revision: 2 } }
  } }
  const create = new Function(
    'computed', 'ref', 'useRoute', 'axios', 'useTopbarNotice', 'onBeforeRouteLeave',
    'onBeforeRouteUpdate', 'watch', 'onBeforeUnmount', 'window', 'useArtefactEditSession',
    `${script}\nreturn { record, baseline, content, save, reopen, addConsideration, newLabel, error, isFrozen };`,
  )
  const page = create(computed, ref, () => ({ params: { id: '1' } }), axios,
    () => {}, () => {}, () => {}, () => {}, () => {},
    { confirm, prompt: () => { throw new Error('Should not prompt while dirty') }, addEventListener: () => {} },
    () => ({ canEdit: ref(true), write: (method, ...args) => axios[method](...args) }))
  page.record.value = data
  page.baseline.value = page.content(data)
  return { page, calls }
}

test('open items require confirmation before submitting and locked items are frozen', async () => {
  let accept = false
  const { page, calls } = workspace(() => accept)
  await page.save('confirm')
  assert.equal(calls.length, 0)
  accept = true
  await page.save('confirm')
  assert.equal(calls.length, 1)
  assert.equal(calls[0].openItemsAcknowledged, true)
  assert.equal(page.isFrozen(page.record.value.items[0]), true)
  await page.save('confirm')
  assert.equal(calls.length, 1)
})

test('adding or reopening does not discard unsaved changes', async () => {
  const { page, calls } = workspace(() => true)
  page.record.value.items[0].outcomeNote = 'Unsaved'
  page.newLabel.value = 'New consideration'
  await page.addConsideration()
  assert.match(page.error.value, /Save your changes/)
  await page.reopen(page.record.value.items[0])
  assert.match(page.error.value, /Save your changes/)
  assert.equal(page.record.value.items[0].outcomeNote, 'Unsaved')
  assert.equal(calls.length, 0)
})

test('a pending consideration cannot be lost when confirming', async () => {
  const { page, calls } = workspace(() => true)
  page.newLabel.value = 'Pending consideration'
  await page.save('confirm')
  assert.match(page.error.value, /Add or cancel/)
  assert.equal(page.newLabel.value, 'Pending consideration')
  assert.equal(calls.length, 0)
})
