<template>
  <header class="approval-header">
    <div class="toolbar">
      <div>
        <mc-tag appearance="info" fit="small" label="Project lifecycle · Initiate" />
        <h1 id="ac-detail-title">Approvals</h1>
        <p><strong>{{ row.title }}</strong> · {{ row.id }} · {{ row.type }}</p>
      </div>
      <div class="actions compact-actions">
        <ProjectEditSessionBar :session="session" inline />
        <mc-button appearance="neutral" variant="plain" label="Reload latest" :disabled="session.busy.value || !!mode" @click="canLeave() && reload()" />
        <router-link :to="`/migration-dashboard/${row.projectId}/business-case`">View Business Case</router-link>
      </div>
    </div>
    <div class="tracker" role="region" aria-label="Approval progress">
      <mc-step-indicator fit="large" orientation="horizontal" autolayoutdisabled>
        <mc-step-indicator-item v-for="(step, i) in tracker" :key="step.name"
          :state="step.done ? 'completed' : step.current ? 'current' : 'pending'">
          <span v-if="!step.done" slot="icon" aria-hidden="true">{{ i + 1 }}</span>
          <div class="tracker-label">
            <strong>{{ step.name }}</strong>
            <span>{{ step.done ? 'Completed' : step.current ? 'Pending' : 'Not started' }}</span>
          </div>
        </mc-step-indicator-item>
      </mc-step-indicator>
    </div>
  </header>

  <p v-if="syncError" role="alert">{{ syncError }}</p>
  <section class="work" aria-labelledby="next-action">
    <div class="toolbar">
      <div>
        <mc-tag :appearance="secured ? 'success' : row.businessCaseBlocked ? 'warning' : 'info'" fit="small"
          :label="secured ? 'Secured' : row.businessCaseBlocked ? 'Paused' : 'In progress'" />
        <h2 id="next-action">{{ heading }}</h2>
        <p>{{ message }}</p>
        <slot name="review" />
      </div>
      <div v-if="state.canRoute && (choose || lockedApproach)" class="approach">
        <div class="actions" role="radiogroup" aria-label="Approval approach">
          <label v-for="(label, key) in approaches" :key="key">
            <input type="radio" name="first" :value="key" :checked="selectedApproach === key"
              :disabled="!canChangeApproach || (!!first && first !== key)" @change="first = key">
            {{ label }}
          </label>
        </div>
        <div v-if="lockedApproach" class="actions">
          <p role="status">Approval approach confirmed.</p>
          <mc-button v-if="state.canCancelApproach" appearance="neutral" variant="outlined"
            label="Cancel approval approach" :disabled="readOnly" @click="confirmingCancellation = true" />
        </div>
        <div v-else class="actions">
          <label v-if="first === 'manual'">Approval evidence (max 5 MB)
            <input type="file" accept=".pdf,.msg,.eml,.jpg,.png,.docx" :disabled="readOnly" @change="file = $event.target.files[0]">
          </label>
          <mc-button appearance="primary" :label="approvalActionLabel"
            :disabled="!canConfirmApproach" @click="openApprovalConfirmation" />
          <mc-button v-if="first" appearance="neutral" variant="plain" label="Change selection"
            :disabled="!canChangeApproach" @click="clearApproach" />
        </div>
      </div>
      <div v-if="manual">
        <strong>Manual Email Approval</strong>
        <p>{{ manual.by }} · {{ new Date(manual.at).toLocaleString('en-GB') }}</p>
        <mc-button v-if="state.canRequest" variant="outlined" :label="`Download ${manual.filename}`" @click="downloadEvidence(manual)" />
      </div>
      <div v-if="isSuperAdmin || (pidReady && state.canUpdate)">
        <mc-button :disabled="!canUpdate" :appearance="existing ? 'primary' : 'neutral'" :variant="existing ? 'filled' : 'outlined'"
          label="Update PID" @click="openUpdate" />
        <p v-if="pid.rtm">RTM: {{ pid.rtm }}</p>
      </div>
    </div>
    <mc-dialog :open="updateOpen" heading="Update PID Numbers" dimension="large"
      :showclosebutton="!busy" hasfooterslot @closing="closeUpdate">
      <p v-if="session.error.value" role="alert">{{ session.error.value }}</p>
      <p v-else-if="session.canEdit.value" role="status">Editing · {{ Math.floor(session.remaining.value / 60) }}:{{ String(session.remaining.value % 60).padStart(2, '0') }} remaining</p>
      <p>{{ pid.request || row.id }} · {{ state.count }} FTEs</p>
      <mc-input class="rtm" :label="`RTM Request Number ${pid.request ? '(optional)' : '(required)'}`"
        placeholder="Enter RTM Request Number" maxlength="100" fit="medium" :value.prop="rtm" :disabled="readOnly"
        @input="rtm = $event.target.value.trim(); formDirty = true" />
      <div class="actions update-actions">
        <mc-button variant="outlined" appearance="neutral" label="Download Template" @click="templateCsv" />
        <mc-button variant="outlined" appearance="neutral" label="Upload Completed Template" :disabled="readOnly" @click="upload.click()" />
        <input ref="upload" hidden type="file" accept=".csv" @change="readTemplate">
      </div>
      <div class="positions">
        <table>
          <thead><tr><th scope="col">FTE</th><th scope="col">JL</th><th scope="col">PID Number</th></tr></thead>
          <tbody>
            <tr v-for="(level, index) in state.levels" :key="index">
              <td>{{ index + 1 }}</td><td>{{ level }}</td>
              <td>
                <mc-input hiddenlabel :label="`PID for FTE ${index + 1}`" placeholder="PID Number" maxlength="100" fit="small"
                  :value.prop="numbers[index]" :disabled="readOnly"
                  @input="numbers[index] = $event.target.value.trim(); formDirty = true" />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p>You can save partial updates. Every position needs a unique PID to secure Approvals.</p>
      <mc-notification v-if="error" appearance="error" :body="error" role="alert" />
      <mc-button slot="secondaryAction" appearance="neutral" variant="outlined" label="Cancel"
        :disabled="busy" @click="closeUpdate" />
      <mc-button slot="primaryAction" appearance="primary" label="Submit"
        :disabled="readOnly || (!pid.request && !rtm)" @click="save('update')" />
    </mc-dialog>
    <mc-dialog :open="confirmingApproach" :heading="`${approvalActionLabel}?`" dimension="small"
      :showclosebutton="!busy" hasfooterslot @closing="closeApprovalConfirmation">
      <p><strong>{{ approaches[first] }}</strong></p>
      <p>A confirmed approach can be cancelled by the Migration Manager or a Super Admin before a PID request or update. No email will be sent.</p>
      <mc-notification v-if="error || session.error.value" appearance="error" :body="error || session.error.value" role="alert" />
      <mc-button slot="secondaryAction" appearance="neutral" variant="outlined" label="Cancel"
        :disabled="busy" @click="closeApprovalConfirmation" />
      <mc-button slot="primaryAction" appearance="primary" :label="first === 'manual' ? 'Submit approval' : 'Confirm approach'"
        :disabled="!canConfirmApproach" @click="save('send')" />
    </mc-dialog>
    <mc-dialog :open="confirmingCancellation" heading="Cancel approval approach?" dimension="small"
      :showclosebutton="!busy" hasfooterslot @closing="closeCancellation">
      <p>Cancelling preserves the current final-review history and clears the final approvals. Select and confirm a new approach to restart final review.</p>
      <p>Existing PID drafts are retained. No email will be sent.</p>
      <mc-notification v-if="error || session.error.value" appearance="error" :body="error || session.error.value" role="alert" />
      <mc-button slot="secondaryAction" appearance="neutral" variant="outlined" label="Keep approach"
        :disabled="busy" @click="closeCancellation" />
      <mc-button slot="primaryAction" appearance="primary" label="Cancel approach"
        :disabled="!canCancelApproach" @click="save('cancel_approach')" />
    </mc-dialog>
    <details v-if="state.approachHistory?.length" class="approach-history">
      <summary>Cancelled approval approaches ({{ state.approachHistory.length }})</summary>
      <div v-for="(entry, index) in [...state.approachHistory].reverse()" :key="index" class="history-entry">
        <p><strong>{{ entry.manualApproval ? 'Manual Email Approval' : entry.order.map(role => role === 'elt' ? 'ELT' : 'GSC Head-1').join(' → ') }}</strong></p>
        <p>Cancelled by {{ entry.cancelledBy }} · {{ new Date(entry.cancelledAt).toLocaleString('en-GB') }}</p>
        <p v-for="(decision, role) in entry.decisions" :key="role">
          {{ role === 'elt' ? 'ELT' : 'GSC Head-1' }}: {{ decision.status || 'Not decided' }}
          <template v-if="decision.by"> · {{ decision.by }}</template>
          <template v-if="decision.at"> · {{ new Date(decision.at).toLocaleString('en-GB') }}</template>
          <template v-if="decision.comment"> · {{ decision.comment }}</template>
        </p>
        <mc-button v-if="entry.manualApproval" variant="outlined" :label="`Download ${entry.manualApproval.filename}`"
          @click="downloadEvidence(entry.manualApproval)" />
      </div>
    </details>
    <section v-if="isSuperAdmin || state.canRequest || (pidReady && state.canUpdate)" class="site-requests" aria-labelledby="pid-sites-title">
      <h2 id="pid-sites-title">PID Creation Requests</h2>
      <p>PID creation requests are submitted separately for each GSC site. This workflow currently supports one destination site per project.</p>
      <table>
        <thead><tr><th scope="col">GSC Site</th><th scope="col">FTE</th><th scope="col">Request PID Creation</th><th scope="col">Request Number</th></tr></thead>
        <tbody>
          <tr v-for="site in siteRows" :key="site.name">
            <th scope="row">{{ site.name || 'Not assigned' }}</th>
            <td>{{ site.fte ?? '—' }}</td>
            <td>
              <mc-tag v-if="pid.request || pid.rtm" fit="small" :appearance="pid.request ? 'success' : 'info'"
                :label="pid.request ? 'Submitted' : 'External RTM'" />
              <div v-else-if="state.canRequest" class="site-action">
                <mc-button fit="small" appearance="primary" label="Request PID Creation"
                  :disabled="!canRequest || site.name !== requestSite" @click="openRequest" />
                <mc-tag v-if="state.pidDraft && site.name === requestSite" fit="small" appearance="info" label="Draft saved" />
              </div>
              <span v-else>Read-only</span>
            </td>
            <td>
              <button v-if="pid.request" type="button" class="request-link" @click="openRequestDetails">{{ pid.request }}</button>
              <span v-else>{{ pid.rtm || 'Not requested' }}</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-if="requestHint" class="site-hint">{{ requestHint }}</p>
    </section>
    <PidCreationRequestDialog v-if="mode === 'request' || mode === 'view'" :row="row"
      :site="mode === 'view' ? pid.site : requestSite" :levels="mode === 'view' ? pid.levels : state.levels"
      :record="mode === 'view' ? pid : state.pidDraft || {}" :view-only="mode === 'view'"
      :can-submit="pidReady && !row.businessCaseBlocked"
      :read-only="mode === 'view' || readOnly" :busy="session.busy.value" :remaining="session.remaining.value"
      :lease-error="session.error.value" :error="error" :notice="success"
      @dirty="formDirty = true; success = ''" @close="close" @save="save" />
    <mc-notification v-if="!mode && !confirmingApproach && !confirmingCancellation && error" appearance="error" :body="error" role="alert" />
    <mc-notification v-else-if="!mode && success" appearance="success" :body="success" role="status" />
  </section>
  <ProjectApprovalSummary :row="row" />
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { fetchMyAttributesAccess } from '../utils/attributesAccess.js'
import { downloadApprovalEvidence, exportCsv } from '../utils/budgetReview.js'
import { read, utils } from 'xlsx'
import ProjectEditSessionBar from './ProjectEditSessionBar.vue'
import ProjectApprovalSummary from './ProjectApprovalSummary.vue'
import PidCreationRequestDialog from './PidCreationRequestDialog.vue'
import { useArtefactEditSession } from '../composables/useArtefactEditSession.js'
import { useUnsavedChanges } from '../composables/useUnsavedChanges.js'
import '@maersk-global/mds-components-core/mc-tag'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-dialog'
import '@maersk-global/mds-components-core/mc-input'
import '@maersk-global/mds-components-core/mc-notification'
import '@maersk-global/mds-components-core/mc-step-indicator'

