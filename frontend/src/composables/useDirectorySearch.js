import { onBeforeUnmount, ref, unref } from 'vue'
import axios from 'axios'

export function useDirectorySearch(endpoint, { headers } = {}) {
  const results = ref([])
  const searched = ref(false)
  const loading = ref(false)
  const error = ref('')
  let requestId = 0
  let timer = null

  function reset() {
    clearTimeout(timer)
    timer = null
    requestId += 1
    results.value = []
    searched.value = false
    loading.value = false
    error.value = ''
  }

  function schedule(value) {
    reset()
    const query = value.trim()
    if (query.length < 2) return
    const current = requestId
    const url = unref(endpoint)
    loading.value = true
    timer = setTimeout(async () => {
      searched.value = true
      try {
        const { data } = await axios.get(url, { params: { q: query }, headers: headers ? headers() : undefined })
        if (current !== requestId) return
        results.value = data.rows || []
        if (data.hasMore) error.value = `Showing the first ${results.value.length} matches. Refine your search for more specific results.`
      } catch (caught) {
        if (current !== requestId) return
        error.value = caught?.response?.data?.error || caught?.response?.data?.detail || caught.message || 'Unable to search the directory.'
      } finally {
        if (current === requestId) loading.value = false
      }
    }, 300)
  }

  onBeforeUnmount(reset)
  return { results, searched, loading, error, reset, schedule }
}
