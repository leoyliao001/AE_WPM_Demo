<template>
  <PageShell
    class="gantt-page-shell"
    :title="pageTitle"
    :subtitle="pageSubtitle"
    :back-to="backTo"
    :back-label="backLabel"
    back-link-to-topbar
    full-width
  >
    <mc-notification
      v-if="loadError"
      appearance="error"
      fit="medium"
      heading="Unable to load Gantt"
      :body="loadError"
    />
    <mc-notification
      v-if="refreshError"
      appearance="warning"
      fit="medium"
      heading="Unable to refresh phase status"
      :body="refreshError"
    />
    <mc-notification
      v-if="!resourcesReady && !loading && !loadError && route.query.from !== 'toll-gates'"
      appearance="warning"
      fit="medium"
      heading="Resources are not complete and locked"
      body="Complete and confirm Resources to initialize cohort rows. Until then, only fixed phase rows are shown and Gantt editing is disabled."
    />

    <template v-if="!loadError">
      <ProjectEditSessionBar :session="session" />
      <div v-if="!resourcesReady && route.query.from !== 'toll-gates'" class="gantt-resource-link">
        <router-link :to="`/migration-dashboard/${route.params.id}/resources?from=toll-gates&project=${route.params.id}`">
          Open Resources
        </router-link>
      </div>
      <div class="gantt-phase-filter">
        <mc-multi-select
          id="gantt-project-phase"
          label="Project Phase"
          :value.prop="selectedCohortValues"
          :disabled="!resourcesReady"
          listsearch
          fit="medium"
          width="full-width"
          optionsheight="320px"
          placeholder="Select one or more cohorts"
          @optionselected="selectCohorts"
        >
          <mc-option v-for="cohort in cohortNames" :key="cohort" :value="cohort">
            {{ cohort }}
          </mc-option>
        </mc-multi-select>
        <span class="gantt-phase-filter__count" aria-live="polite">
          {{ selectedCohortValues.length }} of {{ cohortNames.length }} cohorts selected
        </span>
      </div>
      <section class="gantt-panel">
        <div class="panel-head">
          <div>
            <h2>{{ fieldLabels.migrationKeySteps }}</h2>
            <p>
              {{
                !editMode
                  ? 'View mode — start an edit session to change Plan bars.'
                  : isDirty
                    ? 'Unsaved changes — first Plan save is free; later Plan updates need a comment on Save.'
                    : savedAt
                      ? `Saved plan · last update ${savedAtLabel}`
                      : 'Empty Plan: set freely. Updating a saved Plan asks for a comment when you Save.'
              }}
            </p>
          </div>
          <div class="panel-actions">
            <mc-tag
              appearance="neutral"
              fit="small"
              :label="`${displayedTasks.length} steps · ${weeks.length} weeks`"
            />
            <mc-button
              appearance="neutral"
              variant="outlined"
              fit="small"
              :label="refreshing ? 'Refreshing…' : 'Refresh status'"
              icon="mi-arrow-clockwise"
              :disabled="saving || loading || refreshing"
              @click="refreshPhaseStatus"
            />
            <mc-button
              appearance="neutral"
              variant="outlined"
              fit="small"
              label="Reset template"
              :disabled="saving || loading || !editMode || !resourcesReady"
              @click="resetToTemplate"
            />
            <mc-button
              appearance="primary"
              variant="filled"
              fit="small"
              label="Save"
              :disabled="saving || loading || !editMode || !resourcesReady"
              @click="saveGantt"
            />
          </div>
        </div>

        <ProjectGanttChart
          v-if="!loading"
          :editable="editMode && resourcesReady"
          :weeks="weeks"
          :tasks="displayedTasks"
          :bar-types="barTypes"
          :field-labels="fieldLabels"
          :today-week="todayWeek"
          @update-task="onUpdateTask"
          @duplicate-task="onDuplicateTask"
          @remove-task="onRemoveTask"
          @view-comments="onViewComments"
        />

        <aside v-for="note in notes" :key="note.title" class="gantt-notes">
          <h3>{{ note.title }}</h3>
          <ul>
            <li v-for="item in note.items" :key="item">{{ item }}</li>
          </ul>
        </aside>
      </section>

      <mc-dialog
        :open="resultDialogOpen"
        :heading="resultDialogHeading"
        dimension="small"
        showclosebutton
        @closing="closeResultDialog"
      >
        <div
          class="result-dialog"
          :class="resultDialogIsError ? 'result-dialog--error' : 'result-dialog--success'"
        >
          <div class="result-dialog__badge" aria-hidden="true">
            <mc-icon
              :icon="resultDialogIsError ? 'mi-times' : 'mi-check-circle'"
              size="28"
            />
          </div>
          <p class="result-dialog__eyebrow">
            {{ resultDialogIsError ? 'Something went wrong' : 'All set' }}
          </p>
          <p class="result-dialog__message">{{ resultDialogMessage }}</p>
        </div>
        <div slot="footer" class="result-dialog-footer">
          <mc-button
            type="button"
            appearance="primary"
            variant="filled"
            fit="medium"
            :label="resultDialogIsError ? 'Close' : 'Done'"
            @click="closeResultDialog"
          />
        </div>
      </mc-dialog>

      <mc-dialog
        :open="historyDialogOpen"
        :heading="historyDialogHeading"
        dimension="large"
        showclosebutton
        @closing="closeHistoryDialog"
      >
        <div class="history-dialog">
          <div class="history-dialog__hero">
            <div class="history-dialog__hero-main">
              <p class="history-dialog__eyebrow">Project Phases</p>
              <h3 class="history-dialog__title">{{ historyDialogTaskName || 'Stage' }}</h3>
              <p class="history-dialog__subtitle">
                Append-only Plan change log · oldest to newest ·
                {{ historyDialogComments.length }}
                {{ historyDialogComments.length === 1 ? 'entry' : 'entries' }}
              </p>
            </div>
            <div class="history-dialog__metrics">
              <div class="history-dialog__metric">
                <span>Current Plan</span>
                <strong>{{ formatPlanLabel(historyDialogCurrentPlan) }}</strong>
              </div>
            </div>
          </div>

          <p v-if="!historyDialogComments.length" class="history-dialog__empty">
            No Plan comments on this stage yet. The first Plan save does not require a comment;
            later updates will.
          </p>

          <ol v-else class="history-dialog__timeline">
            <li
              v-for="(entry, index) in historyDialogComments"
              :key="entry.id || `${entry.at}-${entry.text}-${index}`"
              class="history-dialog__item"
            >
              <div class="history-dialog__rail" aria-hidden="true">
                <span class="history-dialog__dot">{{ index + 1 }}</span>
              </div>
              <article class="history-dialog__panel">
                <header class="history-dialog__panel-head">
                  <span class="history-dialog__badge">Update {{ index + 1 }}</span>
                  <time class="history-dialog__when" :datetime="entry.at || undefined">
                    {{ formatCommentDateTime(entry.at) }}
                  </time>
                </header>
                <p v-if="entry.updatedBy" class="history-dialog__by">
                  Updated by <strong>{{ entry.updatedBy }}</strong>
                </p>
                <div class="history-dialog__range-row">
                  <div class="history-dialog__chip">
                    <span>From</span>
                    <strong>{{ formatPlanLabel(entry.fromPlan) }}</strong>
                  </div>
                  <span class="history-dialog__arrow" aria-hidden="true">→</span>
                  <div class="history-dialog__chip history-dialog__chip--to">
                    <span>To</span>
                    <strong>{{ formatPlanLabel(entry.toPlan) }}</strong>
                  </div>
                </div>
                <blockquote class="history-dialog__quote">
                  <p>{{ entry.text }}</p>
                </blockquote>
              </article>
            </li>
          </ol>

          <div class="history-dialog__footer">
            <mc-button
              type="button"
              appearance="primary"
              variant="filled"
              fit="medium"
              label="Close"
              @click="closeHistoryDialog"
            />
          </div>
        </div>
      </mc-dialog>

      <mc-dialog
        :open="reasonDialogOpen"
        heading="Comment for Plan update"
        dimension="small"
        showclosebutton
        @closing="cancelReasonDialog"
      >
        <div class="reason-dialog">
          <p class="reason-dialog__lead">
            <template v-if="pendingPlanChanges.length > 1">
              {{ reasonStepIndex + 1 }} of {{ pendingPlanChanges.length }} —
            </template>
            Plan for <strong>{{ currentPendingPlanChange?.taskName || 'this stage' }}</strong> was
            already saved. Add a comment before saving this update. Earlier comments stay on this
            stage.
          </p>
          <p v-if="currentPendingPlanChange" class="reason-dialog__range">
            {{ formatPlanLabel(currentPendingPlanChange.fromPlan) }}
            →
            {{ formatPlanLabel(currentPendingPlanChange.toPlan) }}
          </p>
          <div
            v-if="currentStageCommentHistory.length"
            class="reason-dialog__history"
          >
            <p class="reason-dialog__history-title">Previous comments</p>
            <ul class="reason-dialog__history-list">
              <li
                v-for="entry in currentStageCommentHistory"
                :key="entry.id || `${entry.at}-${entry.text}`"
              >
                <span class="reason-dialog__history-meta">
                  {{ formatCommentHistoryMeta(entry) }}
                </span>
                <span>{{ entry.text }}</span>
              </li>
            </ul>
          </div>
          <label class="reason-dialog__field">
            <span>Comment</span>
            <textarea
              v-model="reasonText"
              class="reason-dialog__input"
              rows="4"
              maxlength="500"
              :disabled="!editMode || saving"
              placeholder="Why is this Plan timeline being updated?"
            />
          </label>
          <p v-if="reasonError" class="reason-dialog__error">{{ reasonError }}</p>
          <div class="reason-dialog__actions">
            <mc-button
              type="button"
              appearance="neutral"
              variant="outlined"
              fit="medium"
              label="Cancel"
              @click="cancelReasonDialog"
            />
            <mc-button
              type="button"
              appearance="primary"
              variant="filled"
              fit="medium"
              :label="reasonStepIndex + 1 < pendingPlanChanges.length ? 'Next' : 'Save'"
              :disabled="!editMode || saving"
              @click="confirmReasonDialog"
            />
          </div>
        </div>
      </mc-dialog>
    </template>
  </PageShell>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'
