<template>
  <PageShell :title="title" :show-header="false" back-link-to-topbar full-width
    :back-to="report ? '/migration-dashboard' : '/'" :back-label="report ? 'Back to Dashboard' : 'Back to Welcome'">
    <div class="leadership-dashboard">
      <header class="leadership-hero">
        <router-link v-if="report" class="dashboard-return" aria-current-value="false" to="/migration-dashboard">&larr; Migration Dashboard</router-link>
        <p v-else>WPM PULSE / LEADERSHIP HUB</p>
        <h1>{{ report?.label || title }}</h1>
        <div v-if="isApprovals">Review pending business cases and past decisions.</div>
        <div v-else-if="!report">Track portfolio delivery and check project health.</div>
      </header>

      <div class="leadership-content">
        <nav v-if="!report" class="report-cards" :aria-label="isApprovals ? 'Approvals' : 'Reports'">
          <router-link v-for="item in (isApprovals ? approvals : reports)" :key="item.id" class="leadership-panel report-card" aria-current-value="false"
            :to="item.route || { name: 'MigrationDashboard', query: { report: item.id } }">
            <svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor"
              stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path :d="item.icon" />
            </svg>
            <h2>{{ item.label }}</h2>
            <p>{{ item.description }}</p>
            <span class="report-action">
              <span v-if="item.id === 'executive'" class="status-pill">Coming soon</span>
              <span v-else>{{ item.route ? 'Open approvals' : 'Open report' }}</span>
              <span aria-hidden="true">&rarr;</span>
            </span>
          </router-link>
        </nav>
        <LeadershipBowlers v-else-if="report.id === 'bowler'" active />
        <LeadershipHealth v-else-if="report.id === 'health'" active />
        <div v-else class="leadership-panel executive-placeholder">
          <span class="status-pill">Coming soon</span>
          <p>{{ report.description }}</p>
        </div>
      </div>
    </div>
  </PageShell>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import PageShell from '../components/PageShell.vue'
import LeadershipBowlers from './leadership/LeadershipBowlers.vue'
import LeadershipHealth from './leadership/LeadershipHealth.vue'
import './leadership/leadershipDashboard.css'

const route = useRoute()
const reports = [
  {
    id: 'bowler', label: 'Bowlers', icon: 'M3 3v18h18M7 17v-5m6 5V5m6 12V9',
    description: 'Compare planned and actual onboarding by month, product, region and project.'
  },
  {
    id: 'health', label: 'Project Health Status', icon: 'M2 12h5l3-8 4 16 3-8h5',
    description: 'See where each migration stands and filter projects by delivery phase.'
  },
  {
    id: 'executive', label: 'Executive Overview', icon: 'M3 4h18v16H3zM3 10h18M11 10v10',
    description: 'Consolidated portfolio reporting for leadership decisions.'
  }
]
const approvals = [
  {
    id: 'elt', label: 'ELT Approval', route: '/approval-cycle/elt',
    icon: 'M5 3h10l4 4v14H5zM14 3v5h5M8 14l3 3 5-6',
    description: 'Review business cases awaiting ELT approval and see past decisions.'
  },
  {
    id: 'gsc-head-1', label: 'GSC Head-1 Approval', route: '/approval-cycle/gsc-head-1',
    icon: 'M12 2l9 4v6c0 5-5 8-9 10-4-2-9-5-9-10V6zM8 12l3 3 5-6',
    description: 'Review business cases awaiting GSC Head-1 approval and see past decisions.'
  }
]
const isApprovals = computed(() => route.name === 'LeadershipApprovals')
const title = computed(() => isApprovals.value ? 'Approvals' : 'Migration Dashboard')
const report = computed(() => isApprovals.value ? undefined : reports.find(item => item.id === route.query.report))
</script>