const props = defineProps({ row: { type: Object, required: true }, stage: String, reload: { type: Function, required: true } })
const emit = defineEmits(['saved'])
const state = computed(() => props.row.projectApproval)
const pid = computed(() => state.value.pid)
const existing = computed(() => !!(pid.value.request || pid.value.rtm))
const secured = computed(() => props.row.completed && state.value.count > 0 && state.value.count === state.value.filled)
const choose = computed(() => !props.row.businessCaseBlocked && props.stage === 'Approval approach')
const approaches = { gsc_head: 'Send for GSC Head-1 Review', elt: 'Send for ELT Review', manual: 'Upload Manual Email Approval' }
const manual = computed(() => state.value.manualApproval)
const first = ref('')
const confirmingApproach = ref(false)
const approvalActionLabel = computed(() => first.value === 'manual' ? 'Submit email approval' : 'Confirm approval approach')
const file = ref(null)
const lockedApproach = computed(() => manual.value ? 'manual' : props.row.finalOrder[0] || '')
const selectedApproach = computed(() => lockedApproach.value || first.value)
const tracker = computed(() => {
  const r = props.row
  const approved = role => r.decisions[role]?.status === 'approved'
  const steps = [
    ['Business Case', !r.businessCaseBlocked],
    ['BPM Budget Review', approved('bpm')]
  ]
  if (selectedApproach.value === 'manual') {
    steps.push(['Manual Email Approval', !!manual.value])
  } else if (selectedApproach.value) {
    const roles = r.finalOrder.length ? r.finalOrder : selectedApproach.value === 'elt' ? ['elt', 'gsc_head'] : ['gsc_head', 'elt']
    for (const role of roles) steps.push([role === 'elt' ? 'ELT Review' : 'GSC Head-1 Review', approved(role)])
  } else {
    steps.push(['Select approval approach', false])
  }
  steps.push(['PID Creation Requested', state.value.hasPidRequest || existing.value], ['PID Created and Updated', secured.value])
  const pending = steps.findIndex(([, done]) => !done)
  return steps.map(([name], i) => ({ name, done: pending < 0 || i < pending, current: i === pending }))
})
const heading = computed(() => {
  if (props.row.businessCaseBlocked) return 'Business Case required'
  if (choose.value) return 'Select approval approach'
  if (!props.row.completed) {
    const stage = props.stage || (props.row.currentRole === 'bpm' ? 'BPM Budget Review' :
      props.row.currentRole === 'elt' ? 'ELT' : props.row.currentRole === 'gsc_head' ? 'GSC Head-1' : 'Approval approach')
    return `${stage} · ${props.row.decisions[props.row.currentRole]?.status || 'pending'}`
  }
  if (secured.value) return 'All PID numbers recorded'
  return state.value.count ? 'Final approval complete · PID numbers outstanding' : 'Review the approved positions'
})
const message = computed(() => {
  const row = props.row
  if (row.businessCaseBlocked) return 'Review and submit the current Business Case before continuing.'
  if (choose.value) return 'The Migration Manager, WPM Focal or Super Admin can choose the review order or submit manual email approval. Confirmation does not send email. A Migration Manager or Super Admin can cancel the approach before a PID request or update.'
  if (!row.completed) return `Responsible: ${row.responsibleApprovers[row.currentRole]?.join(', ') || 'Not assigned'}`
  if (!state.value.count) return 'Confirm the final FTE and lock the job levels in Scope Statement.'
  if (secured.value) return 'The approval chain and PID updates are complete.'
  return 'The Migration Manager or a Super Admin can request and update PIDs. BPM reviewers can also update PIDs.'
})

