function readAllDirectoryEntries(reader) {
  return new Promise((resolve, reject) => {
    const entries = []
    function readBatch() {
      reader.readEntries(
        (batch) => {
          if (!batch.length) {
            resolve(entries)
            return
          }
          entries.push(...batch)
          readBatch()
        },
        reject,
      )
    }
    readBatch()
  })
}

async function walkDirectoryEntry(entry, pathPrefix = '') {
  const results = []
  if (entry.isFile) {
    const file = await new Promise((resolve, reject) => {
      entry.file(resolve, reject)
    })
    results.push({ file, relativePath: pathPrefix + file.name })
  } else if (entry.isDirectory) {
    const reader = entry.createReader()
    const children = await readAllDirectoryEntries(reader)
    for (const child of children) {
      results.push(...(await walkDirectoryEntry(child, `${pathPrefix}${entry.name}/`)))
    }
  }
  return results
}

export function segmentsFromRelativePath(relativePath) {
  const parts = String(relativePath || '')
    .split('/')
    .filter(Boolean)
  if (parts.length <= 1) {
    return { segments: [], fileName: parts[0] || '' }
  }
  return { segments: parts.slice(0, -1), fileName: parts[parts.length - 1] }
}

export async function collectDropFileEntries(dataTransfer) {
  const items = dataTransfer?.items
  if (!items?.length) {
    const files = Array.from(dataTransfer?.files || [])
    return files.map((file) => ({ file, relativePath: file.name }))
  }

  const results = []
  const seen = new Set()

  for (const item of items) {
    if (item.kind !== 'file') continue
    const entry = item.webkitGetAsEntry?.() || item.getAsEntry?.()
    if (entry) {
      if (entry.isDirectory) {
        const nested = await walkDirectoryEntry(entry, '')
        for (const row of nested) {
          const key = `${row.relativePath}:${row.file.size}`
          if (!seen.has(key)) {
            seen.add(key)
            results.push(row)
          }
        }
      } else if (entry.isFile) {
        const file = await new Promise((resolve, reject) => {
          entry.file(resolve, reject)
        })
        const key = `${file.name}:${file.size}`
        if (!seen.has(key)) {
          seen.add(key)
          results.push({ file, relativePath: file.name })
        }
      }
    } else {
      const file = item.getAsFile()
      if (!file) continue
      const key = `${file.name}:${file.size}`
      if (!seen.has(key)) {
        seen.add(key)
        results.push({ file, relativePath: file.name })
      }
    }
  }

  return results
}
