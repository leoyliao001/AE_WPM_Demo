<template>
  <PageShell title="Project Charter" subtitle="Assembled from existing project artefacts. Only vision, deliverable notes and additional success criteria are maintained here."
    :back-to="backTo" :back-label="fromAdmin ? 'Back to Admin' : 'Back to Toll Gates'" back-link-to-topbar full-width>
    <p v-if="loading" class="charter-state">Loading Project Charter...</p>
    <p v-if="error" class="charter-error" role="alert">{{ error }}</p>
    <p v-if="success" class="charter-success" role="status">{{ success }}</p>
    <template v-if="charter && !loading">
      <header class="charter-toolbar">
        <div>
          <strong>{{ charter.projectName }}</strong>
          <span class="charter-badge">{{ charter.locked ? 'LOCKED' : 'DRAFT' }} v0.{{ charter.revision }}</span>
          <span v-if="charter.locked && charter.sourceUpdated" class="charter-review">Needs review</span>
          <p>{{ charter.migrationRequestId }} · Phase: Initiate · {{ charter.updatedAt ? `Last saved ${formatDate(charter.updatedAt)}` : 'Not yet saved' }}</p>
        </div>
        <div class="compact-actions">
          <ProjectEditSessionBar :session="session" inline />
          <mc-button appearance="neutral" variant="outlined" fit="small" label="Reload latest" :disabled="busy" @click="reload" />
          <mc-button v-if="charter.canEdit" appearance="neutral" variant="outlined" fit="small" label="Save draft" :disabled="busy || !leaseCanEdit" @click="save('save')" />
          <mc-button v-if="charter.canSubmit" appearance="primary" fit="small" label="Complete Artefact" :disabled="busy || !leaseCanEdit" @click="submit" />
          <mc-button v-if="charter.canUnlock" appearance="neutral" variant="outlined" fit="small" label="Unlock" :disabled="busy || !leaseCanEdit" @click="openUnlockDialog" />
        </div>
      </header>
      <aside class="charter-warning" aria-label="Draft storage information">
        <strong>{{ charter.locked ? 'Locked snapshot' : charter.saved ? 'Draft saved in the database.' : 'This project has no saved Charter draft yet.' }}</strong>
        <p v-if="charter.locked">This page shows the submitted snapshot. Unlock to review current source data and make changes.</p>
        <p v-else>Save draft stores vision wording, phase notes and additional success criteria. Changes are not saved automatically. Read-only sections show current source data.</p>
        <RouterLink to="/project-attributes" class="charter-storage-link">Find saved drafts in Admin &gt; Project Charters (requires Project Charter access)</RouterLink>
      </aside>
      <section class="charter-panel" aria-labelledby="charter-leadership">
        <div class="charter-section-head">
          <h2 id="charter-leadership"><span class="charter-number">1</span>Leadership</h2>
          <RouterLink :to="sourceLink('stakeholder-registration')" class="charter-source">From Stakeholder Registration · locked people</RouterLink>
        </div>
        <div class="charter-leadership">
          <div v-for="role in charter.sources.leadership" :key="role.role">
            <h3>{{ role.label }}</h3>
            <template v-if="role.people.length"><p v-for="person in role.people" :key="person.email" :title="person.email">{{ person.name }}</p></template>
            <p v-else class="charter-missing">Not assigned / not locked</p>
          </div>
        </div>
      </section>

      <section class="charter-panel" aria-labelledby="charter-vision">
        <div class="charter-section-head">
          <h2 id="charter-vision"><span class="charter-number">2</span>Desired outcome / vision</h2>
          <span class="charter-source charter-source--editable">Charter-owned · auto-drafted</span>
          <div class="charter-actions">
            <button v-if="charter.canEdit" type="button" :disabled="busy || !leaseCanEdit" @click="regenerate">Regenerate draft</button>
            <button v-if="charter.canEdit" type="button" :disabled="busy || !leaseCanEdit" @click="editingVision = !editingVision">{{ editingVision ? 'Done editing' : 'Edit' }}</button>
          </div>
        </div>
        <textarea v-if="editingVision" v-model="vision" rows="4" maxlength="10000" aria-label="Desired outcome / vision" :disabled="busy || !leaseCanEdit" />
        <p v-else class="charter-vision">{{ vision || 'No vision wording saved.' }}</p>
      </section>

      <section class="charter-panel" aria-labelledby="charter-facts">
        <div class="charter-section-head">
          <h2 id="charter-facts"><span class="charter-number">3</span>Key facts</h2>
          <span class="charter-source">From Intake + Scope + Business Case · read-only</span>
        </div>
        <div class="charter-facts">
          <div v-for="fact in charter.sources.facts" :key="fact.label" class="charter-fact">
            <h3>{{ fact.label }}</h3>
            <strong :class="{ 'charter-missing': fact.value === null || fact.value === '' }">{{ fact.value === null || fact.value === '' ? 'Source not provided' : fact.value }}</strong>
            <small>{{ fact.source }}</small>
          </div>
        </div>
      </section>

      <section class="charter-panel" aria-labelledby="charter-scope">
        <div class="charter-section-head">
          <h2 id="charter-scope"><span class="charter-number">4</span>Scope</h2>
          <RouterLink :to="sourceLink('scope-statement')" class="charter-source">Proposed scope from Intake · assumptions from Scope Statement</RouterLink>
        </div>
        <div class="charter-columns">
          <div><h3>Proposed scope</h3><p class="charter-preserve">{{ charter.sources.scope.inScope || 'Source not provided. Complete Migration Intake.' }}</p></div>
          <div><h3>Assumptions</h3><p class="charter-preserve">{{ charter.sources.scope.assumptions || 'Source not provided. Maintain assumptions in Scope Statement.' }}</p></div>
        </div>
      </section>

      <section class="charter-panel" aria-labelledby="charter-deliverables">
        <div class="charter-section-head">
          <h2 id="charter-deliverables"><span class="charter-number">5</span>Key deliverables by phase</h2>
          <RouterLink :to="sourceLink('gantt')" class="charter-source">Standard template · dates and task progress from Gantt</RouterLink>
        </div>
        <p class="charter-muted">Dates span the earliest planned start to latest planned end across the stage's Gantt milestones. Progress is rolled up from the whole stage and is not a formal tollgate approval outcome.</p>
        <div class="charter-table-scroll">
          <table>
            <thead><tr><th>Phase &gt; tollgate</th><th>Migration deliverables</th><th>Timeline</th><th>Task progress</th><th>Charter note (optional)</th></tr></thead>
            <tbody><tr v-for="item in charter.sources.deliverables" :key="item.id">
              <th scope="row">{{ item.phase }}</th><td>{{ item.description }}</td>
              <td>{{ item.timeline || 'Source not provided' }}</td>
              <td><span :class="`charter-status--${item.status}`">{{ statusLabels[item.status] }}</span></td>
              <td><textarea v-model="notes[item.id]" rows="2" maxlength="2000" :aria-label="`${item.phase} note`" :disabled="busy || !canEditContent" placeholder="Add note" /></td>
            </tr></tbody>
          </table>
        </div>
      </section>

      <div class="charter-columns charter-bottom">
        <section class="charter-panel" aria-labelledby="charter-risks">
          <div class="charter-section-head"><h2 id="charter-risks"><span class="charter-number">6</span>Risks &amp; dependencies</h2></div>
          <RouterLink :to="sourceLink('business-case')" class="charter-source">From Business Case · read-only</RouterLink>
          <h3>Risks</h3><p class="charter-preserve">{{ charter.sources.risks || 'Source not provided. Maintain risks in the online Business Case.' }}</p>
          <h3>Dependencies</h3><p class="charter-preserve">{{ charter.sources.dependencies || 'Source not provided. Maintain dependencies in the online Business Case.' }}</p>
        </section>
        <section class="charter-panel" aria-labelledby="charter-criteria">
          <div class="charter-section-head"><h2 id="charter-criteria"><span class="charter-number">7</span>Success criteria &amp; sign-off</h2></div>
          <span v-if="criteriaRequired" class="charter-source charter-tag--warn">Action required</span>
          <span v-else class="charter-source charter-source--editable">Automatic + additional</span>
          <div class="charter-criteria-group">
            <h3>Automatic</h3>
            <ul class="charter-auto"><li v-for="criterion in charter.sources.autoCriteria" :key="criterion">{{ criterion }}</li></ul>
            <p v-if="!charter.sources.autoCriteria.length" class="charter-muted">Automatic criteria will appear when final FTE is locked. Benefit and target-date criteria await structured source data.</p>
          </div>
          <div id="charter-additional" ref="additionalRef" class="charter-criteria-group" tabindex="-1">
            <div class="charter-criteria-head">
              <h3>Additional</h3>
              <span v-if="hasCriteria" class="charter-tag charter-tag--ok">✓ {{ criteriaCount }} added</span>
              <span v-else class="charter-tag charter-tag--warn">Required · 0 added</span>
            </div>
            <ul v-if="criteria.length" class="charter-additional-list">
              <li v-for="(criterion, index) in criteria" :key="index">
                <template v-if="canEditContent"><input v-model="criteria[index]" :aria-label="`Additional success criterion ${index + 1}`" maxlength="1000" :disabled="busy" /><button type="button" :disabled="busy" @click="criteria.splice(index, 1)">Remove</button></template>
                <template v-else>{{ criterion }}</template>
              </li>
            </ul>
            <div v-if="canEditContent" :class="['charter-add-row', { 'charter-empty-box': !criteria.length }]">
              <p v-if="!criteria.length">No additional criterion yet. Add at least one measurable criterion before Complete Artefact.</p>
              <div>
                <input v-model="newCriterion" maxlength="1000" aria-label="New additional success criterion" placeholder="e.g. Receiving team meets SLA for 2 consecutive months" :disabled="busy" @keydown.enter.prevent="addCriterion" />
                <button type="button" :disabled="busy || !newCriterion.trim()" @click="addCriterion">Add</button>
              </div>
            </div>
            <p v-else-if="!criteria.length" class="charter-empty-box">
              No additional criterion yet — select <strong>Edit</strong> to add at least one before Complete Artefact.
            </p>
          </div>
          <h3>Completeness checks</h3>
          <ul class="charter-checks"><li v-for="check in charter.sources.completeness" :key="check.source" :class="{ 'charter-missing': !check.complete }">
            {{ check.complete ? 'Ready: ' : 'Missing: ' }}<RouterLink :to="sourceLink(check.source)">{{ check.label }}</RouterLink>
          </li>
            <li :class="{ 'charter-missing': !hasCriteria }">{{ hasCriteria ? 'Ready: ' : 'Missing: ' }}<a href="#charter-additional" @click.prevent="focusAdditional">At least one additional success criterion</a></li>
          </ul>
          <h3>Sign-off roles · from Stakeholder Registration</h3>
          <ul><li v-for="role in charter.sources.signatories" :key="role.role">{{ roleLabels[role.role] }}: {{ role.people.map(person => person.name).join(', ') || 'Not assigned / not locked' }}</li></ul>
          <p class="charter-muted"><strong>Complete Artefact</strong> locks the Charter; it does not start a separate approval or sign-off.</p>
        </section>
      </div>
      <details class="charter-panel"><summary>Draft change history ({{ charter.auditLog.length }})</summary>
        <ul><li v-for="entry in charter.auditLog" :key="entry.revision">v0.{{ entry.revision }} · {{ entry.action }} · {{ entry.by }} · {{ formatDate(entry.at) }}<template v-if="entry.reason"> · Reason: {{ entry.reason }}</template></li></ul>
      </details>
    </template>
    <mc-dialog :open="showUnlock" heading="Unlock Project Charter?" dimension="small" showclosebutton @closing="cancelUnlock">
      <div class="charter-unlock-dialog">
        <p>Explain why this submitted Project Charter needs to be reopened. The reason will be recorded in the change history.</p>
        <mc-textarea label="Unlock reason" :value.prop="unlockReason" :disabled="busy || !leaseCanEdit" maxlength="2000" :rows="3" fit="medium" width="full-width" @input="unlockReason = $event.target.value" />
        <div class="charter-unlock-dialog__actions">
          <mc-button type="button" appearance="neutral" variant="outlined" label="Cancel" :disabled="busy" @click="cancelUnlock" />
          <mc-button type="button" appearance="primary" label="Confirm unlock" :disabled="busy || !leaseCanEdit || !unlockReason.trim()" @click="unlock" />
        </div>
      </div>
    </mc-dialog>
  </PageShell>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute } from 'vue-router'
