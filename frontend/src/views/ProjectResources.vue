<template>
  <PageShell title="Resources" :show-heading="false" :back-to="backTo" :back-label="backLabel" back-link-to-topbar full-width class="resources-shell">
    <div class="pa-page pa-resources-page">
      <div v-if="loading" class="pa-panel" role="status">Loading project resources...</div>
      <div v-if="error" class="pa-feedback pa-feedback--error" role="alert">{{ error }} <button v-if="!record" class="pa-text-button" @click="load">Retry</button></div>
      <div v-if="success" class="pa-feedback pa-feedback--success" role="status">{{ success }}</div>
      <template v-if="record && !loading">
        <header class="pa-hero">
          <div class="pa-heading">
            <div><p class="pa-eyebrow">Initiate / People &amp; capacity</p><h1>Resources</h1><span class="pa-status" :class="`pa-status--${record.status}`">{{ record.status.replaceAll('_', ' ') }}</span></div>
            <div class="pa-actions compact-actions">
              <ProjectEditSessionBar :session="session" inline />
              <mc-button v-if="record.frozen && record.permissions.reopen" appearance="primary" label="Unlock Resources" :disabled="!leaseCanEdit || !!busy" @click="openUnlockDialog" />
              <mc-button v-if="!record.frozen && (record.permissions.edit || record.permissions.area)" appearance="neutral" variant="outlined" label="Save draft" :disabled="!editable || cohortMode" @click="save()" />
              <mc-button v-if="!record.frozen && record.permissions.edit" appearance="primary" label="Complete Artefact" :disabled="!editable || cohortMode || !ready" @click="save('submit')" />
            </div>
          </div>
          <div class="pa-project-meta"><strong>{{ record.projectName }}</strong><span>{{ record.migrationRequestId }}</span><span>{{ record.products.join(', ') || 'No product' }} / {{ record.region }}</span><span>{{ dirty ? 'Unsaved changes' : record.updatedAt ? `Last saved ${dateTime(record.updatedAt)}` : 'Not yet saved' }}</span></div>
          <div class="pa-tabs" role="tablist" aria-label="Resource views"><button v-for="item in tabs" :key="item.id" role="tab" :aria-selected="tab === item.id" @click="selectTab(item.id)">{{ item.label }}</button></div>
          <div class="pa-metrics">
            <article v-for="metric in metrics" :key="metric.label" class="pa-metric" :class="[`pa-metric--${metric.tone}`, { 'pa-metric--risk': metric.risk && metric.value > 0 }]">
              <span class="pa-metric-icon" aria-hidden="true"><mc-icon :icon="metric.icon" color="var(--pa-metric-accent)" size="24" /></span>
              <div class="pa-metric-content"><span class="pa-metric-label">{{ metric.label }}<mc-icon class="pa-metric-info" icon="mi-information" size="14" :title="metric.note" :aria-label="metric.note" role="img" /></span><strong>{{ metric.value }}</strong></div>
            </article>
            <article v-if="tab !== 'area'" class="pa-jl-card" aria-label="Job level scope summary">
              <h2 class="pa-jl-card__title">JL</h2>
              <div class="pa-jl-card__levels">
                <div v-for="level in jlSummary" :key="level.name" class="pa-jl-card__level" :class="`pa-jl-card__level--${level.tone}`">
                  <span>{{ level.name }}</span>
                  <strong>{{ level.selected }}<span>/{{ level.total ?? '—' }}</span></strong>
                </div>
              </div>
              <p class="pa-jl-card__caption">Selected / Scope Statement</p>
            </article>
          </div>
        </header>
        <aside v-if="record.cohortMode === 'default'" class="pa-default-cohort" aria-label="Default cohort notice">
          <strong>{{ record.defaultCohortName }} is active</strong>
          <p>All resource positions start in this cohort, and Gantt uses it immediately. To split positions, use <b>Create Cohort</b> in Execution. Once the first custom cohort is saved, positions you did not select become unassigned.</p>
        </aside>
        <section v-if="tab === 'execution' && (canEdit || cohorts.length)" class="pa-panel pa-cohort-panel" aria-label="Cohort management">
          <div class="pa-section-heading">
            <div>
              <p class="pa-eyebrow">Execution grouping</p>
              <div class="pa-cohort-title">
                <h2>Cohorts</h2>
                <span class="pa-cohort-help">
                  <button type="button" class="pa-cohort-help__trigger" aria-describedby="pa-cohort-help-tooltip">Cohort guide</button>
                  <span id="pa-cohort-help-tooltip" class="pa-cohort-help__tooltip" role="tooltip">
                    <strong>What cohorts do</strong>
                    <p>Cohorts group resource positions that belong to the same hiring or onboarding group. Positions stay as separate resource rows.</p>
                    <strong>How to create one</strong>
                    <ol>
                      <li>Select <b>Create Cohort</b> and enter a cohort name. The cohort appears in Gantt as soon as it is saved.</li>
                      <li>Tick one or more unassigned positions in the Execution table.</li>
                      <li>Select <b>Create Cohort</b> again. The cohort is saved to this project automatically.</li>
                    </ol>
                    <strong>Manage cohorts</strong>
                    <p>Each position can belong to one cohort. Keep at least one cohort before completing the Resources artefact. <b>Complete Milestone</b> still records the Actual date for the selected cohort, but is not required for Gantt planning.</p>
                  </span>
                </span>
              </div>
            </div>
            <mc-button v-if="canEdit" class="pa-cohort-start" type="button" appearance="primary" icon="plus" label="Create Cohort" :disabled="cohortMode || !!busy" @click="startCohortCreation" />
          </div>
          <div v-if="cohorts.length && !replacingDefaultCohort" class="pa-cohort-list">
            <div v-for="(cohort, index) in cohorts" :key="cohort.name" class="pa-cohort-chip" :style="{ '--cohort-accent': cohortColor(index) }">
              <span><strong>{{ cohort.name }}</strong><small>{{ cohort.rows.length }} position{{ cohort.rows.length === 1 ? '' : 's' }}</small></span>
              <button v-if="canEdit && record.cohortMode === 'custom'" type="button" :disabled="cohortMode || !!busy" :aria-label="`Rename ${cohort.name}`" @click="openRenameDialog(cohort.name)">Rename</button>
              <button v-if="canEdit && record.cohortMode === 'custom'" type="button" :disabled="cohortMode || !!busy" :aria-label="`Delete ${cohort.name}`" @click="deleteCohort(cohort)">Delete</button>
            </div>
          </div>
          <p class="pa-note">{{ replacingDefaultCohort ? cohortSelection.length : assignedRowCount }} / {{ record.rows.length }} positions assigned · {{ replacingDefaultCohort ? record.rows.length - cohortSelection.length : unassignedRows.length }} not yet in a cohort</p>
          <div v-if="cohortMode" class="pa-cohort-builder">
            <label>Cohort name<input v-model="cohortDraftName" maxlength="120" aria-label="Cohort name" /></label>
            <span>Select resource positions in the Execution table below.</span>
            <strong>{{ cohortSelection.length }} position{{ cohortSelection.length === 1 ? '' : 's' }} selected</strong>
            <div>
              <mc-button type="button" appearance="neutral" variant="outlined" fit="small" label="Cancel" :disabled="!!busy" @click="cancelCohortCreation" />
              <mc-button type="button" appearance="primary" fit="small" label="Create Cohort" :disabled="!!busy" @click="createCohort" />
            </div>
            <ul v-if="cohortBlockers.length" class="pa-cohort-warnings" role="alert">
              <li v-for="message in cohortBlockers" :key="message">{{ message }}</li>
            </ul>
          </div>
        </section>
        <section class="pa-panel">
          <div class="pa-section-heading"><div><p class="pa-eyebrow">{{ tab === 'execution' ? 'Project coordination' : tab === 'area' ? 'Sending area' : 'Recruitment & onboarding' }}</p><h2>{{ tabs.find(item => item.id === tab).label }}</h2></div>
            <div class="pa-actions">
              <mc-button appearance="neutral" variant="outlined" label="Export" :disabled="!!busy || !visibleRows.length" @click="exportData" />
              <mc-button v-if="tab === 'execution' && canEdit" appearance="neutral" variant="outlined" label="Download Import Template" :disabled="cohortMode" @click="downloadImportTemplate" />
              <mc-button v-if="tab === 'execution' && canEdit" appearance="neutral" variant="outlined" label="Import Excel" :disabled="cohortMode" @click="fileInput.click()" />
              <input ref="fileInput" type="file" accept=".xlsx" hidden @change="importData" />
              <mc-button v-if="tab === 'area' && canEditArea && !areaSubmitted" appearance="primary" label="Submit Area details" :disabled="!record.rows.length || !!busy" @click="save('submit_area')" />
            </div>
          </div>
          <div v-if="tab === 'execution'" class="pa-execution-guidance">
            <div class="pa-execution-guidance__note" role="note">
              <strong>Note</strong>
              <p>For Backfill and Efficiency, Actual DOJ should be the date the FTE was associated to the new PID or onboarded onto the project.</p>
            </div>
            <div class="pa-execution-guidance__note" role="note">
              <strong>Complete Milestone</strong>
              <p>Complete each cohort separately with <b>Complete Milestone</b> in its cohort header once every position has GSC Site, Hiring Type, Language, PID Creation Date, GSC PID and Job Level (plus Deleted PID for Efficiency), and the draft is saved. Completing locks these Execution fields for that cohort and records today as the Actual of the Gantt milestone <b>Initiate › Resources / FTE › Execution hiring details provided &amp; Requisition created</b> for that cohort. Completing the Resources artefact does not complete cohorts. The Migration Manager can Reopen a cohort with a reason, which clears its Gantt Actual.</p>
            </div>
          </div>
          <div v-if="tab === 'execution' && record.gscSiteRequests?.length" class="pa-gsc-requests" aria-label="GSC Site requests">
            <span v-for="request in record.gscSiteRequests" :key="request.id" class="pa-gsc-request" :class="`pa-gsc-request--${request.status}`">
              <strong>{{ request.site }}</strong>
              <span>{{ request.status }}</span>
              <small v-if="request.decisionComment">{{ request.decisionComment }}</small>
            </span>
          </div>
          <p v-if="tab === 'execution' && generatedRowsPending && dirty" class="pa-feedback" role="status">
            {{ generatedRowsPending }} blank resource position{{ generatedRowsPending === 1 ? '' : 's' }} prepared to match Scope FTE. Save draft to keep them.
          </p>
          <p v-if="tab === 'area'">Positions follow the cohorts assigned in Execution. Intake location is prefilled for new positions. Enter Area PID, Area APMM ID and release date for each position, then submit to secure the sending-area details.</p>
          <p v-else-if="tab === 'hr'">HR / TAA updates are saved to the same positions and reflected in Execution. External, IJP, Intern and Temporary positions require recruitment. Efficiency and Backfill positions do not require recruitment; their Actual DOJ and APMM ID are maintained in Execution.</p>
              <p v-if="tab !== 'execution'" class="pa-note">Execution and HR / TAA editing: Requestor, locked WPM Focal or Resources administrator. Area editing: the same users or a locked Area POC. Other Project Team members have read-only access. Reminder links open an email draft to the project Requestor.</p>
          <div class="pa-toolbar">
            <input v-model="query" type="search" placeholder="Search positions, PID, APMM ID..." aria-label="Search resources" />
            <select v-model="siteFilter" aria-label="Filter GSC site"><option value="">All GSC sites</option><option v-for="site in sites" :key="site">{{ site }}</option></select>
            <select v-model="statusFilter" aria-label="Filter hiring status"><option value="">All statuses</option><option v-for="status in [...record.hiringStatuses, 'Not Applicable']" :key="status">{{ status }}</option></select>
            <button class="pa-text-button" @click="resetFilters">Reset filters</button>
          </div>
          <div class="pa-scroll"><table class="pa-table pa-resource-table">
            <thead><tr><th class="pa-column--select"><input type="checkbox" aria-label="Select visible resource rows" :checked="allVisibleRowsSelected" :disabled="cohortMode && !cohortSelectableRows.length" @change="selectVisibleRows($event.target.checked)" /></th><th v-for="column in columns" :key="column.key" :class="`pa-column--${column.key}`">{{ column.label }}</th><th class="pa-column--action">Action</th></tr></thead>
            <tbody>
              <template v-for="group in tableGroups" :key="group.key">
                <tr v-if="group.showHeader" class="pa-cohort-group" :class="{ 'pa-cohort-group--collapsed': group.collapsed }" @click="toggleCohortGroup(group.key)">
                  <td :colspan="columns.length + 2">
                    <span class="pa-cohort-group__arrow">{{ group.collapsed ? '▸' : '▾' }}</span>
                    <strong v-if="group.unassigned">Not in a cohort</strong>
                    <strong v-else class="pa-cohort-tag" :style="{ '--cohort-accent': cohortColor(group.index) }">{{ group.name }}</strong>
                    <b>{{ group.rows.length }} position{{ group.rows.length === 1 ? '' : 's' }}</b>
                    <span v-if="!group.unassigned" class="pa-cohort-group__summary">{{ cohortSummary(group.rows) }}</span>
                    <span v-if="!group.unassigned && ['execution', 'hr'].includes(tab)" class="pa-cohort-complete" @click.stop>
                      <template v-if="cohortCompletion(tab, group.name)">
                        <span class="pa-status pa-status--confirmed" :title="`Completed by ${cohortCompletion(tab, group.name).by || '—'}`">{{ tab === 'execution' ? 'Execution' : 'HR / TAA' }} complete · {{ dateTime(cohortCompletion(tab, group.name).at) }}</span>
                        <mc-button v-if="record.permissions.reopen" class="pa-cohort-complete__button" appearance="neutral" variant="outlined" fit="small" label="Reopen" :disabled="!leaseCanEdit || !!busy || dirty" @click="reopenCohort(group.name)" />
                      </template>
                      <mc-button v-else-if="record.permissions.edit" class="pa-cohort-complete__button" appearance="primary" fit="small" label="Complete Milestone" :disabled="!leaseCanEdit || !!busy || dirty" :title="dirty ? 'Save draft before completing this cohort' : ''" @click="completeCohort(group.name)" />
                    </span>
                    <span v-else-if="!group.unassigned && tab === 'area'" class="pa-cohort-complete" @click.stop>
                      <template v-if="group.rows.length && group.rows.every(row => row.areaLockedAt)">
                        <span class="pa-status pa-status--confirmed">Area submitted</span>
                        <mc-button v-if="canEditArea" class="pa-cohort-complete__button" appearance="neutral" variant="outlined" fit="small" label="Reopen" :disabled="!!busy" @click="openAreaReopenDialog(group.name)" />
                      </template>
                      <mc-button v-else-if="canEditArea" appearance="primary" fit="small" label="Submit Area" :disabled="!!busy || dirty" :title="dirty ? 'Save draft before submitting this cohort' : ''" @click="save('submit_area', { cohort: group.name })" />
                    </span>
                    <span class="pa-cohort-group__toggle">{{ group.collapsed ? 'Expand' : 'Collapse' }}</span>
                  </td>
                </tr>
                <template v-if="!group.collapsed">
                  <tr v-for="row in group.rows" :key="row.id">
              <td class="pa-column--select"><input type="checkbox" :checked="cohortMode ? cohortSelection.includes(row.id) : selected.includes(row.id)" :disabled="cohortMode && !cohortPositionAvailable(row)" :aria-label="`Select position ${row.gscPid || row.id}`" @change="toggleRowSelection(row, $event.target.checked)" /></td>
              <td v-for="column in columns" :key="column.key" :class="`pa-column--${column.key}`">
                <template v-if="column.key === 'hiringStatus' && tab === 'execution'">
                  <select v-if="activeHiringStatusId === row.id" v-model="row.hiringStatus" aria-label="Hiring Status" @change="activeHiringStatusId = ''" @blur="activeHiringStatusId = ''">
                    <option v-for="status in record.hiringStatuses" :key="status" :value="status">{{ status }}</option>
                  </select>
                  <button v-else type="button" class="pa-status pa-hiring-status" :class="{
                    'pa-status--at_risk': row.hiringStatus === 'At Risk',
                    'pa-status--confirmed': row.hiringStatus === 'Onboarded',
                    'pa-status--in_progress': row.hiringStatus === 'In Progress',
                    'pa-status--pending': row.hiringStatus === 'Pending',
                    'pa-status--not_applicable': row.hiringStatus === 'Not Applicable',
                  }" :disabled="!canEdit || !requiresRecruitment(row.hiringType) || cohortFieldLocked(row, 'hiringStatus')" @click="editHiringStatus(row)">{{ row.hiringStatus }}</button>
                </template>
                <mc-select v-else-if="column.options && cellEditable(row, column.key)" :key="column.key === 'hiringType' ? `hiring-type-${row.id}-${row.hiringType}-${hiringTypeSelectRevision}` : `${column.key}-${row.id}`" :class="{ 'pa-compact-select': ['site', 'hiringType', 'language'].includes(column.key), 'pa-job-level-select': column.key === 'jobLevel', 'pa-status-select': column.key === 'hiringStatus' }" :label="column.label" hiddenlabel fit="small" width="full-width" :listsearch="column.key !== 'hiringType'" optionsheight="260px" :value.prop="row[column.key]" :aria-label="column.label" @optionselected="selectCellOption(row, column.key, $event)">
                  <mc-option :class="{ 'pa-status-option': column.key === 'hiringStatus', 'pa-job-level-option': column.key === 'jobLevel' }" value="">Select</mc-option><mc-option v-for="option in (column.key === 'hiringType' ? hiringTypeOptionsForRow(row) : column.options)" :key="option" :class="{ 'pa-status-option': column.key === 'hiringStatus', 'pa-job-level-option': column.key === 'jobLevel' }" :value="option" :disabled="column.key === 'jobLevel' && option === 'JL4' && !jl4Available">{{ option }}</mc-option><mc-option v-if="column.key === 'site'" class="gsc-apply-option" :value="GSC_SITE_REQUEST_OPTION" divider>Apply new</mc-option>
                </mc-select>
                <span v-else-if="column.key === 'cohort' && replacingDefaultCohort">{{ cohortSelection.includes(row.id) ? (cohortDraftName.trim() || 'New cohort') : 'Unassigned' }}</span>
                <span v-else-if="column.key === 'plannedDoj'" title="Read-only: Gantt › Plan › Resources / FTE › HR/TAA: Resources mobilization › Planned End">{{ formatResourceDate(row.plannedDoj) || '—' }}</span>
                <input v-else-if="cellEditable(row, column.key) && column.date"
                  :value="formatResourceDate(row[column.key])"
                  type="text"
                  inputmode="numeric"
                  placeholder="dd/mm/yyyy"
                  :aria-label="column.label"
                  maxlength="10"
                  @input="updateResourceDate(row, column.key, $event)" />
                <input v-else-if="cellEditable(row, column.key) && ['gscPid', 'deletedPid', 'requisitionId'].includes(column.key)"
                  v-model="row[column.key]"
                  type="text"
                  :pattern="column.key === 'gscPid' ? '[A-Za-z][0-9]{8}' : '[A-Za-z][0-9]+'"
                  :title="column.key === 'gscPid' ? GSC_PID_MESSAGE : 'Start with one alphabet followed only by numbers, for example G101'"
                  :placeholder="column.key === 'gscPid' ? 'P60068789' : ''"
                  :aria-label="column.label"
                  maxlength="128"
                  @input="validateResourceIdentifier(row, column.key, $event)" />
                <input v-else-if="cellEditable(row, column.key) && column.key === 'apmmId'"
                  v-model="row[column.key]"
                  type="text"
                  pattern="[A-Za-z]{3}[0-9]{3}"
                  title="Enter exactly 3 letters followed by 3 numbers, for example ABC123"
                  :aria-label="column.label"
                  maxlength="6"
                  @input="validateApmmId(row, column.key, $event)" />
                <input v-else-if="cellEditable(row, column.key) && column.key === 'areaApmmId'"
                  v-model="row[column.key]"
                  type="text"
                  pattern="[A-Za-z]{3}[0-9]{3}"
                  title="Enter exactly 3 letters followed by 3 numbers, for example ABC123"
                  :aria-label="column.label"
                  maxlength="6"
                  @input="validateApmmId(row, column.key, $event)" />
                <input v-else-if="cellEditable(row, column.key) && column.key === 'areaPid'"
                  v-model="row[column.key]"
                  type="text"
                  pattern="[A-Za-z][0-9]+"
                  title="Start with one alphabet followed only by numbers, for example A101"
                  :aria-label="column.label"
                  maxlength="128"
                  @input="validateResourceIdentifier(row, column.key, $event)" />
                <input v-else-if="cellEditable(row, column.key)" v-model="row[column.key]" :type="column.date ? 'date' : 'text'" :aria-label="column.label" maxlength="500" />
                <span v-else>{{ row[column.key] || '—' }}</span>
              </td>
              <td class="pa-column--action"><span v-if="tab === 'area'" class="pa-status">{{ row.areaLockedAt ? 'Submitted' : 'Draft' }}</span><button v-else-if="tab === 'execution'" class="pa-text-button" :disabled="!canEdit || !!row.areaLockedAt || rowCohortCompleted(row)" @click="removeRow(row)">Remove</button><span v-else>Synced to Execution</span></td>
                  </tr>
                </template>
              </template>
              <tr v-if="!visibleRows.length"><td :colspan="columns.length + 2" class="pa-empty">{{ record.rows.length ? 'No matching positions.' : record.source.ready ? 'No resource positions yet.' : 'Lock the Scope Statement to prepare positions, or import the Execution sheet from an exported workbook.' }}</td></tr>
            </tbody>
          </table></div>
          <div class="pa-section-heading" style="margin-top: 18px"><span class="pa-note">{{ visibleRows.length }} visible · {{ selected.length }} selected · {{ record.rows.length }} total</span><a v-if="selected.length" class="pa-link" :href="reminderLink">Compose reminder for selected positions</a></div>
        </section>
        <details class="pa-audit"><summary>Audit history · {{ record.auditLog.length }} events</summary><div class="pa-scroll"><table class="pa-table"><thead><tr><th>Revision</th><th>Action</th><th>User</th><th>Timestamp</th><th>Reason</th><th>Changes</th></tr></thead><tbody>
          <tr v-for="entry in [...record.auditLog].reverse()" :key="entry.revision">
            <td>{{ entry.revision }}</td><td>{{ auditActionLabel(entry.action) }}</td><td>{{ entry.by }}</td><td>{{ dateTime(entry.at) }}</td><td>{{ entry.reason || '—' }}</td>
            <td class="pa-audit-changes">
              <details v-if="entry.action === 'reopen' && entry.unlockChanges?.length">
                <summary>{{ entry.unlockChanges.length }} saved change event{{ entry.unlockChanges.length === 1 ? '' : 's' }} after unlock</summary>
                <div v-for="(update, index) in entry.unlockChanges" :key="`${update.revision}-${index}`" class="pa-audit-change-event">
                  <strong>Revision {{ update.revision }} · {{ auditActionLabel(update.action) }} · {{ update.by }}</strong>
                  <ul><li v-for="(change, changeIndex) in update.changes" :key="`${change.type}-${change.field || changeIndex}`">{{ auditChangeText(change) }}</li></ul>
                </div>
              </details>
              <span v-else-if="entry.action === 'reopen'">No changes saved after this unlock.</span>
              <details v-else-if="entry.changes?.length">
                <summary>{{ entry.changes.length }} change{{ entry.changes.length === 1 ? '' : 's' }}</summary>
                <ul><li v-for="(change, index) in entry.changes" :key="`${change.type}-${change.field || index}`">{{ auditChangeText(change) }}</li></ul>
              </details>
              <span v-else>—</span>
            </td>
          </tr>
        </tbody></table></div></details>
      </template>
      <mc-dialog :open="areaReopenDialogOpen" :heading="areaReopenCohort ? `Reopen Area details · ${areaReopenCohort}` : 'Reopen Area details'" dimension="small" showclosebutton @closing="closeAreaReopenDialog">
        <p v-if="areaReopenCohort">Reopening unlocks Area details for positions in <strong>{{ areaReopenCohort }}</strong>. Saved values are kept; submit the Area details again after making changes. The reason is saved in audit history.</p>
        <p v-else>Reopening unlocks submitted Area details. Saved values are kept; submit the Area details again after making changes. The reason is saved in audit history.</p>
        <mc-textarea label="Reason for reopening Area details" :value.prop="areaReason" maxlength="2000" :rows="3" fit="medium" width="full-width" :disabled="!!busy" @input="areaReason = $event.target.value" />
        <div class="unlock-dialog__actions gsc-request-dialog__actions">
          <mc-button type="button" appearance="neutral" variant="outlined" label="Cancel" :disabled="!!busy" @click="closeAreaReopenDialog" />
          <mc-button type="button" appearance="primary" label="Reopen" :disabled="!!busy || !areaReason.trim()" @click="reopenArea" />
        </div>
      </mc-dialog>
      <mc-dialog :open="unlockDialogOpen" heading="Unlock Resources" dimension="small" showclosebutton @closing="closeUnlockDialog">
        <p>Unlocking returns Resources to draft. Enter a reason; it will be saved in the audit history.</p>
        <label class="unlock-dialog__field">
          <span>Reason for unlocking <span aria-hidden="true">*</span></span>
          <textarea v-model="unlockReason" rows="4" maxlength="2000" required :disabled="!leaseCanEdit || !!busy" />
        </label>
        <p v-if="unlockReasonError" class="unlock-dialog__error" role="alert">{{ unlockReasonError }}</p>
        <div class="unlock-dialog__actions gsc-request-dialog__actions">
          <mc-button type="button" appearance="neutral" variant="outlined" label="Cancel" :disabled="!!busy" @click="closeUnlockDialog" />
          <mc-button type="button" appearance="primary" label="Unlock Resources" :disabled="!leaseCanEdit || !!busy" @click="confirmUnlock" />
        </div>
      </mc-dialog>
      <mc-dialog :open="!!cohortDialog" :heading="cohortDialog ? (cohortDialog.action === 'complete' ? 'Complete Milestone' : `Reopen ${cohortDialog.label}`) : ''" dimension="small" showclosebutton @closing="closeCohortDialog">
        <template v-if="cohortDialog?.action === 'complete'">
          <p>Complete <strong>{{ cohortDialog.label }}</strong> for <strong>{{ cohortDialog.cohort }}</strong>?</p>
          <p>The {{ cohortDialog.label }} fields of this cohort will be locked, and today's date will be recorded as the Actual of the Gantt milestone <b>{{ cohortDialog.label === 'Execution' ? 'Execution hiring details provided & Requisition created' : 'HR/TAA: Resources mobilization' }}</b> for this cohort.</p>
        </template>
        <template v-else-if="cohortDialog">
          <p>Reopen <strong>{{ cohortDialog.label }}</strong> for <strong>{{ cohortDialog.cohort }}</strong>? Its fields become editable again and the Gantt Actual is cleared. The Gantt planning rows remain available.</p>
          <label class="unlock-dialog__field">
            <span>Reason for reopening <span aria-hidden="true">*</span></span>
            <textarea v-model="cohortDialogReason" rows="4" maxlength="2000" required :disabled="!!busy" />
          </label>
          <p v-if="cohortDialogError" class="unlock-dialog__error" role="alert">{{ cohortDialogError }}</p>
        </template>
        <div class="unlock-dialog__actions gsc-request-dialog__actions">
          <mc-button type="button" appearance="neutral" variant="outlined" label="Cancel" :disabled="!!busy" @click="closeCohortDialog" />
          <mc-button type="button" appearance="primary" :label="cohortDialog?.action === 'reopen' ? 'Reopen' : 'Complete Milestone'" :disabled="!leaseCanEdit || !!busy" @click="confirmCohortDialog" />
        </div>
      </mc-dialog>
      <mc-dialog :open="createCohortDialogOpen" heading="Create Cohort" dimension="small" showclosebutton @closing="closeCreateCohortDialog">
        <p v-if="record?.cohortMode === 'default'">Your first custom cohort replaces {{ record.defaultCohortName }}. Positions not selected will become unassigned. The new Gantt rows keep the default owners and notes but start without dates.</p>
        <p v-else>There are currently <strong>{{ cohorts.length }}</strong> Resource cohort{{ cohorts.length === 1 ? '' : 's' }}. Creating this cohort will bring the total to <strong>{{ cohorts.length + 1 }}</strong>.</p>
        <p>Gantt shows the new cohort as soon as it is saved, before Execution is completed.</p>
        <p>After continuing, enter a cohort name, select positions in the Execution table, then select <b>Create Cohort</b>.</p>
        <div class="unlock-dialog__actions gsc-request-dialog__actions">
          <mc-button type="button" appearance="neutral" variant="outlined" label="Cancel" @click="closeCreateCohortDialog" />
          <mc-button type="button" appearance="primary" label="Continue" :disabled="!canEdit || !unassignedRows.length || !!busy" @click="confirmCohortCreation" />
        </div>
      </mc-dialog>
      <mc-dialog :open="!!pendingDeleteCohort" heading="Delete Cohort" dimension="small" showclosebutton @closing="closeDeleteCohortDialog">
        <p v-if="pendingDeleteCohort">Delete <strong>{{ pendingDeleteCohort.name }}</strong>? Its {{ pendingDeleteCohort.rows.length }} position{{ pendingDeleteCohort.rows.length === 1 ? '' : 's' }} will become unassigned; the resource positions will not be deleted.</p>
        <p>This cohort will no longer appear in Gantt.</p>
        <div class="unlock-dialog__actions gsc-request-dialog__actions">
          <mc-button type="button" appearance="neutral" variant="outlined" label="Cancel" :disabled="!!busy" @click="closeDeleteCohortDialog" />
          <mc-button type="button" appearance="error" label="Delete Cohort" :disabled="!canEdit || !!busy" @click="confirmDeleteCohort" />
        </div>
      </mc-dialog>
      <mc-dialog :open="renameDialogOpen" heading="Rename Cohort" dimension="small" showclosebutton @closing="closeRenameDialog">
        <p>Gantt will use the new cohort name as soon as you save.</p>
        <label class="unlock-dialog__field">
          <span>New cohort name <span aria-hidden="true">*</span></span>
          <input v-model="renameDraftName" type="text" maxlength="120" required :disabled="!canEdit" @keydown.enter.prevent="submitRenameCohort" />
        </label>
        <p v-if="renameError" class="unlock-dialog__error" role="alert">{{ renameError }}</p>
        <div class="unlock-dialog__actions gsc-request-dialog__actions">
          <mc-button type="button" appearance="neutral" variant="outlined" label="Cancel" :disabled="!!busy" @click="closeRenameDialog" />
          <mc-button type="button" appearance="primary" label="Rename Cohort" :disabled="!canEdit" @click="submitRenameCohort" />
        </div>
      </mc-dialog>
      <mc-dialog class="gsc-request-dialog" :open="gscRequestDialogOpen" heading="Request another GSC Site" dimension="small" showclosebutton @closing="closeGscRequestDialog">
        <p>The request will be sent to the Migration Manager assigned to this project. The site becomes selectable after approval.</p>
        <div class="gsc-request-approvers" aria-label="Migration Manager approver">
          <span class="gsc-request-approvers__label">Approve by</span>
          <div v-if="record?.migrationManagerDetails?.length" class="gsc-request-approvers__list">
            <div v-for="manager in record.migrationManagerDetails" :key="manager.email" class="gsc-request-approver">
              <span class="gsc-request-approver__avatar">{{ manager.name ? manager.name.split(' ').map(part => part[0]).join('').slice(0, 2).toUpperCase() : 'MM' }}</span>
              <span class="gsc-request-approver__identity">
                <strong>{{ manager.name || 'Migration Manager' }}</strong>
                <small>{{ manager.email }}</small>
              </span>
              <span v-if="manager.locked" class="gsc-request-approver__locked">Locked</span>
            </div>
          </div>
          <p v-else class="gsc-request-approvers__empty">No locked Migration Manager is assigned.</p>
        </div>
        <mc-multi-select class="gsc-site-request-select" label="GSC Site *" :value.prop="gscRequestSites" :disabled="!canEdit || gscRequestBusy" listsearch fit="medium" width="full-width" optionsheight="320px" placeholder="Select one or more GSC Sites" @optionselected="selectGscRequestSites">
          <mc-option v-for="option in gscSiteRequestOptions" :key="option" :value="option">{{ option }}</mc-option>
        </mc-multi-select>
        <label class="unlock-dialog__field">
          <span>Reason for request <span aria-hidden="true">*</span></span>
          <textarea v-model="gscRequestReason" rows="4" maxlength="2000" required :disabled="!canEdit || gscRequestBusy" />
        </label>
        <p class="unlock-dialog__error gsc-request-dialog__error" role="alert">{{ gscRequestError }}</p>
        <div class="unlock-dialog__actions gsc-request-dialog__actions">
          <mc-button type="button" appearance="neutral" variant="outlined" fit="small" label="Cancel" :disabled="gscRequestBusy" @click="closeGscRequestDialog" />
          <mc-button type="button" appearance="primary" fit="small" label="Submit request" :disabled="!canEdit || gscRequestBusy || !gscRequestSites.length || !gscRequestReason.trim()" @click="submitGscRequest" />
        </div>
      </mc-dialog>
      <mc-dialog class="hiring-type-change-dialog" :open="hiringTypeChangeDialogOpen" heading="No recruitment required" dimension="small" showclosebutton @closing="cancelHiringTypeChange">
        <div class="hiring-type-change-dialog">
          <div class="hiring-type-change-dialog__icon">
            <mc-icon icon="mi-information" size="24" />
          </div>
          <div class="hiring-type-change-dialog__content">
            <strong class="hiring-type-change-dialog__title">{{ pendingHiringTypeChange?.value }} does not require recruitment</strong>
            <p>The position will be removed from HR / TAA.</p>
            <p>Requisition ID and Hiring Status will be cleared. Planned DOJ follows the Gantt plan.</p>
          </div>
        </div>
        <div class="unlock-dialog__actions hiring-type-change-actions">
          <mc-button type="button" appearance="neutral" variant="outlined" fit="small" label="Cancel" @click="cancelHiringTypeChange" />
          <mc-button type="button" appearance="primary" fit="small" label="Confirm change" :disabled="!canEdit" @click="confirmHiringTypeChange" />
        </div>
      </mc-dialog>
    </div>
  </PageShell>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { read, utils, writeFile } from 'xlsx'
