import http, { UPLOAD_TIMEOUT } from './http'

function uploadRequestConfig(extra = {}) {
  return {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: UPLOAD_TIMEOUT,
    ...extra,
  }
}

export function loginApi(username, password) {
  return http.post('/auth/login/', { username, password }, { _skipAuthRefresh: true })
}

export function refreshAccessApi(refresh) {
  return http.post('/auth/refresh/', { refresh }, { _skipAuthRefresh: true })
}

export function meApi() {
  return http.get('/auth/me/')
}

export function meUpdateApi(payload) {
  return http.patch('/auth/me/', payload)
}

export function meAvatarUploadApi(file) {
  const formData = new FormData()
  formData.append('file', file)
  return http.post('/auth/me/avatar/', formData, uploadRequestConfig())
}

export function meAvatarDeleteApi() {
  return http.delete('/auth/me/avatar/')
}

export function meChangePasswordApi(payload) {
  return http.post('/auth/me/change-password/', payload)
}

export function botBindingGetApi() {
  return http.get('/bot/binding/')
}

export function botBindingCreateApi() {
  return http.post('/bot/binding/')
}

export function botBindingUpdateApi(payload) {
  return http.patch('/bot/binding/', payload)
}

export function botBindingRotateTokenApi() {
  return http.post('/bot/binding/rotate-token/')
}

export function customerListApi(params) {
  return http.get('/customers/', { params })
}

export function customerCreateApi(payload) {
  return http.post('/customers/', payload)
}

export function customerUpdateApi(id, payload) {
  return http.patch(`/customers/${id}/`, payload)
}

export function customerDeleteApi(id) {
  return http.delete(`/customers/${id}/`)
}

export function productListApi(params) {
  return http.get('/products/', { params })
}

export function orderListApi(params) {
  return http.get('/orders/', { params })
}

export function orderScheduleApi(params) {
  return http.get('/orders/schedule/', { params })
}

export function orderAttentionApi(params) {
  return http.get('/orders/attention/', { params })
}

export function orderWorkspaceSummaryApi() {
  return http.get('/orders/workspace-summary/')
}

export function workspaceWeatherApi() {
  return http.get('/workspace/weather/')
}

export function workspaceStaffStatusListApi() {
  return http.get('/workspace/staff-status/')
}

export function workspaceStaffStatusUpdateApi(userId, payload) {
  return http.patch(`/workspace/staff-status/${userId}/`, payload)
}

export function orderOtherDeliveryApi(params) {
  return http.get('/orders/other-delivery/', { params })
}

export function orderCreateApi(payload) {
  return http.post('/orders/', payload)
}

export function orderDuplicateApi(id, payload) {
  return http.post(`/orders/${id}/duplicate/`, payload)
}

export function orderUpdateApi(id, payload) {
  return http.patch(`/orders/${id}/`, payload)
}

export function orderDeleteApi(id) {
  return http.delete(`/orders/${id}/`)
}

export function orderDetailApi(id) {
  return http.get(`/orders/${id}/`)
}

export function orderMilestoneListApi(orderId) {
  return http.get(`/orders/${orderId}/milestones/`)
}

export function orderMilestoneCreateApi(orderId, payload) {
  return http.post(`/orders/${orderId}/milestones/`, payload)
}

export function orderMilestoneUpdateApi(orderId, milestoneId, payload) {
  return http.patch(`/orders/${orderId}/milestones/${milestoneId}/`, payload)
}

export function orderMilestoneDeleteApi(orderId, milestoneId) {
  return http.delete(`/orders/${orderId}/milestones/${milestoneId}/`)
}

export function orderProductionReportListApi(orderId) {
  return http.get(`/orders/${orderId}/production-reports/`)
}

export function orderProductionReportCreateApi(orderId, payload) {
  return http.post(`/orders/${orderId}/production-reports/`, payload)
}

export function orderProductionReportUpdateApi(orderId, reportId, payload) {
  return http.patch(`/orders/${orderId}/production-reports/${reportId}/`, payload)
}

export function orderProductionReportDeleteApi(orderId, reportId) {
  return http.delete(`/orders/${orderId}/production-reports/${reportId}/`)
}

export function orderQualityInspectionListApi(orderId) {
  return http.get(`/orders/${orderId}/quality-inspections/`)
}

