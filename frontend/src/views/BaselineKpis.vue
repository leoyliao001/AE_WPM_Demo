<template>
  <PageShell
    title="Baseline & KPIs"
    :show-heading="false"
    :back-to="backTo"
    back-label="Back to Toll Gates"
    :show-back-link="false"
    full-width
  >
    <div class="bk-page">
      <div v-if="loading" class="bk-panel" role="status">Loading Baseline &amp; KPIs...</div>
      <div v-if="error" class="bk-alert bk-alert--error" role="alert">{{ error }}</div>
      <div v-if="success" class="bk-alert bk-alert--success" role="status">{{ success }}</div>

      <template v-if="record && !loading">
        <header class="bk-title-row bk-heading">
          <div>
            <p class="bk-eyebrow">Monitor &amp; Control</p>
            <h1>Baseline &amp; KPIs</h1>
            <p class="bk-subtitle">Track weekly performance against the approved project baseline.</p>
          </div>
          <div class="bk-project"><strong>{{ record.projectName }}</strong><span>{{ record.migrationRequestId }}</span></div>
        </header>
        <section class="bk-panel bk-edit-session" aria-label="Page edit session">
          <div>
            <strong v-if="leaseCanEdit">Editing: {{ leaseStatus.ownerEmail }} · {{ formatRemaining(leaseRemaining) }} remaining</strong>
            <strong v-else-if="leaseStatus.locked">Editing: {{ leaseStatus.ownerEmail }}</strong>
            <strong v-else>Page is available for editing</strong>
            <p v-if="leaseCanEdit && leaseRemaining <= 120" class="bk-warning">Your edit session is ending soon. Save your changes before time runs out.</p>
            <p v-else-if="leaseToken && !leaseCanEdit">Editing is paused until your session can be verified.</p>
            <p v-else-if="!leaseCanEdit">This page is read-only until you start an edit session. Sessions last up to 10 minutes.</p>
            <p v-if="!leaseToken" class="bk-hint">Lock status checks every {{ leaseAutoRefresh ? 10 : 45 }} seconds; use Refresh to check now.</p>
            <p v-if="leaseError" class="bk-alert bk-alert--error" role="alert">{{ leaseError }}</p>
          </div>
          <div class="bk-actions__right">
            <label v-if="!leaseToken" class="bk-refresh-toggle">
              <input v-model="leaseAutoRefresh" type="checkbox" role="switch" />
              Auto refresh every 10 seconds
            </label>
            <mc-button v-if="!leaseToken" appearance="neutral" variant="outlined" label="Refresh" :disabled="leaseRefreshing || leaseBusy" @click="refreshLeaseStatus" />
            <mc-button v-if="leaseToken" appearance="neutral" variant="outlined" label="Finish editing" :disabled="busy || leaseBusy" @click="finishEditing" />
            <mc-button v-else-if="canStartEditing" appearance="primary" label="Edit" :disabled="busy || leaseBusy || leaseStatus.locked" @click="startEditing" />
          </div>
        </section>
        <div class="bk-hero">
          <div class="bk-metrics">
            <article><span>TOTAL COHORTS</span><strong>{{ record.cohorts.length }}</strong></article>
            <article><span>SUBMITTED</span><strong>{{ setupCount }}</strong></article>
            <article><span>DRAFT</span><strong>{{ weeklyResultCount }}</strong></article>
            <article><span>PROJECT LOCATION</span><strong>—</strong></article>
          </div>
        </div>

        <section class="bk-mode bk-panel" aria-label="Baseline and KPI working mode">
          <div class="bk-mode__heading">
            <div>
              <h2>Choose how to maintain Cohorts</h2>
              <p>Choose one method for this project. Changes are saved for everyone.</p>
            </div>
            <span v-if="!record.permissions.unlock" class="bk-hint">Only the Migration Manager or a Super Admin can change modes or manage groups.</span>
          </div>
          <div class="bk-mode__options">
            <button type="button" class="bk-mode__option" :class="{ 'is-active': record.mode === 'individual' }" :disabled="busy || !leaseCanEdit || !record.permissions.unlock" :aria-pressed="record.mode === 'individual'" @click="requestMode('individual')">
              <strong>Individual mode</strong>
              <span>Maintain each Cohort separately, using the existing workflow.</span>
            </button>
            <button type="button" class="bk-mode__option" :class="{ 'is-active': record.mode === 'group' }" :disabled="busy || !leaseCanEdit || !record.permissions.unlock" :aria-pressed="record.mode === 'group'" @click="requestMode('group')">
              <strong>Group mode</strong>
              <span>Edit the selected source Cohort to synchronize its group; save to keep the changes.</span>
            </button>
          </div>
        </section>

        <section v-if="record.mode === 'group'" class="bk-panel bk-groups" aria-label="Cohort groups">
          <div class="bk-mode__heading">
            <div>
              <h2>Cohort groups</h2>
              <p>Each Cohort can belong to one group. Ungrouped Cohorts remain independent.</p>
            </div>
            <mc-button v-if="record.permissions.unlock" appearance="primary" label="+ Create group" :disabled="busy || !leaseCanEdit || !record.cohorts.length" @click="openGroup()" />
          </div>
          <p v-if="!record.groups.length" class="bk-hint">No groups yet. Select Cohorts and a source when creating a group.</p>
        </section>

        <details class="bk-guide">
          <summary>How to use Baseline &amp; KPIs</summary>
          <ol>
            <li>Individual mode keeps each Cohort independent. In Group mode, only the selected source Cohort can be edited; other group members are read-only except for their countries. KPI definitions, results, start date, and comments update immediately across the group as a local draft; save the relevant changes to keep them. Hypercare extensions synchronize when saved.</li>
            <li>In Group mode, a Migration Manager or Super Admin selects the source Cohort and provides a reason before synchronizing a group. Existing values in other members are overwritten. Unsaved changes are not included. Switching to Individual mode keeps the current data and removes group assignments.</li>
            <li>Expand or collapse a group to view its Cohorts. Cohorts not assigned to a group appear under Ungroup.</li>
            <li>In Group mode, save each Cohort's country before saving a group KPI setup. Saving a country preserves other draft inputs; other save actions reload the page and discard drafts not included in that action. Existing role permissions, locks, and unlock reasons still apply to normal edits.</li>
            <li>Select countries and a Hypercare start date for each Cohort. Countries can belong to only one Cohort.</li>
            <li>Add KPI rows, complete the KPI definition fields, then save to lock them. Only the assigned Migration Manager or a Super Admin can unlock them with a recorded reason; saving changes locks them again.</li>
            <li>Country, Hypercare start date, and Additional Comments stay editable after setup is locked. Use <strong>Save Cohort details &amp; comments</strong> to persist those changes.</li>
            <li>Setup locking does not lock weekly results. Assigned weekly editors can enter and save results after setup is saved; results are compared with the chosen target baseline.</li>
            <li>To add monitoring time, select <strong>+ Extend Hypercare weeks</strong>, enter the number of weeks and a reason, then select <strong>Add weeks</strong>. The total cannot exceed 10 weeks.</li>
          </ol>
        </details>

        <div v-if="!record.cohorts.length" class="bk-panel bk-empty">
          <h2>No Resources Cohorts yet</h2>
          <p>Create cohorts in the project's Resources page. This page will show one card for each saved Cohort.</p>
          <mc-button appearance="primary" label="Open Resources" @click="openResources" />
        </div>

        <div v-for="displayGroup in displayGroups" :key="displayGroup.key" class="bk-cohort-group">
          <div v-if="record.mode === 'group'" class="bk-group-heading">
            <button type="button" class="bk-group-toggle" :aria-expanded="!collapsedGroups.has(displayGroup.key)" :aria-controls="`bk-cohorts-${displayGroup.key}`" @click="toggleGroup(displayGroup.key)">
              <span class="bk-group-toggle__arrow" aria-hidden="true">{{ collapsedGroups.has(displayGroup.key) ? '▸' : '▾' }}</span>
              <strong>{{ displayGroup.name }}</strong>
              <span class="bk-group-toggle__count">{{ displayGroup.cohorts.length }} Cohort{{ displayGroup.cohorts.length === 1 ? '' : 's' }}</span>
              <span v-if="displayGroup.group" class="bk-group-toggle__count">Source: {{ displayGroup.group.source || 'Select a source in Edit group' }}</span>
            </button>
            <div v-if="displayGroup.group && record.permissions.unlock" class="bk-actions__right">
              <mc-button appearance="neutral" variant="outlined" label="Edit group" :disabled="busy || !leaseCanEdit" @click="openGroup(displayGroup.group)" />
              <mc-button appearance="neutral" variant="outlined" label="Delete group" :disabled="busy || !leaseCanEdit" @click="groupToDelete = displayGroup.group" />
            </div>
          </div>
          <div :id="`bk-cohorts-${displayGroup.key}`" v-show="record.mode !== 'group' || !collapsedGroups.has(displayGroup.key)">
            <p v-if="record.mode === 'group' && !displayGroup.cohorts.length" class="bk-hint bk-group-empty">No Cohorts in this group.</p>
        <section
          v-for="cohort in displayGroup.cohorts"
          :key="cohort.name"
          class="bk-cohort bk-panel"
          :class="{ 'bk-cohort--grouped': record.mode === 'group' }"
        >
          <header class="bk-cohort__head">
            <div>
              <p class="bk-eyebrow">Cohort</p>
              <h2>{{ cohort.name }}</h2>
              <p class="bk-cohort__meta">
                {{ countryLabel(cohort) }} · {{ cohort.weeks }} Hypercare weeks
                <span v-if="cohort.startDate"> · starts {{ formatDate(cohort.startDate) }}</span>
              </p>
            </div>
            <span class="bk-status" :class="{ 'bk-status--ready': cohort.setupSubmitted }">
              {{ cohort.setupSubmitted ? (cohort.setupLocked ? 'Setup locked' : 'Setup unlocked') : 'Setup required' }}
            </span>
          </header>
          <p v-if="groupFor(cohort.name)" class="bk-group-note">
            Group: <strong>{{ groupFor(cohort.name).name }}</strong> ·
            <template v-if="groupFor(cohort.name).source">
              {{ canEditGroupCohort(cohort) ? 'Source Cohort: edit here to update the group.' : `Read-only except country. Edit ${groupFor(cohort.name).source} to update this Cohort.` }}
              Draft changes are shown immediately; save to keep them.
            </template>
            <template v-else>No source Cohort is available. A Migration Manager or Super Admin must select one in Edit group.</template>
          </p>

          <div class="bk-owner-grid">
            <p><strong>Setup owners (Area POC / Area SME / Migration Manager):</strong> {{ peopleText(['areaPoc', 'areaSmes', 'migrationManagers']) }}</p>
            <p><strong>Weekly editors (GSC SME / GSC Leaders / Migration Manager):</strong> {{ peopleText(['gscSmes', 'gscLeaders', 'migrationManagers']) }}</p>
          </div>

          <section class="bk-setup" aria-label="Cohort setup">
            <div class="bk-section-head">
              <div>
                <h3>Cohort setup</h3>
                <p>Choose countries and define each KPI before weekly results can be entered.</p>
                <p v-if="cohort.setupSubmitted" class="bk-lock-note">
                  {{ !canEditGroupCohort(cohort)
                    ? 'KPI information is read-only for this Cohort. Its country remains editable.'
                    : cohort.setupLocked
                    ? 'KPI definition fields are locked. Country, start date, comments, and assigned weekly results remain editable.'
                    : 'KPI definition fields are unlocked; saving the setup will lock them again. Cohort details, comments, and weekly results remain editable.' }}
                </p>
                <p v-if="!processOptions.length" class="bk-hint">Complete and save Opportunity Assessment to provide selected L3 Process options.</p>
              </div>
            </div>

            <div class="bk-setup-fields">
              <div class="bk-country-field">
                <div class="bk-field">
                  <span>COUNTRY SELECTION</span>
                  <mc-multi-select
                    label="COUNTRY SELECTION"
                    hiddenlabel
                    class="bk-country-select"
                    fit="medium"
                    width="full-width"
                    listsearch
                    optionsheight="260px"
                    placeholder="Select countries"
                    :value.prop="cohort.countries"
                    :disabled="!canEditCountry() || busy"
                    @optionselected="selectCountries(cohort, $event)"
                  >
                    <mc-option
                      v-for="country in availableCountries(cohort)"
                      :key="country"
                      :value="country"
                    >{{ country }}</mc-option>
                  </mc-multi-select>
                </div>
                <p class="bk-hint">Countries already assigned to another Cohort are unavailable.</p>
                <p v-if="!availableCountries(cohort).length" class="bk-hint">No eligible countries for this project's Region and Area.</p>
                <p class="bk-selected"><strong>Selected:</strong> {{ cohort.countries.join(', ') || 'None' }}</p>
                <mc-button v-if="record.mode === 'group' && canEditCountry()" appearance="neutral" variant="outlined" fit="small" label="Save Cohort country" :disabled="busy || !cohort.countries.length" @click="saveCountry(cohort)" />
              </div>
              <label class="bk-field">
                <span>Hypercare start date</span>
                <mc-input
                  label="Hypercare start date"
                  hiddenlabel
                  fit="medium"
                  width="full-width"
                  type="date"
                  :value.prop="cohort.startDate"
                  :disabled="!canEditDetails(cohort) || busy"
                  @input="cohort.startDate = $event.target.value; syncGroupDraft(record, cohort, 'startDate')"
                />
              </label>
              <div class="bk-hypercare-readonly">
                <span>HYPERCARE PERIOD</span>
                <strong>{{ cohort.weeks }} weeks</strong>
                <small>Maximum 10 weeks, including extensions.</small>
              </div>
            </div>

            <div class="bk-table-scroll">
              <table class="bk-table">
                <thead>
                  <tr>
                    <th>Country</th>
                    <th>Process</th>
                    <th>Dimension</th>
                    <th>KPI</th>
                    <th>KPI Definition / Formula</th>
                    <th>Frequency</th>
                    <th>Global Target (%)</th>
                    <th>Area Baseline (%)</th>
                    <th>Measure</th>
                    <th>Target Baseline</th>
                    <th v-for="(week, index) in cohort.weeks" :key="`week-header-${index}`">
                      Week {{ index + 1 }}<small>{{ weekRange(cohort, index) }}</small>
                    </th>
                    <th>Additional Comments</th>
                    <th v-if="cohort.setupSubmitted">Hypercare</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="kpi in cohort.kpis" :key="kpi.id">
                    <td><strong>{{ countryLabel(cohort) }}</strong></td>
                    <td>
                      <mc-multi-select
                        label="Process"
                        hiddenlabel
                        fit="small"
                        width="full-width"
                        listsearch
                        placeholder="Select one or more L3 Processes"
                        :value.prop="kpi.process"
                        :disabled="!canEditDefinitions(cohort) || busy"
                        @optionselected="selectProcess(cohort, kpi, $event)"
                      >
                        <mc-option v-for="option in processOptions" :key="option" :value="option">{{ option }}</mc-option>
                      </mc-multi-select>
                    </td>
                    <td>
                      <mc-select
                        label="Dimension"
                        hiddenlabel
                        fit="small"
                        width="full-width"
                        :value.prop="kpi.dimension"
                        :disabled="!canEditDefinitions(cohort) || busy"
                        @optionselected="setSelect(cohort, kpi, 'dimension', $event)"
                      >
                        <mc-option value="">Select</mc-option>
                        <mc-option v-for="option in dimensionOptions" :key="option" :value="option">{{ option }}</mc-option>
                      </mc-select>
                    </td>
                    <td>
                      <mc-input
                        label="KPI"
                        hiddenlabel
                        fit="small"
                        width="full-width"
                        maxlength="50"
                        :value.prop="kpi.kpi"
                        :disabled="!canEditDefinitions(cohort) || busy"
                        @input="kpi.kpi = $event.target.value; syncGroupDraft(record, cohort, 'kpis')"
                      />
                      <small class="bk-count">{{ kpi.kpi.length }}/50</small>
                      <mc-button
                        v-if="canEditDefinitions(cohort) && cohort.kpis.length > 1"
                        appearance="neutral"
                        variant="outlined"
                        label="Remove KPI"
                        :disabled="busy"
                        @click="removeKpi(cohort, kpi.id)"
                      />
                    </td>
                    <td>
                      <mc-input
                        label="KPI Definition / Formula"
                        hiddenlabel
                        fit="small"
                        width="full-width"
                        maxlength="100"
                        :value.prop="kpi.definition"
                        :disabled="!canEditDefinitions(cohort) || busy"
                        @input="kpi.definition = $event.target.value; syncGroupDraft(record, cohort, 'kpis')"
                      />
                      <small class="bk-count">{{ kpi.definition.length }}/100</small>
                    </td>
                    <td>
                      <mc-select
                        label="Frequency"
                        hiddenlabel
                        fit="small"
                        width="full-width"
                        :value.prop="kpi.frequency"
                        :disabled="!canEditDefinitions(cohort) || busy"
                        @optionselected="setSelect(cohort, kpi, 'frequency', $event)"
                      >
                        <mc-option value="Weekly">Weekly</mc-option>
                      </mc-select>
                    </td>
                    <td>
                      <div class="bk-percent">
                        <mc-input
                          label="Global Target (%)"
                          hiddenlabel
                          fit="small"
                          width="full-width"
                          type="number"
                          step="1"
                          :value.prop="kpi.globalTarget"
                          :disabled="!canEditDefinitions(cohort) || busy"
                          @input="setInteger(cohort, kpi, 'globalTarget', $event)"
                        />
                        <span>%</span>
                      </div>
                    </td>
                    <td>
                      <div class="bk-percent">
                        <mc-input
                          label="Area Baseline (%)"
                          hiddenlabel
                          fit="small"
                          width="full-width"
                          type="number"
                          step="1"
                          :value.prop="kpi.areaBaseline"
                          :disabled="!canEditDefinitions(cohort) || busy"
                          @input="setInteger(cohort, kpi, 'areaBaseline', $event)"
                        />
                        <span>%</span>
                      </div>
                    </td>
                    <td>
                      <mc-select
                        label="Measure"
                        hiddenlabel
                        fit="small"
                        width="full-width"
                        :value.prop="kpi.measure"
                        :disabled="!canEditDefinitions(cohort) || busy"
                        @optionselected="setSelect(cohort, kpi, 'measure', $event)"
                      >
                        <mc-option v-for="option in measureOptions" :key="option" :value="option">{{ option }}</mc-option>
                      </mc-select>
                    </td>
                    <td>
                      <mc-select
                        label="Target Baseline"
                        hiddenlabel
                        fit="small"
                        width="full-width"
                        :value.prop="kpi.targetBaseline"
                        :disabled="!canEditDefinitions(cohort) || busy"
                        @optionselected="setSelect(cohort, kpi, 'targetBaseline', $event)"
                      >
                        <mc-option value="Global">Global</mc-option>
                        <mc-option value="Area">Area</mc-option>
                      </mc-select>
                    </td>
                    <td
                      v-for="(value, index) in kpi.weeklyValues"
                      :key="`${kpi.id}-week-${index}`"
                      :class="{ 'bk-week-cell--locked': !canEditWeekly(cohort) || kpi.hypercareClosedAt }"
                    >
                      <div class="bk-week-field">
                        <mc-input
                          :label="`Week ${index + 1} result`"
                          hiddenlabel
                          fit="small"
                          width="full-width"
                          type="number"
                          step="any"
                          placeholder="Result"
                          :value.prop="value"
                          :disabled="!canEditWeekly(cohort) || !!kpi.hypercareClosedAt || busy"
                          @input="setWeekValue(cohort, kpi, index, $event)"
                        />
                        <small
                          v-if="weekStatus(kpi, index)"
                          :class="weekStatus(kpi, index) === 'Met' ? 'bk-met' : 'bk-below'"
                        >{{ weekStatus(kpi, index) }}</small>
                      </div>
                    </td>
                    <td class="bk-comments-cell">
                      <mc-textarea
                        :label="`Additional Comments for ${kpi.kpi || 'KPI'}`"
                        hiddenlabel
                        :rows="2"
                        maxlength="500"
                        :value.prop="kpi.additionalComments"
                        :disabled="!canEditDetails(cohort) || busy"
                        @input="kpi.additionalComments = $event.target.value; syncGroupDraft(record, cohort, 'kpis')"
                      />
                      <small class="bk-count">{{ kpi.additionalComments.length }}/500</small>
                    </td>
                    <td v-if="cohort.setupSubmitted" class="bk-hypercare-cell">
                      <template v-if="kpi.hypercareClosedAt">
                        <span class="bk-hypercare-closed" :title="`Closed by ${kpi.hypercareClosedBy || '—'}`">Closed · {{ formatTimestamp(kpi.hypercareClosedAt) }}</span>
                        <mc-button
                          v-if="record.permissions.unlock && canEditGroupCohort(cohort)"
                          appearance="neutral"
                          variant="outlined"
                          fit="small"
                          label="Reopen"
                          :disabled="busy || !leaseCanEdit"
                          @click="reopenHypercare(cohort, kpi)"
                        />
                      </template>
                      <mc-button
                        v-else-if="canEditWeekly(cohort)"
                        appearance="primary"
                        fit="small"
                        label="Close Hypercare"
                        :disabled="busy"
                        @click="closeHypercare(cohort, kpi)"
                      />
                      <span v-else class="bk-hint">Open</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="bk-actions">
              <div class="bk-actions__left">
                <mc-button
                  v-if="canEditDefinitions(cohort)"
                  appearance="neutral"
                  variant="outlined"
                  label="+ Add KPI row"
                  :disabled="busy || cohort.kpis.length >= 100"
                  @click="addKpi(cohort)"
                />
                <mc-button
                  v-if="cohort.setupSubmitted && cohort.setupLocked && record.permissions.unlock && canEditGroupCohort(cohort) && !cohort.unlockOpen"
                  appearance="neutral"
                  variant="outlined"
                  label="Unlock KPI setup"
                  :disabled="busy || !leaseCanEdit"
                  @click="cohort.unlockOpen = true"
                />
                <mc-button
                  v-if="cohort.setupSubmitted && record.permissions.extend && canEditGroupCohort(cohort) && !cohort.extensionOpen && cohort.weeks < maxWeeks"
                  appearance="neutral"
                  variant="outlined"
                  label="+ Extend Hypercare weeks"
                  :disabled="busy || !leaseCanEdit"
                  @click="cohort.extensionOpen = true"
                />
              </div>
              <div class="bk-actions__right">
                <mc-button
                  v-if="cohort.setupSubmitted && cohort.setupLocked && canEditDetails(cohort)"
                  appearance="neutral"
                  variant="outlined"
                  label="Save Cohort details & comments"
                  :disabled="busy || !leaseCanEdit"
                  @click="saveDetails(cohort)"
                />
                <mc-button
                  v-if="canEditDefinitions(cohort)"
                  appearance="primary"
                  :label="cohort.setupSubmitted ? 'Save KPI setup and lock' : 'Save and lock KPI setup'"
                  :disabled="busy || !leaseCanEdit"
                  @click="saveSetup(cohort)"
                />
                <mc-button
                  v-if="canEditWeekly(cohort)"
                  appearance="primary"
                  label="Submit weekly results"
                  :disabled="busy || !leaseCanEdit"
                  @click="saveWeekly(cohort)"
                />
              </div>
            </div>
            <div v-if="cohort.unlockOpen && canEditGroupCohort(cohort)" class="bk-unlock-form">
              <label class="bk-field bk-unlock-reason">
                <span>Reason for unlocking KPI setup <b>*</b></span>
                <mc-textarea
                  label="Unlock reason"
                  hiddenlabel
                  :rows="3"
                  maxlength="2000"
                  :value.prop="cohort.unlockReason"
                  :disabled="busy || !leaseCanEdit"
                  @input="cohort.unlockReason = $event.target.value"
                />
              </label>
              <div class="bk-unlock-actions">
                <small>The reason, your account, and the unlock time will be recorded.</small>
                <div>
                  <mc-button
                    appearance="primary"
                    label="Unlock setup"
                    :disabled="busy || !leaseCanEdit || !cohort.unlockReason.trim()"
                    @click="unlockSetup(cohort)"
                  />
                  <mc-button
                    appearance="neutral"
                    variant="outlined"
                    label="Cancel"
                    :disabled="busy"
                    @click="cohort.unlockOpen = false"
                  />
                </div>
              </div>
            </div>
          </section>

          <ul v-if="cohort.setupUnlockHistory.length" class="bk-extension-history">
            <li v-for="(entry, index) in cohort.setupUnlockHistory" :key="`${entry.unlockedAt}-${index}`">
              KPI setup unlocked · {{ formatTimestamp(entry.unlockedAt) }} · {{ entry.by }} — {{ entry.reason }}
            </li>
          </ul>

          <section v-if="cohort.setupSubmitted && record.permissions.extend && canEditGroupCohort(cohort)" class="bk-extension">
            <div class="bk-section-head">
              <div><h3>Hypercare extension</h3><p>Add dated weekly columns. Existing and additional weeks cannot exceed 10.</p></div>
            </div>
            <div v-if="cohort.extensionOpen" class="bk-extension-form">
              <label class="bk-field bk-extension-weeks">
                <span>Additional weeks (maximum {{ maxWeeks - cohort.weeks }})</span>
                <mc-input
                  label="Additional weeks"
                  hiddenlabel
                  type="number"
                  min="1"
                  :max="maxWeeks - cohort.weeks"
                  step="1"
                  :value.prop="cohort.additionalWeeks"
                  :disabled="busy || !leaseCanEdit"
                  @input="cohort.additionalWeeks = $event.target.value"
                />
              </label>
              <label class="bk-field bk-extension-reason">
                <span>Reason for extension <b>*</b></span>
                <mc-textarea
                  label="Extension reason"
                  hiddenlabel
                  :rows="3"
                  maxlength="2000"
                  :value.prop="cohort.extensionReason"
                  :disabled="busy || !leaseCanEdit"
                  @input="cohort.extensionReason = $event.target.value"
                />
              </label>
              <div class="bk-extension-actions">
                <p>New weekly columns will be added to the end of the Cohort table.</p>
                <div>
                  <mc-button
                    appearance="primary"
                    label="Add weeks"
                    :disabled="busy || !leaseCanEdit || !cohort.extensionReason.trim() || !Number(cohort.additionalWeeks) || Number(cohort.additionalWeeks) > maxWeeks - cohort.weeks"
                    @click="extendHypercare(cohort)"
                  />
                  <mc-button appearance="neutral" variant="outlined" label="Cancel" :disabled="busy" @click="cohort.extensionOpen = false" />
                </div>
              </div>
            </div>
            <ul v-if="cohort.extensionReasons.length" class="bk-extension-history">
              <li v-for="(entry, index) in cohort.extensionReasons" :key="`${entry.extendedAt}-${index}`">
                <strong>+{{ entry.additionalWeeks }} week{{ entry.additionalWeeks === 1 ? '' : 's' }}</strong>
                · {{ entry.extendedAt }} · {{ entry.by }} — {{ entry.reason }}
              </li>
            </ul>
          </section>
          <p v-else-if="cohort.setupSubmitted && canEditGroupCohort(cohort)" class="bk-hint">
            Hypercare extension access: {{ peopleText(['gscSmes', 'gscLeaders', 'migrationManagers']) }}.
          </p>
        </section>
          </div>
        </div>
      </template>
      <mc-dialog :open="Boolean(pendingMode)" heading="Switch working mode?" dimension="small" showclosebutton hasfooterslot @closing="pendingMode = ''">
        <p v-if="pendingMode === 'group'">Group mode synchronizes KPI information between group members. Only the selected source Cohort can be edited; countries remain independent.</p>
        <p v-else>Individual mode keeps the current Cohort data but removes all group assignments. Create new groups if you switch back later.</p>
        <p>Unsaved changes on this page will be discarded. Continue?</p>
        <p v-if="error" class="bk-alert bk-alert--error" role="alert">{{ error }}</p>
        <mc-button slot="secondaryAction" appearance="neutral" variant="outlined" label="Cancel" @click="pendingMode = ''" />
        <mc-button slot="primaryAction" appearance="primary" label="Switch mode" :disabled="busy || !leaseCanEdit" @click="confirmMode" />
      </mc-dialog>
      <mc-dialog :open="groupDialogOpen" :heading="groupDraft.id ? 'Edit group' : 'Create group'" dimension="medium" showclosebutton hasfooterslot @closing="groupDialogOpen = false">
        <div class="bk-group-form">
          <label>Group name <input v-model.trim="groupDraft.name" maxlength="100" type="text" :disabled="!leaseCanEdit || busy" /></label>
          <fieldset :disabled="!leaseCanEdit || busy">
            <legend>Cohorts</legend>
            <label v-for="cohort in availableGroupCohorts" :key="cohort.name" class="bk-group-choice">
              <input v-model="groupDraft.members" type="checkbox" :value="cohort.name" /> {{ cohort.name }}
            </label>
          </fieldset>
          <label>Source Cohort
            <select v-model="groupDraft.source" :disabled="!leaseCanEdit || busy">
              <option value="">Select a source</option>
              <option v-for="name in groupDraft.members" :key="name" :value="name">{{ name }}</option>
            </select>
          </label>
          <p class="bk-warning">Only the selected source Cohort can be edited. Confirming overwrites the other selected Cohorts' saved KPI definitions, weekly results, dates, weeks, comments, and setup lock state with the source. Countries and audit history remain separate. Unsaved changes are discarded.</p>
          <label>Reason for synchronization <textarea v-model.trim="groupDraft.reason" rows="3" maxlength="2000" :disabled="!leaseCanEdit || busy" /></label>
          <p v-if="groupFormError" class="bk-alert bk-alert--error" role="alert">{{ groupFormError }}</p>
        </div>
        <mc-button slot="secondaryAction" appearance="neutral" variant="outlined" label="Cancel" @click="groupDialogOpen = false" />
        <mc-button slot="primaryAction" appearance="primary" label="Confirm and synchronize" :disabled="busy || !leaseCanEdit" @click="saveGroup" />
      </mc-dialog>
      <mc-dialog :open="Boolean(groupToDelete)" heading="Delete group?" dimension="small" showclosebutton hasfooterslot @closing="groupToDelete = null">
        <p>This removes the group assignment. Cohorts keep their current data and can be edited independently.</p>
        <p>Unsaved changes on this page will be discarded.</p>
        <p v-if="error" class="bk-alert bk-alert--error" role="alert">{{ error }}</p>
        <mc-button slot="secondaryAction" appearance="neutral" variant="outlined" label="Cancel" @click="groupToDelete = null" />
        <mc-button slot="primaryAction" appearance="error" label="Delete group" :disabled="busy || !leaseCanEdit" @click="deleteGroup" />
      </mc-dialog>
    </div>
  </PageShell>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import axios from 'axios'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-input'