import PageShell from '../components/PageShell.vue'
import ProjectEditSessionBar from '../components/ProjectEditSessionBar.vue'
import { useProjectArtefact } from '../composables/useProjectArtefact.js'
import { useTopbarNotice } from '../composables/useTopbarNotice.js'
import { areaLocationMapping, customLocationStrategyOptions } from '../data/areaLocationStrategyMapping.js'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-icon'
import '@maersk-global/mds-components-core/mc-select'
import '@maersk-global/mds-components-core/mc-multi-select'
import '@maersk-global/mds-components-core/mc-option'
import '@maersk-global/mds-components-core/mc-dialog'
import '@maersk-global/mds-components-core/mc-textarea'
import '../styles/projectArtefacts.css'

const GSC_PID_PATTERN = /^[A-Za-z][0-9]{8}$/
const GSC_PID_MESSAGE = 'GSC PID must be one alphabet followed by exactly 8 numbers (for example P60068789).'
const generatedRowsPending = ref(0)
const MAX_RESOURCE_ROWS = 1000
const route = useRoute()
const tab = ref('execution')
const tabs = [{ id: 'execution', label: 'Execution' }, { id: 'area', label: 'Area' }, { id: 'hr', label: 'HR / TAA' }]
const query = ref('')
const siteFilter = ref('')
const statusFilter = ref('')
const selected = ref([])
const cohortMode = ref(false)
const cohortDraftName = ref('')
const cohortSelection = ref([])
const collapsedCohortGroups = ref(new Set())
const areaReason = ref('')
const areaReopenDialogOpen = ref(false)
const areaReopenCohort = ref('')
const unlockDialogOpen = ref(false)
const unlockReason = ref('')
const unlockReasonError = ref('')
const createCohortDialogOpen = ref(false)
const pendingDeleteCohort = ref(null)
const renameDialogOpen = ref(false)
const renameSource = ref('')
const renameDraftName = ref('')
const renameError = ref('')
const fileInput = ref(null)
const activeHiringStatusId = ref('')
const GSC_SITE_REQUEST_OPTION = '__request_new_gsc_site__'
const gscRequestDialogOpen = ref(false)
const gscRequestSites = ref([])
const gscRequestReason = ref('')
const gscRequestError = ref('')
const gscRequestBusy = ref(false)
const hiringTypeChangeDialogOpen = ref(false)
const pendingHiringTypeChange = ref(null)
const hiringTypeSelectRevision = ref(0)
const { record, projectId, backTo, backLabel, loading, busy, error, success, dirty, editable, load, save: saveArtefact, session } = useProjectArtefact('resources', {
  extraDirty: () => Boolean(cohortMode.value || unlockReason.value.trim() || areaReason.value.trim() || gscRequestSites.value.length || gscRequestReason.value.trim() || renameDialogOpen.value || pendingHiringTypeChange.value),
  extraPending: () => gscRequestBusy.value,
  resetLocal: () => {
    cancelCohortCreation()
    closeUnlockDialog()
    closeRenameDialog()
    closeGscRequestDialog()
    cancelHiringTypeChange()
    areaReason.value = ''
    areaReopenDialogOpen.value = false
    areaReopenCohort.value = ''
  },
})
watch([projectId, () => route.query.from], ([, from]) => {
  selectTab(from === 'taa' ? 'hr' : 'execution')
}, { immediate: true })
const leaseCanEdit = session.canEdit
const intakeLocationOptions = list => list.map(value => String(value).trim()).filter(Boolean)
const gscSiteRequestOptions = computed(() => {
  const configured = record.value?.gscSiteRequestOptions || [
    ...Object.values(areaLocationMapping).flatMap(area => area.supportingSites || []),
    ...customLocationStrategyOptions,
  ]
  const available = new Set((record.value?.gscSiteOptions || record.value?.sites || []).map(value => String(value).trim()))
  const requested = new Set(
    (record.value?.gscSiteRequests || [])
      .filter(request => ['pending', 'approved'].includes(request.status))
      .map(request => request.site)
  )
  return [...new Set(intakeLocationOptions(configured))].filter(option => !available.has(option) && !requested.has(option))
})
const canEdit = computed(() => editable.value && Boolean(record.value?.permissions?.edit))
const canEditArea = computed(() => editable.value && Boolean(record.value?.permissions?.area))
async function save(action = 'save', extra = {}) {
  const saved = await saveArtefact(action, extra)
  if (saved) generatedRowsPending.value = 0
  return saved
}
const sites = computed(() => [...new Set([...(record.value?.sites || []), ...(record.value?.rows || []).map(row => row.site)].filter(Boolean))])
const resourceRows = computed(() => record.value?.rows || [])
const areaSubmitted = computed(() => resourceRows.value.some(row => Boolean(row.areaLockedAt)))
const executionRows = computed(() => resourceRows.value)
const areaRows = computed(() => resourceRows.value)
const HR_HIRING_TYPES = ['External', 'IJP', 'Intern', 'Temporary']
const requiresRecruitment = hiringType => HR_HIRING_TYPES.includes(hiringType)
const TEMPORARY_RESTRICTED_SITES = ['Mumbai', 'Chennai', 'Pune']
function hiringTypeOptionsForRow(row) {
  if (!record.value) return []
  const options = record.value.hiringTypes || []
  if (TEMPORARY_RESTRICTED_SITES.includes(row.site)) {
    return options.filter(option => option !== 'Temporary')
  }
  return options
}
const hrRows = computed(() => resourceRows.value.filter(row => requiresRecruitment(row.hiringType)))
const scopeFtes = computed(() => record.value?.source?.ready ? record.value.source.population : null)
const countRows = (rows, predicate) => rows.filter(predicate).length
const onboarded = rows => countRows(rows, row => row.actualDoj && row.apmmId)
const atRisk = rows => countRows(rows, row => row.hiringStatus === 'At Risk')
const jobLevels = ['JL1', 'JL2', 'JL3', 'JL4']
const scopeMigratableFteByLevel = computed(() => record.value?.source?.migratableFteByLevel || {})
const jl4Available = computed(() => Number(scopeMigratableFteByLevel.value.JL4) > 0)
const jlSummary = computed(() => jobLevels.map((name, index) => ({
  name,
  selected: countRows(resourceRows.value, row => row.jobLevel === name),
  total: scopeMigratableFteByLevel.value[name] ?? null,
  tone: index === 1 ? 'cool' : 'warm',
})))
const metricCards = {
  execution: () => [
    {
      label: 'Scope FTEs',
      value: scopeFtes.value ?? '—',
      note: scopeFtes.value != null ? 'Population from the locked Scope Statement' : 'Lock the Scope Statement to show its population',
      icon: 'mi-people', tone: 'green',
    },
    {
      label: 'Efficiency/Backfill',
      value: `${countRows(executionRows.value, row => row.hiringType === 'Efficiency')} / ${countRows(executionRows.value, row => row.hiringType === 'Backfill')}`,
      note: 'Execution rows counted by Hiring Type: Efficiency / Backfill',
      icon: 'mi-lightning', tone: 'teal',
    },
    { label: 'Onboarding Completed', value: onboarded(executionRows.value), note: 'Execution rows with both Actual DOJ and APMM ID filled', icon: 'mi-user-circle', tone: 'purple' },
    { label: 'AT Risk', value: atRisk(hrRows.value), note: 'Non-Efficiency rows with Hiring Status set to At Risk', icon: 'mi-exclamation-triangle', tone: 'red', risk: true },
    {
      label: 'Area PIDs Received',
      value: `${countRows(areaRows.value, row => row.areaPid && row.areaApmmId && row.releaseDate)} / ${scopeFtes.value ?? '—'}`,
      note: 'Rows with Area PID, Area APMM ID and Release Date filled / locked Scope Statement population',
      icon: 'mi-file', tone: 'blue',
    },
  ],
  area: () => [
    {
      label: 'Area PIDs Received',
      value: `${countRows(areaRows.value, row => areaColumns.every(column => String(row[column.key] ?? '').trim()))} / ${scopeFtes.value ?? '—'}`,
      note: 'Rows with all 6 Area fields filled / locked Scope Statement population',
    },
  ],
  hr: () => [
    {
      label: 'Hiring Required',
      value: `${countRows(executionRows.value, row => HR_HIRING_TYPES.includes(row.hiringType))} / ${record.value?.source?.population ?? '—'}`,
      note: 'Execution rows with Hiring Type External, IJP, Intern or Temporary / confirmed Scope population',
    },
    {
      label: 'Efficiency/Backfill FTEs',
      value: countRows(executionRows.value, row => row.hiringType === 'Efficiency'),
      note: 'Execution rows counted with Hiring Type set to Efficiency',
    },
    {
      label: 'Onboarding Completed',
      value: `${countRows(hrRows.value, row => row.hiringStatus === 'Onboarded')} / ${countRows(executionRows.value, row => HR_HIRING_TYPES.includes(row.hiringType))}`,
      note: 'Recruitment rows with Hiring Status Onboarded / Execution rows with External, IJP, Intern or Temporary',
    },
    { label: 'AT Risk', value: atRisk(hrRows.value), note: 'Non-Efficiency rows with Hiring Status set to At Risk', risk: true },
  ],
}
const metrics = computed(() => (metricCards[tab.value] || metricCards.execution)())
const baseColumns = computed(() => [
  { key: 'cohort', label: 'Cohort' },
  { key: 'site', label: 'GSC Site', options: record.value.gscSiteOptions || record.value.sites }, { key: 'hiringType', label: 'Hiring Type', options: record.value.hiringTypes },
  { key: 'language', label: 'Language', options: record.value.languages }, { key: 'pidCreationDate', label: 'PID Creation Date', date: true },
  { key: 'gscPid', label: 'GSC PID' },
])
const jobLevelColumn = { key: 'jobLevel', label: 'JL', options: ['JL1', 'JL2', 'JL3', 'JL4'] }
const hrColumns = computed(() => [
  { key: 'requisitionId', label: 'Requisition ID' }, { key: 'hiringStatus', label: 'Hiring Status', options: record.value.hiringStatuses },
  { key: 'remarks', label: 'Remarks' }, { key: 'plannedDoj', label: 'Planned DOJ', date: true },
  { key: 'actualDoj', label: 'Actual DOJ', date: true }, { key: 'apmmId', label: 'APMM ID' },
])
const executionColumns = computed(() => [
  ...baseColumns.value,
  { key: 'deletedPid', label: 'Deleted PID for Efficiency' },
  hrColumns.value.find(column => column.key === 'requisitionId'),
  jobLevelColumn,
  ...hrColumns.value.filter(column => column.key !== 'requisitionId'),
])
const areaColumns = [
  { key: 'region', label: 'Region' }, { key: 'area', label: 'Area' }, { key: 'country', label: 'Country' },
  { key: 'areaPid', label: 'Area PID' }, { key: 'areaApmmId', label: 'Area APMM ID' }, { key: 'releaseDate', label: 'Planned Release Date', date: true },
]
const columns = computed(() => tab.value === 'area'
  ? areaColumns
  : tab.value === 'hr'
    ? [...baseColumns.value.filter(column => column.key !== 'hiringType'), ...hrColumns.value]
    : executionColumns.value)