export function orderQualityInspectionCreateApi(orderId, payload) {
  return http.post(`/orders/${orderId}/quality-inspections/`, payload)
}

export function orderQualityInspectionUpdateApi(orderId, inspectionId, payload) {
  return http.patch(`/orders/${orderId}/quality-inspections/${inspectionId}/`, payload)
}

export function orderQualityInspectionDeleteApi(orderId, inspectionId) {
  return http.delete(`/orders/${orderId}/quality-inspections/${inspectionId}/`)
}

export async function productionDefectReportTemplateApi(lang = 'ko') {
  try {
    const data = await http.get('/orders/production-defect-report-template/', {
      params: { lang },
      responseType: 'blob',
    })
    if (data instanceof Blob && (data.type || '').includes('json')) {
      throw JSON.parse(await data.text())
    }
    return data
  } catch (error) {
    await parseBlobError(error)
    throw error
  }
}

export function orderImageContentApi(id, imageHtml) {
  return http.patch(`/orders/${id}/image-content/`, { image_html: imageHtml })
}

export function orderRichMediaApi(id, file) {
  const form = new FormData()
  form.append('file', file)
  return http.post(`/orders/${id}/rich-media/`, form, uploadRequestConfig())
}

export function orderRichFileApi(id, file) {
  const form = new FormData()
  form.append('file', file)
  return http.post(`/orders/${id}/rich-file/`, form, uploadRequestConfig())
}

export function orderCommentsApi(orderId) {
  return http.get(`/orders/${orderId}/comments/`)
}

export function orderCommentCreateApi(orderId, stage, content, mentionedUserIds = [], parentId = null) {
  const body = {
    content,
    stage,
    mentioned_user_ids: mentionedUserIds,
  }
  if (parentId != null && parentId !== '') {
    body.parent_id = parentId
  }
  return http.post(`/orders/${orderId}/comments/`, body)
}

export function commentTranslateApi(orderId, commentId, targetLang) {
  return http.post(`/orders/${orderId}/comments/${commentId}/translate/`, {
    target_lang: targetLang,
  })
}

export function orderAdvanceApi(id) {
  return http.post(`/orders/${id}/advance/`)
}

export function orderCompleteProductionApi(id) {
  return http.post(`/orders/${id}/complete-production/`)
}

export function orderRollbackApi(id) {
  return http.post(`/orders/${id}/rollback/`)
}

export function stageAttachmentsApi(orderId, stage) {
  return http.get(`/orders/${orderId}/stages/${stage}/attachments/`)
}

export function stageAttachmentsSummaryApi(orderId, stage) {
  return http.get(`/orders/${orderId}/stages/${stage}/attachments/summary/`)
}

export function stageUploadApi(
  orderId,
  stage,
  file,
  displayZone = 'panel',
  folderId = null,
  onUploadProgress = null,
  signal = null,
) {
  const form = new FormData()
  form.append('file', file)
  form.append('display_zone', displayZone)
  if (folderId != null && folderId !== '') {
    form.append('folder_id', String(folderId))
  }
  const config = uploadRequestConfig()
  if (typeof onUploadProgress === 'function') {
    config.onUploadProgress = onUploadProgress
  }
  if (signal) {
    config.signal = signal
  }
  return http.post(`/orders/${orderId}/stages/${stage}/attachments/`, form, config)
}

export function stageAttachmentMoveApi(orderId, stage, attachmentId, folderId) {
  return http.patch(`/orders/${orderId}/stages/${stage}/attachments/${attachmentId}/`, {
    folder_id: folderId,
  })
}

export function stageFoldersApi(orderId, stage) {
  return http.get(`/orders/${orderId}/stages/${stage}/folders/`)
}

export function stageFolderCreateApi(orderId, stage, payload) {
  return http.post(`/orders/${orderId}/stages/${stage}/folders/`, payload)
}

export function stageFolderUpdateApi(orderId, stage, folderId, payload) {
  return http.patch(`/orders/${orderId}/stages/${stage}/folders/${folderId}/`, payload)
}

export function stageFolderDeleteApi(orderId, stage, folderId) {
  return http.delete(`/orders/${orderId}/stages/${stage}/folders/${folderId}/`)
}

