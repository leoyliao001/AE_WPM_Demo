import assert from 'node:assert/strict'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { computed, createRenderer, h, nextTick, ref } from 'vue'
import { createServer } from 'vite'

test('page reminders update and an old page cannot clear the new page reminder', async () => {
  const server = await createServer({
    root: fileURLToPath(new URL('..', import.meta.url)),
    configFile: false,
    server: { middlewareMode: true, hmr: false, ws: false },
    appType: 'custom',
  })
  try {
    const { topbarNotice, useTopbarNotice } = await server.ssrLoadModule('/src/composables/useTopbarNotice.js')
    const renderer = createRenderer({
      createElement: type => ({ type, children: [] }),
      insert: (node, parent) => parent.children.push(node),
      remove: () => {},
      createText: text => ({ text }),
      createComment: text => ({ text }),
      setText: () => {},
      setElementText: () => {},
      parentNode: () => null,
      nextSibling: () => null,
      patchProp: () => {},
    })
    const first = ref({
      heading: 'First',
      blockersHeading: 'Before submitting',
      blockers: [{ key: 'a', message: 'Missing', to: '/scope', linkLabel: 'Open Scope' }],
    })
    const second = ref(null)
    const mount = notice => {
      const app = renderer.createApp({
        setup() {
          useTopbarNotice(computed(() => notice.value))
          return () => h('div')
        },
      })
      app.mount({ children: [] })
      return app
    }

    const oldPage = mount(first)
    assert.equal(topbarNotice.value.heading, 'First')
    assert.equal(topbarNotice.value.blockersHeading, 'Before submitting')
    assert.deepEqual(topbarNotice.value.blockers[0], { key: 'a', message: 'Missing', to: '/scope', linkLabel: 'Open Scope' })
    first.value = { heading: 'Updated', warnings: [{ key: 'b', message: 'Review', to: '/review', linkLabel: 'Open review' }] }
    await nextTick()
    assert.equal(topbarNotice.value.heading, 'Updated')
    assert.equal(topbarNotice.value.warnings[0].linkLabel, 'Open review')

    const newPage = mount(second)
    second.value = { heading: 'Second', blockers: [{ key: 'c', message: 'Confirm' }] }
    await nextTick()
    oldPage.unmount()
    assert.equal(topbarNotice.value.heading, 'Second')
    second.value = null
    await nextTick()
    assert.equal(topbarNotice.value, null)
    newPage.unmount()
  } finally {
    await server.close()
  }
})
