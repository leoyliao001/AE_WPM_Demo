<template>
  <div v-if="inline" class="session-inline compact-actions" role="region" aria-label="Page edit session">
    <span class="session-pill" :class="`session-pill--${tone}`" :title="hint" tabindex="0">
      <span class="session-pill__dot" aria-hidden="true" />{{ pillText }}
    </span>
    <mc-button v-if="!token" class="icon-only" type="button" appearance="neutral" variant="plain" fit="small" icon="arrow-clockwise" hiddenlabel label="Check edit status" title="Check edit status" :disabled="refreshing || busy" @click="refresh" />
    <mc-button v-if="!token && status.locked && status.canOverride" type="button" appearance="neutral" variant="outlined" fit="small" label="Override" title="Override edit session" :disabled="busy || refreshing" @click="override" />
    <mc-button v-if="token" type="button" appearance="neutral" variant="outlined" fit="small" label="Finish editing" :disabled="busy" @click="finish" />
    <mc-button v-else-if="canStart" type="button" appearance="neutral" variant="outlined" fit="small" label="Edit" icon="pencil" :disabled="busy || refreshing || status.locked" @click="start" />
    <p v-if="message" class="session-inline__message" :class="{ 'session-inline__message--error': error }" :role="error ? 'alert' : 'status'">{{ message }}</p>
  </div>
  <section v-else class="edit-session" aria-label="Page edit session">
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
import { computed, watch } from 'vue'
import '@maersk-global/mds-components-core/mc-button'

const props = defineProps({
  session: { type: Object, required: true },
  // Compact header control instead of the full-width banner.
  inline: { type: Boolean, default: false },
})
const { status, token, canStart, canEdit, remaining, autoRefresh, refreshing, busy, error, start, finish, refresh, override } = props.session
const countdown = computed(() => `${Math.floor(remaining.value / 60)}:${String(remaining.value % 60).padStart(2, '0')}`)
const expiring = computed(() => canEdit.value && remaining.value <= 120)
const tone = computed(() => {
  if (error.value) return 'error'
  if (expiring.value) return 'warning'
  if (canEdit.value) return 'editing'
  if (status.value.locked) return 'locked'
  return canStart.value ? 'available' : 'readonly'
})
const pillText = computed(() => {
  if (canEdit.value) return `Editing · ${countdown.value}`
  if (status.value.locked) return `Locked by ${status.value.ownerEmail}`
  if (error.value) return 'Edit status unavailable'
  if (refreshing.value) return 'Checking…'
  return canStart.value ? 'Available to edit' : 'Read-only'
})
const hint = computed(() => {
  if (canEdit.value) return 'You hold the edit session. Sessions last up to 10 minutes; save before it ends.'
  if (status.value.locked) return 'Another user is editing. Status is checked automatically every 10 seconds.'
  return canStart.value ? 'Select Edit to start a session. Sessions last up to 10 minutes.' : 'You can view this page but not edit it.'
})
const message = computed(() => {
  if (error.value) return error.value
  if (expiring.value) return 'Save your changes before the session ends.'
  if (token.value && !canEdit.value && !busy.value) return 'Editing is paused until your session can be verified.'
  return ''
})
// Inline mode drops the checkbox: poll quickly only while someone else holds the page.
watch(() => props.inline && !token.value && Boolean(status.value.locked), value => {
  if (props.inline) autoRefresh.value = value
}, { immediate: true })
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
@media print { .edit-session, .session-inline { display: none; } }
.session-inline { align-items: center; display: inline-flex; flex-wrap: wrap; gap: 6px; justify-content: flex-end; position: relative; }
.session-pill { align-items: center; border: 1px solid transparent; border-radius: 999px; display: inline-flex; font-size: 11px; font-weight: 600; gap: 6px; line-height: 1; max-width: 280px; overflow: hidden; padding: 5px 9px; text-overflow: ellipsis; white-space: nowrap; }
.session-pill__dot { background: currentColor; border-radius: 50%; flex: none; height: 7px; width: 7px; }
.session-pill--available { background: #eef6fb; border-color: #cfe3ef; color: #0b5c88; }
.session-pill--editing { background: #e7f6ec; border-color: #bfe3cb; color: #17703b; }
.session-pill--warning { background: #fff4e0; border-color: #f2d199; color: #915100; }
.session-pill--locked { background: #fdeeee; border-color: #f3c7c4; color: #a3261d; }
.session-pill--error { background: #fdeeee; border-color: #f3c7c4; color: #b42318; }
.session-pill--readonly { background: #f2f4f7; border-color: #e1e5ea; color: #475467; }
/* Out of flow so the warning never pushes the header buttons off one row. */
.session-inline__message { color: #915100; font-size: 11px; margin: 4px 0 0; max-width: 360px; position: absolute; right: 0; text-align: right; top: 100%; width: max-content; z-index: 1; }
.session-inline__message--error { color: #b42318; }
</style>
