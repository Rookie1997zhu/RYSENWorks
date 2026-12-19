import { resetPopupShown } from '@/utils/announcementSession'
import { defineStore } from 'pinia'
import { loginApi, meApi, refreshAccessApi } from '@/api'

export const ACCESS_KEY = 'erp_access'
export const REFRESH_KEY = 'erp_refresh'
export const USER_KEY = 'erp_user'

const ROLE_STAGES = {
  purchase: ['purchase'],
  warehouse: ['warehouse', 'shipping'],
  production: ['production'],
}

const ALL_STAGES = ['order', 'purchase', 'warehouse', 'production', 'shipping']

function userCan(user, code) {
  if (!user || !code) return false
  if (user.role === 'admin') return true
  if (user.role === 'customer') return false
  return (user.permissions || []).includes(code)
}

function readStoredUser() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || 'null')
  } catch {
    return null
  }
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    accessToken: localStorage.getItem(ACCESS_KEY) || '',
    refreshToken: localStorage.getItem(REFRESH_KEY) || '',
    user: readStoredUser(),
  }),
  getters: {
    isLoggedIn: (s) => Boolean(s.accessToken),
    isAdmin: (s) => s.user?.role === 'admin',
    isPurchase: (s) => s.user?.role === 'purchase',
    isWarehouseRole: (s) => s.user?.role === 'warehouse',
    isProduction: (s) => s.user?.role === 'production',
    isCustomer: (s) => s.user?.role === 'customer',
    can: (s) => (code) => userCan(s.user, code),
    canAccessCustomers: (s) => {
      if (!s.user) return false
      if (s.user.role === 'customer' || s.user.role === 'admin') return true
      return userCan(s.user, 'customer.view')
    },
    canOperateInventory: (s) => userCan(s.user, 'inventory.edit'),
    canDeleteInventory: (s) => userCan(s.user, 'inventory.delete'),
    canViewInventory: (s) => userCan(s.user, 'inventory.view'),
    canManageOrders: (s) => userCan(s.user, 'order.create'),
    canEditOrders: (s) => userCan(s.user, 'order.edit'),
    canDeleteOrders: (s) => userCan(s.user, 'order.delete'),
    canEditOrderMeta: (s) => userCan(s.user, 'order.meta_edit'),
    canReviewAttachment: (s) => userCan(s.user, 'attachment.review'),
    canManageHolidays: (s) => userCan(s.user, 'holiday.manage'),
    /** 客户工作台允许的导航名（与路由 name 对齐） */
    customerNavNames: () => ['orders', 'order-detail', 'schedule', 'notifications', 'help', 'profile', 'customers'],
    fileViewStages: (s) => s.user?.file_view_stages || {},
    hasAnyFileView: (s) => {
      const map = s.user?.file_view_stages || {}
      return ALL_STAGES.some((stage) => map[stage])
    },
  },
  actions: {
    async login(username, password) {
      const res = await loginApi(username, password)
      this.accessToken = res.data.access
      this.refreshToken = res.data.refresh
      this.user = res.data.user
      localStorage.setItem(ACCESS_KEY, this.accessToken)
      localStorage.setItem(REFRESH_KEY, this.refreshToken)
      localStorage.setItem(USER_KEY, JSON.stringify(this.user))
    },
    async refreshSession() {
      if (!this.refreshToken) {
        throw new Error('NO_REFRESH_TOKEN')
      }
      const res = await refreshAccessApi(this.refreshToken)
      const access = res.data?.access
      if (!access) {
        throw new Error('REFRESH_NO_ACCESS')
      }
      this.accessToken = access
      localStorage.setItem(ACCESS_KEY, this.accessToken)
      if (res.data.refresh) {
        this.refreshToken = res.data.refresh
        localStorage.setItem(REFRESH_KEY, this.refreshToken)
      }
      return this.accessToken
    },
    async fetchMe() {
      const res = await meApi()
      this.user = res.data
      localStorage.setItem(USER_KEY, JSON.stringify(this.user))
    },
    setUser(user) {
      this.user = user
      localStorage.setItem(USER_KEY, JSON.stringify(this.user))
    },
    hydrateFromStorage() {
      this.accessToken = localStorage.getItem(ACCESS_KEY) || ''
      this.refreshToken = localStorage.getItem(REFRESH_KEY) || ''
      this.user = readStoredUser()
    },
    canViewStageFiles(stage) {
      if (!this.user) return false
      if (this.user.role === 'admin') return true
      const map = this.user.file_view_stages || {}
      return Boolean(map[stage])
    },
    canUploadOrAdvance(stage) {
      if (!this.user) return false
      if (this.user.role === 'admin') {
        return ['order', 'purchase', 'warehouse', 'production', 'shipping'].includes(stage)
      }
      const allowed = ROLE_STAGES[this.user.role] || []
      return allowed.includes(stage)
    },
    canRollback(currentStage) {
      if (!this.user || !currentStage || currentStage === 'order') return false
      const flow = ['order', 'purchase', 'warehouse', 'production', 'shipping', 'done']
      const idx = flow.indexOf(currentStage)
      if (idx <= 0) return false
      return this.canUploadOrAdvance(flow[idx - 1])
    },
    canDeleteAttachment(attachment) {
      if (!this.user) return false
      if (this.user.role === 'admin') return true
      return attachment.uploaded_by === this.user.id
    },
    logout() {
      this.accessToken = ''
      this.refreshToken = ''
      this.user = null
      localStorage.removeItem(ACCESS_KEY)
      localStorage.removeItem(REFRESH_KEY)
      localStorage.removeItem(USER_KEY)
      resetPopupShown()
    },
  },
})
