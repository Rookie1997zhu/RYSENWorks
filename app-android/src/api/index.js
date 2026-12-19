import { downloadAuthFile, request, uploadFile } from './http.js'

export function loginApi(username, password) {
  return request({
    url: '/auth/login/',
    method: 'POST',
    data: { username, password },
    auth: false,
  })
}

export function refreshTokenApi(refresh) {
  return request({
    url: '/auth/refresh/',
    method: 'POST',
    data: { refresh },
    auth: false,
    skipTracking: true,
    skipAuthRefresh: true,
  })
}

export function meApi() {
  return request({ url: '/auth/me/', method: 'GET' })
}

export function pushDeviceRegisterApi(payload) {
  return request({
    url: '/notifications/push-devices/',
    method: 'POST',
    data: payload,
  })
}

export function pushDeviceUnregisterApi(clientId) {
  return request({
    url: '/notifications/push-devices/',
    method: 'DELETE',
    data: { client_id: clientId },
  })
}

export function meAvatarUploadApi(filePath) {
  return uploadFile({ url: '/auth/me/avatar/', filePath, name: 'file' })
}

export function meAvatarDeleteApi() {
  return request({ url: '/auth/me/avatar/', method: 'DELETE' })
}

export function orderListApi(params = {}) {
  return request({ url: '/orders/', method: 'GET', data: params })
}

export function orderScheduleApi(params = {}) {
  return request({ url: '/orders/schedule/', method: 'GET', data: params })
}

export function orderAttentionApi(params = {}) {
  return request({ url: '/orders/attention/', method: 'GET', data: params })
}

export function holidayListApi(params = {}) {
  return request({ url: '/holidays/', method: 'GET', data: params })
}

export function orderDetailApi(id) {
  return request({ url: `/orders/${id}/`, method: 'GET' })
}

export function orderCreateApi(payload) {
  return request({ url: '/orders/', method: 'POST', data: payload })
}

export function orderUpdateApi(id, payload) {
  return request({ url: `/orders/${id}/`, method: 'PATCH', data: payload })
}

export function orderImageContentUpdateApi(id, imageHtml) {
  return request({
    url: `/orders/${id}/image-content/`,
    method: 'PATCH',
    data: { image_html: imageHtml },
  })
}

export function orderDeleteApi(id) {
  return request({ url: `/orders/${id}/`, method: 'DELETE' })
}

export function customerListApi(params = {}) {
  return request({ url: '/customers/', method: 'GET', data: params })
}

