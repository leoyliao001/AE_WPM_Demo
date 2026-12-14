<template>
  <PageShell
    title="People Consultation & Compliance"
    :show-heading="false"
    :back-to="backTo"
    back-label="Back to Artefact Delivery Dashboard"
    back-link-to-topbar
    full-width
    class="consultation-shell"
  >
    <main class="consultation-page">
      <div v-if="loading" class="page-state" role="status">
        <mc-loading-indicator size="medium" />
        <span>Loading People Consultation &amp; Compliance…</span>
      </div>
      <mc-notification
        v-if="error"
        appearance="error"
        fit="medium"
        heading="Unable to update checklist"
        :body="error"
        role="alert"
      >
        <mc-button v-if="!record" appearance="neutral" variant="outlined" label="Retry" @click="load" />
      </mc-notification>
      <mc-notification
        v-if="success"
        appearance="success"
        fit="medium"
        :body="success"
        role="status"
      />

      <template v-if="record && !loading">
        <ProjectEditSessionBar :session="session" />
        <header class="page-hero">
          <div class="hero-row">
            <div>
              <h1>People Consultation &amp; Compliance</h1>
              <mc-tag :appearance="overallStatusAppearance" fit="small" :label="overallStatus" />
              <p class="project-meta">
                <strong>{{ record.projectName }}</strong>
                <span>{{ record.migrationRequestId }}</span>
                <span>Phase: {{ record.phase }}</span>
                <span>{{ record.updatedAt ? `Last saved ${dateTime(record.updatedAt)}` : 'Not yet saved' }}</span>
                <span v-if="dirty">Unsaved changes</span>
              </p>
            </div>
            <div class="toolbar">
              <mc-button appearance="neutral" variant="outlined" fit="small" label="Export" :disabled="Boolean(busy)" @click="exportCsv" />
              <mc-button
                v-if="!record.locked"
                appearance="neutral"
                variant="outlined"
                fit="small"
                :label="busy === 'save' ? 'Saving…' : 'Save draft'"
                :loading="busy === 'save'"
                :disabled="!leaseCanEdit || Boolean(busy) || !dirtyItems"
                @click="save('save')"
              />
              <mc-button
                v-if="!record.locked"
                appearance="primary"
                fit="small"
                :label="busy === 'confirm' ? 'Confirming…' : 'Confirm checklist'"
                :loading="busy === 'confirm'"
                :disabled="!leaseCanEdit || Boolean(busy)"
                @click="save('confirm')"
              />
              <mc-button v-if="record.canUnlock" appearance="neutral" variant="outlined" fit="small"
                label="Unlock" :disabled="!leaseCanEdit || Boolean(busy)" @click="unlockChecklist" />
            </div>
          </div>
        </header>
        <p v-if="record.locked" class="footnote">Checklist locked by {{ record.lockedBy }} on {{ dateTime(record.lockedAt) }}. Unlock before making changes.</p>

        <section class="summary-grid" aria-label="Checklist summary">
          <article class="summary-card summary-card--green">
            <span class="summary-label">Items confirmed</span>
            <strong>{{ confirmedCount }} <small>of {{ record.items.length }}</small></strong>
            <span class="summary-foot">Evidence filed and frozen</span>
          </article>
          <article class="summary-card summary-card--orange">
            <span class="summary-label">Open items</span>
            <strong>{{ openCount }}</strong>
            <span class="summary-foot">Warning only, not blocking</span>
          </article>
          <article class="summary-card summary-card--gray">
            <span class="summary-label">Not applicable</span>
            <strong>{{ notApplicableCount }}</strong>
            <span class="summary-foot">Reason recorded for each</span>
          </article>
          <article class="summary-card summary-card--navy">
            <span class="summary-label">Next tollgate</span>
            <strong>TG2</strong>
            <span class="summary-foot">Plan sign-off</span>
          </article>
        </section>

        <section class="checklist-panel" aria-label="People consultation considerations">
          <div class="checklist-heading">
            <div>
              <h2>Consultation checklist</h2>
              <p>Select Review to update a consideration. Guidance is illustrative, not a formal policy requirement.</p>
            </div>
          </div>
          <div class="consideration-list">
            <article
              v-for="item in record.items"
              :key="item.id"
              class="consideration-card"
              :class="{ 'consideration-card--open': expandedItemId === item.id }"
            >
              <div class="consideration-summary">
                <span class="row-index">{{ record.items.indexOf(item) + 1 }}</span>
                <div class="consideration-summary__title">
                  <strong>{{ item.label }}</strong>
                  <span>{{ item.ownerName || item.ownerRole || 'No owner assigned' }}</span>
                </div>
                <div class="consideration-summary__status">
                  <span class="status-pill" :class="`status-pill--${item.applicable ? item.status : 'not_applicable'}`">
                    {{ item.applicable ? fieldLabel(item.status) : 'Not applicable' }}
                  </span>
                  <span v-if="item.evidenceFileName || item.evidenceUrl" class="evidence-indicator">Evidence provided</span>
                </div>
                <mc-button
                  v-if="item.confirmedAt && !record.locked"
                  type="button"
                  appearance="neutral"
                  variant="outlined"
                  fit="small"
                  label="Reopen"
                  :disabled="!leaseCanEdit || Boolean(busy)"
                  @click="reopen(item)"
                />
                <button
                  type="button"
                  class="review-toggle"
                  :aria-expanded="expandedItemId === item.id"
                  :aria-controls="`consultation-details-${item.id}`"
                  @click="toggleItem(item.id)"
                >{{ expandedItemId === item.id ? 'Close' : 'Review' }} {{ expandedItemId === item.id ? '▴' : '▾' }}</button>
              </div>
              <div
                v-if="expandedItemId === item.id"
                :id="`consultation-details-${item.id}`"
                class="consideration-details"
              >
                <p class="guidance-note">
                  <strong>Guidance:</strong> Record the owner, applicability, progress, evidence and outcome for this consideration.
                </p>
                <div class="consideration-fields">
                  <div class="field">
                    <mc-input
                      :id="`consultation-label-${item.id}`"
                      label="Consideration"
                      :value.prop="item.label"
                      :disabled="isFrozen(item)"
                      aria-label="Consideration"
                      maxlength="255"
                      fit="small"
                      width="full-width"
                      @input="item.label = $event.target.value"
                    />
                  </div>
                  <div class="field">
                    <mc-input
                      label="Owner role"
                      :value.prop="item.ownerRole"
                      :disabled="isFrozen(item) || !record.canManageOwners"
                      aria-label="Owner role"
                      maxlength="128"
                      placeholder="Role"
                      fit="small"
                      width="full-width"
                      @input="item.ownerRole = $event.target.value"
                    />
                  </div>
                  <div class="field">
                    <div class="person-picker">
                      <mc-input
                        :id="`consultation-owner-${item.id}`"
                        label="Owner name"
                        :value.prop="item.ownerName"
                        :disabled="isFrozen(item) || !record.canManageOwners"
                        aria-label="Owner name"
                        maxlength="255"
                        placeholder="Search by name or email…"
                        autocomplete="off"
                        fit="small"
                        width="full-width"
                        @input="searchPeople(item, $event)"
                      />
                      <div
                        v-if="activeSearchId === item.id && item.ownerName.trim().length >= 2"
                        class="person-results"
                        role="listbox"
                        aria-label="Owner candidates"
                      >
                        <div v-if="peopleSearching" class="person-results-state" role="status">Searching directory…</div>
                        <button
                          v-else
                          v-for="person in peopleResults"
                          :key="person.id"
                          type="button"
                          role="option"
                          @click="selectPerson(item, person)"
                        >
                          <strong>{{ person.name }}</strong><small>{{ person.email }}</small>
                        </button>
                        <div v-if="!peopleSearching && !peopleResults.length" class="person-results-state" role="status">
                          {{ peopleSearchError || 'No matching people found.' }}
                        </div>
                      </div>
                    </div>
                    <small v-if="item.ownerEmail" class="owner-email">{{ item.ownerEmail }}</small>
                  </div>
                  <div class="field">
                    <mc-select
                      label="Applicable?"
                      :value.prop="item.applicable ? 'yes' : 'no'"
                      :disabled="isFrozen(item)"
                      aria-label="Applicable"
                      fit="small"
                      width="full-width"
                      @optionselected="setApplicability(item, $event)"
                    >
                      <mc-option value="yes">Yes</mc-option>
                      <mc-option value="no">No</mc-option>
                    </mc-select>
                  </div>
                  <div class="field">
                    <mc-select
                      label="Progress"
                      :value.prop="item.status"
                      :disabled="isFrozen(item) || !item.applicable"
                      :class="`status-select status-select--${item.status}`"
                      aria-label="Status"
                      fit="small"
                      width="full-width"
                      @optionselected="setItemStatus(item, $event)"
                    >
                      <mc-option value="not_started">Not started</mc-option>
                      <mc-option value="in_progress">In progress</mc-option>
                      <mc-option v-if="item.status === 'confirmed' || canConfirmItem(item)" value="confirmed">
                        Confirmed
                      </mc-option>
                    </mc-select>
                  </div>
                  <div class="field">
                    <mc-input
                      label="Completion date"
                      :value.prop="item.statusDate"
                      :disabled="isFrozen(item) || !item.applicable"
                      type="date"
                      aria-label="Status date"
                      fit="small"
                      width="full-width"
                      @input="updateItemField(item, 'statusDate', $event)"
                    />
                  </div>
                  <div class="field">
                    <mc-input
                      label="Evidence link (optional)"
                      :value.prop="item.evidenceUrl"
                      :disabled="isFrozen(item)"
                      type="url"
                      aria-label="Evidence link"
                      maxlength="1000"
                      placeholder="https://…"
                      fit="small"
                      width="full-width"
                      @input="updateItemField(item, 'evidenceUrl', $event)"
                    />
                    <label class="file-link">
                      <mc-button
                        appearance="neutral"
                        variant="outlined"
                        fit="small"
                        :label="item.evidenceFileName || 'Attach file'"
                        :disabled="isFrozen(item) || busy"
                      />
                      <input
                        type="file"
                        accept=".msg,.pdf,.xlsx,.pptx"
                        :disabled="isFrozen(item) || busy"
                        @change="uploadFile(item, $event)"
                      />
                    </label>
                  </div>
                  <div class="field">
                    <mc-textarea
                      label="Outcome / evidence note"
                      :value.prop="item.outcomeNote"
                      :disabled="isFrozen(item)"
                      aria-label="Outcome note"
                      maxlength="500"
                      :rows="2"
                      placeholder="Short outcome note…"
                      fit="small"
                      width="full-width"
                      @input="updateItemField(item, 'outcomeNote', $event)"
                    />
                    <a
                      v-if="item.evidenceFileName"
                      class="evidence-link"
                      :href="item.evidenceUrlForDownload"
                      target="_blank"
                      rel="noopener noreferrer"
                    >View {{ item.evidenceFileName }}</a>
                    <a
                      v-else-if="item.evidenceUrl"
                      class="evidence-link"
                      :href="item.evidenceUrl"
                      target="_blank"
                      rel="noopener noreferrer"
                    >View evidence</a>
                  </div>
                  <div v-if="!item.applicable" class="field field--wide">
                    <mc-textarea
                      label="Reason if not applicable"
                      :value.prop="item.naReason"
                      :disabled="isFrozen(item)"
                      aria-label="Reason not applicable"
                      maxlength="500"
                      :rows="2"
                      placeholder="Explain why this does not apply…"
                      fit="small"
                      width="full-width"
                      @input="updateItemField(item, 'naReason', $event)"
                    />
                  </div>
                </div>
                <p v-if="!record.locked && !item.confirmedAt" class="save-hint">
                  Save draft saves changes across the checklist. Confirm checklist also saves and locks it.
                  Evidence files are saved immediately when uploaded.
                </p>
                <div v-if="!record.locked && !item.confirmedAt && !item.ownerName" class="detail-actions">
                  <mc-button
                    type="button"
                    appearance="primary"
                    variant="outlined"
                    fit="small"
                    label="Assign owner"
                    :disabled="isFrozen(item) || !record.canManageOwners"
                    @click="focusField(`consultation-owner-${item.id}`)"
                  />
                </div>
              </div>
            </article>
          </div>
          <mc-notification
            class="owner-permission-note"
            appearance="info"
            fit="small"
          :body="record.isMigrationManager
            ? 'You are assigned as the current project Migration Manager and can maintain consideration owners.'
            : record.canManageOwners
              ? 'You can maintain consideration owners as the project requestor or a Stakeholder Registration administrator.'
              : 'Consideration owners are maintained by the current project Migration Manager.'"
          />
          <div v-if="adding && !record.locked" class="add-row-form">
            <mc-input
              label="New consideration"
              :value.prop="newLabel"
              maxlength="255"
              placeholder="New consideration name"
              fit="small"
              width="full-width"
              :disabled="!leaseCanEdit || Boolean(busy)"
              @input="newLabel = $event.target.value"
            />
            <mc-button type="button" appearance="primary" fit="small" label="Add" :disabled="!leaseCanEdit || Boolean(busy) || !newLabel.trim()" @click="addConsideration" />
            <mc-button type="button" appearance="neutral" variant="outlined" fit="small" label="Cancel" :disabled="Boolean(busy)" @click="adding = false; newLabel = ''" />
          </div>
          <mc-button v-else-if="!record.locked" type="button" class="add-link" appearance="primary" variant="outlined" fit="small" label="+ Add consideration" :disabled="!leaseCanEdit || Boolean(busy)" @click="adding = true" />
          <p class="footnote">Confirmed items are frozen as tollgate evidence. Reopening an item or unlocking the checklist requires a reason.</p>
        </section>

        <details class="audit-panel">
          <summary>Audit history · {{ record.auditLog.length }} changes</summary>
          <div class="table-scroll">
            <table class="consultation-table audit-table">
              <thead><tr><th>Consideration</th><th>Field</th><th>Old value</th><th>New value</th><th>User</th><th>Date</th><th>Reason</th></tr></thead>
              <tbody>
                <tr v-for="(entry, index) in record.auditLog" :key="`${entry.at}-${index}`">
                  <td>{{ entry.item }}</td><td>{{ fieldLabel(entry.field) }}</td><td>{{ entry.old }}</td>
                  <td>{{ entry.new }}</td><td>{{ entry.user }}</td><td>{{ dateTime(entry.at) }}</td><td>{{ entry.reason }}</td>
                </tr>
                <tr v-if="!record.auditLog.length"><td colspan="7" class="empty-row">Changes appear here after the first save.</td></tr>
              </tbody>
            </table>
          </div>
        </details>
      </template>
    </main>
  </PageShell>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute } from 'vue-router'