import '@maersk-global/mds-components-core/mc-multi-select'
import '@maersk-global/mds-components-core/mc-option'
import '@maersk-global/mds-components-core/mc-select'
import '@maersk-global/mds-components-core/mc-textarea'
import '@maersk-global/mds-components-core/mc-dialog'
import { useTopbarBackLink } from '../composables/useTopbarBackLink.js'
import { useTopbarNotice } from '../composables/useTopbarNotice.js'
import { useProjectPageEditLease } from '../composables/useProjectPageEditLease.js'
import { useUnsavedChanges } from '../composables/useUnsavedChanges.js'
import { canEditGroupCohort as isGroupSourceOrUngrouped, nextGroupName, syncGroupDraft } from '../utils/baselineKpiGroups.js'
import PageShell from '../components/PageShell.vue'

const route = useRoute()
const router = useRouter()
const projectId = computed(() => String(route.params.id || ''))
const backTo = computed(() => `/toll-gates?project=${encodeURIComponent(projectId.value)}`)
useTopbarBackLink(backTo, 'Back to Toll Gates')
const endpoint = computed(() => `/api/migration-dashboard/projects/${projectId.value}/baseline-kpis/`)
const record = ref(null)
const loading = ref(true)
const busy = ref(false)
const error = ref('')
const success = ref('')
const pendingMode = ref('')
const groupDialogOpen = ref(false)
const groupToDelete = ref(null)
const groupFormError = ref('')
const groupDraft = ref({ id: '', name: '', members: [], source: '', reason: '' })
const collapsedGroups = ref(new Set())
const savedContent = ref('')
const groupDraftBaseline = ref('')
const {
  status: leaseStatus, token: leaseToken, busy: leaseBusy, error: leaseError,
  refreshing: leaseRefreshing, autoRefresh: leaseAutoRefresh, refresh: refreshLeaseStatus,
  remaining: leaseRemaining, canEdit: leaseCanEdit, acquire: acquireLease, release: releaseLease,
  invalidate: invalidateLease,
} = useProjectPageEditLease(projectId, 'baseline-kpis')
const content = cohorts => JSON.stringify((cohorts || []).map(cohort => ({
  name: cohort.name, countries: cohort.countries, startDate: cohort.startDate, kpis: cohort.kpis,
})))
const dirty = computed(() => Boolean(record.value) && (
  content(record.value.cohorts) !== savedContent.value
  || (groupDialogOpen.value && JSON.stringify(groupDraft.value) !== groupDraftBaseline.value)
  || record.value.cohorts.some(cohort =>
    cohort.unlockReason || cohort.extensionReason || (cohort.extensionOpen && cohort.additionalWeeks !== '1'))
))
useUnsavedChanges(dirty, computed(() => loading.value || busy.value || leaseBusy.value))
onBeforeRouteUpdate(async to => {
  if (String(to.params.id || '') !== projectId.value && leaseToken.value) {
    return await releaseLease()
  }
  return true
})
const canStartEditing = computed(() => Boolean(record.value && Object.values({
  setup: record.value.permissions.setup,
  weekly: record.value.permissions.weekly,
  unlock: record.value.permissions.unlock,
  extend: record.value.permissions.extend,
}).some(Boolean)))
const maxWeeks = 10
const dimensionOptions = ['Service', 'Quality', 'Governance', 'Customer', 'Operating Model', 'Capacity']
const measureOptions = ['>=', '<=', '=', '>', '<']