const visibleRows = computed(() => (record.value?.rows || []).filter(row =>
  (tab.value !== 'hr' || requiresRecruitment(row.hiringType)) && (!siteFilter.value || row.site === siteFilter.value) &&
  (!statusFilter.value || row.hiringStatus === statusFilter.value) && Object.values(row).join(' ').toLowerCase().includes(query.value.toLowerCase())))
const cohorts = computed(() => {
  const groupedRows = new Map()
  for (const row of resourceRows.value) {
    const name = String(row.cohort || '').trim()
    if (!name) continue
    if (!groupedRows.has(name)) groupedRows.set(name, [])
    groupedRows.get(name).push(row)
  }
  return [...groupedRows.entries()].map(([name, rows]) => ({ name, rows }))
})
const unassignedRows = computed(() => resourceRows.value.filter(row => !String(row.cohort || '').trim()))
const assignedRowCount = computed(() => resourceRows.value.length - unassignedRows.value.length)
const replacingDefaultCohort = computed(() => cohortMode.value && record.value?.cohortMode === 'default')
function cohortPositionAvailable(row) {
  return replacingDefaultCohort.value || !String(row.cohort || '').trim()
}
const cohortSelectableRows = computed(() => visibleRows.value.filter(cohortPositionAvailable))
// GSC PIDs as last saved; unchanged pre-rule PIDs are accepted by the server.
const savedGscPids = ref(new Map())
watch(() => (dirty.value ? null : record.value?.rows), rows => {
  if (rows) savedGscPids.value = new Map(rows.map(row => [row.id, String(row.gscPid || '').trim()]))
}, { immediate: true })
const invalidGscPidRows = computed(() => resourceRows.value.filter(row => {
  const value = String(row.gscPid || '').trim()
  return !GSC_PID_PATTERN.test(value) && !(value && savedGscPids.value.get(row.id) === value)
}))
const cohortBlockers = computed(() => {
  const blockers = []
  const name = cohortDraftName.value.trim()
  if (!name) blockers.push('Enter a cohort name.')
  else if (isReservedCohortName(name)) blockers.push('Default Cohort is reserved for automatic grouping.')
  else if (cohorts.value.some(cohort => cohort.name.toLocaleLowerCase() === name.toLocaleLowerCase())) blockers.push(`A cohort named "${name}" already exists.`)
  if (!cohortSelection.value.length) blockers.push('Select at least one unassigned position in the Execution table.')
  if (invalidGscPidRows.value.length) {
    blockers.push(`${invalidGscPidRows.value.length} of ${resourceRows.value.length} position${resourceRows.value.length === 1 ? '' : 's'} need a valid GSC PID (for example P60068789). Creating a cohort saves the whole Resources table, so every row must pass.`)
  }
  return blockers
})
const allVisibleRowsSelected = computed(() => {
  const rows = cohortMode.value ? cohortSelectableRows.value : visibleRows.value
  const selection = cohortMode.value ? cohortSelection.value : selected.value
  return rows.length > 0 && rows.every(row => selection.includes(row.id))
})
const tableGroups = computed(() => {
  const view = tab.value
  if (!['execution', 'area', 'hr'].includes(view) || cohortMode.value || !cohorts.value.length) {
    return [{ key: 'all', rows: visibleRows.value, showHeader: false, collapsed: false }]
  }
  const groups = cohorts.value.flatMap((cohort, index) => {
    const rows = visibleRows.value.filter(row => String(row.cohort || '').trim() === cohort.name)
    if (!rows.length) return []
    const key = `${view}:cohort:${cohort.name}`
    return [{ key, name: cohort.name, rows, index, showHeader: true, collapsed: collapsedCohortGroups.value.has(key) }]
  })
  const unassigned = visibleRows.value.filter(row => !String(row.cohort || '').trim())
  if (unassigned.length) {
    const key = `${view}:unassigned`
    groups.push({ key, name: 'Not in a cohort', rows: unassigned, unassigned: true, showHeader: true, collapsed: collapsedCohortGroups.value.has(key) })
  }
  return groups
})
const cohortPalette = ['#0073ab', '#7c3aed', '#16a34a', '#f59e0b', '#dc2626', '#0f766e']
const ready = computed(() => record.value?.source.ready && record.value.rows.length === record.value.source.population &&
  record.value.rows.every(row => row.site && row.language && row.gscPid && row.pidCreationDate && row.areaLockedAt && row.actualDoj && row.apmmId &&
    (row.hiringType === 'Efficiency' ? row.deletedPid : requiresRecruitment(row.hiringType) ? row.hiringStatus === 'Onboarded' && row.requisitionId : true)))
