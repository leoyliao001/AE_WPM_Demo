<template>
  <PageShell title="Scope Statement" :show-heading="false" :back-to="backTo" back-label="Back to Toll Gates" back-link-to-topbar full-width class="scope-page">
    <div class="scope-workspace">
      <div v-if="loading" class="state-panel" role="status">
        <span class="loading-indicator" />
        <h1>Preparing your scope workspace</h1>
        <p>Loading project details, headcount agreements and evidence.</p>
      </div>
      <div v-else-if="!statement" class="state-panel" role="alert">
        <mc-icon icon="mi-file" size="32" />
        <h1>Unable to load Scope Statement</h1>
        <p>{{ error }}</p>
        <mc-button appearance="neutral" variant="outlined" label="Try again" @click="loadData" />
      </div>

      <template v-else>
        <header class="scope-hero">
          <div class="scope-hero__top">
            <div class="scope-heading">
              <p class="eyebrow">Project lifecycle <span /> Initiate</p>
              <div class="scope-heading__title">
                <h1>Scope Statement</h1>
                <span class="status-badge" :class="`status-badge--${statusKey}`">
                  <span class="status-dot" />{{ statusLabel }}
                </span>
              </div>
              <p class="scope-description">A clear agreement on what moves, what stays, and the capacity behind it.</p>
            </div>
            <div class="hero-actions">
              <span class="save-indicator" aria-live="polite">
                <span v-if="dirty" class="unsaved-dot" />
                {{ busy ? 'Saving changes...' : dirty ? 'Unsaved changes' : statement.saved ? 'All changes saved' : 'Not yet saved' }}
              </span>
              <div class="hero-actions__buttons compact-actions">
                <PermissionsRulesHelp title="Scope Statement">
                  <section>
                    <h3>Who can view, edit or complete Scope?</h3>
                    <ul>
                      <li>The project Requestor (<strong>{{ statement.requestor }}</strong>), users with <strong>Scope Statement</strong> table access, GSC Leaders, Area POC or Migration Manager with locked assignments, and <strong>Super Admins</strong> can view this page.</li>
                      <li>People assigned as <strong>GSC Leaders</strong> or <strong>Area POC (Migration Owner)</strong> in a completed (locked) Stakeholder Registration, and <strong>Super Admins</strong>, can edit Assumptions and job-level FTE, upload attachments, and use <strong>Complete Artefact</strong> or <strong>Unlock</strong>.</li>
                      <li>People assigned as <strong>Migration Manager</strong> or <strong>Area POC (Migration Owner)</strong> in Stakeholder Registration (whether or not Stakeholder Registration is completed), or a <strong>Super Admin</strong>, can enter and confirm the top-level <strong>Migratable FTE</strong>. A Migration Manager without another qualifying role can edit only that top-level value.</li>
                      <li>Being the Requestor or being on the Project Team does not by itself grant editing or completion rights. Unlocked GSC Leader, Area POC or Migration Manager assignments do not grant those rights either.</li>
                    </ul>
                  </section>
                  <section>
                    <h3>Edit session</h3>
                    <ul>
                      <li>Select <strong>Edit</strong> to start an edit session. Only one person can edit at a time; others see who is editing.</li>
                      <li>A session lasts up to 10 minutes. Save before it ends, or select <strong>Finish editing</strong> to release it. A Super Admin can <strong>Override</strong> another user's session with a reason.</li>
                    </ul>
                  </section>
                  <section>
                    <h3>Save draft and Unlock</h3>
                    <p>Current state: <strong>{{ pageLocked ? 'Locked - read-only' : 'Open for editing' }}</strong><template v-if="statement.reviewRequired">; <strong>Scope review required</strong></template>.</p>
                    <ul>
                      <li><strong>Save draft</strong> saves the fields you have permission to edit. You can leave fields incomplete and continue later without locking the page.</li>
                      <li>A locked page is read-only until an authorized GSC Leader, Area POC or Super Admin selects <strong>Unlock</strong> and enters a reason (up to 2,000 characters). Unlocking preserves all values and attachments.</li>
                    </ul>
                  </section>
                  <section>
                    <h3>Complete Artefact requirements</h3>
                    <ol>
                      <li>The Migration Manager, Area POC or a Super Admin must enter a non-negative whole number for the top-level <strong>Migratable FTE</strong> and tick <strong>I confirm this Migratable FTE</strong>. The suggested value comes from the Final agreement total, but the confirmed value is independent. Changing it clears the confirmation.</li>
                      <li>Enter <strong>Migratable FTE</strong> and <strong>Final agreement</strong> as non-negative whole numbers in the GSC/Country detail rows. JL and project totals are calculated automatically; a JL with no detail rows totals zero. The Migratable FTE total cannot exceed the Intake ambition.</li>
                      <li>Assumptions and attachments are optional. Exception FTE and reasons come from Opportunity Assessment tasks marked <strong>No</strong>; an unlocked Opportunity Assessment shows a warning but does not block completion.</li>
                      <li><strong>Complete Artefact</strong> checks the required values, saves the current changes and locks the whole page. You do not need to select <strong>Save draft</strong> first.</li>
                    </ol>
                  </section>
                  <section>
                    <h3>Attachments and downstream effects</h3>
                    <ul>
                      <li>While the page is unlocked, selecting an attachment saves your current draft before uploading the file. Accepted files are non-empty <strong>PDF, DOCX, MSG or XLSX</strong> up to <strong>20 MB</strong> each. Locked pages still allow downloads, but not uploads.</li>
                      <li>A locked page shows <strong>Secured</strong> on Project Phases, and the Gantt milestone <strong>Scope finalized</strong> takes its Actual date from the lock time. Unlocking returns it to In Progress.</li>
                      <li>Business Case and Charter read the confirmed Migratable FTE. Financial calculations and delivery commitments use Final agreement by job level; Final project FTE is their sum. Intake ambition is kept as the baseline.</li>
                      <li>Changes to relevant Intake data can mark Scope as review required: unlock it, review the changes, then select <strong>Complete Artefact</strong> again. Unlocking or changing Scope can mark a submitted Business Case for review.</li>
                      <li>Save, lock, unlock and uploads are recorded in the audit history; unlocking also records the reason.</li>
                    </ul>
                  </section>
                </PermissionsRulesHelp>
                <ProjectEditSessionBar :session="session" inline />
                <mc-button appearance="neutral" variant="outlined" fit="small" label="Save draft" :disabled="!canSave || isBusy" :loading="busy === 'save'" @click="saveData('save')" />
                <mc-button v-if="canManage" appearance="neutral" variant="outlined" fit="small" :label="pageLocked ? 'Unlock' : 'Complete Artefact'" :disabled="isBusy || !leaseCanEdit" @click="pageLocked ? openUnlockDialog() : saveData('lock')" />
              </div>
            </div>
          </div>

          <div class="project-strip">
            <div class="project-identity">
              <span class="project-icon"><mc-icon icon="mi-file" size="20" /></span>
              <div>
                <span class="project-strip__label">Migration project</span>
                <strong>{{ statement.projectName }}</strong>
              </div>
              <span class="project-id">{{ statement.migrationRequestId }}</span>
            </div>
            <div class="project-owner">
              <span class="project-strip__label">Requestor</span>
              <span>{{ statement.requestor }}</span>
            </div>
          </div>

          <div class="metrics-grid" aria-label="Scope summary">
            <article class="metric-card">
              <div class="metric-card__top"><span>Intake ambition</span><mc-icon icon="mi-flag" size="18" /></div>
              <div class="metric-card__value">{{ formatNumber(ambition) }}<span>FTE</span></div>
              <p>Original migration baseline</p>
            </article>
            <article class="metric-card">
              <div class="metric-card__top"><span>Opportunity Assessment FTE</span><mc-icon icon="mi-chart-pie" size="18" /></div>
              <div class="metric-card__value">{{ opportunityAssessmentFte === null ? '—' : opportunityAssessmentFte.toFixed(2) }}<span>FTE</span></div>
              <p>{{ opportunityAssessmentFte === null ? 'Opportunity Assessment total unavailable' : 'Calculated total from Opportunity Assessment' }}</p>
            </article>
            <article class="metric-card">
              <div class="metric-card__top"><span>Migratable FTE</span><mc-icon icon="mi-check" size="18" /></div>
              <div class="metric-card__value metric-card__manual">
                <input v-model="migratableFte" aria-label="Migratable FTE" aria-describedby="migratable-fte-hint" :aria-invalid="migratableFte !== '' && !validNumber(migratableFte, true)" type="number" min="0" max="99999999.9999" step="1" :disabled="!canEditMigratableFte || isBusy" @input="migratableFteConfirmed = false; migratableFteTouched = true" /><span>FTE</span>
              </div>
              <p id="migratable-fte-hint" :class="{ 'migratable-fte-error': migratableFte !== '' && !validNumber(migratableFte, true) }">
                {{ migratableFte !== '' && !validNumber(migratableFte, true) ? 'Enter a whole number; decimals are not allowed.' : 'Enter a whole number.' }}
              </p>
              <label class="migratable-confirm"><input v-model="migratableFteConfirmed" type="checkbox" :disabled="!canEditMigratableFte || isBusy || !validNumber(migratableFte, true)" />I confirm this Migratable FTE</label>
              <p>{{ migratableFteConfirmed ? 'Manually confirmed · independent of JL totals' : 'Manual confirmation required' }} · Migration Manager, Area POC or Super Admin · Suggested from Final agreement total: {{ formatNumber(finalTotal) }}</p>
            </article>
            <article class="metric-card metric-card--teal">
              <div class="metric-card__top"><span>Locked final FTE</span><mc-icon icon="mi-shield" size="18" /></div>
              <div class="metric-card__value">{{ formatNumber(lockedTotal) }}<span>FTE</span></div>
              <p>{{ pageLocked ? 'Page locked for editing' : 'Page open for editing' }}</p>
            </article>
            <article class="metric-card">
              <div class="metric-card__top"><span>Exception FTE</span><mc-icon icon="mi-file" size="18" /></div>
              <div class="metric-card__value">{{ formatNumber(exceptionTotal) }}<span>FTE</span></div>
              <p>Calculated from Opportunity Assessment tasks marked No</p>
            </article>
            <article class="metric-card">
              <div class="metric-card__top"><span>Final vs. ambition</span><mc-icon icon="mi-chart-pie" size="18" /></div>
              <div class="metric-card__value">{{ coverage === null ? '—' : `${formatNumber(coverage)}%` }}</div>
              <p>{{ allFinalEntered ? `${formatNumber(finalTotal)} of ${formatNumber(ambition)} FTE` : 'Complete final FTE to calculate' }}</p>
            </article>
          </div>
        </header>

        <div v-if="error" class="notice notice--error" role="alert">
          <mc-icon icon="mi-flag" size="18" /><span>{{ error }}</span>
          <button type="button" class="notice-dismiss" aria-label="Dismiss error" @click="error = ''">×</button>
        </div>
        <div v-if="success" class="notice notice--success" role="status">
          <mc-icon icon="mi-check" size="18" /><span>{{ success }}</span>
        </div>
        <div v-if="pageLocked" class="notice notice--info">
          <mc-icon icon="mi-shield" size="18" /><span>The whole page is locked. Use Unlock at the top to edit project boundaries, FTE or attachments.</span>
        </div>
        <div v-else-if="canEditMigratableFte && !canEdit" class="notice notice--info">
          <mc-icon icon="mi-shield" size="18" /><span>You can enter and confirm Migratable FTE. Other Scope details are editable only by the locked GSC Leaders and Area POC assignments.</span>
        </div>
        <section v-if="submissionReminder?.complete" class="notice notice--info scope-submission-reminder scope-submission-reminder--complete" aria-live="polite">
          <mc-icon icon="mi-check" size="18" />
          <div><strong>{{ submissionReminder.title }}</strong><ul><li v-for="message in submissionReminder.messages" :key="message">{{ message }}</li></ul></div>
        </section>
        <div v-if="!pageLocked && !(canEditMigratableFte && !canEdit) && !canManage" class="notice notice--info">
          <mc-icon icon="mi-shield" size="18" /><span>Read-only view. Scope details are editable only by locked GSC Leader or Area POC assignments and Super Admins; the top-level Migratable FTE is editable only by the assigned Migration Manager, Area POC or a Super Admin.</span>
        </div>
        <div class="agreement-exceptions-row">
          <section class="agreement-card" aria-labelledby="agreement-title">
          <header class="section-heading">
            <div class="section-heading__main">
              <span class="section-icon"><mc-icon icon="mi-shield" size="22" /></span>
              <div><p class="eyebrow">Headcount agreement</p><h2 id="agreement-title">Define the final commitment</h2></div>
            </div>
            <span class="source-badge"><span /> Migratable and final FTE manually maintained</span>
          </header>
          <div class="agreement-intro">
            <p>Enter FTE in the GSC/Country detail rows and confirm the top-level Migratable FTE, then select Complete Artefact to secure the page. JL totals are calculated automatically; empty details total zero.</p>
            <span>{{ evidenceCount }} file{{ evidenceCount === 1 ? '' : 's' }} attached</span>
          </div>
          <div class="table-scroll" tabindex="0" role="region" aria-label="Headcount agreement by job level">
            <table class="agreement-table">
              <thead>
                <tr>
                  <th scope="col">Job level</th>
                  <th scope="col">Migratable FTE <span class="column-hint" :class="{ 'column-hint--error': migratableHeaderError }" :title="migratableHeaderHint">{{ migratableHeaderHint }}</span></th>
                  <th scope="col">GSC</th>
                  <th scope="col">Country</th>
                  <th scope="col">Final agreement <span class="column-hint" :class="{ 'column-hint--error': finalHeaderError }" :title="finalHeaderHint">{{ finalHeaderHint }}</span></th>
                  <th scope="col">Variance <span>Final − agreed</span></th>
                </tr>
              </thead>
              <tbody>
                <template v-for="line in lines" :key="line.jobLevel">
                  <tr :class="{ 'agreement-row--locked': line.lockedAt }">
                    <th scope="row">
                      <button type="button" class="job-level-toggle" :aria-expanded="isAllocationExpanded(line.jobLevel)" :aria-label="`${isAllocationExpanded(line.jobLevel) ? 'Collapse' : 'Expand'} ${line.jobLevel} GSC/Country allocations`" @click="toggleAllocationDetails(line.jobLevel)">
                        <span aria-hidden="true">{{ isAllocationExpanded(line.jobLevel) ? '−' : '+' }}</span>{{ line.jobLevel }}
                      </button>
                    </th>
                    <td><output class="derived-number" :aria-label="`${line.jobLevel} Migratable FTE total`">{{ formatNumber(line.agreedFte) }}</output></td>
                    <td class="allocation-summary">{{ allocationSummary(line, 'gsc') }}</td>
                    <td class="allocation-summary">{{ allocationSummary(line, 'country') }}</td>
                    <td><output class="derived-number derived-number--final" :aria-label="`${line.jobLevel} Final agreement total`">{{ formatNumber(line.finalFte) }}</output></td>
                    <td><span class="variance" :class="{ 'variance--negative': variance(line) < 0, 'variance--positive': variance(line) > 0 }">{{ varianceText(line) }}</span></td>
                  </tr>
                  <template v-if="isAllocationExpanded(line.jobLevel)">
                    <tr class="allocation-toolbar-row">
                      <td colspan="6">
                        <div class="allocation-toolbar">
                          <span>Enter both FTE values by GSC and Country. Values are whole numbers; each added pair must allocate at least 1 FTE. JL totals update automatically.</span>
                          <button v-if="canEdit && !line.lockedAt" type="button" class="allocation-add-button" :disabled="isBusy || !gscOptions.length || !countryOptions.length" @click="addAllocation(line)">Add GSC/Country</button>
                        </div>
                      </td>
                    </tr>
                    <tr v-if="!line.allocations.length" class="allocation-empty-row">
                      <td colspan="6">No GSC/Country allocations added for {{ line.jobLevel }}.</td>
                    </tr>
                    <tr v-for="(allocation, index) in line.allocations" :key="`${line.jobLevel}-${allocation.gsc}-${allocation.country}-${index}`" class="allocation-detail-row">
                      <th scope="row"><span class="allocation-row-label">{{ line.jobLevel }} · Split {{ index + 1 }}</span></th>
                      <td><input v-model="allocation.migratableFte" :aria-label="`${line.jobLevel} split ${index + 1} Migratable FTE`" :disabled="!canEdit || isBusy || !!line.lockedAt" type="number" min="0" step="1" placeholder="0" class="number-input allocation-number-input" @input="refreshLineTotals(line)" /></td>
                      <td>
                        <select v-model="allocation.gsc" :aria-label="`${line.jobLevel} split ${index + 1} GSC`" :disabled="!canEdit || isBusy || !!line.lockedAt" class="allocation-select">
                          <option value="">Select GSC</option>
                          <option v-for="gsc in gscOptions" :key="gsc" :value="gsc">{{ gsc }}</option>
                        </select>
                      </td>
                      <td>
                        <select v-model="allocation.country" :aria-label="`${line.jobLevel} split ${index + 1} Country`" :disabled="!canEdit || isBusy || !!line.lockedAt" class="allocation-select">
                          <option value="">Select Country</option>
                          <option v-for="country in countryOptions" :key="country" :value="country">{{ country }}</option>
                        </select>
                      </td>
                      <td><input v-model="allocation.finalFte" :aria-label="`${line.jobLevel} split ${index + 1} Final agreement`" :disabled="!canEdit || isBusy || !!line.lockedAt" type="number" min="0" step="1" placeholder="0" class="number-input allocation-number-input" @input="refreshLineTotals(line)" /></td>
                      <td>
                        <span class="variance" :class="{ 'variance--negative': allocationVariance(allocation) < 0, 'variance--positive': allocationVariance(allocation) > 0 }">{{ allocationVarianceText(allocation) }}</span>
                        <button v-if="canEdit && !line.lockedAt" type="button" class="allocation-remove-button" :disabled="isBusy" :aria-label="`Remove ${line.jobLevel} GSC/Country allocation ${index + 1}`" @click="removeAllocation(line, index)">Remove</button>
                      </td>
                    </tr>
                    <tr v-if="allocationProblem(line)" class="allocation-validation-row">
                      <td colspan="6">{{ allocationProblem(line) }}</td>
                    </tr>
                  </template>
                </template>
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row">Total FTE</th>
                  <td>{{ totalDisplay('agreedFte') }}</td>
                  <td>—</td>
                  <td>—</td>
                  <td>{{ totalDisplay('finalFte') }}</td>
                  <td><span class="variance" :class="{ 'variance--negative': totalVariance < 0 }">{{ totalVariance === null ? '—' : signedNumber(totalVariance) }}</span></td>
                </tr>
              </tfoot>
            </table>
          </div>
          <p v-if="agreedFteExceedsAmbition" class="agreement-validation" role="alert">The Migratable FTE total cannot exceed the Intake ambition of {{ formatNumber(ambition) }} FTE.</p>
          <p v-if="finalTotalExceedsMigratableFte" class="agreement-validation" role="alert">Final agreement total exceeds confirmed Migratable FTE of {{ formatNumber(migratableFte) }} FTE. Review the confirmed top-level Migratable FTE.</p>
          <div class="scope-attachments">
            <div class="scope-attachments__heading">
              <div><h3>Attachement</h3><p class="section-description">Shared files for the entire headcount agreement. Existing attachment records are retained in this list.</p></div>
              <label v-if="canEdit" class="attach-button" :class="{ 'attach-button--busy': isBusy }">
                <input type="file" aria-label="Attachement" accept=".pdf,.docx,.msg,.xlsx" :disabled="isBusy" @change="uploadEvidence($event)" />
                <mc-icon icon="mi-arrow-to-top" size="14" />{{ busy === 'upload' ? 'Uploading...' : 'Attachement' }}
              </label>
            </div>
            <ul v-if="attachments.length" class="evidence-list">
              <li v-for="item in attachments" :key="item.id"><button type="button" class="file-link" :disabled="isBusy" @click="downloadEvidence(item)">
                <mc-icon icon="mi-file" size="15" /><span :title="item.name">{{ item.name }}</span><mc-icon icon="mi-arrow-to-bottom" size="14" />
              </button></li>
            </ul>
            <p v-else class="section-description">No attachments uploaded.</p>
          </div>
            <footer class="agreement-note">
              <mc-icon icon="mi-file" size="16" />
              <span>Migratable FTE and Final agreement are entered manually. Exception FTE is calculated from Opportunity Assessment tasks marked No. The Migratable FTE total cannot exceed Intake ambition. Attachement: PDF, DOCX, MSG or XLSX · up to 20 MB per file.</span>
            </footer>
            <p v-if="aboveAgreed" class="agreement-warning">Final FTE exceeds the agreed figure for {{ aboveAgreed }}. Review the variance before locking.</p>
          </section>

          <section class="detail-card exception-card" aria-labelledby="exceptions-title">
            <header class="detail-heading">
              <div><p class="eyebrow">Scope reconciliation</p><h2 id="exceptions-title">Exceptions to migration</h2></div>
            </header>
            <div class="scope-exception-breakdown">
              <div class="scope-exception-breakdown__heading">
                <div><h3>Exception breakdown by L2 / L3</h3><p>Opportunity Assessment rows marked Migratable to GSC = No.</p></div>
              </div>
              <div class="table-scroll" tabindex="0" role="region" aria-label="Opportunity Assessment exceptions by L2 and L3">
                <table class="exception-table exception-table--l2l3">
                  <thead>
                    <tr><th scope="col">L2</th><th scope="col">L3</th><th scope="col">Tasks</th><th scope="col">Exception FTE</th></tr>
                  </thead>
                  <tbody>
                    <tr v-for="group in exceptionL2L3Groups" :key="`${group.l2}::${group.l3}`">
                      <td>{{ group.l2 || '—' }}</td>
                      <td class="exception-name">{{ group.l3 || '—' }}</td>
                      <td>{{ group.tasks }}</td>
                      <td><span :class="{ 'exception-fte': Number(group.exceptionFte) > 0 }">{{ formatNumber(Number(group.exceptionFte)) }}</span></td>
                    </tr>
                    <tr v-if="!exceptionL2L3Groups.length"><td colspan="4" class="exception-empty">No Opportunity Assessment tasks are marked No.</td></tr>
                  </tbody>
                  <tfoot v-if="exceptionL2L3Groups.length">
                    <tr>
                      <th scope="row" colspan="2">Total</th>
                      <td>{{ exceptionTaskCount }}</td>
                      <td><span :class="{ 'exception-fte': exceptionTotal > 0 }">{{ formatNumber(exceptionTotal) }}</span></td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            </div>
            <p class="exception-description">Opportunity Assessment rows marked Migratable to GSC = No, grouped by Exception.</p>
            <div class="table-scroll" tabindex="0" role="region" aria-label="Exceptions to migration grouped by reason">
              <table class="exception-table">
                <thead>
                  <tr><th scope="col">Exception</th><th scope="col">FTE Calculation (Sum)</th></tr>
                </thead>
                <tbody>
                  <tr v-for="group in exceptionGroups" :key="group.exception">
                    <td class="exception-name">{{ group.exception }}</td>
                    <td><span :class="{ 'exception-fte': Number(group.fteCalculation) > 0 }">{{ formatNumber(Number(group.fteCalculation)) }}</span></td>
                  </tr>
                  <tr v-if="!exceptionGroups.length"><td colspan="2" class="exception-empty">No Opportunity Assessment tasks are marked No.</td></tr>
                </tbody>
                <tfoot v-if="exceptionGroups.length">
                  <tr>
                    <th scope="row">Total</th>
                    <td><span :class="{ 'exception-fte': exceptionTotal > 0 }">{{ formatNumber(exceptionTotal) }}</span></td>
                  </tr>
                </tfoot>
              </table>
            </div>
            <div class="reconciliation" :class="{ 'reconciliation--balanced': reconciled, 'reconciliation--gap': reconciliationGap !== null && !reconciled }">
              <mc-icon :icon="reconciled ? 'mi-check' : 'mi-chart-pie'" size="18" />
              <div>
                <strong>{{ reconciled ? 'Ambition fully reconciled' : reconciliationGap === null ? 'Complete the headcount picture' : `${formatNumber(Math.abs(reconciliationGap))} FTE ${reconciliationGap > 0 ? 'above' : 'below'} ambition` }}</strong>
                <span>{{ reconciliationGap === null ? 'Enter Migratable FTE; exception FTE is calculated from Opportunity Assessment.' : `${formatNumber(migratableFte)} migratable + ${formatNumber(exceptionTotal)} exceptions / ${formatNumber(ambition)} ambition` }}</span>
              </div>
            </div>
            <router-link class="text-action oa-link" :to="{ path: `/migration-dashboard/${projectId}/opportunity-assessment`, query: { from: 'toll-gates', project: projectId } }">View Opportunity Assessment <span aria-hidden="true">↗</span></router-link>
          </section>
        </div>

        <section class="detail-card scope-boundaries" aria-labelledby="scope-plan-title">
          <header class="detail-heading"><div><p class="eyebrow">Project boundaries</p><h2 id="scope-plan-title">Assumptions</h2></div></header>
          <div class="scope-boundary-fields scope-boundary-fields--single">
            <label>Assumptions<textarea v-model="assumptions" :disabled="!canEdit || isBusy" rows="3" /></label>
          </div>
        </section>

        <footer class="readiness-bar">
          <div class="readiness-copy">
            <span class="readiness-icon" :class="{ 'readiness-icon--complete': !statement.reviewRequired && pageLocked }"><mc-icon :icon="!statement.reviewRequired && pageLocked ? 'mi-check' : 'mi-shield'" size="22" /></span>
            <div>
              <strong>{{ statement.reviewRequired ? 'Scope review required' : pageLocked ? 'Scope commitment secured' : canLockPage ? 'Ready to complete' : 'Build your scope commitment' }}</strong>
              <p>{{ statement.reviewRequired ? `${pageLocked ? 'Unlock and review' : 'Review'} changed Intake sources, then select Complete Artefact to restore Business Case readiness.` : pageLocked ? 'Final project FTE is recorded. This statement is locked.' : 'Confirm Migratable FTE and complete all FTE values, then select Complete Artefact.' }}</p>
            </div>
          </div>
          <div class="readiness-steps" aria-label="Completion requirements">
            <span :class="{ 'readiness-step--done': migratableFteConfirmed }"><span>{{ migratableFteConfirmed ? '✓' : '○' }}</span>Migratable FTE</span>
            <span v-for="line in lines" :key="line.jobLevel" :class="{ 'readiness-step--done': line.lockedAt }"><span>{{ line.lockedAt ? '✓' : '○' }}</span>{{ line.jobLevel }}</span>
          </div>
        </footer>
        <mc-dialog :open="reopenDialogOpen" heading="Unlock Scope Statement" dimension="small" showclosebutton @closing="closeReopenDialog">
          <p>Enter a reason to unlock this Scope Statement. Existing values and attachments are preserved.</p>
          <label class="scope-reopen-dialog__field">
            <span>Unlock reason <span aria-hidden="true">*</span></span>
            <textarea v-model="revisionReason" :disabled="isBusy || !leaseCanEdit" maxlength="2000" rows="4" required />
          </label>
          <p v-if="reopenError" class="scope-reopen-dialog__error" role="alert">{{ reopenError }}</p>
          <div class="scope-reopen-dialog__actions">
            <mc-button type="button" appearance="neutral" variant="outlined" label="Cancel" :disabled="isBusy" @click="closeReopenDialog" />
            <mc-button type="button" appearance="primary" label="Unlock" :disabled="!leaseCanEdit || !canManage || isBusy || !revisionReason.trim()" :loading="busy === 'unlock'" @click="unlockScope" />
          </div>
        </mc-dialog>
      </template>
    </div>
  </PageShell>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'
