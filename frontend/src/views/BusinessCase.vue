<template>
  <PageShell title="Business Case" :show-heading="false" :back-to="backTo" back-label="Back to Toll Gates" back-link-to-topbar class="bc-page bc-workspace" full-width>
    <p v-if="loading" role="status">Loading Business Case…</p>
    <mc-notification v-if="error" appearance="error" fit="medium" heading="Unable to complete this action" :body="error" role="alert" />
    <mc-notification v-if="success" appearance="success" fit="medium" :body="success" role="status" />
    <mc-button v-if="!record && !loading" appearance="neutral" variant="outlined" fit="medium" label="Try again" @click="loadProject" />
    <template v-if="record">
      <header class="bc-hero">
        <div class="bc-toolbar">
          <div><mc-tag appearance="info" fit="small" label="Project lifecycle · Initiate" /><h1>Business Case</h1>
            <p class="bc-page-subtitle">Review project details, scope and financial value — then submit your business case for approval.</p>
            <p class="bc-project-identity">{{ record.projectName }} <span>{{ record.migrationRequestId }}</span></p>
          </div>
          <div class="bc-actions bc-no-print compact-actions">
            <ProjectEditSessionBar :session="session" inline />
            <mc-button appearance="neutral" variant="outlined" fit="small" label="Save draft" :loading="pending" :disabled="!editable || blocked" @click="persist('save')" />
            <mc-button appearance="primary" fit="small" label="Complete Artefact" :disabled="!record.canSubmit || !editable || blocked || dirty || record.reviewRequired || record.sourceChanged" @click="persist('submit')" />
            <mc-button v-if="record.canUnlock" appearance="neutral" variant="outlined" fit="small" label="Unlock" :disabled="blocked || !leaseCanEdit" @click="openUnlockDialog" />
            <mc-menu position="bottom-right">
              <mc-button slot="trigger" class="icon-only" appearance="neutral" variant="plain" fit="small" icon="ellipsis-vertical" hiddenlabel label="More actions" title="More actions" />
              <mc-list>
                <mc-list-item label="Reload latest" :disabled="blocked" @click="reload" />
                <mc-list-item label="Print / Save PDF" :disabled="blocked" @click="printPage" />
                <mc-list-item label="Save / refresh sources" :disabled="!editable || blocked" @click="persist('refresh')" />
              </mc-list>
            </mc-menu>
          </div>
        </div>
        <div class="bc-hero-meta">
          <mc-tag v-if="record.locked" appearance="info" fit="small" label="Locked" />
          <mc-tag class="bc-record-status" :appearance="record.status === 'approved' ? 'success' : ['needs_review', 'returned'].includes(record.status) ? 'warning' : 'neutral-weak'" fit="small" :label="record.status.replaceAll('_', ' ')" />
          <span v-if="record.locked">Approval: {{ approvalLabel }}</span>
          <span aria-live="polite">Revision {{ record.revision }} · {{ dirty ? 'Unsaved changes' : record.saved ? 'Saved' : 'Not yet saved' }}</span>
          <span v-if="record.updatedAt" class="bc-updated">Updated {{ date(record.updatedAt) }} · {{ record.updatedBy || '—' }}</span>
        </div>
      </header>
      <mc-dialog :open="showUnlock" heading="Unlock Business Case" dimension="small" showclosebutton @closing="cancelUnlock">
        <p>Unlocking resets the current approval. Previous decisions remain in the history. Enter a reason; it will be saved in the history.</p>
        <mc-textarea label="Unlock reason" :value.prop="unlockReason" :disabled="blocked || !leaseCanEdit" maxlength="2000" :rows="3" fit="medium" width="full-width" @input="unlockReason = $event.target.value" />
        <div class="bc-unlock-dialog__actions">
          <mc-button type="button" appearance="neutral" variant="outlined" label="Cancel" :disabled="blocked" @click="cancelUnlock" />
          <mc-button type="button" appearance="primary" label="Confirm unlock" :disabled="blocked || !leaseCanEdit || !unlockReason.trim()" @click="unlock" />
        </div>
      </mc-dialog>
      <mc-dialog class="bc-project-rates-dialog" :open="showProjectRates" heading="Business Case Cost Rates" dimension="large" width="min(1180px, 94vw)" showclosebutton @closing="closeProjectRates">
        <p class="bc-note">Financial results use Business Case Cost Rates matched by project location, job level and cost year; annual cost and USD conversion rate are applied in the calculation. Only rate records for the locations listed below are shown. Rate changes are shared configuration and can affect other matching Business Cases.</p>
        <p v-if="projectRateLocations.length" class="bc-note"><strong>Project locations:</strong> {{ projectRateLocations.join(', ') }}</p>
        <p v-if="rateLoading" role="status">Loading project cost rates…</p>
        <mc-notification v-if="rateError" appearance="error" fit="medium" heading="Unable to load or save project cost rates" :body="rateError" role="alert" />
        <mc-notification v-if="rateNotice" appearance="success" fit="medium" :body="rateNotice" role="status" />
        <div v-if="projectRateCanManage" class="bc-actions bc-no-print">
          <mc-button appearance="primary" fit="small" label="Add rate" :disabled="blocked || dirty || rateLoading || rateSaving" @click="startProjectRateEdit()" />
        </div>
        <form v-if="projectRateDraft" class="bc-editor bc-no-print" @submit.prevent="saveProjectRate">
          <h3>{{ projectRateDraft.id ? 'Edit cost rate' : 'Add cost rate' }}</h3>
          <fieldset class="bc-fields bc-fields--columns" :disabled="blocked || dirty || rateSaving">
            <label>Location
              <select v-model="projectRateDraft.location" required>
                <option v-for="location in projectRateLocations" :key="location" :value="location">{{ location }}</option>
              </select>
            </label>
            <label>Job level
              <select v-model="projectRateDraft.jobLevel" required>
                <option value="">Select job level</option><option>JL1</option><option>JL2</option><option>JL3</option><option>JL4</option>
              </select>
            </label>
            <label>Cost year<input v-model="projectRateDraft.year" type="number" min="2000" max="2200" step="1" required /></label>
            <label>Annual cost per FTE<input v-model="projectRateDraft.annualCost" type="text" inputmode="decimal" pattern="[0-9]+([.][0-9]{1,4})?" required /></label>
            <label>Currency<input v-model="projectRateDraft.currency" type="text" maxlength="3" pattern="[A-Z]{3}" required /></label>
            <label>USD exchange rate<input v-model="projectRateDraft.usdRate" type="text" inputmode="decimal" pattern="[0-9]+([.][0-9]{1,8})?" required /></label>
            <label>Version<input v-model="projectRateDraft.version" type="text" maxlength="64" required /></label>
          </fieldset>
          <div class="bc-actions">
            <mc-button type="button" appearance="neutral" variant="outlined" label="Cancel" :disabled="rateSaving" @click="cancelProjectRateEdit" />
            <mc-button type="submit" appearance="primary" :label="rateSaving ? 'Saving…' : 'Save rate'" :disabled="blocked || dirty || rateSaving" />
          </div>
        </form>
        <p v-if="!rateLoading && !projectRates.length" class="bc-note">No cost rate records are configured for this project's locations.</p>
        <div v-if="projectRates.length" class="bc-scroll">
          <table class="bc-project-rates-table">
            <caption>Rates for this project's locations</caption>
            <thead><tr><th scope="col">Location</th><th scope="col">Job level</th><th scope="col">Year</th><th scope="col">Annual cost</th><th scope="col">USD conversion</th><th scope="col">Version</th><th v-if="projectRateCanManage" scope="col">Actions</th></tr></thead>
            <tbody>
              <tr v-for="rate in projectRates" :key="rate.id">
                <th scope="row">{{ rate.location }}</th><td>{{ rate.jobLevel }}</td><td>{{ rate.year }}</td>
                <td class="bc-project-rate-number">{{ formatRateAmount(rate.annualCost) }} {{ rate.currency }}</td><td class="bc-project-rate-number">{{ formatUsdRate(rate.usdRate) }}</td><td>{{ rate.version }}</td>
                <td v-if="projectRateCanManage" class="bc-no-print">
                  <div class="bc-project-rate-actions">
                    <mc-button appearance="neutral" variant="outlined" fit="small" label="Edit" :disabled="blocked || dirty || rateLoading || rateSaving" @click="startProjectRateEdit(rate)" />
                    <mc-button appearance="neutral" variant="outlined" fit="small" label="Delete" :disabled="blocked || dirty || rateLoading || rateSaving" @click="deleteProjectRate(rate)" />
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </mc-dialog>
      <nav class="bc-section-nav bc-no-print" aria-label="Business Case sections">
        <a href="#bc-overview"><span><mc-icon icon="mi-map" size="20" /></span> Project overview</a>
        <a href="#bc-scope"><span><mc-icon icon="mi-file" size="20" /></span> Scope &amp; plan</a>
        <a href="#bc-financials"><span><mc-icon icon="mi-calculator" size="20" /></span> Financials</a>
        <a href="#bc-decision"><span><mc-icon icon="mi-clipboard-check" size="20" /></span> Justification &amp; approval</a>
      </nav>
      <p v-if="record.locked" class="bc-note">This record is locked. An assigned Migration Manager or Super Admin can unlock it with a reason.</p>
      <p v-else-if="!record.canEdit" class="bc-note">This record is read-only for your role.</p>
      <p v-if="dirty" class="bc-note bc-no-print">Save your changes before selecting <strong>Complete Artefact</strong>. The displayed financial result is the last server calculation.</p>

      <section class="bc-section" :class="{ 'bc-section--editing': editIntake }" aria-labelledby="bc-overview">
        <div class="bc-section-heading">
          <div class="bc-heading-group"><span class="bc-section-index"><mc-icon icon="mi-map" size="24" /></span><div><h2 id="bc-overview">Project overview</h2><p class="bc-section-subtitle">The source details behind your business case</p></div></div>
          <div class="bc-actions"><mc-tag appearance="neutral-weak" fit="small" label="Migration Intake" />
            <mc-button v-if="editable && !editIntake" class="bc-edit-button bc-no-print" appearance="secondary" fit="medium" icon="mi-pencil" label="Edit project details" :disabled="blocked" @click="startIntakeEdit" />
            <mc-tag v-if="editIntake" appearance="info" fit="small" label="Editing project details" />
          </div>
        </div>
        <dl v-if="!editIntake" class="bc-summary">
          <div v-for="field in intakeFields" :key="field.key"><dt>{{ field.label }}</dt><dd>{{ sourceValue(editIntake ? intakeDraft[field.key] : record.intake?.[field.key]) }}</dd></div>
        </dl>
        <mc-notification v-if="editIntake" class="bc-no-print" appearance="info" fit="medium" heading="You're editing the original project record." body="Changes will sync to Migration Intake. Changes to locations, function or dates may require Scope review." />
        <mc-notification v-if="editIntake && intakeIssues.length" appearance="warning" fit="medium" heading="Review project selections" role="status"><ul><li v-for="issue in intakeIssues" :key="issue">{{ issue }}</li></ul></mc-notification>
        <p v-if="editIntake" class="bc-note bc-no-print">Project Name, Migration Type, Function, Product, Region, Area, Source countries, Target start date and Target end date are read-only here. Target dates follow the Planned dates for the Business Case milestone in Gantt. Other editable source details follow Migration Intake; unavailable existing values are marked for review.</p>
        <fieldset v-if="editIntake && editable" :disabled="blocked" class="bc-fields bc-fields--columns bc-intake-fields bc-no-print">
          <template v-for="field in visibleIntakeFields" :key="field.key">
            <div v-if="field.key === 'countries'" class="bc-source-countries">
              <mc-multi-select :label="field.label" :value.prop="intakeDraft[field.key]" :disabled="blocked || isReadOnlyIntakeField(field.key)" listsearch fit="medium" width="full-width" optionsheight="320px" placeholder="Select one or more" @optionselected="changeIntakeChoice(field.key, $event)">
                <mc-option v-for="option in displayOptions(field.key)" :key="option.value" :value="option.value">{{ option.label }}</mc-option>
              </mc-multi-select>
            </div>
            <mc-multi-select v-else-if="field.list" :label="field.label" :value.prop="intakeDraft[field.key]" :disabled="blocked || isReadOnlyIntakeField(field.key)" listsearch fit="medium" width="full-width" optionsheight="320px" placeholder="Select one or more" @optionselected="changeIntakeChoice(field.key, $event)">
              <mc-option v-for="option in displayOptions(field.key)" :key="option.value" :value="option.value">{{ option.label }}</mc-option>
            </mc-multi-select>
            <mc-select v-else-if="choiceOptions(field.key) || field.key === 'location_strategy_custom'" :label="field.label" :value.prop="intakeDraft[field.key]" :disabled="blocked || isReadOnlyIntakeField(field.key)" :listsearch="field.key === 'function_name'" fit="medium" width="full-width" optionsheight="320px" :placeholder="`Select ${field.label.toLowerCase()}`" @optionselected="changeIntakeChoice(field.key, $event)">
              <mc-option v-for="option in field.key === 'location_strategy_custom' ? [{ value: 'Y', label: 'Yes' }, { value: 'N', label: 'No' }] : displayOptions(field.key)" :key="option.value" :value="option.value">{{ option.label }}</mc-option>
            </mc-select>
            <div v-else-if="field.key === 'business_owner'" class="bc-owner-picker">
              <label>Business owner</label>
              <strong>{{ intakeDraft.business_owner || 'Not assigned in Gantt' }}</strong>
              <p class="bc-owner-message">Automatically populated from the Responsible Owner assigned to “Business Case submitted” in Gantt. To change it, update that milestone in Gantt.</p>
            </div>
            <mc-textarea v-else-if="field.key === 'initial_rationale'" class="bc-intake-wide" :label="field.label" :value.prop="intakeDraft[field.key]" :disabled="blocked" fit="medium" :rows="3" @input="intakeDraft[field.key] = $event.target.value" />
            <mc-input v-else :label="field.label" :value.prop="intakeDraft[field.key]" :disabled="blocked || isReadOnlyIntakeField(field.key)" fit="medium" width="full-width" :type="field.type || 'text'" :min="field.key === 'target_end_date' ? intakeDraft.target_start_date : undefined" @input="intakeDraft[field.key] = $event.target.value" />
          </template>
        </fieldset>
        <div v-if="editIntake" class="bc-edit-footer bc-no-print">
          <span>Saving also includes any other unsaved Business Case changes.</span>
          <div class="bc-actions"><mc-button appearance="neutral" variant="outlined" fit="medium" label="Cancel editing" :disabled="blocked" @click="cancelIntakeEdit" /><mc-button appearance="primary" fit="medium" label="Save project details" :loading="pending" :disabled="blocked" @click="persist('save')" /></div>
        </div>
      </section>

      <section class="bc-section" aria-labelledby="bc-scope">
        <div class="bc-section-heading"><div class="bc-heading-group"><span class="bc-section-index"><mc-icon icon="mi-file" size="24" /></span><div><h2 id="bc-scope">Scope &amp; migration plan</h2><p class="bc-section-subtitle">Approved boundaries and delivery capacity</p></div></div>
          <router-link class="bc-no-print" :to="{ name: 'ScopeStatement', params: { id: record.projectId }, query: { from: 'toll-gates', project: record.projectId } }">Maintain Scope at source ↗</router-link>
        </div>
        <p class="bc-note">Read-only source: Scope Statement · {{ record.scope?.reviewRequired ? 'Review required' : record.scope?.lines?.length && record.scope.lines.every(line => line.lockedAt) ? 'Locked' : 'Not locked' }} · Revision {{ record.scope?.revision ?? '—' }}</p>
        <mc-notification v-if="record.scope?.reviewRequired" appearance="warning" fit="medium" heading="Scope review required" body="Intake source data has changed. Review the updated Scope and lock it again before Business Case financials or submission can proceed." role="alert" />
        <div class="bc-scope-grid">
          <article><h3>Proposed scope (Intake)</h3><p class="bc-source-text">{{ record.scope?.inScope || 'Not provided' }}</p></article>
          <article><h3>Assumptions</h3><p class="bc-source-text">{{ record.scope?.assumptions || 'Not provided' }}</p></article>
        </div>
        <div class="bc-headcount-overview">
          <article class="bc-headcount-stat">
            <span>Confirmed Migratable FTE</span>
            <strong>{{ record.scope?.migratableFteConfirmed ? record.scope.migratableFte : '—' }} <small>FTE</small></strong>
            <p>Manually confirmed and locked in Scope</p>
          </article>
          <article class="bc-headcount-stat">
            <span>Migratable FTE</span>
            <strong>{{ record.scope?.migratableFteConfirmed ? record.scope.migratableFte : '—' }} <small>FTE</small></strong>
            <p>{{ record.scope?.migratableFteConfirmed ? 'Manually confirmed in Scope' : 'Manual confirmation pending in Scope' }}</p>
          </article>
          <div class="bc-headcount-table-wrap">
            <div class="bc-scroll"><table class="bc-headcount-table"><caption>Locked Scope Migratable FTE</caption><thead><tr><th scope="col">Job level</th><th scope="col">Migratable FTE</th></tr></thead>
              <tbody><tr v-for="line in record.scope?.lines || []" :key="line.jobLevel"><th scope="row">{{ line.jobLevel }}</th><td>{{ line.migratableFte ?? '—' }}</td></tr></tbody>
            </table></div>
          </div>
          <p class="bc-headcount-note">Financial calculations use Migratable FTE by job level. The top-level Migratable FTE remains independently confirmed.</p>
        </div>
        <details class="bc-no-print"><summary>Scope audit log</summary><pre>{{ JSON.stringify(record.scope?.auditLog || [], null, 2) }}</pre></details>
      </section>

      <section class="bc-section" aria-labelledby="bc-financials">
        <div class="bc-section-heading"><div class="bc-heading-group"><span class="bc-section-index"><mc-icon icon="mi-calculator" size="24" /></span><div><h2 id="bc-financials">Financial assessment</h2><p class="bc-section-subtitle">A transparent view of cost and value</p></div></div><div class="bc-actions"><mc-tag appearance="neutral-weak" fit="small" label="System calculated · USD" /><mc-button class="bc-no-print" appearance="primary" fit="small" label="View cost rates reference" :disabled="blocked" @click="openProjectRates" /></div></div>
        <p class="bc-note">Financial results are calculated using the matching parameters in Business Case Cost Rates. If a rate is missing for the project’s location, job level and cost year, a form will appear below. The assigned Migration Manager or a Cost Rates administrator can maintain these shared rates; changes may affect other matching Business Cases.</p>
        <h3 class="bc-input-title">Cost inputs &amp; adjustments</h3>
        <BusinessCaseFinancialInputs class="bc-no-print" :inputs="financialInputs" :disabled="!editable || blocked" />
        <dl class="bc-summary bc-print-only"><div><dt>One-time cost (USD)</dt><dd>{{ financialInputs.oneTimeCost || 'Not provided' }}</dd></div><div><dt>Adjustment (USD)</dt><dd>{{ financialInputs.adjustment }}</dd></div><div><dt>Adjustment reason</dt><dd>{{ financialInputs.adjustmentReason || 'Not provided' }}</dd></div></dl>
        <BusinessCaseMissingRates
          :project-id="record.projectId"
          :errors="record.financials?.errors || []"
          :can-manage="canManageCostRates"
          :access-checked="costRatesAccessChecked"
          :disabled="blocked"
          :has-unsaved-changes="dirty"
          @saved="refreshAfterRateSave"
        />
        <BusinessCaseFinancials :financials="record.financials" :stale="dirty" />
      </section>

      <section class="bc-section" aria-labelledby="bc-decision">
        <div class="bc-section-heading"><div class="bc-heading-group"><span class="bc-section-index"><mc-icon icon="mi-clipboard-check" size="24" /></span><div><h2 id="bc-decision">Business justification &amp; approval</h2><p class="bc-section-subtitle">Build the rationale. Align the decision.</p></div></div><mc-tag appearance="neutral-weak" fit="small" label="Business Case owned" /></div>
        <BusinessCaseDetails class="bc-no-print" :details="details" :disabled="!editable || blocked" />
        <div class="bc-print-only"><div v-for="field in detailFields" :key="field.key"><h3>{{ field.label }}</h3><p class="bc-print-value">{{ details[field.key] || 'Not provided' }}</p></div></div>
        <h3>Submission requirements</h3>
        <p class="bc-note">Only the original requestor can submit. Complete Scope and lock final FTE; provide ready financials, rationale, expected benefits, recommendation, business owner and target dates. Drafts can be saved without financial data.</p>
        <p v-if="!record.canSubmit" class="bc-warning">Submission is not currently available. Save / refresh to recheck source data and permissions; resolve the financial errors shown above.</p>
        <div class="bc-toolbar">
          <p v-if="record.locked">Approval: {{ approvalLabel }}</p>
          <p v-else class="bc-note"><strong>Complete Artefact</strong> starts the existing approval chain. No separate Business Case approval process is created.</p>
          <router-link class="bc-no-print" :to="{ name: 'ApprovalCycle', query: { from: 'business-case', project: record.projectId, request: record.migrationRequestId } }">Open existing Approval Cycle ↗</router-link>
        </div>
        <div v-if="record.legacyFile">
          <h3>Historical file</h3><a :href="record.legacyFile.url" :download="record.legacyFile.name">{{ record.legacyFile.name }}</a>
          <span class="bc-note"> · {{ fileSize(record.legacyFile.size) }} · Retained historical attachment</span>
        </div>
        <p class="bc-note">This online record replaces the final-file upload. Export the current page with Print / Save PDF.</p>
        <BusinessCaseSavedSnapshot :snapshot="record.savedSnapshot" :history="record.financialHistory" />
        <details class="bc-no-print"><summary>Revision history</summary><pre>{{ JSON.stringify(record.history || [], null, 2) }}</pre></details>
        <details class="bc-no-print"><summary>Financial history</summary><pre>{{ JSON.stringify(record.financialHistory || [], null, 2) }}</pre></details>
        <details class="bc-no-print"><summary>Intake source history</summary><pre>{{ JSON.stringify(record.intakeHistory || [], null, 2) }}</pre></details>
      </section>
    </template>
  </PageShell>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'
