import { computed, ref } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute } from 'vue-router'
import axios from 'axios'
import { useProjectPageEditLease } from './useProjectPageEditLease.js'

export function useArtefactEditSession(page, { reload, dirty, pending, eligible = () => true, project = null }) {
  const route = useRoute()
  const projectId = computed(() => String((project ? project.value : route.params.id) || ''))
  const lease = useProjectPageEditLease(projectId, page)
  const changing = ref(false)
  const overrideError = ref('')
  const busy = computed(() => pending.value || changing.value || lease.busy.value)
  const canStart = computed(() => lease.status.value.canEdit === true && eligible())
  const canEdit = computed(() => lease.canEdit.value && !changing.value)
  const error = computed(() => overrideError.value || lease.error.value)

  async function start() {
    if (busy.value || !canStart.value || lease.status.value.locked) return
    if (dirty.value && !window.confirm('Discard unsaved inputs and reload the latest record before editing?')) return
    changing.value = true
    overrideError.value = ''
    try {
      if (!await lease.acquire()) {
        await lease.refresh()
        return
      }
      if (await reload() === false) {
        if (await lease.release()) await lease.refresh()
        else await lease.invalidate('Unable to reload the record or release the session. The session will expire automatically.')
      }
    } finally {
      changing.value = false
    }
  }

  async function finish() {
    if (busy.value || !lease.token.value) return
    if (dirty.value && !window.confirm('Discard unsaved inputs and finish editing?')) return
    changing.value = true
    try {
      if (await lease.release()) {
        if (dirty.value) await reload()
        await lease.refresh()
      }
    } finally {
      changing.value = false
    }
  }

  async function refresh() {
    overrideError.value = ''
    await lease.refresh()
  }

  async function override() {
    if (busy.value || lease.token.value || !lease.status.value.locked || !lease.status.value.canOverride) return
    const reason = window.prompt('Reason for overriding the active edit session:')
    if (reason === null) return
    if (!reason.trim()) {
      overrideError.value = 'Enter a reason to override the active edit session.'
      return
    }
    changing.value = true
    overrideError.value = ''
    try {
      await axios.post(`/api/migration-dashboard/projects/${encodeURIComponent(projectId.value)}/edit-lease/${page}/`,
        { action: 'override', reason: reason.trim() }, { timeout: 10000 })
      await refresh()
    } catch (caught) {
      overrideError.value = caught.response?.data?.error || 'Unable to override the edit session.'
    } finally {
      changing.value = false
    }
  }

  async function write(method, url, data) {
    if (!canEdit.value) throw new Error('Start an edit session before saving.')
    try {
      return await axios[method](url, data, { headers: { 'X-Project-Edit-Token': lease.token.value } })
    } catch (caught) {
      if (caught.response?.data?.code === 'edit_lease_lost') {
        await lease.invalidate(caught.response.data.error)
      }
      throw caught
    }
  }

  onBeforeRouteLeave(() => !changing.value)
  onBeforeRouteUpdate(async to => {
    if (project || String(to.params.id || '') === projectId.value) return true
    if (busy.value) return false
    overrideError.value = ''
    return !lease.token.value || await lease.release()
  })

  return { ...lease, busy, canStart, canEdit, error, start, finish, refresh, override, write }
}