const processOptions = computed(() => record.value?.processOptions || [])
useTopbarNotice(computed(() => {
  if (!record.value || loading.value) return null
  const warnings = []
  if (!record.value.cohorts.length) {
    warnings.push({ key: 'cohorts', message: 'Create cohorts in Resources before maintaining Baseline & KPIs.', to: `/migration-dashboard/${projectId.value}/resources?from=toll-gates&project=${projectId.value}`, linkLabel: 'Open Resources' })
  } else if (!processOptions.value.length) {
    warnings.push({ key: 'processes', message: 'Complete and save Opportunity Assessment to provide selected L3 Process options.', to: `/migration-dashboard/${projectId.value}/opportunity-assessment?from=toll-gates&project=${projectId.value}`, linkLabel: 'Open Opportunity Assessment' })
  }
  if (!canStartEditing.value) {
    warnings.push({ key: 'permission', message: 'You do not have a role that can edit this page.' })
  } else if (!leaseToken.value && leaseStatus.value.locked) {
    warnings.push({ key: 'locked', message: `An edit session is held by ${leaseStatus.value.ownerEmail || 'another user'}. Refresh the session status before editing.` })
  } else if (leaseCanEdit.value && leaseRemaining.value <= 120) {
    warnings.push({ key: 'expiring', message: 'Your edit session is ending soon. Save your changes before time runs out.' })
  }
  return warnings.length ? { heading: 'Baseline & KPIs needs attention', warnings } : null
}))
const setupCount = computed(() => record.value?.cohorts.filter(cohort => cohort.setupSubmitted).length || 0)
const weeklyResultCount = computed(() => record.value?.cohorts.reduce(
  (count, cohort) => count + cohort.kpis.reduce(
    (rowCount, kpi) => rowCount + kpi.weeklyValues.filter(value => value !== null && value !== '').length,
    0,
  ),
  0,
) || 0)
const availableGroupCohorts = computed(() => {
  const taken = new Set((record.value?.groups || [])
    .filter(group => group.id !== groupDraft.value.id)
    .flatMap(group => group.members))
  return (record.value?.cohorts || []).filter(cohort => !taken.has(cohort.name))
})
const displayGroups = computed(() => {
  if (!record.value) return []
  const cohorts = record.value.cohorts
  if (record.value.mode !== 'group') return [{ key: 'individual', cohorts }]
  const groups = record.value.groups.map(group => ({
    key: `group-${group.id}`,
    name: group.name,
    group,
    cohorts: cohorts.filter(cohort => group.members.includes(cohort.name)),
  }))
  const groupedNames = new Set(record.value.groups.flatMap(group => group.members))
  groups.push({
    key: 'ungrouped',
    name: 'Ungroup',
    group: null,
    cohorts: cohorts.filter(cohort => !groupedNames.has(cohort.name)),
  })
  return groups
})

