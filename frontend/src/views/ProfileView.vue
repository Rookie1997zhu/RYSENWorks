<template>
  <div class="page">
    <h2 class="page-title">{{ t('profile.title') }}</h2>

    <div class="panel">
      <h3 class="section-title">{{ t('profile.info') }}</h3>
      <el-form class="responsive-form" label-width="110px" style="max-width: 520px" @submit.prevent>
        <el-form-item :label="t('profile.avatar')">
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
        <el-form-item :label="t('profile.wechat')">
          <el-input
            :model-value="auth.user?.wechat_bound ? t('profile.wechatBound') : t('profile.wechatUnbound')"
            disabled
          />
        </el-form-item>
        <el-form-item :label="t('profile.name')">
          <el-input v-model="profileForm.first_name" />
        </el-form-item>
        <el-form-item :label="t('profile.email')">
          <el-input v-model="profileForm.email" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="savingProfile" @click="saveProfile">
            {{ t('common.save') }}
          </el-button>
        </el-form-item>
      </el-form>
    </div>

    <div class="panel" style="margin-top: 16px">
      <h3 class="section-title">{{ t('profile.changePassword') }}</h3>
      <el-form
        ref="passwordFormRef"
        class="responsive-form"
        label-width="110px"
        style="max-width: 520px"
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
        <el-form-item>
          <el-button type="primary" :loading="savingPassword" @click="changePassword">
            {{ t('profile.changePassword') }}
          </el-button>
        </el-form-item>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { meAvatarDeleteApi, meAvatarUploadApi, meChangePasswordApi, meUpdateApi } from '@/api'
import { useAuthStore } from '@/stores/auth'

const { t } = useI18n()
const auth = useAuthStore()
const savingProfile = ref(false)
const savingAvatar = ref(false)
const savingPassword = ref(false)
const passwordFormRef = ref(null)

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
  return role ? t(`roles.${role}`) : ''
})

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

onMounted(async () => {
  try {
    await auth.fetchMe()
  } catch {
    /* keep cached user */
  }
  syncProfileForm()
})
</script>

<style scoped>
.section-title {
  margin: 0 0 16px;
  font-size: 16px;
  font-weight: 600;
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
  background: #0f766e;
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
