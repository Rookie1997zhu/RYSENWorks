import { computed, ref } from 'vue'
import { isPushRegistered } from '../utils/push.js'
import { registerPushSingleFlight } from '../services/sessionLifecycle.js'

/**
 * 系统授权与设备注册状态拆分（不展示 CID）。
 */
export function useNotificationSettings() {
  const systemPermission = ref('unknown') // granted | denied | unknown
  const registerStatus = ref(isPushRegistered() ? 'ready' : 'idle') // idle | ready | failed | loading
  const lastError = ref('')

  const statusLabelKey = computed(() => {
    if (systemPermission.value === 'denied') return 'profile.pushPermissionDenied'
    if (registerStatus.value === 'loading') return 'profile.pushRegistering'
    if (registerStatus.value === 'failed') return 'profile.pushRegisterFailed'
    if (registerStatus.value === 'ready' && systemPermission.value !== 'denied') {
      return 'profile.pushOn'
    }
    if (systemPermission.value === 'unknown' && registerStatus.value === 'idle') {
      return 'profile.pushOff'
    }
    return 'profile.pushOff'
  })

  function refreshLocalFlags() {
    if (isPushRegistered() && registerStatus.value !== 'loading') {
      registerStatus.value = 'ready'
    }
  }

  async function probeSystemPermission() {
    // App-plus：尽量读取通知权限；不可用则保持 unknown
    try {
      // #ifdef APP-PLUS
      if (typeof plus !== 'undefined' && plus.android) {
        const main = plus.android.runtimeMainActivity()
        const NotificationManagerCompat = plus.android.importClass(
          'androidx.core.app.NotificationManagerCompat',
        )
        const enabled = NotificationManagerCompat.from(main).areNotificationsEnabled()
        systemPermission.value = enabled ? 'granted' : 'denied'
        return systemPermission.value
      }
      // #endif
    } catch (_) {
      /* fall through */
    }
    systemPermission.value = 'unknown'
    return systemPermission.value
  }

  async function retryRegister() {
    registerStatus.value = 'loading'
    lastError.value = ''
    try {
      await registerPushSingleFlight()
      registerStatus.value = 'ready'
      await probeSystemPermission()
      return true
    } catch (err) {
      registerStatus.value = 'failed'
      lastError.value = err?.message || 'REGISTER_FAILED'
      return false
    }
  }

  function openSystemSettings() {
    try {
      // #ifdef APP-PLUS
      if (typeof plus !== 'undefined' && plus.runtime) {
        plus.runtime.openURL('app-settings:')
        return
      }
      // #endif
    } catch (_) {
      /* ignore */
    }
    uni.showToast({ title: '请在系统设置中开启通知', icon: 'none' })
  }

  return {
    systemPermission,
    registerStatus,
    lastError,
    statusLabelKey,
    refreshLocalFlags,
    probeSystemPermission,
    retryRegister,
    openSystemSettings,
  }
}