import PageShell from '../components/PageShell.vue'
import ProjectEditSessionBar from '../components/ProjectEditSessionBar.vue'
import { useArtefactEditSession } from '../composables/useArtefactEditSession.js'
import PermissionsRulesHelp from '../components/PermissionsRulesHelp.vue'
import { useUnsavedChanges } from '../composables/useUnsavedChanges.js'
import { useTopbarNotice } from '../composables/useTopbarNotice.js'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-icon'
import '@maersk-global/mds-components-core/mc-dialog'

const route = useRoute()
const projectId = computed(() => String(route.params.id))
const backTo = computed(() => `/toll-gates?project=${projectId.value}`)
const statement = ref(null)
const lines = ref([])
const expandedLevels = ref({})
const migratableFte = ref('')
const migratableFteConfirmed = ref(false)
const migratableFteTouched = ref(false)
const assumptions = ref('')
const revisionReason = ref('')
const reopenDialogOpen = ref(false)
const reopenError = ref('')
const loading = ref(true)
const busy = ref('')
const error = ref('')
const success = ref('')
const savedSnapshot = ref('')
const isBusy = computed(() => Boolean(busy.value))
const canManage = computed(() => Boolean(statement.value?.canEdit))
const pageLocked = computed(() => Boolean(statement.value?.pageLocked))
const canEdit = computed(() => leaseCanEdit.value && canManage.value && !pageLocked.value)
const canEditMigratableFte = computed(() => leaseCanEdit.value && Boolean(statement.value?.canEditMigratableFte) && !pageLocked.value)
const canSave = computed(() => canEdit.value || canEditMigratableFte.value)
const ambition = computed(() => Number(statement.value?.ambitionFte || 0))
const gscOptions = computed(() => statement.value?.gscOptions || [])
const countryOptions = computed(() => statement.value?.countryOptions || [])
const opportunityAssessmentFte = computed(() => {
  const value = statement.value?.opportunityAssessmentFte
  if (value === null || value === undefined || value === '') return null
  const number = Number(value)
  return Number.isFinite(number) ? number : null
})
const exceptionGroups = computed(() => statement.value?.exceptionGroups || [])
const exceptionL2L3Groups = computed(() => statement.value?.exceptionL2L3Groups || [])
const exceptionTaskCount = computed(() => exceptionL2L3Groups.value.reduce((sum, group) => sum + Number(group.tasks || 0), 0))
const lockedCount = computed(() => lines.value.filter((line) => line.lockedAt).length)
const lockedTotal = computed(() => lines.value.filter((line) => line.lockedAt).reduce((sum, line) => sum + Number(line.finalFte), 0))
const attachments = computed(() => statement.value?.attachments || [])
const evidenceCount = computed(() => attachments.value.length)
const agreedTotal = computed(() => sumField('agreedFte'))
const agreedFteExceedsAmbition = computed(() => agreedTotal.value > ambition.value)
const hasInvalidMigratableAllocation = computed(() => lines.value.some((line) =>
  (line.allocations || []).some((allocation) => allocationNumber(allocation.migratableFte) === null)))
