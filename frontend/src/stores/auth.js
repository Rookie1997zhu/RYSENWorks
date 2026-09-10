import { defineStore } from 'pinia'
import { loginApi, meApi } from '@/api'

const ACCESS_KEY = 'erp_access'
const REFRESH_KEY = 'erp_refresh'
const USER_KEY = 'erp_user'

const ROLE_STAGES = {
  purchase: ['purchase'],
  warehouse: ['warehouse', 'shipping'],
  production: ['production'],
}

const ALL_STAGES = ['order', 'purchase', 'warehouse', 'production', 'shipping']

export const useAuthStore = defineStore('auth', {
  state: () => ({
    accessToken: localStorage.getItem(ACCESS_KEY) || '',
    refreshToken: localStorage.getItem(REFRESH_KEY) || '',
    user: JSON.parse(localStorage.getItem(USER_KEY) || 'null'),
  }),
  getters: {
    isLoggedIn: (s) => Boolean(s.accessToken),
    isAdmin: (s) => s.user?.role === 'admin',
    isPurchase: (s) => s.user?.role === 'purchase',
    isWarehouseRole: (s) => s.user?.role === 'warehouse',
    isProduction: (s) => s.user?.role === 'production',
    isCustomer: (s) => s.user?.role === 'customer',
    canAccessCustomers: (s) => s.user?.role === 'admin' || s.user?.role === 'customer',
    canOperateInventory: (s) => ['warehouse', 'admin'].includes(s.user?.role),
    canViewInventory: (s) => Boolean(s.user?.role) && s.user?.role !== 'customer',
    canManageOrders: (s) => Boolean(s.user?.role) && s.user?.role !== 'customer',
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
    async fetchMe() {
      const res = await meApi()
      this.user = res.data
      localStorage.setItem(USER_KEY, JSON.stringify(this.user))
    },
    setUser(user) {
      this.user = user
      localStorage.setItem(USER_KEY, JSON.stringify(this.user))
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
    },
  },
})
