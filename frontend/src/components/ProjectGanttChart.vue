<template>
  <div
    class="gantt"
    :class="{ 'gantt--editable': editable }"
    role="region"
    aria-label="Project Gantt chart"
  >
    <div class="gantt-lifecycle" role="group" aria-label="Filter by lifecycle stage">
      <button
        type="button"
        class="gantt-lifecycle__card gantt-lifecycle__card--all"
        :class="{ 'gantt-lifecycle__card--active': !selectedLifecycleStage }"
        :style="{ '--stage-color': '#0b1f33', '--stage-tint': '#f1f5f9' }"
        :aria-pressed="!selectedLifecycleStage"
        @click="selectedLifecycleStage = ''"
      >
        <span class="gantt-lifecycle__number">ALL</span>
        <span class="gantt-lifecycle__name">All stages</span>
        <span class="gantt-lifecycle__count">{{ formatItemCount(displayItemCount) }}</span>
      </button>
      <button
        v-for="stage in lifecycleStages"
        :key="stage.id"
        type="button"
        class="gantt-lifecycle__card"
        :class="{ 'gantt-lifecycle__card--active': selectedLifecycleStage === stage.id }"
        :style="{ '--stage-color': stage.color, '--stage-tint': stage.tint }"
        :aria-pressed="selectedLifecycleStage === stage.id"
        @click="selectedLifecycleStage = stage.id"
      >
        <span class="gantt-lifecycle__number">{{ stage.description }}</span>
        <span class="gantt-lifecycle__name">{{ stage.label }}</span>
        <span class="gantt-lifecycle__count">
          {{ formatItemCount(stageTaskCount(stage.id)) }}
        </span>
      </button>
    </div>

    <div v-if="editable" class="gantt-editor">
      <p class="gantt-hint">
        The Project Phases steps and their status are maintained automatically.
        Only <strong>Plan</strong> is editable. Drag Plan <strong>ends</strong> to
        resize, or drag the <strong>bar</strong> to move.
      </p>

      <div v-if="selectedTask" class="gantt-inspector">
        <div class="gantt-inspector__title" :title="selectedTask.name">
          {{ selectedTask.name }}
        </div>
        <label class="gantt-inspector__field">
          <span>Lifecycle stage</span>
          <select
            :value="selectedTask.lifecycleStage"
            :disabled="selectedTask.phaseTracked || selectedTask.cohortTracked"
            @change="onLifecycleStageChange(selectedTask.id, $event)"
          >
            <option v-for="stage in lifecycleStages" :key="stage.id" :value="stage.id">
              {{ stage.label }}
            </option>
          </select>
        </label>
        <label class="gantt-inspector__field">
          <span>Plan start</span>
          <select
            :value="selectedTask.plan?.startWeek ?? ''"
            @change="onSelectPlanWeek(selectedTask.id, 'start', $event)"
          >
            <option disabled value="">Select week</option>
            <option v-for="week in weeks" :key="`s-${week.index}`" :value="week.index">
              {{ week.timelineWeek }} ({{ week.calendarWeek }})
            </option>
          </select>
        </label>
        <label class="gantt-inspector__field">
          <span>Plan end</span>
          <select
            :value="selectedTask.plan?.endWeek ?? ''"
            @change="onSelectPlanWeek(selectedTask.id, 'end', $event)"
          >
            <option disabled value="">Select week</option>
            <option v-for="week in weeks" :key="`e-${week.index}`" :value="week.index">
              {{ week.timelineWeek }} ({{ week.calendarWeek }})
            </option>
          </select>
        </label>
        <div class="gantt-inspector__meta">
          <span
            class="gantt-inspector__swatch"
            :style="{ background: barTypeColor('plan') }"
          />
          {{ selectedDuration }} week{{ selectedDuration === 1 ? '' : 's' }}
        </div>
        <button type="button" class="gantt-inspector__clear" @click="selectedTaskId = ''">
          Clear selection
        </button>
      </div>
      <div v-else class="gantt-inspector gantt-inspector--empty">
        No task selected — click a task name or Plan bar to edit.
      </div>
    </div>

    <div class="gantt-legend" role="group" aria-label="Show bar types">
      <span class="gantt-legend__title">Show</span>
      <button
        type="button"
        class="gantt-legend__all"
        :class="{ 'gantt-legend__all--active': allLanesVisible }"
        title="Show Plan and Actual"
        @click="showAllLanes"
      >
        All
      </button>
      <button
        v-for="barType in visibleBarTypes"
        :key="barType.id"
        type="button"
        class="gantt-legend__item"
        :class="{ 'gantt-legend__item--off': !isLaneVisible(barType.id) }"
        :title="toggleLaneTitle(barType)"
        :aria-pressed="isLaneVisible(barType.id)"
        @click="toggleLane(barType.id)"
      >
        <template v-if="barType.id === 'actual'">
          <span
            class="gantt-legend__swatch"
            :style="{ backgroundColor: barType.color }"
            title="On time"
          />
          <span
            class="gantt-legend__swatch"
            :style="{ backgroundColor: barType.lateColor || '#E57F90' }"
            title="Late"
          />
          <span class="gantt-legend__label">{{ barType.label }}</span>
          <span class="gantt-legend__hint">green · pink late</span>
        </template>
        <template v-else>
          <span
            class="gantt-legend__swatch"
            :style="{ backgroundColor: barType.color }"
          />
          <span class="gantt-legend__label">{{ barType.label }}</span>
          <span class="gantt-legend__hint">{{ barType.hint }}</span>
        </template>
      </button>
      <span class="gantt-legend__tip">Click to show / hide · multi-select</span>
    </div>

    <div class="gantt-scroll">
      <div class="gantt-grid" :style="gridStyle">
        <!-- Row: Calendar weeks -->
        <div
          class="gantt-cell gantt-cell--head gantt-cell--label-head"
          :title="fieldLabels.migrationKeySteps"
        >
          {{ fieldLabels.migrationKeySteps }}
          <i
            class="gantt-col-resizer"
            title="Drag to resize column"
            @mousedown.prevent.stop="startColResize('label', $event)"
          />
        </div>
        <div class="gantt-cell gantt-cell--head gantt-cell--axis">
          {{ fieldLabels.calendarWeeks }}
          <i
            class="gantt-col-resizer"
            title="Drag to resize column"
            @mousedown.prevent.stop="startColResize('axis', $event)"
          />
        </div>
        <div
          v-for="week in weeks"
          :key="`cal-${week.index}`"
          class="gantt-cell gantt-cell--head gantt-cell--week"
          :class="{ 'gantt-cell--today': isTodayWeek(week.index) }"
        >
          {{ week.calendarWeek }}
          <i
            class="gantt-col-resizer"
            title="Drag to resize week columns"
            @mousedown.prevent.stop="startColResize('week', $event)"
          />
        </div>

        <!-- Row: Timeline weeks -->
        <div class="gantt-cell gantt-cell--subhead gantt-cell--label-head gantt-cell--label-blank" />
        <div class="gantt-cell gantt-cell--subhead gantt-cell--axis">
          {{ fieldLabels.timelineWeeks }}
        </div>
        <div
          v-for="week in weeks"
          :key="`tl-${week.index}`"
          class="gantt-cell gantt-cell--subhead gantt-cell--week"
          :class="{ 'gantt-cell--today': isTodayWeek(week.index) }"
        >
          {{ week.timelineWeek }}
        </div>

        <template v-for="group in displayGroups" :key="group.id">
          <div
            class="gantt-cell gantt-cell--group"
            :class="{ 'gantt-cell--group-toggle': group.cohortName }"
            :style="{
              '--stage-color': group.color,
              '--stage-tint': group.tint,
              gridColumn: '1 / -1'
            }"
            :role="group.cohortName ? 'button' : null"
            :tabindex="group.cohortName ? 0 : null"
            :aria-expanded="group.cohortName ? !isCohortCollapsed(group.cohortName) : null"
            :aria-label="group.cohortName
              ? `${isCohortCollapsed(group.cohortName) ? 'Expand' : 'Collapse'} cohort ${group.label}`
              : null"
            @click="group.cohortName && toggleCohort(group.cohortName)"
            @keydown.enter.prevent="group.cohortName && toggleCohort(group.cohortName)"
            @keydown.space.prevent="group.cohortName && toggleCohort(group.cohortName)"
          >
            <span v-if="group.cohortName" class="gantt-cell--group__chevron" aria-hidden="true">
              {{ isCohortCollapsed(group.cohortName) ? '+' : '-' }}
            </span>
            <span class="gantt-cell--group__title">{{ group.label }}</span>
            <span class="gantt-cell--group__count">
              {{ formatItemCount(group.itemCount) }}
            </span>
          </div>
          <template v-if="!group.cohortName || !isCohortCollapsed(group.cohortName)">
            <template v-for="section in group.sections" :key="section.id">
              <div
                v-if="section.kind === 'phase'"
                class="gantt-cell gantt-cell--subgroup"
                :style="{
                  '--stage-color': section.color,
                  '--stage-tint': section.tint,
                  gridColumn: '1 / -1'
                }"
              >
                <span class="gantt-cell--subgroup__title">{{ section.label }}</span>
                <span class="gantt-cell--group__count">
                  {{ formatItemCount(section.tasks.length) }}
                </span>
              </div>
              <template
                v-for="(task, taskIndex) in section.tasks"
                :key="`${group.id}:${section.id}:${task.id}`"
              >
              <div
                class="gantt-cell gantt-cell--label gantt-cell--label-span gantt-row-band"
                :class="{
                  'gantt-cell--label-clickable': editable,
                  'gantt-cell--label-cohort': group.cohortName,
                  'gantt-row--selected': isSelected(task.id),
                  'gantt-row--alt': taskIndex % 2 === 1
                }"
                :style="{ gridRow: `span ${laneSpan}` }"
                :title="task.name"
                @click="selectTask(task.id)"
              >
                <div class="gantt-label__main">
                  <input
                    v-if="editable && !task.phaseTracked && !task.cohortTracked"
                    class="gantt-label__name"
                    type="text"
                    :value="task.name"
                    :aria-label="`Stage name: ${task.name}`"
                    @click.stop
                    @mousedown.stop
                    @input="onStageNameInput(task.id, $event)"
                  />
                  <span v-else class="gantt-label__text">{{ task.name }}</span>
                </div>
                <span
                  v-if="task.phaseTracked"
                  class="gantt-phase-status"
                  :class="`gantt-phase-status--${task.phaseStatus || 'not_started'}`"
                  :title="`Project Phase status: ${task.phaseStatus || 'not_started'}`"
                >
                  {{
                    task.phaseStatus === 'secured'
                      ? 'Secured'
                      : task.phaseStatus === 'in_progress'
                        ? 'In progress'
                        : 'Not started'
                  }}
                </span>
                <span v-if="task.phaseTracked && task.phaseNeedsReview" class="gantt-phase-review">Needs review</span>
                <span v-if="task.phaseTracked && task.phaseOpenItems" class="gantt-phase-review">{{ task.phaseOpenItems }} open items</span>
                <div
                  v-if="editable || taskCommentCount(task) > 0"
                  class="gantt-label__actions"
                  @click.stop
                  @mousedown.stop
                >
                  <button
                    v-if="taskCommentCount(task) > 0"
                    type="button"
                    class="gantt-label__btn gantt-label__btn--comments"
                    :title="`View ${taskCommentCount(task)} Plan comment(s)`"
                    :aria-label="`View comments for ${task.name}`"
                    @click="emit('view-comments', { id: task.id })"
                  >
                    {{ taskCommentCount(task) }}
                  </button>
                  <template v-if="editable && !task.phaseTracked && !task.cohortTracked">
                    <button
                      type="button"
                      class="gantt-label__btn gantt-label__btn--add"
                      title="Duplicate stage below (keeps lifecycle stage; Plan/Actual empty)"
                      aria-label="Duplicate stage"
                      @click="emit('duplicate-task', { id: task.id })"
                    >
                      +
                    </button>
                    <button
                      type="button"
                      class="gantt-label__btn gantt-label__btn--remove"
                      title="Remove this stage"
                      aria-label="Remove stage"
                      :disabled="props.tasks.length <= 1"
                      @click="emit('remove-task', { id: task.id })"
                    >
                      −
                    </button>
                  </template>
                </div>
              </div>

              <template
                v-for="lane in visibleTaskLanes"
                :key="`${group.id}:${section.id}:${task.id}-${lane.id}`"
              >
                <div
                  class="gantt-cell gantt-cell--type gantt-row-band"
                  :class="{
                    'gantt-row--selected': isSelected(task.id),
                    'gantt-row--alt': taskIndex % 2 === 1,
                    [`gantt-cell--type-${lane.id}`]: true
                  }"
                >
                  {{ lane.rowLabel }}
                </div>
                <div
                  class="gantt-lane gantt-row-band"
                  :class="{
                    'gantt-lane--editable': editable && lane.id === 'plan',
                    'gantt-lane--selected': isSelected(task.id),
                    'gantt-row--alt': taskIndex % 2 === 1,
                    [`gantt-lane--${lane.id}`]: true
                  }"
                  :data-task-id="task.id"
                  :data-bar-type="lane.id"
                  :style="{ gridColumn: `span ${weeks.length}` }"
                  @mousedown="onLaneMouseDown($event, task, lane.id)"
                >
                  <div
                    v-for="week in weeks"
                    :key="`${task.id}-${lane.id}-bg-${week.index}`"
                    class="gantt-lane__cell"
                    :class="{ 'gantt-lane__cell--today': isTodayWeek(week.index) }"
                  />
                  <div
                    v-if="laneRange(task, lane.id)"
                    class="gantt-bar"
                    :class="{
                      'gantt-bar--selected': isSelected(task.id) && lane.id === 'plan',
                      'gantt-bar--readonly': lane.id !== 'plan',
                      [`gantt-bar--${lane.id}`]: true
                    }"
                    :style="barStyle(laneRange(task, lane.id), barColor(task, lane.id))"
                    :title="barTitle(task, lane.id)"
                    @mousedown.stop="onBarMouseDown($event, task, lane.id, 'move')"
                  >
                    <button
                      v-if="editable && lane.id === 'plan'"
                      type="button"
                      class="gantt-bar__handle gantt-bar__handle--start"
                      title="Drag to change Plan start week"
                      aria-label="Resize Plan start"
                      @mousedown.stop.prevent="onBarMouseDown($event, task, 'plan', 'resize-start')"
                    />
                    <span class="gantt-bar__label">
                      {{ weekLabel(laneRange(task, lane.id).startWeek) }}–{{
                        weekLabel(laneRange(task, lane.id).endWeek)
                      }}
                    </span>
                    <button
                      v-if="editable && lane.id === 'plan'"
                      type="button"
                      class="gantt-bar__handle gantt-bar__handle--end"
                      title="Drag to change Plan end week"
                      aria-label="Resize Plan end"
                      @mousedown.stop.prevent="onBarMouseDown($event, task, 'plan', 'resize-end')"
                    />
                  </div>
                </div>
                </template>
              </template>
            </template>
          </template>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import {
  projectGanttBarTypes,
  projectGanttFieldLabels,
  projectGanttLifecycleStages
} from '../data/projectGanttFixture.js'

