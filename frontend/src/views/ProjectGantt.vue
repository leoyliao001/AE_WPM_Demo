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
    <template #header-extra>
      <div v-if="!loadError" class="gantt-header-actions compact-actions">
        <ProjectEditSessionBar :session="session" inline />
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
          label="Discard changes"
          :disabled="saving || loading || !editMode || !isDirty"
          @click="discardChanges"
        />
        <mc-button
          appearance="primary"
          variant="filled"
          fit="small"
          label="Save"
          :disabled="saving || loading || !editMode"
          @click="saveGantt"
        />
      </div>
    </template>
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
      heading="Unable to refresh milestone status"
      :body="refreshError"
    />

    <template v-if="!loadError">
      <mc-tab-bar
        class="gantt-tabs"
        fit="medium"
        :currentindex="activeTabIndex"
        @tabchange="activeTab = GANTT_TABS[$event.detail]?.id || 'gantt'"
      >
        <template v-for="tab in GANTT_TABS" :key="tab.id">
          <mc-tab slot="tab" :label="tab.label" :icon="tab.icon" />
          <div slot="panel" class="gantt-tabs__panel" />
        </template>
      </mc-tab-bar>
      <GanttRulesGuide v-if="activeTab === 'rules'" />
      <div v-show="activeTab === 'gantt'">
      <section class="gantt-panel">
        <GanttMilestoneChart
          v-if="!loading"
          :stages="displayStages"
          :weeks="weeks"
          :selected-cohorts="selectedCohorts"
          :selected-item-id="drawerOpen ? drawerItemId : ''"
          :editable="editMode && !saving"
          @open-item="openDrawer"
          @move-plan="onMovePlan"
          @view-comments="onViewComments"
        >
          <template #header>
            <div class="panel-head">
              <h2>Milestones by Stage</h2>
              <p>
                {{
                  !editMode
                    ? 'View mode — start an edit session to set Plan dates and Responsible Owners.'
                    : isDirty
                      ? 'Unsaved changes — first Plan save is free; later Plan updates need a comment on Save.'
                      : savedAt
                        ? `Saved plan · last update ${savedAtLabel}`
                        : 'Click a milestone or its Planned bar for details. In Edit mode, drag a Planned bar to shift it by whole weeks, or drag its edges to change the start / end week.'
                }}
              </p>
            </div>
          </template>
          <template #filters>
            <div v-if="cohortNames.length" class="gantt-phase-filter">
              <span class="gantt-phase-filter__label" aria-hidden="true">Project Phase</span>
              <mc-multi-select
                id="gantt-project-phase"
                label="Project Phase"
                hiddenlabel
                :value.prop="selectedCohortValues"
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
          </template>
        </GanttMilestoneChart>

        <aside class="gantt-notes">
          <h3>How milestones complete</h3>
          <p>
            Actual dates and Status come automatically from each artefact page's Complete / Submit / Lock action – never from entering data alone.
            <mc-button
              appearance="primary"
              variant="plain"
              fit="small"
              icon="mi-book-open"
              label="See all stage, artefact and milestone rules in Rules & Logic"
              @click="activeTab = 'rules'"
            />
          </p>
        </aside>
      </section>
      </div>

      <mc-drawer
        :open="drawerOpen"
        position="right"
        dimension="medium"
        @closing="closeDrawer"
      >
        <span slot="heading">{{ drawerItem?.milestoneName || 'Milestone' }}</span>
        <div v-if="drawerItem" class="milestone-drawer">
          <p class="milestone-drawer__path">
            {{ drawerItem.stageName }} · {{ drawerItem.artefactName }}
            <template v-if="drawerItem.cohort"> · {{ drawerItem.cohort }}</template>
            <template v-else> · Project level</template>
          </p>

          <div class="milestone-drawer__status">
            <span class="milestone-drawer__badge" :class="`milestone-drawer__badge--${drawerItem.status}`">
              {{ STATUS_LABELS[drawerItem.status] }}
            </span>
            <span v-if="drawerItem.completedAt">
              Actual {{ formatDateLabel(drawerItem.completedAt) }}
              <template v-if="drawerItem.completedBy"> · by {{ drawerItem.completedBy }}</template>
            </span>
          </div>
          <p class="milestone-drawer__hint">
            {{
              drawerItem.completionRule
                ? drawerItem.completionRule
                : drawerItem.completion === 'page'
                ? `Completed automatically when the ${drawerItem.artefactName} page is locked / confirmed.`
                : `Completed only by clicking Complete on the ${drawerItem.artefactName} page${drawerItem.cohort ? ' for this cohort' : ''}.`
            }}
            Actual dates are not edited here.
          </p>

          <fieldset class="milestone-drawer__group" :disabled="!editMode">
            <legend>Planned dates</legend>
            <div class="milestone-drawer__mode">
              <label><input v-model="drawerForm.mode" type="radio" value="date" /> Exact dates</label>
              <label><input v-model="drawerForm.mode" type="radio" value="week" /> Calendar week</label>
            </div>
            <div v-if="drawerForm.mode === 'date'" class="milestone-drawer__row">
              <label>
                <span>Planned Start</span>
                <input v-model="drawerForm.start" type="date" />
              </label>
              <label>
                <span>Planned End</span>
                <input v-model="drawerForm.end" type="date" :min="drawerForm.start || undefined" />
              </label>
            </div>
            <div v-else class="milestone-drawer__row">
              <label>
                <span>Start week</span>
                <select v-model="drawerForm.startWeek">
                  <option value="">Select week</option>
                  <option v-for="week in isoWeekOptions" :key="`s-${week.value}`" :value="week.value">{{ week.label }}</option>
                </select>
              </label>
              <label>
                <span>End week</span>
                <select v-model="drawerForm.endWeek">
                  <option value="">Select week</option>
                  <option v-for="week in isoWeekOptions" :key="`e-${week.value}`" :value="week.value">{{ week.label }}</option>
                </select>
              </label>
            </div>
            <p class="milestone-drawer__preview">Plan: {{ formatPlanLabel(drawerPlan) }}</p>
          </fieldset>

          <fieldset class="milestone-drawer__group" :disabled="!editMode">
            <legend>Responsible Owner</legend>
            <label class="milestone-drawer__full">
              <span>Search people by name or email (Stakeholder Registration first)</span>
              <input
                v-model="drawerForm.owner"
                type="text"
                placeholder="Search name or name@maersk.com"
                autocomplete="off"
                @input="onOwnerInput"
                @focus="ownerPickerOpen = true"
                @blur="ownerPickerOpen = false"
                @keydown.esc.stop="ownerPickerOpen = false"
              />
            </label>
            <div v-if="editMode && ownerPickerOpen && ownerQuery" class="owner-picker">
              <template v-if="ownerStakeholderMatches.length">
                <p class="owner-picker__label">Stakeholder Registration</p>
                <button
                  v-for="person in ownerStakeholderMatches"
                  :key="`s-${person.email}`"
                  type="button"
                  class="owner-picker__option"
                  @mousedown.prevent="selectOwner(person.email, person.name)"
                >
                  <strong>{{ person.name }}</strong>
                  <span>{{ person.email }}{{ person.title ? ` · ${person.title}` : '' }}</span>
                </button>
              </template>
              <template v-if="ownerQuery.length >= 2">
                <p class="owner-picker__label">People directory</p>
                <p v-if="ownerSearch.loading.value" class="owner-picker__status">Searching…</p>
                <p v-else-if="ownerSearch.error.value" class="owner-picker__status owner-picker__status--error">{{ ownerSearch.error.value }}</p>
                <p v-else-if="ownerSearch.searched.value && !ownerDirectoryMatches.length" class="owner-picker__status">No people found.</p>
                <button
                  v-for="person in ownerDirectoryMatches"
                  :key="`d-${person.id}`"
                  type="button"
                  class="owner-picker__option"
                  @mousedown.prevent="selectOwner(person.mail, person.displayName)"
                >
                  <strong>{{ person.displayName }}</strong>
                  <span>{{ person.mail }}</span>
                </button>
              </template>
              <p v-else-if="!ownerStakeholderMatches.length" class="owner-picker__status">Type at least 2 characters to search.</p>
            </div>
            <p v-if="drawerOwnerName" class="milestone-drawer__preview">{{ drawerOwnerName }}</p>
          </fieldset>

          <p v-if="drawerError" class="milestone-drawer__error">{{ drawerError }}</p>

          <div v-if="drawerItem.comments.length" class="milestone-drawer__comments">
            <button type="button" class="milestone-drawer__link" @click="onViewComments(drawerItemId)">
              View {{ drawerItem.comments.length }} Plan change comment{{ drawerItem.comments.length === 1 ? '' : 's' }}
            </button>
          </div>
        </div>
        <div slot="footer" class="milestone-drawer__footer">
          <mc-button appearance="neutral" variant="outlined" fit="medium" label="Close" @click="closeDrawer" />
          <mc-button
            v-if="editMode"
            appearance="neutral"
            variant="outlined"
            fit="medium"
            label="Clear Plan"
            @click="clearDrawerPlan"
          />
          <mc-button
            v-if="editMode"
            appearance="primary"
            fit="medium"
            label="Apply"
            @click="applyDrawer"
          />
        </div>
      </mc-drawer>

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
        heading="Plan comment history"
        dimension="large"
        showclosebutton
        @closing="closeHistoryDialog"
      >
        <div class="history-dialog">
          <div class="history-dialog__hero">
            <div class="history-dialog__hero-main">
              <p class="history-dialog__eyebrow">Milestone</p>
              <h3 class="history-dialog__title">{{ historyDialogTaskName || 'Milestone' }}</h3>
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
            No Plan comments on this milestone yet. The first Plan save does not require a comment;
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
            Plan for <strong>{{ currentPendingPlanChange?.taskName || 'this milestone' }}</strong> was
            already saved. Add a comment before saving this update. Earlier comments stay on this
            milestone.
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
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'
import PageShell from '../components/PageShell.vue'
import ProjectEditSessionBar from '../components/ProjectEditSessionBar.vue'
import GanttMilestoneChart from '../components/GanttMilestoneChart.vue'
import GanttRulesGuide from '../components/GanttRulesGuide.vue'
import { useArtefactEditSession } from '../composables/useArtefactEditSession.js'
import { useUnsavedChanges } from '../composables/useUnsavedChanges.js'
import { useDirectorySearch } from '../composables/useDirectorySearch.js'
import { useTopbarNotice } from '../composables/useTopbarNotice.js'
import { buildProjectGanttWeeks } from '../data/projectGanttFixture.js'
import { DATE_RE, DAY_MS, ganttWeekNumber, ganttWeekOf, isoWeekMonday, parseIso, weekBounds } from '../utils/ganttWeeks.js'
import { getCurrentUserEmail } from '../auth/azureAuth.js'
import '@maersk-global/mds-components-core/mc-multi-select'
import '@maersk-global/mds-components-core/mc-option'
import '@maersk-global/mds-components-core/mc-notification'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-dialog'
import '@maersk-global/mds-components-core/mc-drawer'
import '@maersk-global/mds-components-core/mc-icon'
import '@maersk-global/mds-components-core/mc-tab-bar'
import '@maersk-global/mds-components-core/mc-tab'

