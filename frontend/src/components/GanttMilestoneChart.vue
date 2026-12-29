<template>
  <div class="mgantt" role="region" aria-label="Project milestone Gantt">
    <section class="mgantt-overview">
    <slot name="header" />
    <div class="mgantt-stats" aria-live="polite">
      <div class="mgantt-stat">
        <span>Total Milestones</span>
        <strong>{{ stats.total }}</strong>
      </div>
      <div class="mgantt-stat mgantt-stat--planned">
        <span>Planned Milestones</span>
        <strong>{{ stats.planned }}</strong>
      </div>
      <div class="mgantt-stat mgantt-stat--completed">
        <span>Completed Milestones</span>
        <strong>{{ stats.completed }}</strong>
      </div>
    </div>

    <slot name="filters" />

    <div class="mgantt-nav" role="group" aria-label="Stage quick navigation">
      <button
        type="button"
        class="mgantt-nav__card"
        :class="{ 'mgantt-nav__card--active': !activeStage }"
        :style="{ '--stage-color': '#0b1f33', '--stage-tint': '#f1f5f9' }"
        :aria-pressed="!activeStage"
        @click="selectStage('')"
      >
        <span class="mgantt-nav__eyebrow">ALL</span>
        <span class="mgantt-nav__name">All stages</span>
        <span class="mgantt-nav__counts">
          <span>{{ allStats.completed }} / {{ allStats.total }} completed</span>
          <span>{{ allStats.planned }} / {{ allStats.total }} planned</span>
        </span>
      </button>
      <button
        v-for="stage in stageCards"
        :key="stage.id"
        type="button"
        class="mgantt-nav__card"
        :class="{ 'mgantt-nav__card--active': activeStage === stage.id }"
        :style="{ '--stage-color': stage.color, '--stage-tint': stage.tint }"
        :aria-pressed="activeStage === stage.id"
        @click="selectStage(stage.id)"
      >
        <span class="mgantt-nav__eyebrow">{{ stage.description }}</span>
        <span class="mgantt-nav__name">{{ stage.name }}</span>
        <span class="mgantt-nav__counts">
          <span>{{ stage.completed }} / {{ stage.total }} completed</span>
          <span>{{ stage.planned }} / {{ stage.total }} planned</span>
        </span>
      </button>
    </div>
    </section>

    <div class="mgantt-toolbar">
      <div class="mgantt-legend">
        <span><i class="mgantt-swatch mgantt-swatch--plan" /> Plan</span>
        <span><i class="mgantt-swatch mgantt-swatch--summary" /> Collapsed summary</span>
        <span><i class="mgantt-swatch mgantt-swatch--actual" /> Actual (on time)</span>
        <span><i class="mgantt-swatch mgantt-swatch--late" /> Actual (after Plan end)</span>
        <span><i class="mgantt-today-swatch" /> Today</span>
      </div>
      <div class="mgantt-toolbar__actions">
        <button type="button" class="mgantt-link" @click="expandAll">Expand all</button>
        <button type="button" class="mgantt-link" @click="collapseAll">Collapse all</button>
      </div>
    </div>

    <div ref="chartScroll" class="mgantt-scroll" role="region" aria-label="Milestone timeline" tabindex="0">
      <table class="mgantt-table" :style="{ '--week-share': weekPosition(1), '--timeline-min-width': `${weeks.length * MIN_WEEK_WIDTH}px` }">
        <thead>
          <tr>
            <th class="mgantt-col-name mgantt-sticky">Stage / Artefact / Milestone / Cohort</th>
            <th class="mgantt-col-owner">Responsible Owner</th>
            <th class="mgantt-col-status">Status</th>
            <th class="mgantt-col-axis mgantt-axis__labels">
              <span>{{ projectGanttFieldLabels.calendarWeeks }}</span>
              <span>{{ projectGanttFieldLabels.timelineWeeks }}</span>
            </th>
            <th class="mgantt-col-timeline">
              <div class="mgantt-weeks">
                <span
                  v-for="(week, i) in weeks"
                  :key="week.index"
                  class="mgantt-week"
                  :class="{ 'mgantt-week--today': week.index === todayWeekIndex }"
                  :title="`${week.timelineWeek} · ${week.calendarWeek} ${week.calendarYear || ''}`"
                >
                  <span :class="{ 'mgantt-week--merged': weeks[i + 1]?.calendarWeek === week.calendarWeek }">
                    {{ weeks[i - 1]?.calendarWeek === week.calendarWeek ? '' : week.calendarWeek }}
                  </span>
                  <span>{{ week.timelineWeek }}</span>
                </span>
              </div>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in rows"
            :id="row.level === 0 ? `mgantt-stage-${row.id}` : undefined"
            :key="row.key"
            class="mgantt-row"
            :class="[
              `mgantt-row--level-${row.level}`,
              { 'mgantt-row--selected': row.itemId && row.itemId === selectedItemId }
            ]"
            :style="row.level === 0 ? { '--stage-color': row.color, '--stage-tint': row.tint } : null"
          >
            <td class="mgantt-col-name mgantt-sticky">
              <div class="mgantt-name" :style="{ paddingLeft: `${row.level * 18}px` }">
                <button
                  v-if="row.toggle"
                  type="button"
                  class="mgantt-toggle"
                  :aria-expanded="row.expanded"
                  :aria-label="`${row.expanded ? 'Collapse' : 'Expand'} ${row.name}`"
                  @click="toggle(row.toggle)"
                >{{ row.expanded ? '▾' : '▸' }}</button>
                <span v-else class="mgantt-toggle mgantt-toggle--spacer" />
                <button
                  v-if="row.itemId"
                  type="button"
                  class="mgantt-name__label mgantt-name__label--link"
                  :title="`${row.name} — open details`"
                  @click="$emit('open-item', row.itemId)"
                >{{ row.name }}</button>
                <span v-else class="mgantt-name__label" :title="row.name">{{ row.name }}</span>
                <span v-if="row.tag" class="mgantt-tag">{{ row.tag }}</span>
                <button
                  v-if="row.itemId && row.comments"
                  type="button"
                  class="mgantt-comments"
                  :title="`${row.comments} Plan change comment(s)`"
                  @click="$emit('view-comments', row.itemId)"
                >💬 {{ row.comments }}</button>
              </div>
            </td>
            <td class="mgantt-col-owner">
              <span v-if="row.owner" :title="row.owner.email">{{ row.owner.name || row.owner.email }}</span>
              <span v-else-if="row.itemId" class="mgantt-muted">—</span>
            </td>
            <td class="mgantt-col-status">
              <span class="mgantt-status" :class="`mgantt-status--${row.status}`">{{ STATUS_LABELS[row.status] }}</span>
              <span v-if="row.overdue" class="mgantt-flag" title="Plan end passed without completion">Overdue</span>
            </td>
            <td class="mgantt-col-axis mgantt-col-lanes">
              <div class="mgantt-lane-label">Planned</div>
              <div class="mgantt-lane-label mgantt-lane-label--actual">Actual</div>
            </td>
            <td class="mgantt-col-timeline">
              <div class="mgantt-lanes">
                <span
                  v-if="todayOffset !== null"
                  class="mgantt-today"
                  :style="{ left: todayOffset }"
                />
                <div class="mgantt-lane mgantt-lane--planned">
                  <button
                    v-if="row.plan && barStyle(row.plan)"
                    type="button"
                    class="mgantt-bar"
                    :class="{
                      'mgantt-bar--summary': !row.itemId,
                      'mgantt-bar--interactive': row.itemId,
                      'mgantt-bar--draggable': row.itemId && editable,
                      'mgantt-bar--dragging': dragPreview && dragPreview.itemId === row.itemId
                    }"
                    :style="barStyle(displayPlan(row))"
                    :title="`Planned ${formatWeekRange(displayPlan(row))} · ${formatRange(displayPlan(row))}${row.itemId && editable ? ' · Drag to move by week' : ''}`"
                    :aria-label="`Planned ${formatWeekRange(row.plan)} for ${row.name}`"
                    :disabled="!row.itemId"
                    @pointerdown="startPlanDrag($event, row, 'move')"
                    @dragstart.prevent
                    @click="onPlanClick($event, row.itemId)"
                  >
                    <template v-if="row.itemId && editable">
                      <span
                        class="mgantt-bar__handle mgantt-bar__handle--start"
                        title="Drag to change Planned Start week"
                        @pointerdown.stop="startPlanDrag($event, row, 'start')"
                      />
                      <span
                        class="mgantt-bar__handle mgantt-bar__handle--end"
                        title="Drag to change Planned End week"
                        @pointerdown.stop="startPlanDrag($event, row, 'end')"
                      />
                    </template>
                  </button>
                  <button
                    v-else-if="row.itemId && editable"
                    type="button"
                    class="mgantt-empty"
                    title="Set Plan dates"
                    @click="$emit('open-item', row.itemId)"
                  >+ Plan</button>
                </div>
                <div class="mgantt-lane mgantt-lane--actual">
                  <i
                    v-for="(point, index) in row.points"
                    :key="index"
                    class="mgantt-actual-bar"
                    :class="{ 'mgantt-actual-bar--late': point.late }"
                    :style="{ left: point.left, width: point.width }"
                    :title="`Actual ${point.week} · ${formatDate(point.date)}${point.completedBy ? ` · Completed by ${point.completedBy}` : ''}`"
                  />
                </div>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { projectGanttFieldLabels, projectGanttLifecycleStages } from '../data/projectGanttFixture.js'