import PageShell from '../components/PageShell.vue'
import ProjectEditSessionBar from '../components/ProjectEditSessionBar.vue'
import { useArtefactEditSession } from '../composables/useArtefactEditSession.js'
import BusinessCaseDetails from '../components/BusinessCaseDetails.vue'
import BusinessCaseFinancialInputs from '../components/BusinessCaseFinancialInputs.vue'
import BusinessCaseFinancials from '../components/BusinessCaseFinancials.vue'
import BusinessCaseMissingRates from '../components/BusinessCaseMissingRates.vue'
import BusinessCaseSavedSnapshot from '../components/BusinessCaseSavedSnapshot.vue'
import { businessCaseDetailFields as detailFields, useBusinessCase } from '../composables/useBusinessCase.js'
import { useUnsavedChanges } from '../composables/useUnsavedChanges.js'
import { useTopbarNotice } from '../composables/useTopbarNotice.js'
import { canAccessAttributesTable, fetchMyAttributesAccess } from '../utils/attributesAccess.js'
import '../styles/businessCase.css'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-menu'
import '@maersk-global/mds-components-core/mc-list'
import '@maersk-global/mds-components-core/mc-list-item'
import '@maersk-global/mds-components-core/mc-tag'
import '@maersk-global/mds-components-core/mc-dialog'
import '@maersk-global/mds-components-core/mc-notification'
import '@maersk-global/mds-components-core/mc-multi-select'
import '@maersk-global/mds-components-core/mc-option'
import '@maersk-global/mds-components-core/mc-select'
import '@maersk-global/mds-components-core/mc-input'
import '@maersk-global/mds-components-core/mc-textarea'
import { loadIntakeOptions, migrationTypes } from '../data/intakeOptions'
import { regions, getAreasForRegion } from '../data/regionAreaMapping'
import { getCountriesForAreas } from '../data/areaCountryMapping'
import { functions, getProductsForFunction } from '../data/functionProductMapping'
import { customLocationStrategyOptions, getDefaultLocationStrategiesForAreas } from '../data/areaLocationStrategyMapping'