export function stageReviewApi(orderId, stage, attachmentId, payload) {
  return http.post(`/orders/${orderId}/stages/${stage}/attachments/${attachmentId}/review/`, payload)
}

export function attachmentPendingReviewApi(params) {
  return http.get('/orders/attachments/pending-review/', { params })
}

export function attachmentApproveAllPendingApi() {
  return http.post('/orders/attachments/pending-review/approve-all/')
}

export function stageAttachmentDeleteApi(orderId, stage, attachmentId) {
  return http.delete(`/orders/${orderId}/stages/${stage}/attachments/${attachmentId}/`)
}

export function stageCommentsApi(orderId, stage) {
  return http.get(`/orders/${orderId}/stages/${stage}/comments/`)
}

export function stageCommentCreateApi(orderId, stage, content, mentionedUserIds = [], parentId = null) {
  const body = {
    content,
    stage,
    mentioned_user_ids: mentionedUserIds,
  }
  if (parentId != null && parentId !== '') {
    body.parent_id = parentId
  }
  return http.post(`/orders/${orderId}/stages/${stage}/comments/`, body)
}

export function userListApi(params) {
  return http.get('/users/', { params })
}

export function usersMentionableApi(params) {
  return http.get('/users/mentionable/', { params })
}

export function userCreateApi(payload) {
  return http.post('/users/', payload)
}

export function userUpdateApi(id, payload) {
  return http.patch(`/users/${id}/`, payload)
}

export function userResetPasswordApi(id, password) {
  return http.post(`/users/${id}/reset-password/`, { password })
}

export function userForceLogoutApi(id) {
  return http.post(`/users/${id}/force-logout/`)
}

export function consoleLoginLogListApi(params) {
  return http.get('/console/login-logs/', { params })
}

export function inventoryListApi(params) {
  return http.get('/inventory/items/', { params })
}

export function inventoryCreateApi(payload) {
  const form = new FormData()
  form.append('code', payload.code)
  form.append('name', payload.name)
  form.append('model_no', payload.model_no || '')
  form.append('quantity', String(payload.quantity ?? 0))
  form.append('shelf_location', payload.shelf_location || '')
  form.append('supplier_name', payload.supplier_name || '')
  if (payload.reason) form.append('reason', payload.reason)
  if (payload.image) form.append('image', payload.image)
  return http.post('/inventory/items/create/', form, uploadRequestConfig())
}

export function inventoryUpdateApi(id, payload) {
  const form = new FormData()
  form.append('code', payload.code)
  form.append('name', payload.name)
  form.append('model_no', payload.model_no || '')
  form.append('shelf_location', payload.shelf_location || '')
  form.append('supplier_name', payload.supplier_name || '')
  if (payload.image) form.append('image', payload.image)
  return http.patch(`/inventory/items/${id}/update/`, form, uploadRequestConfig())
}

export function inventoryDeleteApi(id, reason) {
  return http.post(`/inventory/items/${id}/delete/`, { reason })
}

export function inventoryAdjustApi(payload) {
  return http.post('/inventory/items/adjust/', payload)
}

export function inventoryMovementsApi(params) {
  return http.get('/inventory/movements/', { params })
}

export function inventoryMovementDeleteApi(id) {
  return http.delete(`/inventory/movements/${id}/`)
}

export function arrivalListApi(params) {
  return http.get('/material-arrivals/', { params })
}

export function arrivalRowAdjustDeliveredApi(id, delta) {
  return http.patch(`/material-arrivals/${id}/`, { delta })
}

export function arrivalPreviewApi(file) {
  const form = new FormData()
  form.append('file', file)
  return http.post('/material-arrivals/imports/preview/', form, uploadRequestConfig())
}

export function arrivalCommitApi(previewToken) {
  return http.post('/material-arrivals/imports/', { preview_token: previewToken })
}

export function arrivalHistoryApi() {
  return http.get('/material-arrivals/imports/')
}

export function arrivalUnreadApi() {
  return http.get('/material-arrivals/unread/')
}

export function arrivalReadApi() {
  return http.post('/material-arrivals/read/')
}

export function arrivalOrdersApi(params) {
  return http.get('/material-arrivals/orders/', { params })
}