const STATUS_LABELS = {
  not_started: 'Not Started',
  in_progress: 'In Progress',
  completed: 'Completed'
}
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
const GANTT_TABS = [
  { id: 'gantt', label: 'Gantt', icon: 'mi-bars-horizontal' },
  { id: 'rules', label: 'Rules & Logic', icon: 'mi-book-open' },
]
const activeTab = ref('gantt')
const activeTabIndex = computed(() => Math.max(0, GANTT_TABS.findIndex((tab) => tab.id === activeTab.value)))

const clonePlan = (plan) =>
  plan && DATE_RE.test(plan.start || '') && DATE_RE.test(plan.end || '')
    ? { start: plan.start, end: plan.end }
    : null
const plansEqual = (a, b) => (a?.start || null) === (b?.start || null) && (a?.end || null) === (b?.end || null)
const cloneOwner = (owner) =>
  owner?.email ? { email: String(owner.email).toLowerCase(), name: owner.name || null } : null
const cloneComments = (comments) =>
  Array.isArray(comments)
    ? comments
        .filter((entry) => entry && String(entry.text || '').trim())
        .map((entry) => ({
          id: entry.id || null,
          at: entry.at || null,
          text: String(entry.text).trim(),
          updatedBy: entry.updatedBy || null,
          fromPlan: clonePlan(entry.fromPlan),
          toPlan: clonePlan(entry.toPlan)
        }))
    : []
