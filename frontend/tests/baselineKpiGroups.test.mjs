import assert from 'node:assert/strict'
import test from 'node:test'
import { reactive } from 'vue'
import { canEditGroupCohort, nextGroupName, syncGroupDraft } from '../src/utils/baselineKpiGroups.js'

test('new group names increase from the highest existing group number', () => {
  assert.equal(nextGroupName([]), 'Group1')
  assert.equal(nextGroupName([{ name: 'Group1' }, { name: 'Group2' }]), 'Group3')
  assert.equal(nextGroupName([{ name: 'group4' }, { name: 'Group1' }, { name: 'Custom' }]), 'Group5')
  assert.equal(nextGroupName([{ name: 'Group9007199254740992' }]), 'Group9007199254740993')
})

function fixture() {
  const cohort = (name, country) => ({
    name, countries: [country], startDate: '', kpis: [{
      id: 'kpi-1', process: [], kpi: '', weeklyValues: [null], additionalComments: '',
    }],
  })
  return reactive({
    mode: 'group',
    groups: [{ members: ['A', 'B'] }],
    cohorts: [cohort('A', 'China'), cohort('B', 'Mongolia'), cohort('C', 'Japan')],
  })
}

test('group drafts synchronize in either direction without sharing countries or arrays', () => {
  const record = fixture()
  const [a, b, c] = record.cohorts
  a.kpis[0].kpi = 'New KPI'
  a.kpis[0].process.push('Invoice')
  a.kpis.push({ id: 'kpi-2', process: [], weeklyValues: [null], additionalComments: '' })
  syncGroupDraft(record, a, 'kpis')
  assert.deepEqual(b.kpis, a.kpis)
  assert.equal(c.kpis[0].kpi, '')
  assert.deepEqual(b.countries, ['Mongolia'])
  b.kpis[0].weeklyValues[0] = '80'
  b.kpis[0].additionalComments = 'Shared'
  b.kpis.splice(1, 1)
  syncGroupDraft(record, b, 'kpis')
  assert.deepEqual(a.kpis, b.kpis)
  b.kpis[0].process.push('Unsent')
  assert.deepEqual(a.kpis[0].process, ['Invoice'])

  b.startDate = '2026-12-10'
  syncGroupDraft(record, b, 'startDate')
  assert.equal(a.startDate, '2026-12-10')
  assert.equal(c.startDate, '')
})

test('individual and ungrouped cohorts do not synchronize', () => {
  const record = fixture()
  const [a, b, c] = record.cohorts
  record.mode = 'individual'
  a.kpis[0].kpi = 'Independent'
  syncGroupDraft(record, a, 'kpis')
  assert.equal(b.kpis[0].kpi, '')
  record.mode = 'group'
  c.startDate = '2026-12-10'
  syncGroupDraft(record, c, 'startDate')
  assert.equal(a.startDate, '')
})

test('only the selected source or an ungrouped cohort is editable', () => {
  const record = fixture()
  record.groups[0].source = 'B'
  assert.equal(canEditGroupCohort(record, 'A'), false)
  assert.equal(canEditGroupCohort(record, 'B'), true)
  assert.equal(canEditGroupCohort(record, 'C'), true)
  record.groups[0].source = 'A'
  assert.equal(canEditGroupCohort(record, 'A'), true)
  assert.equal(canEditGroupCohort(record, 'B'), false)
  record.groups[0].source = ''
  assert.equal(canEditGroupCohort(record, 'A'), false)
  assert.equal(canEditGroupCohort(record, 'B'), false)
  record.mode = 'individual'
  assert.equal(canEditGroupCohort(record, 'B'), true)
})