import { DAY_MS, ganttWeekOf, isoWeekMonday, parseIso } from '../utils/ganttWeeks.js'

const props = defineProps({
  stages: { type: Array, default: () => [] },
  weeks: { type: Array, default: () => [] },
  selectedCohorts: { type: Array, default: null },
  selectedItemId: { type: String, default: '' },
  editable: { type: Boolean, default: false }
})
const emit = defineEmits(['open-item', 'view-comments', 'move-plan'])

const MIN_WEEK_WIDTH = 36
const STATUS_LABELS = {
  not_started: 'Not Started',
  in_progress: 'In Progress',
  completed: 'Completed'
}

const activeStage = ref('')
const chartScroll = ref(null)
const expanded = reactive({})
const isExpanded = (key, fallback) => (key in expanded ? expanded[key] : fallback)
const toggle = (target) => {
  expanded[target.key] = !isExpanded(target.key, target.fallback)
}

const timelineStart = computed(() => {
  const first = props.weeks[0]
  if (!first?.calendarYear || !first?.calendarWeekNumber) return null
  return isoWeekMonday(first.calendarYear, first.calendarWeekNumber)
})
const weekPosition = (weeks) => `${props.weeks.length ? (weeks / props.weeks.length) * 100 : 0}%`
const dayOffset = (value) => {
  const date = parseIso(value)
  if (!date || !timelineStart.value) return null
  return (date.getTime() - timelineStart.value.getTime()) / DAY_MS
}
const weekOffset = (value) => {
  const days = dayOffset(value)
  return days === null ? null : Math.floor(days / 7)
}
const barStyle = (plan) => {
  const start = weekOffset(plan.start)
  const end = weekOffset(plan.end)
  if (start === null || end === null) return null
  const left = Math.max(0, start)
  const right = Math.min(props.weeks.length, end + 1)
  if (right <= left) return null
  return { left: weekPosition(left), width: weekPosition(right - left) }
}

