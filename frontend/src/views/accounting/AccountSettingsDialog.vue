<template>
  <el-dialog
    :model-value="visible"
    :title="t('accounting.accountSettings.title')"
    width="min(520px, 96vw)"
    destroy-on-close
    @close="emit('close')"
  >
    <el-form v-loading="loading" label-position="top" @submit.prevent>
      <div v-for="a in ACCOUNTS" :key="a" class="acct">
        <h4>{{ t(`accounting.accountSettings.${a}`) }}</h4>
        <div class="grid">
          <el-form-item :label="t('accounting.accountSettings.opening')">
            <el-input v-model="form[`${a}_opening`]" inputmode="decimal" />
          </el-form-item>
          <el-form-item :label="t('accounting.accountSettings.start')">
            <el-date-picker v-model="form[`${a}_start`]" type="date" value-format="YYYY-MM-DD" />
          </el-form-item>
        </div>
      </div>
      <el-form-item :label="t('accounting.accountSettings.loan')">
        <el-input v-model="form.opening_loan" inputmode="decimal" />
      </el-form-item>
      <p class="hint">{{ t('accounting.accountSettings.hint') }}</p>
    </el-form>
    <template #footer>
      <el-button @click="emit('close')">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="busy" :disabled="loading || !loaded" @click="save">{{ t('common.save') }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
// 两个账户的期初余额、起算日期和期初未还借款。
import { reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { accountSettingsApi, accountSettingsSaveApi } from '@/api/accounting'
import { errorText } from './money'

const props = defineProps({ visible: { type: Boolean, default: false } })
const emit = defineEmits(['close', 'saved'])
const { t } = useI18n()
const ACCOUNTS = ['public', 'private']
const loading = ref(false)
// 没读到现有设置就不让保存，免得把表单里的 0 和空日期写回去
const loaded = ref(false)
const busy = ref(false)
const form = reactive({ public_opening: '0', public_start: null, private_opening: '0', private_start: null, opening_loan: '0' })
const clean = (text) => String(text ?? '').replace(/[,¥￥\s]/g, '') || '0'

watch(
  () => props.visible,
  async (open) => {
    if (!open) return
    loaded.value = false
    loading.value = true
    try {
      Object.assign(form, (await accountSettingsApi()).data)
      loaded.value = true
    } catch (e) {
      ElMessage.error(errorText(e, t('common.error')))
    } finally {
      loading.value = false
    }
  },
  { immediate: true },
)

async function save() {
  if (busy.value || !loaded.value) return
  busy.value = true
  try {
    await accountSettingsSaveApi({
      public_opening: clean(form.public_opening),
      public_start: form.public_start || null,
      private_opening: clean(form.private_opening),
      private_start: form.private_start || null,
      opening_loan: clean(form.opening_loan),
    })
    ElMessage.success(t('accounting.saved'))
    emit('saved')
  } catch (e) {
    ElMessage.error(errorText(e, t('common.error')))
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.acct h4 { margin: 0 0 8px; font-size: 14px; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 0 14px; }
.grid :deep(.el-date-editor) { width: 100%; }
.hint { margin: 0; font-size: 12px; color: var(--erp-muted); }
</style>