export function arrivalOrderStatusApi(orderNos) {
  return http.get('/material-arrivals/order-status/', { params: { order_nos: orderNos } })
}

export function arrivalUnmatchedApi(params) {
  return http.get('/material-arrivals/unmatched/', { params })
}

export function arrivalRemovedApi(params) {
  return http.get('/material-arrivals/removed/', { params })
}

export function arrivalTranslationApi(targetLang, fields) {
  return http.post('/material-arrivals/translations/', { target_lang: targetLang, fields })
}

export function arrivalManualCompleteApi(customerOrderNo) {
  return http.post('/material-arrivals/manual-completes/', { customer_order_no: customerOrderNo })
}

export function hsSearchApi(params) {
  return http.get('/hs/search/', { params })
}

export function hsTreeApi(prefix = '') {
  return http.get('/hs/tree/', { params: { prefix } })
}

export function hsDetailApi(hsCode) {
  return http.get(`/hs/codes/${hsCode}/`)
}

export function hsTariffApi(hsCode, params) {
  return http.get(`/hs/codes/${hsCode}/tariffs/`, { params })
}

export function hsMetaApi() {
  return http.get('/hs/meta/')
}

export function hsAiSearchApi(params) {
  return http.get('/hs/ai-search/', { params, timeout: 60000 })
}

export function hsRecommendationCreateApi(payload) {
  return http.post('/hs/recommendations/', payload, { timeout: 60000 })
}

export function hsImportUploadApi(file) {
  const body = new FormData()
  body.append('file', file)
  return http.post('/hs/imports/', body, uploadRequestConfig())
}

export function hsImportConfirmApi(importId) {
  return http.post(`/hs/imports/${importId}/`, {}, { timeout: UPLOAD_TIMEOUT })
}

export function notificationListApi(params) {
  return http.get('/notifications/', { params })
}

export function notificationUnreadApi() {
  return http.get('/notifications/unread-count/')
}

export function notificationReadApi(id) {
  return http.post(`/notifications/${id}/read/`)
}

export function notificationReadAllApi() {
  return http.post('/notifications/read-all/')
}

export function notificationReadOrderApi(orderId) {
  return http.post(`/notifications/read-order/${orderId}/`)
}

export function holidayListApi(params) {
  return http.get('/holidays/', { params })
}

export function holidayCreateApi(payload) {
  return http.post('/holidays/create/', payload)
}

export function holidayUpdateApi(id, payload) {
  return http.patch(`/holidays/${id}/`, payload)
}

export function holidayHideApi(id) {
  return http.delete(`/holidays/${id}/`)
}

export function holidaySyncApi(year) {
  return http.post('/holidays/sync/', { year })
}

export function stageFilePermissionListApi() {
  return http.get('/stage-file-permissions/')
}

export function stageFilePermissionUpdateApi(items) {
  return http.put('/stage-file-permissions/', { items })
}

export function consoleRolePermissionListApi() {
  return http.get('/console/role-permissions/')
}

export function consoleRolePermissionUpdateApi(items) {
  return http.put('/console/role-permissions/', { items })
}

export function stageFolderArchiveIssueApi(orderId, stage, folderId) {
  const folderPart = folderId == null ? 'root' : String(folderId)
  return http.post(`/orders/${orderId}/stages/${stage}/folders/${folderPart}/archive-issue/`)
}

export function shipmentListApi(orderId) {
  return http.get(`/orders/${orderId}/shipments/`)
}

export function shipmentCreateApi(orderId, payload) {
  return http.post(`/orders/${orderId}/shipments/`, payload)
}

export function shipmentUpdateApi(id, payload) {
  return http.patch(`/logistics/shipments/${id}/`, payload)
}

export function shipmentDeleteApi(id) {
  return http.delete(`/logistics/shipments/${id}/`)
}

export function shipmentCalculateFreightApi(id, payload) {
  return http.post(`/logistics/shipments/${id}/calculate-freight/`, payload)
}

export function shipmentGenerateDocumentsApi(id) {
  return http.post(`/logistics/shipments/${id}/generate-documents/`)
}

export function shipmentPhotoUploadApi(id, file) {
  const form = new FormData()
  form.append('file', file)
  return http.post(`/logistics/shipments/${id}/photos/`, form, uploadRequestConfig())
}