async function downloadEvidence(evidence) {
  try { await downloadApprovalEvidence(props.row.projectId, evidence, 'manual') }
  catch { error.value = 'Unable to download manual approval evidence.' }
}
const mode = ref('')
const busy = ref(false)
const error = ref('')
const success = ref('')
const updateOpen = ref(false)
const rtm = ref('')
const numbers = ref([])
const upload = ref(null)
function templateCsv() {
  exportCsv(`${props.row.id}-PID.csv`, [['FTE No', 'JL', 'PID Number'],
    ...state.value.levels.map((level, i) => [i + 1, level, numbers.value[i]])])
}
async function readTemplate(event) {
  const file = event.target.files[0]
  event.target.value = ''
  if (!file) return
  const current = numbers.value
  try {
    if (file.size > 1024 * 1024) throw new Error('Use a CSV smaller than 1 MB.')
    const csv = await file.text()
    if (!/^"?FTE No"?,"?JL"?,"?PID Number"?\r?\n/.test(csv)) throw new Error('Use the downloaded CSV template.')
    const book = read(csv, { type: 'string', raw: true, FS: ',' })
    const [, ...rows] = utils.sheet_to_json(book.Sheets[book.SheetNames[0]], { header: 1, defval: '', blankrows: false })
    const values = rows.map(row => String(row[2] ?? '').trim())
    if (rows.length !== state.value.count || rows.some(([n, level, ...rest], i) =>
      Number(n) !== i + 1 || level !== state.value.levels[i] || rest.length > 1) ||
      values.some((v, i) => v.length > 100 || (!v && current[i]))) {
      throw new Error('Check the row count, FTE order, job levels and existing PID numbers.')
    }
    if (mode.value !== 'update' || numbers.value !== current || readOnly.value) return
    numbers.value = values
    formDirty.value = true
    error.value = ''
  } catch (e) {
    error.value = e.message || 'Unable to read CSV.'
  }
}
const formDirty = ref(false)
const dirty = computed(() => !!first.value || formDirty.value)
const session = useArtefactEditSession('approvals', {
  project: computed(() => props.row.projectId), reload, dirty, pending: busy,
  eligible: () => (choose.value && state.value.canRoute) || state.value.canCancelApproach ||
    (state.value.canRequest && state.value.count > 0) ||
    (props.row.completed && state.value.count > 0 && state.value.canUpdate),
})
const readOnly = computed(() => !session.canEdit.value || session.busy.value)
const canChangeApproach = computed(() => choose.value && state.value.canRoute && !lockedApproach.value && !readOnly.value)
const canConfirmApproach = computed(() => canChangeApproach.value && !!first.value && (first.value !== 'manual' || !!file.value))
const confirmingCancellation = ref(false)
const syncError = ref('')
const canSync = computed(() => props.row.finalOrder.length > 0 && !props.row.completed &&
  !props.row.businessCaseBlocked && !dirty.value && !session.busy.value &&
  !mode.value && !updateOpen.value && !confirmingCancellation.value)

