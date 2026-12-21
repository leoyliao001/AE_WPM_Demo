<template>
  <section class="edit-session" aria-label="Page edit session">
    <div class="edit-session__status">
      <strong v-if="canEdit">Editing: {{ status.ownerEmail }} · {{ countdown }} remaining</strong>
      <strong v-else-if="status.locked">Editing: {{ status.ownerEmail }}</strong>
      <strong v-else-if="error">Edit status unavailable</strong>
      <strong v-else-if="refreshing">Checking edit status…</strong>
      <strong v-else-if="canStart">Page is available for editing</strong>
      <strong v-else>Read-only</strong>
      <p v-if="canEdit && remaining <= 120" class="edit-session__warning">Save your changes before the session ends.</p>
      <p v-else-if="token && !canEdit && !busy">Editing is paused until your session can be verified.</p>
      <p v-else-if="!token && canStart && !error">Sessions last up to 10 minutes.</p>
      <p v-if="error" class="edit-session__error" role="alert">{{ error }}</p>
    </div>
    <div class="edit-session__actions">
      <label v-if="!token"><input v-model="autoRefresh" type="checkbox" role="switch" /> Auto refresh every 10 seconds</label>
      <mc-button v-if="!token" type="button" appearance="neutral" variant="outlined" fit="small" label="Refresh" :disabled="refreshing || busy" @click="refresh" />
      <mc-button v-if="!token && status.locked && status.canOverride" type="button" appearance="neutral" variant="outlined" fit="small" label="Override edit session" :disabled="busy || refreshing" @click="override" />
      <mc-button v-if="token" type="button" appearance="neutral" variant="outlined" fit="small" label="Finish editing" :disabled="busy" @click="finish" />
      <mc-button v-else-if="canStart" type="button" appearance="primary" fit="small" label="Edit" :disabled="busy || refreshing || status.locked" @click="start" />
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import '@maersk-global/mds-components-core/mc-button'

const props = defineProps({ session: { type: Object, required: true } })
const { status, token, canStart, canEdit, remaining, autoRefresh, refreshing, busy, error, start, finish, refresh, override } = props.session
const countdown = computed(() => `${Math.floor(remaining.value / 60)}:${String(remaining.value % 60).padStart(2, '0')}`)
</script>

<style scoped>
.edit-session { align-items: center; background: #f7fafc; border: 1px solid #d9e1e8; border-radius: 8px; display: flex; flex-wrap: wrap; gap: 12px 24px; justify-content: space-between; margin: 0 0 16px; padding: 14px 16px; }
.edit-session__status { color: #17324d; flex: 1 1 300px; font-size: 14px; min-width: 0; overflow-wrap: anywhere; }
.edit-session__status p { color: #475467; font-size: 12px; line-height: 1.5; margin: 4px 0 0; }
.edit-session__status .edit-session__warning { color: #915100; }
.edit-session__status .edit-session__error { color: #b42318; }
.edit-session__actions { align-items: center; display: flex; flex-wrap: wrap; gap: 10px; }
.edit-session__actions label { align-items: center; color: #344054; cursor: pointer; display: inline-flex; font-size: 12px; gap: 8px; }
.edit-session__actions input { accent-color: #0073ab; height: 16px; margin: 0; width: 16px; }
@media print { .edit-session { display: none; } }
</style>