export function freightRateListApi(params) {
  return http.get('/logistics/freight-rates/', { params })
}

export function bomListApi(orderId) {
  return http.get(`/orders/${orderId}/boms/`)
}

export function bomCreateApi(orderId, payload) {
  return http.post(`/orders/${orderId}/boms/`, payload)
}

export function bomUpdateApi(id, payload) {
  return http.patch(`/boms/${id}/`, payload)
}

export function bomDeleteApi(id) {
  return http.delete(`/boms/${id}/`)
}

export function bomUploadImageApi(id, file) {
  const form = new FormData()
  form.append('file', file)
  return http.post(`/boms/${id}/images/`, form, uploadRequestConfig())
}

export function bomGenerateDocumentApi(id) {
  return http.post(`/boms/${id}/generate-document/`)
}

export function bomImportWorkbookApi(orderId, file) {
  const form = new FormData()
  form.append('file', file)
  return http.post(`/orders/${orderId}/boms/import-document/`, form, uploadRequestConfig())
}

export function bomSmartImportListApi(orderId) {
  return http.get(`/orders/${orderId}/boms/smart-imports/`)
}

export function bomSmartImportUploadApi(orderId, file) {
  const form = new FormData()
  form.append('file', file)
  return http.post(`/orders/${orderId}/boms/smart-imports/`, form, uploadRequestConfig())
}

export function bomSmartImportDetailApi(orderId, importId) {
  return http.get(`/orders/${orderId}/boms/smart-imports/${importId}/`)
}

export function bomSmartImportUpdateApi(orderId, importId, payload) {
  return http.patch(`/orders/${orderId}/boms/smart-imports/${importId}/`, payload)
}

export function bomSmartImportConfirmApi(orderId, importId) {
  return http.post(`/orders/${orderId}/boms/smart-imports/${importId}/confirm/`)
}

export function bomSmartImportCancelApi(orderId, importId) {
  return http.post(`/orders/${orderId}/boms/smart-imports/${importId}/cancel/`)
}

export function documentSmartImportListApi(orderId, targetKind) {
  return http.get(`/orders/${orderId}/document-smart-imports/`, { params: { target_kind: targetKind } })
}

export function documentSmartImportUploadApi(orderId, targetKind, file) {
  const form = new FormData()
  form.append('target_kind', targetKind)
  form.append('file', file)
  return http.post(`/orders/${orderId}/document-smart-imports/`, form, uploadRequestConfig())
}

export function documentSmartImportDetailApi(orderId, importId) {
  return http.get(`/orders/${orderId}/document-smart-imports/${importId}/`)
}

export function documentSmartImportUpdateApi(orderId, importId, preview) {
  return http.patch(`/orders/${orderId}/document-smart-imports/${importId}/`, { preview })
}

export function documentSmartImportConfirmApi(orderId, importId, payload = {}) {
  return http.post(`/orders/${orderId}/document-smart-imports/${importId}/confirm/`, payload)
}

export function documentSmartImportCancelApi(orderId, importId) {
  return http.post(`/orders/${orderId}/document-smart-imports/${importId}/cancel/`)
}

export function documentSmartImportRetryApi(orderId, importId) {
  return http.post(`/orders/${orderId}/document-smart-imports/${importId}/retry/`)
}

export function bomSmartImportRetryApi(orderId, importId) {
  return http.post(`/orders/${orderId}/boms/smart-imports/${importId}/retry/`)
}

export function bomDocumentListApi(orderId) {
  return http.get(`/orders/${orderId}/bom-documents/`)
}

export function bomDocumentImportApi(orderId, file, onUploadProgress = null) {
  const form = new FormData()
  form.append('file', file)
  const config = uploadRequestConfig()
  if (typeof onUploadProgress === 'function') {
    config.onUploadProgress = onUploadProgress
  }
  return http.post(`/orders/${orderId}/bom-documents/`, form, config)
}

export function bomDocumentDeleteApi(attachmentId) {
  return http.delete(`/bom-documents/${attachmentId}/`)
}

export function proformaListApi(orderId) {
  return http.get(`/orders/${orderId}/proforma-invoices/`)
}

export function proformaCreateApi(orderId, payload) {
  return http.post(`/orders/${orderId}/proforma-invoices/`, payload)
}

