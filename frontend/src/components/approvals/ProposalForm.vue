<template>
  <el-form-item :label="t('approval.docTitle')" prop="title">
    <el-input v-model="model.title" maxlength="200" show-word-limit />
  </el-form-item>
  <el-form-item :label="t('approval.proposalCategory')" prop="content.category">
    <el-select v-model="model.content.category" style="width: 100%">
      <el-option v-for="item in categories" :key="item" :label="t(`approval.proposalCategories.${item}`)" :value="item" />
    </el-select>
  </el-form-item>
  <el-form-item :label="t('approval.background')" prop="content.background">
    <el-input v-model="model.content.background" type="textarea" :rows="3" />
  </el-form-item>
  <el-form-item :label="t('approval.purpose')" prop="content.purpose">
    <el-input v-model="model.content.purpose" type="textarea" :rows="3" />
  </el-form-item>
  <el-form-item :label="t('approval.plan')" prop="content.plan">
    <el-input v-model="model.content.plan" type="textarea" :rows="4" />
  </el-form-item>
  <el-form-item :label="t('approval.lines')" prop="content.items">
    <ApprovalLineItems v-model="model.content.items" />
  </el-form-item>
  <el-form-item :label="t('approval.expectedEffect')" prop="content.expected_effect">
    <el-input v-model="model.content.expected_effect" type="textarea" :rows="3" />
  </el-form-item>
  <el-form-item :label="t('approval.risk')">
    <el-input v-model="model.content.risk" type="textarea" :rows="2" />
  </el-form-item>
  <el-form-item :label="t('approval.executeDate')">
    <el-date-picker v-model="model.content.execute_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
  </el-form-item>
</template>

<script setup>
import { useI18n } from 'vue-i18n'
import ApprovalLineItems from './ApprovalLineItems.vue'

const model = defineModel({ type: Object, required: true })
const { t } = useI18n()
const categories = ['project', 'equipment', 'expense', 'other']
</script>
