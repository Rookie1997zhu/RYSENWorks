<template>
  <div class="page">
    <h2 class="page-title">{{ t('adminChatbot.overview.title') }}</h2>
    <p class="muted">{{ t('adminChatbot.overview.hint') }}</p>
    <div class="actions">
      <el-button type="primary" @click="$router.push({ name: 'admin-chatbot-rules' })">
        {{ t('adminChatbot.overview.goRules') }}
      </el-button>
      <el-button @click="$router.push({ name: 'admin-chatbot-rates' })">
        {{ t('adminChatbot.overview.goRates') }}
      </el-button>
      <el-button @click="$router.push({ name: 'admin-chatbot-drafts' })">
        {{ t('adminChatbot.overview.goDrafts') }}
      </el-button>
    </div>
  </div>
</template>

<script setup>
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
</script>

<style scoped>
.page {
  padding: 16px 20px 32px;
}
.page-title {
  margin: 0 0 8px;
  font-size: 20px;
  font-weight: 600;
}
.muted {
  color: var(--erp-muted);
  margin: 0 0 20px;
  max-width: 720px;
  line-height: 1.5;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
</style>
