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
              <div class="hero-actions__buttons">
                <mc-button v-if="canManage && !isSubmitted" appearance="neutral" variant="outlined" fit="small" :label="pageLocked ? 'Unlock' : 'Lock'" :disabled="isBusy || (!pageLocked && !canLockPage)" @click="saveData(pageLocked ? 'unlock' : 'lock')" />
                <PermissionsRulesHelp title="Scope Statement">
                  <section>
                    <h3>Who can view and edit?</h3>
                    <ul>
                      <li>The project Requestor (<strong>{{ statement.requestor }}</strong>), users with <strong>Scope Statement</strong> access, and assigned Stakeholder Registration members may view this page.</li>
                      <li>Only the locked <strong>GSC Leaders</strong> and <strong>Area POC (Migration Owner)</strong> assignments in Stakeholder Registration can edit the Scope details.</li>
                      <li>For now, a system-wide <strong>Super Admin</strong> is treated as the <strong>Migration Manager</strong> and may enter and confirm the top-level Migratable FTE only. Super Admin status does not grant permission to edit other Scope details.</li>
                      <li>Being named in the Project Team without one of these locked role assignments does not grant editing permission.</li>
                    </ul>
                  </section>
                  <section>
                    <h3>Draft, submitted and review-required states</h3>
                    <p>Current state: <strong>{{ isSubmitted ? 'Submitted - read-only' : 'Draft' }}</strong><template v-if="statement.reviewRequired">; <strong>Scope review required</strong></template>.</p>
                    <ul>
                      <li>In a draft, assigned GSC Leaders and the Area POC can update scope text, out-of-scope items, assumptions and job-level FTE, then select <strong>Save draft</strong>.</li>
                      <li>A submitted statement is read-only for everyone, including Super Admins. Enter a revision reason (maximum 2,000 characters) and select <strong>Reopen for revision</strong> before editing.</li>
                      <li>Reopening preserves attachments and the page lock. Use the single page-level <strong>Unlock</strong> control before editing; reopening alone does not unlock the page.</li>
                    </ul>
                  </section>
                  <section>
                    <h3>FTE agreement and evidence rules</h3>
                    <ol>
                      <li>For each of <strong>JL1, JL2, JL3 and JL4</strong>, enter agreed FTE and final FTE. Exception FTE and exception reasons are summarized automatically from Opportunity Assessment tasks marked No.</li>
                      <li>The system-wide Super Admin (temporarily treated as Migration Manager) enters and explicitly confirms the independent top-level <strong>Migratable FTE</strong> as a whole number. It is initially suggested from the agreed JL total; changing its value clears confirmation.</li>
                      <li>Optionally upload shared files in <strong>Attachement</strong>. Accepted formats: <strong>PDF, DOCX, MSG, XLSX</strong>; each file must be non-empty and no larger than <strong>20 MB</strong>.</li>
                      <li>Only assigned GSC Leaders and the Area POC can upload evidence or use the page-level <strong>Lock / Unlock</strong> control. The whole page, including FTE, scope text, assumptions and uploads, is locked together; downloads remain available while locked.</li>
                    </ol>
                  </section>
                  <section>
                    <h3>Submit and downstream effects</h3>
                    <ul>
                      <li>Submission requires non-empty scope text (maximum 2,000 characters), manually confirmed Migratable FTE and the whole page locked.</li>
                      <li>Business Case and Charter read the manual Migratable FTE total. Financial calculations and final delivery commitments continue to use Final FTE by job level.</li>
                      <li>Final project FTE is the sum of the three final FTE values; Intake ambition is retained as the baseline, not a required matching total.</li>
                      <li>Assigned GSC Leaders and the Area POC can submit or reopen Scope; this is not limited to the Requestor. Submitted Scope without a review flag is shown as <strong>Secured</strong> on the Artefact Delivery Dashboard.</li>
                      <li>Changes to relevant Intake sources can require Scope review. Reopen, review and resubmit. Changes to Scope can also mark an existing submitted Business Case for review and block further approval until it is reviewed and resubmitted.</li>
                      <li>Save, lock, unlock, evidence upload, submission and revision actions are recorded in the audit history, including the acting user and time; reopening also records the reason.</li>
                    </ul>
                  </section>
                </PermissionsRulesHelp>
                <mc-button appearance="neutral" variant="outlined" fit="small" label="Save draft" :disabled="!canSave || isBusy" :loading="busy === 'save'" @click="saveData('save')" />
                <mc-button appearance="primary" fit="small" label="Submit statement" :disabled="!canManage || isBusy || !ready" :loading="busy === 'submit'" @click="saveData('submit')" />
                <mc-button v-if="isSubmitted && canReopen" appearance="neutral" variant="outlined" fit="small" label="Reopen" :disabled="isBusy" @click="openReopenDialog" />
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
                <input v-model="migratableFte" aria-label="Migratable FTE" aria-describedby="migratable-fte-hint" :aria-invalid="migratableFte !== '' && !validNumber(migratableFte, true)" type="number" min="0" max="99999999.9999" step="1" :disabled="!canEditMigratableFte || isBusy" @input="migratableFteConfirmed = false" /><span>FTE</span>
              </div>
              <p id="migratable-fte-hint" :class="{ 'migratable-fte-error': migratableFte !== '' && !validNumber(migratableFte, true) }">
                {{ migratableFte !== '' && !validNumber(migratableFte, true) ? 'Enter a whole number; decimals are not allowed.' : 'Enter a whole number.' }}
              </p>
              <label class="migratable-confirm"><input v-model="migratableFteConfirmed" type="checkbox" :disabled="!canEditMigratableFte || isBusy || !validNumber(migratableFte, true)" />I confirm this Migratable FTE</label>
              <p>{{ migratableFteConfirmed ? 'Manually confirmed · independent of JL totals' : 'Manual confirmation required' }} · Super Admin (Migration Manager) only · Suggested from Final agreement total: {{ formatNumber(finalTotal) }}</p>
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
        <div v-if="statement.reviewRequired" class="notice notice--info" role="alert">
          <mc-icon icon="mi-flag" size="18" />
          <span>Scope review required: Intake source data has changed. Reopen for revision, review the updated sources and resubmit Scope before Business Case financials or submission can proceed.</span>
        </div>
        <div v-if="isSubmitted" class="notice notice--info">
          <mc-icon icon="mi-shield" size="18" />
          <span>Submitted {{ formatDate(statement.submittedAt) }} by {{ statement.submittedBy }}. This statement is now read-only.</span>
        </div>
        <div v-else-if="pageLocked" class="notice notice--info">
          <mc-icon icon="mi-shield" size="18" /><span>The whole page is locked. Use Unlock at the top to edit project boundaries, FTE or attachments.</span>
        </div>
        <div v-else-if="canEditMigratableFte && !canEdit" class="notice notice--info">
          <mc-icon icon="mi-shield" size="18" /><span>You can enter and confirm Migratable FTE. Other Scope details are editable only by the locked GSC Leaders and Area POC assignments.</span>
        </div>
        <section
          v-if="submissionReminder"
          class="notice notice--info scope-submission-reminder"
          :class="{ 'scope-submission-reminder--complete': submissionReminder.complete }"
          aria-live="polite"
        >
          <mc-icon :icon="submissionReminder.complete ? 'mi-check' : 'mi-information'" size="18" />
          <div>
            <strong>{{ submissionReminder.title }}</strong>
            <ul>
              <li v-for="(message, index) in submissionReminder.messages" :key="index">{{ message }}</li>
            </ul>
          </div>
        </section>
        <div v-else-if="!canManage" class="notice notice--info">
          <mc-icon icon="mi-shield" size="18" /><span>Read-only view. Scope details are editable only by the locked GSC Leaders and Area POC assignments; Migratable FTE is editable only by the system-wide Super Admin (Migration Manager).</span>
        </div>
        <section class="agreement-card" aria-labelledby="agreement-title">
          <header class="section-heading">
            <div class="section-heading__main">
              <span class="section-icon"><mc-icon icon="mi-shield" size="22" /></span>
              <div><p class="eyebrow">Headcount agreement</p><h2 id="agreement-title">Define the final commitment</h2></div>
            </div>
            <span class="source-badge"><span /> Migratable and final FTE manually maintained</span>
          </header>
          <div class="agreement-intro">
            <p>Confirm all FTE values and Scope text, then use Lock at the top to secure the whole page.</p>
            <span>{{ evidenceCount }} file{{ evidenceCount === 1 ? '' : 's' }} attached</span>
          </div>
          <div class="table-scroll" tabindex="0" role="region" aria-label="Headcount agreement by job level">
            <table class="agreement-table">
              <thead>
                <tr>
                  <th scope="col">Job level</th>
                  <th scope="col">Migratable FTE <span>Manual whole numbers · total ≤ Intake ambition</span></th>
                  <th scope="col">Final agreement <span>Whole numbers · FTE</span></th>
                  <th scope="col">Variance <span>Final − agreed</span></th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="line in lines" :key="line.jobLevel" :class="{ 'agreement-row--locked': line.lockedAt }">
                  <th scope="row"><span class="job-level">{{ line.jobLevel }}</span></th>
                  <td>
                    <div class="agreement-input-wrap">
                      <input v-model="line.agreedFte" :aria-label="`${line.jobLevel} Migratable FTE`" :aria-invalid="line.agreedFte !== '' && (!validNumber(line.agreedFte, true) || agreedFteExceedsAmbition)" :disabled="!canEdit || isBusy || !!line.lockedAt" type="number" min="0" :max="maxAgreedFte(line)" step="1" placeholder="0" class="number-input" @focus="activeAgreedFteJobLevel = line.jobLevel" @input="activeAgreedFteJobLevel = line.jobLevel" @blur="clearActiveAgreedFteJobLevel(line.jobLevel)" />
                      <span v-if="activeAgreedFteJobLevel === line.jobLevel && agreedFteExceedsAmbition" class="agreement-inline-validation" role="alert">Total exceeds the Intake ambition of {{ formatNumber(ambition) }} FTE.</span>
                    </div>
                  </td>
                  <td>
                    <div class="agreement-input-wrap">
                      <input v-model="line.finalFte" :aria-label="`${line.jobLevel} final FTE`" :disabled="!canEdit || isBusy || !!line.lockedAt" type="number" min="0" max="99999999" step="1" placeholder="0" class="number-input number-input--final" @focus="activeFinalFteJobLevel = line.jobLevel" @input="handleFinalFteInput(line, $event)" @blur="clearActiveFinalFteJobLevel(line.jobLevel)" />
                      <span v-if="activeFinalFteJobLevel === line.jobLevel && finalTotalExceedsMigratableFte" class="agreement-inline-validation" role="alert">Final agreement total exceeds confirmed Migratable FTE of {{ formatNumber(migratableFte) }} FTE. Uncheck “I confirm this Migratable FTE” to increase it.</span>
                    </div>
                  </td>
                  <td><span class="variance" :class="{ 'variance--negative': variance(line) < 0, 'variance--positive': variance(line) > 0 }">{{ varianceText(line) }}</span></td>
                </tr>
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row">Total FTE</th>
                  <td>{{ totalDisplay('agreedFte') }}</td>
                  <td>{{ totalDisplay('finalFte') }}</td>
                  <td><span class="variance" :class="{ 'variance--negative': totalVariance < 0 }">{{ totalVariance === null ? '—' : signedNumber(totalVariance) }}</span></td>
                </tr>
              </tfoot>
            </table>
          </div>
          <p v-if="agreedFteHasFraction" class="agreement-validation" role="alert">Each Migratable FTE value must be a non-negative whole number.</p>
          <p v-else-if="agreedFteExceedsAmbition && !activeAgreedFteJobLevel" class="agreement-validation" role="alert">The Migratable FTE total cannot exceed the Intake ambition of {{ formatNumber(ambition) }} FTE.</p>
          <p v-if="finalTotalExceedsMigratableFte && !activeFinalFteJobLevel" class="agreement-validation" role="alert">Final agreement total exceeds confirmed Migratable FTE of {{ formatNumber(migratableFte) }} FTE. Uncheck “I confirm this Migratable FTE” to increase it.</p>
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
          <p v-if="aboveAgreed" class="agreement-warning">Final FTE exceeds the agreed figure for {{ aboveAgreed }}. Review the variance before submitting.</p>
        </section>

        <div class="details-grid">
          <section class="detail-card exception-card" aria-labelledby="exceptions-title">
            <header class="detail-heading">
              <div><p class="eyebrow">Scope reconciliation</p><h2 id="exceptions-title">Exceptions to migration</h2></div>
              <span class="count-badge">{{ formatNumber(exceptionTotal) }} <small>FTE</small></span>
            </header>
            <div class="exception-overview">
              <span><strong>{{ exceptionGroups.length }}</strong> L2/L3 groups in scope</span>
              <span class="exception-overview__separator" aria-hidden="true">·</span>
              <span><strong>{{ exceptionTaskCount }}</strong> distinct tasks</span>
              <small>All saved Opportunity Assessment rows (all Catalogue groups) · Migratable to GSC = No</small>
            </div>
            <div class="exception-layout">
              <div class="table-scroll" tabindex="0" role="region" aria-label="Exceptions to migration by L2 and L3">
                <table class="exception-table">
                  <colgroup><col class="exception-column--l2" /><col class="exception-column--l3" /><col class="exception-column--tasks" /><col class="exception-column--fte" /></colgroup>
                  <thead>
                    <tr><th scope="col">L2</th><th scope="col">L3</th><th scope="col">Tasks</th><th scope="col">Exception FTE</th></tr>
                  </thead>
                  <tbody>
                    <tr v-for="group in exceptionGroups" :key="`${group.l2}::${group.l3}`">
                      <td>{{ group.l2 || '—' }}</td>
                      <td class="exception-l3">{{ group.l3 || '—' }}</td>
                      <td>{{ group.tasks }}</td>
                      <td><span :class="{ 'exception-fte': Number(group.exceptionFte) > 0 }">{{ Number(group.exceptionFte) > 0 ? formatNumber(Number(group.exceptionFte)) : '—' }}</span></td>
                    </tr>
                    <tr v-if="!exceptionGroups.length"><td colspan="4" class="exception-empty">No Opportunity Assessment tasks are marked No.</td></tr>
                  </tbody>
                  <tfoot v-if="exceptionGroups.length">
                    <tr>
                      <th scope="row" colspan="2">Total</th>
                      <td>{{ exceptionTaskCount }}</td>
                      <td><span :class="{ 'exception-fte': exceptionTotal > 0 }">{{ exceptionTotal > 0 ? formatNumber(exceptionTotal) : '—' }}</span></td>
                    </tr>
                  </tfoot>
                </table>
              </div>
              <aside class="exception-reasons" aria-label="Exceptions">
                <h3>Exceptions</h3>
                <div v-if="exceptionReasons.length" class="exception-bubbles">
                  <span
                    v-for="reason in exceptionReasons"
                    :key="reason.label"
                    class="exception-bubble"
                    :style="{ '--bubble-size': `${reason.bubbleSize}px` }"
                    :aria-label="`${reason.label}: ${reason.groupCount} L2/L3 ${reason.groupCount === 1 ? 'group' : 'groups'}`"
                    :title="`${reason.label} · ${reason.groupCount} L2/L3 ${reason.groupCount === 1 ? 'group' : 'groups'}`"
                  >
                    <span>{{ reason.label }}</span>
                    <small>{{ reason.groupCount }}</small>
                  </span>
                </div>
                <p v-else class="exception-reasons__empty">No exception reasons recorded.</p>
              </aside>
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

          <section class="detail-card narrative-card" aria-labelledby="narrative-title">
            <header class="detail-heading">
              <div><p class="eyebrow">Project boundaries</p><h2 id="narrative-title">High-level scope statement</h2></div>
              <span class="required-label">{{ statement.reviewRequired ? 'Review required' : isSubmitted ? 'Submitted' : 'Required' }}</span>
            </header>
            <p id="scope-help" class="section-description">Define the activities, locations and responsibilities included in this migration, and what remains out of scope.</p>
            <label for="scope-narrative" class="sr-only">High-level scope statement</label>
            <textarea id="scope-narrative" v-model="scopeText" :disabled="!canEdit || isBusy" maxlength="2000" aria-describedby="scope-help scope-character-count" placeholder="Describe the migration scope, including key activities, receiving locations and exclusions..." />
            <div class="narrative-footer">
              <span><mc-icon :icon="scopeText.trim() ? 'mi-check' : 'mi-file'" size="14" />{{ scopeText.trim() ? 'Scope statement provided' : 'Required before submission' }}</span>
              <span id="scope-character-count">{{ scopeText.length.toLocaleString() }} / 2,000</span>
            </div>
          </section>
        </div>

        <section class="detail-card scope-boundaries" aria-labelledby="scope-plan-title">
          <header class="detail-heading"><div><p class="eyebrow">Source record for Business Case and Charter</p><h2 id="scope-plan-title">Project boundaries</h2></div></header>
          <div class="scope-boundary-fields">
            <label>Out of scope<textarea v-model="outOfScope" :disabled="!canEdit || isBusy" rows="3" /></label>
            <label>Assumptions<textarea v-model="assumptions" :disabled="!canEdit || isBusy" rows="3" /></label>
          </div>
        </section>

        <footer class="readiness-bar">
          <div class="readiness-copy">
            <span class="readiness-icon" :class="{ 'readiness-icon--complete': !statement.reviewRequired && (ready || isSubmitted) }"><mc-icon :icon="!statement.reviewRequired && (ready || isSubmitted) ? 'mi-check' : 'mi-shield'" size="22" /></span>
            <div>
              <strong>{{ statement.reviewRequired ? 'Scope review required' : isSubmitted ? 'Scope commitment secured' : ready ? 'Ready to submit' : 'Build your scope commitment' }}</strong>
              <p>{{ statement.reviewRequired ? 'Review changed Intake sources and resubmit Scope to restore Business Case readiness.' : isSubmitted ? 'Final project FTE is recorded. This statement is frozen.' : 'Confirm Migratable FTE, complete Scope text and all FTE values, then lock the whole page to submit.' }}</p>
            </div>
          </div>
          <div class="readiness-steps" aria-label="Submission requirements">
            <span :class="{ 'readiness-step--done': migratableFteConfirmed }"><span>{{ migratableFteConfirmed ? '✓' : '○' }}</span>Migratable FTE</span>
            <span v-for="line in lines" :key="line.jobLevel" :class="{ 'readiness-step--done': line.lockedAt }"><span>{{ line.lockedAt ? '✓' : '○' }}</span>{{ line.jobLevel }}</span>
            <span :class="{ 'readiness-step--done': scopeText.trim() }"><span>{{ scopeText.trim() ? '✓' : '○' }}</span>Scope text</span>
          </div>
        </footer>
        <mc-dialog :open="reopenDialogOpen" heading="Reopen Scope for revision" dimension="small" showclosebutton @closing="closeReopenDialog">
          <p>Enter a reason to reopen this submitted Scope as a draft. Existing locks and attachments are preserved. You will need to Unlock the page before editing.</p>
          <label class="scope-reopen-dialog__field">
            <span>Revision reason <span aria-hidden="true">*</span></span>
            <textarea v-model="revisionReason" :disabled="isBusy" maxlength="2000" rows="4" required />
          </label>
          <p v-if="reopenError" class="scope-reopen-dialog__error" role="alert">{{ reopenError }}</p>
          <div class="scope-reopen-dialog__actions">
            <mc-button type="button" appearance="neutral" variant="outlined" label="Cancel" :disabled="isBusy" @click="closeReopenDialog" />
            <mc-button type="button" appearance="primary" label="Reopen" :disabled="!canReopen || isBusy || !revisionReason.trim()" :loading="busy === 'revise'" @click="reopenScope" />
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
import PermissionsRulesHelp from '../components/PermissionsRulesHelp.vue'
import { useUnsavedChanges } from '../composables/useUnsavedChanges.js'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-icon'
import '@maersk-global/mds-components-core/mc-dialog'

