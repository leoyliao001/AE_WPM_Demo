<template>
  <div class="ac-page">
    <main class="ac-main">
      <!-- ===================== VIEW 1 — APPROVAL INBOX ===================== -->
      <section v-if="view === 'inbox'" class="ac-shell" aria-labelledby="ac-inbox-title">
        <nav v-if="showInboxBreadcrumb" class="ac-crumbs" aria-label="Breadcrumb">
          <router-link v-if="returnContext.showParent" :to="returnContext.to">
            {{ returnContext.breadcrumb }}
          </router-link>
          <a v-else href="#" @click.prevent>Home</a>
          <span aria-hidden="true">/</span>
          <span class="ac-crumbs-current">Approvals</span>
        </nav>

        <h1 id="ac-inbox-title" class="ac-title">Approvals</h1>
        <p class="ac-subtitle">
          {{ queueSummary }}
          <span v-if="loading" class="ac-state">· loading intake data…</span>
          <span v-else-if="loadError" class="ac-state ac-state-warn">· {{ loadError }}</span>
        </p>

        <div class="ac-tabs" role="tablist" aria-label="Approval queues">
          <button
            v-for="tab in tabs"
            :key="tab.key"
            class="ac-tab"
            :class="{ 'is-active': activeTab === tab.key }"
            type="button"
            role="tab"
            :aria-selected="activeTab === tab.key"
            @click="activeTab = tab.key"
          >
            {{ tab.label }}
            <span v-if="tab.count != null" class="ac-tab-count">({{ tab.count }})</span>
          </button>
        </div>

        <div class="ac-toolbar">
          <div class="ac-search">
            <svg class="ac-search-icon" viewBox="0 0 20 20" aria-hidden="true">
              <circle cx="9" cy="9" r="5.5" fill="none" stroke="currentColor" stroke-width="1.6" />
              <path d="M13.2 13.2 17 17" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
            </svg>
            <input
              v-model="search"
              type="search"
              placeholder="Search by ID, opportunity or requester"
              aria-label="Search approval requests"
            />
          </div>

          <label class="ac-select">
            <span class="ac-select-label">Type</span>
            <select v-model="typeFilter" aria-label="Filter by request type">
              <option v-for="opt in typeOptions" :key="opt" :value="opt">{{ opt }}</option>
            </select>
          </label>

          <label class="ac-select">
            <span class="ac-select-label">Area</span>
            <select v-model="areaFilter" aria-label="Filter by area">
              <option value="All areas">All areas</option>
              <optgroup v-for="(areas, region) in regionAreaMapping" :key="region" :label="region">
                <option v-for="area in areas" :key="area" :value="area">{{ area }}</option>
              </optgroup>
            </select>
          </label>

          <label class="ac-select">
            <span class="ac-select-label">Budget</span>
            <select v-model="budgetFilter" aria-label="Filter by budget status">
              <option v-for="opt in budgetOptions" :key="opt" :value="opt">{{ opt }}</option>
            </select>
          </label>

          <div class="ac-toolbar-actions">
            <button class="ac-btn ac-btn-ghost" type="button" @click="exportRows">
              Export
            </button>
            <button
              v-if="selected.size > 0"
              class="ac-btn ac-btn-primary"
              type="button"
              @click="approveSelected"
            >
              Approve selected ({{ selected.size }})
            </button>
          </div>
        </div>

        <div class="ac-card ac-table-card">
          <div class="ac-table-scroll">
            <table class="ac-table">
              <thead>
                <tr>
                  <th class="ac-col-check">
                    <input
                      type="checkbox"
                      aria-label="Select all visible requests"
                      :checked="allVisibleSelected"
                      @change="toggleAll"
                    />
                  </th>
                  <th>Request</th>
                  <th>Type</th>
                  <th>Requester / Area</th>
                  <th>Scope</th>
                  <th>Budget</th>
                  <th>Stage</th>
                  <th>Waiting</th>
                  <th class="ac-col-action">Action</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="row in visibleRows"
                  :key="row.id"
                  class="ac-row"
                  :class="{ 'is-selected': selected.has(row.id) }"
                  tabindex="0"
                  @click="openDetails(row)"
                  @keydown.enter="openDetails(row)"
                >
                  <td class="ac-col-check" @click.stop>
                    <input
                      type="checkbox"
                      :aria-label="`Select ${row.id}`"
                      :checked="selected.has(row.id)"
                      @change="toggleRow(row.id)"
                    />
                  </td>
                  <td>
                    <span class="ac-row-title">{{ row.title }}</span>
                    <span class="ac-row-sub">{{ row.id }} · submitted {{ row.submitted }}</span>
                    <span v-if="row.businessCaseBlocked" class="ac-row-sub">{{ businessCaseWarning(row) }}</span>
                  </td>
                  <td><span class="ac-tag ac-tag-info">{{ row.type }}</span></td>
                  <td>
                    <span class="ac-row-title">{{ row.requester }}</span>
                    <span class="ac-row-sub">{{ row.area }} · {{ row.region }}</span>
                  </td>
                  <td>
                    <span class="ac-row-title">{{ row.fte.toFixed(1) }} FTE</span>
                    <span class="ac-row-sub">{{ row.scope }}</span>
                  </td>
                  <td>
                    <span class="ac-tag" :class="budgetTagClass(row)">
                      {{ budgetLabel(row) }}
                    </span>
                  </td>
                  <td>
                    <span class="ac-row-title">{{ stageNameFor(row) }}</span>
                    <span class="ac-row-sub">Step {{ row.step }} of {{ totalStepsFor(row) }}</span>
                  </td>
                  <td>
                    <span class="ac-tag" :class="row.slaBreached ? 'ac-tag-error' : 'ac-tag-neutral'">
                      {{ row.waiting }}
                    </span>
                  </td>
                  <td class="ac-col-action" @click.stop>
                    <button class="ac-btn ac-btn-ghost ac-btn-sm" type="button" @click="openDetails(row)">
                      {{ row.actionable ? 'Review' : 'View' }}
                    </button>
                  </td>
                </tr>
                <tr v-if="visibleRows.length === 0">
                  <td class="ac-empty" colspan="9">No requests match the current filters.</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div class="ac-table-foot">
            <span>Showing {{ visibleRows.length }} of {{ tabFilteredRows.length }}</span>
            <template v-if="visibleCount < tabFilteredRows.length">
              <span aria-hidden="true">·</span>
              <button class="ac-link-btn" type="button" @click="visibleCount += 4">Load more</button>
            </template>
          </div>
        </div>
      </section>

      <!-- ===================== VIEW 2 — REQUEST DETAILS ===================== -->
      <section v-else class="ac-shell" aria-labelledby="ac-detail-title">
        <nav class="ac-crumbs" aria-label="Breadcrumb">
          <a href="#" @click.prevent="view = 'inbox'">Approvals</a>
          <span aria-hidden="true">/</span>
          <span class="ac-crumbs-current">{{ detail.id }}</span>
        </nav>

        <div class="ac-detail-head">
          <div>
            <h1 id="ac-detail-title" class="ac-title">{{ detail.title }}</h1>
            <p class="ac-subtitle">
              {{ detail.id }} · Submitted by {{ detail.requester }} on {{ detail.submitted }} ·
              {{ detail.fte.toFixed(1) }} FTE
            </p>
          </div>
          <div class="ac-detail-tags">
            <span class="ac-tag ac-tag-info">{{ detail.type }}</span>
            <span v-if="!['fpo_catalogue', 'gsc_site'].includes(detail.requestKind)" class="ac-tag" :class="budgetTagClass(detail)">
              {{ budgetLabel(detail) }}
            </span>
            <span class="ac-tag ac-tag-neutral">{{ detail.requestKind === 'fpo_catalogue' ? `FPO ${detail.fpoStatus}` : detail.requestKind === 'gsc_site' ? `GSC Site ${detail.gscStatus}` : detail.businessCaseBlocked ? 'Business Case blocked' : detail.actionable ? 'Waiting on you' : 'In progress' }}</span>
          </div>
        </div>

        <div v-if="detail.requestKind === 'gsc_site'" class="ac-detail-grid">
          <div class="ac-detail-col">
            <div class="ac-card">
              <h2 class="ac-card-title">GSC Site addition request</h2>
              <p class="ac-card-sub">Approval is project-specific. The GSC Site becomes selectable on Resources only after a Migration Manager approves it.</p>
              <dl class="ac-defs">
                <div><dt>Requested GSC Site</dt><dd>{{ detail.gscSite }}</dd></div>
                <div><dt>Reason for request</dt><dd>{{ detail.gscRequestComment }}</dd></div>
                <div><dt>Migration Request ID</dt><dd>{{ detail.migrationRequestId }}</dd></div>
                <div><dt>Project</dt><dd>{{ detail.title }}</dd></div>
                <div><dt>Requested by</dt><dd>{{ detail.requester }}</dd></div>
                <div><dt>Assigned Migration Managers</dt><dd>{{ detail.gscApprovers.join(', ') || '—' }}</dd></div>
                <div v-if="detail.gscDecidedBy"><dt>Reviewed by</dt><dd>{{ detail.gscDecidedBy }} · {{ detail.gscDecidedAt }}</dd></div>
                <div v-if="detail.gscDecisionComment"><dt>Decision comment</dt><dd>{{ detail.gscDecisionComment }}</dd></div>
              </dl>
            </div>
          </div>
          <aside class="ac-decision-col">
            <div class="ac-card ac-decision">
              <h2 class="ac-card-title">Migration Manager decision</h2>
              <p class="ac-card-sub">{{ detail.actionable ? 'Review the requested GSC Site for this project.' : detail.completed ? `Request ${detail.gscStatus}.` : 'This request is assigned to the project Migration Manager.' }}</p>
              <template v-if="detail.actionable">
                <textarea v-model="comment" class="ac-textarea" rows="4" placeholder="Comment (required when rejecting)" aria-label="GSC Site decision comment"></textarea>
                <button class="ac-btn ac-btn-primary ac-btn-block" type="button" :disabled="gscSubmitting" @click="submitGscDecision('approved')">
                  {{ gscSubmitting ? 'Saving…' : 'Approve GSC Site' }}
                </button>
                <button class="ac-btn ac-btn-danger ac-btn-block" type="button" :disabled="gscSubmitting" @click="submitGscDecision('rejected')">
                  Reject
                </button>
              </template>
              <p v-if="decisionMessage" class="ac-decision-msg" role="status">{{ decisionMessage }}</p>
            </div>
          </aside>
        </div>

        <div v-if="detail.requestKind === 'fpo_catalogue'" class="ac-detail-grid">
          <div class="ac-detail-col">
            <div class="ac-card">
              <h2 class="ac-card-title">Service Catalogue addition request</h2>
              <p class="ac-card-sub">{{ detail.fpoEntries.length }} proposed hierarch{{ detail.fpoEntries.length === 1 ? 'y will' : 'ies will' }} be added to Service Catalogue only after FPO approval.</p>
              <dl class="ac-defs">
                <div><dt>Reason for request</dt><dd>{{ detail.fpoRequestComment }}</dd></div>
                <div v-for="(entry, index) in detail.fpoEntries" :key="entry.id" class="ac-fpo-entry">
                  <dt>Entry {{ index + 1 }}</dt>
                  <dd class="ac-fpo-fields">
                    <label>Product<input v-model.trim="entry.product" maxlength="128" :disabled="!detail.actionable"></label>
                    <label>L1<input v-model.trim="entry.l1" maxlength="128" :disabled="!detail.actionable"></label>
                    <label>L2<input v-model.trim="entry.l2" maxlength="128" :disabled="!detail.actionable"></label>
                    <label>L3<input v-model.trim="entry.l3" maxlength="128" :disabled="!detail.actionable"></label>
                    <label>L4<input v-model.trim="entry.l4" maxlength="255" :disabled="!detail.actionable"></label>
                  </dd>
                </div>
                <div><dt>Migration Request ID</dt><dd>{{ detail.migrationRequestId }}</dd></div>
                <div><dt>Project</dt><dd>{{ detail.title }}</dd></div>
                <div><dt>Requested by</dt><dd>{{ detail.requester }}</dd></div>
                <div v-if="detail.fpoDecidedBy"><dt>Reviewed by</dt><dd>{{ detail.fpoDecidedBy }} · {{ detail.fpoDecidedAt }}</dd></div>
                <div v-if="detail.fpoDecisionComment"><dt>Decision comment</dt><dd>{{ detail.fpoDecisionComment }}</dd></div>
              </dl>
            </div>
          </div>
          <aside class="ac-decision-col">
            <div class="ac-card ac-decision">
              <h2 class="ac-card-title">FPO decision</h2>
              <p class="ac-card-sub">{{ detail.actionable ? 'Review the proposed Product and L1–L4 hierarchy.' : detail.completed ? `Request ${detail.fpoStatus}.` : 'This request is assigned to the configured FPO approver.' }}</p>
              <template v-if="detail.actionable">
                <textarea v-model="comment" class="ac-textarea" rows="4" placeholder="Comment (required when rejecting)" aria-label="FPO decision comment"></textarea>
                <button class="ac-btn ac-btn-primary ac-btn-block" type="button" :disabled="fpoSubmitting" @click="submitFpoDecision('approved')">
                  {{ fpoSubmitting ? 'Saving…' : `Approve and add ${detail.fpoEntries.length} entr${detail.fpoEntries.length === 1 ? 'y' : 'ies'}` }}
                </button>
                <button class="ac-btn ac-btn-danger ac-btn-block" type="button" :disabled="fpoSubmitting" @click="submitFpoDecision('rejected')">
                  Reject
                </button>
              </template>
              <p v-if="decisionMessage" class="ac-decision-msg" role="status">{{ decisionMessage }}</p>
            </div>
          </aside>
        </div>

        <div v-if="detail.businessCaseBlocked" class="ac-banner" role="alert">
          <span class="ac-banner-mark" aria-hidden="true">!</span>
          <div><strong>{{ businessCaseWarning(detail) }}</strong><p>Business Case must be reviewed and resubmitted before approval decisions can continue.</p></div>
        </div>
        <div v-if="detail.beyondBudget" class="ac-banner" role="status">
          <span class="ac-banner-mark" aria-hidden="true">!</span>
          <div>
            <strong>Beyond budget — FBP approval is mandatory.</strong>
            <p>
              Annualised cost is {{ money(detail.transitionCost) }} above the approved area budget, so the
              FBP Approve step in the chain below cannot be waived.
            </p>
          </div>
        </div>

        <div v-if="!['fpo_catalogue', 'gsc_site'].includes(detail.requestKind)" class="ac-detail-grid">
          <div class="ac-detail-col">
            <!-- Slot 1 — approval chain -->
            <div class="ac-card">
              <h2 class="ac-card-title">Approval chain — {{ detail.type }}</h2>
              <p class="ac-card-sub">
                Pre-requisite: {{ detail.prerequisite }} —
                <span class="ac-met">met</span>
              </p>

              <ol class="ac-chain">
                <li
                  v-for="(step, i) in chainFor(detail)"
                  :key="step.name"
                  class="ac-chain-step"
                  :class="`is-${step.state}`"
                >
                  <span
                    class="ac-chain-line"
                    :class="{ 'is-done': i > 0 && chainFor(detail)[i - 1].state === 'done' }"
                    aria-hidden="true"
                  ></span>
                  <span class="ac-chain-dot">
                    <template v-if="step.state === 'done'">✓</template>
                    <template v-else>{{ i + 1 }}</template>
                  </span>
                  <span class="ac-chain-name">{{ step.name }}</span>
                  <span class="ac-chain-meta">{{ step.meta }}</span>
                </li>
              </ol>
            </div>

            <!-- Slot 2 — business case -->
            <div class="ac-card">
              <h2 class="ac-card-title">Business case</h2>
              <div class="ac-metrics">
                <div v-for="m in detail.businessCase" :key="m.label" class="ac-metric">
                  <span class="ac-metric-label">{{ m.label }}</span>
                  <span class="ac-metric-value">{{ m.value }}</span>
                  <span class="ac-metric-note">{{ m.note }}</span>
                </div>
              </div>
              <p class="ac-case-text">{{ detail.rationale }}</p>
              <p class="ac-doc">
                <a
                  v-if="detail.businessCaseDoc"
                  class="ac-doc-link"
                  :href="detail.businessCaseDoc.url"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <svg viewBox="0 0 20 20" aria-hidden="true">
                    <path
                      d="M11.5 2.5H5.5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h9a1 1 0 0 0 1-1V6.5l-4-4Z"
                      fill="none"
                      stroke="currentColor"
                      stroke-width="1.4"
                      stroke-linejoin="round"
                    />
                    <path d="M11.5 2.5v4h4" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" />
                  </svg>
                  {{ detail.businessCaseDoc.name }}
                </a>
                <span v-else class="ac-doc-empty">No business case document attached.</span>
              </p>
            </div>

            <!-- Slot 3 — request details -->
            <div class="ac-card">
              <h2 class="ac-card-title">Opportunity summary</h2>
              <dl class="ac-defs">
                <div><dt>Project Name</dt><dd>{{ detail.title }}</dd></div>
                <div><dt>Migration Type</dt><dd>{{ detail.type }}</dd></div>
                <div><dt>Brief Description</dt><dd>{{ detail.briefDescription }}</dd></div>
                <div><dt>Org Unit</dt><dd>{{ detail.orgUnit }}</dd></div>
                <div><dt>Product</dt><dd>{{ detail.product }}</dd></div>
                <div><dt>Function</dt><dd>{{ detail.functionName }}</dd></div>
                <div><dt>Region</dt><dd>{{ detail.region }}</dd></div>
                <div><dt>Migration Ambition</dt><dd>{{ detail.migrationAmbition }} FTE</dd></div>
                <div><dt>No of PIDs to be released from Area</dt><dd>{{ detail.pidsReleased }}</dd></div>
              </dl>
            </div>

            <!-- Slot 4 — attachments -->
            <div class="ac-card">
              <h2 class="ac-card-title">Intake Attachments</h2>
              <div v-if="detail.attachments && detail.attachments.length" class="ac-attachments-list">
                <a
                  v-for="att in detail.attachments"
                  :key="att.id"
                  :href="att.url"
                  class="ac-doc-link"
                  target="_blank"
                  rel="noopener noreferrer"
                  download
                >
                  <svg viewBox="0 0 20 20" aria-hidden="true" width="16" height="16">
                    <path
                      d="M11.5 2.5H5.5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h9a1 1 0 0 0 1-1V6.5l-4-4Z"
                      fill="none"
                      stroke="currentColor"
                      stroke-width="1.4"
                      stroke-linejoin="round"
                    />
                    <path d="M11.5 2.5v4h4" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" />
                  </svg>
                  <span>{{ att.name }}</span>
                  <span v-if="att.size" class="ac-metric-note">({{ Math.round(att.size / 1024) }} KB)</span>
                </a>
              </div>
              <p v-else class="ac-doc-empty">No intake attachments uploaded.</p>
            </div>

            <div class="ac-card">
              <h2 class="ac-card-title">Activity</h2>
              <ol class="ac-activity">
                <li v-for="item in activityFor(detail)" :key="item.title" :class="`is-${item.state}`">
                  <span class="ac-activity-dot" aria-hidden="true"></span>
                  <p class="ac-activity-head">
                    <strong>{{ item.title }}</strong>
                    <span v-if="item.by"> — {{ item.by }}</span>
                    <span v-if="item.at" class="ac-activity-at"> · {{ item.at }}</span>
                  </p>
                  <p v-if="item.note" class="ac-activity-note">{{ item.note }}</p>
                </li>
              </ol>
            </div>
          </div>

          <aside class="ac-decision-col">
            <div v-if="detail.businessCaseBlocked" class="ac-card ac-decision">
              <h2 class="ac-card-title">Approval paused</h2>
              <p class="ac-card-sub">Business Case must be reviewed and resubmitted. Previous approval statuses do not indicate completion of the current Business Case.</p>
            </div>
            <!-- Sequential phase: Area Head / PMO Review / BPM Review / FBP Approve -->
            <div v-else-if="!isParallelPhase(detail)" class="ac-card ac-decision">
              <h2 class="ac-card-title">Your decision</h2>
              <p class="ac-card-sub">Step {{ detail.step }} of {{ totalStepsFor(detail) }} — {{ stageNameFor(detail) }}</p>

              <template v-if="!detail.actionable">
                <p class="ac-card-sub">
                  {{ myEmail || 'Your account' }} is not listed as the <strong>{{ stageNameFor(detail) }}</strong> approver for this
                  function/product in approval_input, so this stage isn't actionable from your account.
                </p>
              </template>
              <template v-else>
                <textarea
                  v-model="comment"
                  class="ac-textarea"
                  rows="4"
                  placeholder="Add a comment (required when rejecting or returning)"
                  aria-label="Decision comment"
                ></textarea>

                <!-- BPM Review: budget call decides whether FBP Approve is required next -->
                <template v-if="stageNameFor(detail) === 'BPM Review'">
                  <label class="ac-select ac-budget-select">
                    <span class="ac-select-label">Budget status</span>
                    <select v-model="budgetChoice" aria-label="Select budget status">
                      <option value="within">Within budget</option>
                      <option value="beyond">Beyond budget</option>
                    </select>
                  </label>
                  <p class="ac-card-sub">
                    {{ budgetChoice === 'beyond' ? 'Beyond budget \u2192 routes to FBP Approve next.' : 'Within budget \u2192 routes straight to ELT & GSC Head.' }}
                  </p>
                  <button class="ac-btn ac-btn-primary ac-btn-block" type="button" @click="decideBpm()">
                    Approve
                  </button>
                  <button class="ac-btn ac-btn-ghost ac-btn-block" type="button" @click="decide('returned')">
                    Return for more information
                  </button>
                  <button class="ac-btn ac-btn-danger ac-btn-block" type="button" @click="decide('rejected')">
                    Reject
                  </button>
                </template>

                <!-- PMO Review -->
                <template v-else-if="stageNameFor(detail) === 'PMO Review'">
                  <button class="ac-btn ac-btn-primary ac-btn-block" type="button" @click="decide('approved')">
                    Approve
                  </button>
                  <button class="ac-btn ac-btn-ghost ac-btn-block" type="button" @click="decide('returned')">
                    Return for more information
                  </button>
                  <button class="ac-btn ac-btn-danger ac-btn-block" type="button" @click="decide('rejected')">
                    Reject
                  </button>
                </template>

                <!-- Area Head / FBP Approve / WPM Review: full decision panel -->
                <template v-else>
                  <button class="ac-btn ac-btn-primary ac-btn-block" type="button" @click="decide('approved')">
                    Approve
                  </button>
                  <button v-if="stageNameFor(detail) !== 'Area Head'" class="ac-btn ac-btn-ghost ac-btn-block" type="button" @click="decide('returned')">
                    Return for more information
                  </button>
                  <button class="ac-btn ac-btn-danger ac-btn-block" type="button" @click="decide('rejected')">
                    Reject
                  </button>
                </template>
              </template>

              <p class="ac-card-sub">Next after you: {{ nextApproverFor(detail) }}</p>
              <p v-if="decisionMessage" class="ac-decision-msg" role="status">{{ decisionMessage }}</p>
            </div>

            <!-- Parallel phase: ELT and GSC Head decide independently, neither waits on the other -->
            <template v-else>
              <div v-if="detail.completed" class="ac-card ac-decision">
                <h2 class="ac-card-title">Fully approved</h2>
                <p class="ac-card-sub">ELT and GSC Head have both signed off.</p>
              </div>
              <div v-for="role in ['elt', 'gscHead']" v-else :key="role" class="ac-card ac-decision">
                <h2 class="ac-card-title">{{ role === 'elt' ? 'ELT decision' : 'GSC Head decision' }}</h2>
                <p class="ac-card-sub">
                  {{ detail.parallel[role] === 'pending' ? 'Waiting on this approver' : `Status: ${detail.parallel[role]}` }}
                </p>
                <template v-if="detail.parallel[role] === 'pending' && myRoleFor(detail, role)">
                  <textarea
                    v-model="parallelComment[role]"
                    class="ac-textarea"
                    rows="3"
                    placeholder="Add a comment (required when rejecting or returning)"
                    :aria-label="`${role} decision comment`"
                  ></textarea>
                  <button class="ac-btn ac-btn-primary ac-btn-block" type="button" @click="openFinalReview(role)">
                    Approve
                  </button>
                  <button class="ac-btn ac-btn-ghost ac-btn-block" type="button" @click="decideParallel(role, 'returned')">
                    Return for more information
                  </button>
                  <button class="ac-btn ac-btn-danger ac-btn-block" type="button" @click="decideParallel(role, 'rejected')">
                    Reject
                  </button>
                </template>
                <p v-else-if="detail.parallel[role] === 'pending'" class="ac-card-sub">
                  You are not listed as this approver for this function/product.
                </p>
              </div>
              <p v-if="decisionMessage" class="ac-decision-msg" role="status">{{ decisionMessage }}</p>
            </template>
          </aside>
        </div>
      </section>
    </main>

    <nav class="ac-switch" aria-label="View switcher">
      <button
        class="ac-switch-btn"
        :class="{ 'is-active': view === 'inbox' }"
        type="button"
        :aria-pressed="view === 'inbox'"
        @click="view = 'inbox'"
      >
        Approval Inbox
      </button>
      <button
        class="ac-switch-btn"
        :class="{ 'is-active': view === 'details' }"
        type="button"
        :aria-pressed="view === 'details'"
        @click="view = 'details'"
      >
        Request Details
      </button>
    </nav>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import axios from 'axios'