function toggleGroup(key) {
  const collapsed = new Set(collapsedGroups.value)
  if (collapsed.has(key)) collapsed.delete(key)
  else collapsed.add(key)
  collapsedGroups.value = collapsed
}

function groupFor(name) {
  if (record.value?.mode !== 'group') return null
  return record.value.groups.find(group => group.members.includes(name)) || null
}

function requestMode(mode) {
  if (mode !== record.value?.mode) {
    error.value = ''
    pendingMode.value = mode
  }
}

async function confirmMode() {
  if (await saveAction('mode', { mode: pendingMode.value }, 'Working mode updated.')) {
    pendingMode.value = ''
  }
}

function openGroup(group) {
  error.value = ''
  groupDraft.value = {
    id: group?.id || '',
    name: group ? group.name : nextGroupName(record.value.groups),
    members: [...(group?.members || [])],
    source: group?.source || '',
    reason: '',
  }
  groupFormError.value = ''
  groupDraftBaseline.value = JSON.stringify(groupDraft.value)
  groupDialogOpen.value = true
}

async function saveGroup() {
  const { id, name, members, source, reason } = groupDraft.value
  if (!name || !members.length || !members.includes(source) || !reason) {
    groupFormError.value = 'Enter a group name, select Cohorts and a source, and provide a reason.'
    return
  }
  const saved = await saveAction('group', {
    groupId: id || crypto.randomUUID(), name, members, source, reason,
  }, 'Group saved and synchronized.')
  if (saved) groupDialogOpen.value = false
  else groupFormError.value = error.value
}