const submitBlockers = computed(() => {
  const current = record.value
  if (!current) return []

  const blockers = []
  if (!current.permissions.edit) {
    blockers.push({
      key: 'permission',
      message: 'Your account does not have Resources edit permission. Ask the Requestor, locked WPM Focal, or Resources administrator to confirm.',
    })
  }
  if (busy.value) blockers.push({ key: 'busy', message: 'Wait for the current save to finish.' })
  if (cohortMode.value) blockers.push({ key: 'cohort', message: 'Finish or cancel Cohort creation before completing the Resources artefact.' })
  if (dirty.value && !cohortMode.value) {
    blockers.push({
      key: 'unsaved',
      message: 'You have unsaved changes. Select Save draft and wait until the Changes saved message appears before submitting Area details or completing a Cohort milestone. Then select Complete Artefact when all blockers are cleared.',
    })
  }
  if (current.cohortMode === 'custom' && !cohorts.value.length) {
    blockers.push({ key: 'cohort-required', message: 'Assign positions to at least one cohort before completing the Resources artefact.' })
  }

  if (!current.source.ready) {
    blockers.push({
      key: 'scope',
      message: 'Lock the Scope Statement before completing the Resources artefact.',
      to: `/migration-dashboard/${projectId.value}/scope-statement`,
      linkLabel: 'Open Scope',
    })
  } else if (current.source.population > MAX_RESOURCE_ROWS) {
    blockers.push({
      key: 'population-limit',
      message: `Scope FTE is ${current.source.population}, but Resources supports a maximum of ${MAX_RESOURCE_ROWS} positions.`,
    })
  } else if (current.rows.length !== current.source.population) {
    blockers.push({
      key: 'population',
      message: current.rows.length < current.source.population
        ? `Resource positions: ${current.rows.length} of ${current.source.population}. Missing positions will be prepared automatically for an editor. Save draft to keep them, fill the required fields, then select Complete Artefact.`
        : `Resource positions: ${current.rows.length} of ${current.source.population}. Remove excess positions in Execution to match the locked Scope FTE. If Remove is disabled, use Reopen beside Area submitted for that Cohort; also reopen its Execution or HR / TAA milestone if complete. After removing positions, select Save draft and wait for Changes saved. Then submit Area details for the remaining positions, complete any reopened Cohort milestones, and select Complete Artefact.`,
    })
  }

  const positionNames = rows => {
    const names = rows.slice(0, 3).map(row => row.gscPid || row.id)
    return `${names.join(', ')}${rows.length > names.length ? ` and ${rows.length - names.length} more` : ''}`
  }
  const addMissingFieldBlocker = (key, label, predicate, nextStep = '') => {
    const rows = current.rows.filter(predicate)
    if (rows.length) {
      blockers.push({
        key,
        message: `${label} is missing for ${rows.length} position${rows.length === 1 ? '' : 's'}: ${positionNames(rows)}.${nextStep ? ` ${nextStep}` : ''}`,
      })
    }
  }

  addMissingFieldBlocker('site', 'GSC Site', row => !row.site)
  addMissingFieldBlocker('language', 'Language', row => !row.language)
  addMissingFieldBlocker('gsc-pid', 'GSC PID', row => !row.gscPid)
  addMissingFieldBlocker('pid-date', 'PID Creation Date', row => !row.pidCreationDate)
  addMissingFieldBlocker(
    'area',
    'Area details submission',
    row => !row.areaLockedAt,
    'Save draft first, then select Submit Area beside each affected Cohort. Complete any reopened Execution or HR / TAA milestone before completing the Resources artefact.'
  )
  addMissingFieldBlocker('actual-doj', 'Actual DOJ', row => !row.actualDoj)
  addMissingFieldBlocker('apmm-id', 'APMM ID', row => !row.apmmId)
  addMissingFieldBlocker('efficiency-pid', 'Deleted PID for Efficiency', row => row.hiringType === 'Efficiency' && !row.deletedPid)
  addMissingFieldBlocker('onboarded', 'Hiring Status Onboarded and Requisition ID', row =>
    requiresRecruitment(row.hiringType) && (row.hiringStatus !== 'Onboarded' || !row.requisitionId))

  return blockers
})
const resourceNotice = computed(() => {
  const current = record.value
  if (!current) return null

  const blockers = current.frozen ? [] : submitBlockers.value
  const warnings = current.sourceChanged
    ? [{
        key: 'source-changed',
        message: 'Scope changed since the last save. Reconcile resource positions with the current locked FTE before completing the Resources artefact.',
      }]
    : []
  if (current.frozen) {
    const managers = current.migrationManagers || []
    warnings.push({
      key: 'frozen',
      message: managers.length
        ? `Submitted Resources are locked. Contact this project's assigned Migration Manager (${managers.join(', ')}) or a platform administrator to request an unlock.`
        : 'Submitted Resources are locked. No Migration Manager is assigned to this project. Contact a platform administrator to request an unlock.',
    })
  }
  if (!blockers.length && !warnings.length) return null
  return { heading: 'Resources need attention', blockersHeading: 'Steps to complete the Resources artefact', blockers, warnings }
})
useTopbarNotice(resourceNotice)
const reminderLink = computed(() => `mailto:${encodeURIComponent(record.value?.requestor || '')}?subject=${encodeURIComponent(`Resource update: ${record.value?.migrationRequestId}`)}&body=${encodeURIComponent(`Please review these ${selected.value.length} resource positions:\n${record.value?.rows.filter(row => selected.value.includes(row.id)).map(row => `${row.gscPid || row.id} - ${row.site} - ${row.hiringType}`).join('\n')}\n${location.href}`)}`)
const dateTime = value => new Date(value).toLocaleString('en-GB')
const auditActionLabel = action => ({
  save: 'Save changes',
  submit: 'Complete Artefact',
  reopen: 'Unlock Resources',
  submit_area: 'Submit Area details',
  reopen_area: 'Unlock Area details',
  complete_cohort: 'Complete cohort',
  reopen_cohort: 'Reopen cohort',
}[action] || action)
function auditChangeText(change) {
  if (change.type === 'status') return `${change.label}: ${change.from || '—'} → ${change.to || '—'}`
  if (change.type === 'position_added') return `Added position ${change.position} (${change.positionId})`
  if (change.type === 'position_removed') return `Removed position ${change.position} (${change.positionId})`
  return `${change.position} · ${change.field}: ${change.from || '—'} → ${change.to || '—'}`
}
function validateResourceIdentifier(row, key, event) {
  const value = String(row[key] || '').trim()
  const isGscPid = key === 'gscPid'
  const valid = !value || (isGscPid ? GSC_PID_PATTERN : /^[A-Za-z][0-9]+$/).test(value)
  event.target.setCustomValidity(valid ? '' : isGscPid ? GSC_PID_MESSAGE : 'Start with one alphabet followed only by numbers, for example G101.')
  if (!valid) event.target.reportValidity()
}
function validateApmmId(row, key, event) {
  const value = String(row[key] || '').trim()
  const valid = !value || /^[A-Za-z]{3}[0-9]{3}$/.test(value)
  event.target.setCustomValidity(valid ? '' : 'APMM ID must contain exactly 3 letters followed by 3 numbers, for example ABC123.')
  if (!valid) event.target.reportValidity()
}
function formatResourceDate(value) {
  if (!value) return ''
  const iso = String(value).trim()
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  return match ? `${match[3]}/${match[2]}/${match[1]}` : ''
}
function updateResourceDate(row, key, event) {
  const raw = String(event.target.value || '').trim()
  if (!raw) {
    row[key] = ''
    return
  }
  const match = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(raw)
  if (!match) {
    event.target.setCustomValidity('Enter date in dd/mm/yyyy format.')
    event.target.reportValidity()
    return
  }
  const [, day, month, year] = match
  const iso = `${year}-${month}-${day}`
  const parsed = new Date(`${iso}T00:00:00Z`)
  if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== iso) {
    event.target.setCustomValidity('Enter a valid date.')
    event.target.reportValidity()
    return
  }
  event.target.setCustomValidity('')
  row[key] = iso
  event.target.value = `${day}/${month}/${year}`
}
function formatIsoFromDisplay(value) {
  const match = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(String(value).trim())
  if (!match) return ''
  const [, day, month, year] = match
  const iso = `${year}-${month}-${day}`
  const parsed = new Date(`${iso}T00:00:00Z`)
  return Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== iso ? '' : iso
}
function selectCellOption(row, key, event) {
  const value = event.detail?.value ?? event.currentTarget.value
  if (key === 'site' && value === GSC_SITE_REQUEST_OPTION) {
    if (event.currentTarget) event.currentTarget.value = row.site
    openGscRequestDialog()
    return
  }
  if (row[key] === value) return
  if (key === 'site' && TEMPORARY_RESTRICTED_SITES.includes(value) && row.hiringType === 'Temporary') {
    row.hiringType = ''
  }
  if (key === 'hiringType' && ['Efficiency', 'Backfill'].includes(value)) {
    pendingHiringTypeChange.value = {
      row,
      key,
      value,
      previousValue: row[key],
      control: event.currentTarget,
    }
    hiringTypeChangeDialogOpen.value = true
    hiringTypeSelectRevision.value += 1
    void nextTick(() => {
      const current = pendingHiringTypeChange.value
      if (current?.control) current.control.value = current.previousValue
    })
    return
  }
  row[key] = value
  if (key === 'hiringType') changeHiringType(row)
}
function cancelHiringTypeChange() {
  const pending = pendingHiringTypeChange.value
  if (!pending) return
  pending.row[pending.key] = pending.previousValue
  if (pending.control) pending.control.value = pending.previousValue
  pendingHiringTypeChange.value = null
  hiringTypeChangeDialogOpen.value = false
  hiringTypeSelectRevision.value += 1
  void nextTick(() => {
    if (pending.control) pending.control.value = pending.previousValue
  })
}
function confirmHiringTypeChange() {
  const pending = pendingHiringTypeChange.value
  if (!canEdit.value || !pending) return
  pending.row[pending.key] = pending.value
  changeHiringType(pending.row)
  if (pending.control) pending.control.value = pending.value
  pendingHiringTypeChange.value = null
  hiringTypeChangeDialogOpen.value = false
  hiringTypeSelectRevision.value += 1
  void nextTick(() => {
    pending.control.value = pending.value
  })
}
const EXECUTION_LOCK_FIELDS = ['site', 'hiringType', 'language', 'pidCreationDate', 'gscPid', 'deletedPid', 'jobLevel']
const HR_LOCK_FIELDS = ['requisitionId', 'hiringStatus', 'remarks', 'actualDoj', 'apmmId']
function cohortCompletion(tabName, cohort) {
  return record.value?.cohortCompletion?.[tabName]?.[String(cohort || '').trim()] || null
}
function cohortFieldLocked(row, key) {
  return (EXECUTION_LOCK_FIELDS.includes(key) && Boolean(cohortCompletion('execution', row.cohort))) ||
    (HR_LOCK_FIELDS.includes(key) && Boolean(cohortCompletion('hr', row.cohort)))
}
function rowCohortCompleted(row) {
  return Boolean(cohortCompletion('execution', row.cohort) || cohortCompletion('hr', row.cohort))
}
const cohortDialog = ref(null)
const cohortDialogReason = ref('')
const cohortDialogError = ref('')
function openCohortDialog(action, cohort) {
  cohortDialog.value = { action, cohort, tab: tab.value, label: tab.value === 'execution' ? 'Execution' : 'HR / TAA' }
  cohortDialogReason.value = ''
  cohortDialogError.value = ''
}
function closeCohortDialog() {
  if (busy.value) return
  cohortDialog.value = null
}
function completeCohort(cohort) {
  openCohortDialog('complete', cohort)
}
function reopenCohort(cohort) {
  openCohortDialog('reopen', cohort)
}
async function confirmCohortDialog() {
  const dialog = cohortDialog.value
  if (!dialog) return
  if (dialog.action === 'complete') {
    const done = await save('complete_cohort', { tab: dialog.tab, cohort: dialog.cohort })
    cohortDialog.value = null
    if (done) success.value = dialog.tab === 'execution'
      ? `Execution completed for ${dialog.cohort}. Refresh Gantt to see its milestones.`
      : `${dialog.label} completed for ${dialog.cohort}. Gantt Actual updated.`
    return
  }
  const reason = cohortDialogReason.value.trim()
  if (!reason) {
    cohortDialogError.value = 'Enter a reason for reopening.'
    return
  }
  const done = await save('reopen_cohort', { tab: dialog.tab, cohort: dialog.cohort, reason })
  cohortDialog.value = null
  if (done) success.value = `${dialog.cohort} reopened. Gantt Actual cleared.`
}
function cellEditable(row, key) {
  if (key === 'cohort' || key === 'plannedDoj') return false
  if (tab.value !== 'area' && cohortFieldLocked(row, key)) return false
  if (tab.value === 'area') return canEditArea.value && !row.areaLockedAt
  if (!canEdit.value) return false
  if (tab.value === 'hr') return hrColumns.value.some(column => column.key === key)
  return baseColumns.value.some(column => column.key === key) || key === 'jobLevel' || key === 'hiringStatus' ||
    key === 'remarks' ||
    (row.hiringType === 'Efficiency' && ['deletedPid', 'actualDoj', 'apmmId'].includes(key)) ||
    (!requiresRecruitment(row.hiringType) && row.hiringType === 'Backfill' && ['actualDoj', 'apmmId'].includes(key)) ||
    (requiresRecruitment(row.hiringType) && ['requisitionId', 'actualDoj', 'apmmId'].includes(key))
}
function editHiringStatus(row) {
  if (canEdit.value && requiresRecruitment(row.hiringType)) activeHiringStatusId.value = row.id
}
function newRow() {
  return Object.fromEntries([
    ...baseColumns.value, ...hrColumns.value, ...areaColumns, { key: 'deletedPid' }, jobLevelColumn,
  ].map(column => [column.key, '']).concat([
    ['id', crypto.randomUUID()], ['site', record.value.sites.length === 1 ? record.value.sites[0] : ''],
    ['language', 'English'], ['hiringStatus', 'Pending'],
    ['cohort', record.value.cohortMode === 'default' ? record.value.defaultCohortName : ''],
    ['region', record.value.region], ['area', record.value.areas.length === 1 ? record.value.areas[0] : ''],
    ['country', record.value.countries.length === 1 ? record.value.countries[0] : ''],
    ['areaLockedAt', ''], ['areaLockedBy', ''],
  ]))
}