const route = useRoute()
const projectId = computed(() => String(route.params.id))
const backTo = computed(() => `/toll-gates?project=${projectId.value}`)
const statement = ref(null)
const lines = ref([])
const scopeText = ref('')
const migratableFte = ref('')
const migratableFteConfirmed = ref(false)
const activeAgreedFteJobLevel = ref('')
const activeFinalFteJobLevel = ref('')
const outOfScope = ref('')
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
const isSubmitted = computed(() => statement.value?.status === 'submitted')
const canManage = computed(() => Boolean(statement.value?.canEdit) && !isSubmitted.value)
const canReopen = computed(() => Boolean(statement.value?.canReopen) && isSubmitted.value)
const pageLocked = computed(() => Boolean(statement.value?.pageLocked))
const canEdit = computed(() => canManage.value && !pageLocked.value)
const canEditMigratableFte = computed(() => Boolean(statement.value?.canEditMigratableFte) && !isSubmitted.value && !pageLocked.value)
const canSave = computed(() => canEdit.value || canEditMigratableFte.value)
const ambition = computed(() => Number(statement.value?.ambitionFte || 0))
const opportunityAssessmentFte = computed(() => {
  const value = statement.value?.opportunityAssessmentFte
  if (value === null || value === undefined || value === '') return null
  const number = Number(value)
  return Number.isFinite(number) ? number : null
})
const exceptionGroups = computed(() => statement.value?.exceptionGroups || [])
const exceptionTaskCount = computed(() => exceptionGroups.value.reduce((sum, group) => sum + Number(group.tasks || 0), 0))
const exceptionReasons = computed(() => {
  const reasonGroups = new Map()
  for (const group of exceptionGroups.value) {
    for (const label of String(group.exceptions || '').split(',').map((item) => item.trim()).filter(Boolean)) {
      const key = label.toLowerCase()
      const reason = reasonGroups.get(key) || { label, groupCount: 0 }
      reason.groupCount += 1
      reasonGroups.set(key, reason)
    }
  }
  return [...reasonGroups.values()]
    .map((reason) => ({ ...reason, bubbleSize: Math.min(104, 64 + (reason.groupCount - 1) * 10) }))
    .sort((left, right) => right.groupCount - left.groupCount || left.label.localeCompare(right.label))
})
const lockedCount = computed(() => lines.value.filter((line) => line.lockedAt).length)
const lockedTotal = computed(() => lines.value.filter((line) => line.lockedAt).reduce((sum, line) => sum + Number(line.finalFte), 0))
const attachments = computed(() => statement.value?.attachments || [])
const evidenceCount = computed(() => attachments.value.length)
const agreedTotal = computed(() => sumField('agreedFte'))
const agreedFteHasFraction = computed(() => lines.value.some((line) => line.agreedFte !== '' && !validNumber(line.agreedFte, true)))
const agreedFteExceedsAmbition = computed(() => agreedTotal.value > ambition.value)
const agreedFteWithinAmbition = computed(() => !agreedFteHasFraction.value && !agreedFteExceedsAmbition.value)
const exceptionTotal = computed(() => exceptionGroups.value.reduce((sum, group) => sum + Number(group.exceptionFte || 0), 0))
const finalTotal = computed(() => sumField('finalFte'))
const finalTotalExceedsMigratableFte = computed(() => migratableFteConfirmed.value &&
  validNumber(migratableFte.value, true) && finalTotal.value > Number(migratableFte.value))