import PageShell from '../components/PageShell.vue'
import ProjectEditSessionBar from '../components/ProjectEditSessionBar.vue'
import { useArtefactEditSession } from '../composables/useArtefactEditSession.js'
import { useUnsavedChanges } from '../composables/useUnsavedChanges.js'
import { useTopbarNotice } from '../composables/useTopbarNotice.js'
import ProjectGanttChart from '../components/ProjectGanttChart.vue'
import {
  projectGanttFixture,
  buildProjectGanttWeeks,
  projectGanttBarTypes
} from '../data/projectGanttFixture.js'
import { getCurrentUserEmail } from '../auth/azureAuth.js'
import '@maersk-global/mds-components-core/mc-multi-select'
import '@maersk-global/mds-components-core/mc-option'
import '@maersk-global/mds-components-core/mc-notification'
import '@maersk-global/mds-components-core/mc-tag'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-dialog'
import '@maersk-global/mds-components-core/mc-icon'

const cloneRange = (range) => {
  if (!range || typeof range !== 'object') return null
  const startWeek = Number(range.startWeek)
  const endWeek = Number(range.endWeek)
  if (!Number.isFinite(startWeek) || !Number.isFinite(endWeek)) return null
  return { startWeek, endWeek }
}

const hasPlanData = (plan) => Boolean(cloneRange(plan))