watch(
  () => [
    record.value?.source?.ready,
    record.value?.source?.population,
    record.value?.rows?.length,
    canEdit.value
  ],
  ([scopeReady, population, rowCount, canEditRows]) => {
    const targetRows = Number(population)
    if (!scopeReady || !canEditRows || !Number.isInteger(targetRows) || targetRows < 0) return
    const rowsToCreate = Math.min(targetRows, MAX_RESOURCE_ROWS) - rowCount
    if (rowsToCreate <= 0) return
    for (let index = 0; index < rowsToCreate; index += 1) {
      record.value.rows.push(newRow())
    }
    generatedRowsPending.value += rowsToCreate
  },
  { immediate: true }
)
watch(record, current => {
  if (!current) generatedRowsPending.value = 0
})

function changeHiringType(row) {
  if (!row.hiringType) {
    if (row.hiringStatus === 'Not Applicable') row.hiringStatus = 'Pending'
    return
  }
  if (!requiresRecruitment(row.hiringType)) {
    row.hiringStatus = 'Not Applicable'; row.requisitionId = ''
  } else if (row.hiringStatus === 'Not Applicable') row.hiringStatus = 'Pending'
}
function removeRow(row) {
  if (!window.confirm('Remove this draft resource position?')) return
  record.value.rows = record.value.rows.filter(item => item.id !== row.id)
  selected.value = selected.value.filter(id => id !== row.id)
}
function resetFilters() { query.value = ''; siteFilter.value = ''; statusFilter.value = ''; selected.value = [] }
function selectAll(checked) {
  const ids = new Set(selected.value)
  visibleRows.value.forEach(row => checked ? ids.add(row.id) : ids.delete(row.id))
  selected.value = [...ids]
}
function selectVisibleRows(checked) {
  if (!cohortMode.value) {
    selectAll(checked)
    return
  }
  const ids = new Set(cohortSelection.value)
  cohortSelectableRows.value.forEach(row => checked ? ids.add(row.id) : ids.delete(row.id))
  cohortSelection.value = [...ids]
}
function toggleRowSelection(row, checked) {
  if (cohortMode.value) {
    if (!cohortPositionAvailable(row)) return
    const ids = new Set(cohortSelection.value)
    checked ? ids.add(row.id) : ids.delete(row.id)
    cohortSelection.value = [...ids]
    return
  }
  const ids = new Set(selected.value)
  checked ? ids.add(row.id) : ids.delete(row.id)
  selected.value = [...ids]
}
function nextCohortName() {
  const names = new Set(cohorts.value.map(cohort => cohort.name.toLocaleLowerCase()))
  let suffix = 1
  while (names.has(`cohort ${suffix}`)) suffix += 1
  return `Cohort ${suffix}`
}
function isReservedCohortName(name) {
  return name.toLowerCase() === record.value?.defaultCohortName?.toLowerCase()
}
function startCohortCreation() {
  if (!canEdit.value) return
  success.value = ''
  if (!resourceRows.value.length) {
    error.value = 'Add resource positions before creating a cohort.'
    return
  }
  if (record.value.cohortMode === 'default' && rowCohortCompleted({ cohort: record.value.defaultCohortName })) {
    error.value = 'Reopen the completed Default Cohort tabs before replacing it with custom cohorts.'
    return
  }
  if (record.value.cohortMode !== 'default' && !unassignedRows.value.length) {
    error.value = 'All positions are already in a cohort. Delete a cohort or add positions before creating another.'
    return
  }
  error.value = ''
  createCohortDialogOpen.value = true
}
function closeCreateCohortDialog() {
  createCohortDialogOpen.value = false
}
function confirmCohortCreation() {
  createCohortDialogOpen.value = false
  if (!canEdit.value || (record.value.cohortMode !== 'default' && !unassignedRows.value.length)) return
  tab.value = 'execution'
  selected.value = []
  cohortSelection.value = []
  cohortDraftName.value = nextCohortName()
  cohortMode.value = true
}
function cancelCohortCreation() {
  cohortMode.value = false
  cohortSelection.value = []
  cohortDraftName.value = ''
}
function selectTab(tabId) {
  if (cohortMode.value && tabId !== 'execution') cancelCohortCreation()
  tab.value = tabId
}
function cohortColor(index) {
  return cohortPalette[index % cohortPalette.length]
}
function cohortSummary(rows) {
  if (tab.value === 'area') {
    return `Submitted ${rows.filter(row => row.areaLockedAt).length} / ${rows.length}`
  }
  const recruitmentRows = rows.filter(row => HR_HIRING_TYPES.includes(row.hiringType))
  const onboarded = recruitmentRows.filter(row => row.hiringStatus === 'Onboarded').length
  return `Onboarded ${onboarded} / ${recruitmentRows.length} · Efficiency / Backfill ${rows.length - recruitmentRows.length}`
}
function toggleCohortGroup(key) {
  const collapsed = new Set(collapsedCohortGroups.value)
  collapsed.has(key) ? collapsed.delete(key) : collapsed.add(key)
  collapsedCohortGroups.value = collapsed
}
async function createCohort() {
  if (cohortBlockers.value.length) {
    error.value = `Cannot create cohort yet: ${cohortBlockers.value.join(' ')}`
    return
  }
  const name = cohortDraftName.value.trim()
  if (!name) {
    error.value = 'Enter a cohort name.'
    return
  }
  if (cohorts.value.some(cohort => cohort.name.toLocaleLowerCase() === name.toLocaleLowerCase())) {
    error.value = 'A cohort with this name already exists.'
    return
  }
  const selectedIds = new Set(cohortSelection.value)
  const rows = resourceRows.value.filter(row => selectedIds.has(row.id) && cohortPositionAvailable(row))
  if (!rows.length || rows.length !== selectedIds.size) {
    error.value = 'Select one or more positions that are not already in a cohort.'
    return
  }
  error.value = ''
  success.value = ''
  const changes = (replacingDefaultCohort.value ? resourceRows.value : rows).map(row => [row, row.cohort])
  changes.forEach(([row]) => { row.cohort = selectedIds.has(row.id) ? name : '' })
  if (!await save()) {
    changes.forEach(([row, previous]) => { row.cohort = previous })
    return
  }
  cancelCohortCreation()
  success.value = `${name} created with ${rows.length} position${rows.length === 1 ? '' : 's'}. Gantt will show the new cohort when opened or refreshed.`
}
function openRenameDialog(cohortName) {
  renameSource.value = cohortName
  renameDraftName.value = cohortName
  renameError.value = ''
  renameDialogOpen.value = true
}
function closeRenameDialog() {
  if (busy.value) return
  renameDialogOpen.value = false
  renameSource.value = ''
  renameDraftName.value = ''
  renameError.value = ''
}
async function submitRenameCohort() {
  const cohortName = renameSource.value
  const nextName = renameDraftName.value.trim()
  if (!nextName) {
    renameError.value = 'Enter a cohort name.'
    return
  }
  if (isReservedCohortName(nextName)) {
    renameError.value = 'Default Cohort is reserved for automatic grouping.'
    return
  }
  if (cohorts.value.some(cohort => cohort.name !== cohortName && cohort.name.toLocaleLowerCase() === nextName.toLocaleLowerCase())) {
    renameError.value = 'A cohort with this name already exists.'
    return
  }
  const rows = resourceRows.value.filter(row => String(row.cohort || '').trim() === cohortName)
  if (!rows.length) {
    renameError.value = 'No resource positions were found for this cohort.'
    return
  }
  if (nextName === cohortName) {
    closeRenameDialog()
    return
  }
  renameError.value = ''
  error.value = ''
  success.value = ''
  rows.forEach(row => { row.cohort = nextName })
  if (!await save()) {
    rows.forEach(row => { row.cohort = cohortName })
    renameError.value = error.value || 'Unable to rename this cohort. Please try again.'
    return
  }
  closeRenameDialog()
  success.value = `${cohortName} renamed to ${nextName}.`
}
function deleteCohort(cohort) {
  pendingDeleteCohort.value = cohort
}
function closeDeleteCohortDialog() {
  if (busy.value) return
  pendingDeleteCohort.value = null
}
async function confirmDeleteCohort() {
  const cohort = pendingDeleteCohort.value
  if (!cohort || !canEdit.value) return
  error.value = ''
  success.value = ''
  cohort.rows.forEach(row => { row.cohort = '' })
  const saved = await save()
  pendingDeleteCohort.value = null
  if (!saved) {
    cohort.rows.forEach(row => { row.cohort = cohort.name })
    return
  }
  success.value = `${cohort.name} deleted; its positions are unassigned and it will no longer appear in Gantt.`
}
async function reopenArea() {
  const reason = areaReason.value.trim()
  if (!reason) return
  if (await save('reopen_area', { reason, cohort: areaReopenCohort.value })) closeAreaReopenDialog()
}
function openAreaReopenDialog(cohort = '') {
  areaReason.value = ''
  areaReopenCohort.value = cohort
  areaReopenDialogOpen.value = true
}
function closeAreaReopenDialog() {
  areaReopenDialogOpen.value = false
  areaReason.value = ''
  areaReopenCohort.value = ''
}
function openUnlockDialog() {
  unlockReason.value = ''
  unlockReasonError.value = ''
  unlockDialogOpen.value = true
}
function closeUnlockDialog() {
  unlockDialogOpen.value = false
  unlockReason.value = ''
  unlockReasonError.value = ''
}
function openGscRequestDialog() {
  gscRequestSites.value = []
  gscRequestReason.value = ''
  gscRequestError.value = ''
  gscRequestDialogOpen.value = true
}
function closeGscRequestDialog() {
  if (gscRequestBusy.value) return
  gscRequestDialogOpen.value = false
  gscRequestSites.value = []
  gscRequestReason.value = ''
  gscRequestError.value = ''
}
async function submitGscRequest() {
  if (!canEdit.value || gscRequestBusy.value || !gscRequestSites.value.length || !gscRequestReason.value.trim()) return
  gscRequestBusy.value = true
  gscRequestError.value = ''
  try {
    await session.write('post', `/api/migration-dashboard/projects/${projectId.value}/resources/gsc-site-requests/`, {
      sites: gscRequestSites.value,
      request_comment: gscRequestReason.value,
    })
    gscRequestDialogOpen.value = false
    gscRequestSites.value = []
    gscRequestReason.value = ''
    await load()
    success.value = 'GSC Site request submitted to the project Migration Manager.'
  } catch (caught) {
    const status = caught.response?.status
    const detail = caught.response?.data?.error
    gscRequestError.value = status === 404
      ? 'GSC Site request service is not deployed yet. Contact the platform administrator.'
      : detail || 'Unable to submit the GSC Site request.'
  } finally {
    gscRequestBusy.value = false
  }
}
function selectGscRequestSites(event) {
  gscRequestSites.value = Array.isArray(event.detail)
    ? event.detail.map(option => option.value)
    : []
}
async function confirmUnlock() {
  const reason = unlockReason.value.trim()
  if (!reason) {
    unlockReasonError.value = 'Enter a reason to unlock Resources.'
    return
  }
  unlockReasonError.value = ''
  if (await save('reopen', { reason })) closeUnlockDialog()
}
function exportData() {
  error.value = ''
  success.value = ''
  try {
    const activeTab = tabs.find(item => item.id === tab.value)
    const exportColumns = columns.value
    const extraHeaders = tab.value === 'area' ? ['Submitted at', 'Submitted by'] : []
    const rows = [
      ['Position ID', ...exportColumns.map(column => column.label), ...extraHeaders],
      ...visibleRows.value.map(row => [
        row.id,
        ...exportColumns.map(column => column.date ? formatResourceDate(row[column.key]) : row[column.key]),
        ...(tab.value === 'area' ? [row.areaLockedAt, row.areaLockedBy] : []),
      ]),
    ]
    const workbook = utils.book_new()
    const sheet = utils.aoa_to_sheet(rows)
    sheet['!cols'] = rows[0].map(() => ({ wch: 28 }))
    sheet['!autofilter'] = { ref: sheet['!ref'] }
    utils.book_append_sheet(workbook, sheet, activeTab.label === 'HR / TAA' ? 'HR TAA' : activeTab.label)
    const projectRef = record.value.migrationRequestId || projectId.value
    const filename = `${projectRef}-resources-${tab.value}`.replace(/[<>:"/\\|?*\u0000-\u001f]/g, '_')
    writeFile(workbook, `${filename}.xlsx`, { compression: true })
    success.value = `Excel export generated for ${activeTab.label}; ${visibleRows.value.length} positions included.`
  } catch (caught) { error.value = `Unable to export: ${caught.message}` }
}
async function downloadImportTemplate() {
  error.value = ''
  success.value = ''
  try {
    const { default: ExcelJS } = await import('exceljs')
    const workbook = new ExcelJS.Workbook()
    const worksheet = workbook.addWorksheet('Execution')
    const importKeys = ['cohort', 'site', 'hiringType', 'language', 'pidCreationDate', 'gscPid', 'deletedPid', 'jobLevel']
    const importColumns = executionColumns.value.filter(column => importKeys.includes(column.key))
    const headers = ['Position ID', ...importColumns.map(column => column.label)]
    const header = worksheet.addRow(headers)
    header.font = { bold: true, color: { argb: 'FFFFFFFF' } }
    header.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FF164B69' } }
    header.alignment = { vertical: 'middle' }
    worksheet.views = [{ state: 'frozen', ySplit: 1 }]
    worksheet.autoFilter = { from: 'A1', to: `${worksheet.getColumn(headers.length).letter}1` }
    const columnWidths = { cohort: 20, site: 24, hiringType: 18, language: 18, pidCreationDate: 18, gscPid: 22, deletedPid: 28, jobLevel: 12 }
    worksheet.columns = [{ width: 38 }, ...importColumns.map(column => ({ width: columnWidths[column.key] || 20 }))]
    worksheet.addRows(Array.from({ length: 1000 }, () => Array(headers.length).fill(null)))
    const fieldColumnNumber = key => importColumns.findIndex(column => column.key === key) + 2
    for (const dateKey of ['pidCreationDate']) {
      const dateColumnNumber = fieldColumnNumber(dateKey)
      if (dateColumnNumber === 1) throw new Error(`Execution date column ${dateKey} is unavailable.`)
      const dateLetter = worksheet.getColumn(dateColumnNumber).letter
      for (let row = 2; row <= 1001; row += 1) worksheet.getCell(row, dateColumnNumber).numFmt = 'dd/mm/yyyy'
      worksheet.dataValidations.add(`${dateLetter}2:${dateLetter}1001`, {
        type: 'date', operator: 'between', formulae: [1, 2958465], allowBlank: true,
        showErrorMessage: true, errorStyle: 'stop', errorTitle: 'Invalid date', error: 'Enter a valid date in dd/mm/yyyy format.',
      })
    }

    const dropdownFields = [
      { key: 'site', name: 'GscSites' },
      { key: 'hiringType', name: 'HiringTypes' },
      { key: 'language', name: 'Languages' },
      { key: 'jobLevel', name: 'JobLevels' },
    ]
    const optionLists = dropdownFields.map(field => {
      const column = executionColumns.value.find(item => item.key === field.key)
      if (!column || !Array.isArray(column.options)) throw new Error(`Dropdown options are unavailable for ${field.key}.`)
      const values = column.options.filter(option => field.key !== 'jobLevel' || option !== 'JL4' || jl4Available.value)
      return { ...field, label: column.label, values }
    })
    optionLists.push({
      key: 'hiringTypeRestricted',
      name: 'HiringTypesNoTemporary',
      label: 'Hiring Type',
      values: record.value.hiringTypes.filter(option => option !== 'Temporary'),
    })
    optionLists.push({
      key: 'siteNoTemporary',
      name: 'GscSitesNoTemporary',
      label: 'GSC Site',
      values: optionLists.find(list => list.key === 'site').values
        .filter(option => !TEMPORARY_RESTRICTED_SITES.includes(option)),
    })
    const optionSheet = workbook.addWorksheet('Options')
    optionSheet.state = 'hidden'
    optionLists.forEach((list, index) => {
      const column = String.fromCharCode(65 + index)
      const values = list.values.length ? list.values : ['']
      optionSheet.getCell(1, index + 1).value = list.name
      values.forEach((value, row) => { optionSheet.getCell(row + 2, index + 1).value = value })
      workbook.definedNames.add(`Options!$${column}$2:$${column}$${values.length + 1}`, list.name)
    })
    const siteColumnNumber = fieldColumnNumber('site')
    if (siteColumnNumber === 1) throw new Error('Execution dropdown column is unavailable for site.')
    const siteCell = `${worksheet.getColumn(siteColumnNumber).letter}2`
    const restrictedSiteConditions = TEMPORARY_RESTRICTED_SITES.map(site => `${siteCell}="${site}"`).join(',')
    const hiringTypeColumnNumber = fieldColumnNumber('hiringType')
    if (hiringTypeColumnNumber === 1) throw new Error('Execution dropdown column is unavailable for hiringType.')
    const hiringTypeCell = `${worksheet.getColumn(hiringTypeColumnNumber).letter}2`
    optionLists.filter(list => !['hiringTypeRestricted', 'siteNoTemporary'].includes(list.key)).forEach(({ key, name, label }) => {
      const columnNumber = fieldColumnNumber(key)
      if (columnNumber === 1) throw new Error(`Execution dropdown column is unavailable for ${key}.`)
      const letter = worksheet.getColumn(columnNumber).letter
      worksheet.dataValidations.add(`${letter}2:${letter}1001`, {
        type: 'list',
        allowBlank: true,
        formulae: [key === 'hiringType'
          ? `=INDIRECT(IF(OR(${restrictedSiteConditions}),"HiringTypesNoTemporary","${name}"))`
          : key === 'site'
            ? `=INDIRECT(IF(${hiringTypeCell}="Temporary","GscSitesNoTemporary","${name}"))`
            : `=${name}`],
        showErrorMessage: true,
        errorStyle: 'stop',
        errorTitle: `Invalid ${label}`,
        error: key === 'hiringType'
          ? 'Select a Hiring Type from the dropdown. Temporary is unavailable for Mumbai, Chennai and Pune.'
          : `Select a ${label} from the dropdown list.`,
      })
    })
    for (const key of ['gscPid', 'deletedPid']) {
      const columnNumber = fieldColumnNumber(key)
      if (columnNumber === 1) throw new Error(`Execution identifier column is unavailable for ${key}.`)
      const letter = worksheet.getColumn(columnNumber).letter
      worksheet.getColumn(columnNumber).numFmt = '@'
      const cell = `${letter}2`
      const digitCount = `SUMPRODUCT(--ISNUMBER(SEARCH(MID(${cell},ROW(INDIRECT("2:"&MAX(2,LEN(${cell})))),1),"0123456789")))`
      const lengthRule = key === 'gscPid' ? `LEN(${cell})=9` : `LEN(${cell})>=2,LEN(${cell})<=128`
      worksheet.dataValidations.add(`${letter}2:${letter}1001`, {
        type: 'custom',
        allowBlank: true,
        formulae: [`=IF(${cell}="",TRUE,AND(${lengthRule},CODE(UPPER(LEFT(${cell},1)))>=65,CODE(UPPER(LEFT(${cell},1)))<=90,${digitCount}=LEN(${cell})-1))`],
        showErrorMessage: true,
        errorStyle: 'stop',
        errorTitle: 'Invalid Position ID',
        error: key === 'gscPid' ? GSC_PID_MESSAGE : 'Start with one alphabet followed only by numbers, for example G101 (maximum 128 characters).',
      })
    }
    const buffer = await workbook.xlsx.writeBuffer()
    const blob = new Blob([buffer], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${record.value.migrationRequestId}-resources-import-template.xlsx`.replace(/[<>:"/\\|?*\u0000-\u001f]/g, '_')
    document.body.appendChild(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
    success.value = 'Import template downloaded. Complete the Execution sheet, then use Import Excel and Save draft or Complete Artefact.'
  } catch (caught) {
    error.value = `Unable to generate import template: ${caught.message}`
  }
}
async function importData(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  error.value = ''
  success.value = ''
  if (!file.name.toLowerCase().endsWith('.xlsx') || file.size > 5 * 1024 * 1024) { error.value = 'Choose an XLSX workbook no larger than 5 MB.'; return }
  try {
    const workbook = read(await file.arrayBuffer(), { type: 'array' })
    if (!workbook.Sheets.Execution) throw new Error('Use an exported Resources workbook with an Execution sheet.')
    const rows = utils.sheet_to_json(workbook.Sheets.Execution, { defval: '', raw: false })
    if (!rows.length || rows.length > 1000) throw new Error('Import requires 1–1000 rows.')
    const allowed = [...baseColumns.value, { key: 'deletedPid', label: 'Deleted PID for Efficiency' }, jobLevelColumn]
    const required = allowed.filter(column => !['cohort', 'jobLevel'].includes(column.key))
    if (required.some(column => !(column.label in rows[0]))) throw new Error('Execution sheet is missing required column headers.')
    const updated = record.value.rows.map(row => ({ ...row }))
    const ids = new Set()
    for (const data of rows) {
      const id = String(data['Position ID'] || crypto.randomUUID())
      if (ids.has(id)) throw new Error('Duplicate Position ID in the workbook.')
      ids.add(id)
      let row = updated.find(item => item.id === id)
      if (!row) { row = { ...newRow(), id }; updated.push(row) }
      for (const column of allowed) {
        if (column.label in data) {
          const value = String(data[column.label]).trim()
          if (column.key === 'pidCreationDate') {
            if (value.includes('/')) {
              const iso = formatIsoFromDisplay(value)
              if (!iso) throw new Error('PID Creation Date must be valid in dd/mm/yyyy format.')
              row[column.key] = iso
            } else {
              row[column.key] = value
            }
          } else {
            row[column.key] = value
          }
        }
      }
      if (!record.value.hiringTypes.includes(row.hiringType)) throw new Error('Invalid hiring type in workbook.')
      if (row.hiringType === 'Temporary' && TEMPORARY_RESTRICTED_SITES.includes(row.site)) {
        throw new Error('Temporary is unavailable for Mumbai, Chennai and Pune.')
      }
      if (row.language && !record.value.languages.includes(row.language)) throw new Error('Invalid language in workbook.')
      if (row.gscPid && !GSC_PID_PATTERN.test(row.gscPid)) throw new Error(GSC_PID_MESSAGE)
      for (const [key, label] of [['deletedPid', 'Deleted PID for Efficiency'], ['requisitionId', 'Requisition ID']]) {
        if (row[key] && !/^[A-Za-z][0-9]+$/.test(row[key])) {
          throw new Error(`${label} must start with one alphabet followed only by numbers (for example G101).`)
        }
      }
      if (row.apmmId && !/^[A-Za-z]{3}[0-9]{3}$/.test(row.apmmId)) {
        throw new Error('APMM ID must contain exactly 3 letters followed by 3 numbers (for example ABC123).')
      }
      if (row.jobLevel && !jobLevels.includes(row.jobLevel)) throw new Error('Invalid JL value in workbook. Choose JL1, JL2, JL3 or JL4.')
      if (row.jobLevel === 'JL4' && !jl4Available.value) throw new Error('JL4 cannot be imported because Scope has no positive JL4 Migratable FTE.')
      changeHiringType(row)
    }
    if (updated.length > 1000) throw new Error('The project can have at most 1000 resource rows.')
    record.value.rows = updated
    success.value = `${rows.length} Execution rows imported into the draft. HR and Area values are preserved. Save draft to persist.`
  } catch (caught) { error.value = `Unable to import: ${caught.message}` }
}
</script>

<style scoped>
.pa-default-cohort { background: #e8f5fc; border: 1px solid #8cc9e7; border-left: 5px solid #0073ab; border-radius: 8px; color: #164b69; padding: 14px 18px; }
.pa-default-cohort p { margin: 4px 0 0; }
.pa-execution-guidance { margin: 14px 0 18px; }
.pa-execution-guidance__note { align-items: flex-start; background: #eef7fc; border: 1px solid #dcecf4; border-left: 3px solid #0781a8; border-radius: 8px; display: flex; gap: 10px; line-height: 1.55; padding: 12px 14px; }
.pa-execution-guidance__note strong { color: #164b69; flex: 0 0 auto; font-size: 12px; }
.pa-execution-guidance__note p { color: #526d7f; font-size: 12px; line-height: 1.55; margin: 0; }
.unlock-dialog__field { color: #526d7f; display: flex; flex-direction: column; font-size: 12px; gap: 7px; margin-top: 18px; }
.unlock-dialog__field textarea { border: 1px solid #cedce4; border-radius: 6px; box-sizing: border-box; color: var(--pa-ink); font: inherit; font-size: 13px; padding: 9px 10px; resize: vertical; width: 100%; }
.unlock-dialog__field input { border: 1px solid #cedce4; border-radius: 6px; box-sizing: border-box; color: var(--pa-ink); font: inherit; font-size: 13px; padding: 9px 10px; width: 100%; }
.unlock-dialog__field input:focus { outline: 2px solid #42b0d5; outline-offset: 1px; }
.unlock-dialog__field textarea:focus { outline: 2px solid #42b0d5; outline-offset: 1px; }
.gsc-site-request-select { display: block; margin-top: 18px; }
.gsc-apply-option { color: #0073ab; font-weight: 600; }
.gsc-site-request-select::part(field) { height: 46px; min-height: 46px; overflow: hidden; }
.gsc-site-request-select::part(selected-option) { height: 44px; max-height: 44px; overflow: hidden; white-space: nowrap; }
.gsc-request-dialog__error { min-height: 18px; }
.unlock-dialog__error { color: #a3332c; font-size: 12px; margin: 8px 0 0; }
.unlock-dialog__actions { align-items: center; display: flex; gap: 8px; justify-content: flex-end; margin-top: 18px; }
.gsc-request-dialog__actions mc-button { --mc-button-height: 32px; min-width: 84px; }
.gsc-request-approvers { background: #f5f9fb; border: 1px solid #dce9ef; border-radius: 8px; margin-top: 14px; padding: 10px 12px; }
.gsc-request-approvers__label { color: #526d7f; display: block; font-size: 11px; font-weight: 700; margin-bottom: 8px; }
.gsc-request-approvers__list { display: grid; gap: 7px; }
.gsc-request-approver { align-items: center; background: #fff; border: 1px solid #e1eaee; border-radius: 7px; display: flex; gap: 8px; min-height: 42px; padding: 7px 8px; }
.gsc-request-approver__avatar { align-items: center; background: #dff1f7; border-radius: 50%; color: #0073ab; display: flex; flex: 0 0 30px; height: 30px; justify-content: center; width: 30px; font-size: 10px; font-weight: 700; }
.gsc-request-approver__identity { display: flex; flex: 1; flex-direction: column; min-width: 0; }
.gsc-request-approver__identity strong { color: #173747; font-size: 11px; line-height: 1.25; }
.gsc-request-approver__identity small { color: #607989; font-size: 10px; overflow-wrap: anywhere; }
.gsc-request-approver__locked { background: #e5f4ed; border-radius: 10px; color: #176345; font-size: 9px; font-weight: 700; padding: 3px 7px; }
.gsc-request-approvers__empty { color: #a3332c; font-size: 11px; margin: 0; }
.hiring-type-change-dialog { align-items: flex-start; display: flex; gap: 12px; background: #f5f9fb; border: 1px solid #dce9ef; border-radius: 8px; color: #526d7f; margin-top: 14px; padding: 14px; }
.hiring-type-change-dialog__icon { align-items: center; background: #dff1f7; border-radius: 50%; color: #0073ab; display: flex; flex: 0 0 36px; height: 36px; justify-content: center; width: 36px; }
.hiring-type-change-dialog__content { min-width: 0; }
.hiring-type-change-dialog__title { color: #173747; display: block; font-size: 13px; line-height: 1.35; margin-bottom: 6px; }
.hiring-type-change-dialog p { font-size: 12px; line-height: 1.5; margin: 0 0 4px; }
.hiring-type-change-dialog p:last-child { margin-bottom: 0; }
.hiring-type-change-actions { border-top: 1px solid #edf1f3; margin-top: 16px; padding-top: 12px; }
.pa-gsc-requests { display: flex; flex-wrap: wrap; gap: 7px; margin: -8px 0 18px; }
.pa-gsc-request { align-items: center; background: #f7fafc; border: 1px solid #d9e3ea; border-radius: 6px; color: #526d7f; display: flex; gap: 7px; padding: 5px 8px; }
.pa-gsc-request strong { color: #164b69; font-size: 11px; }
.pa-gsc-request span { font-size: 10px; text-transform: capitalize; }
.pa-gsc-request small { font-size: 10px; max-width: 280px; }
.pa-gsc-request--approved { border-color: #83bda1; }
.pa-gsc-request--rejected { border-color: #d9a19d; }
.pa-audit-changes { min-width: 260px; }
.pa-audit-changes summary { color: #0073ab; cursor: pointer; }
.pa-audit-changes ul { margin: 6px 0; padding-left: 18px; }
.pa-audit-change-event { margin-top: 8px; }
.pa-audit-change-event strong { color: #344054; font-size: 11px; }
.pa-cohort-panel { margin-bottom: 12px; }
.pa-cohort-panel .pa-section-heading { margin-bottom: 10px; }
.pa-cohort-title { align-items: center; display: flex; gap: 9px; }
.pa-cohort-title h2 { margin: 0; }
.pa-cohort-help { display: inline-block; margin-bottom: -6px; padding-bottom: 6px; position: relative; z-index: 20; }
.pa-cohort-help__trigger { background: #e8f4fa; border: 0; border-radius: 12px; color: #0073ab; cursor: help; font-size: 9px; font-weight: 700; padding: 4px 8px; }
.pa-cohort-help__trigger:focus-visible { outline: 2px solid #0073ab; outline-offset: 2px; }
.pa-cohort-help__tooltip { background: #0b2a4a; border-radius: 7px; box-shadow: 0 8px 24px rgba(16, 24, 40, .2); color: #fff; display: none; font-size: 10px; font-weight: 400; left: 0; line-height: 1.5; padding: 12px 14px; position: absolute; text-align: left; top: 100%; width: min(360px, calc(100vw - 48px)); z-index: 30; }
.pa-cohort-help:hover .pa-cohort-help__tooltip,.pa-cohort-help:focus-within .pa-cohort-help__tooltip { display: block; }
.pa-cohort-help__tooltip strong { display: block; font-size: 10px; }
.pa-cohort-help__tooltip p { color: #e3edf5; font-size: 10px; line-height: 1.5; margin: 4px 0 9px; }
.pa-cohort-help__tooltip ol { margin: 4px 0 9px; padding-left: 18px; }
.pa-cohort-help__tooltip li { margin: 3px 0; }
.pa-cohort-list { display: flex; flex-wrap: wrap; gap: 8px; }
.pa-cohort-chip { align-items: center; background: #f7fafc; border: 1px solid #dfe5eb; border-left: 3px solid var(--cohort-accent); border-radius: 6px; display: flex; gap: 8px; padding: 6px 9px; }
.pa-cohort-chip > span { display: flex; flex-direction: column; gap: 2px; min-width: 90px; }
.pa-cohort-chip strong { color: #164b69; font-size: 11px; }
.pa-cohort-chip small { color: var(--muted); font-size: 9px; }
.pa-cohort-chip button { background: transparent; border: 0; color: #0073ab; cursor: pointer; font-size: 10px; padding: 3px; }
.pa-cohort-chip button:disabled { cursor: not-allowed; opacity: .5; }
.pa-cohort-panel > .pa-note { margin: 8px 0 0; }
.pa-cohort-builder { align-items: end; border-top: 1px solid #e3e8ed; display: flex; flex-wrap: wrap; gap: 12px; margin-top: 12px; padding-top: 12px; }
.pa-cohort-builder label { color: #344054; display: flex; flex-direction: column; font-size: 10px; font-weight: 700; gap: 4px; }
.pa-cohort-builder input { border: 1px solid #c8d1d9; border-radius: 5px; font: inherit; height: 30px; min-width: 190px; padding: 0 8px; }
.pa-cohort-builder > span,.pa-cohort-builder > strong { color: var(--muted); font-size: 10px; }
.pa-cohort-builder > div { display: flex; gap: 8px; margin-left: auto; }
.pa-cohort-start { flex: 0 0 auto; }
.pa-cohort-warnings { background: #fff8e6; border: 1px solid #f5c26b; border-radius: 6px; color: #7a4b00; flex-basis: 100%; font-size: 11px; margin: 0; padding: 8px 12px 8px 26px; }
.pa-cohort-warnings li + li { margin-top: 3px; }
.pa-cohort-group { background: #f4f7fa; cursor: pointer; }
.pa-cohort-group:hover { background: #edf4f8; }
.pa-cohort-group td { color: #344054; font-size: 12px; }
.pa-cohort-group__arrow { color: #0073ab; display: inline-block; margin-right: 7px; width: 10px; }
.pa-cohort-group td > b { margin-left: 9px; }
.pa-cohort-tag { background: #e8f4fa; border-radius: 10px; color: var(--cohort-accent); padding: 3px 8px; }
.pa-cohort-group__summary,.pa-cohort-group__toggle { color: var(--muted); margin-left: 12px; }
.pa-cohort-group__toggle { float: right; }
.pa-cohort-complete { display: inline-flex; align-items: center; gap: 8px; margin-left: 16px; vertical-align: middle; cursor: default; }
.pa-cohort-complete__button::part(button) { height: 24px; min-height: 24px; padding: 0 10px; font-size: 12px; line-height: 1; }
.pa-execution-guidance { display: grid; gap: 8px; }
@media (max-width: 700px) {
  .pa-cohort-builder > div { margin-left: 0; width: 100%; }
  .pa-cohort-builder > div mc-button:last-child { margin-left: auto; }
}
</style>