const COL_WIDTH_STORAGE_KEY = 'ae-wpm-project-gantt-col-widths'

const DEFAULT_COL_WIDTHS = {
  label: 360,
  axis: 96,
  week: 44
}

const MIN_COL_WIDTHS = {
  label: 160,
  axis: 72,
  week: 28
}

const LANE_ROW_LABELS = {
  plan: 'Plan',
  actual: 'Actual'
}

const ALL_LANE_IDS = ['plan', 'actual']

const COHORT_TASK_IDS_BY_STAGE = {
  plan: [
    'phase-resources',
    'phase-knowledge-transfer',
    'phase-gantt',
    'phase-baseline-kpis'
  ],
  execute: [
    'phase-resources',
    'phase-access-enablement',
    'phase-knowledge-transfer',
    'phase-baseline-kpis',
    'phase-safety-resilience',
    'phase-gantt'
  ],
  monitor_control: [
    'phase-baseline-kpis',
    'phase-safety-resilience',
    'phase-gantt'
  ],
  close_realize_value: [
    'phase-lessons-learnt',
    'phase-decisions-agreements'
  ]
}
const PLAN_COHORT_TASK_IDS = new Set(COHORT_TASK_IDS_BY_STAGE.plan)

const taskLanes = [
  { id: 'plan', rowLabel: LANE_ROW_LABELS.plan },
  { id: 'actual', rowLabel: LANE_ROW_LABELS.actual }
]

