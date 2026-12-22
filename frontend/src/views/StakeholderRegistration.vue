<template>
  <PageShell title="Stakeholder Registration" :show-heading="false" :back-to="backTo" back-label="Back to Toll Gates" back-link-to-topbar full-width class="stakeholder-shell">
    <div class="stakeholder-page">
      <div v-if="loading" class="state-message" role="status">Loading stakeholder registry…</div>
      <div v-else-if="error && !registration" class="state-message state-message--error" role="alert">
        <h1>Unable to load Stakeholder Registration</h1><p>{{ error }}</p>
        <button class="button button--outline" type="button" @click="loadData">Retry</button>
      </div>

      <template v-else-if="registration">
        <ProjectEditSessionBar :session="session" />
        <header class="project-header">
          <div class="project-heading">
            <div class="title-line">
              <h1>Stakeholder Registration</h1>
              <span class="status-chip" :class="`status-chip--${statusKey}`" :title="statusKey === 'locked' ? 'All required roles are filled and locked.' : undefined" :tabindex="statusKey === 'locked' ? 0 : undefined">{{ statusLabel }}</span>
            </div>
            <div class="project-meta">
              <strong>{{ registration.projectName }}</strong>
              <span>{{ registration.migrationRequestId }}</span>
              <span>Phase: Initiate</span>
              <span>{{ registration.updatedAt ? `Last saved ${formatDate(registration.updatedAt)}` : 'Not yet saved' }}</span>
            </div>
          </div>
          <div class="header-actions">
            <PermissionsRulesHelp title="Stakeholder Registration">
              <section>
                <h3>Who can view and edit?</h3>
                <ul>
                  <li>Signed-in users can view the registration.</li>
                  <li>Only the project's saved, assigned <strong>Migration Managers</strong> and <strong>Super Admins</strong> can edit or change locks. The Migration Manager assignment need not be locked.</li>
                  <li><strong>Super Admins</strong> may assign all stakeholder roles. Other editors must also satisfy the restricted assignment rules below.</li>
                </ul>
              </section>
              <section>
                <h3>Project Team defaults and manual assignment</h3>
                <ol>
                  <li>Migration Team Managers and Members are Project Team defaults. Select a Project Team member or search the directory directly in a role; selected directory people are added to the team when saved.</li>
                  <li><strong>Migration Manager</strong> defaults to Migration Team records with Role=Manager. Assigned WPM Focals and Super Admins can also search the people directory to assign someone to this project.</li>
                  <li><strong>WPM Focals</strong> are initially selected from all Migration Team records with Role=Wpm_Focal.</li>
                  <li>Select <strong>Save draft</strong> to persist changes. Adding people or changing selections locally is not a database save.</li>
                </ol>
                <p>A project supports up to 100 Project Team members. Unlock a person's assigned roles before removing them from the roster.</p>
              </section>
              <section>
                <h3>Who may change restricted assignments?</h3>
                <p>For editors who are not Super Admins, these additional rules apply to assigned people, notes and applicability:</p>
                <ul>
                  <li v-for="role in allRoles.filter((item) => item.assignmentRule)" :key="role.code">
                    <strong>{{ role.label }}</strong>: assigned by <strong>{{ role.assignmentRule }}</strong>.
                    Your current permission: <strong>{{ registration.assignmentPermissions?.[role.code] ? 'Allowed' : 'Not allowed' }}</strong>.
                  </li>
                  <li>The assigning person's signed-in email must match a Project Team member already assigned and <strong>locked</strong> in the designated assigner role. Save and lock that role first.</li>
                  <li>Other roles can be assigned by an authorised editor. The original Requestor is not exempt unless they are also a Super Admin or an assigned Migration Manager meeting the designated-assigner rule.</li>
                </ul>
              </section>
              <section>
                <h3>Lock, unlock and complete</h3>
                <ul>
                  <li>Use <strong>Save and lock</strong> to save a role and confirm it. Once locked, its people, notes and applicability cannot change until <strong>Unlock</strong> is selected.</li>
                  <li>Only an assigned Migration Manager or Super Admin can lock or unlock a role. Unlocking does not grant permission to change a restricted assignment.</li>
                  <li>All required roles must contain at least one person; required roles cannot be marked <strong>Not applicable</strong>. Optional roles may be marked Not applicable.</li>
                  <li>At least one MSP is required. Enter a unique MSP name and select exactly one Project Team focal for each MSP.</li>
                  <li>After every required role is filled and individually locked, select <strong>Lock Page</strong>. Optional roles need not be locked.</li>
                  <li>Only a manually locked page shows <strong>Secured</strong> on Project Phases and Gantt. Unlocking a required role clears page completion; use <strong>Unlock Page</strong> before changing optional roles or the Project Team.</li>
                  <li>This register has no separate submit or revision-reason step. Existing registrations also require a manual Lock Page.</li>
                  <li>Save, lock and unlock actions record who acted and when in the audit log. Stakeholder registration is not itself a Business Case approval; formal approval permissions and stages remain separate.</li>
                </ul>
              </section>
            </PermissionsRulesHelp>
            <span v-if="error" class="feedback feedback--error" role="alert">{{ error }}</span>
            <span v-if="success" class="feedback feedback--success" role="status">{{ success }}</span>
            <mc-button appearance="neutral" variant="outlined" fit="small" :label="busy === 'export' ? 'Exporting…' : 'Export'" :disabled="Boolean(busy)" @click="exportRegistry" />
            <mc-button appearance="primary" fit="small" :label="busy === 'save' ? 'Saving…' : 'Save draft'" :disabled="Boolean(busy) || !canEditPage" @click="saveDraft" />
          </div>
        </header>

        <section class="registry-panel" aria-labelledby="registry-title">
          <div class="registry-topline">
            <div class="registry-heading">
              <span class="number-badge">1</span>
              <div><h2 id="registry-title">Project Stakeholders</h2><p>Choose Project Team members or search the directory when assigning roles.</p></div>
              <span class="manual-badge">MIXED SOURCES</span>
            </div>
            <div class="registry-actions">
              <strong>{{ filledCount }} of {{ requiredCount }} roles filled</strong>
              <span v-if="unassignedCount" class="summary-badge summary-badge--red">{{ unassignedCount }} to assign</span>
              <span v-if="unlockedCount" class="summary-badge summary-badge--amber">{{ unlockedCount }} to lock</span>
              <mc-button appearance="neutral" variant="outlined" fit="small" :label="pageLocked ? 'Unlock Page' : 'Lock Page'" :disabled="!leaseCanEdit || Boolean(busy) || !registration.permissions?.edit || (!pageLocked && !canLockPage)" @click="togglePageLock" />
              <mc-button appearance="primary" fit="small" label="+ Add person" :disabled="Boolean(busy) || !canEditPage" @click="teamPanelOpen = true" />
            </div>
          </div>

          <div class="completion-strip">
            <div class="completion-copy">
              <span class="completion-percent">{{ progressPercent }}%</span>
              <span class="completion-description"><strong>Role assignment progress</strong><small>{{ filledCount }} of {{ requiredCount }} required roles filled · {{ lockedRequiredCount }} locked</small></span>
            </div>
            <div class="completion-track" role="progressbar" aria-label="Required role assignment progress" :aria-valuemin="0" :aria-valuemax="100" :aria-valuenow="progressPercent">
              <span :style="{ width: `${progressPercent}%` }" />
            </div>
          </div>

          <div class="legend-row">
            <span><i class="legend-dot legend-dot--manual" /> Manual assignment</span>
            <span><i class="legend-dot legend-dot--source" /> Migration Team defaults</span>
            <span><i class="legend-dot legend-dot--locked" /> Locked and confirmed</span>
            <small>Fill and lock required roles, then select Lock Page to secure this artefact.</small>
          </div>

          <div class="role-groups">
            <section v-for="group in registration.groups" :key="group.id" class="role-group">
              <header class="role-group__header"><h3>{{ group.label }}</h3><span>{{ group.roles.length }}</span></header>
              <div class="role-stack">
                <button v-for="role in group.roles" :key="role.code" type="button" class="role-card" :class="roleCardClass(role)" :title="role.assignmentRule ? `Assignment rule: ${role.assignmentRule}` : role.description" @click="openRole(role)">
                  <span class="role-accent" />
                  <span class="role-card__body">
                    <span class="role-card__top"><strong>{{ role.label }}</strong>
                      <span v-if="role.source === 'migration_team'" class="role-state role-state--source">MIGRATION TEAM</span>
                      <span v-else-if="isLocked(role.code)" class="role-state role-state--locked">LOCKED</span>
                      <span v-else-if="isNotApplicable(role.code)" class="role-state role-state--na">N/A</span>
                      <span v-else-if="assignedCount(role)" class="role-state role-state--draft">DRAFT</span>
                      <span v-else class="role-state role-state--empty">{{ role.required ? 'TO ASSIGN' : 'OPTIONAL' }}</span>
                    </span>
                    <span v-if="isNotApplicable(role.code)" class="role-person-empty">Not applicable</span>
                    <span v-else-if="peopleForRole(role).length" class="role-people">
                      <span v-for="person in peopleForRole(role).slice(0, 3)" :key="person.id" class="role-person">
                        <span class="avatar" :style="avatarStyle(person)">{{ initials(person.fullName) }}</span>{{ person.fullName }}
                      </span>
                      <span v-if="peopleForRole(role).length > 3" class="more-count">+{{ peopleForRole(role).length - 3 }}</span>
                    </span>
                    <span v-else-if="role.code === 'migration_manager'" class="role-person-empty">No Migration Manager selected</span>
                    <span v-else-if="role.code === 'wpm_focals'" class="role-person-empty">No WPM Focal selected</span>
                    <span v-else class="role-person-empty">+ Assign Project Team person</span>
                    <span v-if="role.assignmentRule" class="nomination-hint">Assigned by {{ role.assignmentRule }}</span>
                    <span class="role-card__foot"><span>{{ role.code === 'migration_manager' ? 'Migration Team · Manager' : role.code === 'wpm_focals' ? 'Migration Team · Wpm_Focal' : role.multiple ? 'Multiple people' : 'One focal' }}</span><span>{{ role.required ? 'Required' : 'If applicable' }}</span></span>
                  </span>
                  <span class="role-chevron" aria-hidden="true">›</span>
                </button>
              </div>
            </section>
          </div>
        </section>

        <section class="support-grid">
          <article class="support-panel">
            <header class="support-header">
              <div class="support-title"><span class="number-badge">5</span><h2>MSP Focals</h2><span class="neutral-badge">{{ mspRows.length }} MSP{{ mspRows.length === 1 ? '' : 's' }}</span></div>
              <button class="text-button" type="button" @click="openRole(roleByCode.msp_focals)">Edit MSP focals</button>
            </header>
            <div v-if="mspRows.length" class="table-scroll">
              <table class="msp-table"><thead><tr><th>MSP</th><th>Focal</th><th>Status</th></tr></thead>
                <tbody><tr v-for="row in mspRows" :key="row.mspName"><td>{{ row.mspName }}</td><td>{{ personById(row.personIds[0])?.fullName || 'To assign' }}</td><td>{{ isLocked('msp_focals') ? 'Locked' : 'Draft' }}</td></tr></tbody>
              </table>
            </div>
            <div v-else class="empty-panel"><strong>No MSP focals added</strong><span>Add at least one MSP and select one Project Team focal for each.</span></div>
          </article>

          <article class="support-panel">
            <header class="support-header">
              <div class="support-title"><span class="number-badge">6</span><h2>Change Log</h2><span class="neutral-badge">AUDIT</span></div>
              <button class="text-button" type="button" :aria-expanded="auditExpanded" aria-controls="stakeholder-change-log" @click="auditExpanded = !auditExpanded">{{ auditExpanded ? 'Hide records' : 'Show records' }}</button>
            </header>
            <div id="stakeholder-change-log" v-show="auditExpanded">
              <div v-if="registration.auditLog.length" class="audit-list">
                <div v-for="(entry, index) in [...registration.auditLog].reverse().slice(0, 8)" :key="`${entry.at}-${index}`" class="audit-row">
                  <time>{{ formatDate(entry.at) }}</time><strong>{{ entry.by }}</strong><span>{{ entry.details || auditLabel(entry) }}</span>
                </div>
              </div>
              <p v-else class="empty-audit">Changes will appear here after the first save.</p>
            </div>
          </article>
        </section>
      </template>

      <Teleport to="body">
      <div v-if="activeRole" class="drawer-backdrop" @click.self="closeRole">
        <aside class="drawer" aria-labelledby="role-editor-title">
          <header class="drawer-header">
            <div><p class="eyebrow">{{ activeRole.required ? 'Required role' : 'If applicable' }}</p><h2 id="role-editor-title">Edit stakeholder: {{ activeRole.label }}</h2><span class="drawer-source">{{ activeRole.code === 'migration_manager' ? 'SOURCE: MIGRATION TEAM · MANAGER' : activeRole.code === 'wpm_focals' ? 'SOURCE: MIGRATION TEAM · WPM_FOCAL' : 'SOURCE: PROJECT TEAM OR DIRECTORY' }}</span></div>
            <button class="close-button" type="button" aria-label="Close editor" @click="closeRole">×</button>
          </header>
          <div class="drawer-content">
            <p class="role-description">{{ activeRole.description }}</p>
            <div class="assignment-rule-note">
              <span class="assignment-rule-note__label">Assignment rule</span>
              <strong>{{ activeRole.code === 'migration_manager' ? 'Defaulted from Migration Team (Role=Manager)' : activeRole.code === 'wpm_focals' ? 'Defaulted from Migration Team (Role=Wpm_Focal)' : activeRole.assignmentRule ? `Assigned by ${activeRole.assignmentRule}` : 'Select from the Project Team or directory' }}</strong>
              <small v-if="activeRole.assignmentRule">The assigning person must already be assigned and locked in the specified role.</small>
              <small v-else-if="activeRole.code === 'migration_manager'">Search the people directory by name or email, or select a Migration Team Manager. Changes here do not modify Migration Team.</small>
              <small v-else-if="activeRole.code === 'wpm_focals'">Choose from all Migration Team records with Role=Wpm_Focal. Changes here do not modify Migration Team.</small>
              <small v-else>Any authorized project editor can select a Project Team member or search the directory.</small>
            </div>
            <div v-if="!registration.permissions?.edit" class="assignment-readonly-note">Only an assigned Migration Manager or Super Admin can edit this registration.</div>
            <div v-else-if="pageLocked" class="assignment-readonly-note">The page is locked. Unlock the page before editing.</div>
            <div v-else-if="activeRole.code === 'migration_manager' && !assignmentPermissions.migration_manager" class="assignment-readonly-note">Only an assigned WPM Focal or Super Admin can change this assignment.</div>
            <div v-else-if="activeRole.code !== 'migration_manager' && !canEditActiveRole" class="assignment-readonly-note">You can view this role, but only a locked {{ activeRole.assignmentRule }} can change its assignment.</div>
            <div v-if="isLocked(activeRole.code)" class="locked-notice">Locked by {{ activeAssignment.lockedBy }}. Unlock before changing assigned people.</div>

            <template v-if="activeRole.code === 'msp_focals'">
              <div class="section-row"><div><h3>MSP assignments</h3><p>Select a Project Team focal or search the directory for each MSP.</p></div><button class="button button--small button--outline" type="button" :disabled="isLocked(activeRole.code) || !canEditActiveRole" @click="addMspRow">+ Add MSP</button></div>
              <div v-for="(row, index) in activeAssignment.mspRows" :key="row.localId || index" class="msp-edit-row">
                <label class="field-label">MSP name<input v-model="row.mspName" type="text" placeholder="e.g. MSP A" :disabled="isLocked(activeRole.code) || !canEditActiveRole" /></label>
                <div class="msp-focal"><span class="field-label">Focal</span><strong>{{ roleTeamMembers.find((person) => person.id === row.personIds[0])?.fullName || 'No focal selected' }}</strong><button class="text-button" type="button" :disabled="isLocked(activeRole.code) || !canEditActiveRole" :aria-expanded="roleDirectoryMspIndex === index" @click="toggleMspPicker(index)">{{ roleDirectoryMspIndex === index ? 'Close' : row.personIds.length ? 'Change' : 'Select' }}</button><button v-if="row.personIds.length" class="remove-link" type="button" :disabled="isLocked(activeRole.code) || !canEditActiveRole" @click="setMspPerson(row, '')">Clear</button></div>
                <button class="remove-link" type="button" :disabled="isLocked(activeRole.code) || !canEditActiveRole" @click="removeMspRow(index)">Remove</button>
                <div v-if="roleDirectoryMspIndex === index" class="msp-picker">
                  <label class="search-box"><span class="sr-only">Search focal for MSP {{ index + 1 }}</span><input v-model="memberQuery" type="search" autocomplete="off" placeholder="Search Project Team or directory by name or email…" :disabled="isLocked(activeRole.code) || !canEditActiveRole" /></label>
                  <div v-if="filteredTeamMembers.length || availableDirectoryPeople.length" class="member-picker">
                    <label v-for="person in filteredTeamMembers" :key="person.id" class="member-option" :class="{ 'member-option--selected': row.personIds.includes(person.id) }">
                      <input type="radio" :name="`msp-focal-${index}`" :checked="row.personIds.includes(person.id)" :disabled="isLocked(activeRole.code) || !canEditActiveRole" @change="selectMspPerson(row, person.id)" />
                      <span class="avatar" :style="avatarStyle(person)">{{ initials(person.fullName) }}</span><span class="member-copy"><strong>{{ person.fullName }}</strong><small>{{ person.email }}</small></span>
                    </label>
                    <label v-for="person in availableDirectoryPeople" :key="`directory-${person.id}`" class="member-option">
                      <input type="radio" :name="`msp-focal-${index}`" :disabled="!person.mail || roleTeamMembers.length >= 100 || isLocked(activeRole.code) || !canEditActiveRole" @change="assignDirectoryPerson(person)" />
                      <span class="avatar" :style="avatarStyle({ email: person.mail || '', id: String(person.id) })">{{ initials(person.displayName || person.mail) }}</span><span class="member-copy"><strong>{{ person.displayName || person.mail || 'Unknown person' }}</strong><small>{{ person.mail || 'No email address' }} · Directory</small></span>
                    </label>
                  </div>
                  <p v-if="memberQuery.trim().length === 1" class="directory-message">Enter at least 2 characters to search the directory.</p>
                  <p v-if="availableDirectoryPeople.length && roleTeamMembers.length >= 100" class="directory-message">A project can have at most 100 Project Team members.</p>
                  <p v-if="roleDirectoryLoading" class="directory-message" role="status">Searching directory…</p>
                  <p v-if="roleDirectoryError" class="directory-message directory-message--error" role="alert">{{ roleDirectoryError }}</p>
                  <div v-if="!filteredTeamMembers.length && !availableDirectoryPeople.length && !roleDirectoryLoading && !roleDirectoryError" class="empty-picker"><strong>{{ memberQuery.trim() ? 'No matching person' : 'Project Team is empty' }}</strong><span>Search the directory to assign someone.</span></div>
                </div>
              </div>
              <p v-if="!activeAssignment.mspRows.length" class="empty-picker">No MSP entries yet.</p>
            </template>

            <template v-else>
              <label v-if="!activeRole.required" class="na-option"><input v-model="activeAssignment.notApplicable" type="checkbox" :disabled="isLocked(activeRole.code) || !canEditActiveRole" /> Not applicable</label>
              <template v-if="!activeAssignment.notApplicable">
                <div class="section-row"><div><h3>Assigned people</h3><p>{{ activeRole.code === 'migration_manager' ? 'Select one or more managers or search the people directory.' : activeRole.source === 'migration_team' && managerCandidateScope === 'migration_team' ? 'Select one or more Manager records.' : 'Select a Project Team member or search the directory by name or email.' }}</p></div><span class="neutral-badge">{{ activeAssignment.personIds.length }} selected</span></div>
                <label class="search-box"><span class="sr-only">{{ activeRole.code === 'migration_manager' ? 'Search Migration Managers by name or email' : 'Search assignment candidates' }}</span><input v-model="memberQuery" type="search" autocomplete="off" :disabled="activeRole.code !== 'migration_manager' && !canEditActiveRole" :placeholder="activeRole.code === 'migration_manager' ? 'Search Migration Managers by name or email…' : activeRole.source === 'migration_team' && managerCandidateScope === 'migration_team' ? 'Search Migration Managers…' : 'Search Project Team or directory by name or email…'" /></label>
                <div v-if="filteredTeamMembers.length || availableDirectoryPeople.length" class="member-picker">
                  <label v-for="person in filteredTeamMembers" :key="person.id" class="member-option" :class="{ 'member-option--selected': activeAssignment.personIds.includes(person.id) }">
                    <input :type="activeRole.multiple ? 'checkbox' : 'radio'" :name="`stakeholder-${activeRole.code}`" :checked="activeAssignment.personIds.includes(person.id)" :disabled="isLocked(activeRole.code) || !canEditActiveRole" @change="togglePerson(person.id, $event.target.checked)" />
                    <span class="avatar" :style="avatarStyle(person)">{{ initials(person.fullName) }}</span>
                    <span class="member-copy"><strong>{{ person.fullName }}</strong><small>{{ person.email }}<template v-if="person.organization"> · {{ person.organization }}</template><template v-if="person.location"> · {{ person.location }}</template></small></span>
                  </label>
                  <label v-for="person in availableDirectoryPeople" :key="`directory-${person.id}`" class="member-option">
                    <input :type="activeRole.multiple ? 'checkbox' : 'radio'" :name="`stakeholder-${activeRole.code}`" :disabled="!person.mail || roleTeamMembers.length >= 100 || isLocked(activeRole.code) || !canEditActiveRole" @change="assignDirectoryPerson(person)" />
                    <span class="avatar" :style="avatarStyle({ email: person.mail || '', id: String(person.id) })">{{ initials(person.displayName || person.mail) }}</span>
                    <span class="member-copy"><strong>{{ person.displayName || person.mail || 'Unknown person' }}</strong><small>{{ person.mail || 'No email address' }} · Directory</small></span>
                  </label>
                </div>
                <p v-if="canSearchRoleDirectory && memberQuery.trim().length === 1" class="directory-message">Enter at least 2 characters to search the directory.</p>
                <p v-if="availableDirectoryPeople.length && roleTeamMembers.length >= 100" class="directory-message">A project can have at most 100 Project Team members.</p>
                <p v-if="roleDirectoryLoading" class="directory-message" role="status">Searching directory…</p>
                <p v-if="roleDirectoryError" class="directory-message directory-message--error" role="alert">{{ roleDirectoryError }}</p>
                <div v-if="!filteredTeamMembers.length && !availableDirectoryPeople.length && !roleDirectoryLoading && !roleDirectoryError" class="empty-picker"><strong>{{ memberQuery.trim() ? 'No matching person' : canSearchRoleDirectory ? 'Project Team is empty' : 'No Manager records available' }}</strong><span>{{ canSearchRoleDirectory ? 'Search the directory to assign someone.' : 'Add Manager records in the Migration Team table.' }}</span></div>
              </template>
            </template>

            <p v-if="error" class="directory-message directory-message--error" role="alert">{{ error }}</p>
            <label class="field-label notes-field">Notes (optional)<textarea v-model="activeAssignment.notes" rows="3" placeholder="Add a note…" :disabled="isLocked(activeRole.code) || !canEditActiveRole" /></label>
            <div class="drawer-note">{{ activeRole.code === 'migration_manager' ? 'The selected Migration Managers are saved only for this project.' : activeRole.source === 'migration_team' && managerCandidateScope === 'migration_team' ? 'Migration Manager options come from the Migration Team table. The selected assignment is saved only for this project.' : 'Directory selections are added to the Project Team when saved. Locked stakeholders are used for approvals and notifications.' }}</div>
          </div>
          <footer class="drawer-footer">
            <button class="button button--outline" type="button" :disabled="Boolean(busy)" @click="closeRole">Cancel</button>
            <button v-if="isLocked(activeRole.code)" class="button button--outline" type="button" :disabled="!leaseCanEdit || Boolean(busy) || !registration.permissions?.edit || (pageLocked && !activeRole.required)" @click="unlockRole">Unlock</button>
            <button class="button button--outline" type="button" :disabled="Boolean(busy) || isLocked(activeRole.code) || !canEditActiveRole" @click="saveDraft">Save draft</button>
            <button v-if="!isLocked(activeRole.code)" class="button button--primary" type="button" :disabled="Boolean(busy) || !canEditActiveRole || !isRoleFilled(activeRole, activeAssignment)" @click="saveAndLock">Save and lock</button>
          </footer>
        </aside>
      </div>

      <div v-if="teamPanelOpen" class="drawer-backdrop drawer-backdrop--top" @click.self="teamPanelOpen = false">
        <aside class="drawer drawer--team" aria-labelledby="team-editor-title">
          <header class="drawer-header"><div><p class="eyebrow">Project roster</p><h2 id="team-editor-title">Project Team</h2><span class="drawer-source">{{ teamMembers.length }} people · {{ registration.migrationTeamMemberCount }} Migration Team defaults</span></div><button class="close-button" type="button" aria-label="Close Project Team" @click="teamPanelOpen = false">×</button></header>
          <div class="drawer-content">
            <p class="role-description">Migration Team Managers and Members are included as defaults. You can also add people manually or select them from a role's directory search.</p>
            <p v-if="registration.migrationTeamDefaultsPending && registration.migrationTeamMemberCount" class="directory-message">These defaults are not saved yet. Select Save Project Team or Save draft to keep them.</p>
            <form v-if="canEditPage" class="team-form" @submit.prevent="addTeamMember">
              <div class="directory-lookup">
                <label class="field-label">Search directory by name or email<input v-model="directoryQuery" type="search" autocomplete="off" placeholder="Enter a full name or email" /></label>
                <button class="button button--outline" type="button" :disabled="directoryLoading" @click="searchDirectory">
                  {{ directoryLoading ? 'Searching…' : 'Search' }}
                </button>
              </div>
              <p v-if="directoryError" class="directory-message directory-message--error" role="alert">{{ directoryError }}</p>
              <div v-if="directorySearched" class="directory-results" aria-live="polite">
                <button
                  v-for="person in directoryResults"
                  :key="person.id"
                  class="directory-result"
                  type="button"
                  :disabled="person.alreadyInTeam || !person.mail"
                  @click="selectDirectoryPerson(person)"
                >
                  <span><strong>{{ person.displayName }}</strong><small>{{ person.mail || 'No email address' }}</small></span>
                  <span class="directory-result__action">{{ person.alreadyInTeam ? 'Already added' : 'Select' }}</span>
                </button>
                <p v-if="!directoryResults.length" class="directory-message">No directory matches found.</p>
              </div>
              <label class="field-label">Full name<input v-model="newMember.fullName" required type="text" autocomplete="name" /></label>
              <label class="field-label">Email<input v-model="newMember.email" required type="email" autocomplete="email" /></label>
              <label class="field-label">Title<input v-model="newMember.title" type="text" /></label>
              <div class="form-pair"><label class="field-label">Organization<input v-model="newMember.organization" type="text" /></label><label class="field-label">Location<input v-model="newMember.location" type="text" /></label></div>
              <button class="button button--primary" type="submit">Add to Project Team</button>
            </form>
            <h3 class="roster-heading">Current Project Team</h3>
            <div v-if="teamMembers.length" class="team-roster">
              <div v-for="person in teamMembers" :key="person.id" class="roster-person"><span class="avatar" :style="avatarStyle(person)">{{ initials(person.fullName) }}</span><span class="member-copy"><strong>{{ person.fullName }}</strong><small>{{ person.email }}<template v-if="person.title"> · {{ person.title }}</template></small></span><button v-if="canEditPage" class="remove-link" type="button" :disabled="isMemberLocked(person.id)" :title="isMemberLocked(person.id) ? 'Unlock assigned roles before removing this person.' : 'Remove from Project Team'" @click="removeTeamMember(person.id)">Remove</button></div>
            </div>
            <p v-else class="empty-picker">No Project Team members yet.</p>
          </div>
          <footer class="drawer-footer"><button class="button button--outline" type="button" @click="teamPanelOpen = false">Close</button><button v-if="canEditPage" class="button button--primary" type="button" :disabled="Boolean(busy)" @click="saveDraft">Save Project Team</button></footer>
        </aside>
      </div>
      </Teleport>
    </div>
  </PageShell>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'