export function proformaUpdateApi(id, payload) {
  return http.patch(`/proforma-invoices/${id}/`, payload)
}

export function proformaDeleteApi(id) {
  return http.delete(`/proforma-invoices/${id}/`)
}

export function proformaGenerateDocumentApi(id) {
  return http.post(`/proforma-invoices/${id}/generate-document/`)
}

export function proformaImportDocumentApi(orderId, file) {
  const form = new FormData()
  form.append('file', file)
  return http.post(`/orders/${orderId}/proformas/import-document/`, form, uploadRequestConfig())
}

export function proformaUploadImageApi(id, file) {
  const form = new FormData()
  form.append('file', file)
  return http.post(`/proforma-invoices/${id}/images/`, form, uploadRequestConfig())
}

export function proformaDocumentListApi(orderId) {
  return http.get(`/orders/${orderId}/proforma-documents/`)
}

export function proformaDocumentDeleteApi(attachmentId) {
  return http.delete(`/proforma-documents/${attachmentId}/`)
}

export function purchasePoExtractListApi(orderId) {
  return http.get(`/orders/${orderId}/purchase-po-extracts/`)
}

export function purchasePoExtractBackfillApi(orderId) {
  return http.post(`/orders/${orderId}/purchase-po-extracts/backfill/`)
}

export function purchasePoExtractDeleteApi(orderId, extractId) {
  return http.delete(`/orders/${orderId}/purchase-po-extracts/${extractId}/`)
}

export function purchaseSamplePriceGetApi(orderId) {
  return http.get(`/orders/${orderId}/purchase-sample-prices/`)
}

export function purchaseSamplePriceSaveApi(orderId, payload) {
  return http.put(`/orders/${orderId}/purchase-sample-prices/`, payload)
}

export function ordersheetListApi(orderId) {
  return http.get(`/orders/${orderId}/ordersheets/`)
}

export function ordersheetCreateApi(orderId, payload) {
  return http.post(`/orders/${orderId}/ordersheets/`, payload)
}

export function ordersheetUpdateApi(id, payload) {
  return http.patch(`/ordersheets/${id}/`, payload)
}

export function ordersheetDeleteApi(id) {
  return http.delete(`/ordersheets/${id}/`)
}

export function ordersheetGenerateDocumentApi(id) {
  return http.post(`/ordersheets/${id}/generate-document/`)
}

export function ordersheetImportDocumentApi(id, file) {
  const form = new FormData()
  form.append('file', file)
  return http.post(`/ordersheets/${id}/import-document/`, form, uploadRequestConfig())
}

export function ordersheetUploadImageApi(id, file) {
  const form = new FormData()
  form.append('file', file)
  return http.post(`/ordersheets/${id}/images/`, form, uploadRequestConfig())
}

export function ordersheetDocumentListApi(orderId) {
  return http.get(`/orders/${orderId}/ordersheet-documents/`)
}

export function ordersheetDocumentDeleteApi(attachmentId) {
  return http.delete(`/ordersheet-documents/${attachmentId}/`)
}

export function analyticsEventBatchCreateApi(payload) {
  return http.post('/analytics/events/', payload, { skipTracking: true })
}

export function consoleAnalyticsOverviewApi(params) {
  return http.get('/console/analytics/overview/', { params })
}

export function consoleAnalyticsRankingApi(params) {
  return http.get('/console/analytics/rankings/', { params })
}

export function consoleAnalyticsEventListApi(params) {
  return http.get('/console/analytics/events/', { params })
}

export function consoleAnalyticsOrderStageApi(params) {
  return http.get('/console/analytics/order-stages/', { params })
}

export function consoleAnalyticsUserActivityApi(params) {
  return http.get('/console/analytics/user-activity/', { params })
}

export function consoleAnalyticsApprovalApi(params) {
  return http.get('/console/analytics/approvals/', { params })
}

export function consoleStorageReportApi() {
  return http.get('/console/storage/')
}

export function consoleStorageScanApi() {
  return http.post('/console/storage/scans/')
}

async function parseBlobError(error) {
  const blob = error instanceof Blob ? error : null
  if (!blob) throw error
  const text = await blob.text()
  try {
    throw JSON.parse(text)
  } catch (inner) {
    if (inner && inner.code) throw inner
    throw error
  }
}