const makeCommentId = () =>
  `c-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`

const currentUpdaterLabel = () => {
  const email = String(getCurrentUserEmail() || '').trim()
  return email || 'unknown'
}

const cloneComments = (comments) => {
  if (!Array.isArray(comments)) return []
  return comments
    .map((entry) => {
      if (!entry || typeof entry !== 'object') return null
      const text = String(entry.text || '').trim()
      if (!text) return null
      const id = entry.id != null && String(entry.id).trim() ? String(entry.id).trim() : null
      const updatedBy = String(entry.updatedBy || entry.updated_by || '').trim() || null
      return {
        id,
        at: entry.at ? String(entry.at) : new Date().toISOString(),
        text,
        updatedBy,
        fromPlan: cloneRange(entry.fromPlan),
        toPlan: cloneRange(entry.toPlan)
      }
    })
    .filter(Boolean)
}

const cloneTasks = (rows) =>
  rows.map((task) => ({
    id: task.id,
    name: task.name,
    lifecycleStage:
      task.lifecycleStage ||
      projectGanttFixture.tasks.find((templateTask) => templateTask.id === task.id)
        ?.lifecycleStage ||
      'initiate',
    plan: cloneRange(task.plan),
    actual: cloneRange(task.actual),
    actualStatus: task.actualStatus ?? null,
    phaseTracked: task.phaseTracked === true,
    phaseStatus: task.phaseStatus ?? null,
    phaseNeedsReview: task.phaseNeedsReview === true,
    phaseOpenItems: task.phaseOpenItems ?? 0,
    cohortTracked: task.cohortTracked === true,
    cohortName: task.cohortName ?? null,
    comments: cloneComments(task.comments)
  }))

const makeTaskId = (name) => {
  const base =
    String(name || 'stage')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 40) || 'stage'
  return `${base}-${Date.now().toString(36)}`
}

/**
 * Plain JSON payload for PUT.
 * Optional draftCommentsByTaskId appends new Plan-change comments for this save only
 * (history on each task is kept; server also merges append-only).
 */
const serializeTasksForSave = (rows, draftCommentsByTaskId = {}) =>
  (rows || []).map((task) => {
    const taskId = String(task.id || '').trim()
    const rawDraft = draftCommentsByTaskId[taskId]
    const draftList = !rawDraft ? [] : Array.isArray(rawDraft) ? rawDraft : [rawDraft]
    return {
      id: taskId,
      name: String(task.name || '').trim(),
      lifecycleStage: task.lifecycleStage,
      plan: cloneRange(task.plan),
      actual: cloneRange(task.actual),
      comments: [...cloneComments(task.comments), ...cloneComments(draftList)]
    }
  })

const route = useRoute()
const project = ref(null)
const loadError = ref('')
const loading = ref(true)
const refreshError = ref('')
const saving = ref(false)
const refreshing = ref(false)
const resultDialogOpen = ref(false)
const resultDialogHeading = ref('Saved')
const resultDialogMessage = ref('')
const resultDialogIsError = ref(false)
const savedAt = ref(null)
const isDirty = ref(false)
const reasonDialogOpen = ref(false)
const reasonText = ref('')
const reasonError = ref('')
const pendingPlanChanges = ref([])
const reasonStepIndex = ref(0)
/** Draft comments collected at Save-time (applied only in PUT payload until success). */
const draftCommentsByTaskId = ref({})
const historyDialogOpen = ref(false)
const historyDialogTaskName = ref('')
const historyDialogComments = ref([])
const historyDialogCurrentPlan = ref(null)
const lastSavedTasks = ref([])
const fieldLabels = projectGanttFixture.fieldLabels
const weeks = ref(buildProjectGanttWeeks())
const barTypes = ref([...projectGanttBarTypes])
const notes = projectGanttFixture.notes
const todayWeek = projectGanttFixture.todayWeek
const tasks = ref(cloneTasks(projectGanttFixture.tasks))
const templateTasks = ref(cloneTasks(projectGanttFixture.tasks))
const resourcesReady = ref(false)
useTopbarNotice(computed(() => {
  if (route.query.from !== 'toll-gates' || loading.value || loadError.value || resourcesReady.value) return null
  return {
    heading: 'Gantt needs attention',
    blockersHeading: 'Resources are not complete and locked',
    blockers: [{
      key: 'resources',
      message: 'Complete and confirm Resources to initialize cohort rows. Until then, only fixed phase rows are shown and Gantt editing is disabled.',
      to: `/migration-dashboard/${route.params.id}/resources?from=toll-gates&project=${route.params.id}`,
      linkLabel: 'Open Resources',
    }],
  }
}))
const cohortNames = ref([])
const selectedCohorts = ref(null)
const selectedCohortValues = computed(() => selectedCohorts.value ?? cohortNames.value)
const updateCohortOptions = (values) => {
  const nextNames = Array.isArray(values)
    ? [...new Set(values.map((name) => String(name || '').trim()).filter(Boolean))]
    : []
  const previousNames = cohortNames.value
  const previousSelection = selectedCohorts.value
  const wasAllSelected = previousSelection === null ||
    (previousNames.length === 0 && previousSelection.length === 0) ||
    (previousNames.length > 0 && previousNames.every((name) => previousSelection.includes(name)))
  cohortNames.value = nextNames
  selectedCohorts.value = wasAllSelected
    ? [...nextNames]
    : previousSelection.filter((name) => nextNames.includes(name))
}
const displayedTasks = computed(() => {
  const selected = selectedCohorts.value === null ? null : new Set(selectedCohorts.value)
  // Keep the plan's own lifecycle marker in saved data, not in its task grid.
  return tasks.value.filter((task) =>
    task.id !== 'phase-gantt' && (
      !selected || !task.cohortTracked || task.lifecycleStage === 'initiate' ||
      selected.has(task.cohortName)
    )
  )
})