import { writeFile } from 'xlsx'
import { buildStakeholderWorkbook } from '../utils/stakeholderRegistrationExport.js'
import PageShell from '../components/PageShell.vue'
import ProjectEditSessionBar from '../components/ProjectEditSessionBar.vue'
import { useArtefactEditSession } from '../composables/useArtefactEditSession.js'
import { useUnsavedChanges } from '../composables/useUnsavedChanges.js'
import PermissionsRulesHelp from '../components/PermissionsRulesHelp.vue'
import { useTopbarNotice } from '../composables/useTopbarNotice.js'
import { useDirectorySearch } from '../composables/useDirectorySearch.js'
import '@maersk-global/mds-components-core/mc-button'
import '@maersk-global/mds-components-core/mc-icon'

const route = useRoute()
const projectId = computed(() => String(route.params.id || ''))
const backTo = computed(() => `/toll-gates?project=${encodeURIComponent(projectId.value)}`)
const registration = ref(null)
const loading = ref(true)
const busy = ref('')
const error = ref('')
const success = ref('')
const activeRole = ref(null)
const roleDraft = ref(null)
const managerCandidateScope = ref('migration_team')
const teamPanelOpen = ref(false)
const auditExpanded = ref(false)
const memberQuery = ref('')
const newMember = ref(emptyMember())
const directoryQuery = ref('')
const directoryResults = ref([])
const directorySearched = ref(false)
const directoryLoading = ref(false)
const directoryError = ref('')
const {
  results: roleDirectoryResults, searched: roleDirectorySearched,
  loading: roleDirectoryLoading, error: roleDirectoryError,
  reset: clearRoleDirectoryResults, schedule: scheduleRoleDirectory,
} = useDirectorySearch(computed(() => `/api/migration-dashboard/projects/${projectId.value}/stakeholder-registration/people/`))
const roleDirectoryMspIndex = ref(null)
const pendingRoleMembers = ref([])

