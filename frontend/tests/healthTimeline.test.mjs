import assert from 'node:assert/strict'
import test from 'node:test'
import { buildHealthTimeline, projectTimelineRange } from '../src/utils/healthTimeline.js'

const stage = (id, plannedStart, plannedEnd) => ({ id, plannedStart, plannedEnd })
const percent = value => Number(value.toFixed(6))

test('uses one continuous project span even when stages overlap or have gaps', () => {
  const range = projectTimelineRange([
    stage('plan', '2027-02-01', '2027-04-30'),
    stage('initiate', '2027-02-01', '2027-02-28'),
    stage('execute', '2027-06-01', '2027-06-30'),
    stage('close_realize_value', null, null),
  ])
  const band = buildHealthTimeline(range, 2027)
  assert.equal(percent(band.left), percent(100 / 12))
  assert.equal(percent(band.width), percent(5 * 100 / 12))
})

test('clips one project band at year boundaries without inventing unplanned dates', () => {
  const range = projectTimelineRange([stage('plan', '2026-12-01', '2027-01-31')])
  const january = buildHealthTimeline(range, 2027)
  const december = buildHealthTimeline(range, 2026)
  assert.equal(january.left, 0)
  assert.equal(percent(january.width), percent(100 / 12))
  assert.equal(percent(december.left + december.width), 100)
  assert.equal(buildHealthTimeline(range, 2028), null)
  assert.equal(buildHealthTimeline(projectTimelineRange([stage('plan', null, null)]), 2027), null)
})

test('includes the full final day of a one-day plan on leap day', () => {
  const leapDay = buildHealthTimeline(projectTimelineRange([stage('plan', '2028-02-29', '2028-02-29')]), 2028)
  assert.equal(percent(leapDay.width), percent(100 / 12 / 29))
  assert.equal(percent(leapDay.left + leapDay.width), percent(2 * 100 / 12))
})
