import http, { UPLOAD_TIMEOUT } from './http'

const base = '/accounting'

export const ledgerApi = (params) => http.get(`${base}/ledger/`, { params })
export const ledgerUpdateApi = (orderId, payload) => http.patch(`${base}/ledger/${orderId}/`, payload)
export const ledgerExportApi = (payload) =>
  http.post(`${base}/ledger/export/`, payload, { responseType: 'blob', timeout: UPLOAD_TIMEOUT })
export const reportExportApi = (year) =>
  http.post(`${base}/report/export/`, { year }, { responseType: 'blob', timeout: UPLOAD_TIMEOUT })
export const ledgerSettleApi = (order_ids, settled) => http.post(`${base}/ledger/settle/`, { order_ids, settled })
export const paymentsApi = (orderId) => http.get(`${base}/ledger/${orderId}/payments/`)
export const paymentCreateApi = (orderId, payload) => http.post(`${base}/ledger/${orderId}/payments/`, payload)
export const paymentUpdateApi = (id, payload) => http.patch(`${base}/payments/${id}/`, payload)
export const paymentDeleteApi = (id) => http.delete(`${base}/payments/${id}/`)
export const salesApi = (year, month) => http.get(`${base}/sales/${year}/${month}/`)
export const salesSaveApi = (year, month, payload) => http.put(`${base}/sales/${year}/${month}/`, payload)
export const expensesApi = (params) => http.get(`${base}/expenses/`, { params })
export const expenseCreateApi = (payload) => http.post(`${base}/expenses/`, payload)
export const expenseUpdateApi = (id, payload) => http.patch(`${base}/expenses/${id}/`, payload)
export const expenseDeleteApi = (id) => http.delete(`${base}/expenses/${id}/`)

export const payoutsApi = (params) => http.get(`${base}/payouts/`, { params })
export const payoutCreateApi = (payload) => http.post(`${base}/payouts/`, payload)
export const payoutUpdateApi = (id, payload) => http.patch(`${base}/payouts/${id}/`, payload)
export const payoutDeleteApi = (id) => http.delete(`${base}/payouts/${id}/`)

export const payrollApi = (year, month) => http.get(`${base}/payroll/${year}/${month}/`)
export const paySaveApi = (year, month, employeeId, amount) =>
  http.put(`${base}/payroll/${year}/${month}/${employeeId}/`, { amount })
export const employeeCreateApi = (payload) => http.post(`${base}/employees/`, payload)
export const employeeUpdateApi = (id, payload) => http.patch(`${base}/employees/${id}/`, payload)
export const employeeDeleteApi = (id) => http.delete(`${base}/employees/${id}/`)
export const attendanceCreateApi = (payload) => http.post(`${base}/attendance/`, payload)
export const attendanceDeleteApi = (id) => http.delete(`${base}/attendance/${id}/`)

export const cashflowApi = (params) => http.get(`${base}/cashflow/`, { params })
export const cashflowUnassignedApi = () => http.get(`${base}/cashflow/unassigned/`)
export const cashEntryCreateApi = (payload) => http.post(`${base}/cashflow/entries/`, payload)
export const cashEntryUpdateApi = (id, payload) => http.patch(`${base}/cashflow/entries/${id}/`, payload)
export const cashEntryDeleteApi = (id) => http.delete(`${base}/cashflow/entries/${id}/`)
export const accountSettingsApi = () => http.get(`${base}/cashflow/settings/`)
export const accountSettingsSaveApi = (payload) => http.put(`${base}/cashflow/settings/`, payload)

export const summaryApi = (year) => http.get(`${base}/summary/`, { params: { year } })

export const attachmentsApi = (owner_type, owner_id) =>
  http.get(`${base}/attachments/`, { params: { owner_type, owner_id } })
export function attachmentUploadApi(ownerType, ownerId, file) {
  const form = new FormData()
  form.append('owner_type', ownerType)
  form.append('owner_id', String(ownerId))
  form.append('file', file)
  return http.post(`${base}/attachments/`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: UPLOAD_TIMEOUT,
  })
}
export const attachmentDeleteApi = (id) => http.delete(`${base}/attachments/${id}/`)
export const attachmentDownloadApi = (id) =>
  http.get(`${base}/attachments/${id}/download/`, { responseType: 'blob', timeout: UPLOAD_TIMEOUT })