const teamMembers = computed(() => registration.value?.teamMembers || [])
const roleTeamMembers = computed(() => [...teamMembers.value, ...pendingRoleMembers.value])
const allRoles = computed(() => (registration.value?.groups || []).flatMap((group) => group.roles || []))
const roleByCode = computed(() => Object.fromEntries(allRoles.value.map((role) => [role.code, role])))
const requiredRoles = computed(() => allRoles.value.filter((role) => role.required))
const requiredCount = computed(() => requiredRoles.value.length)
const filledCount = computed(() => requiredRoles.value.filter((role) => isRoleFilled(role)).length)
const lockedRequiredCount = computed(() => requiredRoles.value.filter((role) => isRoleFilled(role) && isLocked(role.code)).length)
const progressPercent = computed(() => requiredCount.value ? Math.round((filledCount.value / requiredCount.value) * 100) : 0)
const unassignedCount = computed(() => requiredCount.value - filledCount.value)
const unlockedCount = computed(() => allRoles.value.filter((role) => isRoleFilled(role) && !isLocked(role.code)).length)
const pageLocked = computed(() => Boolean(registration.value?.pageLockedAt))
const canEditPage = computed(() => leaseCanEdit.value && Boolean(registration.value?.permissions?.edit) && !pageLocked.value)
const canLockPage = computed(() => requiredCount.value > 0 && lockedRequiredCount.value === requiredCount.value)
const mspRows = computed(() => registration.value?.assignments?.msp_focals?.mspRows || [])
const directoryMatchEmails = computed(() => new Set(roleDirectoryResults.value.map((person) =>
  (person.mail || '').trim().toLowerCase()
).filter(Boolean)))
const migrationManagerCandidates = computed(() => {
  const options = registration.value?.migrationManagerOptions || []
  const selected = new Set(activeAssignment.value.personIds)
  const byEmail = new Map(options.map((person) => [person.email.toLowerCase(), person]))
  for (const person of roleTeamMembers.value) {
    const email = person.email.toLowerCase()
    if (selected.has(person.id) || (!byEmail.has(email) && directoryMatchEmails.value.has(email))) {
      byEmail.set(email, person)
    }
  }
  return [...byEmail.values()]
})
const assignmentCandidates = computed(() =>
  activeRole.value?.source === 'migration_team'
    ? activeRole.value.code === 'wpm_focals'
      ? registration.value?.wpmFocalOptions || []
      : migrationManagerCandidates.value
    : roleTeamMembers.value
)
const canSearchRoleDirectory = computed(() => activeRole.value?.source !== 'migration_team'
  || (activeRole.value?.code === 'migration_manager' && canEditActiveRole.value && !isLocked('migration_manager'))
  || (registration.value?.isSuperAdmin && managerCandidateScope.value === 'project_team'))