import axios from 'axios'
import PageShell from '../components/PageShell.vue'
import ProjectEditSessionBar from '../components/ProjectEditSessionBar.vue'
import { useArtefactEditSession } from '../composables/useArtefactEditSession.js'
import { useTopbarNotice } from '../composables/useTopbarNotice.js'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-input'
import '@maersk-global/mds-components-core/mc-loading-indicator'
import '@maersk-global/mds-components-core/mc-notification'
import '@maersk-global/mds-components-core/mc-option'
import '@maersk-global/mds-components-core/mc-select'
import '@maersk-global/mds-components-core/mc-tag'
import '@maersk-global/mds-components-core/mc-textarea'

const route = useRoute()
const projectId = computed(() => String(route.params.id || ''))
const backTo = computed(() => `/toll-gates?project=${encodeURIComponent(projectId.value)}`)
const record = ref(null)
const loading = ref(false)
const busy = ref('')
const error = ref('')
const success = ref('')
const baseline = ref('')
const adding = ref(false)
const newLabel = ref('')
const expandedItemId = ref('')
const activeSearchId = ref('')
const peopleResults = ref([])
const peopleSearching = ref(false)
const peopleSearchError = ref('')
let searchTimer
let peopleSearchRequest = 0

const content = data => JSON.stringify(data?.items || [])
const dirtyItems = computed(() => Boolean(record.value) && content(record.value) !== baseline.value)
const dirty = computed(() => dirtyItems.value || Boolean(newLabel.value.trim()))
const confirmedCount = computed(() => record.value?.items.filter(item => item.status === 'confirmed').length || 0)
const notApplicableCount = computed(() => record.value?.items.filter(item => !item.applicable).length || 0)
const openCount = computed(() => record.value?.items.filter(item => item.applicable && item.status !== 'confirmed').length || 0)
const overallStatus = computed(() => {
  if (record.value?.locked) return 'Locked'
  if (record.value?.started || dirty.value) return 'In progress'
  return 'Not started'
})
const overallStatusAppearance = computed(() => {
  if (overallStatus.value === 'Locked') return 'success'
  if (overallStatus.value === 'In progress') return 'warning'
  return 'neutral'
})
useTopbarNotice(computed(() => {
  if (!record.value || loading.value || !openCount.value) return null
  return {
    heading: 'People Consultation & Compliance needs attention',
    warnings: [{
      key: 'open-items',
      message: `${openCount.value} ${openCount.value === 1 ? 'item is' : 'items are'} still open ahead of the TG2 review. Open items do not block checklist confirmation.`,
    }],
  }
}))