watch(canSync, (enabled, _, onCleanup) => {
  syncError.value = ''
  if (!enabled) return
  let active = true
  let syncing = false
  async function sync() {
    if (document.hidden || syncing || !canSync.value) return
    const original = props.row
    const stillCurrent = () => active && canSync.value && props.row === original
    syncing = true
    try {
      await props.reload(original.id, stillCurrent)
      if (active) syncError.value = ''
    } catch (e) {
      if (stillCurrent()) syncError.value = e.response?.data?.error || 'Approval progress may be outdated. Reload latest to retry.'
    } finally {
      syncing = false
    }
  }
  const timer = window.setInterval(sync, 10000)
  document.addEventListener('visibilitychange', sync)
  window.addEventListener('focus', sync)
  onCleanup(() => {
    active = false
    window.clearInterval(timer)
    document.removeEventListener('visibilitychange', sync)
    window.removeEventListener('focus', sync)
  })
}, { immediate: true })
const canCancelApproach = computed(() => state.value.canCancelApproach && !readOnly.value && confirmingCancellation.value)
const isSuperAdmin = ref(false)
onMounted(async () => {
  const access = await fetchMyAttributesAccess()
  if (access.error) console.warn('Unable to verify Super Admin visibility:', access.error)
  isSuperAdmin.value = access.is_super_admin === true
})
const pidReady = computed(() => props.row.completed && state.value.count > 0)
const destinations = computed(() => state.value.pidSites || [])
const requestSite = computed(() => destinations.value.length === 1 ? destinations.value[0] : '')
const siteRows = computed(() => {
  if (pid.value.site && pid.value.request) return [{ name: pid.value.site, fte: pid.value.levels?.length }]
  const sites = existing.value ? [requestSite.value] : destinations.value.length ? destinations.value : ['']
  return sites.map(name => ({ name, fte: requestSite.value && state.value.scopeLocked ? state.value.count : null }))
})
const requestHint = computed(() => {
  if (existing.value || !state.value.canRequest) return ''
  if (!destinations.value.length) return 'Select the destination GSC site in Migration Intake.'
  if (!requestSite.value) return 'PID creation is not available for projects with multiple destination sites.'
  if (!state.value.count) return 'Lock the final FTE and Job Levels in Scope Statement to request PIDs.'
  if (!session.canEdit.value) return 'Select Edit to start a PID creation request.'
  if (!pidReady.value || props.row.businessCaseBlocked) return 'You can save a draft now. Complete final approval before submitting or updating PIDs.'
  return ''
})
const canRequest = computed(() => !!requestSite.value && state.value.count > 0 && state.value.canRequest && !existing.value && !readOnly.value)
const canUpdate = computed(() => pidReady.value && state.value.canUpdate && !readOnly.value)
const { canLeave } = useUnsavedChanges(dirty, session.busy)
defineExpose({ canLeave })

