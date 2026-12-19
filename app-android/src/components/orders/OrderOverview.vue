<template>
  <view class="overview">
    <view class="header">
      <text class="name">{{ order.name || unnamedLabel }}</text>
      <view class="id-row">
        <text class="order-no">{{ order.order_no }}</text>
        <StatusChip tone="warehouse" :label="stageLabelFn(order.current_stage)" />
      </view>
      <text class="customer">{{ order.customer_detail?.name || '-' }}</text>
      <BusinessRow
        class="date-row"
        :title="deliveryLabel"
        :value="order.delivery_date || '-'"
        :meta="`${startDateLabel} ${order.start_date || '-'}`"
      />
      <view v-if="canEdit || canDelete" class="admin-actions">
        <AppButton v-if="canEdit" variant="secondary" size="mini" @click="$emit('edit')">
          {{ editLabel }}
        </AppButton>
        <AppButton
          v-if="canDelete"
          variant="danger"
          size="mini"
          :loading="deleting"
          @click="$emit('delete')"
        >
          {{ deleteLabel }}
        </AppButton>
      </view>
    </view>

    <slot name="arrival" />

    <view v-if="hasEntries" class="entries">
      <BusinessEntry
        v-if="showArrival"
        icon="料"
        :title="entryArrivalTitle"
        :description="entryArrivalDesc"
        @click="$emit('open-arrival')"
      />
      <BusinessEntry
        v-if="showBom"
        icon="BOM"
        :title="entryBomTitle"
        :description="entryBomDesc"
        @click="$emit('open-bom')"
      />
      <BusinessEntry
        v-if="showReport"
        icon="报"
        :title="entryReportTitle"
        :description="entryReportDesc"
        @click="$emit('open-report')"
      />
      <BusinessEntry
        v-if="showQuality"
        icon="检"
        :title="entryQualityTitle"
        :description="entryQualityDesc"
        @click="$emit('open-quality')"
      />
    </view>

    <slot name="tool" />

    <view class="progress">
      <view class="progress-summary">
        <view class="summary-item">
          <text class="summary-label">{{ currentStageLabel }}</text>
          <text class="summary-value">{{ stageLabelFn(order.current_stage) }}</text>
        </view>
        <view v-if="nextStageKey" class="summary-item">
          <text class="summary-label">{{ nextStageLabel }}</text>
          <text class="summary-value">{{ stageLabelFn(nextStageKey) }}</text>
        </view>
      </view>
      <StageActions
        :show-advance="showAdvance"
        :show-rollback="showRollback"
        :advancing="advancing"
        :rolling-back="rollingBack"
        :advance-label="advanceLabel"
        :rollback-label="rollbackLabel"
        @advance="$emit('advance')"
        @rollback="$emit('rollback')"
      />
      <AppButton variant="text" size="mini" class="toggle-flow" @click="flowExpanded = !flowExpanded">
        {{ flowExpanded ? hideFullProgressLabel : viewFullProgressLabel }}
      </AppButton>
      <view v-if="flowExpanded" class="chip-wrap">
        <view
          v-for="key in stageKeys"
          :key="key"
          class="chip"
          :class="chipClassFn(key)"
        >
          <text class="mark">{{ stageMarkFn(key) }}</text>
          <text>{{ stageLabelFn(key) }}</text>
        </view>
      </view>
    </view>

    <view class="image-section">
      <SectionHeader :title="imagesLabel" />
      <scroll-view v-if="imageSrcs.length" scroll-x class="image-thumbs" enable-flex>
        <image
          v-for="(src, idx) in imageSrcs"
          :key="src + '-' + idx"
          class="image-thumb"
          :src="src"
          mode="aspectFill"
          @click="$emit('preview-images', idx)"
        />
      </scroll-view>
      <view v-else class="image-empty">{{ noImagesLabel }}</view>
    </view>
  </view>
</template>

<script setup>
import { computed, ref } from 'vue'
import AppButton from '../app/AppButton.vue'
import BusinessEntry from '../app/BusinessEntry.vue'
import BusinessRow from '../app/BusinessRow.vue'
import SectionHeader from '../app/SectionHeader.vue'
import StatusChip from '../app/StatusChip.vue'
import StageActions from './StageActions.vue'