async function load() {
  const id = projectId.value
  if (!id) return false
  loading.value = true
  error.value = ''
  success.value = ''
  record.value = null
  adding.value = false
  newLabel.value = ''
  try {
    const { data } = await axios.get(`/api/migration-dashboard/projects/${id}/people-consultation-compliance/`)
    if (id === projectId.value) {
      record.value = data
      baseline.value = content(data)
    }
    return id === projectId.value
  } catch (caught) {
    if (id === projectId.value) error.value = caught.response?.data?.error || 'Unable to load the checklist.'
    return false
  } finally {
    if (id === projectId.value) loading.value = false
  }
}

async function save(action) {
  if (!leaseCanEdit.value || !record.value || record.value.locked || busy.value) return
  if (action === 'confirm' && newLabel.value.trim()) {
    error.value = 'Add or cancel the pending consideration before confirming.'
    return
  }
  const invalidConfirmed = record.value.items.find(
    item => item.status === 'confirmed' && !canConfirmItem(item)
  )
  if (invalidConfirmed) {
    error.value = `${invalidConfirmed.label} needs a date and evidence or an outcome before it can be confirmed.`
    return
  }
  if (action === 'confirm' && openCount.value && !window.confirm(`${openCount.value} item(s) are still open. Confirm and lock the checklist anyway?`)) return
  busy.value = action
  error.value = ''
  success.value = ''
  try {
    const { data } = await session.write('post',
      `/api/migration-dashboard/projects/${projectId.value}/people-consultation-compliance/`,
      { revision: record.value.revision, action, items: record.value.items, openItemsAcknowledged: action === 'confirm' && openCount.value > 0 }
    )
    record.value = data
    baseline.value = content(data)
    success.value = action === 'confirm'
      ? `Checklist version ${data.version} confirmed and locked. Open items remain a warning.`
      : 'Checklist draft saved.'
  } catch (caught) {
    error.value = caught.response?.data?.error || 'Unable to save. Your inputs are retained.'
  } finally {
    busy.value = ''
  }
}