function selectCohorts(event) {
  const selected = Array.isArray(event?.detail)
    ? event.detail
    : Array.isArray(event?.detail?.value)
      ? event.detail.value
      : []
  const selectedNames = selected
    .map((option) => typeof option === 'string' ? option : option?.value)
    .filter((name) => typeof name === 'string' && cohortNames.value.includes(name))
  selectedCohorts.value = [...new Set(selectedNames)]
}

const currentPendingPlanChange = computed(
  () => pendingPlanChanges.value[reasonStepIndex.value] || null
)

const currentStageCommentHistory = computed(() => {
  const pending = currentPendingPlanChange.value
  if (!pending?.taskId) return []
  const task = tasks.value.find((row) => row.id === pending.taskId)
  return cloneComments(task?.comments)
})

const historyDialogHeading = computed(() => 'Plan comment history')

const backTo = computed(() =>
  route.query.from === 'toll-gates'
    ? `/toll-gates?project=${route.query.project || route.params.id}`
    : `/migration-dashboard/${route.params.id}`
)
const backLabel = computed(() =>
  route.query.from === 'toll-gates' ? 'Back to toll gates' : 'Back to project'
)

const pageTitle = computed(() =>
  project.value?.projectName ? `Gantt — ${project.value.projectName}` : 'Project Gantt'
)

const pageSubtitle = computed(() => {
  if (project.value) {
    const start = weeks.value?.[0]?.calendarWeek
    return start
      ? `${project.value.migrationRequestId} — Calendar weeks start at ${start} (intake week + 1).`
      : `${project.value.migrationRequestId} — edit Project Phases Plan bars for this project.`
  }
  return 'Edit Project Phases Plan bars for this project.'
})

const savedAtLabel = computed(() => {
  if (!savedAt.value) return ''
  try {
    return new Date(savedAt.value).toLocaleString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit'
    })
  } catch {
    return savedAt.value
  }
})

const applyGanttPayload = (data, projectData = null) => {
  resourcesReady.value = data?.resources_ready === true
  updateCohortOptions(data?.cohort_names)

  const nextTasks = Array.isArray(data?.tasks) ? data.tasks : []
  const nextTemplate = Array.isArray(data?.template_tasks)
    ? data.template_tasks
    : projectGanttFixture.tasks
  const initialTasks = cloneTasks(nextTasks.length ? nextTasks : projectGanttFixture.tasks)
  tasks.value = initialTasks
  templateTasks.value = cloneTasks(nextTemplate)

  if (Array.isArray(data?.weeks) && data.weeks.length) {
    weeks.value = data.weeks.map((week, index) => ({
      index: week.index ?? index + 1,
      timelineWeek: week.timelineWeek || `wk${String(index + 1).padStart(2, '0')}`,
      calendarWeek: week.calendarWeek || '',
      calendarWeekNumber: week.calendarWeekNumber,
      calendarYear: week.calendarYear
    }))
  } else {
    const createdAt =
      data?.intake_created_at || projectData?.createdAt || project.value?.createdAt || null
    weeks.value = buildProjectGanttWeeks(createdAt || undefined)
  }

  barTypes.value = Array.isArray(data?.barTypes) && data.barTypes.length
    ? data.barTypes
    : [...projectGanttBarTypes]

  savedAt.value = data?.updated_at || null
  lastSavedTasks.value = cloneTasks(tasks.value)
}

const rangesEqual = (a, b) =>
  a?.startWeek === b?.startWeek && a?.endWeek === b?.endWeek

const formatPlanLabel = (range) => {
  if (!range) return 'none'
  return `wk${String(range.startWeek).padStart(2, '0')}–wk${String(range.endWeek).padStart(2, '0')}`
}

const formatCommentHistoryMeta = (entry) => {
  const when = formatCommentDateTime(entry?.at)
  const by = entry?.updatedBy ? String(entry.updatedBy).trim() : ''
  const range =
    entry?.fromPlan || entry?.toPlan
      ? `${formatPlanLabel(entry.fromPlan)} → ${formatPlanLabel(entry.toPlan)}`
      : ''
  const parts = []
  if (when !== 'Unknown time') parts.push(when)
  if (by) parts.push(`by ${by}`)
  if (range) parts.push(range)
  return parts.join(' · ') || 'Previous'
}

const formatCommentDateTime = (iso) => {
  if (!iso) return 'Unknown time'
  try {
    const date = new Date(iso)
    if (Number.isNaN(date.getTime())) return String(iso)
    // Always English — project UI is en-US only.
    return date.toLocaleString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false
    })
  } catch {
    return String(iso)
  }
}

