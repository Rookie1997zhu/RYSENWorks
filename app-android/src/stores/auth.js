const ACCESS_KEY = 'erp_access_token'
const REFRESH_KEY = 'erp_refresh_token'
const USER_KEY = 'erp_user'

export function getAccessToken() {
  return uni.getStorageSync(ACCESS_KEY) || ''
}

export function getRefreshToken() {
  return uni.getStorageSync(REFRESH_KEY) || ''
}

export function getUser() {
  try {
    const raw = uni.getStorageSync(USER_KEY)
    return raw ? (typeof raw === 'string' ? JSON.parse(raw) : raw) : null
  } catch {
    return null
  }
}

export function setAuth({ access, refresh, user }) {
  if (access) uni.setStorageSync(ACCESS_KEY, access)
  if (refresh) uni.setStorageSync(REFRESH_KEY, refresh)
  if (user) uni.setStorageSync(USER_KEY, JSON.stringify(user))
}

export function clearAuth() {
  uni.removeStorageSync(ACCESS_KEY)
  uni.removeStorageSync(REFRESH_KEY)
  uni.removeStorageSync(USER_KEY)
}

export function isLoggedIn() {
  return Boolean(getAccessToken())
}