const makeCommentId = () =>
  `c-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`
const currentUpdaterLabel = () => String(getCurrentUserEmail() || '').trim() || 'unknown'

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
/** Draft comments collected at Save-time (sent only in the PUT payload until success). */
const draftCommentsByTaskId = ref({})
const historyDialogOpen = ref(false)
const historyDialogTaskName = ref('')
const historyDialogComments = ref([])
const historyDialogCurrentPlan = ref(null)
const timelineWeeks = ref(buildProjectGanttWeeks())
const weeks = computed(() => timelineWeeks.value.map(week => ({
  ...week,
  calendarWeek: `Wk${String(ganttWeekNumber(week.calendarWeekNumber)).padStart(2, '0')}`
})))
const ganttCohortMode = ref('pending')
const tree = ref({ stages: [], ownerOptions: [] })
/** Editable Plan/Owner per milestone item id; savedItems is the last persisted copy. */
const items = ref({})
const savedItems = ref({})
const cohortNames = ref([])

useTopbarNotice(computed(() => {
  if (loading.value || loadError.value || !['pending', 'default'].includes(ganttCohortMode.value)) return null
  const usingDefault = ganttCohortMode.value === 'default'
  return {
    heading: usingDefault ? 'Gantt cohort planning' : 'Gantt needs attention',
    blockersHeading: usingDefault ? 'Using the default cohort' : 'No custom cohorts saved',
    blockers: [{
      key: 'resources-cohorts',
      message: usingDefault
        ? 'Plan the default cohort here, or create custom cohorts in Resources → Execution. New rows keep default owners and notes, but their dates start blank.'
        : 'Create a cohort and assign positions in Resources → Execution, then refresh Gantt. Project-level milestones are still available.',
      to: `/migration-dashboard/${route.params.id}/resources?from=toll-gates&project=${route.params.id}`,
      linkLabel: 'Open Resources',
    }],
  }
}))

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

