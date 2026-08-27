import { wechatSubscribeReportApi, wechatSubscribeTemplatesApi } from '../api/index.js'
import i18n from '../i18n/index.js'

let autoSubscribeAttempted = false

function t(key) {
  return i18n.global.t(key)
}

function requestSubscribeMessage(tmplIds) {
  return new Promise((resolve, reject) => {
    uni.requestSubscribeMessage({
      tmplIds,
      success: resolve,
      fail: reject,
    })
  })
}

function mapAcceptedKeys(templates, subscribeResult) {
  const idToKey = {}
  templates.forEach((item) => {
    if (item.template_id) {
      idToKey[item.template_id] = item.key
    }
  })
  const accepted = []
  Object.keys(subscribeResult || {}).forEach((templateId) => {
    if (subscribeResult[templateId] === 'accept' && idToKey[templateId]) {
      accepted.push(idToKey[templateId])
    }
  })
  return accepted
}

export async function requestSubscribe({ silent = false } = {}) {
  const res = await wechatSubscribeTemplatesApi()
  const templates = res.data?.templates || []
  if (!templates.length) {
    if (!silent) {
      uni.showToast({ title: t('profile.notifyNotConfigured'), icon: 'none' })
    }
    return templates
  }

  const tmplIds = templates.map((item) => item.template_id).filter(Boolean)
  if (!tmplIds.length) {
    return templates
  }

  let subscribeResult = {}
  try {
    const wxRes = await requestSubscribeMessage(tmplIds)
    subscribeResult = wxRes || {}
  } catch (err) {
    if (!silent) {
      if (err?.errCode === 20004) {
        uni.showToast({ title: t('profile.notifyBanned'), icon: 'none' })
      } else {
        uni.showToast({ title: err?.errMsg || t('profile.notifyFailed'), icon: 'none' })
      }
    }
    return templates
  }

  const accepted = mapAcceptedKeys(templates, subscribeResult)
  if (!accepted.length) {
    if (!silent) {
      uni.showToast({ title: t('profile.notifyRejected'), icon: 'none' })
    }
    return templates
  }

  const reportRes = await wechatSubscribeReportApi(accepted)
  if (!silent) {
    uni.showToast({ title: t('profile.notifyEnabled'), icon: 'none' })
  }
  return reportRes.data?.templates || templates
}

export async function maybeAutoSubscribeOnOrders() {
  if (autoSubscribeAttempted) return
  autoSubscribeAttempted = true
  try {
    const res = await wechatSubscribeTemplatesApi()
    const templates = res.data?.templates || []
    if (!templates.length) return
    const needSubscribe = templates.some((item) => (item.remaining || 0) <= 0)
    if (!needSubscribe) return
    await requestSubscribe({ silent: true })
  } catch {
    /* silent */
  }
}
