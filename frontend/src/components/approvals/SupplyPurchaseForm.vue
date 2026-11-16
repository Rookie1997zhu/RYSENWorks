<template>
  <el-form-item :label="t('approval.needByDate')" prop="content.need_by_date">
    <el-date-picker v-model="model.content.need_by_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
  </el-form-item>
  <el-form-item :label="t('approval.supplyCategory')" prop="content.category">
    <el-select v-model="model.content.category" style="width: 100%">
      <el-option
        v-for="item in categories"
        :key="item"
        :label="t(`approval.supplyCategories.${item}`)"
        :value="item"
      />
    </el-select>
  </el-form-item>
  <el-form-item :label="t('approval.lines')" prop="content.items">
    <ApprovalLineItems v-model="model.content.items" />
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
const categories = ['office', 'cleaning', 'consumable', 'other']
</script>