/** Flat index of every leaf (project-level milestone or milestone cohort). */
const leafIndex = computed(() => {
  const index = {}
  for (const stage of tree.value.stages || []) {
    for (const artefact of stage.artefacts) {
      for (const milestone of artefact.milestones) {
        const leaves = milestone.cohortTracked ? milestone.cohorts : [milestone]
        for (const leaf of leaves) {
          index[leaf.id] = {
            ...leaf,
            stageName: stage.name,
            artefactName: artefact.name,
            milestoneName: milestone.name,
            completion: milestone.completion,
            completionRule: milestone.completionRule || '',
            cohort: leaf.cohort || ''
          }
        }
      }
    }
  }
  return index
})

const todayIso = () => new Date().toISOString().slice(0, 10)
const withEdits = (leaf) => {
  const edit = items.value[leaf.id] || {}
  const plan = clonePlan(edit.plan)
  return {
    ...leaf,
    plan,
    owner: cloneOwner(edit.owner),
    comments: cloneComments(edit.comments),
    late: Boolean(plan && leaf.completedAt && leaf.completedAt.slice(0, 10) > plan.end),
    overdue: Boolean(plan && !leaf.completedAt && todayIso() > plan.end)
  }
}
const displayStages = computed(() =>
  (tree.value.stages || []).map((stage) => ({
    ...stage,
    artefacts: stage.artefacts.map((artefact) => ({
      ...artefact,
      milestones: artefact.milestones.map((milestone) =>
        milestone.cohortTracked
          ? { ...milestone, cohorts: milestone.cohorts.map(withEdits) }
          : { ...milestone, ...withEdits(milestone) }
      )
    }))
  }))
)
const ownerOptions = computed(() => tree.value.ownerOptions || [])

const itemsFromTree = (stages) => {
  const next = {}
  for (const stage of stages || []) {
    for (const artefact of stage.artefacts) {
      for (const milestone of artefact.milestones) {
        for (const leaf of milestone.cohortTracked ? milestone.cohorts : [milestone]) {
          next[leaf.id] = {
            plan: clonePlan(leaf.plan),
            owner: cloneOwner(leaf.owner),
            comments: cloneComments(leaf.comments)
          }
        }
      }
    }
  }
  return next
}
const cloneItems = (source) =>
  Object.fromEntries(
    Object.entries(source).map(([id, item]) => [
      id,
      { plan: clonePlan(item.plan), owner: cloneOwner(item.owner), comments: cloneComments(item.comments) }
    ])
  )

const leafLabel = (id) => {
  const leaf = leafIndex.value[id]
  if (!leaf) return id
  return `${leaf.artefactName} · ${leaf.milestoneName}${leaf.cohort ? ` · ${leaf.cohort}` : ''}`
}

const currentPendingPlanChange = computed(
  () => pendingPlanChanges.value[reasonStepIndex.value] || null
)
const currentStageCommentHistory = computed(() => {
  const pending = currentPendingPlanChange.value
  return pending?.taskId ? cloneComments(items.value[pending.taskId]?.comments) : []
})

