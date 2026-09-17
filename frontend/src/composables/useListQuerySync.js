import { reactive, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

function readStorage(storageKey) {
  if (!storageKey) return undefined
  try {
    const raw = localStorage.getItem(storageKey)
    if (raw == null || raw === '') return undefined
    return raw
  } catch {
    return undefined
  }
}

function writeStorage(storageKey, value, defaultValue) {
  if (!storageKey) return
  try {
    if (value == null || value === '' || value === defaultValue) {
      localStorage.removeItem(storageKey)
      return
    }
    localStorage.setItem(storageKey, String(value))
  } catch {
    /* ignore */
  }
}

function parseValue(schema, raw) {
  if (raw == null || raw === '') return undefined
  const str = Array.isArray(raw) ? raw[0] : String(raw)
  if (schema.type === 'number') {
    const n = Number(str)
    if (!Number.isFinite(n) || n <= 0) return undefined
    return Math.floor(n)
  }
  if (schema.type === 'enum') {
    if (!schema.values?.includes(str)) return undefined
    return str
  }
  return str
}

function serializeValue(schema, value) {
  if (value == null || value === '') return undefined
  if (schema.type === 'number') return String(value)
  return String(value)
}

function isDefault(schema, value) {
  if (schema.type === 'number') return Number(value) === Number(schema.default)
  return value === schema.default || (schema.default === '' && (value == null || value === ''))
}

/**
 * Sync list filters with URL query as single source of truth.
 * Priority on init: URL query > localStorage (only when URL missing that key) > default.
 */
export function useListQuerySync({ keys, reservedKeys = [] }) {
  const route = useRoute()
  const router = useRouter()
  const state = reactive({})
  let syncingFromRoute = false
  let writingUrl = false

  function resolveInitial(name, schema) {
    const fromUrl = parseValue(schema, route.query[name])
    if (fromUrl !== undefined) return fromUrl
    const hasAnyListQuery = Object.keys(keys).some((k) => route.query[k] != null && route.query[k] !== '')
    if (!hasAnyListQuery && schema.storageKey) {
      const fromStorage = parseValue(schema, readStorage(schema.storageKey))
      if (fromStorage !== undefined) return fromStorage
    }
    return schema.default
  }

  for (const [name, schema] of Object.entries(keys)) {
    state[name] = resolveInitial(name, schema)
  }

  // If state came from localStorage (URL empty), push into URL once so refresh/share works.
  const urlMissingListKeys = Object.keys(keys).every(
    (k) => route.query[k] == null || route.query[k] === '',
  )
  const hasNonDefault = Object.entries(keys).some(
    ([name, schema]) => !isDefault(schema, state[name]),
  )

  function buildQueryFromState() {
    const next = {}
    for (const key of reservedKeys) {
      const v = route.query[key]
      if (v != null && v !== '') next[key] = v
    }
    for (const [name, schema] of Object.entries(keys)) {
      const value = state[name]
      if (isDefault(schema, value)) continue
      const serialized = serializeValue(schema, value)
      if (serialized !== undefined) next[name] = serialized
    }
    return next
  }

  function applyQueryToState() {
    syncingFromRoute = true
    for (const [name, schema] of Object.entries(keys)) {
      const fromUrl = parseValue(schema, route.query[name])
      state[name] = fromUrl !== undefined ? fromUrl : schema.default
    }
    syncingFromRoute = false
  }

  async function writeUrl() {
    if (syncingFromRoute || writingUrl) return
    const nextQuery = buildQueryFromState()
    const current = {}
    for (const [k, v] of Object.entries(route.query)) {
      if (v != null && v !== '') current[k] = Array.isArray(v) ? v[0] : String(v)
    }
    const nextKeys = Object.keys(nextQuery).sort()
    const curKeys = Object.keys(current).sort()
    if (
      nextKeys.length === curKeys.length &&
      nextKeys.every((k) => nextQuery[k] === current[k])
    ) {
      return
    }
    writingUrl = true
    try {
      await router.replace({ name: route.name, query: nextQuery })
    } finally {
      writingUrl = false
    }
  }

  function persistStorage() {
    for (const [name, schema] of Object.entries(keys)) {
      if (!schema.storageKey) continue
      writeStorage(schema.storageKey, state[name], schema.default)
    }
  }

  watch(
    () => Object.keys(keys).map((k) => state[k]),
    () => {
      if (syncingFromRoute) return
      persistStorage()
      writeUrl()
    },
  )

  watch(
    () => route.query,
    () => {
      if (writingUrl) return
      applyQueryToState()
    },
  )

  if (urlMissingListKeys && hasNonDefault) {
    // defer to next tick so router is ready
    Promise.resolve().then(() => writeUrl())
  }

  /** Merge reserved keys into URL without wiping list filters. */
  async function patchReserved(patch) {
    const next = buildQueryFromState()
    for (const [k, v] of Object.entries(patch)) {
      if (v == null || v === '') delete next[k]
      else next[k] = String(v)
    }
    writingUrl = true
    try {
      await router.replace({ name: route.name, query: next })
    } finally {
      writingUrl = false
    }
  }

  return { state, patchReserved, writeUrl }
}

/** Map el-table sort (prop + ascending/descending) to DRF ordering param. */
export function toOrderingParam(prop, order, allowed = null) {
  if (!prop || !order) return ''
  if (allowed && !allowed.has(prop)) return ''
  const prefix = order === 'descending' ? '-' : ''
  return `${prefix}${prop}`
}

/** Parse DRF ordering param back to { prop, order }. */
export function fromOrderingParam(ordering) {
  const raw = (ordering || '').trim()
  if (!raw) return { prop: '', order: '' }
  if (raw.startsWith('-')) return { prop: raw.slice(1), order: 'descending' }
  return { prop: raw, order: 'ascending' }
}
