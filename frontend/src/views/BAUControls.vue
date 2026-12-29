<template>
  <PageShell
    title="BAU Control Agreement"
    :show-heading="false"
    :back-to="backTo"
    back-label="Back to Project Phases"
    back-link-to-topbar
    full-width
    class="bau-controls-shell"
  >
    <main class="bau-page">
      <header class="bau-heading">
        <div>
          <mc-tag appearance="info" fit="small" label="BAU CONTROL AGREEMENT" />
          <div class="bau-title">
            <h1>Business as usual, agreed.</h1>
            <mc-tag :appearance="agreementStatus === 'confirmed' ? 'success' : 'info'" fit="small" :label="statusLabel" />
          </div>
          <p>
            A simple record of how the Area and GSC will operate after hypercare exit.
            This documents the agreement. It does not create a new governance process.
          </p>
          <p v-if="project" class="project-context">
            {{ project.migrationRequestId }} · {{ project.projectName }}
          </p>
        </div>
        <div v-if="!loading && !loadError" class="compact-actions">
          <ProjectEditSessionBar :session="session" inline />
          <template v-if="!isCompleted">
            <mc-button appearance="neutral" variant="outlined" fit="small" :label="saveAction === 'save' ? 'Saving…' : 'Save Draft'" :disabled="!dirty || !canEditForm" @click="saveAgreement('save')" />
            <mc-button appearance="primary" fit="small" icon="lock" :label="saveAction === 'confirm' ? 'Completing…' : 'Complete Artefact'" :disabled="!canEditForm" @click="saveAgreement('confirm')" />
          </template>
          <mc-button v-else appearance="neutral" variant="outlined" fit="small" icon="lock-unlocked" :label="saveAction === 'unlock' ? 'Unlocking…' : 'Unlock'" :disabled="!session.canEdit.value || pending" @click="openUnlock" />
        </div>
      </header>

      <mc-notification
        v-if="isCompleted && !loading && !loadError"
        class="locked-notice"
        appearance="info"
        fit="small"
        icon="lock"
        :body="lockedMessage"
        role="status"
      />

      <mc-modal :open="unlockOpen" heading="Unlock BAU Control Agreement?" dimension="small" @closed="unlockOpen = false">
        <p class="unlock-copy">Unlocking returns the agreement to draft. Decisions &amp; Agreements on the Gantt and Toll Gates is no longer complete until the artefact is completed again.</p>
        <mc-textarea label="Reason" :value.prop="unlockReason" maxlength="2000" :rows="3" fit="medium" width="full-width" @input="unlockReason = $event.target.value" />
        <mc-button slot="primaryAction" appearance="primary" label="Unlock" icon="lock-unlocked" :disabled="!unlockReason.trim() || pending" @click="unlockAgreement" />
        <mc-button slot="secondaryAction" appearance="neutral" variant="outlined" label="Cancel" dialogaction="cancel" />
      </mc-modal>

      <div v-if="loading" class="page-state" role="status">
        <mc-loading-indicator size="medium" />
        <span>Loading BAU agreement…</span>
      </div>
      <div v-else-if="loadError" class="load-error-state">
        <mc-notification
          appearance="error"
          fit="medium"
          heading="Unable to load BAU Controls"
          :body="loadError"
          role="alert"
        />
        <mc-button appearance="neutral" variant="outlined" label="Retry" @click="loadAgreement" />
      </div>

      <form v-else class="bau-form" @submit.prevent>
        <section class="agreement-meta">
          <mc-input :disabled="!canEditForm"
            label="Migration"
            :value.prop="form.migrationName"
            maxlength="255"
            placeholder="Migration name"
            fit="medium"
            width="full-width"
            @input="setText('migrationName', $event)"
          />
          <mc-input :disabled="!canEditForm"
            label="Product"
            :value.prop="form.product"
            maxlength="255"
            placeholder="Product / function"
            fit="medium"
            width="full-width"
            @input="setText('product', $event)"
          />
          <mc-input :disabled="!canEditForm"
            label="Area"
            :value.prop="form.area"
            maxlength="255"
            placeholder="Area"
            fit="medium"
            width="full-width"
            @input="setText('area', $event)"
          />
          <mc-input :disabled="!canEditForm"
            label="BAU effective from"
            type="date"
            :value.prop="form.effectiveFrom"
            fit="medium"
            width="full-width"
            @input="setText('effectiveFrom', $event)"
          />
        </section>

        <section class="agreement-card">
          <div class="section-heading">
            <span class="section-number">1</span>
            <div>
              <h2>Ownership</h2>
              <p>Who owns the day-to-day relationship once WPM exits?</p>
            </div>
          </div>
          <div class="field-grid field-grid--two">
            <mc-input :disabled="!canEditForm"
              label="Area owner"
              :value.prop="form.areaOwner"
              maxlength="255"
              placeholder="Name / role"
              fit="medium"
              width="full-width"
              @input="setText('areaOwner', $event)"
            />
            <mc-input :disabled="!canEditForm"
              label="GSC owner"
              :value.prop="form.gscOwner"
              maxlength="255"
              placeholder="Name / role"
              fit="medium"
              width="full-width"
              @input="setText('gscOwner', $event)"
            />
          </div>
          <mc-textarea :disabled="!canEditForm"
            label="Scope covered"
            :value.prop="form.scopeCovered"
            maxlength="5000"
            placeholder="Short description of the migrated scope now operating in BAU"
            fit="medium"
            width="full-width"
            :rows="3"
            @input="setText('scopeCovered', $event)"
          />
        </section>

        <section class="agreement-card">
          <div class="section-heading">
            <span class="section-number">2</span>
            <div>
              <h2>Performance control</h2>
              <p>Use the product's existing measures. Pulse only records what has been agreed.</p>
            </div>
          </div>
          <div class="field-grid field-grid--four">
            <mc-input :disabled="!canEditForm"
              label="Performance / KPI reference"
              :value.prop="form.kpiReference"
              maxlength="255"
              placeholder="KPI set or link"
              fit="medium"
              width="full-width"
              @input="setText('kpiReference', $event)"
            />
            <mc-input :disabled="!canEditForm"
              label="Reporting source"
              :value.prop="form.reportingSource"
              maxlength="255"
              placeholder="Dashboard / report"
              fit="medium"
              width="full-width"
              @input="setText('reportingSource', $event)"
            />
            <mc-select :disabled="!canEditForm"
              label="Review cadence"
              :value.prop="form.reviewCadence"
              fit="medium"
              width="full-width"
              @optionselected="setSelectValue('reviewCadence', $event)"
            >
              <mc-option v-for="option in reviewCadenceOptions" :key="option" :value="option">{{ option }}</mc-option>
            </mc-select>
            <mc-input :disabled="!canEditForm"
              label="Performance owner"
              :value.prop="form.performanceOwner"
              maxlength="255"
              placeholder="Role"
              fit="medium"
              width="full-width"
              @input="setText('performanceOwner', $event)"
            />
          </div>
        </section>

        <section class="agreement-card">
          <div class="section-heading">
            <span class="section-number">3</span>
            <div>
              <h2>Ways of working</h2>
              <p>Record the existing BAU rhythm. Do not create another WPM meeting.</p>
            </div>
          </div>
          <div class="field-grid field-grid--two">
            <mc-input :disabled="!canEditForm"
              label="BAU forum / channel"
              :value.prop="form.bauForumChannel"
              maxlength="255"
              placeholder="Existing meeting, Teams channel, etc."
              fit="medium"
              width="full-width"
              @input="setText('bauForumChannel', $event)"
            />
            <mc-select :disabled="!canEditForm"
              label="Working cadence"
              :value.prop="form.workingCadence"
              fit="medium"
              width="full-width"
              @optionselected="setSelectValue('workingCadence', $event)"
            >
              <mc-option v-for="option in workingCadenceOptions" :key="option" :value="option">{{ option }}</mc-option>
            </mc-select>
            <mc-input :disabled="!canEditForm"
              label="Area operational contact"
              :value.prop="form.areaOperationalContact"
              maxlength="255"
              placeholder="Name / role"
              fit="medium"
              width="full-width"
              @input="setText('areaOperationalContact', $event)"
            />
            <mc-input :disabled="!canEditForm"
              label="GSC operational contact"
              :value.prop="form.gscOperationalContact"
              maxlength="255"
              placeholder="Name / role"
              fit="medium"
              width="full-width"
              @input="setText('gscOperationalContact', $event)"
            />
          </div>
        </section>

        <section class="agreement-card">
          <div class="section-heading">
            <span class="section-number">4</span>
            <div>
              <h2>Escalation</h2>
              <p>Keep the route clear and proportionate.</p>
            </div>
          </div>
          <div class="escalation-grid">
            <div class="escalation-box">
              <h3>Normal operational issue</h3>
              <mc-input :disabled="!canEditForm"
                label="Route"
                :value.prop="form.normalIssueRoute"
                maxlength="255"
                placeholder="GSC ↔ Area operational owners"
                fit="medium"
                width="full-width"
                @input="setText('normalIssueRoute', $event)"
              />
            </div>
            <span class="escalation-arrow" aria-hidden="true">›</span>
            <div class="escalation-box">
              <h3>Leadership intervention needed</h3>
              <mc-input :disabled="!canEditForm"
                label="Route"
                :value.prop="form.leadershipRoute"
                maxlength="255"
                placeholder="GSC Lead ↔ Area / Product Lead"
                fit="medium"
                width="full-width"
                @input="setText('leadershipRoute', $event)"
              />
            </div>
          </div>
          <mc-textarea :disabled="!canEditForm"
            label="Specific escalation note, if needed"
            :value.prop="form.escalationNote"
            maxlength="5000"
            placeholder="Optional"
            fit="medium"
            width="full-width"
            :rows="2"
            @input="setText('escalationNote', $event)"
          />
        </section>

        <section class="agreement-card acceptance-card">
          <div class="section-heading">
            <span class="section-number">5</span>
            <div>
              <h2>BAU acceptance</h2>
              <p>Both Area and GSC acceptance are required to complete the artefact.</p>
            </div>
          </div>
          <p class="acceptance-statement">
            The Area and GSC confirm that the migrated scope has transitioned to Business as Usual and that the ownership,
            performance controls, ways of working and escalation path above are understood and agreed.
          </p>
          <div class="acceptance-grid">
            <section class="acceptance-party" aria-labelledby="area-acceptance-heading">
              <h3 id="area-acceptance-heading">Area</h3>
              <mc-checkbox-group :disabled="!canEditForm"
                name="areaAcceptance"
                orientation="horizontal"
                :value.prop="areaAcceptanceValue"
                @change="setAcceptance('areaAccepted', $event)"
              >
                <mc-checkbox name="areaAcceptance" value="accepted" label="Accepted" :disabled="!canEditForm" />
              </mc-checkbox-group>
              <div class="field-grid field-grid--two">
                <mc-input :disabled="!canEditForm"
                  label="Name / role"
                  :value.prop="form.areaNameRole"
                  maxlength="255"
                  fit="medium"
                  width="full-width"
                  @input="setText('areaNameRole', $event)"
                />
                <mc-input :disabled="!canEditForm"
                  label="Date"
                  type="date"
                  :value.prop="form.areaAcceptanceDate"
                  fit="medium"
                  width="full-width"
                  @input="setText('areaAcceptanceDate', $event)"
                />
              </div>
            </section>
            <section class="acceptance-party" aria-labelledby="gsc-acceptance-heading">
              <h3 id="gsc-acceptance-heading">GSC</h3>
              <mc-checkbox-group :disabled="!canEditForm"
                name="gscAcceptance"
                orientation="horizontal"
                :value.prop="gscAcceptanceValue"
                @change="setAcceptance('gscAccepted', $event)"
              >
                <mc-checkbox name="gscAcceptance" value="accepted" label="Accepted" :disabled="!canEditForm" />
              </mc-checkbox-group>
              <div class="field-grid field-grid--two">
                <mc-input :disabled="!canEditForm"
                  label="Name / role"
                  :value.prop="form.gscNameRole"
                  maxlength="255"
                  fit="medium"
                  width="full-width"
                  @input="setText('gscNameRole', $event)"
                />
                <mc-input :disabled="!canEditForm"
                  label="Date"
                  type="date"
                  :value.prop="form.gscAcceptanceDate"
                  fit="medium"
                  width="full-width"
                  @input="setText('gscAcceptanceDate', $event)"
                />
              </div>
            </section>
          </div>
          <mc-notification
            v-if="saveError"
            class="form-message"
            appearance="error"
            fit="medium"
            heading="Unable to save BAU Controls"
            role="alert"
          >
            <span>{{ saveError }}</span>
            <ul v-if="completionBlockers.length" class="blocker-list">
              <li v-for="blocker in completionBlockers" :key="blocker">{{ blocker }}</li>
            </ul>
          </mc-notification>
          <mc-notification
            v-if="successMessage"
            class="form-message"
            appearance="success"
            fit="medium"
            :body="successMessage"
            role="status"
          />
        </section>
      </form>
    </main>
  </PageShell>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'