import axios from 'axios'
import PageShell from '../components/PageShell.vue'
import ProjectEditSessionBar from '../components/ProjectEditSessionBar.vue'
import { useArtefactEditSession } from '../composables/useArtefactEditSession.js'
import { useTopbarNotice } from '../composables/useTopbarNotice.js'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-dialog'
import '@maersk-global/mds-components-core/mc-textarea'

const route = useRoute()
const charter = ref(null)
const loading = ref(true)
const busy = ref(false)
const error = ref('')
const success = ref('')
const vision = ref('')
const notes = ref({})
const criteria = ref([])
const newCriterion = ref('')
const criteriaCount = computed(() => criteria.value.filter(item => item.trim()).length)
const hasCriteria = computed(() => criteriaCount.value > 0)
const criteriaRequired = computed(() => charter.value && !charter.value.locked && !hasCriteria.value)
const additionalRef = ref(null)
function focusAdditional() {
  additionalRef.value?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  additionalRef.value?.focus({ preventScroll: true })
}
const unlockReason = ref('')
const showUnlock = ref(false)
const editingVision = ref(false)
const savedSnapshot = ref('')
const fromAdmin = computed(() => route.query.from === 'admin')
const backTo = computed(() => fromAdmin.value ? '/project-charters-database' : `/toll-gates?project=${route.params.id}`)
const endpoint = computed(() => `/api/migration-dashboard/projects/${route.params.id}/project-charter/`)
const statusLabels = { complete: 'Complete', in_progress: 'In progress', not_started: 'Not started' }
const roleLabels = { project_sponsor: 'Project Sponsor', elt: 'ELT Sponsor', area_functional_leader: 'Area Functional Leader', gsc_head_1: 'GSC Head-1' }
const snapshot = () => JSON.stringify([vision.value, notes.value, criteria.value])
const dirty = computed(() => charter.value && (snapshot() !== savedSnapshot.value || newCriterion.value.trim() || unlockReason.value.trim()))
const missingItems = computed(() => {
  if (!charter.value) return []
  const missing = charter.value.sources.completeness.filter(check => !check.complete).map(check => check.label)
  if (!vision.value.trim()) missing.push('Vision')
  if (!hasCriteria.value) missing.push('At least one additional success criterion')
  return missing
})
useTopbarNotice(computed(() => {
  if (!charter.value || loading.value) return null
  const blockers = !charter.value.locked && charter.value.saved && charter.value.canEdit
    ? missingItems.value.map(message => ({ key: message, message })) : []
  const warnings = charter.value.sourceUpdated ? [{
    key: 'source-updated',
    message: charter.value.locked
      ? 'Source data has changed. The submitted snapshot remains locked and needs review.'
      : 'Source data changed since the last save. Review the current data and save before submitting.',
  }] : []
  if (!blockers.length && !warnings.length) return null
  return {
    heading: 'Project Charter needs attention',
    blockersHeading: 'Before submitting',
    blockers,
    warnings,
  }
}))
const sourceLink = (page) => `/migration-dashboard/${route.params.id}/${page}?from=toll-gates&project=${route.params.id}`
const formatDate = (value) => new Date(value).toLocaleString()