import { regionAreaMapping } from '../data/regionAreaMapping.js'
import { useTopbarBackLink } from '../composables/useTopbarBackLink.js'
import { useTopbarNotice } from '../composables/useTopbarNotice.js'

const route = useRoute()
const router = useRouter()

const safeInternalReturnTo = (candidate) => {
  if (typeof candidate !== 'string' || !candidate.startsWith('/') || candidate.startsWith('//') || candidate.includes('\\')) {
    return '/'
  }
  return router.resolve(candidate).matched.length ? candidate : '/'
}

const returnContext = computed(() => {
  const source = route.query.from
  const projectId = typeof route.query.project === 'string' ? route.query.project : ''
  if (source === 'toll-gates') {
    return {
      showParent: true,
      to: projectId ? `/toll-gates?project=${encodeURIComponent(projectId)}` : '/toll-gates',
      label: 'Back to Project Phases',
      breadcrumb: 'Project Phases'
    }
  }
  if (source === 'business-case' && projectId) {
    return {
      showParent: true,
      to: `/migration-dashboard/${encodeURIComponent(projectId)}/business-case`,
      label: 'Back to Business Case',
      breadcrumb: 'Business Case'
    }
  }
  if (source === 'app-header') {
    return {
      showParent: true,
      to: safeInternalReturnTo(route.query.returnTo),
      label: 'Back to previous page',
      breadcrumb: 'Previous page'
    }
  }
  return { showParent: false, to: '/', label: 'Back to Welcome', breadcrumb: 'Home' }
})
const showInboxBreadcrumb = computed(() => route.query.from !== 'toll-gates')