const hasInvalidFinalAllocation = computed(() => lines.value.some((line) =>
  (line.allocations || []).some((allocation) => allocationNumber(allocation.finalFte) === null)))
const hasEmptyAllocationPair = computed(() => lines.value.some((line) =>
  (line.allocations || []).some((allocation) =>
    allocationNumber(allocation.migratableFte) === 0 && allocationNumber(allocation.finalFte) === 0)))
const migratableHeaderError = computed(() => hasInvalidMigratableAllocation.value ||
  agreedFteExceedsAmbition.value || hasEmptyAllocationPair.value)
const migratableHeaderHint = computed(() => {
  if (hasInvalidMigratableAllocation.value) return 'Use non-negative whole numbers'
  if (agreedFteExceedsAmbition.value) return `Exceeds Intake ambition by ${formatNumber(agreedTotal.value - ambition.value)} FTE`
  if (hasEmptyAllocationPair.value) return 'Each detail pair needs at least 1 FTE'
  return 'Calculated from GSC/Country rows'
})
const finalHeaderError = computed(() => hasInvalidFinalAllocation.value || hasEmptyAllocationPair.value)
const finalHeaderHint = computed(() => {
  if (hasInvalidFinalAllocation.value) return 'Use non-negative whole numbers'
  if (hasEmptyAllocationPair.value) return 'Each detail pair needs at least 1 FTE'
  return 'Calculated from GSC/Country rows'
})
const agreedFteWithinAmbition = computed(() => !agreedFteExceedsAmbition.value)
const exceptionTotal = computed(() => exceptionGroups.value.reduce((sum, group) => sum + Number(group.fteCalculation || 0), 0))
const finalTotal = computed(() => sumField('finalFte'))
const finalTotalExceedsMigratableFte = computed(() => migratableFteConfirmed.value &&
  validNumber(migratableFte.value, true) && finalTotal.value > Number(migratableFte.value))
