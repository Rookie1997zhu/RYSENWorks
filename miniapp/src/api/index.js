import { request, uploadFile } from './http.js'

export function wechatLoginApi(code) {
  return request({ url: '/auth/wechat/login/', method: 'POST', data: { code }, auth: false })
}

export function wechatBindApi(payload) {
  return request({ url: '/auth/wechat/bind/', method: 'POST', data: payload, auth: false })
}

export function meApi() {
  return request({ url: '/auth/me/', method: 'GET' })
}

export function orderListApi(params = {}) {
  return request({ url: '/orders/', method: 'GET', data: params })
}

export function orderDetailApi(id) {
  return request({ url: `/orders/${id}/`, method: 'GET' })
}

export function orderCommentsApi(orderId) {
  return request({ url: `/orders/${orderId}/comments/`, method: 'GET' })
}

export function orderCommentCreateApi(orderId, stage, content) {
  return request({
    url: `/orders/${orderId}/comments/`,
    method: 'POST',
    data: { content, stage },
  })
}

export function commentTranslateApi(orderId, commentId, targetLang) {
  return request({
    url: `/orders/${orderId}/comments/${commentId}/translate/`,
    method: 'POST',
    data: { target_lang: targetLang },
  })
}

export function notificationReadOrderApi(orderId) {
  return request({ url: `/notifications/read-order/${orderId}/`, method: 'POST' })
}

export function stageAttachmentListApi(orderId, stage) {
  return request({ url: `/orders/${orderId}/stages/${stage}/attachments/`, method: 'GET' })
}

export function stageFolderListApi(orderId, stage) {
  return request({ url: `/orders/${orderId}/stages/${stage}/folders/`, method: 'GET' })
}

export function stageAttachmentUploadApi(orderId, stage, filePath, options = {}) {
  const formData = {
    display_zone: options.displayZone || 'panel',
  }
  if (options.folderId != null && options.folderId !== '') {
    formData.folder_id = String(options.folderId)
  }
  return uploadFile({
    url: `/orders/${orderId}/stages/${stage}/attachments/`,
    filePath,
    name: 'file',
    formData,
  })
}

export function orderRichMediaUploadApi(orderId, filePath) {
  return uploadFile({
    url: `/orders/${orderId}/rich-media/`,
    filePath,
    name: 'file',
  })
}

export function orderStageAdvanceApi(orderId) {
  return request({ url: `/orders/${orderId}/advance/`, method: 'POST' })
}

export function orderStageRollbackApi(orderId) {
  return request({ url: `/orders/${orderId}/rollback/`, method: 'POST' })
}

export function notificationListApi(params = {}) {
  return request({ url: '/notifications/', method: 'GET', data: params })
}

export function notificationUnreadCountApi() {
  return request({ url: '/notifications/unread-count/', method: 'GET' })
}

export function notificationReadApi(id) {
  return request({ url: `/notifications/${id}/read/`, method: 'POST' })
}

export function notificationReadAllApi() {
  return request({ url: '/notifications/read-all/', method: 'POST' })
}