function applyData(data) {
  charter.value = data
  vision.value = data.vision
  notes.value = { ...data.deliverableNotes }
  criteria.value = [...data.extraSuccessCriteria]
  editingVision.value = false
  savedSnapshot.value = snapshot()
}

function addCriterion() {
  const text = newCriterion.value.trim()
  if (!text) {
    error.value = 'Enter a success criterion before adding.'
    return
  }
  if (criteria.value.includes(text)) {
    error.value = 'This success criterion has already been added.'
    return
  }
  if (criteria.value.length >= 50) {
    error.value = 'At most 50 additional success criteria are allowed.'
    return
  }
  criteria.value.push(text)
  newCriterion.value = ''
  error.value = ''
}

async function save(action) {
  if (busy.value || !charter.value || (action === 'save' && !charter.value.canEdit) || (action === 'submit' && !charter.value.canSubmit)) return
  if (newCriterion.value.trim()) {
    error.value = 'Add the pending success criterion before saving.'
    return
  }
  busy.value = true
  error.value = ''
  success.value = ''
  try {
    const { data } = await session.write('post', `${endpoint.value}save/`, {
      action, revision: charter.value.revision, vision: vision.value,
      deliverableNotes: notes.value, extraSuccessCriteria: criteria.value,
      sourceVersion: charter.value.sourceVersion
    })
    applyData(data)
    success.value = action === 'submit' ? 'Project Charter submitted and locked.' : 'Draft saved.'
  } catch (failure) {
    const blockers = failure.response?.data?.blockers || []
    error.value = [failure.response?.data?.error || failure.message, ...blockers].join(' ')
  } finally {
    busy.value = false
  }
}

