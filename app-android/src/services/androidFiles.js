/**
 * Android / App 选文件适配（不使用 uni.chooseMessageFile）。
 * 返回统一结构：{ path, name, size, type }
 */

function guessName(path) {
  if (!path) return 'file'
  const clean = String(path).split('?')[0]
  const parts = clean.split(/[/\\]/)
  return parts[parts.length - 1] || 'file'
}

function mapPick(file) {
  const path = file.path || file.tempFilePath || file.url || ''
  return {
    path,
    name: file.name || guessName(path),
    size: Number(file.size) || 0,
    type: file.type || file.fileType || '',
  }
}

/**
 * @param {object} options
 * @param {string[]} [options.extension] 扩展名过滤，如 ['pdf','xlsx']
 * @param {number} [options.count]
 * @param {'file'|'image'|'all'} [options.kind]
 */
export function pickAndroidFiles(options = {}) {
  const count = options.count || 1
  const kind = options.kind || 'file'
  const extension = options.extension || []

  return new Promise((resolve, reject) => {
    // 图片优先走 chooseImage（App 端稳定）
    if (kind === 'image') {
      uni.chooseImage({
        count,
        sizeType: ['compressed', 'original'],
        sourceType: ['album', 'camera'],
        success(res) {
          const paths = res.tempFilePaths || []
          const files = (res.tempFiles || paths.map((p) => ({ path: p }))).map(mapPick)
          resolve(files)
        },
        fail(err) {
          if (isCancel(err)) {
            reject(Object.assign(new Error('CANCELLED'), { code: 'CANCELLED' }))
            return
          }
          reject(Object.assign(new Error(err?.errMsg || 'PICK_FAILED'), { code: 'PICK_FAILED', raw: err }))
        },
      })
      return
    }

    // App-plus：优先 chooseFile（非微信会话文件 API）
    if (typeof uni.chooseFile === 'function') {
      uni.chooseFile({
        count,
        type: kind === 'all' ? 'all' : 'file',
        extension: extension.length ? extension : undefined,
        success(res) {
          const list = (res.tempFiles || []).map(mapPick).filter((f) => f.path)
          resolve(list)
        },
        fail(err) {
          if (isCancel(err)) {
            reject(Object.assign(new Error('CANCELLED'), { code: 'CANCELLED' }))
            return
          }
          // 回退 chooseImage 仅当需要图片类
          reject(Object.assign(new Error(err?.errMsg || 'PICK_FAILED'), { code: 'PICK_FAILED', raw: err }))
        },
      })
      return
    }

    // 最后回退：相册（至少可上传图片附件）
    uni.chooseImage({
      count,
      sizeType: ['compressed', 'original'],
      sourceType: ['album'],
      success(res) {
        const files = (res.tempFiles || (res.tempFilePaths || []).map((p) => ({ path: p }))).map(mapPick)
        resolve(files)
      },
      fail(err) {
        if (isCancel(err)) {
          reject(Object.assign(new Error('CANCELLED'), { code: 'CANCELLED' }))
          return
        }
        reject(
          Object.assign(new Error(err?.errMsg || 'PICK_UNSUPPORTED'), {
            code: 'PICK_UNSUPPORTED',
            raw: err,
          }),
        )
      },
    })
  })
}

function isCancel(err) {
  const msg = String(err?.errMsg || err?.message || '')
  return /cancel|取消/i.test(msg)
}

export async function pickSingleAndroidFile(options = {}) {
  const files = await pickAndroidFiles({ ...options, count: 1 })
  if (!files.length || !files[0].path) {
    throw Object.assign(new Error('EMPTY'), { code: 'EMPTY' })
  }
  return files[0]
}