function clearApproach() {
  confirmingApproach.value = false
  first.value = ''
  file.value = null
  error.value = ''
}

function openApprovalConfirmation() {
  if (!canConfirmApproach.value) return
  error.value = success.value = ''
  confirmingApproach.value = true
}

function closeApprovalConfirmation() {
  confirmingApproach.value = false
  if (!busy.value) error.value = ''
}

function closeCancellation() {
  confirmingCancellation.value = false
  if (!busy.value) error.value = ''
}

async function reload() {
  busy.value = true
  error.value = success.value = ''
  try {
    await props.reload(props.row.id)
    clearApproach()
    return true
  } catch (e) {
    error.value = e.response?.data?.error || e.message || 'Unable to reload the project.'
    return false
  } finally {
    busy.value = false
  }
}

function openRequest() {
  if (!canRequest.value) return
  mode.value = 'request'
  error.value = success.value = ''
}

function openRequestDetails() {
  if (!pid.value.request) return
  mode.value = 'view'
  error.value = success.value = ''
}

function openUpdate() {
  if (!canUpdate.value) return
  mode.value = 'update'
  error.value = success.value = ''
  rtm.value = pid.value.rtm || ''
  numbers.value = state.value.levels.map((_, index) => pid.value.numbers?.[index] || '')
  updateOpen.value = true
}