function regenerate() {
  if (!canEditContent.value || busy.value) return
  if (window.confirm('Replace the vision with a new draft from current sources? Save to keep the change.')) {
    vision.value = charter.value.sources.draftVision
    editingVision.value = true
  }
}

async function submit() {
  if (!leaseCanEdit.value || !charter.value?.canSubmit || busy.value) return
  if (missingItems.value.length) {
    error.value = `Complete the missing information: ${missingItems.value.join('; ')}.`
    return
  }
  if (!charter.value.saved || dirty.value) {
    error.value = 'Save your changes before submitting.'
    return
  }
  if (charter.value.sourceUpdated) {
    error.value = 'Review the changed sources and save before submitting.'
    return
  }
  await save('submit')
}

function cancelUnlock() {
  showUnlock.value = false
  unlockReason.value = ''
}

function openUnlockDialog() {
  if (!leaseCanEdit.value || !charter.value?.canUnlock || busy.value) return
  unlockReason.value = ''
  showUnlock.value = true
}

async function unlock() {
  if (!leaseCanEdit.value || !charter.value?.canUnlock || !unlockReason.value.trim() || busy.value) return
  busy.value = true
  error.value = ''
  success.value = ''
  try {
    const { data } = await session.write('post', `${endpoint.value}save/`, {
      action: 'unlock', revision: charter.value.revision, reason: unlockReason.value.trim(),
    })
    applyData(data)
    cancelUnlock()
    success.value = 'Project Charter unlocked. Review the current sources before resubmitting.'
  } catch (failure) {
    error.value = failure.response?.data?.error || failure.message
  } finally {
    busy.value = false
  }
}

