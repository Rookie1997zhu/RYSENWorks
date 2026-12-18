import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/LoginView.vue'),
      meta: { public: true },
    },
    {
      path: '/',
      component: () => import('@/views/AppLayout.vue'),
      children: [
        {
          path: '',
          redirect: () => {
            const auth = useAuthStore()
            return auth.isCustomer ? '/orders' : '/dashboard'
          },
        },
        {
          path: 'dashboard',
          name: 'dashboard',
          component: () => import('@/views/ScheduleDashboardView.vue'),
          meta: { denyCustomer: true },
        },
        {
          path: 'orders',
          name: 'orders',
          component: () => import('@/views/OrderListView.vue'),
        },
        {
          path: 'schedule',
          name: 'schedule',
          component: () => import('@/views/ScheduleView.vue'),
        },
        {
          path: 'orders/:id',
          name: 'order-detail',
          redirect: (to) => ({
            name: 'orders',
            query: {
              order: String(to.params.id),
              ...(to.query.stage ? { stage: String(to.query.stage) } : {}),
            },
          }),
        },
        {
          path: 'inventory',
          name: 'inventory',
          component: () => import('@/views/InventoryView.vue'),
          meta: { denyCustomer: true },
        },
        {
          path: 'arrivals',
          name: 'arrivals',
          component: () => import('@/views/MaterialArrivalView.vue'),
          meta: { denyCustomer: true },
        },
        {
          path: 'logistics',
          component: () => import('@/views/LogisticsView.vue'),
          meta: { denyCustomer: true },
          redirect: { name: 'logistics-pallet' },
          children: [
            {
              path: 'pallet',
              name: 'logistics-pallet',
              component: () => import('@/views/PalletCalculatorView.vue'),
              meta: { denyCustomer: true },
            },
            {
              path: 'volume',
              name: 'logistics-volume',
              component: () => import('@/views/VolumeCalculatorView.vue'),
              meta: { denyCustomer: true },
            },
          ],
        },
        { path: 'volume-calculator', redirect: { name: 'logistics-volume' } },
        { path: 'pallet-calculator', redirect: { name: 'logistics-pallet' } },
        {
          path: 'hs-codes',
          name: 'hs-codes',
          component: () => import('@/views/HsCodeView.vue'),
          meta: { denyCustomer: true },
        },
        {
          path: 'notifications',
          name: 'notifications',
          component: () => import('@/views/NotificationView.vue'),
        },
        {
          path: 'announcements',
          name: 'announcements',
          component: () => import('@/views/AnnouncementsView.vue'),
          meta: { denyCustomer: true },
        },
        {
          path: 'help',
          name: 'help',
          component: () => import('@/views/HelpView.vue'),
        },
        {
          path: 'profile',
          name: 'profile',
          // 必须懒加载：同步 import 会经 ProfileView → api → http → router 形成循环依赖，组件为 undefined 导致白屏
          component: () => import('@/views/ProfileView.vue'),
        },
        { path: 'users', name: 'users', redirect: { name: 'console-users' } },
        {
          path: 'accounting',
          component: () => import('@/views/accounting/AccountingLayout.vue'),
          meta: { admin: true, denyCustomer: true },
          children: [
            { path: '', name: 'accounting', redirect: (to) => ({ name: 'accounting-ledger', query: to.query }) },
            { path: 'ledger', name: 'accounting-ledger', component: () => import('@/views/accounting/LedgerView.vue') },
            { path: 'flow', name: 'accounting-flow', component: () => import('@/views/accounting/CashflowView.vue') },
            { path: 'summary', name: 'accounting-summary', component: () => import('@/views/accounting/SummaryView.vue') },
            { path: 'month/:month', name: 'accounting-month', component: () => import('@/views/accounting/MonthView.vue') },
          ],
        },
        {
          path: 'customers',
          name: 'customers',
          component: () => import('@/views/CustomersView.vue'),
          meta: { customersPage: true },
        },
        {
          path: 'approvals',
          name: 'approvals',
          component: () => import('@/views/ApprovalListView.vue'),
          meta: { denyCustomer: true },
        },
        {
          path: 'approvals/new/:type',
          name: 'approval-new',
          component: () => import('@/views/ApprovalFormView.vue'),
          meta: { denyCustomer: true },
        },
        {
          path: 'approvals/:id',
          name: 'approval-detail',
          component: () => import('@/views/ApprovalDetailView.vue'),
          meta: { denyCustomer: true },
        },
      ],
    },
    {
      path: '/console',
      component: () => import('@/views/console/ConsoleLayout.vue'),
      meta: { admin: true },
      children: [
        { path: '', redirect: { name: 'console-analytics' } },
        {
          path: 'announcements',
          name: 'console-announcements',
          component: () => import('@/views/console/ConsoleAnnouncementsView.vue'),
        },
        {
          path: 'analytics',
          name: 'console-analytics',
          component: () => import('@/views/console/ConsoleAnalyticsView.vue'),
        },
        {
          path: 'users',
          name: 'console-users',
          component: () => import('@/views/UsersView.vue'),
        },
        {
          path: 'login-logs',
          name: 'console-login-logs',
          component: () => import('@/views/console/ConsoleLoginLogsView.vue'),
        },
        {
          path: 'audit',
          name: 'console-audit',
          component: () => import('@/views/console/ConsoleAuditView.vue'),
        },
        {
          path: 'monitor',
          name: 'console-monitor',
          component: () => import('@/views/console/ConsoleMonitorView.vue'),
        },
        {
          path: 'storage',
          name: 'console-storage',
          component: () => import('@/views/console/ConsoleStorageView.vue'),
        },
        {
          path: 'export',
          name: 'console-export',
          component: () => import('@/views/console/ConsoleExportView.vue'),
        },
        {
          path: 'release',
          name: 'console-release',
          component: () => import('@/views/console/ConsoleReleaseView.vue'),
        },
        {
          path: 'settings',
          name: 'console-settings',
          component: () => import('@/views/console/ConsoleSettingsView.vue'),
        },
        {
          path: 'ai-reports',
          name: 'console-ai-reports',
          component: () => import('@/views/console/ConsoleAiReportView.vue'),
        },
        {
          path: 'hs-import',
          name: 'console-hs-import',
          component: () => import('@/views/console/ConsoleHsImportView.vue'),
        },
        {
          path: 'archive',
          name: 'console-archive',
          component: () => import('@/views/console/ConsoleArchiveView.vue'),
        },
        {
          path: 'archive-quotes',
          name: 'console-archive-quotes',
          component: () => import('@/views/console/ConsoleArchiveQuotesView.vue'),
        },
      ],
    },
    {
      path: '/archive',
      redirect: { name: 'console-archive' },
    },
    {
      path: '/admin-chatbot',
      component: () => import('@/views/admin-chatbot/AdminChatbotLayout.vue'),
      meta: { admin: true },
      children: [
        {
          path: '',
          redirect: { name: 'admin-chatbot-overview' },
        },
        {
          path: 'overview',
          name: 'admin-chatbot-overview',
          component: () => import('@/views/admin-chatbot/AdminChatbotOverviewView.vue'),
        },
        {
          path: 'rules',
          name: 'admin-chatbot-rules',
          component: () => import('@/views/admin-chatbot/AdminChatbotRulesView.vue'),
        },
        {
          path: 'rates',
          name: 'admin-chatbot-rates',
          component: () => import('@/views/admin-chatbot/AdminChatbotRatesView.vue'),
        },
        {
          path: 'drafts',
          name: 'admin-chatbot-drafts',
          component: () => import('@/views/admin-chatbot/AdminChatbotDraftsView.vue'),
        },
      ],
    },
  ],
})

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (!to.meta.public && !auth.isLoggedIn) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.name === 'login' && auth.isLoggedIn) {
    return { name: auth.isCustomer ? 'orders' : 'dashboard' }
  }
  if (to.meta.admin && !auth.isAdmin) {
    return { name: 'orders' }
  }
  if (to.meta.customersPage && !auth.canAccessCustomers) {
    return { name: 'orders' }
  }
  if (to.meta.denyCustomer && auth.isCustomer) {
    return { name: 'orders' }
  }
  // 客户仅允许白名单路由，避免后续新增内部页误暴露
  if (auth.isCustomer && !to.meta.public) {
    const name = to.name
    if (name && !auth.customerNavNames.includes(name)) {
      return { name: 'orders' }
    }
  }
  return true
})

export default router