async function deleteGroup() {
  if (await saveAction('delete_group', { groupId: groupToDelete.value.id }, 'Group removed. Cohort data was retained.')) {
    groupToDelete.value = null
  }
}

async function saveCountry(cohort) {
  await saveAction('country', { cohortName: cohort.name, countries: [...cohort.countries] }, `${cohort.name} country saved.`)
}

async function load() {
  loading.value = true
  error.value = ''
  success.value = ''
  try {
    const { data } = await axios.get(endpoint.value)
    record.value = {
      ...data,
      cohorts: (data.cohorts || []).map(cohort => ({
        ...cohort,
        countries: [...(cohort.countries || [])],
        kpis: (cohort.kpis || []).map(kpi => ({
          ...kpi,
          process: processValues(kpi.process),
          kpi: kpi.kpi || '',
          definition: kpi.definition || '',
          additionalComments: kpi.additionalComments || '',
          weeklyValues: [...(kpi.weeklyValues || [])],
        })),
        extensionReasons: [...(cohort.extensionReasons || [])],
        setupUnlockHistory: [...(cohort.setupUnlockHistory || [])],
        extensionOpen: false,
        additionalWeeks: '1',
        extensionReason: '',
        unlockOpen: false,
        unlockReason: '',
      })),
    }
    savedContent.value = content(record.value.cohorts)
    return true
  } catch (caught) {
    error.value = caught.response?.data?.error || 'Unable to load Baseline & KPIs.'
    return false
  } finally {
    loading.value = false
  }
}