const route = useRoute()
const { record, details, financialInputs, loading, pending, error, success, dirty: ownedDirty, load, save } = useBusinessCase((...args) => session.write(...args))
const editIntake = ref(false)
const intakeDraft = ref({})
const intakeBaseline = ref('')
const unlockReason = ref('')
const showUnlock = ref(false)
const hasCostRatesTableAccess = ref(false)
const costRatesAccessChecked = ref(false)
const canManageCostRates = computed(() => hasCostRatesTableAccess.value || !!record.value?.canManageProjectRates)
const showProjectRates = ref(false)
const projectRates = ref([])
const projectRateLocations = ref([])
const projectRateCanManage = ref(false)
const rateLoading = ref(false)
const rateSaving = ref(false)
const rateError = ref('')
const rateNotice = ref('')
const projectRateDraft = ref(null)
const projectRateDraftBaseline = ref('')
const projectRateDraftDirty = computed(() => !!projectRateDraft.value && JSON.stringify(projectRateDraft.value) !== projectRateDraftBaseline.value)
const blocked = computed(() => loading.value || pending.value)
const editable = computed(() => leaseCanEdit.value && !!record.value?.canEdit)
const dirty = computed(() => ownedDirty.value || (editIntake.value && JSON.stringify(intakeDraft.value) !== intakeBaseline.value) || !!unlockReason.value.trim())
const { canLeave } = useUnsavedChanges(dirty, blocked)
const session = useArtefactEditSession('business-case', { reload: loadProject, dirty, pending: blocked })
const leaseCanEdit = session.canEdit
const backTo = computed(() => `/toll-gates?project=${route.query.project || route.params.id}`)
const readOnlySubmitted = computed(() => !!record.value?.locked)
const approvalLabel = computed(() => {
  const current = record.value
  if (current?.reviewRequired) return 'On hold · Needs review'
  const approval = current?.approval
  if (!approval) return 'Pending'
  if (current.status === 'approved') return 'Approved'
  if (approval.step <= approval.seqLen) {
    const role = approval.seqRoles?.[approval.step - 1]
    return `${String(role || 'Pending').replaceAll('_', ' ')} · ${approval.statuses?.[role] || 'pending'}`
  }
  return `ELT: ${approval.parallel?.elt || 'pending'} · GSC Head: ${approval.parallel?.gsc_head || 'pending'}`
})
const submissionBlockers = computed(() => {
  const current = record.value
  if (!current) return []

  const blockers = []
  const intake = current.intake || {}
  const scope = current.scope || {}
  const financials = current.financials || {}
  const destinations = intake.location_strategy_custom === 'Y'
    ? intake.custom_location_strategies
    : intake.default_location_strategies
  const sourceCountries = Array.isArray(intake.countries) ? intake.countries : []
  const destinationSites = Array.isArray(destinations) ? destinations : []

  if (readOnlySubmitted.value) {
    return blockers
  }
  if (!current.canSubmit) blockers.push('You do not have permission to submit this Business Case.')
  if (scope.reviewRequired) {
    blockers.push('The Scope Statement is out of date because the Intake source data changed. Review the updated information and lock Scope again before submitting the Business Case.')
  } else if (current.sourceChanged || current.reviewRequired) {
    blockers.push('Review and save the changed Intake and Scope source data before submitting.')
  }
  if (dirty.value) blockers.push('Save the current Business Case changes first.')
  if (sourceCountries.length !== 1) {
    blockers.push(`Select exactly one source country (currently ${sourceCountries.length || 'none'} selected).`)
  }
  if (destinationSites.length !== 1) {
    blockers.push(`Select exactly one destination site (currently ${destinationSites.length || 'none'} selected).`)
  }
  if (!intake.target_start_date) blockers.push('Provide a Target start date in Project overview.')
  if (!intake.target_end_date) blockers.push('Provide a Target end date in Project overview.')
  if (!scope.migratableFteConfirmed || scope.migratableFte == null) blockers.push('Enter and confirm Migratable FTE in Scope.')
  if (!financials.ready) blockers.push('Refresh the financial calculation after completing the source data above.')
  ;(financials.errors || []).forEach((message) => blockers.push(message))
  detailFields.filter((field) => field.required).forEach((field) => {
    if (!String(details.value[field.key] || '').trim()) blockers.push(`Provide ${field.label}.`)
  })
  if (!current.canSubmit && !blockers.length) blockers.push('Save / refresh the sources and resolve the remaining submission requirements.')

  return [...new Set(blockers)]
})
useTopbarNotice(computed(() => {
  if (!record.value || loading.value) return null
  const blockers = submissionBlockers.value.map(message => ({ key: message, message }))
  const warnings = []
  if (record.value.sourceChanged || record.value.reviewRequired) {
    warnings.push({
      key: 'source-changed',
      message: editable.value
        ? 'Source data has changed or needs review. Review Intake, Scope and cost rates, then save / refresh sources before submitting. Narrative is retained.'
        : 'Source data has changed or needs review. An assigned Migration Manager or Super Admin must unlock this Business Case before it can be reviewed and resubmitted. Narrative is retained.',
    })
  }
  return blockers.length || warnings.length
    ? { heading: 'Business Case needs attention', blockersHeading: 'Before submitting', blockers, warnings }
    : null
}))
const intakeFields = [
  { key: 'project_name', label: 'Project name' }, { key: 'migration_type', label: 'Migration type' },
  { key: 'function_name', label: 'Function' }, { key: 'products', label: 'Products', list: true },
  { key: 'region', label: 'Region' }, { key: 'areas', label: 'Areas', list: true },
  { key: 'countries', label: 'Source countries', list: true },
  { key: 'default_location_strategies', label: 'Default destination sites', list: true },
  { key: 'custom_location_strategies', label: 'Custom destination sites', list: true },
  { key: 'location_strategy_custom', label: 'Custom location strategy' },
  { key: 'business_owner', label: 'Business owner' },
  { key: 'target_start_date', label: 'Target start date', type: 'date' },
  { key: 'target_end_date', label: 'Target end date', type: 'date' },
  { key: 'initial_rationale', label: 'Initial rationale' }
]
const readOnlyIntakeFields = new Set([
  'project_name', 'migration_type', 'function_name', 'products', 'region', 'areas',
  'countries', 'target_start_date', 'target_end_date'
])
function isReadOnlyIntakeField(key) {
  return readOnlyIntakeFields.has(key) || key === 'business_owner'
}
function resetIntake() {
  intakeDraft.value = Object.fromEntries(intakeFields.map(field => {
    const value = record.value?.intake?.[field.key]
    return [field.key, field.list ? [...(value || [])] : field.key === 'location_strategy_custom' ? (value ? 'Y' : 'N') : value ?? '']
  }))
  intakeBaseline.value = JSON.stringify(intakeDraft.value)
}
const intakeEditOrder = [
  'project_name', 'migration_type', 'function_name', 'products', 'region', 'areas',
  'countries', 'business_owner', 'location_strategy_custom', 'default_location_strategies',
  'custom_location_strategies', 'target_start_date', 'target_end_date', 'initial_rationale'
]
const visibleIntakeFields = computed(() => intakeEditOrder
  .map(key => intakeFields.find(field => field.key === key))
  .filter(field => field.key !== (intakeDraft.value.location_strategy_custom === 'Y' ? 'default_location_strategies' : 'custom_location_strategies')))
