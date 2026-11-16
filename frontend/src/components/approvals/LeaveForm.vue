<template>
  <el-form-item :label="t('approval.leaveCategory')" prop="content.leave_category">
    <el-select v-model="model.content.leave_category" style="width: 100%">
      <el-option v-for="item in categories" :key="item" :label="t(`approval.leaveCategories.${item}`)" :value="item" />
    </el-select>
  </el-form-item>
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
  <el-form-item :label="t('approval.reason')" prop="content.reason">
    <el-input v-model="model.content.reason" type="textarea" :rows="3" />
  </el-form-item>
  <el-form-item :label="t('approval.handover')" prop="content.handover">
    <el-input v-model="model.content.handover" />
  </el-form-item>
  <el-form-item :label="t('approval.emergencyPhone')" prop="content.emergency_phone">
    <el-input v-model="model.content.emergency_phone" />
  </el-form-item>
</template>

<script setup>
import { useI18n } from 'vue-i18n'

const model = defineModel({ type: Object, required: true })
const { t } = useI18n()
const categories = ['annual', 'personal', 'marriage_funeral', 'remote', 'other']
</script>