const loadColWidths = () => {
  try {
    const raw = localStorage.getItem(COL_WIDTH_STORAGE_KEY)
    if (!raw) return { ...DEFAULT_COL_WIDTHS }
    const parsed = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object') return { ...DEFAULT_COL_WIDTHS }
    const next = { ...DEFAULT_COL_WIDTHS }
    for (const key of Object.keys(DEFAULT_COL_WIDTHS)) {
      const value = Number(parsed[key])
      if (Number.isFinite(value)) {
        next[key] = Math.max(MIN_COL_WIDTHS[key] ?? 36, Math.round(value))
      }
    }
    return next
  } catch {
    return { ...DEFAULT_COL_WIDTHS }
  }
}

const persistColWidths = () => {
  try {
    localStorage.setItem(COL_WIDTH_STORAGE_KEY, JSON.stringify(colWidths.value))
  } catch {
    /* ignore quota / private mode */
  }
}

const props = defineProps({
  weeks: { type: Array, default: () => [] },
  tasks: { type: Array, default: () => [] },
  barTypes: { type: Array, default: () => projectGanttBarTypes },
  fieldLabels: {
    type: Object,
    default: () => projectGanttFieldLabels
  },
  lifecycleStages: { type: Array, default: () => projectGanttLifecycleStages },
  todayWeek: { type: Number, default: 1 },
  editable: { type: Boolean, default: false }
})

const emit = defineEmits([
  'update-task',
  'duplicate-task',
  'remove-task',
  'view-comments'
])

const selectedTaskId = ref('')
const selectedLifecycleStage = ref('')
const collapsedCohorts = ref(new Set())
const drag = ref(null)

const isCohortCollapsed = (cohortName) => collapsedCohorts.value.has(cohortName)

const toggleCohort = (cohortName) => {
  const next = new Set(collapsedCohorts.value)
  if (next.has(cohortName)) next.delete(cohortName)
  else next.add(cohortName)
  collapsedCohorts.value = next
}
const preview = ref(null)
const colWidths = ref(loadColWidths())
const colResize = ref(null)
/** Which Plan / Actual rows are visible (multi-select). */
const visibleLaneIds = ref([...ALL_LANE_IDS])

const visibleTaskLanes = computed(() =>
  taskLanes.filter((lane) => visibleLaneIds.value.includes(lane.id))
)