function beforeUnload(event) {
  if (dirty.value) {
    event.preventDefault()
    event.returnValue = ''
  }
}
function reload() {
  if (!busy.value && (!dirty.value || window.confirm('Reload and discard unsaved Project Charter changes?'))) return loadData()
}
onBeforeRouteLeave(() => !busy.value && (!dirty.value || window.confirm('Leave without saving your Project Charter changes?')))
onBeforeRouteUpdate((to) => to.params.id === route.params.id || (!busy.value && (!dirty.value || window.confirm('Leave without saving your Project Charter changes?'))))
const session = useArtefactEditSession('project-charter', { reload: loadData, dirty, pending: computed(() => loading.value || busy.value) })
const leaseCanEdit = session.canEdit
const canEditContent = computed(() => leaseCanEdit.value && charter.value?.canEdit)
async function loadData() {
  const projectId = route.params.id
  loading.value = true
  charter.value = null
  error.value = ''
  success.value = ''
  newCriterion.value = ''
  cancelUnlock()
  editingVision.value = false
  try {
    const { data } = await axios.get(endpoint.value)
    if (route.params.id === projectId) applyData(data)
    return route.params.id === projectId
  } catch (failure) {
    if (route.params.id === projectId) error.value = failure.response?.data?.error || failure.message
    return false
  } finally {
    if (route.params.id === projectId) loading.value = false
  }
}
watch(() => route.params.id, loadData)
onMounted(() => {
  window.addEventListener('beforeunload', beforeUnload)
  loadData()
})
onBeforeUnmount(() => window.removeEventListener('beforeunload', beforeUnload))
</script>