import PageShell from '../components/PageShell.vue'
import ProjectEditSessionBar from '../components/ProjectEditSessionBar.vue'
import { useArtefactEditSession } from '../composables/useArtefactEditSession.js'
import { useUnsavedChanges } from '../composables/useUnsavedChanges.js'
import { useTopbarNotice } from '../composables/useTopbarNotice.js'
import {
  BAU_REVIEW_CADENCE_OPTIONS,
  BAU_WORKING_CADENCE_OPTIONS
} from '../utils/bauControlsOptions.js'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-checkbox'
import '@maersk-global/mds-components-core/mc-checkbox-group'
import '@maersk-global/mds-components-core/mc-input'
import '@maersk-global/mds-components-core/mc-loading-indicator'
import '@maersk-global/mds-components-core/mc-modal'
import '@maersk-global/mds-components-core/mc-notification'
import '@maersk-global/mds-components-core/mc-option'
import '@maersk-global/mds-components-core/mc-select'
import '@maersk-global/mds-components-core/mc-tag'
import '@maersk-global/mds-components-core/mc-textarea'

const route = useRoute()
const projectId = computed(() => String(route.params.id || ''))
const endpoint = computed(() => `/api/migration-dashboard/projects/${projectId.value}/bau-controls/`)
const backTo = computed(() => {
  const returnTo = typeof route.query.returnTo === 'string' ? route.query.returnTo : ''
  if (returnTo.startsWith('/') && !returnTo.startsWith('//')) return returnTo
  const project = route.query.project || projectId.value
  return `/toll-gates?project=${encodeURIComponent(project)}`
})
const reviewCadenceOptions = BAU_REVIEW_CADENCE_OPTIONS
const workingCadenceOptions = BAU_WORKING_CADENCE_OPTIONS
const emptyForm = () => ({
  migrationName: '',
  product: '',
  area: '',
  effectiveFrom: '',
  areaOwner: '',
  gscOwner: '',
  scopeCovered: '',
  kpiReference: '',
  reportingSource: '',
  reviewCadence: 'Monthly',
  performanceOwner: '',
  bauForumChannel: '',
  workingCadence: 'Monthly',
  areaOperationalContact: '',
  gscOperationalContact: '',
  normalIssueRoute: '',
  leadershipRoute: '',
  escalationNote: '',
  areaAccepted: false,
  areaNameRole: '',
  areaAcceptanceDate: '',
  gscAccepted: false,
  gscNameRole: '',
  gscAcceptanceDate: ''
})