const allFinalEntered = computed(() => completeField('finalFte'))
const coverage = computed(() => allFinalEntered.value && ambition.value > 0 ? Math.round(finalTotal.value / ambition.value * 100) : null)
const totalVariance = computed(() => completeField('agreedFte') && allFinalEntered.value ? finalTotal.value - agreedTotal.value : null)
const reconciliationGap = computed(() => validNumber(migratableFte.value, true) ? Number(migratableFte.value) + exceptionTotal.value - ambition.value : null)
const reconciled = computed(() => reconciliationGap.value !== null && Math.abs(reconciliationGap.value) < 0.00005)
const ready = computed(() => lockedCount.value === 4 && Boolean(scopeText.value.trim()) &&
  validNumber(migratableFte.value, true) && migratableFteConfirmed.value)
const statusKey = computed(() => statement.value?.reviewRequired ? 'draft' : isSubmitted.value ? 'submitted' : ready.value ? 'ready' : 'draft')
const statusLabel = computed(() => statement.value?.reviewRequired ? 'Review required' : isSubmitted.value ? 'Submitted' : ready.value ? 'Ready to submit' : 'Draft')
const aboveAgreed = computed(() => lines.value.filter((line) => variance(line) > 0).map((line) => line.jobLevel).join(', '))
const dirty = computed(() => Boolean(statement.value) && (snapshot() !== savedSnapshot.value || !!revisionReason.value.trim()))
const submissionReminder = computed(() => {
  if (!statement.value) return null
  if (isSubmitted.value) {
    return statement.value.reviewRequired
      ? {
          title: 'Scope review is needed',
          messages: ['Enter a revision reason, reopen Scope, review the changed Intake data, then save, lock and resubmit.']
        }
      : {
          title: 'Scope is submitted',
          complete: true,
          messages: ['The Scope Statement is secured. Continue to the Business Case for the next project step.']
        }
  }
  if (isBusy.value) {
    return { title: 'Update in progress', messages: ['Wait for the current save to finish before continuing.'] }
  }
  if (!canManage.value) {
    return {
      title: 'Scope submission needs an assigned editor',
      messages: [
        canEditMigratableFte.value
          ? 'You can enter and confirm Migratable FTE, but only assigned GSC Leaders or the Area POC can complete and submit Scope.'
          : 'Ask an assigned GSC Leader or the Area POC to complete and submit this Scope Statement.'
      ]
    }
  }

  const messages = []
  if (migratableFte.value !== '' && !validNumber(migratableFte.value, true)) {
    messages.push('Migratable FTE must be a whole number; decimals are not accepted.')
  } else if (!validNumber(migratableFte.value, true)) {
    messages.push('A Super Admin must enter a valid Migratable FTE.')
  } else if (!migratableFteConfirmed.value) {
    messages.push('A Super Admin must confirm the Migratable FTE.')
  }

  if (!scopeText.value.trim()) messages.push('Complete the high-level Scope Statement.')

  const incompleteLevels = lines.value
    .filter((line) =>
      !validNumber(line.agreedFte) ||
      !validNumber(line.finalFte, true)
    )
    .map((line) => line.jobLevel)
  if (incompleteLevels.length) {
    messages.push(`Complete agreed and whole-number final FTE for ${incompleteLevels.join(', ')}.`)
  }

  if (!pageLocked.value && canLockPage.value) {
    messages.push('Select Lock at the top to lock the whole page before submitting.')
  } else if (pageLocked.value && lockedCount.value !== 4) {
    messages.push('Unlock the page, complete all four job levels, then lock it again.')
  }

  if (!messages.length) {
    return ready.value
      ? { title: 'Ready to submit', complete: true, messages: ['All submission requirements are met. Select Submit statement.'] }
      : { title: 'Scope is being prepared', messages: ['Complete the submission requirements shown below.'] }
  }
  return { title: 'Next steps before submitting Scope', messages }
})
useUnsavedChanges(dirty, computed(() => isBusy.value || loading.value))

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