const applyTaskUpdate = (payload) => {
  if (!editMode.value) return
  const { id } = payload || {}
  if (!id) return
  const index = tasks.value.findIndex((task) => task.id === id)
  if (index < 0) return
  const current = tasks.value[index]

  let nextName = current.name
  let nextLifecycleStage = current.lifecycleStage
  const taskStructureLocked = current.phaseTracked || current.cohortTracked
  const hasName =
    !taskStructureLocked && Object.prototype.hasOwnProperty.call(payload, 'name')
  if (hasName) {
    nextName = String(payload.name ?? '')
  }
  const hasLifecycleStage =
    !taskStructureLocked && Object.prototype.hasOwnProperty.call(payload, 'lifecycleStage')
  if (hasLifecycleStage) {
    nextLifecycleStage = String(payload.lifecycleStage || '')
  }

  let nextPlan = current.plan
  if (payload.plan && typeof payload.plan === 'object') {
    nextPlan = cloneRange(payload.plan) || current.plan
  } else if (
    Number.isFinite(Number(payload.startWeek)) &&
    Number.isFinite(Number(payload.endWeek))
  ) {
    nextPlan =
      cloneRange({
        startWeek: payload.startWeek,
        endWeek: payload.endWeek
      }) || current.plan
  }

  const nameChanged = hasName && nextName !== current.name
  const lifecycleStageChanged =
    hasLifecycleStage && nextLifecycleStage !== current.lifecycleStage
  const planChanged = !rangesEqual(current.plan, nextPlan)

  if (!nameChanged && !lifecycleStageChanged && !planChanged) return

  let nextActual = current.actual
  let nextActualStatus = current.actualStatus

  if (planChanged && current.actual && nextPlan) {
    nextActualStatus =
      current.actual.endWeek <= nextPlan.endWeek ? 'on_time' : 'late'
  }

  const next = [...tasks.value]
  next[index] = {
    ...current,
    name: nextName,
    lifecycleStage: nextLifecycleStage,
    plan: nextPlan,
    actual: nextActual,
    actualStatus: nextActualStatus
  }
  tasks.value = next
  isDirty.value = true
}

const onUpdateTask = (payload) => {
  applyTaskUpdate(payload)
}

/** Compare current Plans vs last saved: updates of already-saved Plans need a comment. */
const getPlanChangesRequiringReason = () => {
  const baselineById = new Map(lastSavedTasks.value.map((task) => [task.id, task]))
  const changes = []
  for (const task of tasks.value) {
    const saved = baselineById.get(task.id)
    const fromPlan = saved ? cloneRange(saved.plan) : null
    const toPlan = cloneRange(task.plan)
    if (!hasPlanData(fromPlan)) continue
    if (rangesEqual(fromPlan, toPlan)) continue
    changes.push({
      taskId: task.id,
      taskName: task.name,
      fromPlan,
      toPlan
    })
  }
  return changes
}

const draftCoversPlanChanges = (changes) => {
  if (!changes.length) return true
  const drafts = draftCommentsByTaskId.value || {}
  return changes.every((change) => {
    const entry = drafts[change.taskId]
    if (!entry?.text) return false
    return (
      rangesEqual(entry.fromPlan, change.fromPlan) &&
      rangesEqual(entry.toPlan, change.toPlan)
    )
  })
}

const resetReasonDialog = ({ clearDrafts = false } = {}) => {
  reasonDialogOpen.value = false
  reasonText.value = ''
  reasonError.value = ''
  pendingPlanChanges.value = []
  reasonStepIndex.value = 0
  if (clearDrafts) draftCommentsByTaskId.value = {}
}

const cancelReasonDialog = () => {
  // Keep typed drafts so a later Save can resume; discard only the open wizard.
  resetReasonDialog({ clearDrafts: false })
}

const confirmReasonDialog = async () => {
  if (!editMode.value) return
  const reason = String(reasonText.value || '').trim()
  if (!reason) {
    reasonError.value = 'Please enter a comment for this Plan update.'
    return
  }
  const pending = currentPendingPlanChange.value
  if (!pending?.taskId) {
    resetReasonDialog({ clearDrafts: true })
    return
  }

  draftCommentsByTaskId.value = {
    ...draftCommentsByTaskId.value,
    [pending.taskId]: {
      id: makeCommentId(),
      at: new Date().toISOString(),
      text: reason,
      updatedBy: currentUpdaterLabel(),
      fromPlan: cloneRange(pending.fromPlan),
      toPlan: cloneRange(pending.toPlan)
    }
  }

  const nextIndex = reasonStepIndex.value + 1
  if (nextIndex < pendingPlanChanges.value.length) {
    reasonStepIndex.value = nextIndex
    const nextChange = pendingPlanChanges.value[nextIndex]
    const existingDraft = draftCommentsByTaskId.value[nextChange?.taskId]
    reasonText.value =
      existingDraft &&
      rangesEqual(existingDraft.fromPlan, nextChange.fromPlan) &&
      rangesEqual(existingDraft.toPlan, nextChange.toPlan)
        ? existingDraft.text
        : ''
    reasonError.value = ''
    return
  }

  resetReasonDialog({ clearDrafts: false })
  await persistGantt()
}

const onDuplicateTask = ({ id } = {}) => {
  if (!id || !editMode.value) return
  const index = tasks.value.findIndex((task) => task.id === id)
  if (index < 0) return
  const source = tasks.value[index]
  if (source.phaseTracked || source.cohortTracked) return
  const duplicated = {
    id: makeTaskId(source.name),
    name: source.name,
    lifecycleStage: source.lifecycleStage,
    plan: null,
    actual: null,
    actualStatus: null,
    comments: []
  }
  const next = [...tasks.value]
  next.splice(index + 1, 0, duplicated)
  tasks.value = next
  isDirty.value = true
}