function changeApplicability(item) {
  if (item.applicable) {
    item.status = 'not_started'
    item.naReason = ''
  } else {
    item.status = 'not_applicable'
    item.statusDate = ''
  }
}

function setApplicability(item, event) {
  const value = event?.detail?.value ?? event?.detail ?? event?.target?.value
  item.applicable = value === true || value === 'yes'
  changeApplicability(item)
}

function canConfirmItem(item) {
  return Boolean(
    item.applicable &&
    item.statusDate &&
    (item.evidenceFileName || item.evidenceUrl.trim() || item.outcomeNote.trim())
  )
}

function setItemStatus(item, event) {
  const value = event?.detail?.value ?? event?.detail ?? event?.target?.value
  if (value === 'confirmed' && !canConfirmItem(item)) return
  item.status = value
}

function updateItemField(item, field, event) {
  item[field] = event?.target?.value ?? ''
  if (item.status === 'confirmed' && !canConfirmItem(item)) {
    item.status = 'in_progress'
  }
}

async function addConsideration() {
  if (!leaseCanEdit.value) return
  const label = newLabel.value.trim()
  if (!label || busy.value || record.value?.locked) return
  if (dirtyItems.value) {
    error.value = 'Save your changes before adding a consideration.'
    return
  }
  busy.value = 'add'
  error.value = ''
  try {
    const { data } = await session.write('post',
      `/api/migration-dashboard/projects/${projectId.value}/people-consultation-compliance/`,
      { revision: record.value.revision, action: 'add_item', id: crypto.randomUUID(), label }
    )
    record.value = data
    baseline.value = content(data)
    adding.value = false
    newLabel.value = ''
    success.value = 'Consideration added.'
  } catch (caught) {
    error.value = caught.response?.data?.error || 'Unable to add this consideration.'
  } finally {
    busy.value = ''
  }
}