const backTo = computed(() => {
  if (route.query.from === 'health') return '/migration-dashboard?report=health'
  return `/toll-gates?project=${route.query.project || route.params.id}`
})
const backLabel = computed(() =>
  route.query.from === 'health' ? 'Back to Health' : 'Back to Toll Gates'
)
const pageTitle = computed(() =>
  project.value?.projectName ? `Gantt — ${project.value.projectName}` : 'Project Gantt'
)
const pageSubtitle = computed(() => {
  if (project.value) {
    const start = weeks.value?.[0]?.calendarWeek
    return start
      ? `${project.value.migrationRequestId} — Timeline starts at ${start} (intake week + 1).`
      : `${project.value.migrationRequestId} — plan milestones for this project.`
  }
  return 'Plan milestones for this project.'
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

const applyWeeks = (data, projectData) => {
  if (Array.isArray(data?.weeks) && data.weeks.length) {
    timelineWeeks.value = data.weeks.map((week, index) => ({
      index: week.index ?? index + 1,
      timelineWeek: week.timelineWeek || `wk${String(index + 1).padStart(2, '0')}`,
      calendarWeekNumber: week.calendarWeekNumber,
      calendarYear: week.calendarYear
    }))
  } else {
    const createdAt = data?.intake_created_at || projectData?.createdAt || project.value?.createdAt || null
    timelineWeeks.value = buildProjectGanttWeeks(createdAt || undefined)
  }
}

const applyGanttPayload = (data, projectData = null) => {
  ganttCohortMode.value = data?.cohort_mode ?? (data?.cohort_names?.length ? 'cohorts' : 'pending')
  updateCohortOptions(data?.cohort_names)
  tree.value = data?.milestoneTree || { stages: [], ownerOptions: [] }
  items.value = itemsFromTree(tree.value.stages)
  savedItems.value = cloneItems(items.value)
  applyWeeks(data, projectData)
  savedAt.value = data?.milestoneTree?.saved ? data?.updated_at || null : null
}

// --- Date / ISO week helpers ------------------------------------------------

const toIso = (date) => date.toISOString().slice(0, 10)
const isoWeekOptions = computed(() => {
  const first = weeks.value[0]
  if (!first?.calendarYear || !first?.calendarWeekNumber) return []
  const start = isoWeekMonday(first.calendarYear, first.calendarWeekNumber)
  // Allow planning beyond the visible timeline (about two years).
  const options = []
  let monday = start
  for (let index = 0; index < 104; index++) {
    const value = ganttWeekOf(toIso(monday))
    const bounds = weekBounds(value)
    options.push({
      value,
      label: `${value.replace('-W', ' · Wk')} (${parseIso(bounds.start).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', timeZone: 'UTC' })})`
    })
    monday = new Date(parseIso(bounds.end).getTime() + DAY_MS)
  }
  return options
})
const formatDateLabel = (value) => {
  const date = parseIso(value)
  return date
    ? date.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC' })
    : '—'
}
const formatPlanLabel = (plan) => {
  if (!plan?.start) return 'none'
  return `${formatDateLabel(plan.start)} – ${formatDateLabel(plan.end)} (${ganttWeekOf(plan.start).replace('-W', ' Wk')}–${ganttWeekOf(plan.end).replace('-W', ' Wk')})`
}

const formatCommentDateTime = (iso) => {
  if (!iso) return 'Unknown time'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return String(iso)
  return date.toLocaleString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false
  })
}
const formatCommentHistoryMeta = (entry) => {
  const parts = []
  const when = formatCommentDateTime(entry?.at)
  if (when !== 'Unknown time') parts.push(when)
  if (entry?.updatedBy) parts.push(`by ${entry.updatedBy}`)
  if (entry?.fromPlan || entry?.toPlan) {
    parts.push(`${formatPlanLabel(entry.fromPlan)} → ${formatPlanLabel(entry.toPlan)}`)
  }
  return parts.join(' · ') || 'Previous'
}

// --- Side drawer --------------------------------------------------------------

const drawerOpen = ref(false)
const drawerItemId = ref('')
const drawerError = ref('')
const drawerForm = reactive({ mode: 'date', start: '', end: '', startWeek: '', endWeek: '', owner: '' })
const drawerItem = computed(() => {
  const leaf = leafIndex.value[drawerItemId.value]
  return leaf ? { ...leaf, comments: cloneComments(items.value[leaf.id]?.comments) } : null
})
const drawerPlan = computed(() => {
  if (drawerForm.mode === 'week') {
    const start = weekBounds(drawerForm.startWeek)
    const end = weekBounds(drawerForm.endWeek)
    return start && end ? { start: start.start, end: end.end } : null
  }
  return DATE_RE.test(drawerForm.start) && DATE_RE.test(drawerForm.end)
    ? { start: drawerForm.start, end: drawerForm.end }
    : null
})
const ownerPickerOpen = ref(false)
const ownerPicked = ref({ email: '', name: '' })
const ownerQuery = computed(() => drawerForm.owner.trim())
const ownerStakeholderMatches = computed(() => {
  const query = ownerQuery.value.toLowerCase()
  if (!query) return []
  return ownerOptions.value
    .filter((person) => person.email.includes(query) || person.name.toLowerCase().includes(query))
    .slice(0, 8)
})
const ownerDirectoryMatches = computed(() => {
  const known = new Set(ownerStakeholderMatches.value.map((person) => person.email))
  return ownerSearch.results.value.filter((person) => !known.has(String(person.mail || '').toLowerCase()))
})
const onOwnerInput = () => {
  ownerPickerOpen.value = true
  ownerSearch.schedule(ownerQuery.value)
}
const selectOwner = (email, name) => {
  const normalized = String(email || '').trim().toLowerCase()
  drawerForm.owner = normalized
  ownerPicked.value = { email: normalized, name: String(name || '').trim() }
  ownerPickerOpen.value = false
  ownerSearch.reset()
}
const resolveOwnerName = (email) => {
  const person = ownerOptions.value.find((option) => option.email === email)
  if (person) return person.name
  if (ownerPicked.value.email === email && ownerPicked.value.name) return ownerPicked.value.name
  const current = items.value[drawerItemId.value]?.owner
  return current?.email === email ? current.name || null : null
}
const drawerOwnerName = computed(() => {
  const email = drawerForm.owner.trim().toLowerCase()
  const person = ownerOptions.value.find((option) => option.email === email)
  if (person) return `${person.name}${person.title ? ` · ${person.title}` : ''}`
  if (!email || !EMAIL_RE.test(email)) return ''
  const name = resolveOwnerName(email)
  return name ? `${name} · People directory` : 'Not found in Stakeholder Registration — saved as email only.'
})

