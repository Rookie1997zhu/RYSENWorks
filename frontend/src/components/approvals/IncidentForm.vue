<template>
  <el-form-item :label="t('approval.docTitle')" prop="title">
    <el-input v-model="model.title" maxlength="200" show-word-limit />
  </el-form-item>
  <el-form-item :label="t('approval.when')" prop="content.when">
    <el-date-picker
      v-model="model.content.when"
      type="datetime"
      value-format="YYYY-MM-DD HH:mm"
      style="width: 100%"
    />
  </el-form-item>
  <el-form-item :label="t('approval.where')" prop="content.where">
    <el-input v-model="model.content.where" />
  </el-form-item>
  <el-form-item :label="t('approval.who')" prop="content.who">
    <el-input v-model="model.content.who" />
  </el-form-item>
  <el-form-item :label="t('approval.what')" prop="content.what">
    <el-input v-model="model.content.what" type="textarea" :rows="4" />
  </el-form-item>
  <el-form-item :label="t('approval.why')" prop="content.why">
    <el-input v-model="model.content.why" type="textarea" :rows="3" />
  </el-form-item>
  <el-form-item :label="t('approval.how')" prop="content.how">
    <el-input v-model="model.content.how" type="textarea" :rows="3" />
  </el-form-item>
  <el-form-item :label="t('approval.lossAmount')">
    <el-input-number v-model="model.content.loss_amount" :min="0" :precision="2" style="width: 100%" />
  </el-form-item>
</template>

<script setup>
import { useI18n } from 'vue-i18n'

const model = defineModel({ type: Object, required: true })
const { t } = useI18n()
</script>