async function reopen(item) {
  if (!leaseCanEdit.value) return
  if (record.value?.locked || busy.value) return
  if (dirty.value) {
    error.value = 'Save your changes before reopening a consideration.'
    return
  }
  const reason = window.prompt(`Why are you reopening "${item.label}"?`)
  if (!reason?.trim()) return
  busy.value = 'reopen'
  error.value = ''
  success.value = ''
  try {
    const { data } = await session.write('post',
      `/api/migration-dashboard/projects/${projectId.value}/people-consultation-compliance/`,
      { revision: record.value.revision, action: 'reopen', id: item.id, reason: reason.trim() }
    )
    record.value = data
    baseline.value = content(data)
    success.value = `${item.label} reopened. The reason is in the audit history.`
  } catch (caught) {
    error.value = caught.response?.data?.error || 'Unable to reopen this consideration.'
  } finally {
    busy.value = ''
  }
}

async function unlockChecklist() {
  if (!leaseCanEdit.value || !record.value?.canUnlock || busy.value) return
  const reason = window.prompt('Why are you unlocking the checklist?')
  if (!reason?.trim()) return
  busy.value = 'unlock'
  error.value = ''
  success.value = ''
  try {
    const { data } = await session.write('post',
      `/api/migration-dashboard/projects/${projectId.value}/people-consultation-compliance/`,
      { revision: record.value.revision, action: 'unlock', reason: reason.trim() }
    )
    record.value = data
    baseline.value = content(data)
    success.value = 'Checklist unlocked. Confirmed items remain frozen until individually reopened.'
  } catch (caught) {
    error.value = caught.response?.data?.error || 'Unable to unlock the checklist.'
  } finally {
    busy.value = ''
  }
}

