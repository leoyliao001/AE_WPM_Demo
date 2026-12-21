import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import axios from 'axios'
import { getAuthBearerToken } from '../auth/authToken.js'
import { getCurrentUserEmail } from '../auth/azureAuth.js'

export function useProjectPageEditLease(projectId, page) {
  const status = ref({ locked: false })
  const token = ref('')
  const connected = ref(false)
  const busy = ref(false)
  const refreshing = ref(false)
  const autoRefresh = ref(false)
  const error = ref('')
  const now = ref(Date.now())
  let offset = 0
  let timer
  let tickCount = 0
  let disposed = false
  let checking = false
  let statusError = ''
  let lastStatusRequestAt = Date.now()
  let statusVersion = 0
  const endpoint = () => `/api/migration-dashboard/projects/${encodeURIComponent(projectId.value)}/edit-lease/${page}/`
  const remaining = computed(() => Math.max(0, Math.ceil((Date.parse(status.value.expiresAt || '') - (now.value + offset)) / 1000)) || 0)
  const heartbeatRemaining = computed(() => Math.max(0, Math.ceil((Date.parse(status.value.heartbeatExpiresAt || '') - (now.value + offset)) / 1000)) || 0)
  const canEdit = computed(() => Boolean(token.value && connected.value && remaining.value && heartbeatRemaining.value))

  function applyStatus(data) {
    statusVersion += 1
    status.value = data
    const serverTime = Date.parse(data.serverTime)
    if (Number.isFinite(serverTime)) offset = serverTime - Date.now()
    now.value = Date.now()
  }

  function lose(message) {
    token.value = ''
    connected.value = false
    error.value = message
  }

  async function invalidate(message) {
    lose(message)
    await refresh()
  }

  async function refresh() {
    if (!projectId.value || refreshing.value || token.value) return
    refreshing.value = true
    lastStatusRequestAt = Date.now()
    const requestEndpoint = endpoint()
    const requestVersion = statusVersion
    try {
      const { data } = await axios.get(requestEndpoint, { timeout: 10000 })
      if (!token.value && endpoint() === requestEndpoint && statusVersion === requestVersion) {
        applyStatus(data)
        if (error.value === statusError) error.value = ''
        statusError = ''
      }
    } catch (caught) {
      if (!token.value && endpoint() === requestEndpoint && statusVersion === requestVersion) {
        statusError = caught.response?.data?.error || 'Unable to check the edit session. Try again.'
        error.value = statusError
      }
    } finally {
      refreshing.value = false
      if (!disposed && !token.value && endpoint() !== requestEndpoint) refresh()
    }
  }

  async function acquire() {
    if (busy.value || token.value) return false
    busy.value = true
    error.value = ''
    try {
      const { data } = await axios.post(endpoint(), { action: 'acquire' }, { timeout: 10000 })
      token.value = data.token
      applyStatus(data)
      connected.value = true
      if (disposed) {
        releaseOnExit()
        return false
      }
      return true
    } catch (caught) {
      if (caught.response?.data?.serverTime) applyStatus(caught.response.data)
      error.value = caught.response?.data?.error || 'Unable to start editing. A session may remain reserved briefly; try again.'
      return false
    } finally {
      busy.value = false
    }
  }

  async function heartbeat() {
    if (!token.value || checking) return
    checking = true
    const currentToken = token.value
    try {
      const { data } = await axios.post(endpoint(), { action: 'heartbeat', token: currentToken }, { timeout: 10000 })
      if (token.value !== currentToken) return
      applyStatus(data)
      connected.value = true
      error.value = ''
    } catch (caught) {
      if (token.value !== currentToken) return
      connected.value = false
      if (caught.response?.status === 409 || caught.response?.status === 403 || caught.response?.status === 401) {
        lose(caught.response?.data?.error || 'Your edit session is no longer active. Reload before editing.')
        await refresh()
      } else {
        error.value = 'Connection lost. Editing is paused until the session can be verified.'
      }
    } finally {
      checking = false
    }
  }

  async function release() {
    if (!token.value || busy.value) return false
    busy.value = true
    const currentToken = token.value
    try {
      const { data } = await axios.post(endpoint(), { action: 'release', token: currentToken }, { timeout: 10000 })
      token.value = ''
      connected.value = false
      applyStatus(data)
      error.value = ''
      return true
    } catch (caught) {
      if (caught.response?.status === 409) {
        lose(caught.response.data.error)
        await refresh()
      } else {
        connected.value = false
        error.value = caught.response?.data?.error || 'Unable to release the edit session. Try again.'
      }
      return false
    } finally {
      busy.value = false
    }
  }

  function releaseOnExit() {
    if (!token.value) return
    const currentToken = token.value
    token.value = ''
    connected.value = false
    const headers = { 'Content-Type': 'application/json' }
    const bearer = getAuthBearerToken()
    const email = getCurrentUserEmail()
    if (bearer) headers.Authorization = `Bearer ${bearer}`
    if (email) headers['X-User-Email'] = email
    fetch(endpoint(), {
      method: 'POST', headers, keepalive: true,
      body: JSON.stringify({ action: 'release', token: currentToken }),
    }).then(response => {
      if (!response.ok) console.warn('Unable to release the edit session on exit:', response.status)
    }).catch(caught => console.warn('Unable to release the edit session on exit:', caught))
  }

  onMounted(() => {
    refresh()
    window.addEventListener('pagehide', releaseOnExit)
    timer = window.setInterval(() => {
      now.value = Date.now()
      tickCount += 1
      if (token.value && (!remaining.value || !heartbeatRemaining.value)) {
        lose('Your edit session expired or its connection was lost. Reload before editing; unsaved inputs are retained on this page.')
        refresh()
      } else if (token.value && tickCount % 20 === 0) {
        heartbeat()
      } else if (!token.value && now.value - lastStatusRequestAt >= (autoRefresh.value ? 10000 : 45000)) {
        refresh()
      }
    }, 1000)
  })
  watch(projectId, () => {
    status.value = { locked: false }
    statusVersion += 1
    error.value = ''
    refresh()
  })
  watch(autoRefresh, () => {
    lastStatusRequestAt = Date.now()
  }, { flush: 'sync' })
  onBeforeUnmount(() => {
    disposed = true
    window.clearInterval(timer)
    window.removeEventListener('pagehide', releaseOnExit)
    releaseOnExit()
  })

  return { status, token, busy, refreshing, autoRefresh, error, remaining, canEdit, acquire, release, refresh, invalidate }
}
