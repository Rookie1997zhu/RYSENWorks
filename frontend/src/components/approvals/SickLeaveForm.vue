<template>
  <el-form-item :label="t('approval.startDate')" prop="start_date">
    <el-date-picker v-model="model.start_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
  </el-form-item>
  <el-form-item :label="t('approval.startHalf')" prop="start_half">
    <el-radio-group v-model="model.start_half">
      <el-radio value="am">{{ t('approval.am') }}</el-radio>
      <el-radio value="pm">{{ t('approval.pm') }}</el-radio>
    </el-radio-group>
  </el-form-item>
  <el-form-item :label="t('approval.endDate')" prop="end_date">
    <el-date-picker v-model="model.end_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
  </el-form-item>
  <el-form-item :label="t('approval.endHalf')" prop="end_half">
    <el-radio-group v-model="model.end_half">
      <el-radio value="am">{{ t('approval.am') }}</el-radio>
      <el-radio value="pm">{{ t('approval.pm') }}</el-radio>
    </el-radio-group>
  </el-form-item>
  <el-form-item :label="t('approval.symptom')" prop="content.symptom">
    <el-input v-model="model.content.symptom" type="textarea" :rows="3" />
  </el-form-item>
  <el-form-item :label="t('approval.hospital')">
    <el-input v-model="model.content.hospital" />
  </el-form-item>
</template>

<script setup>
import { useI18n } from 'vue-i18n'

const model = defineModel({ type: Object, required: true })
const { t } = useI18n()
</script>