const form = reactive(emptyForm())
const project = ref(null)
const agreementStatus = ref('draft')
const loading = ref(true)
const saving = ref(false)
const saveAction = ref('')
const loadError = ref('')
const saveError = ref('')
const successMessage = ref('')
const savedForm = ref('')
const completion = ref(null)
const completionBlockers = ref([])
const unlockOpen = ref(false)
const unlockReason = ref('')
const isCompleted = computed(() => agreementStatus.value === 'confirmed')
const dirty = computed(() => Boolean(project.value) && JSON.stringify(form) !== savedForm.value)
const pending = computed(() => loading.value || saving.value)
useUnsavedChanges(dirty, pending)
const session = useArtefactEditSession('bau-controls', { reload: loadAgreement, dirty, pending })
const canEditForm = computed(() => session.canEdit.value && !pending.value && !isCompleted.value)
const areaAcceptanceValue = computed(() => form.areaAccepted ? ['accepted'] : [])
const gscAcceptanceValue = computed(() => form.gscAccepted ? ['accepted'] : [])
const statusLabel = computed(() => isCompleted.value ? 'COMPLETED' : 'POST-HYPERCARE · DRAFT')
const REQUIRED_FIELDS = [
  ['migrationName', 'Migration'], ['product', 'Product'], ['area', 'Area'], ['effectiveFrom', 'BAU effective from'],
  ['areaOwner', 'Area owner'], ['gscOwner', 'GSC owner'], ['scopeCovered', 'Scope covered'],
  ['kpiReference', 'Performance / KPI reference'], ['reportingSource', 'Reporting source'], ['performanceOwner', 'Performance owner'],
  ['bauForumChannel', 'BAU forum / channel'], ['areaOperationalContact', 'Area operational contact'],
  ['gscOperationalContact', 'GSC operational contact'], ['normalIssueRoute', 'Normal operational issue route'],
  ['leadershipRoute', 'Leadership intervention route'], ['areaNameRole', 'Area acceptance name / role'],
  ['areaAcceptanceDate', 'Area acceptance date'], ['gscNameRole', 'GSC acceptance name / role'],
  ['gscAcceptanceDate', 'GSC acceptance date']
]
const localBlockers = computed(() => {
  const blockers = []
  const missing = REQUIRED_FIELDS.filter(([field]) => !String(form[field] ?? '').trim()).map(([, label]) => label)
  if (missing.length) blockers.push(`Complete required fields: ${missing.join(', ')}.`)
  if (!form.areaAccepted) blockers.push('Area must accept the agreement.')
  if (!form.gscAccepted) blockers.push('GSC must accept the agreement.')
  return blockers
})
const lockedMessage = computed(() => {
  const at = completion.value?.at ? new Date(completion.value.at).toLocaleString('en-GB', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : ''
  return `Artefact completed and locked${completion.value?.by ? ` by ${completion.value.by}` : ''}${at ? ` · ${at}` : ''}. Select Unlock (with a reason) before making changes.`
})
useTopbarNotice(computed(() => {
  if (loading.value || loadError.value || !project.value || isCompleted.value) return null
  const blockers = localBlockers.value.map((message, index) => ({ key: `blocker-${index}`, message }))
  return blockers.length ? { heading: 'BAU agreement needs attention', blockersHeading: 'Before completing the artefact', blockers } : null
}))

async function loadAgreement() {
  const id = projectId.value
  if (!id) {
    loadError.value = 'A migration project must be selected to open BAU Controls.'
    loading.value = false
    return false
  }
  loading.value = true
  loadError.value = ''
  saveError.value = ''
  successMessage.value = ''
  try {
    const { data } = await axios.get(endpoint.value)
    if (id !== projectId.value) return false
    project.value = data.project
    const defaults = emptyForm()
    if (!data.agreement) {
      defaults.migrationName = data.project?.projectName || ''
      defaults.product = Array.isArray(data.project?.products) ? data.project.products.join(', ') : ''
      defaults.area = data.project?.region || ''
    }
    Object.keys(defaults).forEach((field) => {
      form[field] = data.agreement?.[field] ?? defaults[field]
    })
    agreementStatus.value = data.agreement?.status || 'draft'
    applyCompletion(data.agreement)
    completionBlockers.value = []
    savedForm.value = JSON.stringify(form)
    return true
  } catch (failure) {
    if (id === projectId.value) loadError.value = failure.response?.data?.error || failure.message || 'Unable to load BAU Controls.'
    return false
  } finally {
    if (id === projectId.value) loading.value = false
  }
}

function setText(field, event) {
  if (!canEditForm.value) return
  form[field] = event?.target?.value ?? ''
}

function setSelectValue(field, event) {
  if (!canEditForm.value) return
  form[field] = event?.detail?.value ?? event?.target?.value ?? ''
}

function setAcceptance(field, event) {
  if (!canEditForm.value) return
  const value = event?.detail ?? event?.currentTarget?.value ?? event?.target?.value
  form[field] = Array.isArray(value) && value.includes('accepted')
}

function applyCompletion(agreement) {
  completion.value = agreement?.status === 'confirmed' ? { by: agreement.confirmedBy, at: agreement.confirmedAt } : null
}

async function saveAgreement(action) {
  if (!canEditForm.value) return
  completionBlockers.value = []
  if (action === 'confirm' && localBlockers.value.length) {
    saveError.value = 'Complete the agreement before completing this artefact.'
    completionBlockers.value = localBlockers.value
    successMessage.value = ''
    return
  }
  saving.value = true
  saveAction.value = action
  saveError.value = ''
  successMessage.value = ''
  try {
    const { data } = await session.write('post', endpoint.value, { ...form, action })
    agreementStatus.value = data.agreement.status
    applyCompletion(data.agreement)
    savedForm.value = JSON.stringify(form)
    successMessage.value = action === 'confirm'
      ? 'Artefact completed. Decisions & Agreements is complete on the Gantt and Toll Gates.'
      : 'Draft saved. You can return to this agreement and continue editing.'
  } catch (failure) {
    saveError.value = failure.response?.data?.error || failure.message || 'Unable to save BAU Controls.'
    completionBlockers.value = failure.response?.data?.blockers || []
  } finally {
    saving.value = false
    saveAction.value = ''
  }
}

function openUnlock() {
  if (!session.canEdit.value || pending.value) return
  unlockReason.value = ''
  unlockOpen.value = true
}

async function unlockAgreement() {
  const reason = unlockReason.value.trim()
  if (!reason || pending.value) return
  unlockOpen.value = false
  saving.value = true
  saveAction.value = 'unlock'
  saveError.value = ''
  successMessage.value = ''
  completionBlockers.value = []
  try {
    const { data } = await session.write('post', endpoint.value, { action: 'unlock', reason })
    agreementStatus.value = data.agreement.status
    applyCompletion(data.agreement)
    successMessage.value = 'Artefact unlocked. Save Draft to keep changes, then Complete Artefact again.'
  } catch (failure) {
    saveError.value = failure.response?.data?.error || failure.message || 'Unable to unlock BAU Controls.'
  } finally {
    saving.value = false
    saveAction.value = ''
  }
}

watch(projectId, loadAgreement, { immediate: true })
</script>

<style scoped>
.bau-page {
  color: #183746;
  margin: 0 auto;
  max-width: none;
  padding: 18px clamp(16px, 2.4vw, 36px) 40px;
  width: 100%;
}

.bau-heading {
  align-items: center;
  display: flex;
  gap: 24px;
  justify-content: space-between;
  margin: 0 0 22px;
}

.bau-title {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 8px 12px;
  margin: 12px 0 8px;
}

.bau-title h1 {
  color: #00243d;
  font-size: clamp(26px, 3vw, 34px);
  margin: 0;
}

.bau-heading p {
  color: #667d88;
  line-height: 1.5;
  margin: 0;
  max-width: 760px;
}

.bau-heading .project-context {
  color: #325665;
  font-size: 13px;
  font-weight: 700;
  margin-top: 10px;
}

.bau-form {
  display: grid;
  gap: 14px;
  width: 100%;
}

.agreement-meta {
  background: #fff;
  border: 1px solid #dbe6ea;
  border-radius: 12px;
  display: grid;
  gap: 14px;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  padding: 18px;
}

.agreement-card {
  background: #fff;
  border: 1px solid #dbe6ea;
  border-radius: 12px;
  padding: 20px;
  width: 100%;
}

.section-heading {
  align-items: center;
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
}

.section-heading h2 {
  color: #00243d;
  font-size: 19px;
  margin: 0;
}

.section-heading p {
  color: #667d88;
  font-size: 13px;
  margin: 4px 0 0;
}

.section-number {
  align-items: center;
  background: #00243d;
  border-radius: 50%;
  color: #fff;
  display: inline-flex;
  flex: 0 0 30px;
  font-size: 13px;
  font-weight: 800;
  height: 30px;
  justify-content: center;
}

.field-grid {
  display: grid;
  gap: 14px;
  margin-bottom: 14px;
}

.field-grid--two {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.field-grid--four {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.escalation-grid {
  align-items: center;
  display: grid;
  gap: 12px;
  grid-template-columns: minmax(0, 1fr) 28px minmax(0, 1fr);
  margin-bottom: 14px;
}

.escalation-box,
.acceptance-party {
  background: #f8fbfc;
  border: 1px solid #dbe6ea;
  border-radius: 9px;
  padding: 16px;
}

.escalation-box h3,
.acceptance-party h3 {
  color: #00243d;
  font-size: 14px;
  margin: 0 0 10px;
}

.escalation-arrow {
  color: #42b0d5;
  font-size: 28px;
  font-weight: 800;
  text-align: center;
}

.acceptance-statement {
  background: #f4fbfd;
  border-left: 4px solid #42b0d5;
  color: #325665;
  line-height: 1.55;
  margin: 0 0 16px;
  padding: 14px 16px;
}

.acceptance-grid {
  display: grid;
  gap: 14px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

.acceptance-party .field-grid {
  margin: 12px 0 0;
}

.form-message {
  margin-top: 14px;
}

.blocker-list {
  margin: 6px 0 0;
  padding-left: 18px;
}

.locked-notice {
  display: block;
  margin: -8px 0 18px;
}

.unlock-copy {
  color: #325665;
  line-height: 1.5;
  margin: 0 0 12px;
}

.page-state,
.load-error-state {
  align-items: center;
  display: flex;
  gap: 14px;
  min-height: 220px;
}

.load-error-state {
  align-items: flex-start;
  flex-direction: column;
}

@media (max-width: 1000px) {
  .field-grid--four,
  .agreement-meta {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 680px) {
  .bau-heading {
    align-items: flex-start;
    flex-direction: column;
    gap: 12px;
  }

  .agreement-meta,
  .field-grid--two,
  .field-grid--four,
  .acceptance-grid {
    grid-template-columns: 1fr;
  }

  .escalation-grid {
    grid-template-columns: 1fr;
  }

  .escalation-arrow {
    transform: rotate(90deg);
  }

  .agreement-card {
    padding: 16px;
  }
}
</style>