const openDrawer = (itemId) => {
  if (!leafIndex.value[itemId]) return
  const item = items.value[itemId] || {}
  const plan = clonePlan(item.plan)
  drawerItemId.value = itemId
  drawerForm.mode = 'date'
  drawerForm.start = plan?.start || ''
  drawerForm.end = plan?.end || ''
  drawerForm.startWeek = plan ? ganttWeekOf(plan.start) : ''
  drawerForm.endWeek = plan ? ganttWeekOf(plan.end) : ''
  drawerForm.owner = item.owner?.email || ''
  ownerPicked.value = { email: '', name: '' }
  ownerPickerOpen.value = false
  ownerSearch.reset()
  drawerError.value = ''
  drawerOpen.value = true
}
const closeDrawer = () => {
  drawerOpen.value = false
  ownerPickerOpen.value = false
  ownerSearch.reset()
}
const clearDrawerPlan = () => {
  drawerForm.start = ''
  drawerForm.end = ''
  drawerForm.startWeek = ''
  drawerForm.endWeek = ''
}
const onMovePlan = ({ itemId, plan }) => {
  if (!editMode.value || saving.value || !leafIndex.value[itemId]) return
  const current = items.value[itemId]
  if (!current?.plan || plansEqual(current.plan, plan)) return
  items.value = { ...items.value, [itemId]: { ...current, plan } }
  isDirty.value = true
}
const applyDrawer = () => {
  if (!editMode.value || !drawerItemId.value) return
  const hasPlanInput = drawerForm.mode === 'week'
    ? drawerForm.startWeek || drawerForm.endWeek
    : drawerForm.start || drawerForm.end
  const plan = drawerPlan.value
  if (hasPlanInput && !plan) {
    drawerError.value = 'Select both a Planned Start and a Planned End.'
    return
  }
  if (plan && plan.end < plan.start) {
    drawerError.value = 'Planned End must be on or after Planned Start.'
    return
  }
  const email = drawerForm.owner.trim().toLowerCase()
  if (email && !EMAIL_RE.test(email)) {
    drawerError.value = 'Responsible Owner must be a valid email address.'
    return
  }
  const current = items.value[drawerItemId.value] || { comments: [] }
  const owner = email ? { email, name: resolveOwnerName(email) } : null
  if (plansEqual(current.plan, plan) && (current.owner?.email || '') === email
      && (current.owner?.name || null) === (owner?.name || null)) {
    closeDrawer()
    return
  }
  items.value = { ...items.value, [drawerItemId.value]: { ...current, plan, owner } }
  isDirty.value = true
  closeDrawer()
}

// --- Comments history ---------------------------------------------------------

const onViewComments = (itemId) => {
  if (!itemId) return
  historyDialogTaskName.value = leafLabel(itemId)
  historyDialogComments.value = cloneComments(items.value[itemId]?.comments)
  historyDialogCurrentPlan.value = clonePlan(items.value[itemId]?.plan)
  historyDialogOpen.value = true
}
const closeHistoryDialog = () => {
  historyDialogOpen.value = false
  historyDialogTaskName.value = ''
  historyDialogComments.value = []
  historyDialogCurrentPlan.value = null
}

// --- Save -----------------------------------------------------------------------

