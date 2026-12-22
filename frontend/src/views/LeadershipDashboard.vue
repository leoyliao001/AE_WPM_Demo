<template>
  <PageShell title="Migration Dashboard" :show-header="false" back-link-to-topbar full-width>
    <div class="leadership-dashboard">
      <header class="leadership-hero">
        <p>WPM PULSE / LEADERSHIP HUB</p>
        <h1>Migration Dashboard</h1>
        <div>Portfolio delivery, project health and executive reporting in one place.</div>
      </header>

      <div class="leadership-content">
        <div class="leadership-tabs" role="tablist" aria-label="Migration Dashboard">
          <button v-for="(tab, index) in tabs" :id="`leadership-tab-${tab.id}`" :key="tab.id" type="button" role="tab"
            :aria-selected="activeTab === tab.id" :aria-controls="`leadership-panel-${tab.id}`"
            :tabindex="activeTab === tab.id ? 0 : -1" @click="activeTab = tab.id" @keydown="onTabKey($event, index)">
            {{ tab.label }}
          </button>
        </div>
        <section v-for="tab in tabs" v-show="activeTab === tab.id" :id="`leadership-panel-${tab.id}`" :key="tab.id"
          role="tabpanel" :aria-labelledby="`leadership-tab-${tab.id}`" tabindex="0">
          <p v-if="tab.id !== 'executive'" class="demo-notice"><strong>Sample data</strong> · For UI preview only. Not connected to live migration data.</p>
          <LeadershipBowlers v-if="tab.id === 'bowler'" />
          <LeadershipHealth v-else-if="tab.id === 'health'" />
          <div v-else class="leadership-panel executive-placeholder">
            <span class="status-pill">Coming soon</span>
            <h2>Executive Overview</h2>
            <p>Consolidated portfolio reporting for leadership decisions.</p>
          </div>
        </section>
      </div>
    </div>
  </PageShell>
</template>

<script setup>
import { ref } from 'vue'
import PageShell from '../components/PageShell.vue'
import LeadershipBowlers from './leadership/LeadershipBowlers.vue'
import LeadershipHealth from './leadership/LeadershipHealth.vue'
import './leadership/leadershipDashboard.css'

const tabs = [
  { id: 'bowler', label: 'Bowlers' },
  { id: 'health', label: 'Project Health Status' },
  { id: 'executive', label: 'Executive Overview' }
]
const activeTab = ref(tabs[0].id)

function onTabKey(event, index) {
  const destinations = { ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: tabs.length - 1 }
  if (!Object.hasOwn(destinations, event.key)) return
  event.preventDefault()
  const next = tabs[(destinations[event.key] + tabs.length) % tabs.length].id
  activeTab.value = next
  event.currentTarget.parentElement.querySelector(`#leadership-tab-${next}`).focus()
}
</script>