function maxAgreedFte(line) {
  const otherTotal = lines.value.reduce((sum, item) => item === line || !validNumber(item.agreedFte) ? sum : sum + Number(item.agreedFte), 0)
  return Math.max(0, Math.floor(ambition.value - otherTotal))
}

function clearActiveAgreedFteJobLevel(jobLevel) {
  if (activeAgreedFteJobLevel.value === jobLevel) activeAgreedFteJobLevel.value = ''
}

function handleFinalFteInput(line, event) {
  activeFinalFteJobLevel.value = line.jobLevel
  if (migratableFteConfirmed.value) return

  const inputValue = event.target.value
  const total = lines.value.reduce((sum, item) => {
    const value = item === line ? inputValue : item.finalFte
    return sum + (validNumber(value, true) ? Number(value) : 0)
  }, 0)
  migratableFte.value = String(total)
}

function clearActiveFinalFteJobLevel(jobLevel) {
  if (activeFinalFteJobLevel.value === jobLevel) activeFinalFteJobLevel.value = ''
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

const canLockPage = computed(() => completeField('agreedFte') && agreedFteWithinAmbition.value &&
  allFinalEntered.value && Boolean(scopeText.value.trim()) &&
  validNumber(migratableFte.value, true) && migratableFteConfirmed.value)

function formatDate(value) {
  return value ? new Date(value).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' }) : ''
}

function snapshot() {
  return JSON.stringify({ text: scopeText.value, migratableFte: migratableFte.value, migratableFteConfirmed: migratableFteConfirmed.value, outOfScope: outOfScope.value, assumptions: assumptions.value, lines: lines.value.map((line) => [line.jobLevel, line.agreedFte, line.finalFte]) })
}

function applyResponse(data) {
  statement.value = data
  scopeText.value = data.scopeText
  outOfScope.value = data.outOfScope ?? ''
  assumptions.value = data.assumptions ?? ''
  lines.value = data.lines.map((line) => ({
    ...line,
    agreedFte: line.agreedFte === null ? '' : Number(line.agreedFte),
    notAgreedFte: line.notAgreedFte === null ? '' : Number(line.notAgreedFte),
    finalFte: line.finalFte === null ? '' : line.finalFte
  }))
  migratableFte.value = data.migratableFte != null
    ? String(Number(data.migratableFte))
    : String(sumField('finalFte'))
  migratableFteConfirmed.value = Boolean(data.migratableFteConfirmed)
  savedSnapshot.value = snapshot()
}

function errorMessage(caught, fallback) {
  return caught?.response?.data?.error || caught?.response?.data?.detail || fallback
}

async function reopenScope() {
  if (!canReopen.value || isBusy.value || !revisionReason.value.trim()) return
  busy.value = 'revise'
  error.value = ''
  reopenError.value = ''
  success.value = ''
  try {
    const { data } = await axios.post(`/api/migration-dashboard/projects/${projectId.value}/scope-statement/save/`, {
      action: 'revise', revision: statement.value.revision, reason: revisionReason.value.trim()
    })
    applyResponse(data)
    reopenDialogOpen.value = false
    revisionReason.value = ''
    success.value = 'Scope reopened as a draft. Use Unlock at the top to edit the page. Attachments are preserved.'
  } catch (caught) {
    reopenError.value = errorMessage(caught, 'Unable to reopen Scope. Your reason is retained; reload if another editor has changed the record.')
    error.value = reopenError.value
  } finally {
    busy.value = ''
  }
}

function openReopenDialog() {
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
  } catch (caught) {
    if (id === projectId.value) error.value = errorMessage(caught, 'Unable to load Scope Statement. Please try again.')
  } finally {
    if (id === projectId.value) loading.value = false
  }
}