async function uploadFile(item, event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || isFrozen(item) || busy.value) return
  busy.value = `upload-${item.id}`
  error.value = ''
  success.value = ''
  const form = new FormData()
  form.append('file', file)
  form.append('revision', String(record.value.revision))
  const localItems = record.value.items.map(existing => ({ ...existing }))
  try {
    const { data } = await session.write('post',
      `/api/migration-dashboard/projects/${projectId.value}/people-consultation-compliance/evidence/${item.pk}/`,
      form
    )
    const savedItem = data.items.find(existing => existing.id === item.id)
    record.value = {
      ...data,
      items: localItems.map(existing => existing.id === item.id
        ? {
            ...existing,
            evidenceFileName: savedItem.evidenceFileName,
            evidenceUrlForDownload: savedItem.evidenceUrlForDownload,
            audit: savedItem.audit
          }
        : existing)
    }
    baseline.value = content(data)
    success.value = 'Evidence uploaded.'
  } catch (caught) {
    error.value = caught.response?.data?.error || 'Unable to upload evidence.'
  } finally {
    busy.value = ''
  }
}

function searchPeople(item, event) {
  item.ownerName = event?.target?.value ?? event?.detail?.value ?? ''
  if (!record.value?.canManageOwners) return
  item.ownerUserId = ''
  item.ownerEmail = ''
  activeSearchId.value = item.id
  const query = item.ownerName.trim()
  const requestId = ++peopleSearchRequest
  window.clearTimeout(searchTimer)
  peopleResults.value = []
  peopleSearchError.value = ''
  peopleSearching.value = false
  if (query.length < 2) {
    activeSearchId.value = ''
    peopleResults.value = []
    return
  }
  peopleSearching.value = true
  searchTimer = window.setTimeout(async () => {
    try {
      const { data } = await axios.get(
        `/api/migration-dashboard/projects/${projectId.value}/people-consultation-compliance/people/`,
        { params: { q: query } }
      )
      if (
        requestId === peopleSearchRequest &&
        activeSearchId.value === item.id &&
        item.ownerName.trim() === query
      ) {
        peopleResults.value = data.rows || []
      }
    } catch (caught) {
      if (requestId === peopleSearchRequest && activeSearchId.value === item.id) {
        peopleSearchError.value = caught.response?.data?.error || 'Unable to search the people directory.'
      }
    } finally {
      if (requestId === peopleSearchRequest && activeSearchId.value === item.id) {
        peopleSearching.value = false
      }
    }
  }, 250)
}

function selectPerson(item, person) {
  ++peopleSearchRequest
  window.clearTimeout(searchTimer)
  item.ownerUserId = person.id
  item.ownerName = person.name
  item.ownerEmail = person.email
  activeSearchId.value = ''
  peopleResults.value = []
  peopleSearching.value = false
  peopleSearchError.value = ''
}

function isFrozen(item) {
  if (!leaseCanEdit.value) return true
  return Boolean(record.value?.locked || item.confirmedAt || busy.value)
}

function focusField(id) {
  document.getElementById(id)?.focus()
}

function toggleItem(id) {
  expandedItemId.value = expandedItemId.value === id ? '' : id
}