export function customerCreateApi(payload) {
  return request({ url: '/customers/', method: 'POST', data: payload })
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

export function stageFolderCreateApi(orderId, stage, payload) {
  return request({
    url: `/orders/${orderId}/stages/${stage}/folders/`,
    method: 'POST',
    data: payload,
  })
}

export function stageFolderUpdateApi(orderId, stage, folderId, payload) {
  return request({
    url: `/orders/${orderId}/stages/${stage}/folders/${folderId}/`,
    method: 'PATCH',
    data: payload,
  })
}

export function stageFolderDeleteApi(orderId, stage, folderId) {
  return request({
    url: `/orders/${orderId}/stages/${stage}/folders/${folderId}/`,
    method: 'DELETE',
  })
}

export function stageAttachmentReviewApi(orderId, stage, attachmentId, payload) {
  return request({
    url: `/orders/${orderId}/stages/${stage}/attachments/${attachmentId}/review/`,
    method: 'POST',
    data: payload,
  })
}

export function stageAttachmentMoveApi(orderId, stage, attachmentId, folderId) {
  return request({
    url: `/orders/${orderId}/stages/${stage}/attachments/${attachmentId}/`,
    method: 'PATCH',
    data: { folder_id: folderId },
  })
}

export function stageAttachmentDeleteApi(orderId, stage, attachmentId) {
  return request({
    url: `/orders/${orderId}/stages/${stage}/attachments/${attachmentId}/`,
    method: 'DELETE',
  })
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

export function inventoryListApi(params = {}) {
  return request({ url: '/inventory/items/', method: 'GET', data: params })
}

export function inventoryDetailApi(id) {
  return request({ url: `/inventory/items/${id}/`, method: 'GET' })
}

export function inventoryAdjustApi(payload) {
  return request({ url: '/inventory/items/adjust/', method: 'POST', data: payload })
}

export function inventoryMovementsApi(params = {}) {
  return request({ url: '/inventory/movements/', method: 'GET', data: params })
}

export function inventoryMovementDeleteApi(id) {
  return request({ url: `/inventory/movements/${id}/`, method: 'DELETE' })
}

function toFormDataFields(fields = {}) {
  const formData = {}
  Object.keys(fields).forEach((key) => {
    const value = fields[key]
    if (value == null) return
    formData[key] = String(value)
  })
  return formData
}

export function inventoryCreateApi({ filePath, fields = {} }) {
  return uploadFile({
    url: '/inventory/items/create/',
    filePath,
    name: 'image',
    formData: toFormDataFields(fields),
  })
}

export function inventoryUpdateApi(id, { filePath, fields = {} } = {}) {
  if (filePath) {
    return uploadFile({
      url: `/inventory/items/${id}/update/`,
      filePath,
      name: 'image',
      formData: toFormDataFields(fields),
    })
  }
  return request({
    url: `/inventory/items/${id}/update/`,
    method: 'PATCH',
    data: fields,
  })
}

export function inventoryDeleteApi(id, reason) {
  return request({
    url: `/inventory/items/${id}/delete/`,
    method: 'POST',
    data: { reason },
  })
}

export function orderBomListApi(orderId) {
  return request({ url: `/orders/${orderId}/boms/` })
}

export function bomDetailApi(bomId) {
  return request({ url: `/boms/${bomId}/` })
}

export function bomCreateApi(orderId, payload) {
  return request({ url: `/orders/${orderId}/boms/`, method: 'POST', data: payload })
}

export function bomUpdateApi(bomId, payload) {
  return request({ url: `/boms/${bomId}/`, method: 'PATCH', data: payload })
}

export function bomDeleteApi(bomId) {
  return request({ url: `/boms/${bomId}/`, method: 'DELETE' })
}

export function bomImageUploadApi(bomId, filePath) {
  return uploadFile({ url: `/boms/${bomId}/images/`, filePath, name: 'file' })
}

export function bomGenerateDocumentApi(bomId) {
  return request({ url: `/boms/${bomId}/generate-document/`, method: 'POST' })
}

export function approvalListApi(params = {}) {
  return request({ url: '/approvals/', method: 'GET', data: params })
}

export function approvalDetailApi(id) {
  return request({ url: `/approvals/${id}/`, method: 'GET' })
}

export function approvalCreateApi(payload) {
  return request({ url: '/approvals/', method: 'POST', data: payload })
}

export function approvalCreateWithFileApi(payload, filePath) {
  return uploadFile({
    url: '/approvals/',
    filePath,
    name: 'files',
    formData: { data: JSON.stringify(payload) },
  })
}

export function approvalUpdateApi(id, payload) {
  return request({ url: `/approvals/${id}/`, method: 'PATCH', data: payload })
}

export function approvalDecisionApi(id, payload) {
  return request({ url: `/approvals/${id}/decision/`, method: 'POST', data: payload })
}

export function approvalWithdrawalApi(id) {
  return request({ url: `/approvals/${id}/withdrawal/`, method: 'POST', data: {} })
}

export function approvalAttachmentUploadApi(id, filePath) {
  return uploadFile({
    url: `/approvals/${id}/attachments/`,
    filePath,
    name: 'file',
  })
}

export function approvalAttachmentDeleteApi(id, attachmentId) {
  return request({
    url: `/approvals/${id}/attachments/${attachmentId}/`,
    method: 'DELETE',
  })
}

export function leaveBalanceApi(params = {}) {
  return request({ url: '/approvals/leave-balance/', method: 'GET', data: params })
}

export function approvalSummaryApi() {
  return request({ url: '/approvals/summary/', method: 'GET' })
}

export function approvalCalendarApi(params = {}) {
  return request({ url: '/approvals/calendar/', method: 'GET', data: params })
}

export function approvalTranslationApi(id, targetLang) {
  return request({
    url: `/approvals/${id}/translation/`,
    method: 'POST',
    data: { target_lang: targetLang },
  })
}

export function arrivalListApi(params = {}) {
  return request({ url: '/material-arrivals/', method: 'GET', data: params })
}

export function arrivalRowAdjustDeliveredApi(id, delta) {
  return request({
    url: `/material-arrivals/${id}/`,
    method: 'PATCH',
    data: { delta },
  })
}

export function arrivalOrdersApi(params = {}) {
  return request({ url: '/material-arrivals/orders/', method: 'GET', data: params })
}

export function arrivalOrderStatusApi(orderNos) {
  return request({
    url: '/material-arrivals/order-status/',
    method: 'GET',
    data: { order_nos: orderNos },
  })
}

export function arrivalRemovedApi(params = {}) {
  return request({ url: '/material-arrivals/removed/', method: 'GET', data: params })
}

export function arrivalUnreadApi() {
  return request({ url: '/material-arrivals/unread/', method: 'GET' })
}

export function arrivalReadApi() {
  return request({ url: '/material-arrivals/read/', method: 'POST', data: {} })
}

export function arrivalManualCompleteApi(customerOrderNo) {
  return request({
    url: '/material-arrivals/manual-completes/',
    method: 'POST',
    data: { customer_order_no: customerOrderNo },
  })
}

export function arrivalHistoryApi() {
  return request({ url: '/material-arrivals/imports/', method: 'GET' })
}

export function arrivalPreviewApi(filePath) {
  return uploadFile({
    url: '/material-arrivals/imports/preview/',
    filePath,
    name: 'file',
  })
}

export function arrivalCommitApi(previewToken) {
  return request({
    url: '/material-arrivals/imports/',
    method: 'POST',
    data: { preview_token: previewToken },
  })
}

export function orderProductionReportListApi(orderId) {
  return request({ url: `/orders/${orderId}/production-reports/`, method: 'GET' })
}

export function orderProductionReportCreateApi(orderId, payload) {
  return request({
    url: `/orders/${orderId}/production-reports/`,
    method: 'POST',
    data: payload,
  })
}

export function orderProductionReportUpdateApi(orderId, reportId, payload) {
  return request({
    url: `/orders/${orderId}/production-reports/${reportId}/`,
    method: 'PATCH',
    data: payload,
  })
}

export function orderProductionReportDeleteApi(orderId, reportId) {
  return request({
    url: `/orders/${orderId}/production-reports/${reportId}/`,
    method: 'DELETE',
  })
}

export function orderQualityInspectionListApi(orderId) {
  return request({ url: `/orders/${orderId}/quality-inspections/`, method: 'GET' })
}

export function orderQualityInspectionCreateApi(orderId, payload) {
  return request({
    url: `/orders/${orderId}/quality-inspections/`,
    method: 'POST',
    data: payload,
  })
}

export function orderQualityInspectionUpdateApi(orderId, inspectionId, payload) {
  return request({
    url: `/orders/${orderId}/quality-inspections/${inspectionId}/`,
    method: 'PATCH',
    data: payload,
  })
}

export function orderQualityInspectionDeleteApi(orderId, inspectionId) {
  return request({
    url: `/orders/${orderId}/quality-inspections/${inspectionId}/`,
    method: 'DELETE',
  })
}

export function productionDefectReportTemplateApi(lang = 'ko') {
  return downloadAuthFile(`/orders/production-defect-report-template/?lang=${lang}`)
}

export function analyticsEventBatchCreateApi(payload) {
  return request({ url: '/analytics/events/', method: 'POST', data: payload, skipTracking: true })
}