const allFinalEntered = computed(() => completeField('finalFte'))
const coverage = computed(() => allFinalEntered.value && ambition.value > 0 ? Math.round(finalTotal.value / ambition.value * 100) : null)
const totalVariance = computed(() => completeField('agreedFte') && allFinalEntered.value ? finalTotal.value - agreedTotal.value : null)
const reconciliationGap = computed(() => validNumber(migratableFte.value, true) ? Number(migratableFte.value) + exceptionTotal.value - ambition.value : null)
const reconciled = computed(() => reconciliationGap.value !== null && Math.abs(reconciliationGap.value) < 0.00005)
const statusKey = computed(() => statement.value?.completionStatus === 'secured' ? 'submitted' : 'draft')
const statusLabel = computed(() => statement.value?.completionStatus === 'secured' ? 'Secured' :
  statement.value?.completionStatus === 'in_progress' || dirty.value ? 'In progress' : 'Not started')
const aboveAgreed = computed(() => lines.value.filter((line) => variance(line) > 0).map((line) => line.jobLevel).join(', '))
const dirty = computed(() => Boolean(statement.value) && (snapshot() !== savedSnapshot.value ||
  (migratableFteTouched.value && statement.value.migratableFte == null && migratableFte.value !== '') || !!revisionReason.value.trim()))
const submissionReminder = computed(() => {
  if (!statement.value) return null
  if (pageLocked.value) return null
  if (isBusy.value) {
    return { title: 'Update in progress', messages: ['Wait for the current save to finish before continuing.'] }
  }
  const messages = []
  if (migratableFte.value !== '' && !validNumber(migratableFte.value, true)) {
    messages.push('Migratable FTE must be a whole number; decimals are not accepted.')
  } else if (!validNumber(migratableFte.value, true)) {
    messages.push('The Migration Manager, Area POC or a Super Admin must enter a valid Migratable FTE.')
  } else if (!migratableFteConfirmed.value) {
    messages.push('The Migration Manager, Area POC or a Super Admin must confirm the Migratable FTE.')
  }

  const allocationIssues = lines.value.map((line) => allocationProblem(line)).filter(Boolean)
  messages.push(...allocationIssues)

  if (agreedFteExceedsAmbition.value) messages.push(`The JL Migratable FTE total cannot exceed Intake ambition of ${formatNumber(ambition.value)} FTE.`)
  if (!canManage.value) messages.push('Only assigned GSC Leaders, the Area POC or a Super Admin can complete this Scope Statement.')

  if (!messages.length) {
    return { title: 'Ready to complete', complete: true, messages: ['All completion requirements are met. Select Complete Artefact.'] }
  }
  return { title: 'Before completing Scope', messages }
})
const sessionPending = computed(() => isBusy.value || loading.value)
useUnsavedChanges(dirty, sessionPending)
const session = useArtefactEditSession('scope-statement', { reload: loadData, dirty, pending: sessionPending })
const leaseCanEdit = session.canEdit

function validNumber(value, whole = false) {
  return value !== '' && value !== null && value !== undefined && Number.isFinite(Number(value)) &&
    Number(value) >= 0 && Number(value) <= 99999999.9999 && (!whole || Number.isInteger(Number(value)))
}

function completeField(key) {
  return lines.value.length === 4 && lines.value.every((line) => validNumber(line[key], key === 'finalFte' || key === 'agreedFte'))
}

function sumField(key) {
  return lines.value.reduce((sum, line) => sum + (validNumber(line[key]) ? Number(line[key]) : 0), 0)
}

function formatNumber(value) {
  return Number(value).toLocaleString('en-GB', { maximumFractionDigits: 4 })
}

function totalDisplay(key) {
  return completeField(key) ? formatNumber(sumField(key)) : '—'
}

function signedNumber(value) {
  return `${value > 0 ? '+' : ''}${formatNumber(value)}`
}

function variance(line) {
  return validNumber(line.finalFte, true) && validNumber(line.agreedFte) ? Number(line.finalFte) - Number(line.agreedFte) : null
}

function varianceText(line) {
  const value = variance(line)
  return value === null ? '—' : signedNumber(value)
}

function allocationNumber(value) {
  if (value === '' || value === null || value === undefined) return 0
  return validNumber(value, true) ? Number(value) : null
}