export async function consoleExportDownload(kind, params) {
  try {
    const data = await http.get(`/console/exports/${kind}/`, { params, responseType: 'blob' })
    if (data instanceof Blob && (data.type || '').includes('json')) {
      throw JSON.parse(await data.text())
    }
    return data
  } catch (error) {
    await parseBlobError(error)
    throw error
  }
}

export function consoleMonitorHealthApi() {
  return http.get('/console/monitor/health/')
}

export function consoleMonitorResourcesApi() {
  return http.get('/console/monitor/resources/')
}

export function consoleMonitorQueueApi() {
  return http.get('/console/monitor/queues/')
}

export function consoleFailedJobListApi(queue) {
  return http.get('/console/monitor/failed-jobs/', { params: { queue } })
}

export function consoleFailedJobRequeueApi(queue, jobId) {
  return http.post(`/console/monitor/failed-jobs/${queue}/${jobId}/requeue/`)
}

export function consoleDocumentFailureListApi() {
  return http.get('/console/monitor/document-failures/')
}

export function consoleDocumentRetryApi(kind, id) {
  return http.post(`/console/monitor/document-failures/${kind}/${id}/retry/`)
}

export function consoleReminderSettingApi() {
  return http.get('/console/settings/reminder/')
}

export function consoleReminderSettingUpdateApi(payload) {
  return http.put('/console/settings/reminder/', payload)
}

export function consoleAiSettingApi() {
  return http.get('/console/settings/ai/')
}

export function consoleAiSettingUpdateApi(payload) {
  return http.put('/console/settings/ai/', payload)
}

export function consoleCompanyProfileApi() {
  return http.get('/console/settings/company-profile/')
}

export function consoleCompanyProfileUpdateApi(payload) {
  return http.put('/console/settings/company-profile/', payload)
}

export function consoleFreightRateListApi() {
  return http.get('/console/settings/freight-rates/')
}

export function consoleFreightRateCreateApi(payload) {
  return http.post('/console/settings/freight-rates/', payload)
}

export function consoleFreightRateUpdateApi(id, payload) {
  return http.patch(`/console/settings/freight-rates/${id}/`, payload)
}

export function consoleFreightRateDeleteApi(id) {
  return http.delete(`/console/settings/freight-rates/${id}/`)
}

export function consoleAuditLogListApi(params) {
  return http.get('/console/audit-logs/', { params })
}

export function consoleAiReportListApi(params) {
  return http.get('/console/ai-reports/', { params })
}

export function consoleAiReportCreateApi(payload) {
  return http.post('/console/ai-reports/', payload)
}

export function approvalListApi(params) {
  return http.get('/approvals/', { params })
}

export function approvalCreateApi(payload) {
  if (typeof FormData !== 'undefined' && payload instanceof FormData) {
    return http.post('/approvals/', payload, uploadRequestConfig())
  }
  return http.post('/approvals/', payload)
}

export function approvalDetailApi(id) {
  return http.get(`/approvals/${id}/`)
}

export function approvalUpdateApi(id, payload) {
  return http.patch(`/approvals/${id}/`, payload)
}

export function approvalDecisionApi(id, payload) {
  return http.post(`/approvals/${id}/decision/`, payload)
}

export function approvalWithdrawalApi(id) {
  return http.post(`/approvals/${id}/withdrawal/`, {})
}

export function approvalAttachmentUploadApi(id, formData) {
  return http.post(`/approvals/${id}/attachments/`, formData, uploadRequestConfig())
}

export function approvalAttachmentDeleteApi(id, attachmentId) {
  return http.delete(`/approvals/${id}/attachments/${attachmentId}/`)
}

export function leaveBalanceApi(params) {
  return http.get('/approvals/leave-balance/', { params })
}

export function approvalSummaryApi() {
  return http.get('/approvals/summary/')
}

export function approvalCalendarApi(params) {
  return http.get('/approvals/calendar/', { params })
}

export function approvalTranslationApi(id, targetLang) {
  return http.post(`/approvals/${id}/translation/`, { target_lang: targetLang })
}

export function releaseListApi(params) {
  return http.get('/console/releases/', { params })
}