const getPlanChangesRequiringReason = () =>
  Object.entries(items.value)
    .map(([id, item]) => ({ id, fromPlan: clonePlan(savedItems.value[id]?.plan), toPlan: clonePlan(item.plan) }))
    .filter((change) => change.fromPlan && !plansEqual(change.fromPlan, change.toPlan))
    .map((change) => ({ taskId: change.id, taskName: leafLabel(change.id), fromPlan: change.fromPlan, toPlan: change.toPlan }))

const draftCoversPlanChanges = (changes) =>
  changes.every((change) => {
    const entry = draftCommentsByTaskId.value[change.taskId]
    return entry?.text && plansEqual(entry.fromPlan, change.fromPlan) && plansEqual(entry.toPlan, change.toPlan)
  })

const resetReasonDialog = ({ clearDrafts = false } = {}) => {
  reasonDialogOpen.value = false
  reasonText.value = ''
  reasonError.value = ''
  pendingPlanChanges.value = []
  reasonStepIndex.value = 0
  if (clearDrafts) draftCommentsByTaskId.value = {}
}
const cancelReasonDialog = () => resetReasonDialog({ clearDrafts: false })

const draftTextFor = (change) => {
  const draft = draftCommentsByTaskId.value[change?.taskId]
  return draft && plansEqual(draft.fromPlan, change.fromPlan) && plansEqual(draft.toPlan, change.toPlan)
    ? draft.text
    : ''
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
      fromPlan: clonePlan(pending.fromPlan),
      toPlan: clonePlan(pending.toPlan)
    }
  }
  const nextIndex = reasonStepIndex.value + 1
  if (nextIndex < pendingPlanChanges.value.length) {
    reasonStepIndex.value = nextIndex
    reasonText.value = draftTextFor(pendingPlanChanges.value[nextIndex])
    reasonError.value = ''
    return
  }
  resetReasonDialog({ clearDrafts: false })
  await persistGantt()
}

const discardChanges = () => {
  items.value = cloneItems(savedItems.value)
  draftCommentsByTaskId.value = {}
  isDirty.value = false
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
  closeDrawer()
  project.value = null
  isDirty.value = false
  ganttCohortMode.value = 'pending'
  cohortNames.value = []
  selectedCohorts.value = null
  tree.value = { stages: [], ownerOptions: [] }
  items.value = {}
  savedItems.value = {}
  savedAt.value = null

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
  if (loading.value || saving.value || refreshing.value || !route.params.id) return
  const projectId = route.params.id
  refreshing.value = true
  try {
    const { data } = await axios.get(`/api/migration-dashboard/projects/${projectId}/gantt/`)
    if (projectId !== route.params.id) return
    if (isDirty.value) {
      // Refresh statuses and Actual dates but keep unsaved Plan/Owner edits.
      const edits = items.value
      ganttCohortMode.value = data?.cohort_mode ?? (data?.cohort_names?.length ? 'cohorts' : 'pending')
      updateCohortOptions(data?.cohort_names)
      tree.value = data?.milestoneTree || tree.value
      const latest = itemsFromTree(tree.value.stages)
      items.value = Object.fromEntries(
        Object.entries(latest).map(([id, item]) => [id, edits[id] ? { ...item, plan: edits[id].plan, owner: edits[id].owner } : item])
      )
      savedItems.value = latest
      draftCommentsByTaskId.value = Object.fromEntries(
        Object.entries(draftCommentsByTaskId.value).filter(([id]) => id in latest)
      )
    } else {
      applyGanttPayload(data || {}, project.value)
    }
    refreshError.value = ''
  } catch (error) {
    if (projectId === route.params.id) {
      refreshError.value = error?.response?.data?.error ?? 'Unable to refresh milestone status.'
    }
  } finally {
    refreshing.value = false
  }
}