function allocationProblem(line) {
  const seen = new Set()
  for (const [index, allocation] of (line.allocations || []).entries()) {
    if (!gscOptions.value.includes(allocation.gsc)) return `${line.jobLevel}: select a valid GSC for split ${index + 1}.`
    if (!countryOptions.value.includes(allocation.country)) return `${line.jobLevel}: select a valid Country for split ${index + 1}.`
    const pair = `${allocation.gsc.toLowerCase()}\u0000${allocation.country.toLowerCase()}`
    if (seen.has(pair)) return `${line.jobLevel}: each GSC/Country combination can only be used once.`
    seen.add(pair)
    const migratable = allocationNumber(allocation.migratableFte)
    const final = allocationNumber(allocation.finalFte)
    if (migratable === null || final === null) return `${line.jobLevel}: allocation values must be non-negative whole numbers.`
    if (migratable === 0 && final === 0) return `${line.jobLevel}: each GSC/Country split must allocate at least 1 FTE.`
  }
  return ''
}

function refreshLineTotals(line) {
  const total = (key) => (line.allocations || []).reduce((sum, allocation) => {
    const value = allocationNumber(allocation[key])
    return sum + (value === null ? 0 : value)
  }, 0)
  line.agreedFte = total('migratableFte')
  line.finalFte = total('finalFte')
}

function allocationSummary(line, key) {
  const values = [...new Set((line.allocations || []).map((allocation) => allocation[key]).filter(Boolean))]
  return values.length ? values.join(', ') : '—'
}

function isAllocationExpanded(jobLevel) {
  return Boolean(expandedLevels.value[jobLevel])
}

function toggleAllocationDetails(jobLevel) {
  expandedLevels.value = { ...expandedLevels.value, [jobLevel]: !expandedLevels.value[jobLevel] }
}

function addAllocation(line) {
  const used = new Set((line.allocations || []).map((allocation) =>
    `${allocation.gsc.toLowerCase()}\u0000${allocation.country.toLowerCase()}`))
  let pair
  for (const gsc of gscOptions.value) {
    pair = countryOptions.value
      .map((country) => ({ gsc, country }))
      .find((candidate) => !used.has(`${candidate.gsc.toLowerCase()}\u0000${candidate.country.toLowerCase()}`))
    if (pair) break
  }
  if (!pair) {
    error.value = 'There are no unused GSC/Country combinations available for this job level.'
    return
  }
  line.allocations.push({ gsc: pair.gsc, country: pair.country, migratableFte: '', finalFte: '' })
  refreshLineTotals(line)
  expandedLevels.value = { ...expandedLevels.value, [line.jobLevel]: true }
  error.value = ''
}

function removeAllocation(line, index) {
  line.allocations.splice(index, 1)
  refreshLineTotals(line)
}

function allocationVariance(allocation) {
  const migratable = allocationNumber(allocation.migratableFte)
  const final = allocationNumber(allocation.finalFte)
  return migratable === null || final === null || (migratable === 0 && final === 0)
    ? null
    : final - migratable
}

function allocationVarianceText(allocation) {
  const value = allocationVariance(allocation)
  return value === null ? '—' : signedNumber(value)
}

const canLockPage = computed(() => completeField('agreedFte') && agreedFteWithinAmbition.value &&
  allFinalEntered.value && lines.value.every((line) => !allocationProblem(line)) &&
  validNumber(migratableFte.value, true) && migratableFteConfirmed.value)
useTopbarNotice(computed(() => {
  if (!statement.value || loading.value) return null
  const reminder = submissionReminder.value
  const blockers = reminder && !reminder.complete
    ? reminder.messages.map((message, index) => ({ key: `scope-${index}`, message }))
    : []
  const warnings = statement.value.reviewRequired
    ? [{ key: 'review', message: `Intake source data has changed. ${pageLocked.value ? 'Unlock Scope and review' : 'Review'} the updated sources, then select Complete Artefact before Business Case financials or submission can proceed.` }]
    : []
  if (!statement.value.opportunityAssessmentLocked) {
    warnings.push({ key: 'oa-unlocked', message: 'Opportunity Assessment is not locked. Its FTE and exception data may still change.', to: `/migration-dashboard/${projectId.value}/opportunity-assessment`, linkLabel: 'Open Opportunity Assessment' })
  }
  if (pageLocked.value && lockedCount.value !== 4) {
    warnings.push({ key: 'partial-lock', message: 'This historical Scope has a partial lock. Unlock it, complete all job levels and lock it again.' })
  }
  return blockers.length || warnings.length
    ? { heading: 'Scope Statement needs attention', blockersHeading: reminder?.title || 'Action required', blockers, warnings }
    : null
}))

function snapshot() {
  return JSON.stringify({
    migratableFte: migratableFte.value,
    migratableFteConfirmed: migratableFteConfirmed.value,
    assumptions: assumptions.value,
    lines: lines.value.map((line) => [
      line.jobLevel, line.agreedFte, line.finalFte,
      (line.allocations || []).map((allocation) => [
        allocation.gsc, allocation.country, allocation.migratableFte, allocation.finalFte,
      ]),
    ]),
  })
}

function applyResponse(data) {
  statement.value = data
  assumptions.value = data.assumptions ?? ''
  lines.value = data.lines.map((line) => {
    const mappedLine = {
      ...line,
      notAgreedFte: line.notAgreedFte === null ? '' : Number(line.notAgreedFte),
      allocations: (line.allocations || []).map((allocation) => ({
      ...allocation,
      migratableFte: allocation.migratableFte === null || allocation.migratableFte === undefined
        ? '' : String(allocation.migratableFte),
      finalFte: allocation.finalFte === null || allocation.finalFte === undefined
        ? '' : String(allocation.finalFte),
      })),
    }
    refreshLineTotals(mappedLine)
    return mappedLine
  })
  migratableFte.value = data.migratableFte != null
    ? String(Number(data.migratableFte))
    : String(sumField('finalFte'))
  migratableFteConfirmed.value = Boolean(data.migratableFteConfirmed)
  migratableFteTouched.value = false
  savedSnapshot.value = snapshot()
}

function errorMessage(caught, fallback) {
  return caught?.response?.data?.error || caught?.response?.data?.detail || fallback
}

async function unlockScope() {
  if (!leaseCanEdit.value || !canManage.value || !pageLocked.value || isBusy.value || !revisionReason.value.trim()) return
  busy.value = 'unlock'
  error.value = ''
  reopenError.value = ''
  success.value = ''
  try {
    const { data } = await session.write('post', `/api/migration-dashboard/projects/${projectId.value}/scope-statement/save/`, {
      action: 'unlock', revision: statement.value.revision, reason: revisionReason.value.trim()
    })
    applyResponse(data)
    reopenDialogOpen.value = false
    revisionReason.value = ''
    success.value = 'Scope unlocked for editing. Existing values and attachments are preserved.'
  } catch (caught) {
    reopenError.value = errorMessage(caught, 'Unable to unlock Scope. Your reason is retained; reload if another editor has changed the record.')
    error.value = reopenError.value
  } finally {
    busy.value = ''
  }
}

function openUnlockDialog() {
  revisionReason.value = ''
  reopenError.value = ''
  reopenDialogOpen.value = true
}

function closeReopenDialog() {
  if (isBusy.value) return
  reopenDialogOpen.value = false
  revisionReason.value = ''
  reopenError.value = ''
}

async function loadData() {
  loading.value = true
  error.value = ''
  success.value = ''
  statement.value = null
  revisionReason.value = ''
  const id = projectId.value
  try {
    const { data } = await axios.get(`/api/migration-dashboard/projects/${id}/scope-statement/`)
    if (id === projectId.value) applyResponse(data)
    return id === projectId.value
  } catch (caught) {
    if (id === projectId.value) error.value = errorMessage(caught, 'Unable to load Scope Statement. Please try again.')
    return false
  } finally {
    if (id === projectId.value) loading.value = false
  }
}

async function persist(action, extra = {}) {
  if (!leaseCanEdit.value) return false
  if (migratableFte.value !== '' && !validNumber(migratableFte.value, true)) {
    error.value = 'Migratable FTE must be a non-negative whole number.'
    return false
  }
  if (canEdit.value) lines.value.forEach(refreshLineTotals)
  const editableLines = canEdit.value ? lines.value.filter((line) => !line.lockedAt) : []
  if (canEdit.value && !agreedFteWithinAmbition.value) {
    error.value = `The Migratable FTE total cannot exceed the Intake ambition of ${formatNumber(ambition.value)} FTE.`
    return false
  }
  if (canEdit.value) {
    const allocationIssue = editableLines.map((line) => allocationProblem(line)).find(Boolean)
    if (allocationIssue) {
      error.value = allocationIssue
      return false
    }
  }
  const payload = {
    action,
    revision: statement.value.revision,
    ...extra,
  }
  if (canEditMigratableFte.value && (migratableFteTouched.value || statement.value.migratableFte != null || migratableFteConfirmed.value)) {
    payload.migratableFte = migratableFte.value === '' ? null : migratableFte.value
    payload.migratableFteConfirmed = migratableFteConfirmed.value
    if (migratableFteTouched.value) payload.migratableFteManual = migratableFte.value !== ''
  }
  if (canEdit.value) {
    Object.assign(payload, {
      assumptions: assumptions.value,
      lines: editableLines.map((line) => ({
        jobLevel: line.jobLevel,
        allocations: (line.allocations || []).map((allocation) => ({
          gsc: allocation.gsc,
          country: allocation.country,
          migratableFte: allocation.migratableFte === '' ? null : allocation.migratableFte,
          finalFte: allocation.finalFte === '' ? null : allocation.finalFte,
        })),
      })),
    })
  }
  const { data } = await session.write('post', `/api/migration-dashboard/projects/${projectId.value}/scope-statement/save/`, payload)
  applyResponse(data)
  return true
}

