import http, { UPLOAD_TIMEOUT } from './http'

const base = '/announcements'

export const announcementListApi = () => http.get(`${base}/`)
export const announcementPopupApi = () => http.get(`${base}/popup/`)
export const announcementUnreadApi = () => http.get(`${base}/unread-count/`)
export const announcementReadApi = (id) => http.post(`${base}/${id}/read/`)
export const announcementHideApi = (ids) => http.post(`${base}/hide/`, { ids })
export const announcementTranslateApi = (id, target_lang) =>
  http.post(`${base}/${id}/translate/`, { target_lang }, { timeout: UPLOAD_TIMEOUT })
export const announcementDownloadApi = (id) =>
  http.get(`${base}/attachments/${id}/download/`, { responseType: 'blob', timeout: UPLOAD_TIMEOUT })

export const announcementManageListApi = () => http.get(`${base}/manage/`)
export const announcementCreateApi = (payload) => http.post(`${base}/manage/`, payload)
export const announcementUpdateApi = (id, payload) => http.patch(`${base}/manage/${id}/`, payload)
export const announcementDeleteApi = (id) => http.delete(`${base}/manage/${id}/`)
export const announcementAttachmentDeleteApi = (id) => http.delete(`${base}/manage/attachments/${id}/`)

function upload(url, file) {
  const form = new FormData()
  form.append('file', file)
  return http.post(url, form, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: UPLOAD_TIMEOUT })
}
export const announcementImageApi = (file) => upload(`${base}/manage/images/`, file)
export const announcementAttachmentApi = (id, file) => upload(`${base}/manage/${id}/attachments/`, file)