const onViewComments = ({ id } = {}) => {
  if (!id) return
  const task = tasks.value.find((row) => row.id === id)
  if (!task) return
  historyDialogTaskName.value = task.name || 'Stage'
  historyDialogComments.value = cloneComments(task.comments)
  historyDialogCurrentPlan.value = cloneRange(task.plan)
  historyDialogOpen.value = true
}

const closeHistoryDialog = () => {
  historyDialogOpen.value = false
  historyDialogTaskName.value = ''
  historyDialogComments.value = []
  historyDialogCurrentPlan.value = null
}

const onRemoveTask = ({ id } = {}) => {
  if (!id || !editMode.value) return
  if (tasks.value.length <= 1) return
  const task = tasks.value.find((row) => row.id === id)
  if (task?.phaseTracked || task?.cohortTracked) return
  tasks.value = tasks.value.filter((task) => task.id !== id)
  isDirty.value = true
}

const resetToTemplate = () => {
  if (!editMode.value) return
  tasks.value = cloneTasks(templateTasks.value.length ? templateTasks.value : projectGanttFixture.tasks)
  isDirty.value = true
}

const openResultDialog = ({ heading, message, isError = false }) => {
  resultDialogHeading.value = heading
  resultDialogMessage.value = message
  resultDialogIsError.value = isError
  resultDialogOpen.value = true
}

const closeResultDialog = () => {
  resultDialogOpen.value = false
}

const loadAll = async () => {
  const projectId = route.params.id
  loading.value = true
  loadError.value = ''
  refreshError.value = ''
  resultDialogOpen.value = false
  resetReasonDialog({ clearDrafts: true })
  closeHistoryDialog()
  project.value = null
  isDirty.value = false
  resourcesReady.value = false
  cohortNames.value = []
  selectedCohorts.value = null
  tasks.value = cloneTasks(projectGanttFixture.tasks)
  templateTasks.value = cloneTasks(projectGanttFixture.tasks)
  barTypes.value = [...projectGanttBarTypes]
  savedAt.value = null
  lastSavedTasks.value = []

  try {
    const [projectRes, ganttRes] = await Promise.all([
      axios.get(`/api/migration-dashboard/projects/${projectId}/`),
      axios.get(`/api/migration-dashboard/projects/${projectId}/gantt/`)
    ])
    if (projectId !== route.params.id) return false
    project.value = projectRes.data
    applyGanttPayload(ganttRes.data || {}, projectRes.data)
    return true
  } catch (error) {
    if (projectId === route.params.id) {
      loadError.value = error?.response?.data?.error ?? 'Unable to load this project Gantt. Please try again.'
    }
    return false
  } finally {
    if (projectId === route.params.id) loading.value = false
  }
}

const refreshPhaseStatus = async () => {
  if (
    loading.value ||
    saving.value ||
    refreshing.value ||
    !route.params.id
  ) return
  const projectId = route.params.id
  refreshing.value = true
  try {
    const { data } = await axios.get(
      `/api/migration-dashboard/projects/${projectId}/gantt/`
    )
    if (projectId !== route.params.id) return
    if (isDirty.value) {
      const currentById = new Map(tasks.value.map((task) => [task.id, task]))
      const latestTasks = cloneTasks(Array.isArray(data?.tasks) ? data.tasks : [])
      const latestIds = new Set(latestTasks.map((task) => task.id))
      tasks.value = latestTasks.map((latest) => {
        const current = currentById.get(latest.id)
        return current
          ? { ...latest, plan: cloneRange(current.plan), comments: cloneComments(current.comments) }
          : latest
      })
      draftCommentsByTaskId.value = Object.fromEntries(
        Object.entries(draftCommentsByTaskId.value).filter(([id]) => latestIds.has(id))
      )
      if (Array.isArray(data?.template_tasks)) {
        templateTasks.value = cloneTasks(data.template_tasks)
      }
      resourcesReady.value = data?.resources_ready === true
      savedAt.value = data?.updated_at || savedAt.value
      updateCohortOptions(data?.cohort_names)
    } else {
      applyGanttPayload(data || {}, project.value)
    }
    refreshError.value = ''
  } catch (error) {
    if (projectId === route.params.id) {
      refreshError.value =
        error?.response?.data?.error ?? 'Unable to refresh current phase statuses.'
    }
  } finally {
    refreshing.value = false
  }
}

const persistGantt = async () => {
  if (saving.value || loading.value || !editMode.value) return
  saving.value = true
  try {
    const payload = {
      tasks: serializeTasksForSave(tasks.value, draftCommentsByTaskId.value)
    }
    const { data } = await session.write('put',
      `/api/migration-dashboard/projects/${route.params.id}/gantt/`,
      payload
    )
    applyGanttPayload(data || {})
    draftCommentsByTaskId.value = {}
    isDirty.value = false
    openResultDialog({
      heading: 'Saved',
      message: `Gantt saved (${tasks.value.length} stages). Refresh will keep your changes.`,
      isError: false
    })
  } catch (error) {
    openResultDialog({
      heading: 'Save failed',
      message: error?.response?.data?.error ?? 'Unable to save Gantt. Please try again.',
      isError: true
    })
  } finally {
    saving.value = false
  }
}

const openCommentDialogForChanges = (changes) => {
  pendingPlanChanges.value = changes
  reasonStepIndex.value = 0
  const first = changes[0]
  const existingDraft = draftCommentsByTaskId.value[first?.taskId]
  reasonText.value =
    existingDraft &&
    rangesEqual(existingDraft.fromPlan, first.fromPlan) &&
    rangesEqual(existingDraft.toPlan, first.toPlan)
      ? existingDraft.text
      : ''
  reasonError.value = ''
  reasonDialogOpen.value = true
}

