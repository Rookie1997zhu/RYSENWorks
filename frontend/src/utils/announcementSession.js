// 同一次浏览器会话只自动弹一次：用会话 cookie，多开标签页也不重复弹。退出登录时清掉。
const NAME = 'erp_announced'

export function popupAlreadyShown(userId) {
  return document.cookie.split('; ').includes(`${NAME}=${userId}`)
}

export function markPopupShown(userId) {
  document.cookie = `${NAME}=${userId}; path=/; SameSite=Lax`
}

export function resetPopupShown() {
  document.cookie = `${NAME}=; path=/; max-age=0; SameSite=Lax`
}