const isAdminHistory = computed(() => route.query.scope === 'all')
useTopbarBackLink(
  computed(() => returnContext.value.to),
  computed(() => returnContext.value.label)
)
const view = ref('inbox')
const loading = ref(false)
const loadError = ref('')
const activeTab = ref('waiting')
const search = ref('')
const typeFilter = ref('All types')
const areaFilter = ref('All areas')
const budgetFilter = ref('Any budget status')
const visibleCount = ref(4)
const selected = ref(new Set())
const comment = ref('')
const fpoSubmitting = ref(false)
const gscSubmitting = ref(false)
const budgetChoice = ref('within')
const parallelComment = ref({ elt: '', gscHead: '' })
const decisionMessage = ref('')

const tabs = computed(() => [
  { key: 'waiting', label: 'Waiting on me', count: isAdminHistory.value ? null : waitingCount.value },
  { key: 'delegated', label: 'Delegated to me', count: isAdminHistory.value ? null : delegatedCount.value },
  { key: 'submitted', label: 'Submitted by me', count: isAdminHistory.value ? null : submittedCount.value },
  { key: 'completed', label: 'Completed', count: isAdminHistory.value ? null : completedCount.value }
])

const typeOptions = ['All types', '1:1 Migration', 'Co-location', 'New business', 'FPO Catalogue', 'GSC Site']
const budgetOptions = ['Any budget status', 'Pending', 'Within budget', 'Beyond budget']