const filteredTeamMembers = computed(() => {
  const query = memberQuery.value.trim().toLowerCase()
  if (!query) return assignmentCandidates.value
  if (activeRole.value?.code === 'migration_manager' && managerCandidateScope.value === 'migration_team') {
    const terms = query.split(/\s+/)
    return assignmentCandidates.value.filter((person) => {
      const nameAndEmail = `${person.fullName} ${person.email}`.toLowerCase()
      return terms.every((term) => nameAndEmail.includes(term))
        || directoryMatchEmails.value.has(person.email.toLowerCase())
    })
  }
  return assignmentCandidates.value.filter((person) =>
    `${person.fullName} ${person.email} ${person.organization} ${person.location}`.toLowerCase().includes(query)
    || (canSearchRoleDirectory.value && directoryMatchEmails.value.has(person.email.trim().toLowerCase()))
  )
})
const availableDirectoryPeople = computed(() => {
  if (!canSearchRoleDirectory.value || !roleDirectorySearched.value) return []
  const candidates = activeRole.value?.code === 'migration_manager' ? migrationManagerCandidates.value : roleTeamMembers.value
  const emails = new Set(candidates.map((person) => person.email.trim().toLowerCase()))
  return roleDirectoryResults.value.filter((person) => {
    const email = (person.mail || '').trim().toLowerCase()
    if (email && emails.has(email)) return false
    if (email) emails.add(email)
    return true
  })
})
const activeAssignment = computed(() => roleDraft.value || { personIds: [], mspRows: [], notes: '', notApplicable: false })
const assignmentPermissions = computed(() => registration.value?.assignmentPermissions || {})
const canEditActiveRole = computed(() => canEditPage.value && (
  activeRole.value?.assignmentRule || activeRole.value?.code === 'migration_manager'
    ? assignmentPermissions.value[activeRole.value.code] === true
    : true
))
const statusKey = computed(() => {
  if (registration.value?.status === 'secured') return 'locked'
  return registration.value?.status === 'in_progress' ? 'progress' : 'not-started'
})
const statusLabel = computed(() => statusKey.value === 'locked' ? 'LOCKED' : statusKey.value === 'progress' ? 'IN PROGRESS' : 'NOT STARTED')
useTopbarNotice(computed(() => {
  if (!registration.value || loading.value) return null
  const missing = requiredRoles.value.filter(role => !isRoleFilled(role))
  const unlocked = requiredRoles.value.filter(role => isRoleFilled(role) && !isLocked(role.code))
  const blockers = []
  if (missing.length) blockers.push({ key: 'missing', message: `Assign required roles: ${missing.map(role => role.label).join(', ')}.` })
  if (unlocked.length) blockers.push({ key: 'unlocked', message: `Lock required roles: ${unlocked.map(role => role.label).join(', ')}.` })
  if (!blockers.length && !pageLocked.value) blockers.push({ key: 'page', message: 'Select Lock Page to complete this registration.' })
  return blockers.length ? { heading: 'Stakeholder Registration needs attention', blockersHeading: 'Requirements for completion', blockers } : null
}))

function emptyMember() {
  return { fullName: '', email: '', title: '', organization: '', location: '' }
}

function clone(value) {
  return JSON.parse(JSON.stringify(value))
}

function assignmentFor(roleCode) {
  return registration.value?.assignments?.[roleCode] || { personIds: [], mspRows: [], notes: '', notApplicable: false, lockedAt: '', lockedBy: '' }
}

function isLocked(roleCode) {
  return Boolean(assignmentFor(roleCode).lockedAt)
}

function isNotApplicable(roleCode) {
  return Boolean(assignmentFor(roleCode).notApplicable)
}

function isRoleFilled(role, assignment = assignmentFor(role.code)) {
  if (assignment.notApplicable) return !role.required
  if (role.code === 'msp_focals') return assignment.mspRows.length > 0 && assignment.mspRows.every((row) => row.personIds?.length === 1)
  return assignment.personIds.length > 0
}

function assignedCount(role) {
  const assignment = assignmentFor(role.code)
  if (assignment.notApplicable) return 0
  if (role.code === 'msp_focals') return assignment.mspRows.reduce((total, row) => total + (row.personIds?.length || 0), 0)
  return assignment.personIds.length
}

function personById(id) {
  return teamMembers.value.find((person) => person.id === id)
}

function peopleForRole(role) {
  const assignment = assignmentFor(role.code)
  const ids = role.code === 'msp_focals' ? assignment.mspRows.flatMap((row) => row.personIds || []) : assignment.personIds
  return ids.map((id) =>
    teamMembers.value.find((person) => person.id === id)
      || registration.value?.migrationManagerOptions?.find((person) => person.id === id)
      || registration.value?.wpmFocalOptions?.find((person) => person.id === id)
  ).filter(Boolean)
}

function roleCardClass(role) {
  return { 'role-card--locked': isLocked(role.code), 'role-card--empty': !isRoleFilled(role), 'role-card--optional': !role.required }
}

function openRole(role) {
  if (!role) return
  activeRole.value = role
  managerCandidateScope.value = 'migration_team'
  roleDraft.value = clone(assignmentFor(role.code))
  memberQuery.value = ''
  pendingRoleMembers.value = []
  resetRoleDirectory()
  error.value = ''
}

function closeRole() {
  activeRole.value = null
  roleDraft.value = null
  memberQuery.value = ''
  pendingRoleMembers.value = []
  resetRoleDirectory()
}

function resetRoleDirectory() {
  clearRoleDirectoryResults()
  roleDirectoryMspIndex.value = null
}

function toggleMspPicker(index) {
  const opening = roleDirectoryMspIndex.value !== index
  resetRoleDirectory()
  memberQuery.value = ''
  if (opening) roleDirectoryMspIndex.value = index
}

function switchManagerCandidateScope() {
  managerCandidateScope.value = managerCandidateScope.value === 'project_team' ? 'migration_team' : 'project_team'
  memberQuery.value = ''
  resetRoleDirectory()
}

function assignDirectoryPerson(person) {
  if (!activeRole.value || !roleDraft.value || !person.mail || isLocked(activeRole.value.code) || !canEditActiveRole.value) return
  const email = person.mail.trim().toLowerCase()
  let member = roleTeamMembers.value.find((item) => item.email.trim().toLowerCase() === email)
  if (!member) {
    if (roleTeamMembers.value.length >= 100) {
      roleDirectoryError.value = 'A project can have at most 100 Project Team members.'
      return
    }
    member = { ...emptyMember(), id: crypto.randomUUID(), fullName: person.displayName || email, email }
    pendingRoleMembers.value.push(member)
  }
  if (activeRole.value.code === 'msp_focals') {
    const row = roleDraft.value.mspRows[roleDirectoryMspIndex.value]
    if (!row) return
    selectMspPerson(row, member.id)
  } else {
    togglePerson(member.id, true)
  }
}

function togglePerson(personId, checked) {
  if (!activeRole.value || !roleDraft.value) return
  if (activeRole.value.multiple) {
    const selected = new Set(roleDraft.value.personIds)
    if (checked) selected.add(personId)
    else selected.delete(personId)
    roleDraft.value.personIds = [...selected]
  } else {
    roleDraft.value.personIds = checked ? [personId] : []
  }
  roleDraft.value.notApplicable = false
  prunePendingRoleMembers()
}

function prunePendingRoleMembers() {
  const selectedIds = new Set(activeRole.value.code === 'msp_focals'
    ? roleDraft.value.mspRows.flatMap((row) => row.personIds)
    : roleDraft.value.personIds)
  pendingRoleMembers.value = pendingRoleMembers.value.filter((person) => selectedIds.has(person.id))
}

function setMspPerson(row, personId) {
  row.personIds = personId ? [personId] : []
  prunePendingRoleMembers()
}

function selectMspPerson(row, personId) {
  setMspPerson(row, personId)
  resetRoleDirectory()
  memberQuery.value = ''
}

function addMspRow() {
  roleDraft.value.mspRows.push({ localId: crypto.randomUUID(), mspName: '', personIds: [] })
}

function removeMspRow(index) {
  roleDraft.value.mspRows.splice(index, 1)
  prunePendingRoleMembers()
  resetRoleDirectory()
}

function commitRoleDraft() {
  if (!activeRole.value || !roleDraft.value) return
  const selectedIds = new Set(activeRole.value.code === 'msp_focals'
    ? roleDraft.value.mspRows.flatMap((row) => row.personIds)
    : roleDraft.value.personIds)
  registration.value.teamMembers.push(...pendingRoleMembers.value.filter((person) => selectedIds.has(person.id)))
  pendingRoleMembers.value = []
  registration.value.assignments[activeRole.value.code] = clone(roleDraft.value)
}

function isMemberLocked(personId) {
  return Object.entries(registration.value?.assignments || {}).some(([roleCode, assignment]) => {
    if (!assignment.lockedAt) return false
    if (roleCode === 'msp_focals') return assignment.mspRows.some((row) => row.personIds.includes(personId))
    return assignment.personIds.includes(personId)
  })
}

