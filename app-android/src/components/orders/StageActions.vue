<template>
  <view v-if="showAdvance || showRollback" class="stage-actions">
    <AppButton
      v-if="showAdvance"
      variant="primary"
      size="mini"
      :loading="advancing"
      :disabled="advancing || rollingBack"
      @click="$emit('advance')"
    >
      {{ advanceLabel }}
    </AppButton>
    <AppButton
      v-if="showRollback"
      variant="secondary"
      size="mini"
      :loading="rollingBack"
      :disabled="advancing || rollingBack"
      @click="$emit('rollback')"
    >
      {{ rollbackLabel }}
    </AppButton>
  </view>
</template>

<script setup>
import AppButton from '../app/AppButton.vue'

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

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.stage-actions {
  width: 100%;
  display: flex;
  gap: $rw-space-md;
  margin-top: $rw-space-sm;
}
</style>
