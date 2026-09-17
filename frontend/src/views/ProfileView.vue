<template>
  <div class="page">
    <h2 class="page-title">{{ t('profile.title') }}</h2>

    <div class="panel">
      <h3 class="section-title">{{ t('profile.info') }}</h3>
      <el-form class="responsive-form" label-width="110px" style="max-width: 520px" @submit.prevent>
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
      <el-form class="responsive-form" label-width="110px" style="max-width: 520px" @submit.prevent>
        <el-form-item :label="t('profile.oldPassword')">
          <el-input v-model="passwordForm.old_password" type="password" show-password />
        </el-form-item>
        <el-form-item :label="t('profile.newPassword')">
          <el-input v-model="passwordForm.password" type="password" show-password />
        </el-form-item>
        <el-form-item :label="t('profile.confirmPassword')">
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
import { meChangePasswordApi, meUpdateApi } from '@/api'
import { useAuthStore } from '@/stores/auth'

const { t } = useI18n()
const auth = useAuthStore()
const savingProfile = ref(false)
const savingPassword = ref(false)

const profileForm = reactive({
  first_name: '',
  email: '',
})

const passwordForm = reactive({
  old_password: '',
  password: '',
  confirm: '',
})

const roleLabel = computed(() => {
  const role = auth.user?.role
  return role ? t(`roles.${role}`) : ''
})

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
  if (!passwordForm.old_password || !passwordForm.password) {
    ElMessage.warning(t('profile.passwordRequired'))
    return
  }
  if (passwordForm.password.length < 6) {
    ElMessage.warning(t('profile.passwordTooShort'))
    return
  }
  if (passwordForm.password !== passwordForm.confirm) {
    ElMessage.warning(t('profile.passwordMismatch'))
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
</style>