// Approval flow is the same shape for every migration type: three sequential
// roles, an optional FBP Approve gate for beyond-budget requests, then WPM
// Review, followed by ELT and GSC Head approvals in parallel.
const SEQUENTIAL_STEPS = ['Area Head', 'PMO Review', 'BPM Review']
const PARALLEL_STEPS = ['ELT', 'GSC Head-1']

const PREREQUISITES = {
  '1:1 Migration': 'Opportunity Assessment (≥ 1 FTE)',
  'Co-location': 'Opportunity Assessment',
  'New business': 'Opportunity Assessment'
}

const stepsFor = (beyondBudget) =>
  beyondBudget ? [...SEQUENTIAL_STEPS, 'FBP Approve', 'WPM Review', ...PARALLEL_STEPS] : [...SEQUENTIAL_STEPS, 'WPM Review', ...PARALLEL_STEPS]

const sequentialLength = (beyondBudget) => (beyondBudget ? 5 : 4)

const totalStepsFor = (row) => ['fpo_catalogue', 'gsc_site'].includes(row.requestKind) ? 1 : stepsFor(row.beyondBudget).length

const isParallelPhase = (row) => row.step > sequentialLength(row.beyondBudget)
const businessCaseWarning = (row) => row.businessCaseStatus === 'needs_review'
  ? 'Business Case needs review.'
  : 'Business Case is not currently submitted for approval.'

const stageNameFor = (row) => {
  if (row.requestKind === 'fpo_catalogue') return 'FPO Review'
  if (row.requestKind === 'gsc_site') return 'Migration Manager'
  const seqLen = sequentialLength(row.beyondBudget)
  if (row.step <= seqLen) return stepsFor(row.beyondBudget)[row.step - 1]
  return 'ELT & GSC Head'
}

const chainFor = (row) => {
  const steps = stepsFor(row.beyondBudget)
  const seqLen = sequentialLength(row.beyondBudget)
  return steps.map((name, i) => {
    if (row.businessCaseBlocked) return { name, state: 'todo', meta: 'Paused · Business Case must be reviewed and resubmitted' }
    const n = i + 1
    if (n <= seqLen) {
      if (n < row.step) return { name, state: 'done', meta: 'Approved' }
      if (n === row.step) return { name, state: 'current', meta: 'You · pending' }
      return { name, state: 'todo', meta: 'Not started' }
    }
    const key = name === 'ELT' ? 'elt' : 'gscHead'
    const status = row.parallel?.[key] ?? 'pending'
    if (row.step <= seqLen) return { name, state: 'todo', meta: 'Runs in parallel once BPM/FBP is done' }
    if (status === 'pending') return { name, state: 'current', meta: 'You · pending (parallel)' }
    if (status === 'approved') return { name, state: 'done', meta: 'Approved' }
    return { name, state: 'todo', meta: status.charAt(0).toUpperCase() + status.slice(1) }
  })
}

const nextApproverFor = (row) => {
  const chain = chainFor(row)
  const todo = chain.find((s) => s.state === 'todo')
  if (todo) return todo.name
  const current = chain.filter((s) => s.state === 'current').map((s) => s.name)
  if (current.length) return current.join(' & ')
  return 'Final sign-off complete'
}

const activityFor = (row) => {
  const chain = chainFor(row)
  return chain.map((s, i) => {
    const role = approvalRoleForStep(s.name)
    const decision = row.decisions?.[role] || {}
    const responsible = (row.responsibleApprovers?.[role] || []).join(', ') || 'Not configured in Input for Approval'
    if (s.state === 'done') {
      return {
        title: `${s.name} ${decision.status || 'approved'}`,
        by: decision.approvedBy || responsible,
        at: formatDateTime(decision.date),
        note: decision.comment || `Responsible: ${responsible}`,
        state: 'done'
      }
    }
    if (s.state === 'current') {
      return {
        title: `Waiting for ${s.name}`,
        by: responsible,
        at: '',
        note: `${row.waitingDetail} · Responsible: ${responsible}`,
        state: 'current'
      }
    }
    return { title: s.name, at: '', note: `${s.meta || 'Not started'} · Responsible: ${responsible}`, state: 'todo' }
  })
}

const approvalRoleForStep = (step) => ({
  'Area Head': 'area_head',
  'PMO Review': 'pmo',
  'BPM Review': 'bpm',
  'FBP Approve': 'fbp',
  'WPM Review': 'wpm',
  ELT: 'elt',
  'GSC Head-1': 'gsc_head'
}[step] || '')

function money(value) {
  return `USD ${value.toLocaleString('en-US')}`
}

const TYPE_LABELS = {
  '1:1': '1:1 Migration',
  'co-location': 'Co-location',
  colocation: 'Co-location',
  'new business': 'New business'
}

const normaliseType = (value) => {
  const key = String(value || '').trim().toLowerCase()
  if (TYPE_LABELS[key]) return TYPE_LABELS[key]
  if (key.includes('co-loc') || key.includes('coloc')) return 'Co-location'
  if (key.includes('new')) return 'New business'
  return '1:1 Migration'
}

const formatDate = (value) => {
  const parsed = new Date(value)
  if (!value || Number.isNaN(parsed.getTime())) return String(value || '—')
  return parsed.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })
}

