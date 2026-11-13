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

/**
 * Collect dropped files/directories.
 * Chrome/Edge clear DataTransferItemList after the first await — snapshot
 * entries and FileList synchronously before any async work.
 */
export async function collectDropFileEntries(dataTransfer) {
  const items = dataTransfer?.items
  const filesFallback = Array.from(dataTransfer?.files || [])

  if (!items?.length) {
    return filesFallback.map((file) => ({
      file,
      relativePath: file.webkitRelativePath || file.name,
    }))
  }

  // Snapshot BEFORE any await (WebKit invalidates items after yielding).
  const captured = []
  for (let i = 0; i < items.length; i += 1) {
    const item = items[i]
    if (item.kind !== 'file') continue
    captured.push({
      entry: item.webkitGetAsEntry?.() || item.getAsEntry?.() || null,
      file: typeof item.getAsFile === 'function' ? item.getAsFile() : null,
    })
  }

  const hasDirectory = captured.some((row) => row.entry?.isDirectory)
  if (!hasDirectory) {
    if (filesFallback.length) {
      return filesFallback.map((file) => ({
        file,
        relativePath: file.webkitRelativePath || file.name,
      }))
    }
    return captured
      .filter((row) => row.file)
      .map((row) => ({
        file: row.file,
        relativePath: row.file.name,
      }))
  }

  const results = []
  const seen = new Set()

  for (const row of captured) {
    const entry = row.entry
    if (!entry) {
      if (row.file) {
        const key = `${row.file.name}:${row.file.size}`
        if (!seen.has(key)) {
          seen.add(key)
          results.push({ file: row.file, relativePath: row.file.name })
        }
      }
      continue
    }
    if (entry.isDirectory) {
      const nested = await walkDirectoryEntry(entry, '')
      for (const nestedRow of nested) {
        const key = `${nestedRow.relativePath}:${nestedRow.file.size}`
        if (!seen.has(key)) {
          seen.add(key)
          results.push(nestedRow)
        }
      }
    } else if (entry.isFile) {
      const file =
        row.file
        || (await new Promise((resolve, reject) => {
          entry.file(resolve, reject)
        }))
      const key = `${file.name}:${file.size}`
      if (!seen.has(key)) {
        seen.add(key)
        results.push({ file, relativePath: file.name })
      }
    }
  }

  return results
}
