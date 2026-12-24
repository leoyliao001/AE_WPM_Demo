import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import axios from 'axios'
import { useUnsavedChanges } from './useUnsavedChanges.js'
import { useArtefactEditSession } from './useArtefactEditSession.js'

export function useProjectArtefact(endpoint, { extraDirty = () => false, extraPending = () => false, resetLocal = () => {} } = {}) {
  const route = useRoute()
  const projectId = computed(() => String(route.params.id))
  const record = ref(null)
  const loading = ref(false)
  const busy = ref('')
  const error = ref('')
  const success = ref('')
  const baseline = ref('')
  const content = data => JSON.stringify(data && {
    rows: data.rows, systems: data.systems, barriers: data.barriers, itItems: data.itItems,
    questionnaires: data.questionnaires, noCohortsRequired: data.noCohortsRequired,
  })
  const dirty = computed(() => Boolean(record.value) && content(record.value) !== baseline.value)
  const pending = computed(() => loading.value || Boolean(busy.value) || extraPending())
  const sessionDirty = computed(() => dirty.value || extraDirty())
  useUnsavedChanges(sessionDirty, pending)
  const backTo = computed(() => {
    const returnTo = typeof route.query.returnTo === 'string' ? route.query.returnTo : ''
    if (returnTo.startsWith('/') && !returnTo.startsWith('//')) return returnTo
    return `/toll-gates?project=${encodeURIComponent(route.query.project || projectId.value)}`
  })
  const backLabel = computed(() => route.query.from === 'taa' ? 'Back to TAA View' : 'Back to Toll Gates')
  const session = useArtefactEditSession(endpoint, { reload: load, dirty: sessionDirty, pending })
  const editable = computed(() => session.canEdit.value && record.value && !record.value.frozen && !busy.value)
  async function load() {
    const id = projectId.value
    loading.value = true
    error.value = ''
    success.value = ''
    record.value = null
    try {
      const { data } = await axios.get(`/api/migration-dashboard/projects/${id}/${endpoint}/`)
      if (id === projectId.value) {
        record.value = data
        baseline.value = content(data)
        resetLocal()
      }
      return id === projectId.value
    } catch (caught) {
      if (id === projectId.value) error.value = caught.response?.data?.error || 'Unable to load project data.'
      return false
    } finally {
      if (id === projectId.value) loading.value = false
    }
  }
  async function save(action = 'save', extra = {}) {
    if (!session.canEdit.value || !record.value || busy.value) return false
    const id = projectId.value
    busy.value = action
    error.value = ''
    success.value = ''
    try {
      const data = record.value
      const response = await session.write('post', `/api/migration-dashboard/projects/${id}/${endpoint}/`, {
        revision: data.revision, sourceVersion: data.source.version, action,
        rows: data.rows, systems: data.systems, barriers: data.barriers,
        itItems: data.itItems, ...extra,
      })
      if (id === projectId.value) {
        record.value = response.data
        baseline.value = content(response.data)
        success.value = endpoint === 'business-impact-analysis' ? ({
          save: 'Questionnaire draft saved.', submit: 'Submitted for joint review. Answers are now frozen.',
          review: 'Review recorded with your identity and timestamp.', sign_off: 'Signed off as Toll Gates evidence.',
          save_comment: 'Comment saved.',
          reopen: 'Questionnaire reopened. Previous reviews are retained in the audit history.',
        }[action] || 'Changes saved.') : action === 'submit' ? 'Confirmed and frozen as tollgate evidence.' :
          action === 'confirm_it' ? 'IT readiness confirmed and time-stamped.' :
            action === 'reopen' ? 'Reopened as a draft.' : 'Changes saved.'
      }
      return true
    } catch (caught) {
      if (id === projectId.value) error.value = caught.response?.data?.error || caught.message || 'Unable to save. Your inputs are retained.'
      return false
    } finally {
      busy.value = ''
    }
  }
  watch(projectId, load, { immediate: true })
  return { record, projectId, backTo, backLabel, loading, busy, error, success, dirty, editable, load, save, session }
}