const dragPreview = ref(null)
let planDrag = null
let suppressPlanClick = false
const displayPlan = (row) => {
  const preview = dragPreview.value
  return preview && preview.itemId === row.itemId ? preview.plan : row.plan
}
const startPlanDrag = (event, row, mode = 'move') => {
  if (!event.isPrimary || event.button !== 0) return
  suppressPlanClick = false
  if (!props.editable || !row.itemId) return
  const lane = event.currentTarget.closest('.mgantt-lane')
  const { left, width } = lane.getBoundingClientRect()
  const first = weekOffset(row.plan.start)
  const last = weekOffset(row.plan.end)
  if (!width || first === null || last === null) return
  const lastWeek = props.weeks.length - 1
  // Allowed week shift: move keeps both ends on the timeline; resizing keeps start <= end.
  const limits = {
    move: [Math.min(0, -first), Math.max(0, lastWeek - last)],
    start: [Math.min(0, -first), Math.max(0, last - first)],
    end: [Math.min(0, first - last), Math.max(0, lastWeek - last)]
  }[mode]
  planDrag = {
    itemId: row.itemId, plan: row.plan, lane, pointerId: event.pointerId, mode,
    clientX: event.clientX, anchor: (event.clientX - left) / width,
    min: limits[0], max: limits[1],
    moved: false
  }
}
const movePlanDrag = (event) => {
  const drag = planDrag
  if (!drag || drag.pointerId !== event.pointerId || !props.editable) return
  if (!drag.moved && Math.abs(event.clientX - drag.clientX) < 4) return
  drag.moved = true
  const { left, width } = drag.lane.getBoundingClientRect()
  if (!width) return
  const delta = Math.round(((event.clientX - left) / width - drag.anchor) * props.weeks.length)
  const weeks = Math.max(drag.min, Math.min(drag.max, delta))
  const shift = (date) => new Date(parseIso(date).getTime() + weeks * 7 * DAY_MS).toISOString().slice(0, 10)
  const plan = {
    start: drag.mode === 'end' ? drag.plan.start : shift(drag.plan.start),
    end: drag.mode === 'start' ? drag.plan.end : shift(drag.plan.end)
  }
  if (plan.end < plan.start) {
    if (drag.mode === 'start') plan.start = plan.end
    else plan.end = plan.start
  }
  dragPreview.value = weeks ? { itemId: drag.itemId, plan } : null
}
const resetPlanDrag = () => {
  planDrag = null
  dragPreview.value = null
}
const cancelPlanDrag = (event) => {
  if (planDrag?.pointerId === event.pointerId) resetPlanDrag()
}
const finishPlanDrag = (event) => {
  if (planDrag?.pointerId !== event.pointerId) return
  movePlanDrag(event)
  suppressPlanClick = planDrag.moved
  const moved = dragPreview.value
  resetPlanDrag()
  if (props.editable && moved) emit('move-plan', moved)
}
const onPlanClick = (event, itemId) => {
  if (itemId && (!suppressPlanClick || event.detail === 0)) emit('open-item', itemId)
  suppressPlanClick = false
}
onMounted(() => {
  window.addEventListener('pointermove', movePlanDrag)
  window.addEventListener('pointerup', finishPlanDrag)
  window.addEventListener('pointercancel', cancelPlanDrag)
  window.addEventListener('blur', resetPlanDrag)
})
onBeforeUnmount(() => {
  window.removeEventListener('pointermove', movePlanDrag)
  window.removeEventListener('pointerup', finishPlanDrag)
  window.removeEventListener('pointercancel', cancelPlanDrag)
  window.removeEventListener('blur', resetPlanDrag)
})
const todayIso = new Date().toISOString().slice(0, 10)
const todayOffset = computed(() => {
  const days = dayOffset(todayIso)
  return days === null || days < 0 || days >= props.weeks.length * 7 ? null : weekPosition(days / 7)
})
const todayWeekIndex = computed(() => {
  const days = dayOffset(todayIso)
  return days === null ? null : Math.floor(days / 7) + 1
})