function removeTeamMember(personId) {
  if (isMemberLocked(personId)) return
  registration.value.teamMembers = teamMembers.value.filter((person) => person.id !== personId)
  for (const assignment of Object.values(registration.value.assignments)) {
    assignment.personIds = (assignment.personIds || []).filter((id) => id !== personId)
    for (const row of assignment.mspRows || []) row.personIds = row.personIds.filter((id) => id !== personId)
  }
  if (roleDraft.value) {
    roleDraft.value.personIds = roleDraft.value.personIds.filter((id) => id !== personId)
    for (const row of roleDraft.value.mspRows || []) row.personIds = row.personIds.filter((id) => id !== personId)
  }
}

function addTeamMember() {
  const fullName = newMember.value.fullName.trim()
  const email = newMember.value.email.trim().toLowerCase()
  if (!fullName || !email) return
  if (teamMembers.value.some((person) => person.email.toLowerCase() === email)) {
    error.value = `${email} is already in the Project Team.`
    return
  }
  registration.value.teamMembers.push({ ...newMember.value, id: crypto.randomUUID(), fullName, email })
  newMember.value = emptyMember()
  error.value = ''
  success.value = 'Person added to the Project Team draft.'
}

async function searchDirectory() {
  const query = directoryQuery.value.trim()
  directoryError.value = ''
  directorySearched.value = true
  directoryResults.value = []
  if (query.length < 2) {
    directoryError.value = 'Enter at least 2 characters to search.'
    return
  }

  directoryLoading.value = true
  try {
    const { data } = await axios.get(
      `/api/migration-dashboard/projects/${projectId.value}/stakeholder-registration/people/`,
      { params: { q: query } }
    )
    directoryResults.value = data.rows || []
    if (data.hasMore) directoryError.value = `Showing the first ${directoryResults.value.length} matches. Refine your search for more specific results.`
  } catch (caught) {
    directoryError.value = caught?.response?.data?.error || caught?.response?.data?.detail || caught.message || 'Unable to search the directory.'
  } finally {
    directoryLoading.value = false
  }
}

function selectDirectoryPerson(person) {
  if (person.alreadyInTeam || !person.mail) return
  newMember.value.fullName = person.displayName
  newMember.value.email = person.mail
  directoryResults.value = []
  directorySearched.value = false
  directoryError.value = ''
  success.value = `${person.displayName} selected. Complete any optional details, then add them to the Project Team.`
}

const savedRegistration = ref('')
const registrationDraft = () => JSON.stringify([teamMembers.value, registration.value?.assignments])
const registrationDirty = computed(() => Boolean(registration.value) && (
  savedRegistration.value !== registrationDraft() ||
  Object.values(newMember.value).some(value => value.trim()) ||
  (roleDraft.value && activeRole.value && JSON.stringify(roleDraft.value) !== JSON.stringify(assignmentFor(activeRole.value.code)))
))
const sessionPending = computed(() => loading.value || Boolean(busy.value))
useUnsavedChanges(registrationDirty, sessionPending)
const session = useArtefactEditSession('stakeholder-registration', { reload: loadData, dirty: registrationDirty, pending: sessionPending })
const leaseCanEdit = session.canEdit

function applyRegistration(data) {
  registration.value = {
    ...data,
    teamMembers: data.teamMembers || [],
    migrationManagerOptions: data.migrationManagerOptions || [],
    wpmFocalOptions: data.wpmFocalOptions || [],
    assignments: data.assignments || {},
    auditLog: data.auditLog || []
  }
  savedRegistration.value = registrationDraft()
}

async function loadData() {
  loading.value = true
  error.value = ''
  auditExpanded.value = false
  try {
    const { data } = await axios.get(`/api/migration-dashboard/projects/${projectId.value}/stakeholder-registration/`)
    applyRegistration(data)
    activeRole.value = null
    roleDraft.value = null
    teamPanelOpen.value = false
    newMember.value = emptyMember()
    return true
  } catch (caught) {
    registration.value = null
    error.value = caught?.response?.data?.error || caught?.response?.data?.detail || caught.message || 'Unable to load stakeholder registration.'
    return false
  } finally {
    loading.value = false
  }
}

async function saveDraft() {
  if (!registration.value || busy.value || !canEditPage.value) return false
  commitRoleDraft()
  busy.value = 'save'
  error.value = ''
  success.value = ''
  try {
    const { data } = await session.write('post', `/api/migration-dashboard/projects/${projectId.value}/stakeholder-registration/save/`, {
      action: 'save', revision: registration.value.revision, teamMembers: teamMembers.value, assignments: registration.value.assignments
    })
    applyRegistration(data)
    if (activeRole.value) roleDraft.value = clone(assignmentFor(activeRole.value.code))
    success.value = 'Draft saved.'
    return true
  } catch (caught) {
    error.value = caught?.response?.data?.error || caught?.response?.data?.detail || caught.message || 'Unable to save draft.'
    return false
  } finally {
    busy.value = ''
  }
}

async function runRoleAction(action, roleCode = '') {
  if (!leaseCanEdit.value || busy.value) return
  if ((action === 'lock' || action === 'lock_page') && !(await saveDraft())) return
  busy.value = action
  error.value = ''
  try {
    const { data } = await session.write('post', `/api/migration-dashboard/projects/${projectId.value}/stakeholder-registration/save/`, { action, roleCode, revision: registration.value.revision })
    applyRegistration(data)
    if (activeRole.value) roleDraft.value = clone(assignmentFor(activeRole.value.code))
    success.value = action === 'unlock' ? 'Role unlocked and logged.' : action === 'lock_page' ? 'Page locked.' : action === 'unlock_page' ? 'Page unlocked.' : 'Role locked and logged.'
  } catch (caught) {
    error.value = caught?.response?.data?.error || caught?.response?.data?.detail || caught.message || 'Unable to update lock status.'
  } finally {
    busy.value = ''
  }
}

function saveAndLock() {
  return runRoleAction('lock', activeRole.value?.code)
}

function unlockRole() {
  return runRoleAction('unlock', activeRole.value?.code)
}

function togglePageLock() {
  return runRoleAction(pageLocked.value ? 'unlock_page' : 'lock_page')
}

async function saveTeam() {
  if (await saveDraft()) teamPanelOpen.value = false
}

function exportRegistry() {
  if (!registration.value || busy.value) return
  busy.value = 'export'
  error.value = ''
  success.value = ''
  try {
    const workbook = buildStakeholderWorkbook(registration.value)
    const requestId = String(registration.value.migrationRequestId || projectId.value).replace(/[<>:"/\\|?*\u0000-\u001f]/g, '_')
    writeFile(workbook, `${requestId}-stakeholders.xlsx`, { compression: true })
    success.value = 'Excel export downloaded. Current page draft data is included; no changes were saved.'
  } catch (caught) {
    error.value = `Unable to export stakeholder registration: ${caught.message || 'Please try again.'}`
  } finally {
    busy.value = ''
  }
}

function initials(name) {
  return String(name || '').split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0].toUpperCase()).join('') || '?'
}

function avatarStyle(person) {
  const colors = ['#143754', '#176b87', '#205d4a', '#5c4b85', '#8d4c28']
  const seed = (person.email || person.id || '').split('').reduce((sum, char) => sum + char.charCodeAt(0), 0)
  return { '--avatar-color': colors[seed % colors.length] }
}

