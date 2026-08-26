<template>
  <el-config-provider :locale="elementLocale">
    <router-view />
  </el-config-provider>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import ko from 'element-plus/es/locale/lang/ko'

const { locale } = useI18n()
const elementLocale = computed(() => (locale.value === 'ko-KR' ? ko : zhCn))
</script>