const formatDate = (value) => {
  const date = parseIso(value)
  return date
    ? date.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC' })
    : '—'
}
const formatRange = (range) =>
  range?.start ? `${formatDate(range.start)} – ${formatDate(range.end)}` : '—'
const formatWeekLabel = (value) => {
  const index = weekOffset(value)
  if (index === null || index < 0) return ganttWeekOf(value) || '—'
  return props.weeks[index]?.timelineWeek || `wk${String(index + 1).padStart(2, '0')}`
}
const formatWeekRange = (range) => {
  if (!range?.start) return '—'
  const start = formatWeekLabel(range.start)
  const end = formatWeekLabel(range.end || range.start)
  return start === end ? start : `${start}–${end}`
}

const cohortVisible = (cohort) => !props.selectedCohorts || props.selectedCohorts.includes(cohort)

const leafRows = (milestone) =>
  milestone.cohortTracked ? milestone.cohorts.filter((row) => cohortVisible(row.cohort)) : [milestone]

const span = (leaves) => {
  const plans = leaves.map((row) => row.plan).filter((plan) => plan?.start)
  return plans.length
    ? {
        start: plans.reduce((min, plan) => (plan.start < min ? plan.start : min), plans[0].start),
        end: plans.reduce((max, plan) => (plan.end > max ? plan.end : max), plans[0].end)
      }
    : null
}
const rollup = (leaves) => {
  if (leaves.length && leaves.every((row) => row.status === 'completed')) return 'completed'
  if (leaves.some((row) => row.status !== 'not_started')) return 'in_progress'
  return 'not_started'
}
const points = (leaves) =>
  leaves.flatMap((row) => {
    const index = weekOffset(row.completedAt)
    if (index === null || index < 0 || index >= props.weeks.length) return []
    return [{
      date: row.completedAt,
      completedBy: row.completedBy,
      late: row.late,
      week: formatWeekLabel(row.completedAt),
      left: weekPosition(index),
      width: weekPosition(1)
    }]
  })

