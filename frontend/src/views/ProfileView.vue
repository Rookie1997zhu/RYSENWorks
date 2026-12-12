<template>
  <div v-if="pageError" class="page">
    <h2 class="page-title">{{ t('profile.title') }}<small class="page-sub">{{ t('pageSub.profile') }}</small></h2>
    <p class="muted">{{ pageError }}</p>
    <el-button type="primary" @click="reloadPage">{{ t('common.refresh') }}</el-button>
  </div>
  <div v-else class="page">
    <h2 class="page-title">{{ t('profile.title') }}<small class="page-sub">{{ t('pageSub.profile') }}</small></h2>

    <div class="panel">
      <div class="card-head"><h3>{{ t('profile.info') }}</h3></div>
      <el-form class="responsive-form form-grid" label-position="top" @submit.prevent>
        <el-form-item class="is-full" :label="t('profile.avatar')">
          <div class="avatar-editor">
            <div class="avatar-preview" :style="profileAvatarStyle">
              <img v-if="auth.user?.avatar_url" :src="auth.user.avatar_url" alt="" />
              <span v-else>{{ profileLetter }}</span>
            </div>
            <div class="avatar-actions">
              <el-upload
                :auto-upload="false"
                :show-file-list="false"
                accept="image/jpeg,image/png,image/webp"
                :on-change="onAvatarPick"
              >
                <el-button :loading="savingAvatar">{{ t('profile.avatarChange') }}</el-button>
              </el-upload>
              <el-button
                v-if="auth.user?.avatar_url"
                link
                type="danger"
                :loading="savingAvatar"
                @click="removeAvatar"
              >
                {{ t('profile.avatarRemove') }}
              </el-button>
            </div>
          </div>
        </el-form-item>
        <el-form-item :label="t('profile.username')">
          <el-input :model-value="auth.user?.username" disabled />
        </el-form-item>
        <el-form-item :label="t('profile.role')">
          <el-input :model-value="roleLabel" disabled />
        </el-form-item>
        <el-form-item :label="t('profile.name')">
          <el-input v-model="profileForm.first_name" />
        </el-form-item>
        <el-form-item :label="t('profile.email')">
          <el-input v-model="profileForm.email" />
        </el-form-item>
        <el-form-item :label="t('profile.wechat')">
          <el-input
            :model-value="auth.user?.wechat_bound ? t('profile.wechatBound') : t('profile.wechatUnbound')"
            disabled
          />
        </el-form-item>
        <el-form-item class="is-full">
          <el-button type="primary" :loading="savingProfile" @click="saveProfile">
            {{ t('common.save') }}
          </el-button>
        </el-form-item>
      </el-form>
    </div>

    <div v-if="canManageBot" class="panel" style="margin-top: 16px">
      <div class="card-head"><h3>{{ t('profile.bot.title') }}</h3></div>
      <p class="bot-hint">{{ t('profile.bot.hint') }}</p>

      <template v-if="!botBinding">
        <p class="bot-empty">{{ t('profile.bot.empty') }}</p>
        <el-button type="primary" :loading="botBusy" @click="createBot">
          {{ t('profile.bot.create') }}
        </el-button>
      </template>

      <el-form
        v-else
        class="responsive-form form-grid"
        label-position="top"
        @submit.prevent
      >
        <el-form-item :label="t('profile.bot.botUsername')">
          <el-input :model-value="botBinding.bot_username" disabled />
        </el-form-item>
        <el-form-item :label="t('profile.bot.active')">
          <el-switch v-model="botForm.is_active" />
        </el-form-item>
        <el-form-item :label="t('profile.bot.mentionEnabled')">
          <el-switch v-model="botForm.mention_notify_enabled" />
        </el-form-item>
        <el-form-item :label="t('profile.bot.dailyEnabled')">
          <el-switch v-model="botForm.daily_summary_enabled" />
        </el-form-item>
        <el-form-item class="is-full" :label="t('profile.bot.webhook')">
          <el-input
            v-model="botForm.notify_webhook_url"
            placeholder="https://"
            clearable
          />
        </el-form-item>
        <el-form-item class="is-full" :label="t('profile.bot.stageView')">
          <div class="stage-flags">
            <el-checkbox
              v-for="stage in workStages"
              :key="`view-${stage}`"
              v-model="botForm.stage_file_view[stage]"
            >
              {{ t(`order.stages.${stage}`) }}
            </el-checkbox>
          </div>
        </el-form-item>
        <el-form-item class="is-full" :label="t('profile.bot.stageUpload')">
          <div class="stage-flags">
            <el-checkbox
              v-for="stage in workStages"
              :key="`upload-${stage}`"
              v-model="botForm.stage_upload[stage]"
            >
              {{ t(`order.stages.${stage}`) }}
            </el-checkbox>
          </div>
        </el-form-item>
        <el-form-item class="is-full">
          <el-button type="primary" :loading="botBusy" @click="saveBot">
            {{ t('profile.bot.save') }}
          </el-button>
          <el-button :loading="botBusy" @click="rotateBotToken">
            {{ t('profile.bot.rotate') }}
          </el-button>
        </el-form-item>
        <el-alert
          v-if="plainToken"
          class="is-full"
          type="warning"
          :closable="false"
          show-icon
          style="margin-bottom: 12px"
        >
          <template #title>{{ t('profile.bot.tokenOnce') }}</template>
          <div class="token-row">
            <code class="token-text">{{ plainToken }}</code>
            <el-button size="small" @click="copyToken">{{ t('profile.bot.copyToken') }}</el-button>
          </div>
        </el-alert>
      </el-form>
    </div>

    <div class="panel" style="margin-top: 16px">
      <div class="card-head"><h3>{{ t('profile.changePassword') }}</h3></div>
      <el-form
        ref="passwordFormRef"
        class="responsive-form form-grid is-three"
        label-position="top"
        :model="passwordForm"
        :rules="passwordRules"
        scroll-to-error
        @submit.prevent="changePassword"
      >
        <el-form-item :label="t('profile.oldPassword')" prop="old_password">
          <el-input v-model="passwordForm.old_password" type="password" show-password />
        </el-form-item>
        <el-form-item :label="t('profile.newPassword')" prop="password">
          <el-input v-model="passwordForm.password" type="password" show-password />
        </el-form-item>
        <el-form-item :label="t('profile.confirmPassword')" prop="confirm">
          <el-input v-model="passwordForm.confirm" type="password" show-password />
        </el-form-item>
        <el-form-item class="is-full">
          <el-button type="primary" :loading="savingPassword" @click="changePassword">
            {{ t('profile.changePassword') }}
          </el-button>
        </el-form-item>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { computed, onErrorCaptured, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  botBindingCreateApi,
  botBindingGetApi,
  botBindingRotateTokenApi,
  botBindingUpdateApi,
  meAvatarDeleteApi,
  meAvatarUploadApi,
  meChangePasswordApi,
  meUpdateApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'

const WORK_STAGES = ['order', 'purchase', 'warehouse', 'production', 'shipping']

const { t } = useI18n()
const auth = useAuthStore()
const pageError = ref('')
const savingProfile = ref(false)
const savingAvatar = ref(false)
const savingPassword = ref(false)
const passwordFormRef = ref(null)
const botBusy = ref(false)
const botBinding = ref(null)
const plainToken = ref('')
const workStages = WORK_STAGES

const botForm = reactive({
  is_active: true,
  mention_notify_enabled: true,
  daily_summary_enabled: true,
  notify_webhook_url: '',
  stage_file_view: Object.fromEntries(WORK_STAGES.map((s) => [s, false])),
  stage_upload: Object.fromEntries(WORK_STAGES.map((s) => [s, false])),
})

const canManageBot = computed(
  () => !!auth.user && auth.user.role !== 'customer' && auth.user.role !== 'bot',
)

const profileForm = reactive({
  first_name: '',
  email: '',
})

const passwordForm = reactive({
  old_password: '',
  password: '',
  confirm: '',
})

const passwordRules = computed(() => ({
  old_password: [
    {
      required: true,
      message: t('profile.passwordRequired'),
      trigger: 'blur',
    },
  ],
  password: [
    {
      required: true,
      message: t('profile.passwordRequired'),
      trigger: 'blur',
    },
    {
      min: 6,
      message: t('profile.passwordTooShort'),
      trigger: 'blur',
    },
  ],
  confirm: [
    {
      required: true,
      trigger: 'blur',
      validator: (_rule, value, callback) => {
        if (!value) {
          callback(new Error(t('profile.passwordRequired')))
          return
        }
        if (value !== passwordForm.password) {
          callback(new Error(t('profile.passwordMismatch')))
          return
        }
        callback()
      },
    },
  ],
}))

const roleLabel = computed(() => {
  const role = auth.user?.role
  if (!role) return ''
  const key = `roles.${role}`
  const label = t(key)
  return label === key ? String(role) : label
})

onErrorCaptured((err) => {
  pageError.value = err?.message || t('common.error')
  return false
})

function reloadPage() {
  pageError.value = ''
  window.location.reload()
}

const profileLetter = computed(() => {
  const name = auth.user?.first_name || auth.user?.username || '?'
  return String(name).trim().slice(0, 1).toUpperCase() || '?'
})

const profileAvatarStyle = computed(() => {
  if (auth.user?.avatar_url) return {}
  const colors = ['#0f766e', '#1d4ed8', '#b45309', '#7c3aed', '#be123c', '#0369a1']
  const index = Number(auth.user?.id) || 0
  return { background: colors[Math.abs(index) % colors.length] }
})

async function onAvatarPick(uploadFile) {
  const file = uploadFile?.raw
  if (!file) return
  savingAvatar.value = true
  try {
    const res = await meAvatarUploadApi(file)
    auth.setUser(res.data)
    ElMessage.success(t('profile.avatarUpdated'))
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    savingAvatar.value = false
  }
}

async function removeAvatar() {
  savingAvatar.value = true
  try {
    const res = await meAvatarDeleteApi()
    auth.setUser(res.data)
    ElMessage.success(t('profile.avatarRemoved'))
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    savingAvatar.value = false
  }
}

function syncProfileForm() {
  profileForm.first_name = auth.user?.first_name || ''
  profileForm.email = auth.user?.email || ''
}

async function saveProfile() {
  savingProfile.value = true
  try {
    const res = await meUpdateApi({
      first_name: profileForm.first_name.trim(),
      email: profileForm.email.trim(),
    })
    auth.setUser(res.data)
    syncProfileForm()
    ElMessage.success(t('profile.saveSuccess'))
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    savingProfile.value = false
  }
}

async function changePassword() {
  try {
    await passwordFormRef.value?.validate()
  } catch {
    return
  }
  savingPassword.value = true
  try {
    await meChangePasswordApi({
      old_password: passwordForm.old_password,
      password: passwordForm.password,
    })
    passwordForm.old_password = ''
    passwordForm.password = ''
    passwordForm.confirm = ''
    passwordFormRef.value?.clearValidate()
    ElMessage.success(t('profile.passwordSuccess'))
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    savingPassword.value = false
  }
}

function emptyStageFlags() {
  return Object.fromEntries(WORK_STAGES.map((s) => [s, false]))
}

function syncBotForm(binding) {
  botBinding.value = binding
  if (!binding) {
    botForm.is_active = true
    botForm.mention_notify_enabled = true
    botForm.daily_summary_enabled = true
    botForm.notify_webhook_url = ''
    botForm.stage_file_view = emptyStageFlags()
    botForm.stage_upload = emptyStageFlags()
    return
  }
  botForm.is_active = !!binding.is_active
  botForm.mention_notify_enabled = !!binding.mention_notify_enabled
  botForm.daily_summary_enabled = !!binding.daily_summary_enabled
  botForm.notify_webhook_url = binding.notify_webhook_url || ''
  botForm.stage_file_view = {
    ...emptyStageFlags(),
    ...(binding.stage_file_view || {}),
  }
  botForm.stage_upload = {
    ...emptyStageFlags(),
    ...(binding.stage_upload || {}),
  }
}

async function loadBotBinding() {
  if (!canManageBot.value) return
  try {
    const res = await botBindingGetApi()
    syncBotForm(res.data?.binding || null)
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  }
}

async function createBot() {
  botBusy.value = true
  try {
    const res = await botBindingCreateApi()
    syncBotForm(res.data?.binding || null)
    if (res.data?.api_token) plainToken.value = res.data.api_token
    ElMessage.success(t('profile.bot.created'))
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    botBusy.value = false
  }
}

async function saveBot() {
  botBusy.value = true
  try {
    const res = await botBindingUpdateApi({
      is_active: botForm.is_active,
      mention_notify_enabled: botForm.mention_notify_enabled,
      daily_summary_enabled: botForm.daily_summary_enabled,
      notify_webhook_url: botForm.notify_webhook_url.trim(),
      stage_file_view: { ...botForm.stage_file_view },
      stage_upload: { ...botForm.stage_upload },
    })
    syncBotForm(res.data?.binding || null)
    ElMessage.success(t('profile.bot.updated'))
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    botBusy.value = false
  }
}

async function rotateBotToken() {
  try {
    await ElMessageBox.confirm(t('profile.bot.rotateConfirm'), { type: 'warning' })
  } catch {
    return
  }
  botBusy.value = true
  try {
    const res = await botBindingRotateTokenApi()
    syncBotForm(res.data?.binding || null)
    if (res.data?.api_token) plainToken.value = res.data.api_token
    ElMessage.success(t('profile.bot.rotated'))
  } catch (e) {
    ElMessage.error(e?.message || t('common.error'))
  } finally {
    botBusy.value = false
  }
}

async function copyToken() {
  if (!plainToken.value) return
  try {
    await navigator.clipboard.writeText(plainToken.value)
    ElMessage.success(t('profile.bot.copied'))
  } catch {
    ElMessage.error(t('common.error'))
  }
}

onMounted(async () => {
  try {
    await auth.fetchMe()
  } catch {
    /* keep cached user */
  }
  syncProfileForm()
  await loadBotBinding()
})
</script>

<style scoped>
.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 16px;
  max-width: 760px;
}
.form-grid.is-three {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.form-grid > .is-full {
  grid-column: 1 / -1;
}
.form-grid :deep(.el-form-item.is-full) {
  grid-column: 1 / -1;
}
@media (max-width: 640px) {
  .form-grid,
  .form-grid.is-three {
    grid-template-columns: minmax(0, 1fr);
  }
}
.bot-hint {
  margin: 0 0 12px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
  line-height: 1.5;
}
.bot-empty {
  margin: 0 0 12px;
  color: var(--el-text-color-secondary);
}
.stage-flags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
}
.token-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  flex-wrap: wrap;
}
.token-text {
  font-size: 12px;
  word-break: break-all;
}
.avatar-editor {
  display: flex;
  align-items: center;
  gap: 12px;
}
.avatar-preview {
  width: 64px;
  height: 64px;
  border-radius: 50%;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 24px;
  font-weight: 600;
  background: var(--erp-accent, #007e73);
  flex-shrink: 0;
}
.avatar-preview img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.avatar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>