function formatDate(value) {
  return value ? new Date(value).toLocaleString('en-GB', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : ''
}

function auditLabel(entry) {
  const label = roleByCode.value[entry.roleCode]?.label
  return `${String(entry.action || '').replaceAll('_', ' ')}${label ? ` · ${label}` : ''}`
}

watch(memberQuery, (query) => {
  clearRoleDirectoryResults()
  if (!activeRole.value || (activeRole.value.code === 'msp_focals' && roleDirectoryMspIndex.value === null) || !canSearchRoleDirectory.value || query.trim().length < 2) return
  scheduleRoleDirectory(query)
}, { flush: 'sync' })
watch(projectId, () => {
  clearRoleDirectoryResults()
  loadData()
}, { immediate: true })
</script>

<style scoped>
.stakeholder-page {
  --ink: #182e3b;
  --muted: #687987;
  --line: #d8e1e8;
  --blue: #006cce;
  --orange: #f08b24;
  --green: #1c8e58;
  color: var(--ink);
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin: 0;
  max-width: none;
  padding: 8px 10px 32px;
  width: 100%;
}

.project-meta,
.header-actions,
.registry-heading,
.registry-actions,
.role-card__top,
.role-person,
.role-card__foot,
.support-header,
.support-title,
.drawer-header,
.drawer-footer,
.section-row,
.member-option,
.roster-person {
  align-items: center;
  display: flex;
}

.text-button { color: var(--blue); text-decoration: none; }
.project-header,.registry-panel,.support-panel { background: #fff; border: 1px solid var(--line); border-radius: 8px; }
.project-header { align-items: center; display: flex; gap: 18px; justify-content: space-between; padding: 15px 19px; }
.project-heading { min-width: 0; }
.title-line { align-items: center; display: flex; flex-wrap: wrap; gap: 12px; }
.title-line h1 { font-family: 'Maersk Headline','Maersk Text',sans-serif; font-size: 25px; line-height: 1.15; margin: 0; }
.status-chip,.manual-badge,.role-state,.neutral-badge,.summary-badge { align-items: center; border-radius: 999px; display: inline-flex; font-size: 9px; font-weight: 800; justify-content: center; letter-spacing: .04em; padding: 5px 9px; white-space: nowrap; }
.status-chip--progress,.status-chip--not-started { background: #eaf2ff; color: #1265c4; }
.status-chip--locked { background: #e6f5ec; color: #187a4b; }
.project-meta { color: var(--muted); flex-wrap: wrap; font-size: 11px; gap: 8px; margin-top: 8px; }
.project-meta span + span::before { color: #a7b2bb; content: '|'; margin-right: 8px; }
.header-actions,.registry-actions { flex-wrap: wrap; gap: 8px; justify-content: flex-end; }
.button { align-items: center; background: #fff; border: 1px solid #cbd6df; border-radius: 5px; color: #253947; cursor: pointer; display: inline-flex; font: inherit; font-size: 11px; font-weight: 650; gap: 7px; justify-content: center; min-height: 35px; padding: 7px 12px; }
.button:disabled,.remove-link:disabled { cursor: not-allowed; opacity: .5; }
.button--primary { background: #0869c7; border-color: #0869c7; color: #fff; }
.button--primary:hover:not(:disabled) { background: #0758a8; }
.button--outline { background: #fff; }
.button--small { min-height: 29px; padding: 5px 9px; }
.feedback { font-size: 10px; max-width: 230px; }
.feedback--error { color: #ad352d; }
.feedback--success { color: #187a4b; }
.registry-panel { padding: 15px; }
.registry-topline { align-items: center; display: flex; flex-wrap: wrap; gap: 15px; justify-content: space-between; }
.registry-heading { gap: 10px; min-width: 260px; }
.number-badge { align-items: center; background: var(--orange); border-radius: 50%; color: #fff; display: inline-flex; flex: 0 0 24px; font-size: 11px; font-weight: 800; height: 24px; justify-content: center; width: 24px; }
.registry-heading h2,.support-title h2 { font-size: 15px; margin: 0; }
.registry-heading p { color: var(--muted); font-size: 10px; margin: 3px 0 0; }
.manual-badge { background: #eaf2ff; color: #1265c4; }
.registry-actions > strong { font-size: 11px; }
.summary-badge--red { background: #fff0f0; color: #bc3d3d; }
.summary-badge--amber { background: #fff4df; color: #a86908; }
.legend-row { align-items: center; border-bottom: 1px solid #e9eef2; color: var(--muted); display: flex; flex-wrap: wrap; font-size: 10px; gap: 14px; margin-top: 12px; padding: 0 0 11px; }
.legend-row > span { align-items: center; display: inline-flex; gap: 6px; }
.legend-row small { margin-left: auto; }
.legend-dot { background: #df8a26; border-radius: 50%; height: 8px; width: 8px; }
.legend-dot--locked { background: var(--green); }
.legend-dot--source { background: #0f766e; }
.role-groups { display: grid; gap: 11px; grid-template-columns: repeat(4,minmax(0,1fr)); padding-top: 13px; }
.role-group { background: #f5f8fb; border: 1px solid #edf1f4; border-radius: 7px; min-width: 0; padding: 10px; }
.role-group__header { align-items: center; color: #294052; display: flex; font-size: 10px; font-weight: 800; justify-content: space-between; letter-spacing: .03em; margin-bottom: 8px; text-transform: uppercase; }
.role-group__header h3 { font-size: inherit; margin: 0; }
.role-group__header span { color: #6e7f8b; }
.role-stack { display: grid; gap: 7px; }
.role-card { align-items: stretch; background: #fff; border: 1px solid #dbe3e9; border-radius: 6px; color: inherit; cursor: pointer; display: flex; min-height: 74px; padding: 0; text-align: left; transition: border-color .15s ease,box-shadow .15s ease; width: 100%; }
.role-card:hover { border-color: #7fb1df; box-shadow: 0 3px 12px #173a5512; }
.role-accent { background: var(--orange); border-radius: 6px 0 0 6px; flex: 0 0 4px; }
.role-card--locked .role-accent { background: var(--green); }
.role-card--optional:not(.role-card--locked) .role-accent { background: #aab6bf; }
.role-card__body { display: flex; flex: 1; flex-direction: column; gap: 7px; min-width: 0; padding: 8px 9px; }
.role-card__top { gap: 6px; justify-content: space-between; }
.role-card__top strong { color: #5b6d7a; font-size: 9px; line-height: 1.3; text-transform: uppercase; }
.role-state { flex-shrink: 0; font-size: 8px; padding: 4px 7px; }
.role-state--locked { background: #e6f5ec; color: #187a4b; }
.role-state--draft { background: #eaf2ff; color: #1265c4; }
.role-state--empty { background: #fff0ed; color: #bd4337; }
.role-state--na { background: #edf1f4; color: #5c6871; }
.role-state--source { background: #e7f4f2; color: #0f766e; }
.role-person { color: #1d3442; font-size: 11px; font-weight: 650; gap: 6px; min-width: 0; }
.avatar { align-items: center; background: var(--avatar-color,#163753); border: 2px solid #fff; border-radius: 50%; color: white; display: inline-flex; flex: 0 0 24px; font-size: 8px; font-weight: 800; height: 24px; justify-content: center; width: 24px; }
.role-person { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.role-person-empty { color: #bd4a3d; font-size: 10px; font-weight: 700; }
.more-count { color: var(--muted); font-size: 10px; margin-left: 30px; }
.role-card__foot { color: #87949d; display: flex; font-size: 8px; justify-content: space-between; margin-top: auto; }
.role-chevron { align-self: center; color: #8a9aa5; font-size: 20px; padding-right: 8px; }
.support-grid { display: grid; gap: 13px; grid-template-columns: minmax(0,.95fr) minmax(0,1.4fr); }
.support-panel { min-width: 0; padding: 13px 15px; }
.support-header { gap: 12px; justify-content: space-between; margin-bottom: 10px; }
.support-title { flex-wrap: wrap; gap: 8px; }
.neutral-badge { background: #edf1f4; color: #687783; font-size: 8px; padding: 4px 8px; }
.support-header small { color: var(--muted); font-size: 9px; }
.table-scroll { overflow-x: auto; }
.msp-table { border-collapse: collapse; font-size: 10px; min-width: 360px; width: 100%; }
.msp-table th { background: #173d5d; color: #fff; padding: 7px; text-align: left; }
.msp-table td { border-bottom: 1px solid #e2e8ed; padding: 8px 7px; }
.empty-panel,.empty-audit { color: var(--muted); font-size: 10px; }
.empty-panel { background: #fff6e7; border-radius: 5px; display: flex; flex-direction: column; gap: 5px; padding: 12px; }
.empty-panel strong { color: #775319; }
.audit-list { display: grid; }
.audit-row { align-items: baseline; border-top: 1px solid #e7edf1; display: grid; gap: 10px; grid-template-columns: 125px minmax(130px,.7fr) minmax(0,1.7fr); padding: 8px 2px; }
.audit-row time,.audit-row span { color: var(--muted); font-size: 9px; }
.audit-row strong { font-size: 9px; }
.state-message { color: var(--muted); font-size: 13px; padding: 36px; }
.state-message--error { background: #fff; border: 1px solid #edc5c1; border-radius: 8px; }
.state-message h1 { color: var(--ink); font-size: 20px; }
.drawer-backdrop { background: #102b3c66; inset: 0; position: fixed; z-index: 3000; }
.drawer-backdrop--top { z-index: 3010; }
.drawer { background: #fff; border-left: 2px solid #0c6dc5; box-shadow: -12px 0 32px #122c3b24; display: flex; flex-direction: column; height: 100%; margin-left: auto; max-width: 610px; width: min(610px,100%); }
.drawer--team { max-width: 550px; }
.drawer-header { align-items: flex-start; border-bottom: 1px solid var(--line); gap: 16px; justify-content: space-between; padding: 20px 22px 15px; }
.eyebrow { color: var(--blue); font-size: 9px; font-weight: 800; letter-spacing: .07em; margin: 0 0 5px; text-transform: uppercase; }
.drawer-header h2 { font-size: 18px; line-height: 1.25; margin: 0 0 5px; }
.drawer-source { color: #6e7e89; font-size: 8px; font-weight: 800; letter-spacing: .05em; }
.close-button { background: transparent; border: 0; color: #647580; cursor: pointer; font-size: 23px; line-height: 1; }
.drawer-content { flex: 1; overflow-y: auto; padding: 16px 22px 22px; }
.role-description { color: var(--muted); font-size: 11px; line-height: 1.5; margin: 0 0 14px; }
.locked-notice,.drawer-note { background: #eaf3ff; border-radius: 5px; color: #34556e; font-size: 10px; line-height: 1.45; margin: 10px 0; padding: 10px 11px; }
.locked-notice { background: #fff4df; color: #845a16; }
.section-row { align-items: flex-start; gap: 10px; justify-content: space-between; margin: 15px 0 9px; }
.section-row h3,.roster-heading { font-size: 12px; margin: 0; }
.section-row p { color: var(--muted); font-size: 9px; margin: 3px 0 0; }
.field-label { color: #435663; display: grid; font-size: 9px; font-weight: 750; gap: 5px; }
.field-label input,.field-label select,.search-box input { border: 1px solid #cbd6de; border-radius: 4px; color: var(--ink); font: inherit; font-size: 11px; min-height: 34px; padding: 7px 9px; width: 100%; }
.field-label input:focus,.field-label select:focus,.search-box input:focus { border-color: #4c95d8; outline: 2px solid #4c95d82a; }
.search-box { display: block; margin-top: 10px; }
.member-picker,.team-roster { border: 1px solid #dce4e9; border-radius: 5px; margin-top: 8px; max-height: 280px; overflow-y: auto; }
.member-option,.roster-person { border-bottom: 1px solid #e8edf1; gap: 9px; padding: 9px; }
.member-option:last-child,.roster-person:last-child { border-bottom: 0; }
.member-option { cursor: pointer; }
.member-option--selected { background: #edf5ff; }
.member-option input,.na-option input { accent-color: #0869c7; flex: 0 0 auto; }
.member-copy { display: flex; flex: 1; flex-direction: column; gap: 3px; min-width: 0; }
.member-copy strong { font-size: 11px; }
.member-copy small { color: var(--muted); font-size: 9px; overflow-wrap: anywhere; }
.empty-picker { background: #f4f7f9; border-radius: 5px; color: var(--muted); display: flex; flex-direction: column; font-size: 10px; gap: 4px; margin: 9px 0; padding: 12px; }
.empty-picker strong { color: var(--ink); }
.add-person-link { margin-top: 6px; }
.na-option { align-items: center; background: #f3f6f8; border-radius: 4px; display: flex; font-size: 11px; gap: 8px; padding: 9px; }
.notes-field { margin-top: 15px; }
.field-label textarea { border: 1px solid #cbd6de; border-radius: 4px; font: inherit; font-size: 11px; padding: 8px; resize: vertical; }
.msp-edit-row { align-items: end; border-bottom: 1px solid #e7edf1; display: grid; gap: 8px; grid-template-columns: .7fr 1.3fr auto; padding: 10px 0; }
.remove-link { background: transparent; border: 0; color: #ad3932; cursor: pointer; font: inherit; font-size: 9px; padding: 7px 3px; }
.drawer-footer { border-top: 1px solid var(--line); flex-wrap: wrap; gap: 7px; justify-content: flex-end; padding: 12px 18px; }
.team-form { background: #f5f8fa; border: 1px solid #e2e9ee; border-radius: 6px; display: grid; gap: 10px; padding: 12px; }
.directory-lookup { align-items: end; display: grid; gap: 8px; grid-template-columns: minmax(0,1fr) auto; }
.directory-results { background: #fff; border: 1px solid #dce4e9; border-radius: 4px; max-height: 190px; overflow-y: auto; }
.directory-result { align-items: center; background: #fff; border: 0; border-bottom: 1px solid #e8edf1; color: var(--ink); cursor: pointer; display: flex; font: inherit; gap: 12px; justify-content: space-between; padding: 9px 10px; text-align: left; width: 100%; }
.directory-result:last-of-type { border-bottom: 0; }
.directory-result:hover:not(:disabled),.directory-result:focus-visible { background: #edf5ff; outline: 0; }
.directory-result:disabled { color: #84919a; cursor: not-allowed; }
.directory-result > span:first-child { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.directory-result strong { font-size: 11px; }
.directory-result small { color: var(--muted); font-size: 9px; overflow-wrap: anywhere; }
.directory-result__action { color: #1265a0; flex: 0 0 auto; font-size: 9px; font-weight: 750; }
.directory-result:disabled .directory-result__action { color: #84919a; }
.directory-message { color: var(--muted); font-size: 10px; margin: 0; padding: 9px 10px; }
.directory-message--error { color: #ad3932; padding: 0; }
.msp-focal { align-items: center; display: flex; flex-wrap: wrap; gap: 5px 8px; min-width: 0; }
.msp-focal .field-label { flex-basis: 100%; }
.msp-focal strong { font-size: 11px; overflow-wrap: anywhere; }
.msp-picker { grid-column: 1 / -1; min-width: 0; }
.form-pair { display: grid; gap: 9px; grid-template-columns: 1fr 1fr; }
.roster-heading { margin: 17px 0 7px; }
.sr-only { clip: rect(0,0,0,0); height: 1px; margin: -1px; overflow: hidden; position: absolute; width: 1px; }

@media (max-width: 1120px) { .role-groups { grid-template-columns: repeat(2,minmax(0,1fr)); } }
@media (max-width: 760px) {
  .stakeholder-page { padding: 4px 0 24px; }
  .project-header,.registry-topline,.support-header { align-items: flex-start; flex-direction: column; }
  .header-actions,.registry-actions { justify-content: flex-start; width: 100%; }
  .role-groups,.support-grid { grid-template-columns: 1fr; }
  .legend-row small { margin-left: 0; }
  .audit-row { gap: 4px 8px; grid-template-columns: 1fr 1fr; }
  .audit-row span { grid-column: 1 / -1; }
  .drawer-header,.drawer-content { padding-left: 15px; padding-right: 15px; }
  .msp-edit-row { grid-template-columns: 1fr; }
}

.status-chip--not-started {
  background: #eef2f6;
  color: #5f7184;
}

.project-header {
  background: linear-gradient(110deg, #fff 0%, #fff 74%, #f7faff 100%);
  border-left-width: 3px;
}

.registry-panel {
  padding: 24px;
}

.registry-topline {
  padding-bottom: 20px;
}

.registry-heading h2 {
  font-size: 20px;
}

.registry-heading p {
  font-size: 13px;
}

.manual-badge {
  align-self: center;
  border: 1px solid #dae8f8;
  font-size: 9px;
  letter-spacing: 0.08em;
}

.registry-actions > strong {
  font-size: 13px;
}

.completion-strip {
  align-items: center;
  background: #f7f9fc;
  border: 1px solid #e7edf4;
  border-radius: 8px;
  display: grid;
  gap: 20px;
  grid-template-columns: minmax(190px, 0.42fr) minmax(0, 1fr);
  margin-top: 17px;
  padding: 12px 16px;
}

.completion-copy {
  align-items: center;
  display: flex;
  gap: 12px;
  min-width: 0;
}

.completion-percent {
  color: #176bb7;
  flex: 0 0 auto;
  font-size: 25px;
  font-weight: 750;
  line-height: 1;
  min-width: 54px;
}

.completion-description {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.completion-description strong {
  color: #29435b;
  font-size: 11px;
}

.completion-description small {
  color: #74849a;
  font-size: 10px;
  line-height: 1.35;
}

.completion-track {
  background: #e3eaf1;
  border-radius: 999px;
  height: 5px;
  overflow: hidden;
}

.completion-track span {
  background: linear-gradient(90deg, #2d8cff, #176bb7);
  border-radius: inherit;
  display: block;
  height: 100%;
  min-width: 0;
  transition: width 0.3s ease;
}

.summary-badge--red {
  background: #fff6e8;
  color: #976517;
}

.role-groups {
  align-items: start;
  gap: 16px;
}

.role-group {
  align-self: start;
  background: #f8fafd;
  border-color: #e7edf4;
  border-radius: 9px;
  box-shadow: none;
  padding: 14px;
}

.role-group__header {
  color: #3b5369;
  font-size: 11px;
  margin-bottom: 12px;
  padding: 0 1px 9px;
}

.role-stack {
  gap: 9px;
}

.role-card {
  border-color: #e2e9f1;
  border-radius: 7px;
  box-shadow: 0 1px 3px rgba(24, 50, 78, 0.035);
  min-height: 92px;
}

.role-card:hover {
  box-shadow: 0 5px 13px rgba(24, 60, 100, 0.075);
  transform: translateY(-1px);
}

.role-card__body {
  gap: 9px;
  padding: 11px 12px 10px;
}

.role-card__top strong {
  color: #405b72;
  font-size: 12px;
  font-weight: 750;
  letter-spacing: 0.01em;
  text-transform: none;
}

.role-state {
  font-size: 8px;
  font-weight: 750;
  letter-spacing: 0.045em;
  padding: 5px 8px;
}

.role-state--empty {
  background: #f3f6f8;
  color: #65798c;
}

.role-person {
  color: #233f58;
  font-size: 12px;
}

.role-person-empty {
  color: #496780;
  font-size: 12px;
  font-weight: 650;
}

.nomination-hint {
  color: #77899b;
  font-family: 'Maersk Text', sans-serif;
  font-size: 9px;
  line-height: 1.3;
}

.role-card__foot {
  color: #72849a;
  font-size: 9px;
}

.role-chevron {
  color: #8294a5;
}

.support-panel {
  padding: 18px 20px;
}

.support-title h2 {
  font-size: 18px;
}

.audit-row time,
.audit-row span,
.audit-row strong {
  font-size: 10px;
}

.drawer {
  border-left: 2px solid #8aaac6;
  box-shadow: -14px 0 38px rgba(16, 37, 66, 0.16);
  max-width: 640px;
  width: min(640px, 100%);
}

.drawer--team {
  max-width: 570px;
}

.drawer-header {
  padding: 25px 27px 19px;
}

.drawer-header h2 {
  font-size: 22px;
  letter-spacing: -0.01em;
}

.drawer-source {
  color: #698099;
  font-size: 9px;
  letter-spacing: 0.07em;
}

.drawer-content {
  padding: 21px 27px 27px;
}

.role-description {
  color: #5e7288;
  font-size: 13px;
  margin-bottom: 20px;
}

.assignment-rule-note {
  background: #f5f8fc;
  border-left: 2px solid #9db5c9;
  border-radius: 4px;
  display: grid;
  gap: 4px;
  margin: 0 0 12px;
  padding: 9px 11px;
}

.assignment-rule-note__label {
  color: #77899b;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.assignment-rule-note strong {
  color: #334d63;
  font-size: 11px;
}

.assignment-rule-note small {
  color: #728397;
  font-size: 9px;
  line-height: 1.4;
}

.assignment-readonly-note {
  background: #fbf6eb;
  border-radius: 4px;
  color: #7b6131;
  font-size: 10px;
  line-height: 1.4;
  margin-bottom: 12px;
  padding: 8px 10px;
}

.section-row h3,
.roster-heading {
  font-size: 14px;
}

.section-row p {
  font-size: 11px;
}

.field-label {
  color: #3c556a;
  font-size: 11px;
  gap: 7px;
}

.field-label input,
.field-label select,
.search-box input,
.field-label textarea {
  border-color: #d3dee8;
  border-radius: 6px;
  font-size: 13px;
  min-height: 42px;
  padding: 9px 11px;
}

.field-label textarea {
  min-height: 86px;
}

.member-picker,
.team-roster {
  border-color: #e1e8ef;
  border-radius: 7px;
  max-height: 340px;
}

.member-option,
.roster-person {
  gap: 11px;
  padding: 12px;
}

.member-option:hover {
  background: #f7faff;
}

.member-option--selected {
  background: #eef5fc;
}

.member-copy strong {
  color: #1f3c55;
  font-size: 13px;
}

.member-copy small {
  font-size: 10px;
}

.empty-picker {
  align-items: flex-start;
  background: #f8fafc;
  border: 1px dashed #d5e0e9;
  border-radius: 7px;
  color: #697d90;
  font-size: 11px;
  line-height: 1.5;
  margin: 11px 0;
  padding: 15px;
}

.empty-picker strong {
  color: #344e65;
  font-size: 12px;
}

.text-button {
  background: transparent;
  border: 0;
  cursor: pointer;
  font: inherit;
  font-size: 11px;
  font-weight: 700;
  padding: 5px 2px;
}

.add-person-link {
  align-items: center;
  background: #f7faff;
  border: 1px dashed #b9cee2;
  border-radius: 6px;
  display: inline-flex;
  margin-top: 10px;
  padding: 9px 12px;
}

.add-person-link:hover:not(:disabled) {
  background: #eef5fc;
  border-color: #8caecc;
}

.na-option {
  background: #f7f9fb;
  border: 1px solid #e5ebf0;
  border-radius: 6px;
  font-size: 12px;
  padding: 12px;
}

.drawer-note {
  background: #f1f6fb;
  color: #506a82;
  font-size: 11px;
  line-height: 1.55;
  margin-top: 20px;
  padding: 13px 14px;
}

.drawer-footer {
  background: #fbfcfe;
  gap: 9px;
  padding: 15px 23px;
}

.team-form {
  background: #f8fafd;
  border-color: #e3eaf1;
  border-radius: 8px;
  gap: 13px;
  padding: 16px;
}

.msp-edit-row {
  padding: 13px 0;
}

@media (max-width: 760px) {
  .registry-panel {
    padding: 16px;
  }

  .role-group {
    padding: 12px;
  }

  .drawer-header,
  .drawer-content {
    padding-left: 17px;
    padding-right: 17px;
  }

  .completion-strip {
    gap: 10px;
    grid-template-columns: 1fr;
    padding: 12px;
  }

  .completion-percent {
    font-size: 22px;
  }
}

.stakeholder-shell {
  background: #fff;
}

.stakeholder-shell :deep(.page-content) {
  padding-left: 24px;
  padding-right: 24px;
}

.stakeholder-page {
  --ink: #102542;
  --muted: #657791;
  --line: #dfe7f0;
  --blue: #1673df;
  --orange: #f28a24;
  --green: #249a69;
  gap: 18px;
  max-width: none;
  padding: 8px 0 40px;
  font-family: var(--mds_brand_typography_text_font-family, 'Maersk Text'), Arial, sans-serif;
}

.stakeholder-page :is(button, input, select, textarea, table) {
  font-family: inherit;
}

.project-header {
  background: transparent;
  border: 0;
  border-radius: 0;
  box-shadow: none;
  min-height: 0;
  padding: 8px 0 0;
}

.title-line {
  gap: 14px;
}

.title-line h1 {
  color: #102542;
  font-size: 29px;
  font-weight: 750;
  letter-spacing: -0.025em;
}

.status-chip {
  font-size: 10px;
  letter-spacing: 0.06em;
  padding: 6px 12px;
}

.project-meta {
  color: #687992;
  font-size: 12px;
  gap: 10px;
  margin-top: 9px;
}

.project-meta strong {
  color: #344b64;
  font-weight: 700;
}

.header-actions {
  gap: 9px;
}

.button {
  border-color: #ced9e5;
  border-radius: 6px;
  font-size: 12px;
  min-height: 39px;
  padding: 8px 15px;
  transition: background-color 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease, transform 0.16s ease;
}

.button--outline:hover:not(:disabled) {
  background: #f5f9ff;
  border-color: #8db7e3;
  color: #145da5;
}

.button--primary {
  box-shadow: 0 3px 8px rgba(22, 115, 223, 0.18);
}

.button--primary:hover:not(:disabled) {
  box-shadow: 0 6px 14px rgba(22, 115, 223, 0.22);
  transform: translateY(-1px);
}

.registry-panel {
  background: linear-gradient(145deg, #fff 0%, #fff 70%, #f9fbfe 100%);
  border-color: #e1e8f2;
  border-radius: 12px;
  box-shadow: 0 10px 28px rgba(35, 63, 100, 0.07);
  padding: 21px 22px 20px;
}

.registry-topline {
  gap: 18px;
  padding-bottom: 17px;
}

.registry-heading {
  gap: 12px;
}

.registry-heading .number-badge,
.support-title .number-badge {
  box-shadow: 0 3px 8px rgba(242, 138, 36, 0.22);
  flex-basis: 30px;
  font-size: 13px;
  height: 30px;
  width: 30px;
}

.registry-heading h2,
.support-title h2 {
  color: #102542;
  font-size: 18px;
  font-weight: 750;
  letter-spacing: -0.01em;
}

.registry-heading p {
  color: #687992;
  font-size: 12px;
  margin-top: 5px;
}

.manual-badge {
  background: #eaf3ff;
  color: #1673df;
  font-size: 9px;
  padding: 6px 11px;
}

.registry-actions {
  gap: 9px;
}

.registry-actions > strong {
  color: #344b64;
  font-size: 12px;
  margin-right: 2px;
}

.summary-badge--red,
.summary-badge--amber {
  font-size: 9px;
  padding: 6px 11px;
}

.legend-row {
  color: #657791;
  font-size: 11px;
  gap: 18px;
  margin-top: 12px;
  padding-bottom: 14px;
}

.legend-row small {
  color: #71819a;
  font-size: 11px;
}

.legend-dot {
  box-shadow: 0 0 0 3px rgba(242, 138, 36, 0.12);
  height: 9px;
  width: 9px;
}

.legend-dot--locked {
  box-shadow: 0 0 0 3px rgba(36, 154, 105, 0.12);
}

.role-groups {
  gap: 15px;
  padding-top: 16px;
}

.role-group {
  background: linear-gradient(180deg, #f8faff 0%, #f4f7fb 100%);
  border: 1px solid #e4ebf3;
  border-radius: 10px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.9);
  padding: 13px;
  position: relative;
}

.role-group::before {
  background: #9db5c9;
  border-radius: 10px 10px 0 0;
  content: '';
  height: 1px;
  left: 0;
  position: absolute;
  right: 0;
  top: 0;
}

.role-group:nth-child(1),
.role-group:nth-child(2),
.role-group:nth-child(3),
.role-group:nth-child(4) { --group-accent: #8da9c0; }

.role-group__header {
  color: #344b64;
  font-size: 11px;
  letter-spacing: 0.045em;
  margin: 2px 0 11px;
  padding: 0 1px 9px;
}

.role-group__header span {
  align-items: center;
  background: color-mix(in srgb, var(--group-accent) 11%, white);
  border-radius: 999px;
  color: color-mix(in srgb, var(--group-accent) 75%, #102542);
  display: inline-flex;
  font-size: 10px;
  height: 23px;
  justify-content: center;
  min-width: 23px;
  padding: 0 7px;
}

.role-stack {
  gap: 9px;
}

.role-card {
  border-color: #e1e8f0;
  border-radius: 8px;
  box-shadow: 0 2px 5px rgba(25, 54, 88, 0.035);
  min-height: 86px;
  transition: border-color 0.18s ease, box-shadow 0.18s ease, transform 0.18s ease;
}

.role-card:hover {
  border-color: color-mix(in srgb, var(--group-accent) 48%, #dbe5ef);
  box-shadow: 0 7px 18px rgba(28, 65, 110, 0.1);
  transform: translateY(-2px);
}

.role-accent {
  background: #91abc1;
  flex-basis: 2px;
}

.role-card--locked .role-accent {
  background: #42a878;
}

.role-card__body {
  gap: 9px;
  padding: 11px 12px 10px;
}

.role-card__top strong {
  color: #526a7e;
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.025em;
  line-height: 1.35;
  text-transform: none;
}

.role-state {
  font-size: 8px;
  letter-spacing: 0.045em;
  padding: 5px 8px;
}

.role-state--locked {
  background: #e9f7ed;
  color: #278552;
}

.role-state--draft {
  background: #edf4ff;
  color: #2672cb;
}

.role-state--empty {
  background: #fff1ef;
  color: #c45c4c;
}

.role-person {
  color: #203b53;
  font-size: 12px;
}

.avatar {
  box-shadow: 0 1px 3px rgba(13, 42, 69, 0.16);
  flex-basis: 27px;
  font-size: 9px;
  height: 27px;
  width: 27px;
}

.role-person-empty {
  color: #c3654f;
  font-size: 11px;
}

.role-card__foot {
  color: #8190a4;
  font-size: 9px;
}

.role-chevron {
  color: #8c9baa;
  font-size: 20px;
  padding-right: 10px;
}

.support-grid {
  gap: 16px;
  grid-template-columns: minmax(0, 0.95fr) minmax(0, 1.4fr);
}

.support-panel {
  border-color: #e1e8f2;
  border-radius: 11px;
  box-shadow: 0 7px 20px rgba(35, 63, 100, 0.055);
  padding: 17px 19px;
}

.support-header {
  margin-bottom: 13px;
}

.support-title h2 {
  font-size: 16px;
}

.support-title .number-badge {
  flex-basis: 26px;
  height: 26px;
  width: 26px;
}

.support-header small {
  color: #71819a;
  font-size: 10px;
}

.msp-table {
  font-size: 11px;
}

.msp-table th {
  background: #173d5d;
  font-size: 10px;
  padding: 9px 10px;
}

.msp-table td {
  color: #354967;
  padding: 10px;
}

.empty-panel {
  background: #fff8ec;
  border: 1px solid #f3e5cc;
  color: #78613f;
  line-height: 1.45;
  padding: 15px;
}

.empty-panel strong {
  color: #7e551c;
  font-size: 12px;
}

.audit-row {
  border-top-color: #e8edf3;
  gap: 13px;
  grid-template-columns: 145px minmax(140px, 0.7fr) minmax(0, 1.7fr);
  padding: 11px 3px;
}

.audit-row time,
.audit-row span,
.audit-row strong {
  font-size: 10px;
}

.empty-audit {
  background: #f7f9fc;
  border-radius: 6px;
  line-height: 1.5;
  margin: 0;
  padding: 15px;
}

.drawer-backdrop {
  animation: stakeholder-fade 0.16s ease-out both;
  background: rgba(13, 35, 57, 0.42);
}

.drawer {
  animation: stakeholder-slide 0.22s cubic-bezier(0.2, 0.8, 0.2, 1) both;
  border-left: 3px solid #2d8cff;
  box-shadow: -18px 0 48px rgba(16, 37, 66, 0.2);
  max-width: 650px;
  width: min(650px, 100%);
}

.drawer-header {
  background: linear-gradient(120deg, #fff 0%, #f6f9ff 100%);
  padding: 23px 26px 18px;
}

.drawer-header h2 {
  color: #102542;
  font-size: 20px;
}

.drawer-content {
  padding: 20px 26px 26px;
}

.role-description {
  color: #526885;
  font-size: 12px;
  line-height: 1.55;
}

.section-row h3,
.roster-heading {
  color: #18334b;
  font-size: 13px;
}

.field-label {
  color: #425b71;
  font-size: 10px;
  gap: 6px;
}

.field-label input,
.field-label select,
.search-box input,
.field-label textarea {
  border-color: #d1dce8;
  border-radius: 6px;
  font-size: 12px;
  min-height: 39px;
  padding: 9px 11px;
}

.member-picker,
.team-roster {
  border-color: #e0e8f0;
  border-radius: 7px;
  max-height: 330px;
}

.member-option,
.roster-person {
  padding: 11px;
  transition: background-color 0.15s ease;
}

.member-option:hover {
  background: #f5f9ff;
}

.member-option--selected {
  background: #edf5ff;
}

.member-copy strong {
  color: #19354e;
  font-size: 12px;
}

.member-copy small {
  font-size: 10px;
}

.drawer-note {
  background: #eef5ff;
  color: #3c5d7c;
  font-size: 11px;
  margin-top: 20px;
  padding: 13px 14px;
}

.drawer-footer {
  background: #fbfcfe;
  gap: 9px;
  padding: 15px 22px;
}

.team-form {
  background: #f7f9fc;
  border-color: #e2e9f2;
  border-radius: 8px;
  gap: 12px;
  padding: 16px;
}

@keyframes stakeholder-fade {
  from { opacity: 0; }
  to { opacity: 1; }
}

@keyframes stakeholder-slide {
  from { opacity: 0; transform: translateX(22px); }
  to { opacity: 1; transform: translateX(0); }
}

@media (prefers-reduced-motion: reduce) {
  .drawer-backdrop,
  .drawer {
    animation: none;
  }
}

@media (max-width: 760px) {
  .stakeholder-shell :deep(.page-content) {
    padding-left: 12px;
    padding-right: 12px;
  }

  .stakeholder-page {
    padding: 8px 0 24px;
  }

  .project-header {
    background: transparent;
    border: 0;
    box-shadow: none;
    padding: 8px 0 0;
  }

  .title-line h1 {
    font-size: 24px;
  }

  .registry-panel {
    padding: 15px;
  }

  .registry-heading {
    align-items: flex-start;
  }

  .manual-badge {
    margin-left: 4px;
  }

  .drawer-header,
  .drawer-content {
    padding-left: 16px;
    padding-right: 16px;
  }
}
</style>