const props = defineProps({
  order: { type: Object, required: true },
  stageKeys: { type: Array, default: () => [] },
  stageLabelFn: { type: Function, required: true },
  stageMarkFn: { type: Function, required: true },
  chipClassFn: { type: Function, required: true },
  imageSrcs: { type: Array, default: () => [] },
  canEdit: { type: Boolean, default: false },
  canDelete: { type: Boolean, default: false },
  deleting: { type: Boolean, default: false },
  showAdvance: { type: Boolean, default: false },
  showRollback: { type: Boolean, default: false },
  advancing: { type: Boolean, default: false },
  rollingBack: { type: Boolean, default: false },
  showArrival: { type: Boolean, default: false },
  showBom: { type: Boolean, default: false },
  showReport: { type: Boolean, default: false },
  showQuality: { type: Boolean, default: false },
  unnamedLabel: { type: String, default: '' },
  startDateLabel: { type: String, default: '' },
  deliveryLabel: { type: String, default: '' },
  editLabel: { type: String, default: '' },
  deleteLabel: { type: String, default: '' },
  advanceLabel: { type: String, default: '' },
  rollbackLabel: { type: String, default: '' },
  imagesLabel: { type: String, default: '' },
  noImagesLabel: { type: String, default: '' },
  currentStageLabel: { type: String, default: '' },
  nextStageLabel: { type: String, default: '' },
  viewFullProgressLabel: { type: String, default: '' },
  hideFullProgressLabel: { type: String, default: '' },
  entryArrivalTitle: { type: String, default: '' },
  entryArrivalDesc: { type: String, default: '' },
  entryBomTitle: { type: String, default: '' },
  entryBomDesc: { type: String, default: '' },
  entryReportTitle: { type: String, default: '' },
  entryReportDesc: { type: String, default: '' },
  entryQualityTitle: { type: String, default: '' },
  entryQualityDesc: { type: String, default: '' },
})

defineEmits([
  'edit',
  'delete',
  'advance',
  'rollback',
  'open-arrival',
  'open-bom',
  'open-report',
  'open-quality',
  'preview-images',
])

const flowExpanded = ref(false)

const nextStageKey = computed(() => {
  const cur = props.order?.current_stage
  const idx = props.stageKeys.indexOf(cur)
  if (idx < 0 || idx >= props.stageKeys.length - 1) return ''
  return props.stageKeys[idx + 1]
})

const hasEntries = computed(
  () => props.showArrival || props.showBom || props.showReport || props.showQuality,
)
</script>

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.header {
  padding: $rw-space-lg;
  background: $rw-paper;
  border-radius: $rw-radius-card;
}
.name {
  display: block;
  font-size: $rw-font-title;
  font-weight: 600;
  color: $rw-text;
  line-height: 1.35;
  word-break: break-word;
}
.id-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $rw-space-sm;
  margin-top: $rw-space-sm;
}
.order-no {
  font-size: $rw-font-body;
  font-weight: 600;
  color: $rw-brand;
}
.customer {
  display: block;
  margin-top: $rw-space-sm;
  font-size: $rw-font-aux;
  color: $rw-muted;
}
.date-row {
  margin-top: $rw-space-md;
  border-radius: $rw-radius-control;
  border: 1px solid $rw-line;
}
.admin-actions {
  display: flex;
  flex-wrap: wrap;
  gap: $rw-space-sm;
  margin-top: $rw-space-md;
}
.entries {
  display: flex;
  flex-direction: column;
  gap: $rw-space-sm;
  margin-top: $rw-space-md;
}
.progress {
  margin-top: $rw-space-md;
  padding: $rw-space-lg;
  background: $rw-paper;
  border-radius: $rw-radius-card;
  border: 1px solid $rw-line;
}
.progress-summary {
  display: flex;
  flex-wrap: wrap;
  gap: $rw-space-lg;
  margin-bottom: $rw-space-md;
}
.summary-item {
  min-width: 40%;
}
.summary-label {
  display: block;
  font-size: $rw-font-chip;
  color: $rw-muted;
}
.summary-value {
  display: block;
  margin-top: 4rpx;
  font-size: $rw-font-body;
  font-weight: 600;
  color: $rw-brand;
}
.toggle-flow {
  margin-top: $rw-space-sm !important;
}
.chip-wrap {
  display: flex;
  flex-wrap: wrap;
  gap: $rw-space-sm;
  margin-top: $rw-space-md;
}
.chip {
  display: inline-flex;
  align-items: center;
  gap: $rw-space-xs;
  padding: 8rpx 16rpx;
  border-radius: $rw-radius-chip;
  background: $rw-secondary-bg;
  font-size: $rw-font-chip;
  color: $rw-muted;
}
.chip.done {
  background: $rw-success-bg;
  color: $rw-success;
}
.chip.current {
  background: $rw-success-bg;
  color: $rw-accent;
  font-weight: 600;
}
.mark {
  font-size: 20rpx;
}
.image-section {
  margin-top: $rw-space-md;
  padding: $rw-space-lg;
  background: $rw-paper;
  border-radius: $rw-radius-card;
}
.image-empty {
  color: $rw-muted;
  font-size: $rw-font-aux;
}
.image-thumbs {
  margin-top: $rw-space-sm;
  white-space: nowrap;
}
.image-thumb {
  width: 140rpx;
  height: 140rpx;
  border-radius: $rw-radius-control;
  margin-right: $rw-space-sm;
  display: inline-block;
}
</style>