async function persist(action, extra = {}) {
  if (action === 'lock' || action === 'unlock' || action === 'submit') {
    const { data } = await axios.post(`/api/migration-dashboard/projects/${projectId.value}/scope-statement/save/`, {
      action, revision: statement.value.revision
    })
    applyResponse(data)
    return true
  }
  if (migratableFte.value !== '' && !validNumber(migratableFte.value, true)) {
    error.value = 'Migratable FTE must be a non-negative whole number.'
    return false
  }
  const editableLines = canEdit.value ? lines.value.filter((line) => !line.lockedAt) : []
  if (canEdit.value && editableLines.some((line) => ['agreedFte', 'finalFte'].some((key) =>
    line[key] !== '' && !validNumber(line[key], key === 'finalFte' || key === 'agreedFte')
  ))) {
    error.value = 'Enter non-negative FTE values. Migratable FTE and Final agreement must be whole numbers.'
    return false
  }
  if (canEdit.value && !agreedFteWithinAmbition.value) {
    error.value = agreedFteHasFraction.value
      ? 'Each Migratable FTE value must be a non-negative whole number.'
      : `The Migratable FTE total cannot exceed the Intake ambition of ${formatNumber(ambition.value)} FTE.`
    return false
  }
  const payload = {
    action,
    revision: statement.value.revision,
    ...extra,
  }
  if (canEditMigratableFte.value) {
    payload.migratableFte = migratableFte.value === '' ? null : migratableFte.value
    payload.migratableFteConfirmed = migratableFteConfirmed.value
  }
  if (canEdit.value) {
    Object.assign(payload, {
      scopeText: scopeText.value,
      outOfScope: outOfScope.value,
      assumptions: assumptions.value,
      lines: editableLines.map((line) => ({
        jobLevel: line.jobLevel,
        agreedFte: line.agreedFte === '' ? null : line.agreedFte,
        finalFte: line.finalFte === '' ? null : line.finalFte
      })),
    })
  }
  const { data } = await axios.post(`/api/migration-dashboard/projects/${projectId.value}/scope-statement/save/`, payload)
  applyResponse(data)
  return true
}