const visibleBarTypes = computed(() =>
  (props.barTypes || []).filter((barType) => ALL_LANE_IDS.includes(barType.id))
)

const laneSpan = computed(() => Math.max(1, visibleTaskLanes.value.length))

const allLanesVisible = computed(
  () => visibleLaneIds.value.length === ALL_LANE_IDS.length
)

const isLaneVisible = (laneId) => visibleLaneIds.value.includes(laneId)

const toggleLane = (laneId) => {
  const selected = new Set(visibleLaneIds.value)
  if (selected.has(laneId)) {
    if (selected.size <= 1) return
    selected.delete(laneId)
  } else {
    selected.add(laneId)
  }
  visibleLaneIds.value = ALL_LANE_IDS.filter((id) => selected.has(id))
}

const showAllLanes = () => {
  visibleLaneIds.value = [...ALL_LANE_IDS]
}

const toggleLaneTitle = (barType) => {
  const on = isLaneVisible(barType.id)
  const base = barType.hint || barType.label
  return on
    ? `${base} · click to hide`
    : `${base} · click to show`
}

const gridStyle = computed(() => {
  const widths = colWidths.value
  return {
    '--week-count': props.weeks.length,
    '--col-label': `${widths.label}px`,
    '--col-axis': `${widths.axis}px`,
    '--col-week': `${widths.week}px`
  }
})

const maxWeek = computed(() => props.weeks.length || 44)

const barTypeById = computed(() => {
  const map = new Map()
  for (const item of visibleBarTypes.value) {
    map.set(item.id, item)
  }
  return map
})

const displayTasks = computed(() => {
  if (!preview.value) return props.tasks
  const { taskId, startWeek, endWeek } = preview.value
  return props.tasks.map((task) =>
    task.id === taskId
      ? {
          ...task,
          plan: {
            startWeek: startWeek ?? task.plan?.startWeek,
            endWeek: endWeek ?? task.plan?.endWeek
          }
        }
      : task
  )
})

const filteredTasks = computed(() =>
  selectedLifecycleStage.value
    ? displayTasks.value.filter(
        (task) => task.lifecycleStage === selectedLifecycleStage.value
      )
    : displayTasks.value
)

const cohortNames = computed(() => [
  ...new Set(
    props.tasks
      .filter((task) => task.cohortTracked && task.cohortName)
      .map((task) => task.cohortName)
  )
])

const displayGroups = computed(() => {
  const stages = props.lifecycleStages.filter(
    (stage) =>
      !selectedLifecycleStage.value || stage.id === selectedLifecycleStage.value
  )
  const initiateStage = stages.find((stage) => stage.id === 'initiate')
  const initiateTasks = initiateStage
    ? filteredTasks.value.filter((task) => task.lifecycleStage === initiateStage.id)
    : []

  if (!cohortNames.value.length) {
    return stages
      .map((stage) => {
        const tasks = filteredTasks.value.filter(
          (task) => task.lifecycleStage === stage.id
        )
        return {
          ...stage,
          id: `stage-${stage.id}`,
          itemCount: tasks.length,
          sections: [{ id: `tasks-${stage.id}`, kind: 'tasks', tasks }]
        }
      })
      .filter((group) => group.itemCount)
  }

  const groups = []
  if (initiateTasks.length) {
    groups.push({
      ...initiateStage,
      id: 'stage-initiate',
      itemCount: initiateTasks.length,
      sections: [{ id: 'tasks-initiate', kind: 'tasks', tasks: initiateTasks }]
    })
  }

  const phaseStages = stages.filter((stage) => stage.id !== 'initiate')
  const fallbackStage = phaseStages[0] || props.lifecycleStages[1] || {
    color: '#14a3a3',
    tint: '#eaf7f6'
  }
  const phaseTasksById = new Map(
    displayTasks.value
      .filter((task) => !task.cohortTracked)
      .map((task) => [task.id, task])
  )
  cohortNames.value.forEach((cohortName) => {
    const sections = phaseStages
      .map((stage) => {
        const stageTaskIds = COHORT_TASK_IDS_BY_STAGE[stage.id] || []
        const tasks = stageTaskIds
          .filter((taskId) =>
            stage.id === 'plan' || !PLAN_COHORT_TASK_IDS.has(taskId)
          )
          .map((taskId) => phaseTasksById.get(taskId))
          .filter(Boolean)
        return tasks.length
          ? {
              id: `phase-${stage.id}`,
              kind: 'phase',
              label: stage.label,
              color: stage.color,
              tint: stage.tint,
              tasks
            }
          : null
      })
      .filter(Boolean)
    const itemCount = sections.reduce(
      (total, section) => total + section.tasks.length,
      0
    )
    if (itemCount) {
      groups.push({
        id: `cohort-${cohortName}`,
        label: cohortName,
        cohortName,
        color: fallbackStage.color,
        tint: fallbackStage.tint,
        itemCount,
        sections
      })
    }
  })

  return groups
})

const displayItemCount = computed(() =>
  displayGroups.value.reduce((total, group) => total + group.itemCount, 0)
)

const stageTaskCount = (stageId) => {
  const tasks = props.tasks.filter((task) => task.lifecycleStage === stageId)
  if (stageId === 'initiate' || !cohortNames.value.length) return tasks.length
  const stageTaskIds = COHORT_TASK_IDS_BY_STAGE[stageId] || []
  const displayedTaskCount = stageTaskIds.filter((taskId) =>
    stageId === 'plan' || !PLAN_COHORT_TASK_IDS.has(taskId)
  ).length
  return displayedTaskCount * cohortNames.value.length
}

const formatItemCount = (count) => `${count} item${count === 1 ? '' : 's'}`

const selectedTask = computed(() => {
  if (!selectedTaskId.value) return null
  return filteredTasks.value.find((task) => task.id === selectedTaskId.value) || null
})

const selectedDuration = computed(() => {
  if (!selectedTask.value?.plan) return 0
  return selectedTask.value.plan.endWeek - selectedTask.value.plan.startWeek + 1
})

const clampWeek = (week) => Math.max(1, Math.min(maxWeek.value, week))

const normalizeRange = (startWeek, endWeek) => {
  const start = clampWeek(Math.min(startWeek, endWeek))
  const end = clampWeek(Math.max(startWeek, endWeek))
  return { startWeek: start, endWeek: end }
}

const weekLabel = (weekIndex) => {
  const week = props.weeks.find((item) => item.index === weekIndex)
  return week?.timelineWeek || `wk${String(weekIndex).padStart(2, '0')}`
}

