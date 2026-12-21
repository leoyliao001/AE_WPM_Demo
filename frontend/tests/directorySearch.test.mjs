import assert from 'node:assert/strict'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import axios from 'axios'
import { createRenderer, h, ref } from 'vue'
import { createServer } from 'vite'

test('directory search debounces and ignores obsolete responses and failures', async () => {
  const server = await createServer({
    root: fileURLToPath(new URL('..', import.meta.url)), configFile: false,
    server: { middlewareMode: true, hmr: false, ws: false, watch: null }, appType: 'custom',
  })
  const original = { get: axios.get, setTimeout: globalThis.setTimeout, clearTimeout: globalThis.clearTimeout }
  let timer
  const requests = []
  let search
  try {
    const { useDirectorySearch } = await server.ssrLoadModule('/src/composables/useDirectorySearch.js')
    const renderer = createRenderer({
      createElement: type => ({ type, children: [] }),
      insert: (node, parent) => parent.children.push(node), remove: () => {},
      createText: text => ({ text }), createComment: text => ({ text }),
      setText: () => {}, setElementText: () => {}, parentNode: () => null,
      nextSibling: () => null, patchProp: () => {},
    })
    const app = renderer.createApp({
      setup() {
        search = useDirectorySearch(ref('/people/'))
        return () => h('div')
      },
    })
    app.mount({ children: [] })
    globalThis.setTimeout = (callback, delay) => { assert.equal(delay, 300); timer = callback; return 1 }
    globalThis.clearTimeout = () => { timer = null }
    axios.get = (url, options) => new Promise((resolve, reject) => requests.push({ url, options, resolve, reject }))

    search.schedule('a')
    assert.equal(timer, null)
    search.schedule('  Alex  ')
    assert.equal(search.loading.value, true)
    timer()
    assert.deepEqual(requests[0].options.params, { q: 'Alex' })
    search.schedule('Jordan')
    timer()
    requests[1].resolve({ data: { rows: [{ id: 2 }], hasMore: true } })
    await new Promise(resolve => setImmediate(resolve))
    requests[0].reject(new Error('old failure'))
    await new Promise(resolve => setImmediate(resolve))
    assert.deepEqual(search.results.value, [{ id: 2 }])
    assert.match(search.error.value, /first 1 matches/)
    assert.equal(search.loading.value, false)

    search.schedule('Other')
    timer()
    app.unmount()
    requests[2].resolve({ data: { rows: [{ id: 3 }], hasMore: false } })
    await new Promise(resolve => setImmediate(resolve))
    assert.deepEqual(search.results.value, [])
    assert.equal(search.searched.value, false)
  } finally {
    axios.get = original.get
    globalThis.setTimeout = original.setTimeout
    globalThis.clearTimeout = original.clearTimeout
    await server.close()
  }
})