const persistGantt = async () => {
  if (saving.value || loading.value || !editMode.value) return
  saving.value = true
  try {
    const milestones = Object.fromEntries(
      Object.entries(items.value).map(([id, item]) => {
        const draft = draftCommentsByTaskId.value[id]
        return [id, {
          plan: clonePlan(item.plan),
          owner: cloneOwner(item.owner),
          comments: [...cloneComments(item.comments), ...(draft ? cloneComments([draft]) : [])]
        }]
      })
    )
    const { data } = await session.write('put',
      `/api/migration-dashboard/projects/${route.params.id}/gantt/`,
      { milestones }
    )
    applyGanttPayload(data || {})
    draftCommentsByTaskId.value = {}
    isDirty.value = false
    openResultDialog({
      heading: 'Saved',
      message: `Gantt saved (${Object.keys(items.value).length} milestones).`,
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

const saveGantt = async () => {
  if (!editMode.value || saving.value || loading.value || reasonDialogOpen.value) return
  const changes = getPlanChangesRequiringReason()
  if (changes.length && !draftCoversPlanChanges(changes)) {
    pendingPlanChanges.value = changes
    reasonStepIndex.value = 0
    reasonText.value = draftTextFor(changes[0])
    reasonError.value = ''
    reasonDialogOpen.value = true
    return
  }
  if (!changes.length) draftCommentsByTaskId.value = {}
  await persistGantt()
}

const pending = computed(() => loading.value || saving.value || refreshing.value)
useUnsavedChanges(isDirty, pending)
const session = useArtefactEditSession('gantt', { reload: loadAll, dirty: isDirty, pending })
const ownerSearch = useDirectorySearch(
  computed(() => `/api/migration-dashboard/projects/${encodeURIComponent(route.params.id)}/gantt/people/`),
  { headers: () => ({ 'X-Project-Edit-Token': session.token.value }) },
)
const editMode = session.canEdit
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

.gantt-page-shell :deep(.page-header) {
  position: relative;
}

.gantt-page-shell :deep(.header-main) {
  margin-bottom: 8px;
  padding-right: 520px;
}

.gantt-page-shell :deep(.page-main) {
  gap: 16px;
}

.gantt-header-actions {
  justify-content: flex-end;
  position: absolute;
  right: 0;
  top: 18px;
}

.gantt-phase-filter {
  display: flex;
  align-items: center;
  gap: 14px;
}

.gantt-phase-filter__label {
  color: #0f172a;
  font-size: 1rem;
  min-width: 88px;
}

.gantt-phase-filter mc-multi-select {
  width: min(390px, 100%);
}

.gantt-phase-filter__count {
  color: #5a6b7c;
  font-size: 0.75rem;
}

.gantt-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.panel-head {
  padding: 0 2px;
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
  justify-content: flex-end;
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

.gantt-notes p {
  margin: 0;
  color: #64748b;
  font-size: 0.88rem;
  line-height: 1.55;
}

.gantt-tabs {
  display: block;
  margin: 0;
}

.gantt-tabs__panel {
  display: none;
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
.milestone-drawer {
  display: flex;
  flex-direction: column;
  gap: 14px;
  font-size: 14px;
}

.milestone-drawer__path {
  margin: 0;
  color: #64748b;
  font-size: 13px;
}

.milestone-drawer__status {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  color: #334155;
}

.milestone-drawer__badge {
  padding: 2px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
}

.milestone-drawer__badge--not_started { background: #f1f5f9; color: #475569; }
.milestone-drawer__badge--in_progress { background: #fef3c7; color: #92400e; }
.milestone-drawer__badge--completed { background: #dcfce7; color: #166534; }

.milestone-drawer__hint {
  margin: 0;
  padding: 8px 10px;
  border-radius: 8px;
  background: #f8fafc;
  color: #475569;
  font-size: 12px;
}

.milestone-drawer__group {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
  padding: 12px;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
}

.milestone-drawer__group legend {
  padding: 0 4px;
  font-weight: 700;
}

.owner-picker {
  display: flex;
  flex-direction: column;
  max-height: 260px;
  overflow-y: auto;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #fff;
  box-shadow: 0 6px 16px rgba(15, 23, 42, 0.12);
}

.owner-picker__label {
  margin: 0;
  padding: 6px 10px 2px;
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  color: #64748b;
}

.owner-picker__status {
  margin: 0;
  padding: 6px 10px;
  font-size: 12px;
  color: #64748b;
}

.owner-picker__status--error {
  color: #b45309;
}

.owner-picker__option {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  padding: 6px 10px;
  border: 0;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.owner-picker__option:hover {
  background: #eff6ff;
}

.owner-picker__option span {
  font-size: 12px;
  color: #64748b;
}

.milestone-drawer__mode {
  display: flex;
  gap: 16px;
}

.milestone-drawer__row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.milestone-drawer__row label,
.milestone-drawer__full {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: #475569;
}

.milestone-drawer__row input,
.milestone-drawer__row select,
.milestone-drawer__full input {
  height: 36px;
  padding: 0 8px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  font: inherit;
  font-size: 14px;
  color: #0f172a;
}

.milestone-drawer__preview {
  margin: 0;
  color: #0b5fa5;
  font-size: 12px;
}

.milestone-drawer__error {
  margin: 0;
  color: #b91c1c;
  font-size: 13px;
}

.milestone-drawer__link {
  border: 0;
  background: none;
  padding: 0;
  color: #0077b8;
  font: inherit;
  cursor: pointer;
}

.milestone-drawer__footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>