const laneRange = (task, barTypeId) => {
  if (barTypeId === 'plan') return task.plan || null
  if (barTypeId === 'actual') return task.actual || null
  return null
}

const barTypeColor = (barTypeId, late = false) => {
  const meta = barTypeById.value.get(barTypeId)
  if (!meta) {
    if (barTypeId === 'plan') return '#1E8BB5'
    return late ? '#E57F90' : '#6DBF80'
  }
  if (barTypeId === 'actual' && late) return meta.lateColor || '#E57F90'
  return meta.color
}

const barColor = (task, barTypeId) => {
  if (barTypeId === 'actual') {
    const late = task.actualStatus === 'late'
    return barTypeColor('actual', late)
  }
  return barTypeColor(barTypeId)
}

const barStyle = (range, color) => {
  if (!range) return {}
  const count = Math.max(1, maxWeek.value)
  const start = Math.max(0, range.startWeek - 1)
  const span = Math.max(1, range.endWeek - range.startWeek + 1)
  return {
    left: `${(start / count) * 100}%`,
    width: `${(span / count) * 100}%`,
    '--bar-color': color
  }
}

const barTitle = (task, barTypeId) => {
  const range = laneRange(task, barTypeId)
  if (!range) return `${task.name}: ${LANE_ROW_LABELS[barTypeId] || barTypeId} — none`
  const status =
    barTypeId === 'actual' && task.actualStatus
      ? ` · ${task.actualStatus}`
      : ''
  return `${task.name}: ${LANE_ROW_LABELS[barTypeId] || barTypeId}${status} · ${weekLabel(range.startWeek)} – ${weekLabel(range.endWeek)}`
}

const isTodayWeek = (weekIndex) =>
  Boolean(props.todayWeek) && weekIndex === props.todayWeek

const isSelected = (taskId) => selectedTaskId.value === taskId

const taskCommentCount = (task) => {
  if (!Array.isArray(task?.comments)) return 0
  return task.comments.filter((entry) => entry && String(entry.text || '').trim()).length
}

const selectTask = (taskId) => {
  if (!props.editable) return
  selectedTaskId.value = taskId
}

const onLifecycleStageChange = (taskId, event) => {
  const lifecycleStage = String(event.target.value || '')
  if (!props.lifecycleStages.some((stage) => stage.id === lifecycleStage)) return
  emit('update-task', { id: taskId, lifecycleStage })
}

const weekFromClientX = (clientX, laneEl) => {
  const rect = laneEl.getBoundingClientRect()
  if (rect.width <= 0) return 1
  const ratio = (clientX - rect.left) / rect.width
  const index = Math.floor(ratio * maxWeek.value) + 1
  return clampWeek(index)
}

const findLaneEl = (taskId) =>
  document.querySelector(`.gantt-lane[data-task-id="${taskId}"][data-bar-type="plan"]`)

const emitPlanRange = (taskId, startWeek, endWeek) => {
  const range = normalizeRange(startWeek, endWeek)
  const current = props.tasks.find((task) => task.id === taskId)
  if (
    current?.plan &&
    current.plan.startWeek === range.startWeek &&
    current.plan.endWeek === range.endWeek
  ) {
    return
  }
  emit('update-task', {
    id: taskId,
    plan: range
  })
}

const onSelectPlanWeek = (taskId, which, event) => {
  const task = props.tasks.find((item) => item.id === taskId)
  if (!task) return
  const value = Number(event.target.value)
  if (!Number.isFinite(value)) return
  const currentStart = task.plan?.startWeek ?? value
  const currentEnd = task.plan?.endWeek ?? value
  if (which === 'start') {
    emitPlanRange(taskId, value, Math.max(value, currentEnd))
  } else {
    emitPlanRange(taskId, Math.min(value, currentStart), value)
  }
}

const onStageNameInput = (taskId, event) => {
  emit('update-task', {
    id: taskId,
    name: String(event.target.value ?? '')
  })
}

const clearColResizeCursor = () => {
  document.body.style.cursor = ''
  document.body.style.userSelect = ''
}

const startColResize = (key, event) => {
  if (event.button !== 0) return
  if (!(key in colWidths.value)) return
  colResize.value = {
    key,
    startX: event.clientX,
    startWidth: colWidths.value[key]
  }
  document.body.style.cursor = 'col-resize'
  document.body.style.userSelect = 'none'
}

const onBarMouseDown = (event, task, barTypeId, mode) => {
  if (barTypeId !== 'plan') {
    if (props.editable) selectedTaskId.value = task.id
    return
  }
  if (!props.editable || event.button !== 0) return
  selectedTaskId.value = task.id
  const laneEl =
    event.currentTarget.closest('.gantt-lane') || findLaneEl(task.id)
  if (!laneEl || !task.plan) return
  const anchorWeek = weekFromClientX(event.clientX, laneEl)
  drag.value = {
    mode,
    barType: 'plan',
    taskId: task.id,
    originStart: task.plan.startWeek,
    originEnd: task.plan.endWeek,
    anchorWeek,
    duration: task.plan.endWeek - task.plan.startWeek + 1,
    laneEl
  }
  preview.value = {
    taskId: task.id,
    startWeek: task.plan.startWeek,
    endWeek: task.plan.endWeek
  }
}

const onLaneMouseDown = (event, task, barTypeId) => {
  if (barTypeId !== 'plan') {
    if (props.editable) selectedTaskId.value = task.id
    return
  }
  if (!props.editable || event.button !== 0) return
  if (event.target.closest('.gantt-bar')) return
  selectedTaskId.value = task.id
  const laneEl = event.currentTarget
  const week = weekFromClientX(event.clientX, laneEl)
  drag.value = {
    mode: 'draw',
    barType: 'plan',
    taskId: task.id,
    originStart: week,
    originEnd: week,
    anchorWeek: week,
    duration: 1,
    laneEl
  }
  preview.value = { taskId: task.id, startWeek: week, endWeek: week }
}