function choiceOptions(key) {
  const draft = intakeDraft.value
  const choices = {
    migration_type: migrationTypes.map(option => option.label),
    region: regions,
    areas: getAreasForRegion(draft.region),
    countries: getCountriesForAreas(draft.areas || []),
    function_name: functions,
    products: getProductsForFunction(draft.function_name),
    default_location_strategies: getDefaultLocationStrategiesForAreas(draft.areas || []),
    custom_location_strategies: customLocationStrategyOptions
  }
  return choices[key]
}
function displayOptions(key) {
  const choices = choiceOptions(key)
  const selected = intakeDraft.value[key]
  const values = Array.isArray(selected) ? selected : selected ? [selected] : []
  return [...choices.map(value => ({ value, label: value })),
    ...values.filter(value => !choices.includes(value)).map(value => ({ value, label: `${value} — unavailable, review required` }))]
}
const intakeIssues = computed(() => {
  const issues = []
  const original = record.value?.intake || {}
  for (const field of visibleIntakeFields.value) {
    const options = choiceOptions(field.key)
    if (!options) continue
    const value = intakeDraft.value[field.key]
    const values = field.list ? value || [] : value ? [value] : []
    if (values.some(item => !options.includes(item))) {
      issues.push(`${field.label} contains unavailable selections. Existing values are retained; select valid values when changing this field or its parent.`)
    }
  }
  if (intakeDraft.value.countries?.length > 1 ||
      intakeDraft.value[intakeDraft.value.location_strategy_custom === 'Y' ? 'custom_location_strategies' : 'default_location_strategies']?.length > 1) {
    issues.push('Financial calculation supports exactly one source country and one destination site. Multiple selections can be saved as a draft.')
  }
  if (intakeDraft.value.location_strategy_custom === 'Y' &&
      (!original.location_strategy_custom || JSON.stringify(intakeDraft.value.custom_location_strategies) !== JSON.stringify(original.custom_location_strategies))) {
    issues.push('New custom destination selections require approval at the Intake source before they can be used here.')
  }
  return issues
})
function changeIntakeChoice(key, event) {
  if (isReadOnlyIntakeField(key)) return
  const control = event.currentTarget
  const value = Array.isArray(event.detail) ? event.detail.map(option => option.value) : event.detail?.value ?? control.value
  if (JSON.stringify(value) === JSON.stringify(intakeDraft.value[key])) return
  const dependencies = { region: ['areas', 'countries', 'default_location_strategies'], areas: ['countries', 'default_location_strategies'], function_name: ['products'] }
  const affected = dependencies[key] || []
  if (affected.some(field => intakeDraft.value[field]?.length) &&
      !window.confirm('Changing this selection affects related fields. Their current values will be retained and marked for review until you select valid replacements. Continue?')) {
    control.value = intakeDraft.value[key]
    return
  }
  intakeDraft.value[key] = value
}
async function startIntakeEdit() {
  resetIntake()
  editIntake.value = true
  await nextTick()
  document.querySelector('.bc-section--editing mc-input')?.focus({ preventScroll: true })
}
function cancelIntakeEdit() {
  if (JSON.stringify(intakeDraft.value) !== intakeBaseline.value &&
      !window.confirm('Discard unsaved Intake source changes? Business Case changes will be retained.')) return
  editIntake.value = false
}
watch(editIntake, (enabled) => {
  if (!enabled) resetIntake()
})
async function loadProject() {
  if (await load(route.params.id)) {
    editIntake.value = false
    cancelUnlock()
    resetIntake()
    return true
  }
  return false
}
async function reload() {
  if (canLeave()) await loadProject()
}
async function persist(action) {
  if (!editable.value || blocked.value) return
  const extra = editIntake.value ? { intake: Object.fromEntries(intakeFields.filter(field => field.key !== 'business_owner').map(field => [
    field.key, field.list ? [...intakeDraft.value[field.key]] : field.key === 'location_strategy_custom' ? intakeDraft.value[field.key] === 'Y' : intakeDraft.value[field.key]
  ])) } : {}
  if (action === 'submit' && (!record.value.canSubmit || dirty.value)) return
  if (await save(action, extra)) {
    editIntake.value = false
    resetIntake()
  }
}
function cancelUnlock() {
  showUnlock.value = false
  unlockReason.value = ''
}
function openUnlockDialog() {
  unlockReason.value = ''
  showUnlock.value = true
}
async function unlock() {
  if (!leaseCanEdit.value || !record.value?.canUnlock || !unlockReason.value.trim() || blocked.value) return
  if (await save('unlock', { reason: unlockReason.value.trim() })) cancelUnlock()
}
function sourceValue(value) {
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  return Array.isArray(value) ? value.join(', ') || 'Not provided' : value === null || value === undefined || value === '' ? 'Not provided' : String(value)
}
const formatRateAmount = value => Number(value).toLocaleString(undefined, { maximumFractionDigits: 4 })
const formatUsdRate = value => Number(value).toLocaleString(undefined, { maximumFractionDigits: 8 })
const date = value => value ? new Date(value).toLocaleString() : '—'
const fileSize = value => value === null || value === undefined ? 'Unknown size' : `${Number(value).toLocaleString()} bytes`
async function loadCostRatesAccess() {
  const access = await fetchMyAttributesAccess()
  hasCostRatesTableAccess.value = canAccessAttributesTable(access, 'cost_rates')
  costRatesAccessChecked.value = true
}
async function refreshAfterRateSave() {
  await load(route.params.id, { preserve: true })
}
const projectRatesUrl = () => `/api/migration-dashboard/projects/${encodeURIComponent(route.params.id)}/business-case/cost-rates/`
async function loadProjectRates() {
  rateLoading.value = true
  rateError.value = ''
  try {
    const { data } = await axios.get(projectRatesUrl())
    projectRates.value = data.rows || []
    projectRateLocations.value = data.locations || []
    projectRateCanManage.value = !!data.canManage
  } catch (failure) {
    rateError.value = failure.response?.data?.error || failure.message || 'Project cost rates could not be loaded.'
  } finally {
    rateLoading.value = false
  }
}
async function openProjectRates() {
  showProjectRates.value = true
  rateNotice.value = ''
  await loadProjectRates()
}
function closeProjectRates() {
  if (projectRateDraftDirty.value && !window.confirm('Discard your unsaved cost rate changes?')) {
    showProjectRates.value = true
    return
  }
  showProjectRates.value = false
  projectRateDraft.value = null
}
function startProjectRateEdit(rate = null) {
  if (!projectRateCanManage.value || blocked.value || dirty.value || rateSaving.value) return
  const yearFromStartDate = Number(String(record.value?.intake?.target_start_date || '').slice(0, 4))
  projectRateDraft.value = rate ? {
    id: rate.id,
    updatedAt: rate.updatedAt,
    location: rate.location,
    jobLevel: rate.jobLevel,
    year: String(rate.year),
    annualCost: rate.annualCost,
    currency: rate.currency,
    usdRate: rate.usdRate,
    version: rate.version
  } : {
    location: projectRateLocations.value[0] || '',
    jobLevel: '',
    year: String(yearFromStartDate >= 2000 && yearFromStartDate <= 2200 ? yearFromStartDate : new Date().getFullYear()),
    annualCost: '',
    currency: 'USD',
    usdRate: '1',
    version: ''
  }
  projectRateDraftBaseline.value = JSON.stringify(projectRateDraft.value)
  rateError.value = ''
}
function cancelProjectRateEdit() {
  if (projectRateDraftDirty.value && !window.confirm('Discard your unsaved cost rate changes?')) return
  projectRateDraft.value = null
}
async function saveProjectRate() {
  const draft = projectRateDraft.value
  if (!draft || !projectRateCanManage.value || blocked.value || dirty.value || rateSaving.value) return
  rateSaving.value = true
  rateError.value = ''
  rateNotice.value = ''
  try {
    const payload = {
      location: draft.location,
      jobLevel: draft.jobLevel,
      year: Number(draft.year),
      annualCost: draft.annualCost,
      currency: draft.currency,
      usdRate: draft.usdRate,
      version: draft.version
    }
    if (draft.id) Object.assign(payload, { id: draft.id, updatedAt: draft.updatedAt })
    await axios.post(projectRatesUrl(), payload)
    projectRateDraft.value = null
    rateNotice.value = 'Cost rate saved. Business Case financials have been refreshed.'
    await load(route.params.id, { preserve: true })
    await loadProjectRates()
  } catch (failure) {
    rateError.value = failure.response?.data?.error || failure.message || 'The cost rate could not be saved.'
  } finally {
    rateSaving.value = false
  }
}
async function deleteProjectRate(rate) {
  if (!projectRateCanManage.value || blocked.value || dirty.value || rateSaving.value) return
  if (!window.confirm(`Delete the shared rate for ${rate.location}, ${rate.jobLevel}, ${rate.year}? This can affect other matching Business Cases.`)) return
  rateSaving.value = true
  rateError.value = ''
  rateNotice.value = ''
  try {
    await axios.delete(`${projectRatesUrl()}${rate.id}/`, { data: { updatedAt: rate.updatedAt } })
    rateNotice.value = 'Cost rate deleted. Business Case financials have been refreshed.'
    await load(route.params.id, { preserve: true })
    await loadProjectRates()
  } catch (failure) {
    rateError.value = failure.response?.data?.error || failure.message || 'The cost rate could not be deleted.'
  } finally {
    rateSaving.value = false
  }
}
function printPage() {
  document.querySelectorAll('.bc-rate-basis').forEach(element => { element.open = true })
  window.print()
}
onMounted(async () => {
  try {
    await loadIntakeOptions({ force: true })
  } catch (optionsError) {
    error.value = optionsError.message
  }
  await loadCostRatesAccess()
})
watch(() => route.params.id, () => {
  loadProject()
}, { immediate: true })
</script>

<style scoped>
.bc-print-only { display: none; }
@media print { .bc-print-only { display: block; } }
</style>