function countryLabel(cohort) {
  if (cohort.countries.length > 1) return 'Multiple'
  return cohort.countries[0] || '—'
}

function availableCountries(cohort) {
  const takenElsewhere = new Set(
    record.value.cohorts
      .filter(other => other.name !== cohort.name)
      .flatMap(other => other.countries),
  )
  return record.value.countries.filter(country => !takenElsewhere.has(country))
}

function selectCountries(cohort, event) {
  const selected = selectedValues(event)
  const eligible = new Set(availableCountries(cohort))
  cohort.countries = [...new Set(selected)].filter(country => eligible.has(country))
}

function selectedValues(event) {
  const selected = Array.isArray(event?.detail)
    ? event.detail
    : Array.isArray(event?.detail?.value)
      ? event.detail.value
      : []
  return selected
    .map(option => typeof option === 'string' ? option : option?.value)
    .filter(value => typeof value === 'string' && value)
}

function selectProcess(cohort, kpi, event) {
  kpi.process = [...new Set(selectedValues(event))]
  syncGroupDraft(record.value, cohort, 'kpis')
}

function processValues(value) {
  const selected = Array.isArray(value) ? value : typeof value === 'string' ? [value] : []
  return [...new Set(selected
    .filter(item => typeof item === 'string')
    .map(item => item.trim())
    .filter(Boolean))]
}

function setSelect(cohort, target, field, event) {
  target[field] = event?.detail?.value ?? event?.target?.value ?? ''
  syncGroupDraft(record.value, cohort, 'kpis')
}

function setInteger(cohort, target, field, event) {
  const value = event.target.value
  target[field] = value === '' ? '' : value
  syncGroupDraft(record.value, cohort, 'kpis')
}

function setWeekValue(cohort, kpi, index, event) {
  const value = event.target.value
  kpi.weeklyValues[index] = value === '' ? null : value
  syncGroupDraft(record.value, cohort, 'kpis')
}

function targetValue(kpi) {
  return kpi.targetBaseline === 'Global' ? Number(kpi.globalTarget) : Number(kpi.areaBaseline)
}

function isMet(kpi, value) {
  if (value === null || value === '' || !Number.isFinite(Number(value))) return null
  const actual = Number(value)
  const target = targetValue(kpi)
  switch (kpi.measure) {
    case '>=': return actual >= target
    case '<=': return actual <= target
    case '=': return actual === target
    case '>': return actual > target
    case '<': return actual < target
    default: return null
  }
}

function weekStatus(kpi, index) {
  const result = isMet(kpi, kpi.weeklyValues[index])
  return result === null ? '' : result ? 'Met' : 'Below target'
}

function canEditWeekly(cohort) {
  return Boolean(leaseCanEdit.value && record.value?.permissions?.weekly && cohort?.setupSubmitted && canEditGroupCohort(cohort))
}

function canEditDefinitions(cohort) {
  return Boolean(
    record.value?.permissions?.setup
    && leaseCanEdit.value
    && canEditGroupCohort(cohort)
    && (!cohort?.setupSubmitted || !cohort?.setupLocked),
  )
}

function canEditGroupCohort(cohort) {
  return isGroupSourceOrUngrouped(record.value, cohort.name)
}

function canEditCountry() {
  return Boolean(leaseCanEdit.value && record.value?.permissions?.setup)
}

function canEditDetails(cohort) {
  return canEditCountry() && canEditGroupCohort(cohort)
}

function peopleText(keys) {
  const people = keys.flatMap(key => record.value?.permissions?.people?.[key] || [])
  return [...new Set(people)].join(', ') || 'Not assigned'
}

function addKpi(cohort) {
  cohort.kpis.push({
    id: crypto.randomUUID(),
    process: [],
    dimension: '',
    kpi: '',
    definition: '',
    additionalComments: '',
    frequency: 'Weekly',
    globalTarget: '',
    areaBaseline: '',
    measure: '>=',
    targetBaseline: 'Area',
    weeklyValues: Array(cohort.weeks).fill(null),
  })
  syncGroupDraft(record.value, cohort, 'kpis')
}

function removeKpi(cohort, id) {
  cohort.kpis = cohort.kpis.filter(kpi => kpi.id !== id)
  syncGroupDraft(record.value, cohort, 'kpis')
}

async function saveAction(action, payload, message) {
  if (busy.value || !leaseCanEdit.value) return false
  if (dirty.value && ['setup', 'details', 'weekly', 'unlock', 'extend', 'close_hypercare', 'reopen_hypercare'].includes(action)
      && !window.confirm('This action reloads the page. Other unsaved inputs not included in this action will be discarded. Continue?')) return false
  busy.value = true
  error.value = ''
  success.value = ''
  try {
    const { data } = await axios.put(endpoint.value, {
      action,
      revision: record.value.revision,
      editToken: leaseToken.value,
      ...payload,
    })
    const preservedState = new Map(record.value.cohorts.map(cohort => [cohort.name, {
      extensionOpen: cohort.extensionOpen,
      unlockOpen: cohort.unlockOpen,
      ...(action === 'country' ? {
        countries: [...cohort.countries],
        startDate: cohort.startDate,
        kpis: cohort.kpis.map(kpi => ({
          ...kpi,
          process: [...kpi.process],
          weeklyValues: [...kpi.weeklyValues],
        })),
      } : {}),
    }]))
    record.value = {
      ...data,
      cohorts: data.cohorts.map(cohort => ({
        ...cohort,
        countries: [...cohort.countries],
        kpis: cohort.kpis.map(kpi => ({
          ...kpi,
          process: processValues(kpi.process),
          additionalComments: kpi.additionalComments || '',
          weeklyValues: [...kpi.weeklyValues],
        })),
        extensionReasons: [...cohort.extensionReasons],
        setupUnlockHistory: [...(cohort.setupUnlockHistory || [])],
        extensionOpen: preservedState.get(cohort.name)?.extensionOpen || false,
        unlockOpen: preservedState.get(cohort.name)?.unlockOpen || false,
        additionalWeeks: '1',
        extensionReason: '',
        unlockReason: '',
        ...(action === 'country' ? {
          countries: preservedState.get(cohort.name)?.countries ?? cohort.countries,
          startDate: preservedState.get(cohort.name)?.startDate ?? cohort.startDate,
          kpis: preservedState.get(cohort.name)?.kpis ?? cohort.kpis,
        } : {}),
      })),
    }
    savedContent.value = content(data.cohorts.map(cohort => ({
      ...cohort,
      kpis: cohort.kpis.map(kpi => ({
        ...kpi, process: processValues(kpi.process),
        additionalComments: kpi.additionalComments || '', weeklyValues: [...kpi.weeklyValues],
      })),
    })))
    success.value = message
    return true
  } catch (caught) {
    error.value = caught.response?.data?.error || 'Unable to save Baseline & KPI data.'
    if (caught.response?.data?.code === 'edit_lease_lost') await invalidateLease(error.value)
    return false
  } finally {
    busy.value = false
  }
}

async function saveSetup(cohort) {
  const message = cohort.setupSubmitted
    ? `${cohort.name} KPI setup saved and locked.`
    : `${cohort.name} KPI setup saved and locked. Weekly results are now enabled.`
  await saveAction('setup', { cohort }, message)
}

async function saveDetails(cohort) {
  await saveAction(
    'details',
    {
      cohort: {
        name: cohort.name,
        countries: [...cohort.countries],
        startDate: cohort.startDate,
        kpis: cohort.kpis.map(kpi => ({
          id: kpi.id,
          additionalComments: kpi.additionalComments,
        })),
      },
    },
    `${cohort.name} Cohort details and comments saved.`,
  )
}

async function unlockSetup(cohort) {
  if (!record.value?.permissions?.unlock || !cohort?.setupLocked) return
  const saved = await saveAction(
    'unlock',
    { cohortName: cohort.name, reason: cohort.unlockReason },
    `${cohort.name} KPI definition fields unlocked. Reason recorded.`,
  )
  if (saved) {
    const current = record.value.cohorts.find(item => item.name === cohort.name)
    if (current) current.unlockOpen = false
  }
}

