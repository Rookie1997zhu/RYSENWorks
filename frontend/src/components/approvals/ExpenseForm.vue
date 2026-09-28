<template>
  <el-form-item :label="t('approval.expenseDate')" prop="content.expense_date">
    <el-date-picker v-model="model.content.expense_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
  </el-form-item>
  <el-form-item :label="t('approval.expenseCategory')" prop="content.category">
    <el-select v-model="model.content.category" style="width: 100%">
      <el-option v-for="item in categories" :key="item" :label="t(`approval.expenseCategories.${item}`)" :value="item" />
    </el-select>
  </el-form-item>
  <el-form-item :label="t('approval.lines')" prop="content.items">
    <ApprovalLineItems v-model="model.content.items" />
  </el-form-item>
  <el-form-item :label="t('approval.payMethod')" prop="content.pay_method">
    <el-select v-model="model.content.pay_method" style="width: 100%">
      <el-option v-for="item in payMethods" :key="item" :label="t(`approval.payMethods.${item}`)" :value="item" />
    </el-select>
  </el-form-item>
  <el-form-item :label="t('approval.payee')" prop="content.payee">
    <el-input v-model="model.content.payee" />
  </el-form-item>
  <el-form-item :label="t('approval.reason')" prop="content.reason">
    <el-input v-model="model.content.reason" type="textarea" :rows="3" />
  </el-form-item>
</template>

<script setup>
import { useI18n } from 'vue-i18n'
import ApprovalLineItems from './ApprovalLineItems.vue'

const model = defineModel({ type: Object, required: true })
const { t } = useI18n()
const categories = ['traffic', 'meal', 'office', 'express', 'entertainment', 'other']
const payMethods = ['cash', 'transfer', 'other']
</script>