const stageMeta = (id) => projectGanttLifecycleStages.find((stage) => stage.id === id) || {}

const stageLeaves = (stage) =>
  stage.artefacts.flatMap((artefact) => artefact.milestones.flatMap(leafRows))

const stageCards = computed(() =>
  props.stages.map((stage) => {
    const leaves = stageLeaves(stage)
    return {
      ...stageMeta(stage.id),
      id: stage.id,
      name: stage.name,
      total: leaves.length,
      planned: leaves.filter((row) => row.plan?.start).length,
      completed: leaves.filter((row) => row.status === 'completed').length
    }
  })
)

const allStats = computed(() =>
  stageCards.value.reduce((totals, stage) => ({
    total: totals.total + stage.total,
    planned: totals.planned + stage.planned,
    completed: totals.completed + stage.completed
  }), { total: 0, planned: 0, completed: 0 })
)

const stats = computed(() =>
  stageCards.value.find((stage) => stage.id === activeStage.value) ?? allStats.value
)

const summaryRow = (base, leaves, toggleKey, fallback) => {
  const open = isExpanded(toggleKey, fallback)
  return {
    ...base,
    toggle: { key: toggleKey, fallback },
    expanded: open,
    plan: span(leaves),
    status: rollup(leaves),
    points: open ? [] : points(leaves)
  }
}

const leafRow = (row, level, name, key, tag = '') => ({
  key,
  level,
  name,
  tag,
  itemId: row.id,
  owner: row.owner,
  status: row.status,
  plan: row.plan,
  overdue: row.overdue,
  comments: row.comments?.length || 0,
  points: points([row])
})

const rows = computed(() => {
  const out = []
  for (const stage of props.stages) {
    if (activeStage.value && stage.id !== activeStage.value) continue
    const meta = stageMeta(stage.id)
    const stageKey = `stage:${stage.id}`
    const stageRow = summaryRow(
      { key: stageKey, id: stage.id, level: 0, name: stage.name, color: meta.color, tint: meta.tint },
      stageLeaves(stage),
      stageKey,
      true
    )
    out.push(stageRow)
    if (!stageRow.expanded) continue
    for (const artefact of stage.artefacts) {
      const artefactKey = `artefact:${artefact.key}`
      const artefactLeaves = artefact.milestones.flatMap(leafRows)
      const artefactRow = summaryRow(
        { key: artefactKey, level: 1, name: artefact.name, tag: `${artefact.milestones.length} milestone${artefact.milestones.length === 1 ? '' : 's'}` },
        artefactLeaves,
        artefactKey,
        true
      )
      out.push(artefactRow)
      if (!artefactRow.expanded) continue
      for (const milestone of artefact.milestones) {
        if (!milestone.cohortTracked) {
          out.push(leafRow(milestone, 2, milestone.name, `ms:${milestone.id}`, 'Project level'))
          continue
        }
        const milestoneKey = `ms:${stage.id}:${milestone.id}`
        const cohorts = leafRows(milestone)
        const milestoneRow = summaryRow(
          { key: milestoneKey, level: 2, name: milestone.name, tag: `${cohorts.length} cohort${cohorts.length === 1 ? '' : 's'}` },
          cohorts,
          milestoneKey,
          false
        )
        out.push(milestoneRow)
        if (!milestoneRow.expanded) continue
        for (const cohort of cohorts) {
          out.push(leafRow(cohort, 3, cohort.cohort, `cohort:${cohort.id}`))
        }
      }
    }
  }
  return out
})