async function saveData(action, extra = {}) {
  if ((action === 'save' ? !canSave.value : !canManage.value) || isBusy.value) return
  busy.value = action
  error.value = ''
  success.value = ''
  try {
    if (await persist(action, extra)) {
      success.value = action === 'submit' ? 'Scope Statement submitted. The final agreement has been recorded.' :
        action === 'lock' ? 'The whole Scope Statement is locked.' :
          action === 'unlock' ? 'The whole Scope Statement is open for editing.' : 'Draft saved successfully.'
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
    const { data } = await axios.post(`/api/migration-dashboard/projects/${projectId.value}/scope-statement/attachments/`, form)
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
  } catch {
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
  --scope-muted: #6f8292;
  --scope-line: #e4ebf0;
  --scope-teal: #0e8a7d;
  color: var(--scope-navy);
}
.scope-page mc-icon { color: inherit; }
.scope-page :deep(.page-content) { padding: 28px 32px 64px; }
.scope-workspace { width: 100%; max-width: none; margin: 0; }
.scope-hero { border: 1px solid var(--scope-line); background: #f1f5f8; border-radius: 16px; padding: 28px; margin-bottom: 26px; }
.scope-hero__top { display: flex; justify-content: space-between; align-items: flex-start; gap: 24px; }
.eyebrow { color: #658195; font-size: 10px; font-weight: 700; letter-spacing: .13em; text-transform: uppercase; margin: 0 0 8px; }
.scope-heading > .eyebrow { display: flex; align-items: center; gap: 10px; color: #278bac; }
.eyebrow > span { width: 3px; height: 3px; background: #8eacbd; border-radius: 50%; }
.scope-heading__title { display: flex; align-items: center; flex-wrap: wrap; gap: 18px; }
h1 { font-family: 'Maersk Headline', 'Maersk Text', sans-serif; font-size: clamp(30px, 3vw, 44px); font-weight: 700; letter-spacing: -.045em; line-height: 1.1; margin: 0; }
.scope-description { margin: 12px 0 0; font-size: 13px; line-height: 1.7; color: var(--scope-muted); }
.hero-actions { display: flex; flex-direction: column; align-items: flex-end; gap: 13px; padding-top: 8px; flex-shrink: 0; }
.hero-actions__buttons { display: flex; gap: 10px; }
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
.project-id { font-size: 10px; font-weight: 600; color: #526f83; border: 1px solid #d9e3eb; padding: 5px 8px; border-radius: 5px; background: #fff9; overflow-wrap: anywhere; }
.project-owner { text-align: right; font-size: 11px; color: #526f83; overflow-wrap: anywhere; }
.metrics-grid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 12px; }
.metric-card { background: white; border: 1px solid var(--scope-line); border-radius: 10px; padding: 16px 18px; box-shadow: 0 2px 3px #10314f03; }
.metric-card__top { display: flex; align-items: center; justify-content: space-between; gap: 8px; color: #8093a3; }
.metric-card__top > span { color: #677d8e; font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: .07em; }
.metric-card__value { margin-top: 15px; font-size: clamp(25px, 2.3vw, 34px); font-weight: 700; line-height: 1.15; letter-spacing: -.035em; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.metric-card__value > span { font-size: 10px; color: #8595a1; margin-left: 7px; font-weight: 400; letter-spacing: 0; }
.metric-card__manual { display: flex; align-items: center; }
.metric-card__manual input { min-width: 0; width: 100%; padding: 3px 8px; border: 1px solid #c8dce7; border-radius: 6px; background: #fff; color: inherit; font: inherit; font-variant-numeric: tabular-nums; }
.metric-card__manual input:focus { outline: 2px solid #42b0d5; outline-offset: 2px; }
.metric-card__manual input:disabled { background: #f4f7f9; color: #6c8090; }
.metric-card .migratable-fte-error { color: #ab4545; font-weight: 600; }
.migratable-confirm { display: flex; align-items: flex-start; gap: 6px; margin-top: 12px; font-size: 11px; line-height: 1.5; color: #526c80; }
.migratable-confirm input { margin: 2px 0 0; flex-shrink: 0; accent-color: #227fa4; }
.metric-card p { margin: 8px 0 0; color: var(--scope-muted); font-size: 11px; line-height: 1.6; }
.metric-card--teal { border-color: #b7dcd5; background: #f9fdfb; }
.metric-card--teal .metric-card__value, .metric-card--teal mc-icon { color: var(--scope-teal); }
.agreement-card, .detail-card { background: #fff; border: 1px solid var(--scope-line); border-radius: 12px; box-shadow: 0 3px 12px #10314f04; overflow: hidden; }
.section-heading { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 22px 24px; border-bottom: 1px solid #edf1f4; }
.section-heading__main { display: flex; align-items: center; gap: 13px; }
.section-icon { display: flex; align-items: center; justify-content: center; background: #e8eff4; color: var(--scope-navy); width: 42px; height: 42px; border-radius: 10px; flex-shrink: 0; }
.section-heading .eyebrow { margin-bottom: 5px; font-size: 9px; }
h2 { margin: 0; font-size: 17px; line-height: 1.35; letter-spacing: -.02em; font-weight: 600; }
.source-badge { display: inline-flex; align-items: center; gap: 6px; border: 1px solid #dfe7ed; border-radius: 5px; color: #6b7f90; padding: 6px 9px; font-size: 10px; white-space: nowrap; }
.source-badge > span { width: 5px; height: 5px; border-radius: 50%; background: #9badba; }
.agreement-intro { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 16px 24px; color: var(--scope-muted); font-size: 12px; }
.agreement-intro p { margin: 0; line-height: 1.6; }
.agreement-intro > span { white-space: nowrap; font-size: 10px; }
.table-scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; text-align: left; }
.agreement-table { min-width: 540px; }
.agreement-table thead { background: #f4f7fa; border-top: 1px solid #edf1f4; border-bottom: 1px solid var(--scope-line); }
.agreement-table thead th { padding: 13px 18px; font-size: 11px; color: #526c80; font-weight: 600; white-space: nowrap; }
.agreement-table thead th > span { display: block; font-size: 10px; font-weight: 400; color: #8796a3; margin-top: 4px; }
.agreement-table thead th:first-child, .agreement-table tbody th, .agreement-table tfoot th { padding-left: 24px; }
.agreement-table tbody th, .agreement-table tbody td { border-bottom: 1px solid #edf1f4; padding: 12px 18px; vertical-align: middle; }
.agreement-table tbody th { width: 145px; }
.job-level { display: block; font-weight: 600; font-size: 13px; white-space: nowrap; }
.number-input { box-sizing: border-box; width: 104px; max-width: 100%; height: 36px; border: 1px solid #dce5ec; border-radius: 6px; padding: 6px 10px; background: #fff; font-family: inherit; font-size: 12px; color: var(--scope-navy); font-variant-numeric: tabular-nums; transition: border-color .15s, box-shadow .15s; }
.number-input--final { font-weight: 600; background: #fbfdff; }
.number-input::placeholder { color: #afbbc5; }
.number-input:disabled { background: #f4f7f9; border-color: #e9eef2; color: #6c8090; opacity: 1; }
.number-input:focus, textarea:focus { outline: none; border-color: #46a8cf; box-shadow: 0 0 0 3px #42b0d517; }
.variance { font-size: 12px; font-weight: 600; font-variant-numeric: tabular-nums; color: #7a8e9d; }
.variance--negative { color: #bb5757; }
.variance--positive { color: #287cab; }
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
.lock-button:disabled { color: #98a8b4; border-color: #e6edf2; cursor: not-allowed; }
.text-action { color: #247da3; background: none; border: 0; padding: 0; font-family: inherit; font-size: 11px; font-weight: 600; text-decoration: none; cursor: pointer; }
.text-action:hover { text-decoration: underline; }
.text-action--muted { color: #738b9c; }
.action-heading, .row-action { text-align: right; padding-right: 24px !important; }
.agreement-table tfoot { background: #f3f7fa; }
.agreement-table tfoot th, .agreement-table tfoot td { padding: 15px 18px; font-size: 11px; font-weight: 600; color: #3a5b74; font-variant-numeric: tabular-nums; }
.agreement-table tfoot td:nth-child(5), .agreement-table tfoot td:nth-child(6) { color: #72899b; font-size: 10px; }
.agreement-note { display: flex; align-items: flex-start; gap: 8px; padding: 14px 24px; font-size: 11px; color: #8092a0; line-height: 1.7; }
.agreement-note mc-icon { flex-shrink: 0; margin-top: 1px; }
.agreement-warning { margin: 0; padding: 10px 24px; border-top: 1px solid #f2e7cf; background: #fffbf2; color: #99752f; font-size: 11px; }
.details-grid { display: grid; grid-template-columns: minmax(0, .85fr) minmax(0, 1.15fr); gap: 20px; margin-top: 22px; }
.detail-card { padding: 24px; }
.exception-card, .narrative-card { grid-column: 1 / -1; }
.detail-heading { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.detail-heading .eyebrow { margin-bottom: 6px; font-size: 9px; }
.section-description { color: var(--scope-muted); font-size: 12px; line-height: 1.7; margin: 12px 0 18px; }
.count-badge { padding: 7px 10px; background: #f1f5f8; border: 1px solid #e8eef3; border-radius: 7px; font-size: 17px; font-weight: 600; white-space: nowrap; }
.count-badge small { color: #8797a2; font-size: 9px; font-weight: 400; margin-left: 2px; }
.exception-overview { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin: 12px 0; color: #42586b; font-size: 11px; }
.exception-overview strong { color: #173a53; font-size: 14px; }
.exception-overview__separator { color: #a7b3bd; }
.exception-overview small { margin-left: auto; color: #8293a1; font-size: 10px; }
.exception-layout { display: grid; grid-template-columns: minmax(0, 1.5fr) minmax(220px, .7fr); align-items: stretch; gap: 14px; }
.exception-card .table-scroll { max-height: 210px; overflow: auto; overscroll-behavior: contain; }
.exception-table { width: 100%; min-width: 520px; table-layout: fixed; border-collapse: separate; border-spacing: 0; }
.exception-column--l2 { width: 34%; }
.exception-column--l3 { width: 34%; }
.exception-column--tasks { width: 12%; }
.exception-column--fte { width: 20%; }
.exception-table thead th { position: sticky; top: 0; z-index: 1; background: #f2f5f8; color: #64788a; font-size: 9px; font-weight: 700; letter-spacing: .04em; padding: 9px 10px; text-align: left; text-transform: uppercase; }
.exception-table thead th:first-child { border-radius: 7px 0 0 7px; }
.exception-table thead th:last-child { border-radius: 0 7px 7px 0; }
.exception-table tbody td, .exception-table tfoot th, .exception-table tfoot td { padding: 8px 10px; border-bottom: 1px solid #e9eef2; color: #33495b; font-size: 11px; text-align: left; vertical-align: middle; overflow-wrap: anywhere; }
.exception-table tbody tr:hover { background: #fafcfd; }
.exception-table .exception-l3 { color: #183c56; font-weight: 650; }
.exception-table th:nth-child(3), .exception-table td:nth-child(3) { text-align: center; font-variant-numeric: tabular-nums; }
.exception-table th:nth-child(4), .exception-table td:nth-child(4) { text-align: right; font-variant-numeric: tabular-nums; }
.exception-table tfoot th, .exception-table tfoot td { background: #f2f5f8; border-bottom: 0; color: #173a53; font-weight: 700; }
.exception-table tfoot th:first-child { border-radius: 0 0 0 7px; text-align: left; }
.exception-table tfoot td:last-child { border-radius: 0 0 7px 0; }
.exception-table .exception-fte { color: #bd3227; font-weight: 700; }
.exception-empty { color: #8493a0 !important; padding: 18px 10px !important; text-align: center !important; }
.exception-reasons { min-width: 0; padding: 12px; border: 1px solid #e8eef3; border-radius: 8px; background: #f8fafc; }
.exception-reasons h3 { margin: 0; color: #526c80; font-size: 10px; font-weight: 700; letter-spacing: .05em; text-transform: uppercase; }
.exception-bubbles { display: flex; min-height: 132px; align-items: center; justify-content: center; flex-wrap: wrap; gap: 8px; padding-top: 6px; }
.exception-bubble { display: flex; width: var(--bubble-size); height: var(--bubble-size); box-sizing: border-box; flex: 0 0 var(--bubble-size); align-items: center; justify-content: center; flex-direction: column; gap: 3px; padding: 8px; border: 1px solid #bed8e8; border-radius: 50%; background: #e7f2f8; color: #245572; text-align: center; font-size: 9px; font-weight: 600; line-height: 1.2; overflow-wrap: anywhere; }
.exception-bubble:nth-child(3n + 2) { border-color: #f1d6b7; background: #fff2df; color: #8a5a20; }
.exception-bubble:nth-child(3n) { border-color: #efd0cf; background: #fff0ef; color: #9c3e38; }
.exception-bubble small { font-size: 9px; font-variant-numeric: tabular-nums; opacity: .75; }
.exception-reasons__empty { margin: 14px 0 4px; color: #8493a0; font-size: 10px; line-height: 1.5; }
.reconciliation { display: flex; align-items: center; gap: 10px; background: #f5f8fa; border: 1px solid #e7edf2; border-radius: 7px; padding: 12px; margin-top: 16px; color: #6b8395; }
.reconciliation strong { display: block; font-size: 11px; font-weight: 600; }
.reconciliation span { display: block; font-size: 10px; line-height: 1.6; margin-top: 4px; }
.reconciliation--balanced { background: #f1f9f6; border-color: #dcefe7; color: #278571; }
.reconciliation--gap { background: #fffbf2; border-color: #f3e8d1; color: #9a7836; }
.oa-link { display: inline-flex; align-items: center; gap: 8px; margin-top: 17px; font-size: 10px; }
.required-label { color: #8093a3; border: 1px solid #e0e8ef; padding: 5px 9px; border-radius: 5px; font-size: 9px; }
.narrative-card { display: flex; flex-direction: column; }
textarea { box-sizing: border-box; resize: vertical; width: 100%; flex: 1; min-height: 210px; border: 1px solid #dce5ec; border-radius: 8px; padding: 16px; color: var(--scope-navy); background: #fcfdfe; font-family: inherit; font-size: 13px; line-height: 1.9; transition: border-color .15s, box-shadow .15s; }
textarea::placeholder { color: #9aaab6; }
textarea:disabled { background: #f7f9fa; opacity: 1; color: #587083; }
.narrative-footer { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; padding-top: 11px; color: #8b9ba7; font-size: 10px; }
.narrative-footer > span:first-child { display: inline-flex; align-items: center; gap: 6px; }
.readiness-bar { display: flex; align-items: center; justify-content: space-between; gap: 24px; margin-top: 22px; padding: 19px 22px; background: #f7f9fb; border: 1px solid var(--scope-line); border-radius: 10px; }
.readiness-copy { display: flex; align-items: center; gap: 13px; }
.readiness-icon { display: flex; align-items: center; justify-content: center; width: 38px; height: 38px; border-radius: 9px; background: #e8eff4; color: #6b8aa0; flex-shrink: 0; }
.readiness-icon--complete { background: #e5f3ed; color: var(--scope-teal); }
.readiness-copy strong { display: block; font-size: 12px; font-weight: 600; }
.readiness-copy p { margin: 5px 0 0; font-size: 10px; color: #7f929f; line-height: 1.6; }
.readiness-steps { display: flex; gap: 20px; flex-wrap: wrap; flex-shrink: 0; }
.readiness-steps > span { display: inline-flex; align-items: center; gap: 6px; color: #8a9ba8; font-size: 10px; }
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
.state-panel { text-align: center; padding: 90px 24px; border: 1px solid var(--scope-line); border-radius: 14px; background: #f7f9fb; color: var(--scope-muted); }
.state-panel h1 { font-size: 24px; color: var(--scope-navy); margin: 20px 0 10px; }
.state-panel p { font-size: 13px; line-height: 1.7; margin-bottom: 22px; }
.loading-indicator { display: inline-block; width: 24px; height: 24px; border: 2px solid #dce6ee; border-top-color: #42b0d5; border-radius: 50%; animation: spin .8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
button:focus-visible, a:focus-visible, .table-scroll:focus-visible { outline: 2px solid #42b0d5; outline-offset: 3px; border-radius: 4px; }
@media (min-width: 1700px) {
  .scope-page :deep(.page-content) { padding-top: 36px; }
  .scope-hero { padding: 32px; }
  .metric-card { padding: 19px 20px; }
}
@media (max-width: 1100px) {
  .scope-hero__top { flex-direction: column; }
  .hero-actions { flex-direction: row; align-items: center; justify-content: space-between; width: 100%; padding-top: 0; }
  .metrics-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .details-grid { grid-template-columns: 1fr 1fr; }
  .readiness-bar { align-items: flex-start; flex-direction: column; gap: 16px; }
}
@media (max-width: 760px) {
  .scope-page :deep(.page-content) { padding: 20px 16px 40px; }
  .scope-hero { padding: 20px; border-radius: 12px; }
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
  .details-grid { grid-template-columns: 1fr; gap: 16px; margin-top: 16px; }
  .detail-card { padding: 20px; }
  .exception-layout { grid-template-columns: 1fr; }
  .exception-bubbles { min-height: 96px; }
  .readiness-bar { padding: 18px; }
  .readiness-steps { gap: 18px; }
  h2 { font-size: 16px; }
}
@media (prefers-reduced-motion: reduce) {
  .loading-indicator { animation: none; }
  .number-input, textarea { transition: none; }
}
</style>