async function saveData(action, extra = {}) {
  if ((action === 'save' ? !canSave.value : !canManage.value) || isBusy.value) return
  if (action === 'lock' && !canLockPage.value) {
    error.value = 'Fill in the required fields listed in the top-bar reminder before selecting Complete Artefact.'
    return
  }
  busy.value = action
  error.value = ''
  success.value = ''
  try {
    if (await persist(action, extra)) {
      success.value = action === 'lock' ? 'The whole Scope Statement is locked.' : 'Draft saved successfully.'
    }
  } catch (caught) {
    error.value = errorMessage(caught, 'Unable to save your changes. Please try again.')
  } finally {
    busy.value = ''
  }
}

async function uploadEvidence(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || !canEdit.value || isBusy.value) return
  error.value = ''
  success.value = ''
  if (!/\.(pdf|docx|msg|xlsx)$/i.test(file.name) || file.size === 0 || file.size > 20 * 1024 * 1024) {
    error.value = 'Choose a non-empty PDF, DOCX, MSG or XLSX file no larger than 20 MB.'
    return
  }
  busy.value = 'upload'
  try {
    // Persist editable values before the upload response replaces the local draft.
    if (!await persist('save')) return
    const form = new FormData()
    form.append('file', file)
    form.append('revision', String(statement.value.revision))
    const { data } = await session.write('post', `/api/migration-dashboard/projects/${projectId.value}/scope-statement/attachments/`, form)
    applyResponse(data)
    success.value = 'Attachement uploaded for the whole headcount agreement.'
  } catch (caught) {
    error.value = errorMessage(caught, 'Unable to upload evidence. Your saved draft is retained.')
  } finally {
    busy.value = ''
  }
}

async function downloadEvidence(item) {
  error.value = ''
  try {
    const { data } = await axios.get(`/api/migration-dashboard/projects/${projectId.value}/scope-statement/evidence/download/${item.id}/`, { responseType: 'blob' })
    const url = URL.createObjectURL(data)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = item.name
    anchor.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  } catch (caught) {
    error.value = caught?.response?.status === 404
      ? 'This attachment is unavailable. The original file may be missing from storage; upload it again or contact an administrator.'
      : 'Unable to download this attachment. Please try again.'
  }
}

watch(projectId, loadData, { immediate: true })
</script>