const allToggleKeys = () =>
  props.stages.flatMap((stage) => [
    `stage:${stage.id}`,
    ...stage.artefacts.flatMap((artefact) => [
      `artefact:${artefact.key}`,
      ...artefact.milestones.filter((m) => m.cohortTracked).map((m) => `ms:${stage.id}:${m.id}`)
    ])
  ])
const expandAll = () => allToggleKeys().forEach((key) => { expanded[key] = true })
const collapseAll = () => allToggleKeys().forEach((key) => { expanded[key] = key.startsWith('stage:') })

const selectStage = async (stageId) => {
  activeStage.value = stageId
  if (stageId) expanded[`stage:${stageId}`] = true
  await nextTick()
  if (chartScroll.value) chartScroll.value.scrollTop = 0
  if (stageId) document.getElementById(`mgantt-stage-${stageId}`)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
}
</script>

<style scoped>
.mgantt {
  --ink: #0f172a;
  --muted: #64748b;
  --line: #e2e8f0;
  --plan: #1e8bb5;
  --on-time: #2f9e55;
  --late: #e0457b;
  display: flex;
  flex-direction: column;
  gap: 14px;
  color: var(--ink);
  font-family: 'Maersk Text', 'Segoe UI', sans-serif;
}

.mgantt-overview {
  display: flex;
  flex-direction: column;
  gap: 18px;
  margin-bottom: 8px;
  padding: 18px 14px 18px;
  border: 1px solid #d8e1e8;
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
}

.mgantt-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(160px, 1fr));
  gap: 10px;
}

.mgantt-stat {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 16px;
  border: 1px solid var(--line);
  border-left: 4px solid #0b1f33;
  border-radius: 10px;
  background: #fff;
}

.mgantt-stat span {
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
}

.mgantt-stat strong {
  font-size: 24px;
}

.mgantt-stat--planned { border-left-color: var(--plan); }
.mgantt-stat--completed { border-left-color: var(--on-time); }

.mgantt-nav {
  display: grid;
  grid-template-columns: repeat(6, minmax(150px, 1fr));
  gap: 10px;
}

.mgantt-nav__card {
  appearance: none;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  min-height: 80px;
  padding: 10px 13px;
  border: 1px solid var(--line);
  border-top: 3px solid var(--stage-color);
  border-radius: 10px;
  background: #fff;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.mgantt-nav__card:hover { border-color: var(--stage-color); }

.mgantt-nav__card--active {
  border-color: var(--stage-color);
  background: var(--stage-tint);
  box-shadow: 0 0 0 1px var(--stage-color);
}

.mgantt-nav__eyebrow {
  color: var(--stage-color);
  font-size: 11px;
  font-weight: 700;
}

.mgantt-nav__name { font-size: 14px; font-weight: 700; }
.mgantt-nav__counts { display: flex; flex-wrap: wrap; gap: 2px 12px; color: var(--muted); font-size: 12px; }
.mgantt-nav__counts > span { white-space: nowrap; }

.mgantt-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.mgantt-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  color: var(--muted);
  font-size: 12px;
}

.mgantt-legend span { display: inline-flex; align-items: center; gap: 6px; }

.mgantt-swatch {
  display: inline-block;
  width: 22px;
  height: 9px;
  border-radius: 4px;
  background: var(--plan);
}

