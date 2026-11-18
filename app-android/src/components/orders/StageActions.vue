<template>
  <view v-if="showAdvance || showRollback" class="stage-actions">
    <button
      v-if="showAdvance"
      class="stage-btn primary"
      size="mini"
      :loading="advancing"
      :disabled="advancing || rollingBack"
      @click="$emit('advance')"
    >
      {{ advanceLabel }}
    </button>
    <button
      v-if="showRollback"
      class="stage-btn ghost"
      size="mini"
      :loading="rollingBack"
      :disabled="advancing || rollingBack"
      @click="$emit('rollback')"
    >
      {{ rollbackLabel }}
    </button>
  </view>
</template>

<script setup>
defineProps({
  showAdvance: { type: Boolean, default: false },
  showRollback: { type: Boolean, default: false },
  advancing: { type: Boolean, default: false },
  rollingBack: { type: Boolean, default: false },
  advanceLabel: { type: String, default: '' },
  rollbackLabel: { type: String, default: '' },
})
defineEmits(['advance', 'rollback'])
</script>

<style scoped>
.stage-actions {
  width: 100%;
  display: flex;
  gap: 16rpx;
  margin-top: 8rpx;
}
.stage-btn {
  border-radius: 10rpx !important;
}
.stage-btn.primary {
  background: #126b62 !important;
  color: #fff !important;
}
.stage-btn.ghost {
  background: #eef3f6 !important;
  color: #1a3a4a !important;
}
</style>