const onWindowMouseMove = (event) => {
  if (colResize.value) {
    const { key, startX, startWidth } = colResize.value
    const min = MIN_COL_WIDTHS[key] ?? 36
    const next = Math.max(min, Math.round(startWidth + (event.clientX - startX)))
    colWidths.value = { ...colWidths.value, [key]: next }
    return
  }
  if (!drag.value) return
  const { mode, taskId, originStart, originEnd, anchorWeek, duration, laneEl } =
    drag.value
  const week = weekFromClientX(event.clientX, laneEl)

  if (mode === 'resize-start') {
    preview.value = {
      taskId,
      ...normalizeRange(week, originEnd)
    }
    return
  }
  if (mode === 'resize-end') {
    preview.value = {
      taskId,
      ...normalizeRange(originStart, week)
    }
    return
  }
  if (mode === 'draw') {
    preview.value = {
      taskId,
      ...normalizeRange(anchorWeek, week)
    }
    return
  }
  // move
  const delta = week - anchorWeek
  let start = originStart + delta
  let end = start + duration - 1
  if (start < 1) {
    end += 1 - start
    start = 1
  }
  if (end > maxWeek.value) {
    start -= end - maxWeek.value
    end = maxWeek.value
  }
  preview.value = {
    taskId,
    ...normalizeRange(start, end)
  }
}

const onWindowMouseUp = () => {
  if (colResize.value) {
    colResize.value = null
    clearColResizeCursor()
    persistColWidths()
    return
  }
  if (!drag.value || !preview.value) {
    drag.value = null
    preview.value = null
    return
  }
  const { taskId, startWeek, endWeek } = preview.value
  drag.value = null
  preview.value = null
  emitPlanRange(taskId, startWeek, endWeek)
}

onMounted(() => {
  window.addEventListener('mousemove', onWindowMouseMove)
  window.addEventListener('mouseup', onWindowMouseUp)
})

onUnmounted(() => {
  window.removeEventListener('mousemove', onWindowMouseMove)
  window.removeEventListener('mouseup', onWindowMouseUp)
  clearColResizeCursor()
})
</script>

<style scoped>
.gantt {
  --ink: #0f172a;
  --ink-soft: #334155;
  --muted: #64748b;
  --line: #e2e8f0;
  --line-soft: #eef2f7;
  --canvas: #f8fafc;
  --panel: #ffffff;
  --accent: #0e7490;
  --danger: #e11d48;
  --shadow: 0 10px 30px rgba(15, 23, 42, 0.06);

  display: flex;
  flex-direction: column;
  gap: 16px;
  width: 100%;
  font-family: 'Maersk Text', 'Segoe UI', sans-serif;
  color: var(--ink);
}

.gantt-lifecycle {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 10px;
}