export function releaseCreateApi(payload) {
  return http.post('/console/releases/', payload)
}

export function releaseDetailApi(id) {
  return http.get(`/console/releases/${id}/`)
}

export function releaseCancelApi(id) {
  return http.post(`/console/releases/${id}/cancel/`)
}

export function archiveHistoricalOrderListApi(params) {
  return http.get('/archive/historical-orders/', { params })
}

export function archiveHistoricalOrderDetailApi(id) {
  return http.get(`/archive/historical-orders/${id}/`)
}

export function archiveFileListApi(params) {
  return http.get('/archive/files/', { params })
}

export function archiveFilePreviewApi(id) {
  return http.post(`/archive/files/${id}/preview/`)
}

export function archiveFileExtractApi(id) {
  return http.post(`/archive/files/${id}/extract/`)
}

export function archiveHistoricalOrderExtractApi(payload) {
  return http.post('/archive/historical-orders/extract/', payload)
}

export function archiveHistoricalQuoteListApi(params) {
  return http.get('/archive/historical-quotes/', { params })
}

export function archiveHistoricalQuoteDetailApi(id) {
  return http.get(`/archive/historical-quotes/${id}/`)
}

export function archiveHistoricalQuoteUpdateApi(id, payload) {
  return http.patch(`/archive/historical-quotes/${id}/`, payload)
}

export function archiveHistoricalQuoteApproveApi(id, payload = {}) {
  return http.post(`/archive/historical-quotes/${id}/approve/`, payload)
}

export function archiveHistoricalQuoteRejectApi(id, payload = {}) {
  return http.post(`/archive/historical-quotes/${id}/reject/`, payload)
}

export function archiveHistoricalQuoteBulkApproveApi(payload) {
  return http.post('/archive/historical-quotes/bulk-approve/', payload)
}

export function archiveHistoricalQuoteBulkRejectApi(payload) {
  return http.post('/archive/historical-quotes/bulk-reject/', payload)
}

export function pricingRuleListApi(params) {
  return http.get('/pricing/rules/', { params })
}

export function pricingRuleDetailApi(id) {
  return http.get(`/pricing/rules/${id}/`)
}

export function pricingRuleCreateApi(payload) {
  return http.post('/pricing/rules/', payload)
}

export function pricingRuleUpdateApi(id, payload) {
  return http.patch(`/pricing/rules/${id}/`, payload)
}

export function pricingRulePublishApi(id, payload = {}) {
  return http.post(`/pricing/rules/${id}/publish/`, payload)
}

export function pricingRuleEffectiveApi(params) {
  return http.get('/pricing/rules/effective/', { params })
}

export function pricingExchangeRateListApi(params) {
  return http.get('/pricing/exchange-rates/', { params })
}

export function pricingExchangeRateCreateApi(payload) {
  return http.post('/pricing/exchange-rates/', payload)
}

export function pricingExchangeRateDeactivateApi(id) {
  return http.post(`/pricing/exchange-rates/${id}/deactivate/`)
}

export function pricingQuoteDraftListApi(params) {
  return http.get('/pricing/quote-drafts/', { params })
}

export function pricingQuoteDraftDetailApi(id) {
  return http.get(`/pricing/quote-drafts/${id}/`)
}

export function pricingQuoteDraftCreateApi(payload) {
  return http.post('/pricing/quote-drafts/', payload)
}

export function pricingQuoteDraftUpdateApi(id, payload) {
  return http.patch(`/pricing/quote-drafts/${id}/`, payload)
}

export function pricingQuoteDraftCalculateApi(payload) {
  return http.post('/pricing/quote-drafts/calculate/', payload)
}

export function pricingQuoteDraftSuggestApi(payload) {
  return http.post('/pricing/quote-drafts/suggest/', payload)
}

export function pricingQuoteDraftSubmitApi(id, payload = {}) {
  return http.post(`/pricing/quote-drafts/${id}/submit/`, payload)
}

export function pricingQuoteDraftApproveApi(id, payload = {}) {
  return http.post(`/pricing/quote-drafts/${id}/approve/`, payload)
}

export function pricingQuoteDraftRejectApi(id, payload = {}) {
  return http.post(`/pricing/quote-drafts/${id}/reject/`, payload)
}