function exportCsv() {
  const rows = [
    ['Consideration', 'Owner role', 'Owner', 'Owner email', 'Applicable', 'Status', 'Date', 'Evidence link', 'Evidence file', 'Outcome / reason'],
    ...record.value.items.map(item => [
      item.label, item.ownerRole, item.ownerName, item.ownerEmail, item.applicable ? 'Yes' : 'No',
      item.status.replaceAll('_', ' '), item.statusDate, item.evidenceUrl, item.evidenceFileName,
      item.applicable ? item.outcomeNote : item.naReason
    ])
  ]
  const csv = rows.map(row => row.map(value => `"${String(value ?? '').replaceAll('"', '""')}"`).join(',')).join('\r\n')
  const url = URL.createObjectURL(new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' }))
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `people-consultation-${record.value.migrationRequestId}.csv`
  anchor.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function fieldLabel(value) {
  return value.replaceAll('_', ' ').replace(/\b\w/g, character => character.toUpperCase())
}

function dateTime(value) {
  return value ? new Date(value).toLocaleString('en-GB') : ''
}

function canLeave() {
  return !busy.value && (!dirty.value || window.confirm('Leave without saving your checklist changes?'))
}
function beforeUnload(event) {
  if (dirty.value || busy.value) {
    event.preventDefault()
    event.returnValue = ''
  }
}
onBeforeRouteLeave(canLeave)
onBeforeRouteUpdate((to, from) => to.params.id === from.params.id || canLeave())
const session = useArtefactEditSession('people-consultation-compliance', { reload: load, dirty, pending: computed(() => loading.value || Boolean(busy.value)) })
const leaseCanEdit = session.canEdit
window.addEventListener('beforeunload', beforeUnload)
watch(projectId, load, { immediate: true })
onBeforeUnmount(() => {
  window.clearTimeout(searchTimer)
  window.removeEventListener('beforeunload', beforeUnload)
})
</script>

<style scoped>
.consultation-page {
  --ink: #17283e;
  --muted: #647086;
  --line: #d7dfeb;
  --blue: #1464dc;
  width: 100%;
  padding: 8px 0 32px;
  color: var(--ink);
  font-size: 13px;
}
.consultation-shell :deep(.page-content) {
  padding-left: 24px;
  padding-right: 24px;
}
.checklist-panel, .audit-panel {
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #fff;
  box-shadow: 0 2px 7px #17283e0d;
}
.page-hero { padding: 8px 0 0; }
.hero-row { display: flex; align-items: flex-start; justify-content: space-between; gap: 18px; }
h1 { margin: 0 0 8px; font-size: 27px; letter-spacing: -.3px; }
.state-chip, .status-select {
  display: inline-block;
  border: 0;
  border-radius: 16px;
  padding: 5px 12px;
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
}
.state-chip { background: #fff2dd; color: #a46100; }
.state-chip--confirmed { background: #e4f4e9; color: #267343; }
.state-chip--not_started { background: #edf0f4; color: #657185; }
.project-meta { display: flex; flex-wrap: wrap; gap: 5px 12px; margin: 7px 0 0; color: var(--muted); font-size: 11px; }
.project-meta strong { color: #35445a; }
.project-meta span + span { padding-left: 12px; border-left: 1px solid var(--line); }
.toolbar { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
.warning-banner { display: flex; align-items: center; gap: 10px; margin: 10px 0; padding: 11px 14px; border: 1px solid #f1c979; border-left: 4px solid #f39427; border-radius: 7px; background: #fff5e3; color: #905506; font-size: 12px; line-height: 1.5; }
.warning-icon, .warning-count { display: grid; flex: 0 0 20px; width: 20px; height: 20px; place-items: center; border-radius: 50%; background: #f39427; color: #fff; font-weight: 700; }
.warning-count { margin-left: auto; }
.summary-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin: 12px 0 16px; }
.summary-card { display: grid; grid-template-columns: 1fr auto; min-height: 76px; align-content: center; padding: 12px 14px; border: 1px solid var(--line); border-left: 4px solid #122b49; border-radius: 8px; background: #fff; }
.summary-card--green { border-left-color: #23944f; }
.summary-card--orange { border-left-color: #f39427; }
.summary-card--gray { border-left-color: #9299a5; }
.summary-card--navy { border-left-color: #102b4b; }
.summary-label { grid-column: 1 / -1; color: #697386; font-size: 10px; font-weight: 700; text-transform: uppercase; }
.summary-card strong { align-self: center; margin-top: 4px; font-size: 25px; }
.summary-card--green strong { color: #23944f; }
.summary-card--orange strong { color: #e87511; }
.summary-card strong small { color: #667187; font-size: 10px; font-weight: 400; }
.summary-foot { align-self: end; color: var(--muted); font-size: 10px; text-align: right; }
.checklist-panel { padding: 18px; }
.checklist-heading { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 14px; }
.checklist-heading h2 { margin: 0 0 5px; font-size: 19px; }
.checklist-heading p { margin: 0; color: var(--muted); font-size: 12px; }
.consideration-list { display: grid; gap: 10px; }
.consideration-card { overflow: visible; border: 1px solid var(--line); border-radius: 9px; background: #fff; }
.consideration-card:nth-child(even) { background: #fbfcfe; }
.consideration-card--open { border-color: #9dc5e2; box-shadow: 0 2px 8px #17324712; }
.consideration-summary { display: flex; align-items: center; gap: 14px; min-height: 72px; padding: 13px 15px; }
.row-index { display: grid; flex: 0 0 34px; width: 34px; height: 34px; place-items: center; border-radius: 8px; background: #eaf2f7; color: #30546a; font-size: 12px; font-weight: 700; }
.consideration-summary__title { display: grid; flex: 2 1 220px; gap: 5px; min-width: 170px; }
.consideration-summary__title strong { color: #23384d; font-size: 14px; }
.consideration-summary__title span { color: var(--muted); font-size: 11px; }
.consideration-summary__status { display: grid; flex: 0 1 160px; justify-items: start; gap: 5px; }
.status-pill { display: inline-flex; align-items: center; border-radius: 20px; padding: 5px 10px; background: #eef1f4; color: #526676; font-size: 11px; font-weight: 700; white-space: nowrap; }
.status-pill--confirmed { background: #dcf5e8; color: #17623a; }
.status-pill--in_progress { background: #fff1d5; color: #835700; }
.status-pill--not_started { background: #eaf2f7; color: #30546a; }
.status-pill--not_applicable { background: #eee8fa; color: #59418a; }
.evidence-indicator { color: #17623a; font-size: 10px; }
.review-toggle { flex: 0 0 auto; border: 1px solid #a9c2d0; border-radius: 7px; padding: 9px 13px; background: #fff; color: #064f72; font: inherit; font-weight: 700; cursor: pointer; }
.review-toggle:hover { background: #e7f5fa; }
.review-toggle:focus-visible { outline: 3px solid #3caee1; outline-offset: 2px; }
.consideration-details { padding: 18px; border-top: 1px solid var(--line); background: #f8fbfd; }
.guidance-note { margin: 0 0 16px; padding: 11px 13px; border-radius: 7px; background: #eaf7fc; color: #34445b; font-size: 12px; }
.consideration-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px 18px; }
.field { min-width: 0; }
.field--wide { grid-column: 1 / -1; }
.owner-email { display: block; margin-top: 3px; color: var(--muted); overflow-wrap: anywhere; }
.person-picker { position: relative; }
.person-results { position: absolute; z-index: 4; top: 100%; left: 0; width: max(210px, 100%); max-height: 180px; overflow-y: auto; border: 1px solid var(--line); border-radius: 5px; background: #fff; box-shadow: 0 4px 14px #17283e20; }
.person-results button { display: flex; width: 100%; flex-direction: column; gap: 3px; padding: 8px; border: 0; border-bottom: 1px solid #eef0f4; background: #fff; color: var(--ink); text-align: left; cursor: pointer; }
.person-results button:hover { background: #f3f7ff; }
.person-results small { color: var(--muted); }
.person-results-state { padding: 9px 10px; color: var(--muted); font-size: 12px; }
.status-select { cursor: pointer; }
.file-link { display: inline-block; margin: 8px 0 0; color: var(--blue); cursor: pointer; }
.file-link input { position: absolute; width: 1px; height: 1px; opacity: 0; }
.evidence-link { display: block; margin: 3px 0; color: var(--blue); text-decoration: none; }
.save-hint { color: var(--muted); font-size: 12px; margin: 16px 0 0; }
.detail-actions { display: flex; gap: 9px; margin-top: 16px; flex-wrap: wrap; }
.add-link { display: block; margin: 12px 0 0 auto; }
.add-row-form { display: flex; align-items: flex-end; gap: 8px; margin: 12px 0 0; }
.add-row-form mc-input { flex: 1; max-width: 360px; }
.footnote { margin: 12px 0 0; color: var(--muted); font-size: 11px; }
.owner-permission-note { display: block; margin-top: 12px; }
.audit-panel { margin-top: 14px; padding: 14px 16px; }
.audit-panel summary { color: #47546b; font-size: 13px; font-weight: 700; cursor: pointer; }
.table-scroll { overflow-x: auto; }
.consultation-table { width: 100%; min-width: 850px; margin-top: 10px; border-collapse: collapse; text-align: left; font-size: 11px; }
.consultation-table th { padding: 9px 8px; background: #f0f3f8; color: #606b7f; font-size: 10px; white-space: nowrap; }
.consultation-table td { padding: 8px; border-bottom: 1px solid #dce3ed; vertical-align: top; }
.audit-table td { max-width: 240px; overflow-wrap: anywhere; }
.empty-row { margin: 12px 0 0; color: var(--muted); text-align: center; }
.notice { margin: 6px 0; padding: 10px 12px; border-radius: 5px; background: #eef4fa; color: #34445b; font-size: 12px; }
.notice--error { background: #fff0ed; color: #a3332c; }
.notice--success { background: #e8f6ee; color: #176345; }
@media (max-width: 760px) {
  .consultation-page { padding: 0 0 24px; }
  .consultation-shell :deep(.page-content) {
    padding-left: 12px;
    padding-right: 12px;
  }
  .hero-row { flex-direction: column; }
  .toolbar { justify-content: flex-start; }
  .page-hero { padding: 8px 0 0; }
  h1 { font-size: 23px; }
  .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .project-meta { gap: 5px 8px; }
  .checklist-panel { padding: 14px; }
  .checklist-heading { align-items: flex-start; flex-direction: column; }
  .consideration-summary { flex-wrap: wrap; gap: 10px; padding: 12px; }
  .consideration-summary__title { flex-basis: calc(100% - 48px); }
  .consideration-summary__status { flex: 1 1 140px; margin-left: 44px; }
  .consideration-details { padding: 13px; }
  .consideration-fields { grid-template-columns: 1fr; gap: 12px; }
  .field--wide { grid-column: auto; }
  .add-row-form { align-items: stretch; flex-direction: column; }
  .add-row-form mc-input { max-width: none; }
}
</style>