.gantt-lifecycle__card {
  appearance: none;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  min-height: 84px;
  padding: 10px 13px;
  border: 1px solid var(--line);
  border-top: 3px solid var(--stage-color, #0b1f33);
  border-radius: 10px;
  background: #fff;
  color: var(--ink);
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.12s ease, box-shadow 0.12s ease, background 0.12s ease;
}

.gantt-lifecycle__card:hover {
  border-color: var(--stage-color, #0b1f33);
  box-shadow: var(--shadow);
}

.gantt-lifecycle__card--active {
  border-color: var(--stage-color, #0b1f33);
  background: var(--stage-tint, #f1f5f9);
  box-shadow: 0 0 0 1px var(--stage-color, #0b1f33);
}

.gantt-lifecycle__number {
  color: var(--stage-color, #0b1f33);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.01em;
}

.gantt-lifecycle__name {
  font-size: 14px;
  font-weight: 700;
}

.gantt-lifecycle__count {
  color: var(--muted);
  font-size: 12px;
}

.gantt-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: linear-gradient(180deg, #fff 0%, #f8fafc 100%);
  box-shadow: var(--shadow);
}

.gantt-legend__title {
  font-size: 12px;
  font-weight: 700;
  color: var(--ink-soft);
  margin-right: 2px;
}

.gantt-legend__all {
  appearance: none;
  display: inline-flex;
  align-items: center;
  padding: 6px 12px;
  border-radius: 999px;
  border: 1px solid var(--line-soft);
  background: #fff;
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-soft);
  cursor: pointer;
  transition: background 0.12s ease, border-color 0.12s ease, color 0.12s ease;
}

.gantt-legend__all:hover {
  border-color: #42b0d5;
  color: #0077b8;
}

.gantt-legend__all--active {
  background: #e8f6fb;
  border-color: #42b0d5;
  color: #0077b8;
}

.gantt-legend__item {
  appearance: none;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  border-radius: 999px;
  background: #fff;
  border: 1px solid #42b0d5;
  font: inherit;
  font-size: 12px;
  color: var(--ink-soft);
  font-weight: 500;
  cursor: pointer;
  transition: opacity 0.12s ease, border-color 0.12s ease, background 0.12s ease;
}

.gantt-legend__item:hover {
  background: #f0f9fd;
}

.gantt-legend__item--off {
  opacity: 0.42;
  border-color: var(--line-soft);
  background: #f8fafc;
}

.gantt-legend__item--off:hover {
  opacity: 0.7;
}

.gantt-legend__swatch {
  width: 14px;
  height: 14px;
  border-radius: 4px;
  flex-shrink: 0;
  box-shadow: inset 0 0 0 1px rgba(15, 23, 42, 0.08);
  background-image: repeating-linear-gradient(
    -45deg,
    rgba(255, 255, 255, 0.22) 0,
    rgba(255, 255, 255, 0.22) 0.75px,
    transparent 0.75px,
    transparent 5px
  );
}

.gantt-legend__hint {
  font-size: 11px;
  color: var(--muted);
  font-weight: 500;
}

.gantt-legend__tip {
  margin-left: auto;
  font-size: 11px;
  color: var(--muted);
}

.gantt-editor {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.gantt-hint {
  margin: 0;
  font-size: 13px;
  color: var(--muted);
  line-height: 1.5;
}

.gantt-inspector {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 14px;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: #fff;
  box-shadow: var(--shadow);
}

.gantt-inspector--empty {
  color: var(--muted);
  font-size: 13px;
}

.gantt-inspector__title {
  flex: 1 1 220px;
  min-width: 0;
  font-weight: 700;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  letter-spacing: -0.01em;
}

.gantt-inspector__field {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--muted);
  font-weight: 600;
}

.gantt-inspector__field select {
  min-width: 168px;
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 7px 10px;
  background: var(--canvas);
  color: var(--ink);
  font: inherit;
  font-weight: 500;
}

.gantt-inspector__field select:focus {
  outline: 2px solid color-mix(in srgb, var(--accent) 30%, white);
  border-color: var(--accent);
}

.gantt-inspector__meta {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--muted);
  font-weight: 500;
}

.gantt-inspector__swatch {
  width: 10px;
  height: 10px;
  border-radius: 3px;
  flex-shrink: 0;
}

.gantt-inspector__readonly {
  font-size: 12px;
  color: var(--muted);
  font-weight: 500;
}

.gantt-inspector__hint {
  color: var(--muted);
  font-size: 11px;
  font-weight: 500;
  line-height: 1.4;
  margin: 0;
  max-width: 28rem;
}

.gantt-inspector__clear {
  margin-left: auto;
  border: 1px solid var(--line);
  background: #fff;
  color: var(--ink-soft);
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  border-radius: 999px;
  padding: 6px 12px;
}

.gantt-inspector__clear:hover {
  border-color: var(--accent);
  color: var(--accent);
}

.gantt-scroll {
  overflow-x: auto;
  overflow-y: visible;
  width: 100%;
  border: 1px solid var(--line);
  border-radius: 0;
  background: var(--panel);
  box-shadow: var(--shadow);
  user-select: none;
}

.gantt-grid {
  position: relative;
  display: grid;
  grid-template-columns:
    var(--col-label)
    var(--col-axis)
    repeat(var(--week-count), minmax(var(--col-week), 1fr));
  width: 100%;
  min-width: calc(
    var(--col-label) + var(--col-axis) + (var(--week-count) * var(--col-week))
  );
}

.gantt-cell {
  box-sizing: border-box;
  border-right: 1px solid var(--line-soft);
  border-bottom: none;
  min-height: 28px;
  font-size: 10px;
  line-height: 1.15;
}

.gantt-cell--group {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 10px;
  min-height: 36px;
  padding: 5px 12px;
  border-top: 1px solid var(--line);
  border-bottom: 1px solid var(--line);
  border-left: 4px solid var(--stage-color);
  background: linear-gradient(90deg, var(--stage-tint) 0%, #f8fafc 55%, #fff 100%);
  color: var(--ink);
}

.gantt-cell--group-toggle {
  cursor: pointer;
  user-select: none;
}

.gantt-cell--group-toggle:focus-visible {
  outline: 2px solid var(--stage-color);
  outline-offset: -2px;
}

.gantt-cell--group__chevron {
  width: 10px;
  color: var(--stage-color);
  font-size: 15px;
  font-weight: 700;
  line-height: 1;
  text-align: center;
}

.gantt-cell--group__title {
  display: inline-flex;
  align-items: center;
  font-size: 12px;
  font-weight: 700;
}

.gantt-cell--group__title::before {
  content: '';
  width: 8px;
  height: 8px;
  margin-right: 8px;
  border-radius: 50%;
  background: var(--stage-color);
}

.gantt-cell--group__count {
  padding: 2px 8px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.85);
  color: var(--muted);
  font-size: 10px;
  font-weight: 600;
}

.gantt-cell--subgroup {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 30px;
  padding: 4px 12px 4px 42px;
  border-bottom: 1px solid var(--line);
  border-left: 3px solid var(--stage-color);
  background: var(--stage-tint);
  color: var(--ink);
}

.gantt-cell--subgroup__title {
  font-size: 11px;
  font-weight: 700;
}

.gantt-cell--head,
.gantt-cell--subhead {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 5px 3px;
  color: #f8fafc;
  background: #0f172a;
  font-weight: 600;
  text-align: center;
  font-size: 10px;
  letter-spacing: 0.02em;
}

.gantt-cell--subhead {
  background: #475569;
  font-weight: 500;
  color: #f1f5f9;
}

.gantt-cell--subhead.gantt-cell--label-blank {
  background: #475569;
}

.gantt-cell--label-head {
  position: relative;
  justify-content: flex-start;
  padding: 6px 12px;
  font-size: 10px;
  line-height: 1.3;
  text-align: left;
  overflow: hidden;
  color: #f1f5f9;
}

.gantt-cell--axis {
  position: relative;
  font-size: 9px;
  padding: 4px 2px;
  color: #94a3b8;
}

.gantt-cell--week {
  position: relative;
  font-size: 10px;
  white-space: nowrap;
  overflow: hidden;
  padding-inline: 2px;
  font-variant-numeric: tabular-nums;
  border-bottom: none;
  border-right: 1px dashed rgba(148, 163, 184, 0.45);
}

.gantt-col-resizer {
  position: absolute;
  top: 0;
  right: -3px;
  width: 7px;
  height: 100%;
  cursor: col-resize;
  z-index: 4;
}

.gantt-col-resizer:hover,
.gantt-col-resizer:active {
  background: rgba(56, 189, 248, 0.45);
}

.gantt-cell--head.gantt-cell--week,
.gantt-cell--subhead.gantt-cell--week {
  border-right: 1px dashed rgba(148, 163, 184, 0.4);
}

.gantt-cell--label {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 8px 0 12px;
  background: transparent;
  color: var(--ink);
  font-size: 12px;
  font-weight: 500;
  overflow: hidden;
}

.gantt-cell--label-cohort {
  padding-left: 64px;
}

.gantt-label__main {
  flex: 1 1 auto;
  min-width: 0;
}

.gantt-label__text {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.gantt-phase-status {
  border-radius: 999px;
  flex: 0 0 auto;
  font-size: 10px;
  font-weight: 600;
  line-height: 1;
  padding: 4px 6px;
}

.gantt-phase-status--secured {
  background: #e8f5eb;
  color: #236b32;
}

.gantt-phase-status--in_progress {
  background: #fff4d6;
  color: #805b00;
}

.gantt-phase-status--not_started {
  background: #eef2f6;
  color: #526170;
}

.gantt-phase-review {
  color: #805b00;
  flex: 0 0 auto;
  font-size: 10px;
  font-weight: 600;
}

.gantt-label__name {
  background: rgba(255, 255, 255, 0.85);
  border: 1px solid rgba(0, 112, 192, 0.22);
  border-radius: 6px;
  color: inherit;
  font: inherit;
  font-weight: 500;
  padding: 4px 8px;
  width: 100%;
}

.gantt-label__name:focus {
  border-color: #0070c0;
  box-shadow: 0 0 0 2px rgba(0, 112, 192, 0.15);
  outline: none;
}

.gantt-label__actions {
  display: inline-flex;
  flex: 0 0 auto;
  gap: 4px;
}

.gantt-label__btn {
  align-items: center;
  background: #fff;
  border: 1px solid rgba(15, 23, 42, 0.14);
  border-radius: 6px;
  color: #334155;
  cursor: pointer;
  display: inline-flex;
  font-size: 14px;
  font-weight: 600;
  height: 24px;
  justify-content: center;
  line-height: 1;
  padding: 0;
  width: 24px;
}

.gantt-label__btn:hover:not(:disabled) {
  border-color: rgba(0, 112, 192, 0.45);
  color: #0070c0;
}

.gantt-label__btn--add:hover:not(:disabled) {
  background: rgba(0, 112, 192, 0.08);
}

.gantt-label__btn--comments {
  font-size: 10px;
  font-weight: 700;
  min-width: 24px;
  width: auto;
  padding: 0 5px;
}

.gantt-label__btn--comments:hover:not(:disabled) {
  background: rgba(0, 112, 192, 0.08);
}

.gantt-label__btn--remove:hover:not(:disabled) {
  background: rgba(229, 127, 144, 0.12);
  border-color: rgba(229, 127, 144, 0.5);
  color: #c45b6c;
}

.gantt-label__btn:disabled {
  cursor: not-allowed;
  opacity: 0.35;
}

.gantt-cell--label-span {
  align-items: center;
  border-bottom: 1px solid rgba(148, 163, 184, 0.28);
}

.gantt-cell--label-clickable {
  cursor: pointer;
}

.gantt-cell--label-clickable:hover {
  color: #0070c0;
}

.gantt-cell--type {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  padding: 0 8px;
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.01em;
  color: var(--muted);
  white-space: nowrap;
  min-height: 18px;
  border-right: 1px dashed rgba(148, 163, 184, 0.45);
}

.gantt-cell--type-plan {
  color: #1a8bb0;
}

.gantt-cell--type-actual {
  color: #3d7a4a;
}

/* Row bands: soft fill + diagonal hatch + bottom shadow rail */
.gantt-row-band {
  --row-fill: #ffffff;
  --row-hatch: rgba(0, 112, 192, 0.045);
  background-color: var(--row-fill);
  background-image:
    repeating-linear-gradient(
      -36deg,
      transparent 0,
      transparent 5px,
      var(--row-hatch) 5px,
      var(--row-hatch) 6px
    ),
    linear-gradient(
      180deg,
      rgba(255, 255, 255, 0.55) 0%,
      transparent 42%
    );
  box-shadow:
    inset 0 -1px 0 rgba(148, 163, 184, 0.18),
    0 2px 6px -5px rgba(15, 23, 42, 0.1);
}

.gantt-row-band.gantt-row--alt {
  --row-fill: #f5f8fb;
  --row-hatch: rgba(0, 112, 192, 0.07);
}

.gantt-row-band.gantt-row--selected {
  --row-fill: #eaf4fb;
  --row-hatch: rgba(0, 112, 192, 0.1);
  box-shadow:
    inset 0 -1px 0 rgba(0, 112, 192, 0.28),
    0 4px 12px -5px rgba(0, 112, 192, 0.22);
}

.gantt-lane {
  position: relative;
  display: grid;
  grid-template-columns: repeat(var(--week-count), minmax(0, 1fr));
  min-height: 18px;
  isolation: isolate;
}

.gantt-lane--actual {
  box-shadow:
    inset 0 -1px 0 rgba(148, 163, 184, 0.28),
    0 3px 8px -5px rgba(15, 23, 42, 0.14);
}

.gantt-lane::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 1px;
  background-image: repeating-linear-gradient(
    90deg,
    rgba(100, 116, 139, 0.28) 0,
    rgba(100, 116, 139, 0.28) 4px,
    transparent 4px,
    transparent 9px
  );
  pointer-events: none;
  z-index: 2;
}

.gantt-lane--editable {
  cursor: cell;
}

.gantt-lane__cell {
  box-sizing: border-box;
  border-right: 1px dashed rgba(148, 163, 184, 0.38);
  border-bottom: none;
  background: transparent;
}

.gantt-lane__cell--today {
  box-shadow: inset 2px 0 0 0 var(--danger);
}

.gantt-bar {
  position: absolute;
  top: 2px;
  bottom: 2px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  border: 0;
  overflow: hidden;
  background-color: var(--bar-color);
  background-image: repeating-linear-gradient(
    -45deg,
    rgba(255, 255, 255, 0.22) 0,
    rgba(255, 255, 255, 0.22) 0.75px,
    transparent 0.75px,
    transparent 5px
  );
  box-shadow:
    inset 2px 0 0 rgba(255, 255, 255, 0.18),
    0 1px 2px rgba(0, 63, 110, 0.12);
  z-index: 1;
  min-width: calc(100% / var(--week-count));
  cursor: default;
  transition: transform 0.12s ease, box-shadow 0.12s ease;
}

.gantt-bar--readonly {
  cursor: default;
}

.gantt-lane--editable .gantt-bar:not(.gantt-bar--readonly) {
  cursor: grab;
}

.gantt-lane--editable .gantt-bar:not(.gantt-bar--readonly):active {
  cursor: grabbing;
}

.gantt-bar--selected {
  transform: translateY(-1px);
  box-shadow:
    inset 2px 0 0 rgba(255, 255, 255, 0.3),
    0 0 0 2px color-mix(in srgb, var(--bar-color) 35%, white),
    0 4px 12px color-mix(in srgb, var(--bar-color) 28%, transparent);
}

.gantt-bar__label {
  position: relative;
  z-index: 1;
  font-size: 8px;
  font-weight: 600;
  letter-spacing: 0.01em;
  color: #fff;
  white-space: nowrap;
  pointer-events: none;
  padding: 0 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  text-shadow: 0 1px 1px rgba(0, 63, 110, 0.35);
}

.gantt-bar--actual .gantt-bar__label {
  color: #fff;
  text-shadow: 0 1px 1px rgba(0, 63, 110, 0.35);
}

.gantt-bar__handle {
  position: absolute;
  top: 1px;
  bottom: 1px;
  width: 5px;
  border: 0;
  padding: 0;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.9);
  cursor: ew-resize;
  opacity: 0;
  transition: opacity 0.12s ease;
}

.gantt-bar:hover .gantt-bar__handle,
.gantt-bar--selected .gantt-bar__handle {
  opacity: 1;
}

.gantt-bar__handle:hover {
  background: #fff;
}

.gantt-bar__handle--start {
  left: 3px;
}

.gantt-bar__handle--end {
  right: 3px;
}
</style>