<style scoped>
.charter-toolbar { align-items: center; display: flex; gap: 16px; justify-content: space-between; margin-bottom: 14px; }
.charter-review { color: #805b00; font-size: 12px; font-weight: 600; margin-left: 8px; }
.charter-toolbar p, .charter-muted, small { color: #718096; font-size: 12px; }
.charter-badge { background: #fff3df; border-radius: 20px; color: #9c6100; font-size: 11px; margin-left: 12px; padding: 5px 12px; }
.charter-panel { background: #fff; border: 1px solid #dfe7ef; border-radius: 7px; margin-bottom: 12px; padding: 16px; }
.charter-section-head { align-items: center; display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 12px; }
h2 { align-items: center; color: #18334e; display: flex; font-size: 16px; gap: 8px; margin: 0; }
h3 { color: #68778b; font-size: 11px; margin: 12px 0 7px; text-transform: uppercase; }
p, li { font-size: 13px; line-height: 1.5; overflow-wrap: anywhere; }
.charter-number { align-items: center; background: #f28a20; border-radius: 50%; color: #fff; display: inline-flex; height: 24px; justify-content: center; width: 24px; }
.charter-source { background: #f0f4f8; border-radius: 16px; color: #53677d; display: inline-block; font-size: 10px; padding: 5px 9px; }
.charter-source--editable { background: #e7f5eb; color: #237b3e; }
.charter-leadership, .charter-facts { display: grid; gap: 10px; grid-template-columns: repeat(6, minmax(0, 1fr)); }
.charter-leadership p { margin: 4px 0; }
.charter-fact { background: #f6f9fc; border: 1px solid #dfe7ef; border-radius: 6px; padding: 9px; }
.charter-fact h3 { margin-top: 0; }
.charter-fact strong, .charter-fact small { display: block; overflow-wrap: anywhere; }
.charter-fact strong { color: #143658; font-size: 14px; }
.charter-fact small { margin-top: 4px; }
.charter-columns { display: grid; gap: 12px; grid-template-columns: repeat(3, minmax(0, 1fr)); }
.charter-actions { display: flex; gap: 8px; margin-left: auto; }
button { background: #fff; border: 1px solid #c9d8e6; border-radius: 4px; color: #006fba; cursor: pointer; font-family: inherit; font-size: 12px; font-weight: 600; padding: 8px 14px; }
button:disabled { cursor: not-allowed; opacity: .6; }
textarea, input { border: 1px solid #cbd9e7; border-radius: 4px; box-sizing: border-box; color: #243a50; font: inherit; padding: 8px; width: 100%; }
textarea { resize: vertical; }
.charter-vision, .charter-preserve { white-space: pre-wrap; }
.charter-vision { border: 1px solid #e0e7ef; border-radius: 4px; margin: 0; padding: 12px; }
.charter-table-scroll { overflow-x: auto; }
table { border-collapse: collapse; font-size: 12px; width: 100%; }
thead { background: #103451; color: #fff; text-align: left; }
td, th { border: 1px solid #e0e7ef; padding: 9px; vertical-align: top; }
td:nth-child(2) { min-width: 250px; }
td:last-child { min-width: 180px; }
.charter-status--complete, .charter-success { color: #16763b; }
.charter-status--in_progress { color: #1263d8; }
.charter-status--not_started { color: #718096; }
.charter-missing, .charter-error { color: #be3030 !important; }
.charter-warning { background: #fff6dd; border: 1px solid #f3d288; padding: 12px; }
.charter-storage-link { color: #006bb8; font-size: 13px; font-weight: 600; }
.charter-criteria-group { margin-top: 12px; }
.charter-criteria-group:focus { outline: none; }
.charter-criteria-group h3 { margin: 0 0 6px; }
.charter-criteria-head { align-items: center; display: flex; gap: 8px; margin-bottom: 6px; }
.charter-criteria-head h3 { margin: 0; }
.charter-auto { color: #5a6b7b; }
.charter-tag { border-radius: 10px; font-size: 11px; font-weight: 600; padding: 2px 8px; }
.charter-tag--ok { background: #e6f4ea; color: #16763b; }
.charter-tag--warn { background: #fff4d6; border-radius: 10px; color: #8a5a00; font-weight: 600; }
.charter-additional-list { list-style: none; margin: 0 0 8px; padding: 0; }
.charter-additional-list li { align-items: center; display: flex; gap: 8px; margin-bottom: 6px; }
.charter-additional-list input { flex: 1; }
.charter-add-row > div { display: flex; gap: 8px; }
.charter-add-row input { flex: 1; }
.charter-empty-box { background: #fffbf0; border: 1px dashed #e0b450; border-radius: 4px; color: #5c4400; font-size: 13px; margin: 0; padding: 12px; }
.charter-empty-box p { margin: 0 0 8px; }
.charter-empty-chart { align-items: center; background: #f6f9fc; color: #718096; display: flex; font-size: 13px; line-height: 1.6; margin-top: 16px; min-height: 150px; padding: 18px; }
ul { padding-left: 18px; }
.charter-checks a { color: inherit; }
button:focus-visible, a:focus-visible, summary:focus-visible { outline: 2px solid #1263d8; outline-offset: 3px; }
@media (max-width: 1100px) { .charter-leadership, .charter-facts { grid-template-columns: repeat(3, minmax(0, 1fr)); } .charter-bottom { grid-template-columns: 1fr; } }
@media (max-width: 650px) { .charter-leadership, .charter-facts { grid-template-columns: repeat(2, minmax(0, 1fr)); } .charter-columns { grid-template-columns: 1fr; } .charter-toolbar { align-items: flex-start; flex-direction: column; } }
</style>