const saveGantt = async () => {
  if (!resourcesReady.value || !editMode.value || saving.value || loading.value || reasonDialogOpen.value) return

  const changes = getPlanChangesRequiringReason()
  if (changes.length) {
    if (draftCoversPlanChanges(changes)) {
      await persistGantt()
      return
    }
    openCommentDialogForChanges(changes)
    return
  }

  draftCommentsByTaskId.value = {}
  await persistGantt()
}

const pending = computed(() => loading.value || saving.value || refreshing.value)
useUnsavedChanges(isDirty, pending)
const session = useArtefactEditSession('gantt', { reload: loadAll, dirty: isDirty, pending, eligible: () => resourcesReady.value })
const editMode = computed(() => session.canEdit.value && resourcesReady.value)
onMounted(loadAll)
watch(() => route.params.id, loadAll)
</script>
<style scoped>
.gantt-page-shell {
  font-family: var(--mds_brand_typography_text_font-family, 'Maersk Text'), Arial, sans-serif;
}

.gantt-page-shell :deep(button),
.gantt-page-shell :deep(input),
.gantt-page-shell :deep(select),
.gantt-page-shell :deep(textarea),
.gantt-page-shell :deep(table) {
  font-family: inherit;
}

.gantt-page-shell.page-shell--full-width :deep(.page-content) {
  padding-top: 14px;
}

.gantt-phase-filter {
  display: flex;
  flex-direction: column;
  gap: 6px;
  width: min(390px, 100%);
  margin-bottom: 12px;
}

.gantt-phase-filter__count {
  color: #5a6b7c;
  font-size: 0.75rem;
}

.gantt-resource-link {
  margin: -4px 0 12px;
  font-size: 0.9rem;
}

.gantt-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 4px 2px 2px;
}

.panel-head h2 {
  margin: 0 0 6px;
  font-size: 1.2rem;
  color: #0f172a;
  font-family: 'Maersk Headline', 'Maersk Text', sans-serif;
  letter-spacing: -0.02em;
  font-weight: 700;
}

.panel-head p {
  margin: 0;
  color: #64748b;
  font-size: 0.9rem;
  line-height: 1.45;
  max-width: 56rem;
}

.panel-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}

.gantt-notes {
  border: 1px solid #e2e8f0;
  border-radius: 14px;
  background: linear-gradient(180deg, #ffffff 0%, #f8fafc 100%);
  padding: 16px 18px;
  box-shadow: 0 10px 30px rgba(15, 23, 42, 0.05);
}

.gantt-notes h3 {
  margin: 0 0 8px;
  font-size: 0.95rem;
  color: #0f172a;
  font-family: 'Maersk Headline', 'Maersk Text', sans-serif;
  letter-spacing: -0.01em;
}

.gantt-notes ul {
  margin: 0;
  padding-left: 1.1rem;
  color: #64748b;
  font-size: 0.88rem;
  line-height: 1.55;
}

.gantt-notes li + li {
  margin-top: 4px;
}

.result-dialog {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
  margin: 2px 0 4px;
  padding: 16px 16px 14px;
  border-radius: 14px;
  border: 1px solid transparent;
  animation: result-dialog-in 220ms ease-out;
}

.result-dialog--success {
  background: linear-gradient(165deg, #f0fdf6 0%, #ecfdf5 48%, #f8fafc 100%);
  border-color: #bbf7d0;
}

.result-dialog--error {
  background: linear-gradient(165deg, #fff1f2 0%, #fef2f2 48%, #f8fafc 100%);
  border-color: #fecaca;
}

.result-dialog__badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  margin-bottom: 2px;
  border-radius: 50%;
  box-shadow: 0 8px 18px rgba(15, 23, 42, 0.08);
}

.result-dialog--success .result-dialog__badge {
  color: #047857;
  background: #d1fae5;
}

.result-dialog--error .result-dialog__badge {
  color: #b91c1c;
  background: #fee2e2;
}

.result-dialog__eyebrow {
  margin: 0;
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: #64748b;
}

.result-dialog--success .result-dialog__eyebrow {
  color: #047857;
}

.result-dialog--error .result-dialog__eyebrow {
  color: #b91c1c;
}

.result-dialog__message {
  margin: 0;
  color: #334155;
  font-size: 0.95rem;
  line-height: 1.55;
  max-width: 28rem;
}

.result-dialog-footer {
  display: flex;
  justify-content: flex-end;
}

.reason-dialog {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 4px 2px 8px;
}

.reason-dialog__lead {
  color: #334155;
  font-size: 14px;
  line-height: 1.5;
  margin: 0;
}

.reason-dialog__range {
  color: #0070c0;
  font-size: 13px;
  font-weight: 600;
  margin: 0;
}

.reason-dialog__history {
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #f8fafc;
  max-height: 140px;
  overflow: auto;
  padding: 8px 10px;
}

.reason-dialog__history-title {
  margin: 0 0 6px;
  color: #64748b;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.reason-dialog__history-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  list-style: none;
  margin: 0;
  padding: 0;
}

.reason-dialog__history-list li {
  color: #334155;
  font-size: 12px;
  line-height: 1.4;
}

.reason-dialog__history-meta {
  display: block;
  color: #64748b;
  font-size: 11px;
  font-weight: 600;
  margin-bottom: 2px;
}

.reason-dialog__field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  color: #475569;
}

.reason-dialog__input {
  border: 1px solid rgba(15, 23, 42, 0.16);
  border-radius: 8px;
  color: #0f172a;
  font: inherit;
  font-size: 13px;
  font-weight: 500;
  line-height: 1.45;
  min-height: 96px;
  padding: 10px 12px;
  resize: vertical;
  width: 100%;
}

.reason-dialog__input:focus {
  border-color: #0070c0;
  box-shadow: 0 0 0 2px rgba(0, 112, 192, 0.15);
  outline: none;
}

.reason-dialog__error {
  color: #b91c1c;
  font-size: 12px;
  margin: 0;
}

.reason-dialog__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 4px;
  padding-top: 4px;
}