<style scoped>
.scope-boundaries { margin-top: 24px; }
.scope-boundary-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 20px; }
.scope-boundary-fields--single { grid-template-columns: minmax(0, 1fr); }
.scope-boundary-fields label, .scope-reopen-dialog__field { display: flex; flex-direction: column; gap: 8px; font-size: 13px; }
.scope-boundary-fields textarea, .scope-reopen-dialog__field textarea { width: 100%; padding: 12px; border: 1px solid #bdcbd5; border-radius: 6px; font: inherit; resize: vertical; }
.scope-boundaries td input { width: 100%; min-width: 90px; padding: 8px; border: 1px solid #bdcbd5; border-radius: 5px; font: inherit; }
.scope-boundaries button { padding: 8px 12px; border: 1px solid #bdcbd5; border-radius: 5px; background: white; color: #17364b; cursor: pointer; }
.scope-boundaries button:disabled { opacity: .5; cursor: not-allowed; }
.scope-reopen-dialog__error { color: #b42318; font-size: 13px; }
.scope-reopen-dialog__actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px; }
.agreement-validation { margin: 8px 0 0; color: #b42318; font-size: 13px; }
.agreement-input-wrap { display: flex; align-items: center; gap: 8px; }
.agreement-inline-validation { max-width: 190px; color: #b42318; font-size: 11px; line-height: 1.35; }
.scope-page {
  --scope-navy: #10314f;
  --scope-muted: var(--mds_brand_appearance_neutral_weak_text-color, #4c4c4c);
  --scope-line: #e4ebf0;
  --scope-teal: #0e8a7d;
  color: var(--scope-navy);
}
.scope-page.page-shell { background: #fff; }
.scope-page mc-icon { color: inherit; }
.scope-page :deep(.page-content) { padding: 14px 24px 40px; }
.scope-workspace { width: 100%; max-width: none; margin: 0; }
.scope-hero { border: 0; background: transparent; border-radius: 0; box-shadow: none; padding: 8px 0 0; margin-bottom: 26px; }
.scope-hero__top { display: flex; justify-content: space-between; align-items: flex-start; gap: 24px; }
.eyebrow { color: var(--scope-muted); font-size: 10px; font-weight: 700; letter-spacing: .13em; text-transform: uppercase; margin: 0 0 8px; }
.scope-heading > .eyebrow { display: flex; align-items: center; gap: 10px; color: #278bac; }
.eyebrow > span { width: 3px; height: 3px; background: #8eacbd; border-radius: 50%; }
.scope-heading__title { display: flex; align-items: center; flex-wrap: wrap; gap: 18px; }
h1 { font-family: 'Maersk Headline', 'Maersk Text', sans-serif; font-size: clamp(30px, 3vw, 44px); font-weight: 700; letter-spacing: -.045em; line-height: 1.1; margin: 0; }
.scope-description { margin: 12px 0 0; font-size: 13px; line-height: 1.7; color: var(--scope-muted); }
.hero-actions { display: flex; flex-direction: column; align-items: flex-end; gap: 13px; padding-top: 8px; flex-shrink: 0; }
.save-indicator { display: inline-flex; align-items: center; gap: 6px; font-size: 11px; color: var(--scope-muted); }
.unsaved-dot { background: #d39a36; border-radius: 50%; width: 5px; height: 5px; }
.status-badge { display: inline-flex; align-items: center; gap: 7px; padding: 6px 11px; border-radius: 6px; font-size: 11px; font-weight: 600; white-space: nowrap; }
.status-dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.status-badge--draft, .status-badge--open { background: #fff4df; color: #926715; }
.status-badge--submitted, .status-badge--ready { background: #e5f3ed; color: #167462; }
.status-badge--compact { padding: 5px 9px; font-size: 10px; }
.project-strip { display: flex; align-items: center; justify-content: space-between; gap: 20px; padding: 20px 0; margin-top: 20px; border-top: 1px solid #dfe7ed; }
.project-identity { display: flex; align-items: center; gap: 12px; min-width: 0; flex-wrap: wrap; }
.project-icon { display: flex; align-items: center; justify-content: center; width: 36px; height: 36px; background: #e3ecf3; border-radius: 9px; color: #41647f; }
.project-strip__label { display: block; font-size: 11px; color: var(--scope-muted); margin-bottom: 4px; }
.project-identity strong { font-size: 14px; font-weight: 600; overflow-wrap: anywhere; }
.project-id { font-size: 10px; font-weight: 600; color: var(--scope-muted); border: 1px solid #d9e3eb; padding: 5px 8px; border-radius: 5px; background: #fff9; overflow-wrap: anywhere; }
.project-owner { text-align: right; font-size: 11px; color: var(--scope-muted); overflow-wrap: anywhere; }
.metrics-grid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 12px; }
.metric-card { background: white; border: 1px solid var(--scope-line); border-radius: 10px; padding: 16px 18px; box-shadow: 0 2px 4px rgba(16, 49, 79, .06), 0 10px 20px rgba(16, 49, 79, .1); }
.metric-card__top { display: flex; align-items: center; justify-content: space-between; gap: 8px; color: var(--scope-muted); }
.metric-card__top > span { color: var(--scope-navy); font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: .07em; }
.metric-card__value { margin-top: 15px; font-size: clamp(25px, 2.3vw, 34px); font-weight: 700; line-height: 1.15; letter-spacing: -.035em; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.metric-card__value > span { font-size: 10px; color: var(--scope-muted); margin-left: 7px; font-weight: 400; letter-spacing: 0; }
.metric-card__manual { display: flex; align-items: center; }
.metric-card__manual input { min-width: 0; width: 100%; padding: 3px 8px; border: 1px solid #c8dce7; border-radius: 6px; background: #fff; color: inherit; font: inherit; font-variant-numeric: tabular-nums; }
.metric-card__manual input:focus { outline: 2px solid #42b0d5; outline-offset: 2px; }
.metric-card__manual input:disabled { background: #f4f7f9; color: var(--scope-muted); }
.metric-card .migratable-fte-error { color: #ab4545; font-weight: 600; }
.migratable-confirm { display: flex; align-items: flex-start; gap: 6px; margin-top: 12px; font-size: 11px; line-height: 1.5; color: var(--mds_brand_appearance_neutral_default_text-color, #141414); }
.migratable-confirm input { margin: 2px 0 0; flex-shrink: 0; accent-color: #227fa4; }
.metric-card p { margin: 8px 0 0; color: var(--scope-muted); font-size: 11px; line-height: 1.6; }
.metric-card--teal { border-color: #b7dcd5; background: #fff; }
.metric-card--teal .metric-card__value, .metric-card--teal mc-icon { color: var(--scope-teal); }
.agreement-card, .detail-card { background: #fff; border: 1px solid var(--scope-line); border-radius: 12px; box-shadow: 0 2px 5px rgba(16, 49, 79, .05), 0 10px 24px rgba(16, 49, 79, .09); overflow: hidden; }
.section-heading { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 22px 24px; border-bottom: 1px solid #edf1f4; }
.section-heading__main { display: flex; align-items: center; gap: 13px; }
.section-icon { display: flex; align-items: center; justify-content: center; background: #e8eff4; color: var(--scope-navy); width: 42px; height: 42px; border-radius: 10px; flex-shrink: 0; }
.section-heading .eyebrow { margin-bottom: 5px; font-size: 9px; }
h2 { margin: 0; font-size: 17px; line-height: 1.35; letter-spacing: -.02em; font-weight: 600; }
.source-badge { display: inline-flex; align-items: center; gap: 6px; border: 1px solid #dfe7ed; border-radius: 5px; color: var(--scope-muted); padding: 6px 9px; font-size: 10px; white-space: nowrap; }
.source-badge > span { width: 5px; height: 5px; border-radius: 50%; background: #9badba; }
.agreement-intro { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 16px 24px; color: var(--scope-muted); font-size: 12px; }
.agreement-intro p { margin: 0; line-height: 1.6; }
.agreement-intro > span { white-space: nowrap; font-size: 10px; }
.table-scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; text-align: left; }
.agreement-table { min-width: 930px; }
.agreement-table thead { background: var(--mds_brand_appearance_neutral_weakest_background-color, #f7f7f7); border-top: 1px solid #edf1f4; border-bottom: 1px solid var(--scope-line); }
.agreement-table thead th { padding: 13px 18px; font-size: 11px; color: var(--scope-muted); font-weight: 600; white-space: nowrap; }
.agreement-table thead th > span { display: block; font-size: 10px; font-weight: 400; color: var(--scope-muted); margin-top: 4px; }
.agreement-table thead th > .column-hint { box-sizing: border-box; height: 12px; overflow: hidden; font-size: 8px; line-height: 12px; text-overflow: ellipsis; white-space: nowrap; }
.agreement-table thead th > .column-hint--error { color: #b42318; font-weight: 600; }
.agreement-table thead th:first-child, .agreement-table tbody th, .agreement-table tfoot th { padding-left: 24px; }
.agreement-table tbody th, .agreement-table tbody td { border-bottom: 1px solid #edf1f4; padding: 12px 18px; vertical-align: middle; }
.agreement-table tbody th { width: 145px; }
.job-level { display: block; font-weight: 600; font-size: 13px; white-space: nowrap; }
.job-level-toggle { display: inline-flex; align-items: center; gap: 8px; border: 0; padding: 4px 0; background: none; color: var(--scope-navy); font: inherit; font-weight: 600; cursor: pointer; white-space: nowrap; }
.job-level-toggle > span { display: inline-flex; align-items: center; justify-content: center; width: 18px; height: 18px; border: 1px solid #d5e1e9; border-radius: 4px; color: #387c9c; font-size: 13px; line-height: 1; }
.job-level-toggle:focus-visible, .allocation-add-button:focus-visible, .allocation-remove-button:focus-visible { outline: 2px solid #42b0d5; outline-offset: 2px; }
.allocation-summary { max-width: 180px; color: var(--scope-muted); font-size: 10px; line-height: 1.5; }
.number-input { box-sizing: border-box; width: 104px; max-width: 100%; height: 36px; border: 1px solid #dce5ec; border-radius: 6px; padding: 6px 10px; background: #fff; font-family: inherit; font-size: 12px; color: var(--scope-navy); font-variant-numeric: tabular-nums; transition: border-color .15s, box-shadow .15s; }
.number-input--final { font-weight: 600; background: #fbfdff; }
.number-input::placeholder { color: var(--scope-muted); }
.number-input:disabled { background: #f4f7f9; border-color: #e9eef2; color: var(--scope-muted); opacity: 1; }
.number-input:focus, textarea:focus { outline: none; border-color: #46a8cf; box-shadow: 0 0 0 3px #42b0d517; }
.derived-number { display: block; min-width: 72px; color: var(--scope-navy); font-size: 12px; font-weight: 600; font-variant-numeric: tabular-nums; text-align: right; }
.derived-number--final { color: #3a5b74; }
.allocation-select { box-sizing: border-box; width: 160px; max-width: 100%; min-height: 36px; border: 1px solid #dce5ec; border-radius: 6px; padding: 6px 8px; background: #fff; color: var(--scope-navy); font: inherit; font-size: 11px; }
.allocation-select:disabled { background: #f4f7f9; border-color: #e9eef2; color: var(--scope-muted); opacity: 1; }
.allocation-number-input { width: 90px; }
.variance { font-size: 12px; font-weight: 600; font-variant-numeric: tabular-nums; color: var(--scope-muted); }
.variance--negative { color: #bb5757; }
.variance--positive { color: #287cab; }
.allocation-toolbar-row > td { padding: 8px 18px !important; background: #f7fbfd; }
.allocation-toolbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; color: var(--scope-muted); font-size: 10px; line-height: 1.5; }
.allocation-add-button { border: 1px solid #c8dce7; border-radius: 5px; padding: 6px 9px; background: #fff; color: #287b9e; font: inherit; font-weight: 600; cursor: pointer; white-space: nowrap; }
.allocation-add-button:hover:not(:disabled) { background: #eef7fb; border-color: #6eb3cf; }
.allocation-add-button:disabled { color: var(--scope-muted); cursor: not-allowed; }
.allocation-empty-row td { padding: 10px 24px !important; background: #fbfdff; color: var(--scope-muted); font-size: 10px; }
.allocation-detail-row th, .allocation-detail-row td { background: #fcfdff; }
.allocation-detail-row th { padding-left: 46px !important; }
.allocation-row-label { color: var(--scope-muted); font-size: 10px; font-weight: 500; white-space: nowrap; }
.allocation-remove-button { display: block; margin-top: 5px; border: 0; padding: 0; background: none; color: #9c5252; font: inherit; font-size: 10px; cursor: pointer; }
.allocation-remove-button:disabled { color: var(--scope-muted); cursor: not-allowed; }
.allocation-validation-row td { padding: 8px 24px !important; background: #fff9f5; color: #9b5531; font-size: 10px; }
.scope-attachments { padding: 20px 24px; border-bottom: 1px solid var(--scope-line); }
.scope-attachments__heading { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 12px; }
.scope-attachments h3 { margin: 0; font-size: 13px; }
.scope-attachments .section-description { margin: 6px 0 0; }
.scope-attachments .file-link span { max-width: min(600px, 70vw); }
.evidence-list { list-style: none; margin: 0 0 6px; padding: 0; display: flex; flex-direction: column; gap: 5px; }
.file-link { display: flex; align-items: center; gap: 7px; border: 0; background: none; padding: 0; color: #227fa4; cursor: pointer; font-family: inherit; font-size: 11px; width: 100%; text-align: left; }
.file-link span { max-width: 180px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.file-link mc-icon { flex-shrink: 0; }
.file-link:hover span { text-decoration: underline; }
.attach-button { position: relative; display: inline-flex; align-items: center; gap: 6px; color: #287b9e; font-size: 11px; font-weight: 600; border: 1px dashed #c8dce7; padding: 6px 9px; border-radius: 5px; cursor: pointer; background: #fbfdff; }
.attach-button:hover { background: #eef7fb; border-color: #6eb3cf; }
.attach-button input { position: absolute; inset: 0; opacity: 0; width: 100%; height: 100%; cursor: pointer; }
.attach-button:focus-within { outline: 2px solid #42b0d5; outline-offset: 3px; }
.attach-button--busy { opacity: .5; cursor: wait; }
.lock-button { display: inline-flex; align-items: center; justify-content: center; gap: 6px; border: 1px solid #cedfe9; background: #fff; color: #235573; padding: 8px 10px; border-radius: 6px; font-size: 10px; font-family: inherit; font-weight: 600; white-space: nowrap; cursor: pointer; }
.lock-button:hover:not(:disabled) { border-color: #0077b8; background: #f0f8fc; }
.lock-button:disabled { color: var(--scope-muted); border-color: #e6edf2; cursor: not-allowed; }
.text-action { color: #247da3; background: none; border: 0; padding: 0; font-family: inherit; font-size: 11px; font-weight: 600; text-decoration: none; cursor: pointer; }
.text-action:hover { text-decoration: underline; }
.text-action--muted { color: var(--scope-muted); }
.action-heading, .row-action { text-align: right; padding-right: 24px !important; }
.agreement-table tfoot { background: var(--mds_brand_appearance_neutral_weakest_background-color, #f7f7f7); }
.agreement-table tfoot th, .agreement-table tfoot td { padding: 15px 18px; font-size: 11px; font-weight: 600; color: #3a5b74; font-variant-numeric: tabular-nums; }
.agreement-table tfoot td:nth-child(3), .agreement-table tfoot td:nth-child(4), .agreement-table tfoot td:nth-child(6) { color: var(--scope-muted); font-size: 10px; }
.agreement-note { display: flex; align-items: flex-start; gap: 8px; padding: 14px 24px; font-size: 11px; color: var(--scope-muted); line-height: 1.7; }
.agreement-note mc-icon { flex-shrink: 0; margin-top: 1px; }
.agreement-warning { margin: 0; padding: 10px 24px; border-top: 1px solid #f2e7cf; background: #fffbf2; color: #99752f; font-size: 11px; }
.scope-exception-breakdown { padding: 0 0 16px; border-bottom: 1px solid var(--scope-line); }
.scope-exception-breakdown__heading { margin-bottom: 12px; }
.scope-exception-breakdown__heading h3 { margin: 0; color: #173a53; font-size: 13px; }
.scope-exception-breakdown__heading p { margin: 5px 0 0; color: var(--scope-muted); font-size: 10px; line-height: 1.5; }
.agreement-exceptions-row { display: grid; grid-template-columns: minmax(0, 1.75fr) minmax(300px, .85fr); align-items: start; gap: 20px; }
.detail-card { padding: 24px; }
.detail-heading { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.detail-heading .eyebrow { margin-bottom: 6px; font-size: 9px; }
.section-description { color: var(--scope-muted); font-size: 12px; line-height: 1.7; margin: 12px 0 18px; }
.exception-description { margin: 12px 0; color: var(--scope-muted); font-size: 11px; line-height: 1.6; }
.exception-card .table-scroll { max-height: 320px; overflow: auto; overscroll-behavior: contain; }
.exception-table { width: 100%; min-width: 280px; table-layout: fixed; border-collapse: separate; border-spacing: 0; }
.exception-table th:first-child, .exception-table td:first-child { width: 62%; }
.exception-table th:last-child, .exception-table td:last-child { width: 38%; }
.exception-table--l2l3 { min-width: 360px; }
.exception-table--l2l3 th:nth-child(1), .exception-table--l2l3 td:nth-child(1) { width: 29%; }
.exception-table--l2l3 th:nth-child(2), .exception-table--l2l3 td:nth-child(2) { width: 29%; }
.exception-table--l2l3 th:nth-child(3), .exception-table--l2l3 td:nth-child(3) { width: 14%; text-align: center; }
.exception-table--l2l3 th:nth-child(4), .exception-table--l2l3 td:nth-child(4) { width: 28%; text-align: right; }
.exception-table thead th { position: sticky; top: 0; z-index: 1; background: var(--mds_brand_appearance_neutral_weakest_background-color, #f7f7f7); color: var(--scope-muted); font-size: 9px; font-weight: 700; letter-spacing: .04em; padding: 9px 10px; text-align: left; text-transform: uppercase; }
.exception-table thead th:first-child { border-radius: 7px 0 0 7px; }
.exception-table thead th:last-child { border-radius: 0 7px 7px 0; }
.exception-table tbody td, .exception-table tfoot th, .exception-table tfoot td { padding: 8px 10px; border-bottom: 1px solid #e9eef2; color: #33495b; font-size: 11px; text-align: left; vertical-align: middle; overflow-wrap: anywhere; }
.exception-table tbody tr:hover { background: #fafcfd; }
.exception-table .exception-name { color: #183c56; font-weight: 650; }
.exception-table th:last-child, .exception-table td:last-child { text-align: right; font-variant-numeric: tabular-nums; }
.exception-table tfoot th, .exception-table tfoot td { background: var(--mds_brand_appearance_neutral_weakest_background-color, #f7f7f7); border-bottom: 0; color: #173a53; font-weight: 700; }
.exception-table tfoot th:first-child { border-radius: 0 0 0 7px; text-align: left; }
.exception-table tfoot td:last-child { border-radius: 0 0 7px 0; }
.exception-table .exception-fte { color: #bd3227; font-weight: 700; }
.exception-empty { color: var(--scope-muted) !important; padding: 18px 10px !important; text-align: center !important; }
.reconciliation { display: flex; align-items: center; gap: 10px; background: #f5f8fa; border: 1px solid #e7edf2; border-radius: 7px; padding: 12px; margin-top: 16px; color: var(--scope-muted); }
.reconciliation strong { display: block; font-size: 11px; font-weight: 600; }
.reconciliation span { display: block; font-size: 10px; line-height: 1.6; margin-top: 4px; }
.reconciliation--balanced { background: #f1f9f6; border-color: #dcefe7; color: #278571; }
.reconciliation--gap { background: #fffbf2; border-color: #f3e8d1; color: #9a7836; }
.oa-link { display: inline-flex; align-items: center; gap: 8px; margin-top: 17px; font-size: 10px; }
.required-label { color: var(--scope-muted); border: 1px solid #e0e8ef; padding: 5px 9px; border-radius: 5px; font-size: 9px; }
textarea { box-sizing: border-box; resize: vertical; width: 100%; flex: 1; min-height: 210px; border: 1px solid #dce5ec; border-radius: 8px; padding: 16px; color: var(--scope-navy); background: #fcfdfe; font-family: inherit; font-size: 13px; line-height: 1.9; transition: border-color .15s, box-shadow .15s; }
textarea::placeholder { color: var(--scope-muted); }
textarea:disabled { background: #f7f9fa; opacity: 1; color: var(--scope-muted); }
.narrative-footer { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; padding-top: 11px; color: var(--scope-muted); font-size: 10px; }
.narrative-footer > span:first-child { display: inline-flex; align-items: center; gap: 6px; }
.readiness-bar { display: flex; align-items: center; justify-content: space-between; gap: 24px; margin-top: 22px; padding: 19px 22px; background: var(--mds_brand_appearance_neutral_default_background-color, #fff); border: 1px solid var(--scope-line); border-radius: 10px; box-shadow: 0 2px 5px rgba(16, 49, 79, .04), 0 10px 20px rgba(16, 49, 79, .08); }
.readiness-copy { display: flex; align-items: center; gap: 13px; }
.readiness-icon { display: flex; align-items: center; justify-content: center; width: 38px; height: 38px; border-radius: 9px; background: #e8eff4; color: #6b8aa0; flex-shrink: 0; }
.readiness-icon--complete { background: #e5f3ed; color: var(--scope-teal); }
.readiness-copy strong { display: block; font-size: 12px; font-weight: 600; }
.readiness-copy p { margin: 5px 0 0; font-size: 10px; color: var(--scope-muted); line-height: 1.6; }
.readiness-steps { display: flex; gap: 20px; flex-wrap: wrap; flex-shrink: 0; }
.readiness-steps > span { display: inline-flex; align-items: center; gap: 6px; color: var(--scope-muted); font-size: 10px; }
.readiness-steps .readiness-step--done { color: #278571; }
.notice { display: flex; align-items: center; gap: 10px; border: 1px solid; border-radius: 8px; padding: 12px 16px; margin-bottom: 18px; font-size: 12px; line-height: 1.6; }
.notice > mc-icon { flex-shrink: 0; }
.notice--error { color: #ab4545; background: #fff7f6; border-color: #f3dbd7; }
.notice--success { color: #247b68; background: #f1faf6; border-color: #d9eee4; }
.notice--info { color: #4f738a; background: #f2f8fc; border-color: #dceaf3; }
.scope-submission-reminder > div { min-width: 0; }
.scope-submission-reminder strong { display: block; font-size: 12px; }
.scope-submission-reminder ul { margin: 4px 0 0; padding-left: 18px; }
.scope-submission-reminder li { margin-top: 3px; }
.scope-submission-reminder--complete { color: #247b68; background: #f1faf6; border-color: #d9eee4; }
.notice-dismiss { margin-left: auto; border: 0; background: none; color: inherit; cursor: pointer; font-size: 20px; }
.state-panel { text-align: center; padding: 90px 24px; border: 1px solid var(--scope-line); border-radius: 14px; background: var(--mds_brand_appearance_neutral_weakest_background-color, #f7f7f7); color: var(--scope-muted); }
.state-panel h1 { font-size: 24px; color: var(--scope-navy); margin: 20px 0 10px; }
.state-panel p { font-size: 13px; line-height: 1.7; margin-bottom: 22px; }
.loading-indicator { display: inline-block; width: 24px; height: 24px; border: 2px solid #dce6ee; border-top-color: #42b0d5; border-radius: 50%; animation: spin .8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
button:focus-visible, a:focus-visible, .table-scroll:focus-visible { outline: 2px solid #42b0d5; outline-offset: 3px; border-radius: 4px; }
@media (min-width: 1700px) {
  .scope-page :deep(.page-content) { padding-top: 14px; }
  .scope-hero { padding: 8px 0 0; }
  .metric-card { padding: 19px 20px; }
}
@media (max-width: 1100px) {
  .scope-hero__top { flex-direction: column; }
  .hero-actions { flex-direction: row; align-items: center; justify-content: space-between; width: 100%; padding-top: 0; }
  .metrics-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .agreement-exceptions-row { grid-template-columns: 1fr; }
  .readiness-bar { align-items: flex-start; flex-direction: column; gap: 16px; }
}
@media (max-width: 760px) {
  .scope-page :deep(.page-content) { padding: 14px 16px 40px; }
  .scope-hero { padding: 20px 0 0; }
  .scope-heading__title { gap: 12px; }
  .hero-actions { align-items: flex-start; flex-direction: column; gap: 12px; }
  .metrics-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .metric-card { padding: 14px; }
  .metric-card:last-child { grid-column: 1 / -1; }
  .project-strip { align-items: flex-start; flex-direction: column; gap: 14px; margin-top: 18px; padding-bottom: 18px; }
  .project-owner { text-align: left; }
  .project-id { margin-left: 48px; }
  .section-heading { padding: 18px; align-items: flex-start; flex-direction: column; }
  .agreement-intro { align-items: flex-start; flex-direction: column; gap: 6px; padding: 14px 18px; }
  .agreement-note { padding: 14px 18px; }
  .agreement-exceptions-row { gap: 16px; }
  .detail-card { padding: 20px; }
  .readiness-bar { padding: 18px; }
  .readiness-steps { gap: 18px; }
  h2 { font-size: 16px; }
}
@media (prefers-reduced-motion: reduce) {
  .loading-indicator { animation: none; }
  .number-input, textarea { transition: none; }
}
</style>