.mgantt-swatch--summary {
  background: repeating-linear-gradient(45deg, #9cc9dc, #9cc9dc 4px, #c9e3ee 4px, #c9e3ee 8px);
}

.mgantt-today-swatch {
  display: inline-block;
  width: 2px;
  height: 14px;
  background: #f59e0b;
}

.mgantt-swatch--actual { background: var(--on-time); }
.mgantt-swatch--late { background: var(--late); }

.mgantt-actual-bar {
  position: absolute;
  top: 6px;
  height: 14px;
  border-radius: 4px;
  background: var(--on-time);
  z-index: 2;
}

.mgantt-actual-bar--late { background: var(--late); }

.mgantt-toolbar__actions { display: flex; gap: 12px; }

.mgantt-link {
  border: 0;
  background: none;
  color: #0077b8;
  font: inherit;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}

.mgantt-scroll {
  box-sizing: border-box;
  width: 100%;
  max-height: 65vh;
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: 0;
  background: #fff;
  box-shadow: 0 10px 30px rgba(15, 23, 42, 0.06);
}

.mgantt-table {
  --name-width: 320px;
  --owner-width: 140px;
  --status-width: 100px;
  --axis-width: 110px;
  --lane-height: 26px;
  width: 100%;
  min-width: calc(var(--name-width) + var(--owner-width) + var(--status-width) + var(--axis-width) + var(--timeline-min-width));
  table-layout: fixed;
  border-collapse: separate;
  border-spacing: 0;
  font-size: 13px;
}

.mgantt-table th,
.mgantt-table td {
  box-sizing: border-box;
  border-bottom: 1px solid #eef2f7;
  padding: 0 8px;
  height: 34px;
  overflow-wrap: anywhere;
  background: #fff;
}

.mgantt-table thead th {
  position: sticky;
  top: 0;
  z-index: 3;
  height: 38px;
  background: #0f172a;
  color: #f8fafc;
  font-size: 12px;
  text-align: left;
}

.mgantt-sticky {
  position: sticky;
  left: 0;
  z-index: 2;
  border-right: 1px solid var(--line);
}

.mgantt-table thead .mgantt-sticky { z-index: 4; }

.mgantt-col-name { width: var(--name-width); }
.mgantt-col-owner { width: var(--owner-width); }
.mgantt-col-status { width: var(--status-width); }
.mgantt-col-axis { width: var(--axis-width); }
.mgantt-col-timeline { padding: 0 !important; }

.mgantt-weeks { display: flex; }
.mgantt-week > span:first-child { height: 21px; }
.mgantt-week--merged { position: relative; width: 200%; z-index: 1; background: inherit; pointer-events: none; }

.mgantt-week {
  box-sizing: border-box;
  flex: 0 0 var(--week-share);
  font-size: 10px;
  font-weight: 600;
  color: inherit;
  text-align: center;
  border-left: 1px dashed rgba(148, 163, 184, 0.4);
}

.mgantt-axis__labels > span,
.mgantt-week > span { display: block; line-height: 21px; }
.mgantt-axis__labels > span + span,
.mgantt-week > span + span {
  border-top: 1px solid rgba(148, 163, 184, 0.4);
  background: #475569;
}

.mgantt-week--today,
.mgantt-week--today > span + span { color: #92400e; background: #fef3c7; }

.mgantt-row--level-0 td {
  background: var(--stage-tint);
  font-weight: 700;
}

.mgantt-row--level-0 .mgantt-sticky { box-shadow: inset 4px 0 0 var(--stage-color); }
.mgantt-row--level-1 td { font-weight: 600; }

.mgantt-row:not(.mgantt-row--level-0) td {
  --row-fill: #fff;
  --row-hatch: rgba(0, 112, 192, 0.045);
  background-color: var(--row-fill);
  background-image:
    repeating-linear-gradient(-36deg, transparent 0 5px, var(--row-hatch) 5px 6px),
    linear-gradient(180deg, rgba(255, 255, 255, 0.55) 0%, transparent 42%);
  box-shadow: inset 0 -1px 0 rgba(148, 163, 184, 0.18);
}

.mgantt-row:nth-child(even of :not(.mgantt-row--level-0)) td {
  --row-fill: #f5f8fb;
  --row-hatch: rgba(0, 112, 192, 0.07);
}

.mgantt-row:not(.mgantt-row--level-0).mgantt-row--selected td {
  --row-fill: #eaf4fb;
  --row-hatch: rgba(0, 112, 192, 0.1);
}

.mgantt-name {
  display: flex;
  align-items: center;
  gap: 6px;
  padding-block: 4px;
}

.mgantt-toggle {
  flex: 0 0 18px;
  border: 0;
  background: none;
  padding: 0;
  color: #334155;
  cursor: pointer;
  font-size: 12px;
}

.mgantt-toggle--spacer { display: inline-block; }

.mgantt-name__label {
  min-width: 0;
  overflow-wrap: anywhere;
  white-space: normal;
}

.mgantt-name__label--link {
  border: 0;
  background: none;
  padding: 0;
  color: #0b5fa5;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.mgantt-name__label--link:hover { text-decoration: underline; }

.mgantt-tag {
  flex: 0 0 auto;
  padding: 1px 7px;
  border-radius: 999px;
  background: #eef2f7;
  color: var(--muted);
  font-size: 11px;
  font-weight: 600;
}

.mgantt-comments {
  flex: 0 0 auto;
  border: 1px solid #cbd5e1;
  border-radius: 999px;
  background: #fff;
  font-size: 11px;
  cursor: pointer;
}

.mgantt-muted { color: #94a3b8; }

.mgantt-status {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
}

.mgantt-status--not_started { background: #f1f5f9; color: #475569; }
.mgantt-status--in_progress { background: #fef3c7; color: #92400e; }
.mgantt-status--completed { background: #dcfce7; color: #166534; }

.mgantt-flag {
  margin-left: 6px;
  color: var(--late);
  font-size: 11px;
  font-weight: 700;
}

.mgantt-lanes,
.mgantt-lane {
  position: relative;
}

.mgantt-lane,
.mgantt-lane-label {
  box-sizing: border-box;
  height: var(--lane-height);
}

.mgantt-lane {
  /* Dashed week gridlines, as in the original Gantt chart. */
  background-image: conic-gradient(from 270deg at 1px 4px, rgba(148, 163, 184, 0.38) 0 90deg, transparent 90deg);
  background-size: var(--week-share) 8px;
}

.mgantt-lane-label {
  line-height: var(--lane-height);
  font-size: 11px;
  font-weight: 600;
  color: #475569;
}

.mgantt-lane--actual,
.mgantt-lane-label--actual { border-top: 1px solid #e2e8f0; }

.mgantt-today {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 2px;
  background: #f59e0b;
  opacity: 0.7;
  pointer-events: none;
  z-index: 1;
}

.mgantt-bar {
  position: absolute;
  top: 6px;
  height: 14px;
  padding: 0;
  border: 0;
  border-radius: 4px;
  background: var(--plan);
}

.mgantt-bar--interactive { cursor: pointer; }
.mgantt-bar--interactive:hover { box-shadow: 0 0 0 2px #9cd3e8; }
.mgantt-bar--draggable { cursor: grab; touch-action: none; }
.mgantt-bar--draggable:active,
.mgantt-bar--dragging { cursor: grabbing; }

.mgantt-bar__handle {
  position: absolute;
  top: -2px;
  bottom: -2px;
  width: 7px;
  cursor: ew-resize;
  touch-action: none;
}
.mgantt-bar__handle--start { left: -2px; border-left: 3px solid #0b5f80; border-radius: 4px 0 0 4px; }
.mgantt-bar__handle--end { right: -2px; border-right: 3px solid #0b5f80; border-radius: 0 4px 4px 0; }
.mgantt-bar__handle { opacity: 0; }
.mgantt-bar:hover .mgantt-bar__handle,
.mgantt-bar--dragging .mgantt-bar__handle { opacity: 1; }

.mgantt-bar--summary {
  background: repeating-linear-gradient(45deg, #9cc9dc, #9cc9dc 4px, #c9e3ee 4px, #c9e3ee 8px);
  cursor: default;
}

.mgantt-empty {
  position: absolute;
  top: 4px;
  left: 4px;
  padding: 1px 8px;
  border: 1px dashed #94a3b8;
  border-radius: 4px;
  background: #fff;
  color: #475569;
  font-size: 11px;
  cursor: pointer;
}
</style>