async function closeUpdate() {
  if (busy.value || mode.value !== 'update') return
  if (!canLeave()) {
    // mc-dialog has already closed itself; reopen it to keep the unsaved edits visible.
    updateOpen.value = false
    await nextTick()
    updateOpen.value = true
    return
  }
  updateOpen.value = false
  formDirty.value = false
  mode.value = error.value = success.value = ''
}

function close() {
  if (!canLeave()) return
  formDirty.value = false
  mode.value = error.value = success.value = ''
}

async function save(action, requestFields) {
  if (readOnly.value) return
  if ((action === 'request' || action === 'request_draft') && (!canRequest.value || mode.value !== 'request')) return
  if (action === 'request' && (!pidReady.value || props.row.businessCaseBlocked)) return
  if (action === 'cancel_approach' && !canCancelApproach.value) return
  if (action === 'send' && (!confirmingApproach.value || !canConfirmApproach.value)) return
  if (action === 'update' && (!canUpdate.value || mode.value !== 'update')) return
  busy.value = true
  error.value = success.value = ''
  const fields = action === 'send' ? { first: first.value }
    : action === 'update' ? { numbers: [...numbers.value], rtm: rtm.value } : requestFields || {}
  try {
    let payload = { action, version: state.value.version, ...fields }
    const uploading = action === 'send' && first.value === 'manual'
    if (uploading) {
      const formData = new FormData()
      for (const [key, value] of Object.entries(payload)) formData.set(key, value)
      formData.set('evidence', file.value)
      payload = formData
    }
    const { data } = await session.write('post', `/api/approval-cycle/projects/${props.row.projectId}/`, payload)
    emit('saved', data.row)
    formDirty.value = false
    if (action === 'request_draft') {
      success.value = 'Draft saved in WPM Pulse.'
      return
    }
    clearApproach()
    confirmingCancellation.value = false
    updateOpen.value = false
    mode.value = ''
    success.value = {
      send: uploading ? 'Manual email approval recorded.' : 'Approval approach saved. Review started in the Approval Inbox.',
      cancel_approach: 'Approval approach cancelled. Select a new approach when ready.',
      request: `PID request ${data.row.projectApproval.pid.request} submitted.`,
      update: 'PID numbers saved.',
    }[action]
  } catch (e) {
    error.value = e.response?.data?.error || e.message || 'Unable to save. Please try again.'
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.approval-header, .work { color: #141414; font: 14px/20px 'Maersk Text', Arial, sans-serif; }
.approval-header { padding: 8px 0 0; }
.tracker { padding: 6px 4px 18px; margin-top: 12px; overflow-x: auto; }
.tracker mc-step-indicator { display: block; }
.tracker mc-step-indicator-item { flex: 1 0 135px; }
.tracker mc-step-indicator-item::part(step) { box-sizing: border-box; width: 100%; align-items: center; flex-direction: column; gap: 8px; }
.tracker mc-step-indicator-item::part(step)::after { display: none; }
.tracker mc-step-indicator-item::part(marker) { box-sizing: border-box; width: 46px; height: 46px; border-width: 2px; color: #00243d; font-size: 16px; font-weight: 600; }
.tracker mc-step-indicator-item[state="completed"]::part(marker) { background: var(--mds_brand_appearance_success_default_background-color, #138348); border-color: var(--mds_brand_appearance_success_default_background-color, #138348); }
.tracker mc-step-indicator-item[state="current"]::part(marker) { border-color: #0099c5; box-shadow: 0 0 0 4px #e1f5fa; }
.tracker mc-step-indicator-item::part(label) { width: 100%; min-width: 0; justify-content: center; text-align: center; }
.tracker-label { display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 0 4px; color: #546678; font-size: 13px; font-weight: 400; }
.tracker-label strong { color: #00243d; font-weight: 600; }
.approach { order:1; flex-basis:100%; display:grid; gap:16px }
.approach .actions:first-child label { padding:12px; border:1px solid #cbd5dd; border-radius:6px; background:white }
.approach .actions:first-child label:has(:checked) { background:#e6f5fb; border-color:#0073ab }
.approach .actions:first-child label:has(:disabled) { cursor:not-allowed }
.approach .actions:first-child label:has(:disabled):not(:has(:checked)) { color:#545454; background:#f2f4f5; border-color:#dce1e5 }
.toolbar, .actions:not(.compact-actions) { display: flex; align-items: center; flex-wrap: wrap; gap: 16px; }
.toolbar { justify-content: space-between; }
h1, h2 { font-family: 'Maersk Headline', Arial, sans-serif; }
h1 { font-size: 40px; line-height: 46px; margin: 12px 0 8px; }
h2 { font-size: 20px; line-height: 28px; margin: 8px 0 4px; }
p { margin: 4px 0; color: #545454; overflow-wrap: anywhere; }
a { color: #005487; font-weight: 700; }
.work { border: 1px solid #c5dce7; background: #f4f9fc; border-radius: 8px; padding: 20px 24px; margin-bottom: 20px; }
.work .toolbar > div:first-child { flex: 1 1 400px; }
.site-requests { margin-top: 20px; padding: 16px; border: 1px solid #dce1e5; border-radius: 6px; background: white; }
.approach-history { margin-top: 16px; padding: 12px; border: 1px solid #dce1e5; border-radius: 6px; background: white; }
.approach-history summary { cursor: pointer; font-weight: 600; }
.history-entry { padding: 12px 0; border-top: 1px solid #dce1e5; }
.site-requests h2 { margin-top: 0; }
.site-requests table { margin-top: 12px; }
.site-requests thead th { position: static; color: #264c61; background: #edf5f9; }
.site-requests tbody th { position: static; background: white; font-weight: 600; }
.site-requests td:last-child { width: auto; }
.site-action { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.site-hint { margin-top: 12px; }
.request-link { padding: 0; border: 0; background: none; color: #005487; text-decoration: underline; font: inherit; font-weight: 600; cursor: pointer; }
.actions label { display: flex; align-items: center; gap: 8px; cursor: pointer; }
input[type=radio] { accent-color: #0073ab; width: 18px; height: 18px; margin: 0; }
mc-notification { margin-top: 16px; }
.rtm { display: block; max-width: 440px; margin-top: 16px; }
.update-actions { margin-top: 16px; }
.positions { max-height: 340px; overflow: auto; margin: 12px 0; background: white; }
input:not([type=radio]) { box-sizing: border-box; width: 100%; font: inherit; border: 1px solid #cfcfcf; border-radius: 4px; padding: 8px 12px; margin-top: 4px; }
input:focus-visible { outline: 3px solid #b5e0f5; border-color: #0ca0ce; }
td:last-child { width: 74%; }
td input:not([type=radio]) { margin: 0; }
table { border-collapse: collapse; width: 100%; text-align: left; }
th, td { padding: 8px 16px; border-bottom: 1px solid #ededed; }
th { position: sticky; top: 0; z-index: 1; background: #ededed; }
</style>