const formatDateTime = (value) => {
  const parsed = new Date(value)
  if (!value || Number.isNaN(parsed.getTime())) return ''
  return parsed.toLocaleString('en-GB', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

const first = (value) => (Array.isArray(value) ? value[0] : value) || ''

const isBusinessDay = (date) => date.getDay() !== 0 && date.getDay() !== 6

const businessDaysElapsed = (from, to = new Date()) => {
  const start = new Date(from)
  if (Number.isNaN(start.getTime()) || to <= start) return 0
  const cursor = new Date(start)
  cursor.setHours(0, 0, 0, 0)
  const end = new Date(to)
  end.setHours(0, 0, 0, 0)
  let days = 0
  while (cursor < end) {
    cursor.setDate(cursor.getDate() + 1)
    if (isBusinessDay(cursor)) days += 1
  }
  return days
}

const addBusinessDays = (from, count) => {
  const date = new Date(from)
  if (Number.isNaN(date.getTime())) return null
  let remaining = count
  while (remaining > 0) {
    date.setDate(date.getDate() + 1)
    if (isBusinessDay(date)) remaining -= 1
  }
  return date
}

const formatDueDate = (value) => value.toLocaleDateString('en-GB', {
  day: '2-digit', month: 'short', year: 'numeric'
})

const activeApprovalRoles = (row) => {
  if (row.currentRole) return [row.currentRole]
  return ['elt', 'gsc_head'].filter((role) => row.parallel?.[role === 'gsc_head' ? 'gscHead' : role] === 'pending')
}

const stageStartFor = (row, role) => {
  if (role === 'area_head') return row.businessCaseSubmittedAt
  if (role === 'pmo') return row.decisions.area_head?.date
  if (role === 'bpm') return row.decisions.pmo?.date
  if (role === 'fbp') return row.decisions.bpm?.date
  if (role === 'wpm') return row.decisions[row.beyondBudget ? 'fbp' : 'bpm']?.date
  return row.decisions.wpm?.date
}

const approvalTimeline = (row) => {
  if (!row.businessCaseSubmittedAt) {
    return { waiting: 'Awaiting Business Case', detail: 'Approval timeline starts once the Business Case is submitted.', breached: false }
  }

  const roles = activeApprovalRoles(row)
  const timelines = roles.map((role) => {
    const start = stageStartFor(row, role)
    const allowedDays = role === 'pmo' ? 1 : 2
    if (!start) return null
    const elapsed = businessDaysElapsed(start)
    const dueDate = addBusinessDays(start, allowedDays)
    return { elapsed, allowedDays, dueDate, breached: elapsed > allowedDays }
  }).filter(Boolean)

  if (!timelines.length) {
    return { waiting: 'Timeline pending', detail: 'Waiting for the prior approval stage to be recorded.', breached: false }
  }

  const elapsed = Math.max(...timelines.map((item) => item.elapsed))
  const allowedDays = Math.max(...timelines.map((item) => item.allowedDays))
  const dueDate = timelines.map((item) => item.dueDate).sort((left, right) => left - right)[0]
  return {
    waiting: `${elapsed} of ${allowedDays} business days`,
    detail: `SLA ${allowedDays} business day${allowedDays === 1 ? '' : 's'} · due ${formatDueDate(dueDate)} · ${elapsed} elapsed`,
    breached: timelines.some((item) => item.breached)
  }
}

const budgetLabel = (row) => ({
  pending: 'Pending',
  within: 'Within budget',
  beyond: 'Beyond budget'
}[row.budgetStatus] || 'Pending')

const budgetTagClass = (row) => ({
  pending: 'ac-tag-neutral',
  within: 'ac-tag-success',
  beyond: 'ac-tag-warning'
}[row.budgetStatus] || 'ac-tag-neutral')

// GSC_ROLE_KEY -> template parallel key, used to check access for the ELT/GSC Head cards.
const myRoleFor = (row, role) => (row?.myRoles || []).includes(role === 'gscHead' ? 'gsc_head' : 'elt')

// Server already computed step/beyondBudget/parallel/myRoles/actionable; this only
// shapes the fields the template's business-case & summary sections read.
const toRow = (r) => {
  if (r.request_kind === 'gsc_site') {
    const completed = !!r.completed
    return {
      id: `GSC-${r.gsc_request_id}`,
      gscRequestId: r.gsc_request_id,
      migrationRequestId: r.migration_request_id,
      requestKind: 'gsc_site',
      title: r.project_name || r.migration_request_id,
      type: 'GSC Site',
      requester: r.requestor || 'Unknown requester',
      area: first(r.areas) || r.region || '—',
      region: r.region || '—',
      fte: 0,
      scope: r.gscSite,
      budgetStatus: 'pending',
      beyondBudget: false,
      currentRole: r.currentRole || '',
      decisions: {},
      responsibleApprovers: { migration_manager: r.gscApprovers || [] },
      businessCaseSubmittedAt: r.requested_date,
      businessCaseStatus: null,
      businessCaseBlocked: false,
      step: completed ? 2 : 1,
      totalSteps: 1,
      parallel: { elt: 'pending', gscHead: 'pending' },
      completed,
      myRoles: r.myRoles || [],
      submittedByMe: !!r.submittedByMe,
      approvedByMe: !!r.approvedByMe,
      handledByMe: !!r.handledByMe,
      actionable: !!r.actionable,
      waiting: completed ? `GSC Site ${r.gscStatus}` : 'Awaiting Migration Manager',
      waitingDetail: r.gscDecisionComment || 'A GSC Site request is pending Migration Manager approval.',
      slaBreached: false,
      submitted: formatDate(r.requested_date),
      gscSite: r.gscSite,
      gscRequestComment: r.gscRequestComment || '',
      gscStatus: r.gscStatus,
      gscDecisionComment: r.gscDecisionComment || '',
      gscApprovers: r.gscApprovers || [],
      gscDecidedBy: r.gscDecidedBy || '',
      gscDecidedAt: r.gscDecidedAt || '',
      gscReviewUrl: r.gscReviewUrl || '',
    }
  }
  if (r.request_kind === 'fpo_catalogue') {
    const completed = !!r.completed
    return {
      id: `FPO-${r.fpo_request_id}`,
      fpoRequestId: r.fpo_request_id,
      fpoBatchId: r.fpo_batch_id || '',
      fpoRequestIds: [r.fpo_request_id],
      fpoEntries: [{ id: r.fpo_request_id, product: r.fpoProduct, l1: r.fpoL1, l2: r.fpoL2, l3: r.fpoL3, l4: r.fpoL4 }],
      migrationRequestId: r.migration_request_id,
      requestKind: 'fpo_catalogue',
      title: r.project_name || r.migration_request_id,
      type: 'FPO Catalogue',
      requester: r.requestor || 'Unknown requester',
      area: first(r.areas) || r.region || '—',
      region: r.region || '—',
      fte: 0,
      scope: r.proposed_scope,
      budgetStatus: 'pending',
      beyondBudget: false,
      currentRole: r.currentRole || '',
      decisions: {},
      responsibleApprovers: { fpo: [r.fpoApprover] },
      businessCaseSubmittedAt: r.requested_date,
      businessCaseStatus: null,
      businessCaseBlocked: false,
      step: 1,
      totalSteps: 1,
      parallel: { elt: 'pending', gscHead: 'pending' },
      completed,
      myRoles: r.myRoles || [],
      submittedByMe: !!r.submittedByMe,
      approvedByMe: !!r.approvedByMe,
      handledByMe: !!r.handledByMe,
      actionable: !!r.actionable,
      waiting: completed ? `FPO ${r.fpoStatus}` : 'Awaiting FPO review',
      waitingDetail: r.fpoDecisionComment || 'A new Service Catalogue entry is pending FPO approval.',
      slaBreached: false,
      submitted: formatDate(r.requested_date),
      product: r.fpoProduct,
      fpoProduct: r.fpoProduct,
      fpoRequestComment: r.fpoRequestComment || '',
      fpoL1: r.fpoL1,
      fpoL2: r.fpoL2,
      fpoL3: r.fpoL3,
      fpoL4: r.fpoL4,
      fpoStatus: r.fpoStatus,
      fpoDecisionComment: r.fpoDecisionComment,
      fpoDecidedBy: r.fpoDecidedBy,
      fpoDecidedAt: r.fpoDecidedAt
    }
  }
  const fte = Number.parseFloat(r.fte_number) || 0
  const annualSaving = Math.round(fte * 44000) || 1
  const transitionCost = Math.round(fte * 12000)
  const type = normaliseType(r.migration_type_value || r.migration_type)
  const row = {
    id: r.migration_request_id,
    title: r.project_name || r.migration_request_id,
    type,
    requester: r.requestor || 'Unknown requester',
    area: first(r.areas) || r.region || '—',
    region: r.region || '—',
    fte,
    scope: r.proposed_scope || r.function_name || '—',
    budgetStatus: ['within', 'beyond'].includes(r.budgetStatus) ? r.budgetStatus : 'pending',
    beyondBudget: !!r.beyondBudget,
    currentRole: r.currentRole || '',
    decisions: r.decisions || {},
    responsibleApprovers: r.responsibleApprovers || {},
    businessCaseSubmittedAt: r.businessCaseSubmittedAt || null,
    businessCaseStatus: r.businessCaseStatus ?? null,
    businessCaseBlocked: !!r.businessCaseBlocked,
    step: r.step,
    totalSteps: r.totalSteps,
    parallel: { elt: r.parallel?.elt || 'pending', gscHead: r.parallel?.gscHead || 'pending' },
    completed: !!r.completed && !r.businessCaseBlocked,
    myRoles: r.myRoles || [],
    submittedByMe: !!r.submittedByMe,
    approvedByMe: !!r.approvedByMe,
    handledByMe: !!r.handledByMe,
    actionable: !!r.actionable && !r.businessCaseBlocked,
    waiting: '',
    waitingDetail: '',
    slaBreached: false,
    submitted: formatDate(r.requested_date),
    annualSaving,
    transitionCost,
    prerequisite: PREREQUISITES[type] ?? PREREQUISITES['1:1 Migration'],
    briefDescription: r.proposed_scope || '—',
    orgUnit: [r.region, first(r.areas)].filter(Boolean).join(' / ') || '—',
    product: first(r.products) || '—',
    functionName: r.function_name || '—',
    businessCaseDoc: null,
    migrationAmbition: fte,
    pidsReleased: Math.round(fte),
    businessCase: [
      { label: 'Annualised saving', value: money(annualSaving), note: 'Net of GSC delivery cost' },
      { label: 'Transition cost', value: money(transitionCost), note: 'One-off, incl. knowledge transfer' },
      {
        label: 'Payback',
        value: `${Math.max(1, Math.round((transitionCost / annualSaving) * 12))} months`,
        note: 'From go-live'
      },
      { label: 'FTE released', value: `${fte.toFixed(1)} FTE`, note: 'Sending entity' }
    ],
    rationale: `${r.proposed_scope || 'This request'} moves to GSC under a ${type.toLowerCase()} model. Process maps, SOPs and quality gates are signed off by the sending entity; ramp-up is phased to protect customer service levels.`,
    status: r.status || ''
  }
  const timeline = approvalTimeline(row)
  row.waiting = row.businessCaseBlocked ? businessCaseWarning(row) : timeline.waiting
  row.waitingDetail = row.businessCaseBlocked ? 'Business Case must be reviewed and resubmitted.' : timeline.detail
  row.slaBreached = !row.businessCaseBlocked && timeline.breached
  return row
}

function groupFpoBatches(mappedRows) {
  const grouped = new Map()
  const result = []
  for (const row of mappedRows) {
    if (row.requestKind !== 'fpo_catalogue' || !row.fpoBatchId) {
      result.push(row)
      continue
    }
    let batch = grouped.get(row.fpoBatchId)
    if (!batch) {
      batch = { ...row, id: `FPO-BATCH-${row.fpoBatchId}`, fpoRequestIds: [], fpoEntries: [], completed: true }
      grouped.set(row.fpoBatchId, batch)
      result.push(batch)
    }
    batch.fpoRequestIds.push(...row.fpoRequestIds)
    batch.fpoEntries.push(...row.fpoEntries)
    batch.scope = batch.fpoEntries.length === 1 ? row.scope : `${batch.fpoEntries.length} catalogue hierarchies`
    batch.actionable ||= row.actionable
    batch.completed &&= row.completed
    batch.submittedByMe ||= row.submittedByMe
    batch.approvedByMe ||= row.approvedByMe
    batch.handledByMe ||= row.handledByMe
  }
  return result
}

const rows = ref([])
const detail = ref(null)
const myEmail = ref('')
useTopbarNotice(computed(() => {
  const current = detail.value
  if (route.query.from !== 'toll-gates' || view.value !== 'details' || !current || loading.value) return null
  const blockers = current.businessCaseBlocked
    ? [{ key: 'business-case', message: `${businessCaseWarning(current)} Business Case must be reviewed and resubmitted before approval decisions can continue.` }]
    : []
  const warnings = current.beyondBudget
    ? [{ key: 'budget', message: `Beyond budget: annualised cost is ${money(current.transitionCost)} above the approved area budget. FBP approval is mandatory and cannot be waived.` }]
    : []
  return blockers.length || warnings.length ? { heading: 'Approvals need attention', blockers, warnings } : null
}))

async function loadQueue() {
  loading.value = true
  loadError.value = ''
  try {
    const scope = isAdminHistory.value ? 'all' : 'mine'
    const { data } = await axios.get(`/api/approval-cycle/queue/?scope=${scope}`)
    myEmail.value = data?.email || ''
    const mapped = groupFpoBatches((data?.rows || []).filter((r) => r.migration_request_id).map(toRow))
    const requestId = String(route.query.request || '')
    const projectRows = requestId
      ? mapped.filter((row) => String(row.migrationRequestId || row.id) === requestId)
      : mapped
    rows.value = projectRows
    activeTab.value = 'waiting'
    const fpoRequestId = Number(route.query.fpo_request)
    const fpoBatchId = String(route.query.fpo_batch || '')
    const requestedFpoRow = fpoRequestId
      ? projectRows.find((row) => row.fpoRequestIds.includes(fpoRequestId))
      : fpoBatchId ? projectRows.find((row) => row.fpoBatchId === fpoBatchId) : null
    const gscRequestId = Number(route.query.gsc_request)
    const requestedGscRow = gscRequestId
      ? projectRows.find((row) => row.gscRequestId === gscRequestId)
      : null
    const requestedProjectRow = requestId
      ? projectRows.find((row) => !['fpo_catalogue', 'gsc_site'].includes(row.requestKind)) || projectRows[0] || null
      : null
    detail.value = requestedFpoRow || requestedGscRow || requestedProjectRow || (requestId ? null : mapped[0]) || null
    view.value = requestedFpoRow || requestedGscRow || requestedProjectRow ? 'details' : 'inbox'
  } catch (e) {
    loadError.value = e?.response?.data?.error || 'Unable to load approval requests.'
    rows.value = []
    detail.value = null
  } finally {
    loading.value = false
  }
}

const filteredRows = computed(() => {
  const q = search.value.trim().toLowerCase()
  return rows.value.filter((row) => {
    if (q && ![row.id, row.title, row.requester].some((v) => String(v).toLowerCase().includes(q))) return false
    if (typeFilter.value !== 'All types' && row.type !== typeFilter.value) return false
    if (areaFilter.value !== 'All areas' && row.area !== areaFilter.value) return false
    if (budgetFilter.value === 'Pending' && row.budgetStatus !== 'pending') return false
    if (budgetFilter.value === 'Within budget' && row.budgetStatus !== 'within') return false
    if (budgetFilter.value === 'Beyond budget' && row.budgetStatus !== 'beyond') return false
    return true
  })
})

const waitingRows = computed(() => rows.value.filter((row) => row.actionable && !row.completed))
const delegatedRows = computed(() => rows.value.filter((row) => row.myRoles.length > 0 || row.approvedByMe))
const submittedRows = computed(() => rows.value.filter((row) => row.submittedByMe))
const completedRows = computed(() => rows.value.filter(
  (row) => row.completed && (row.submittedByMe || row.approvedByMe || row.handledByMe)
))

const waitingCount = computed(() => waitingRows.value.length)
const breachingCount = computed(() => rows.value.filter((r) => r.slaBreached).length)
const delegatedCount = computed(() => delegatedRows.value.length)
const submittedCount = computed(() => submittedRows.value.length)
const completedCount = computed(() => completedRows.value.length)
const queueSummary = computed(() => isAdminHistory.value
  ? `${rows.value.length} requests in approval history`
  : `${waitingCount.value} requests waiting on you · ${breachingCount.value} breaching SLA`)

const tabFilteredRows = computed(() => {
  if (route.query.request) return filteredRows.value
  if (isAdminHistory.value) return filteredRows.value
  if (activeTab.value === 'waiting') return filteredRows.value.filter((row) => row.actionable && !row.completed)
  if (activeTab.value === 'delegated') return filteredRows.value.filter((row) => row.myRoles.length > 0 || row.approvedByMe)
  if (activeTab.value === 'submitted') return filteredRows.value.filter((row) => row.submittedByMe)
  if (activeTab.value === 'completed') {
    return filteredRows.value.filter((row) => row.completed && (row.submittedByMe || row.approvedByMe || row.handledByMe))
  }
  return []
})

const visibleRows = computed(() => tabFilteredRows.value.slice(0, visibleCount.value))

const allVisibleSelected = computed(
  () => visibleRows.value.length > 0 && visibleRows.value.every((r) => selected.value.has(r.id))
)

onMounted(loadQueue)

watch(() => [route.query.scope, route.query.request, route.query.gsc_request], () => {
  activeTab.value = 'waiting'
  loadQueue()
})

watch([search, typeFilter, areaFilter, budgetFilter, activeTab], () => {
  visibleCount.value = 4
})

function toggleRow(id) {
  const next = new Set(selected.value)
  next.has(id) ? next.delete(id) : next.add(id)
  selected.value = next
}

function toggleAll() {
  const next = new Set(selected.value)
  const selectAll = !allVisibleSelected.value
  visibleRows.value.forEach((r) => (selectAll ? next.add(r.id) : next.delete(r.id)))
  selected.value = next
}

function openDetails(row) {
  detail.value = row
  comment.value = ''
  decisionMessage.value = ''
  budgetChoice.value = row.budgetStatus === 'beyond' ? 'beyond' : 'within'
  parallelComment.value = { elt: '', gscHead: '' }
  view.value = 'details'
}

function openFinalReview(role) {
  const backendRole = role === 'gscHead' ? 'gsc_head' : role
  router.push({
    path: `/approval-cycle/review/${detail.value.id}/${backendRole}`,
    query: route.query
  })
}

function approveSelected() {
  decisionMessage.value = `${selected.value.size} request(s) approved.`
  selected.value = new Set()
}

function exportRows() {
  const header = ['Request ID', 'Opportunity', 'Type', 'Requester', 'Area', 'FTE', 'Budget', 'Stage', 'Waiting']
  const lines = filteredRows.value.map((r) =>
    [r.id, r.title, r.type, r.requester, r.area, r.fte, budgetLabel(r), stageNameFor(r), r.waiting]
      .map((v) => `"${String(v).replace(/"/g, '""')}"`)
      .join(',')
  )
  const blob = new Blob([[header.join(','), ...lines].join('\n')], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = 'gsc-approvals.csv'
  a.click()
  URL.revokeObjectURL(url)
}

async function submitFpoDecision(action) {
  if (action === 'rejected' && !comment.value.trim()) {
    decisionMessage.value = 'A comment is required when rejecting a request.'
    return
  }
  const editedEntries = action === 'approved'
    ? detail.value.fpoEntries.map(({ id, product, l1, l2, l3, l4 }) => ({ id, product, l1, l2, l3, l4 }))
    : []
  if (action === 'approved') {
    const seen = new Map()
    for (const [index, entry] of editedEntries.entries()) {
      const values = [entry.product, entry.l1, entry.l2, entry.l3, entry.l4].map((value) => String(value || '').trim().toLowerCase())
      if (values.some((value) => !value)) {
        decisionMessage.value = `Entry ${index + 1}: Product and L1-L4 are required.`
        return
      }
      if (seen.has(JSON.stringify(values))) {
        decisionMessage.value = `Entry ${index + 1} duplicates Entry ${seen.get(JSON.stringify(values))}. Change one hierarchy before approving.`
        return
      }
      seen.set(JSON.stringify(values), index + 1)
    }
  }
  fpoSubmitting.value = true
  decisionMessage.value = ''
  try {
    const isBatch = Boolean(detail.value.fpoBatchId)
    const endpoint = isBatch
      ? '/api/approval-cycle/fpo-requests/batch-decision/'
      : `/api/approval-cycle/fpo-requests/${detail.value.fpoRequestId}/decision/`
    const payload = { action, comment: comment.value }
    if (isBatch) payload.batch_id = detail.value.fpoBatchId
    if (action === 'approved') {
      if (isBatch) payload.entries = editedEntries
      else payload.entry = editedEntries[0]
    }
    const { data } = await axios.post(endpoint, payload)
    const updatedRows = data.rows || [data.row]
    const updated = groupFpoBatches(updatedRows.map(toRow))[0]
    const idx = rows.value.findIndex((row) => row.id === detail.value.id)
    if (idx === -1) rows.value.push(updated)
    else rows.value[idx] = updated
    detail.value = updated
    comment.value = ''
    const decisionText = action === 'approved'
      ? `Approved and added ${updated.fpoEntries.length} entr${updated.fpoEntries.length === 1 ? 'y' : 'ies'} to Service Catalogue.`
      : `Rejected ${updated.fpoEntries.length} FPO entr${updated.fpoEntries.length === 1 ? 'y' : 'ies'}.`
    decisionMessage.value = `${decisionText}${data.notification_sent === false ? ' Applicant notification email could not be sent.' : ''}`
  } catch (e) {
    decisionMessage.value = e?.response?.data?.error || 'Unable to record the FPO decision.'
  } finally {
    fpoSubmitting.value = false
  }
}

async function submitGscDecision(action) {
  if (action === 'rejected' && !comment.value.trim()) {
    decisionMessage.value = 'A comment is required when rejecting a request.'
    return
  }
  gscSubmitting.value = true
  decisionMessage.value = ''
  try {
    const { data } = await axios.post(
      `/api/approval-cycle/gsc-site-requests/${detail.value.gscRequestId}/decision/`,
      { action, comment: comment.value }
    )
    const updated = toRow(data.row)
    const index = rows.value.findIndex((row) => row.id === detail.value.id)
    if (index === -1) rows.value.push(updated)
    else rows.value[index] = updated
    detail.value = updated
    comment.value = ''
    decisionMessage.value = `${updated.gscSite} ${action}.${data.notification_sent === false ? ' Applicant notification email could not be sent.' : ''}`
  } catch (error) {
    decisionMessage.value = error?.response?.data?.error || 'Unable to record the GSC Site decision.'
  } finally {
    gscSubmitting.value = false
  }
}

// Posts a decision to the backend, which re-checks approval_input access server-side,
// then swaps in the fresh row it returns so step/parallel/actionable stay in sync.
async function postDecision(role, action, commentText, extra = {}) {
  if (detail.value?.businessCaseBlocked) {
    decisionMessage.value = 'Business Case must be reviewed and resubmitted.'
    return { ok: false }
  }
  try {
    const { data } = await axios.post('/api/approval-cycle/decision/', {
      migration_request_id: detail.value.id,
      role,
      action,
      comment: commentText,
      ...extra
    })
    const updated = toRow(data.row)
    const idx = rows.value.findIndex((r) => r.id === updated.id)
    if (idx !== -1) rows.value[idx] = updated
    detail.value = updated
    return { ok: true }
  } catch (e) {
    decisionMessage.value = e?.response?.data?.error || 'Unable to record decision.'
    return { ok: false }
  }
}

const STAGE_ROLE_KEY = {
  'Area Head': 'area_head',
  'PMO Review': 'pmo',
  'BPM Review': 'bpm',
  'FBP Approve': 'fbp',
  'WPM Review': 'wpm'
}

async function decide(action) {
  if (action !== 'approved' && !comment.value.trim()) {
    decisionMessage.value = 'A comment is required for this action.'
    return
  }
  const role = STAGE_ROLE_KEY[stageNameFor(detail.value)]
  const id = detail.value.id
  const { ok } = await postDecision(role, action, comment.value)
  if (ok) {
    decisionMessage.value = `${id} ${action}.`
    comment.value = ''
  }
}

async function decideBpm() {
  const id = detail.value.id
  const { ok } = await postDecision('bpm', 'approved', comment.value, { budget_status: budgetChoice.value })
  if (ok) {
    decisionMessage.value = `${id} approved — ${
      budgetChoice.value === 'beyond' ? 'beyond budget, routed to FBP Approve.' : 'within budget, routed to ELT & GSC Head.'
    }`
    comment.value = ''
  }
}

async function decideParallel(role, action) {
  if (action !== 'approved' && !parallelComment.value[role].trim()) {
    decisionMessage.value = 'A comment is required for this action.'
    return
  }
  const backendRole = role === 'gscHead' ? 'gsc_head' : 'elt'
  const roleLabel = role === 'elt' ? 'ELT' : 'GSC Head'
  const id = detail.value.id
  const { ok } = await postDecision(backendRole, action, parallelComment.value[role])
  if (ok) {
    const other = role === 'elt' ? detail.value.parallel.gscHead : detail.value.parallel.elt
    decisionMessage.value =
      detail.value.completed && !detail.value.businessCaseBlocked && action === 'approved' && other === 'approved'
        ? `${id} fully approved — ELT and GSC Head have both signed off.`
        : `${id}: ${roleLabel} ${action}.`
    parallelComment.value[role] = ''
  }
}
</script>

<style scoped>
.ac-page {
  --ac-blue: #42b0d5;
  --ac-blue-dark: #0073ab;
  --ac-ink: #141414;
  --ac-ink-soft: #6d6d6d;
  --ac-line: #e0e0e0;
  --ac-bg: #fff;
  background: var(--ac-bg);
  color: var(--ac-ink);
  display: flex;
  flex-direction: column;
  font-family: 'Maersk Text', sans-serif;
  min-height: 100%;
  width: 100%;
}

/* ---------- layout ---------- */
.ac-main {
  flex: 1;
  padding: 14px 24px 40px;
  width: 100%;
}

.ac-shell {
  margin: 0 auto;
  max-width: 1400px;
  width: 100%;
}

.ac-back {
  color: var(--ac-blue);
  display: inline-block;
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 12px;
  text-decoration: none;
}

.ac-back:hover {
  text-decoration: underline;
}

.ac-crumbs {
  align-items: center;
  color: var(--ac-ink-soft);
  display: flex;
  font-size: 13px;
  gap: 8px;
  margin-bottom: 12px;
}

.ac-crumbs a {
  color: var(--ac-blue-dark);
  text-decoration: none;
}

.ac-crumbs a:hover {
  text-decoration: underline;
}

.ac-title {
  font-size: 30px;
  font-weight: 400;
  line-height: 1.2;
  margin: 0;
}

.ac-subtitle {
  color: var(--ac-ink-soft);
  font-size: 14px;
  margin: 6px 0 0;
}

.ac-state {
  font-style: italic;
}

.ac-state-warn {
  color: #8a5300;
}

/* ---------- tabs ---------- */
.ac-tabs {
  border-bottom: 1px solid var(--ac-line);
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin: 24px 0 16px;
}

.ac-tab {
  background: none;
  border: none;
  border-bottom: 2px solid transparent;
  color: var(--ac-ink-soft);
  cursor: pointer;
  font-family: inherit;
  font-size: 14px;
  padding: 10px 14px;
}

.ac-tab:hover {
  color: var(--ac-ink);
}

.ac-tab.is-active {
  border-bottom-color: var(--ac-blue);
  color: var(--ac-ink);
  font-weight: 600;
}

.ac-tab-count {
  color: var(--ac-ink-soft);
  margin-left: 4px;
}

/* ---------- toolbar ---------- */
.ac-toolbar {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 16px;
}

.ac-search {
  align-items: center;
  background: #fff;
  border: 1px solid var(--ac-line);
  border-radius: 6px;
  display: flex;
  flex: 1 1 320px;
  gap: 8px;
  min-width: 260px;
  padding: 0 12px;
}

.ac-search:focus-within {
  border-color: var(--ac-blue);
  box-shadow: 0 0 0 2px rgba(66, 176, 213, 0.25);
}

.ac-search-icon {
  color: var(--ac-ink-soft);
  flex: none;
  height: 18px;
  width: 18px;
}

.ac-search input {
  background: none;
  border: none;
  color: inherit;
  font-family: inherit;
  font-size: 14px;
  outline: none;
  padding: 10px 0;
  width: 100%;
}

.ac-select {
  align-items: center;
  background: #fff;
  border: 1px solid var(--ac-line);
  border-radius: 6px;
  display: flex;
  gap: 8px;
  padding: 0 12px;
}

.ac-select-label {
  color: var(--ac-ink-soft);
  font-size: 12px;
  text-transform: uppercase;
}

.ac-decision .ac-budget-select {
  margin: 0 0 6px;
  width: 100%;
}

.ac-decision .ac-budget-select select {
  flex: 1;
}

.ac-select select {
  background: none;
  border: none;
  color: inherit;
  font-family: inherit;
  font-size: 14px;
  outline: none;
  padding: 10px 0;
}

.ac-toolbar-actions {
  display: flex;
  gap: 8px;
  margin-left: auto;
}

/* ---------- buttons ---------- */
.ac-btn {
  background: #fff;
  border: 1px solid var(--ac-line);
  border-radius: 6px;
  color: var(--ac-ink);
  cursor: pointer;
  font-family: inherit;
  font-size: 14px;
  padding: 10px 18px;
  transition: background 0.15s ease, border-color 0.15s ease;
}

.ac-btn-ghost:hover {
  background: #f0f0f0;
}

.ac-btn-primary {
  background: var(--ac-ink);
  border-color: var(--ac-ink);
  color: #fff;
}

.ac-btn-primary:hover {
  background: #000;
}

.ac-btn-danger {
  border-color: #d24242;
  color: #b02525;
}

.ac-btn-danger:hover {
  background: #fdeeee;
}

.ac-btn-sm {
  font-size: 13px;
  padding: 6px 14px;
}

.ac-btn-block {
  display: block;
  width: 100%;
}

.ac-link-btn {
  background: none;
  border: none;
  color: var(--ac-blue-dark);
  cursor: pointer;
  font-family: inherit;
  font-size: 14px;
  padding: 0;
}

.ac-link-btn:hover {
  text-decoration: underline;
}

/* ---------- cards ---------- */
.ac-card {
  background: #fff;
  border: 1px solid var(--ac-line);
  border-radius: 8px;
  margin-bottom: 20px;
  padding: 24px;
}

.ac-card-title {
  font-size: 18px;
  font-weight: 500;
  margin: 0;
}

.ac-card-sub {
  color: var(--ac-ink-soft);
  font-size: 13px;
  margin: 6px 0 0;
}

.ac-met {
  color: #1a7d3c;
}

/* ---------- table ---------- */
.ac-table-card {
  padding: 0;
}

.ac-table-scroll {
  overflow-x: auto;
}

.ac-table {
  border-collapse: collapse;
  min-width: 1080px;
  width: 100%;
}

.ac-table th {
  border-bottom: 1px solid var(--ac-line);
  color: var(--ac-ink-soft);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.04em;
  padding: 14px 16px;
  text-align: left;
  text-transform: uppercase;
  white-space: nowrap;
}

.ac-table td {
  border-bottom: 1px solid #efefef;
  font-size: 14px;
  padding: 14px 16px;
  vertical-align: top;
}

.ac-row {
  cursor: pointer;
  transition: background 0.12s ease;
}

.ac-row:hover,
.ac-row:focus-visible {
  background: #f2fafd;
  outline: none;
}

.ac-row.is-selected {
  background: #eaf6fb;
}

.ac-col-check {
  width: 44px;
}

.ac-col-action {
  text-align: right;
  white-space: nowrap;
}

.ac-row-title {
  display: block;
  font-weight: 600;
}

.ac-row-sub {
  color: var(--ac-ink-soft);
  display: block;
  font-size: 12px;
  margin-top: 2px;
}

.ac-empty {
  color: var(--ac-ink-soft);
  padding: 32px 16px;
  text-align: center;
}

.ac-table-foot {
  align-items: center;
  color: var(--ac-ink-soft);
  display: flex;
  font-size: 13px;
  gap: 10px;
  padding: 14px 16px;
}

/* ---------- status tags ---------- */
.ac-tag {
  border-radius: 999px;
  display: inline-block;
  font-size: 12px;
  font-weight: 500;
  line-height: 1.4;
  padding: 3px 10px;
  white-space: nowrap;
}

.ac-tag-info {
  background: #e5f4fa;
  color: #0d6f96;
}

.ac-tag-success {
  background: #e5f5ea;
  color: #1a7d3c;
}

.ac-tag-warning {
  background: #fdf1dd;
  color: #8a5300;
}

.ac-tag-error {
  background: #fdecec;
  color: #b02525;
}

.ac-tag-neutral {
  background: #f0f0f0;
  color: #4a4a4a;
}

/* ---------- details ---------- */
.ac-detail-head {
  align-items: flex-start;
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  justify-content: space-between;
}

.ac-detail-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 6px;
}

.ac-banner {
  background: #fdf6e8;
  border: 1px solid #f0d9a8;
  border-radius: 8px;
  display: flex;
  gap: 12px;
  margin: 20px 0;
  padding: 16px 20px;
}

.ac-banner p {
  color: #5c4a20;
  font-size: 14px;
  margin: 4px 0 0;
}

.ac-banner-mark {
  color: #8a5300;
  font-weight: 700;
}

.ac-detail-grid {
  align-items: start;
  display: grid;
  gap: 20px;
  grid-template-columns: minmax(0, 1fr) 360px;
}

.ac-decision-col {
  position: sticky;
  top: 96px;
}

.ac-decision {
  border-color: var(--ac-blue);
}

.ac-decision .ac-btn-block {
  margin-top: 10px;
}

.ac-decision-split {
  display: grid;
  gap: 10px;
  grid-template-columns: 1fr 1fr;
  margin: 16px 0 4px;
  padding-top: 16px;
  border-top: 1px solid var(--ac-line);
}

.ac-decision-msg {
  background: #f2fafd;
  border-radius: 6px;
  font-size: 13px;
  margin: 12px 0 0;
  padding: 10px 12px;
}

.ac-textarea {
  border: 1px solid var(--ac-line);
  border-radius: 6px;
  font-family: inherit;
  font-size: 14px;
  margin: 16px 0 6px;
  padding: 12px;
  resize: vertical;
  width: 100%;
}

.ac-textarea:focus {
  border-color: var(--ac-blue);
  outline: none;
}

/* ---------- definition list ---------- */
.ac-defs {
  display: grid;
  gap: 2px;
  margin: 16px 0 0;
}

.ac-defs > div {
  border-top: 1px solid #f0f0f0;
  display: grid;
  gap: 12px;
  grid-template-columns: 200px minmax(0, 1fr);
  padding: 10px 0;
}

.ac-defs dt {
  color: var(--ac-ink-soft);
  font-size: 14px;
}

.ac-defs dd {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  font-size: 14px;
  gap: 8px;
  margin: 0;
}

.ac-fpo-fields {
  display: grid !important;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px 12px !important;
}

.ac-fpo-fields label {
  color: var(--ac-ink-soft);
  display: grid;
  font-size: 12px;
  gap: 4px;
  min-width: 0;
}

.ac-fpo-fields input {
  background: #fff;
  border: 1px solid var(--ac-line);
  border-radius: 5px;
  box-sizing: border-box;
  color: var(--ac-ink);
  font: inherit;
  min-width: 0;
  padding: 8px;
  width: 100%;
}

.ac-fpo-fields input:focus {
  border-color: var(--ac-blue);
  outline: 2px solid rgba(0, 115, 171, 0.16);
}

.ac-fpo-fields input:disabled {
  background: #f7f8f9;
  color: var(--ac-ink-soft);
}

.ac-jl {
  background: #eef7fb;
  border-radius: 4px;
  color: var(--ac-blue-dark);
  font-size: 13px;
  padding: 2px 8px;
}

/* ---------- business case ---------- */
.ac-metrics {
  display: grid;
  gap: 16px;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  margin-top: 16px;
}

.ac-metric {
  background: #fafafa;
  border: 1px solid #f0f0f0;
  border-radius: 6px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 14px 16px;
}

.ac-metric-label {
  color: var(--ac-ink-soft);
  font-size: 12px;
  text-transform: uppercase;
}

.ac-metric-value {
  font-size: 20px;
}

.ac-metric-note {
  color: var(--ac-ink-soft);
  font-size: 12px;
}

.ac-case-text {
  color: #3d3d3d;
  font-size: 14px;
  line-height: 1.6;
  margin: 16px 0 0;
}

.ac-doc {
  border-top: 1px solid #f0f0f0;
  margin: 16px 0 0;
  padding-top: 12px;
}

.ac-doc-link {
  align-items: center;
  color: var(--ac-blue-dark);
  display: inline-flex;
  font-size: 14px;
  gap: 8px;
  text-decoration: none;
}

.ac-doc-link:hover {
  text-decoration: underline;
}

.ac-doc-link svg {
  height: 18px;
  width: 18px;
}

.ac-doc-empty {
  color: var(--ac-ink-soft);
  font-size: 13px;
}

/* ---------- approval chain ---------- */
.ac-chain {
  display: grid;
  gap: 0;
  grid-auto-flow: column;
  grid-auto-columns: 1fr;
  list-style: none;
  margin: 28px 0 0;
  overflow-x: auto;
  padding: 0;
}

.ac-chain-step {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 120px;
  position: relative;
  text-align: center;
}

.ac-chain-line {
  background: var(--ac-line);
  height: 2px;
  left: -50%;
  position: absolute;
  top: 15px;
  width: 100%;
}

.ac-chain-step:first-child .ac-chain-line {
  display: none;
}

.ac-chain-line.is-done {
  background: var(--ac-ink);
}

.ac-chain-dot {
  align-items: center;
  background: #fff;
  border: 2px solid var(--ac-line);
  border-radius: 50%;
  color: var(--ac-ink-soft);
  display: flex;
  font-size: 13px;
  height: 32px;
  justify-content: center;
  position: relative;
  width: 32px;
  z-index: 1;
}

.ac-chain-step.is-done .ac-chain-dot {
  background: var(--ac-ink);
  border-color: var(--ac-ink);
  color: #fff;
}

.ac-chain-step.is-current .ac-chain-dot {
  border-color: var(--ac-blue);
  color: var(--ac-blue-dark);
  box-shadow: 0 0 0 4px rgba(66, 176, 213, 0.18);
}

.ac-chain-step.is-conditional .ac-chain-dot {
  border-style: dashed;
}

.ac-chain-name {
  font-size: 13px;
  font-weight: 600;
  margin-top: 10px;
}

.ac-chain-step.is-todo .ac-chain-name,
.ac-chain-step.is-conditional .ac-chain-name {
  color: var(--ac-ink-soft);
  font-weight: 500;
}

.ac-chain-meta {
  color: var(--ac-ink-soft);
  font-size: 12px;
  margin-top: 2px;
}

/* ---------- activity ---------- */
.ac-activity {
  list-style: none;
  margin: 16px 0 0;
  padding: 0;
}

.ac-activity li {
  border-left: 1px solid var(--ac-line);
  margin-left: 6px;
  padding: 0 0 20px 22px;
  position: relative;
}

.ac-activity li:last-child {
  border-left-color: transparent;
  padding-bottom: 0;
}

.ac-activity-dot {
  background: #d6d6d6;
  border-radius: 50%;
  height: 11px;
  left: -6px;
  position: absolute;
  top: 4px;
  width: 11px;
}

.ac-activity li.is-done .ac-activity-dot {
  background: #1a7d3c;
}

.ac-activity li.is-current .ac-activity-dot {
  background: var(--ac-blue);
}

.ac-activity-head {
  font-size: 14px;
  margin: 0;
}

.ac-activity-at {
  color: var(--ac-ink-soft);
}

.ac-activity-note {
  color: var(--ac-ink-soft);
  font-size: 13px;
  margin: 4px 0 0;
}

/* ---------- bottom toggle ---------- */
.ac-switch {
  background: #fff;
  border: 1px solid var(--ac-line);
  border-radius: 999px;
  bottom: 24px;
  box-shadow: 0 6px 24px rgba(0, 0, 0, 0.14);
  display: flex;
  gap: 4px;
  left: 50%;
  padding: 5px;
  position: fixed;
  transform: translateX(-50%);
  z-index: 30;
}

.ac-switch-btn {
  background: none;
  border: none;
  border-radius: 999px;
  color: var(--ac-ink-soft);
  cursor: pointer;
  font-family: inherit;
  font-size: 14px;
  padding: 10px 26px;
  transition: background 0.15s ease, color 0.15s ease;
}

.ac-switch-btn:hover {
  color: var(--ac-ink);
}

.ac-switch-btn.is-active {
  background: var(--ac-ink);
  color: #fff;
}

@media (max-width: 1000px) {
  .ac-detail-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .ac-decision-col {
    position: static;
  }

  .ac-defs > div {
    grid-template-columns: minmax(0, 1fr);
    gap: 2px;
  }

  .ac-fpo-fields {
    grid-template-columns: minmax(0, 1fr);
  }

  .ac-toolbar-actions {
    margin-left: 0;
  }
}
</style>