.history-dialog {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: min(760px, 100%);
  padding: 2px 2px 6px;
}

.history-dialog__hero {
  align-items: stretch;
  background:
    linear-gradient(135deg, rgba(66, 176, 213, 0.12), rgba(0, 112, 192, 0.08)),
    #f8fafc;
  border: 1px solid rgba(148, 163, 184, 0.35);
  border-radius: 14px;
  display: flex;
  gap: 16px;
  justify-content: space-between;
  padding: 16px 18px;
}

.history-dialog__hero-main {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.history-dialog__eyebrow {
  color: #0284c7;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.06em;
  margin: 0;
  text-transform: uppercase;
}

.history-dialog__title {
  color: #0f172a;
  font-size: 1.25rem;
  font-weight: 700;
  line-height: 1.25;
  margin: 0;
}

.history-dialog__subtitle {
  color: #64748b;
  font-size: 12.5px;
  line-height: 1.45;
  margin: 2px 0 0;
}

.history-dialog__metrics {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 168px;
}

.history-dialog__metric {
  background: rgba(255, 255, 255, 0.88);
  border: 1px solid rgba(148, 163, 184, 0.28);
  border-radius: 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 10px;
}

.history-dialog__metric span {
  color: #64748b;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}

.history-dialog__metric strong {
  color: #0f172a;
  font-size: 13px;
  font-weight: 700;
}

.history-dialog__empty {
  background: #f8fafc;
  border: 1px dashed #cbd5e1;
  border-radius: 12px;
  color: #64748b;
  font-size: 13px;
  line-height: 1.5;
  margin: 0;
  padding: 18px;
}

.history-dialog__timeline {
  display: flex;
  flex-direction: column;
  gap: 0;
  list-style: none;
  margin: 0;
  max-height: min(54vh, 520px);
  overflow: auto;
  padding: 4px 4px 8px 0;
}

.history-dialog__item {
  display: grid;
  gap: 12px;
  grid-template-columns: 28px minmax(0, 1fr);
  padding-bottom: 14px;
  position: relative;
}

.history-dialog__item:last-child {
  padding-bottom: 2px;
}

.history-dialog__rail {
  display: flex;
  justify-content: center;
  position: relative;
}

.history-dialog__rail::before {
  background: linear-gradient(#bae6fd, #e2e8f0);
  bottom: -14px;
  content: '';
  position: absolute;
  top: 28px;
  width: 2px;
}

.history-dialog__item:last-child .history-dialog__rail::before {
  display: none;
}

.history-dialog__dot {
  align-items: center;
  background: #0070c0;
  border: 2px solid #e0f2fe;
  border-radius: 999px;
  box-shadow: 0 0 0 3px rgba(0, 112, 192, 0.12);
  color: #fff;
  display: inline-flex;
  font-size: 11px;
  font-weight: 700;
  height: 26px;
  justify-content: center;
  position: relative;
  width: 26px;
  z-index: 1;
}

.history-dialog__panel {
  background: #fff;
  border: 1px solid rgba(148, 163, 184, 0.32);
  border-radius: 14px;
  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.04);
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px 16px;
}

.history-dialog__panel-head {
  align-items: center;
  display: flex;
  gap: 10px;
  justify-content: space-between;
}

.history-dialog__badge {
  background: rgba(0, 112, 192, 0.1);
  border-radius: 999px;
  color: #0369a1;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.02em;
  padding: 4px 10px;
}

.history-dialog__when {
  color: #64748b;
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.history-dialog__by {
  color: #475569;
  font-size: 12px;
  line-height: 1.4;
  margin: -2px 0 0;
}

.history-dialog__by strong {
  color: #0f172a;
  font-weight: 650;
}

.history-dialog__range-row {
  align-items: center;
  display: grid;
  gap: 10px;
  grid-template-columns: 1fr auto 1fr;
}

.history-dialog__chip {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 10px 12px;
}

.history-dialog__chip--to {
  background: linear-gradient(180deg, #eff6ff, #f8fbff);
  border-color: #bfdbfe;
}

.history-dialog__chip span {
  color: #64748b;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}

.history-dialog__chip strong {
  color: #0f172a;
  font-size: 14px;
  font-weight: 700;
}

.history-dialog__arrow {
  color: #0070c0;
  font-size: 18px;
  font-weight: 700;
  line-height: 1;
}

.history-dialog__quote {
  background: #f8fafc;
  border-left: 3px solid #42b0d5;
  border-radius: 0 10px 10px 0;
  margin: 0;
  padding: 10px 12px;
}

.history-dialog__quote p {
  color: #1e293b;
  font-size: 14px;
  line-height: 1.55;
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.history-dialog__footer {
  display: flex;
  justify-content: flex-end;
  padding-top: 2px;
}

@media (max-width: 720px) {
  .history-dialog__hero {
    flex-direction: column;
  }

  .history-dialog__metrics {
    flex-direction: row;
    min-width: 0;
  }

  .history-dialog__metric {
    flex: 1;
  }

  .history-dialog__range-row {
    grid-template-columns: 1fr;
  }

  .history-dialog__arrow {
    justify-self: center;
    transform: rotate(90deg);
  }
}

@keyframes result-dialog-in {
  from {
    opacity: 0;
    transform: translateY(6px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
</style>