async function saveWeekly(cohort) {
  if (!canEditWeekly(cohort)) return
  const saved = await saveAction(
    'weekly',
    {
      cohortName: cohort.name,
      kpis: cohort.kpis.map(kpi => ({
        id: kpi.id,
        weeklyValues: [...kpi.weeklyValues],
      })),
    },
    `${cohort.name} weekly results saved.`,
  )
  if (!saved) return
}

async function extendHypercare(cohort) {
  const added = Number(cohort.additionalWeeks)
  const saved = await saveAction(
    'extend',
    { cohortName: cohort.name, additionalWeeks: added, reason: cohort.extensionReason },
    `${cohort.name} extended by ${added} week${added === 1 ? '' : 's'}.`,
  )
  if (saved) {
    const current = record.value.cohorts.find(item => item.name === cohort.name)
    if (current) current.extensionOpen = false
  }
}

async function closeHypercare(cohort, kpi) {
  if (!window.confirm(`Confirm Hypercare is closed for "${kpi.kpi || 'this KPI'}" in ${cohort.name}? Its weekly results will be locked. When every KPI of the cohort is closed, the Gantt "Hypercare performance closed" milestone is completed.`)) return
  await saveAction('close_hypercare', { cohortName: cohort.name, kpiId: kpi.id }, `Hypercare closed for ${kpi.kpi || 'KPI'} in ${cohort.name}.`)
}

async function reopenHypercare(cohort, kpi) {
  const reason = window.prompt(`Reason to reopen Hypercare for "${kpi.kpi || 'this KPI'}":`)
  if (!reason || !reason.trim()) return
  await saveAction('reopen_hypercare', { cohortName: cohort.name, kpiId: kpi.id, reason: reason.trim() }, `Hypercare reopened for ${kpi.kpi || 'KPI'} in ${cohort.name}.`)
}

function weekRange(cohort, index) {
  if (!cohort.startDate) return ''
  const start = new Date(`${cohort.startDate}T00:00:00Z`)
  if (Number.isNaN(start.getTime())) return ''
  start.setUTCDate(start.getUTCDate() + index * 7)
  const end = new Date(start)
  end.setUTCDate(end.getUTCDate() + 6)
  const format = value => new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'short',
    timeZone: 'UTC',
  }).format(value)
  return `${format(start)} – ${format(end)}`
}

function formatDate(value) {
  if (!value) return ''
  const parsed = new Date(`${value}T00:00:00`)
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleDateString('en-GB')
}

function formatTimestamp(value) {
  if (!value) return ''
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString('en-GB')
}

function openResources() {
  router.push(`/migration-dashboard/${projectId.value}/resources`)
}

function formatRemaining(seconds) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

async function startEditing() {
  if (dirty.value && !window.confirm('Reload the latest data and discard unsaved inputs before starting a new edit session?')) return
  if (!await acquireLease()) return
  groupDialogOpen.value = false
  groupToDelete.value = null
  pendingMode.value = ''
  if (!await load() && !await releaseLease()) {
    await invalidateLease('Unable to load the latest data or release the edit session. The session will expire automatically.')
  }
}

async function finishEditing() {
  if (dirty.value && !window.confirm('Some inputs are not saved. Discard them and finish editing?')) return
  if (await releaseLease()) {
    groupDialogOpen.value = false
    await load()
  }
}

onMounted(load)
watch(projectId, () => {
  groupDialogOpen.value = false
  groupToDelete.value = null
  pendingMode.value = ''
  load()
})
</script>

