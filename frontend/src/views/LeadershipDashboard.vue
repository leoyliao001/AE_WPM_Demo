<template>
  <PageShell title="Migration Dashboard" :show-header="false" back-link-to-topbar full-width
    :back-to="report ? '/migration-dashboard' : '/'" :back-label="report ? 'Back to Dashboard' : 'Back to Welcome'">
    <div class="leadership-dashboard">
      <header class="leadership-hero">
        <router-link v-if="report" class="dashboard-return" aria-current-value="false" to="/migration-dashboard">&larr; Migration Dashboard</router-link>
        <p v-else>WPM PULSE / LEADERSHIP HUB</p>
        <h1>{{ report?.label || 'Migration Dashboard' }}</h1>
        <div v-if="!report">Portfolio delivery, project health and executive reporting in one place.</div>
      </header>

      <div class="leadership-content">
        <nav v-if="!report" class="report-cards" aria-label="Dashboard reports">
          <router-link v-for="item in reports" :key="item.id" class="leadership-panel report-card" aria-current-value="false"
            :to="{ name: 'MigrationDashboard', query: { report: item.id } }">
            <svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor"
              stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path :d="item.icon" />
            </svg>
            <h2>{{ item.label }}</h2>
            <p>{{ item.description }}</p>
            <span class="report-action">
              <span v-if="item.id === 'executive'" class="status-pill">Coming soon</span>
              <span v-else>Open report</span>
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
const report = computed(() => reports.find(item => item.id === route.query.report))
</script>
