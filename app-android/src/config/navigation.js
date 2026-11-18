/** Tab 目的地稳定 ID（勿用魔法数字做角标映射） */
export const TAB_DESTINATIONS = [
  {
    id: 'orders',
    index: 0,
    pagePath: 'pages/orders/index',
    textKey: 'tabBar.orders',
    iconPath: 'static/tab/orders.png',
    selectedIconPath: 'static/tab/orders-active.png',
  },
  {
    id: 'schedule',
    index: 1,
    pagePath: 'pages/schedule/index',
    textKey: 'tabBar.schedule',
    iconPath: 'static/tab/schedule.png',
    selectedIconPath: 'static/tab/schedule-active.png',
  },
  {
    id: 'inventory',
    index: 2,
    pagePath: 'pages/inventory/index',
    textKey: 'tabBar.inventory',
    iconPath: 'static/tab/inventory.png',
    selectedIconPath: 'static/tab/inventory-active.png',
  },
  {
    id: 'arrivals',
    index: 3,
    pagePath: 'pages/arrivals/index',
    textKey: 'tabBar.arrivals',
    iconPath: 'static/tab/arrivals.png',
    selectedIconPath: 'static/tab/arrivals-active.png',
  },
  {
    id: 'profile',
    index: 4,
    pagePath: 'pages/profile/index',
    textKey: 'tabBar.profile',
    iconPath: 'static/tab/profile.png',
    selectedIconPath: 'static/tab/profile-active.png',
  },
]

export function tabIndexById(id) {
  const found = TAB_DESTINATIONS.find((item) => item.id === id)
  return found ? found.index : -1
}

export function tabById(id) {
  return TAB_DESTINATIONS.find((item) => item.id === id) || null
}

export const BRAND_NAME = 'RYSENWorks'
export const TITLE_BAR_BG = '#FFFFFF'
export const TITLE_BAR_COLOR = '#1A3A4A'
export const ACCENT_COLOR = '#126B62'