<style scoped>
.bk-page { background: #fff; color: #17324d; min-height: 100%; padding: 8px 0 32px; }
.bk-panel, .bk-hero { background: #fff; border: 1px solid #dbe5ea; border-radius: 8px; box-shadow: 0 3px 12px #163c500d; margin: 0 0 16px; padding: 18px; }
.bk-heading { margin: 0 -24px 16px; padding: 8px 24px; }
.bk-title-row, .bk-cohort__head, .bk-section-head { align-items: center; display: flex; gap: 16px; justify-content: space-between; }
.bk-edit-session { align-items: center; display: flex; gap: 16px; justify-content: space-between; }
.bk-edit-session p { margin: 6px 0 0; }
.bk-refresh-toggle { align-items: center; display: inline-flex; gap: 6px; font-size: 13px; }
.bk-title-row h1 { color: #002b45; font-size: 28px; margin: 2px 0 4px; }
.bk-subtitle, .bk-cohort__meta, .bk-section-head p { color: #62798a; margin: 0; }
.bk-eyebrow { color: #0077b8; font-size: 11px; font-weight: 800; letter-spacing: .1em; margin: 0; text-transform: uppercase; }
.bk-project { align-items: flex-end; color: #62798a; display: flex; flex-direction: column; font-size: 13px; gap: 4px; }
.bk-project strong { color: #17324d; font-size: 15px; }
.bk-metrics { display: grid; gap: 10px; grid-template-columns: repeat(4, minmax(0, 1fr)); }
.bk-metrics article { background: #f4f7f9; border: 1px solid #e1e9ed; border-radius: 6px; min-height: 82px; padding: 12px; }
.bk-metrics article span { color: #657b8b; display: block; font-size: 10px; font-weight: 800; letter-spacing: .06em; }
.bk-metrics article strong { color: #002b45; display: block; font-size: 22px; margin-top: 7px; overflow-wrap: anywhere; }
.bk-metrics article:last-child strong { font-size: 15px; }
.bk-mode h2, .bk-groups h2 { color: #17324d; font-size: 17px; margin: 0 0 4px; }
.bk-mode__heading { align-items: flex-start; display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; }
.bk-mode__heading p { color: #62798a; font-size: 13px; margin: 0; }
.bk-mode__options { display: grid; gap: 10px; grid-template-columns: repeat(2, minmax(0, 1fr)); margin-top: 14px; }
.bk-mode__option { background: #f7f9fb; border: 1px solid #dbe5ea; border-radius: 6px; color: #17324d; cursor: pointer; display: grid; font: inherit; gap: 5px; padding: 14px; text-align: left; }
.bk-mode__option.is-active { background: #eef6ff; border-color: #1673df; box-shadow: inset 0 0 0 1px #1673df; }
.bk-mode__option:disabled { cursor: default; }
.bk-mode__option span { color: #62798a; font-size: 12px; }
.bk-group-heading { align-items: center; background: #f4f8fc; border: 1px solid #dbe5ea; border-radius: 8px; display: flex; flex-wrap: wrap; gap: 10px; margin-top: 18px; padding: 4px 12px; }
.bk-group-toggle { align-items: center; background: none; border: 0; color: #17324d; cursor: pointer; display: flex; flex: 1; font: inherit; gap: 10px; min-height: 42px; min-width: 180px; text-align: left; }
.bk-group-toggle:focus-visible { outline: 2px solid #1673df; outline-offset: 2px; }
.bk-group-toggle__arrow { color: #0077b8; font-size: 18px; }
.bk-group-toggle__count { color: #62798a; font-size: 12px; font-weight: 400; }
.bk-group-empty { margin-left: 24px; }
.bk-group-note { background: #eef6ff; border: 1px solid #c8dff8; border-radius: 6px; color: #17324d; font-size: 12px; margin: 12px 0 0; padding: 10px 12px; }
.bk-group-form { display: grid; gap: 14px; }
.bk-group-form > label { color: #17324d; display: grid; font-size: 13px; font-weight: 700; gap: 6px; }
.bk-group-form input[type="text"], .bk-group-form select, .bk-group-form textarea { border: 1px solid #cedce4; border-radius: 6px; color: #17324d; font: inherit; padding: 9px; width: 100%; }
.bk-group-form fieldset { border: 1px solid #dbe5ea; border-radius: 6px; display: flex; flex-wrap: wrap; gap: 12px; padding: 10px; }
.bk-group-form legend { font-size: 13px; font-weight: 700; }
.bk-group-choice { font-size: 13px; }
.bk-warning { background: #fff8ee; border: 1px solid #f5c58c; border-radius: 6px; color: #704700; font-size: 13px; line-height: 1.5; margin: 0; padding: 10px; }
.bk-hypercare-readonly > span { color: #17324d; display: block; font-size: 12px; font-weight: 700; letter-spacing: .02em; }
.bk-guide { background: #fff; border: 1px solid #dbe5ea; border-radius: 8px; box-shadow: 0 3px 12px #163c500d; margin: 0 0 16px; padding: 13px 18px; }
.bk-guide summary { color: #005b83; cursor: pointer; font-size: 14px; font-weight: 700; }
.bk-guide ol { color: #526b7c; font-size: 13px; line-height: 1.6; margin: 12px 0 0; padding-left: 22px; }
.bk-guide li + li { margin-top: 5px; }
.bk-cohort { margin-top: 18px; }
.bk-cohort--grouped { margin-left: 24px; }
.bk-cohort__head { border-bottom: 1px solid #e4ebef; padding-bottom: 12px; }
.bk-cohort__head h2 { color: #002b45; font-size: 22px; margin: 3px 0 5px; }
.bk-status { background: #fff0d9; border-radius: 20px; color: #8d5000; font-size: 12px; font-weight: 700; padding: 6px 12px; white-space: nowrap; }
.bk-status--ready { background: #e4f5ea; color: #16783a; }
.bk-owner-grid { display: grid; gap: 8px 18px; grid-template-columns: repeat(2, minmax(0, 1fr)); margin: 12px 0; }
.bk-owner-grid p { background: #eef6fa; border-left: 3px solid #0077b8; color: #526b7c; font-size: 12px; margin: 0; padding: 9px 11px; }
.bk-owner-grid strong { color: #17324d; }
.bk-section-head { align-items: flex-start; }
.bk-section-head h3 { color: #17324d; font-size: 16px; margin: 0 0 4px; }
.bk-section-head p { font-size: 12px; }
.bk-section-head .bk-lock-note { color: #526b7c; font-weight: 600; }
.bk-setup-fields { align-items: start; display: grid; gap: 14px; grid-template-columns: minmax(260px, 1.5fr) minmax(190px, 1fr) minmax(180px, 1fr); margin: 16px 0; }
.bk-country-field { min-width: 0; }
.bk-country-select { display: block; }
.bk-country-select::part(label-container) { color: #17324d; font-size: 12px; font-weight: 700; line-height: 1.3; }
.bk-country-select::part(field), .bk-field mc-input::part(input) { font-size: 16px; }
.bk-hint { color: #62798a; font-size: 12px; }
.bk-selected { color: #526b7c; font-size: 12px; margin: 10px 0 0; overflow-wrap: anywhere; }
.bk-field { color: #17324d; display: grid; font-size: 12px; font-weight: 700; gap: 6px; line-height: 1.3; }
.bk-field b { color: #c5221f; }
.bk-hypercare-readonly { background: #f4f7f9; border: 1px solid #e1e9ed; border-radius: 5px; padding: 11px; }
.bk-hypercare-readonly strong, .bk-hypercare-readonly small { display: block; margin-top: 7px; }
.bk-hypercare-readonly strong { color: #17324d; font-size: 16px; font-weight: 700; }
.bk-hypercare-readonly small { color: #62798a; font-size: 12px; line-height: 1.4; }
.bk-table-scroll { border: 1px solid #dbe5ea; margin-top: 14px; overflow: auto; }
.bk-table { border-collapse: collapse; min-width: 2200px; width: 100%; }
.bk-table th { background: #002b45; color: #fff; font-size: 11px; min-width: 120px; padding: 9px; text-align: left; vertical-align: top; }
.bk-table th small { color: #c7d8e2; display: block; font-size: 10px; font-weight: 400; margin-top: 4px; }
.bk-table td { border-bottom: 1px solid #e5ecef; min-width: 120px; padding: 7px; vertical-align: top; }
.bk-table td:first-child { color: #17324d; min-width: 100px; }
.bk-table td:nth-child(2) { min-width: 220px; }
.bk-table td:nth-child(4), .bk-table td:nth-child(5) { min-width: 190px; }
.bk-table td.bk-comments-cell { min-width: 220px; }
.bk-count { color: #657b8b; display: block; font-size: 10px; margin-top: 3px; text-align: right; }
.bk-hypercare-cell { min-width: 150px; }
.bk-hypercare-cell > * + * { margin-top: 6px; }
.bk-hypercare-closed { background: #e6f4ea; border-radius: 4px; color: #1e6b35; display: block; font-size: 11px; font-weight: 600; padding: 3px 6px; }
.bk-percent { align-items: center; display: flex; gap: 5px; }
.bk-percent span { color: #526b7c; font-size: 12px; }
.bk-week-field { display: grid; gap: 5px; min-width: 130px; }
.bk-week-cell--locked { background: #f7f9fa; }
.bk-met { color: #16833c; font-size: 11px; font-weight: 800; }
.bk-below { color: #c5221f; font-size: 11px; font-weight: 800; }
.bk-actions { align-items: center; display: flex; flex-wrap: wrap; gap: 10px; justify-content: space-between; margin-top: 12px; }
.bk-actions__left, .bk-actions__right { align-items: center; display: flex; flex-wrap: wrap; gap: 10px; }
.bk-actions__right { margin-left: auto; }
.bk-unlock-form { background: #f7f9fa; border: 1px solid #dbe5ea; border-radius: 8px; margin-top: 12px; padding: 14px; }
.bk-unlock-reason { max-width: 760px; }
.bk-unlock-actions { align-items: center; border-top: 1px solid #e1e9ed; display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; margin-top: 12px; padding-top: 12px; }
.bk-unlock-actions small { color: #62798a; font-size: 12px; }
.bk-unlock-actions > div { display: flex; flex-wrap: wrap; gap: 10px; }
.bk-extension { border-top: 1px solid #e4ebef; margin-top: 18px; padding-top: 15px; }
.bk-extension-form { align-items: start; background: #f7f9fa; border: 1px solid #e1e9ed; border-radius: 8px; display: grid; gap: 16px; grid-template-columns: minmax(180px, .7fr) minmax(300px, 2fr); margin: 14px 0 0; padding: 16px; }
.bk-extension-actions { align-items: center; border-top: 1px solid #e1e9ed; display: flex; flex-wrap: wrap; gap: 14px; grid-column: 1 / -1; justify-content: space-between; padding-top: 12px; }
.bk-extension-actions p { color: #62798a; font-size: 12px; margin: 0; }
.bk-extension-actions > div { display: flex; flex-wrap: wrap; gap: 10px; }
.bk-extension-history { color: #526b7c; font-size: 12px; margin: 12px 0 0; padding-left: 20px; }
.bk-alert { border-radius: 5px; margin: 0 0 12px; padding: 10px 14px; }
.bk-alert--error { background: #fff0ef; border: 1px solid #f1c7c3; color: #9c201b; }
.bk-alert--success { background: #e8f6ec; border: 1px solid #c3e3cb; color: #176f35; }
.bk-empty { text-align: center; }
.bk-empty h2 { color: #17324d; }
.bk-empty p { color: #62798a; }
@media (max-width: 900px) {
  .bk-page { padding: 8px 0 24px; }
  .bk-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .bk-setup-fields, .bk-owner-grid { grid-template-columns: 1fr; }
  .bk-extension-form { grid-template-columns: minmax(150px, .7fr) minmax(0, 2fr); }
}
@media (max-width: 560px) {
  .bk-title-row, .bk-cohort__head, .bk-section-head { align-items: flex-start; flex-direction: column; }
  .bk-project { align-items: flex-start; }
  .bk-metrics { grid-template-columns: 1fr 1fr; }
  .bk-mode__options { grid-template-columns: 1fr; }
  .bk-cohort--grouped { margin-left: 12px; }
  .bk-extension-form { grid-template-columns: 1fr; }
  .bk-extension-actions { align-items: flex-start; flex-direction: column; grid-column: auto; }
  .bk-extension-actions > div { justify-content: flex-end; width: 100%; }
  .bk-unlock-actions { align-items: flex-start; flex-direction: column; }
  .bk-unlock-actions > div { justify-content: flex-end; width: 100%; }
}
</style>
