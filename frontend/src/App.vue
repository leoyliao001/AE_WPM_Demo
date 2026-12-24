<style>
* {
  box-sizing: border-box;
}

html,
body,
#app {
  height: 100%;
  margin: 0;
}

body {
  background: #fff;
  font-family: 'Maersk Text', sans-serif;
  overflow: hidden;
}

/* Compact page-header toolbar shared with the inline edit-session control. */
.compact-actions { align-items: center; display: flex; flex-wrap: wrap; gap: 6px; }
.compact-actions:has(> .session-inline) { gap: 6px; }
.compact-actions > mc-button::part(button),
.compact-actions > mc-menu > mc-button[slot="trigger"]::part(button) {
  font-size: 12px;
  height: 26px;
  line-height: 1;
  min-height: 26px;
  padding: 0 10px;
}
.compact-actions > mc-button::part(text-and-icon),
.compact-actions > mc-menu > mc-button[slot="trigger"]::part(text-and-icon) { gap: 4px; }
.compact-actions > mc-button::part(text-and-icon-labels),
.compact-actions > mc-menu > mc-button[slot="trigger"]::part(text-and-icon-labels) { font-size: 12px; }
.compact-actions > mc-button.icon-only::part(button),
.compact-actions > mc-menu > mc-button.icon-only[slot="trigger"]::part(button) { padding: 0; width: 26px; }
.compact-actions > mc-button::part(icon),
.compact-actions > mc-menu > mc-button[slot="trigger"]::part(icon) { height: 14px; width: 14px; }
.compact-actions > a[href] { font-size: 12px; }
.editor-title-row { align-items: center; display: flex; flex-wrap: wrap; gap: 8px 16px; justify-content: space-between; }
.oa-session-row { display: flex; justify-content: flex-end; margin-bottom: 8px; }
</style>

<template>
  <div class="app-layout">
    <AppHeader />
    <main class="app-main">
      <router-view />
    </main>
  </div>
</template>

<script setup>
import AppHeader from './components/AppHeader.vue'
</script>

<style scoped>
.app-layout {
  background: #fff;
  display: flex;
  flex-direction: column;
  height: 100%;
  overflow: hidden;
}

.app-main {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  overflow-x: hidden;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
}

.app-main:has(.welcome-page) {
  overflow: hidden;
}

/* Handsontable pages: page owns scroll via Handsontable only */
.app-main:has(.fpo-page),
.app-main:has(.po-page),
.app-main:has(.gsc-page),
.app-main:has(.oa-page) {
  overflow: hidden;
}
</style>
