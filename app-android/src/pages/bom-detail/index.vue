<template>
  <view class="page">
    <view v-if="loading && !bom" class="empty">{{ t('common.loading') }}</view>

    <template v-else-if="bom">
      <view class="card">
        <view class="card-head">
          <text class="card-title">{{ bom.title || t('bom.listTitle') }}</text>
          <button
            v-if="canWrite"
            class="mini-btn"
            size="mini"
            @click="openHeaderSheet"
          >
            {{ t('bom.editHeader') }}
          </button>
        </view>
        <view class="row"><text class="label">{{ t('bom.version') }}</text><text class="value">{{ bom.version || '-' }}</text></view>
        <view class="row"><text class="label">{{ t('bom.docDate') }}</text><text class="value">{{ bom.doc_date || '-' }}</text></view>
        <view class="row"><text class="label">{{ t('bom.author') }}</text><text class="value">{{ bom.author || '-' }}</text></view>
        <view class="row"><text class="label">{{ t('bom.status') }}</text><text class="value">{{ statusLabel(bom.status) }}</text></view>
        <view class="row"><text class="label">{{ t('bom.planQuantity') }}</text><text class="value">{{ bom.plan_quantity ?? '-' }}</text></view>
        <view class="row"><text class="label">{{ t('bom.salePrice') }}</text><text class="value">{{ bom.sale_price ?? '-' }}</text></view>
        <view class="row"><text class="label">{{ t('bom.exchangeRate') }}</text><text class="value">{{ bom.exchange_rate ?? '-' }}</text></view>
        <view v-if="bom.remark" class="row"><text class="label">{{ t('bom.remark') }}</text><text class="value">{{ bom.remark }}</text></view>
      </view>

      <view class="card">
        <text class="section-title">{{ t('bom.summary') }}</text>
        <view class="row"><text class="label">{{ t('bom.mc') }}</text><text class="value">{{ summary.mc || '-' }}</text></view>
        <view class="row"><text class="label">{{ t('bom.salePrice') }}</text><text class="value">{{ summary.sale_price || '-' }}</text></view>
        <view class="row"><text class="label">{{ t('bom.unitBenefit') }}</text><text class="value">{{ summary.unit_benefit || '-' }}</text></view>
        <view class="row"><text class="label">{{ t('bom.marginRate') }}</text><text class="value">{{ formatMargin(summary.margin_rate) }}</text></view>
        <view class="row"><text class="label">{{ t('bom.totalBenefit') }}</text><text class="value">{{ summary.total_benefit || '-' }}</text></view>
        <view class="row"><text class="label">{{ t('bom.mcK') }}</text><text class="value">{{ summary.mc_k || '-' }}</text></view>
        <view class="row"><text class="label">{{ t('bom.salePriceK') }}</text><text class="value">{{ summary.sale_price_k || '-' }}</text></view>
        <view class="row"><text class="label">{{ t('bom.unitBenefitK') }}</text><text class="value">{{ summary.unit_benefit_k || '-' }}</text></view>
      </view>

      <view class="card">
        <view class="card-head">
          <text class="section-title">{{ t('bom.items') }}</text>
          <button
            v-if="canWrite"
            class="mini-btn"
            size="mini"
            @click="openItemSheet(-1)"
          >
            {{ t('bom.addItem') }}
          </button>
        </view>
        <view v-if="!items.length" class="empty-inline">{{ t('bom.itemsEmpty') }}</view>
        <view
          v-for="(item, index) in items"
          :key="item.id || `new-${index}`"
          class="item-row"
        >
          <image
            v-if="item.image_url"
            class="item-thumb"
            :src="item.image_url"
            mode="aspectFill"
            @click="previewItemImage(item.image_url)"
          />
          <view v-else class="item-thumb placeholder" />
          <view class="item-body" @click="canWrite && item.row_type !== 'group' ? openItemSheet(index) : null">
            <view class="item-top">
              <text class="item-name">
                {{ item.line_no || index + 1 }}. {{ item.part_name || (item.row_type === 'group' ? t('bom.groupRow') : '-') }}
              </text>
              <text v-if="item.row_type === 'group'" class="group-tag">{{ t('bom.groupRow') }}</text>
            </view>
            <text class="item-meta">
              {{ t('bom.quantity') }} {{ item.quantity ?? 0 }}
              · {{ t('bom.unitPrice') }} {{ item.unit_price ?? 0 }}
              · {{ t('bom.amount') }} {{ item.amount ?? 0 }}
            </text>
            <text v-if="item.stock_item_detail" class="item-meta">{{ t('bom.stockLinked') }}: {{ item.stock_item_detail.code || item.stock_item_detail.name }}</text>
          </view>
          <view v-if="canWrite && item.row_type !== 'group'" class="item-actions">
            <text class="action" @click="openItemSheet(index)">{{ t('common.edit') }}</text>
            <text class="action danger" @click="onDeleteItem(index)">{{ t('common.delete') }}</text>
          </view>
        </view>
      </view>

      <view class="card gen-card">
        <view class="row">
          <text class="label">{{ genLabel(bom.generation_status) }}</text>
          <text v-if="bom.generation_error" class="value danger-text">{{ bom.generation_error }}</text>
        </view>
        <button
          v-if="canWrite"
          class="submit-btn"
          :loading="generating"
          :disabled="generating || isGenerating"
          @click="onGenerate"
        >
          {{ t('bom.generate') }}
        </button>
      </view>
    </template>

    <!-- 表头编辑弹层：提交时不带 items -->
    <view v-if="headerOpen" class="mask" @click="closeHeaderSheet">
      <view class="sheet" @click.stop>
        <view class="sheet-head">
          <text class="sheet-title">{{ t('bom.editHeader') }}</text>
          <text class="sheet-close" @click="closeHeaderSheet">{{ t('common.cancel') }}</text>
        </view>
        <scroll-view scroll-y class="sheet-body">
          <view class="field">
            <text class="field-label">{{ t('bom.title') }}</text>
            <input v-model="headerForm.title" class="field-input" />
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.version') }}</text>
            <input v-model="headerForm.version" class="field-input" />
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.docDate') }}</text>
            <picker mode="date" :value="headerForm.doc_date" @change="onDocDateChange">
              <view class="field-input picker">{{ headerForm.doc_date || '-' }}</view>
            </picker>
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.author') }}</text>
            <input v-model="headerForm.author" class="field-input" />
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.planQuantity') }}</text>
            <input v-model="headerForm.plan_quantity" class="field-input" type="number" />
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.salePrice') }}</text>
            <input v-model="headerForm.sale_price" class="field-input" />
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.exchangeRate') }}</text>
            <input v-model="headerForm.exchange_rate" class="field-input" />
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.status') }}</text>
            <view class="type-row">
              <view
                class="type-btn"
                :class="{ active: headerForm.status === 'draft' }"
                @click="headerForm.status = 'draft'"
              >
                {{ t('bom.statusDraft') }}
              </view>
              <view
                class="type-btn"
                :class="{ active: headerForm.status === 'confirmed' }"
                @click="headerForm.status = 'confirmed'"
              >
                {{ t('bom.statusConfirmed') }}
              </view>
            </view>
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.remark') }}</text>
            <textarea v-model="headerForm.remark" class="field-textarea" maxlength="500" />
          </view>
        </scroll-view>
        <button class="submit-btn" :loading="headerSaving" @click="submitHeader">
          {{ t('common.confirm') }}
        </button>
      </view>
    </view>

    <!-- 明细编辑弹层：以原 item 浅拷贝为基底，提交完整 items -->
    <view v-if="itemOpen" class="mask" @click="closeItemSheet">
      <view class="sheet" @click.stop>
        <view class="sheet-head">
          <text class="sheet-title">{{ itemEditIndex < 0 ? t('bom.addItem') : t('bom.editItem') }}</text>
          <text class="sheet-close" @click="closeItemSheet">{{ t('common.cancel') }}</text>
        </view>
        <scroll-view scroll-y class="sheet-body">
          <view class="field">
            <text class="field-label">{{ t('bom.partName') }}</text>
            <input v-model="itemForm.part_name" class="field-input" />
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.description') }}</text>
            <input v-model="itemForm.description" class="field-input" />
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.materialNote') }}</text>
            <input v-model="itemForm.material_note" class="field-input" />
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.refNo') }}</text>
            <input v-model="itemForm.ref_no" class="field-input" />
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.quantity') }}</text>
            <input v-model="itemForm.quantity" class="field-input" />
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.unitPrice') }}</text>
            <input v-model="itemForm.unit_price" class="field-input" />
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.remark') }}</text>
            <textarea v-model="itemForm.remark" class="field-textarea" maxlength="500" />
          </view>
          <view class="field">
            <text class="field-label">{{ t('bom.image') }}</text>
            <view class="image-row">
              <image
                v-if="itemPreviewUrl"
                class="item-thumb"
                :src="itemPreviewUrl"
                mode="aspectFill"
                @click="previewItemImage(itemPreviewUrl)"
              />
              <button size="mini" :loading="imageUploading" @click="onPickImage">{{ t('bom.pickImage') }}</button>
              <button
                v-if="itemForm.image_id || itemPreviewUrl"
                size="mini"
                @click="onClearImage"
              >
                {{ t('bom.clearImage') }}
              </button>
            </view>
          </view>
        </scroll-view>
        <button class="submit-btn" :loading="itemSaving" @click="submitItem">
          {{ t('common.confirm') }}
        </button>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { onBackPress, onLoad, onShow, onUnload } from '@dcloudio/uni-app'
import { useI18n } from 'vue-i18n'
import {
  bomDetailApi,
  bomGenerateDocumentApi,
  bomImageUploadApi,
  bomUpdateApi,
} from '../../api/index.js'
import { setNavTitle } from '../../i18n/index.js'
import { getUser, isLoggedIn } from '../../stores/auth.js'
import { can, isCustomer } from '../../utils/permissions.js'

const { t } = useI18n()

const bomId = ref(0)
const bom = ref(null)
const loading = ref(false)
const generating = ref(false)
const pollTimer = ref(null)
const pollCount = ref(0)

const headerOpen = ref(false)
const headerSaving = ref(false)
const headerForm = reactive({
  title: '',
  version: '',
  doc_date: '',
  author: '',
  plan_quantity: '',
  sale_price: '',
  exchange_rate: '',
  status: 'draft',
  remark: '',
})

const itemOpen = ref(false)
const itemSaving = ref(false)
const imageUploading = ref(false)
const itemEditIndex = ref(-1)
const itemPreviewUrl = ref('')
const itemHadNewUpload = ref(false)
const itemForm = reactive({
  id: null,
  line_no: null,
  row_type: 'item',
  seq_no: '',
  stock_item: null,
  image_id: null,
  part_name: '',
  description: '',
  material_note: '',
  ref_no: '',
  quantity: '0',
  unit_price: '0',
  content_note: '',
  vendor_name: '',
  vendor_contact: '',
  vendor_phone: '',
  remark: '',
})

const canWrite = computed(() => can(getUser(), 'bom.edit') || can(getUser(), 'bom.create'))
const items = computed(() => (Array.isArray(bom.value?.items) ? bom.value.items : []))
const summary = computed(() => bom.value?.summary || {})
const isGenerating = computed(() => {
  const s = bom.value?.generation_status
  return s === 'pending' || s === 'processing'
})

function statusLabel(status) {
  return status === 'confirmed' ? t('bom.statusConfirmed') : t('bom.statusDraft')
}

function genLabel(status) {
  const map = {
    idle: 'bom.genIdle',
    pending: 'bom.genPending',
    processing: 'bom.genProcessing',
    done: 'bom.genDone',
    failed: 'bom.genFailed',
  }
  return t(map[status] || 'bom.genIdle')
}

function formatMargin(value) {
  if (value == null || value === '') return '-'
  const n = Number(value)
  if (Number.isNaN(n)) return String(value)
  return `${(n * 100).toFixed(2)}%`
}

function strOrEmpty(value) {
  if (value == null) return ''
  return String(value)
}

function toSubmitNumberOrNull(value) {
  const s = String(value ?? '').trim()
  if (!s) return null
  return s
}

function toSubmitQuantity(value) {
  const s = String(value ?? '').trim()
  if (!s) return '0'
  return s
}

/** 构建可提交的 item payload：保留未展示字段，去掉只读字段 */
function buildItemPayload(source) {
  // 全量替换语义：未展示字段必须原值回传，否则会被清空
  const isGroup = source.row_type === 'group'
  const payload = {
    row_type: source.row_type || 'item',
    seq_no: source.seq_no || '',
    stock_item: source.stock_item || null,
    image_id: source.image_id || null,
    part_name: source.part_name || '',
    description: source.description || '',
    material_note: source.material_note || '',
    ref_no: source.ref_no || '',
    quantity: isGroup ? '0' : toSubmitQuantity(source.quantity),
    unit_price: isGroup ? '0' : toSubmitQuantity(source.unit_price),
    content_note: source.content_note || '',
    vendor_name: source.vendor_name || '',
    vendor_contact: source.vendor_contact || '',
    vendor_phone: source.vendor_phone || '',
    remark: source.remark || '',
  }
  if (source.id) payload.id = source.id
  if (source.line_no != null) payload.line_no = source.line_no
  return payload
}

function clearPoll() {
  if (pollTimer.value) {
    clearInterval(pollTimer.value)
    pollTimer.value = null
  }
  pollCount.value = 0
}

async function loadBom(silent = false) {
  if (!bomId.value) return
  if (!silent) loading.value = true
  try {
    const res = await bomDetailApi(bomId.value)
    bom.value = res.data || null
  } catch (err) {
    if (!silent) {
      uni.showToast({ title: err?.message || t('common.loadFailed'), icon: 'none' })
    }
  } finally {
    if (!silent) loading.value = false
  }
}

/** 提交前并发软校验：比对 updated_at */
async function assertNotStale() {
  const expected = bom.value?.updated_at
  const res = await bomDetailApi(bomId.value)
  const latest = res.data
  if (!latest) throw { code: 'LOAD_FAILED', message: t('common.loadFailed') }
  if (expected && latest.updated_at && latest.updated_at !== expected) {
    bom.value = latest
    throw { code: 'BOM_CONFLICT', message: t('bom.conflict') }
  }
  return latest
}

function openHeaderSheet() {
  if (!bom.value || !canWrite.value) return
  headerForm.title = bom.value.title || ''
  headerForm.version = bom.value.version || ''
  headerForm.doc_date = bom.value.doc_date || ''
  headerForm.author = bom.value.author || ''
  headerForm.plan_quantity = strOrEmpty(bom.value.plan_quantity)
  headerForm.sale_price = strOrEmpty(bom.value.sale_price)
  headerForm.exchange_rate = strOrEmpty(bom.value.exchange_rate)
  headerForm.status = bom.value.status || 'draft'
  headerForm.remark = bom.value.remark || ''
  headerOpen.value = true
}

function closeHeaderSheet() {
  headerOpen.value = false
}

function onDocDateChange(e) {
  headerForm.doc_date = e.detail?.value || ''
}

async function submitHeader() {
  if (headerSaving.value) return
  headerSaving.value = true
  try {
    await assertNotStale()
    // 故意不带 items，确保明细不受影响
    const payload = {
      title: headerForm.title,
      version: headerForm.version,
      doc_date: headerForm.doc_date || null,
      author: headerForm.author,
      plan_quantity: (() => {
        const raw = String(headerForm.plan_quantity ?? '').trim()
        if (!raw) return null
        const n = Number(raw)
        return Number.isFinite(n) ? n : null
      })(),
      sale_price: toSubmitNumberOrNull(headerForm.sale_price),
      exchange_rate: toSubmitNumberOrNull(headerForm.exchange_rate),
      status: headerForm.status || 'draft',
      remark: headerForm.remark,
    }
    const res = await bomUpdateApi(bomId.value, payload)
    bom.value = res.data
    headerOpen.value = false
    uni.showToast({ title: t('bom.headerSaved'), icon: 'none' })
  } catch (err) {
    uni.showToast({
      title: err?.code === 'BOM_CONFLICT'
        ? t('bom.conflict')
        : (err?.code === 'AUTH_FORBIDDEN' || err?.code === 'PERMISSION_DENIED'
          ? t('common.noPermission')
          : (err?.message || t('common.requestFailed'))),
      icon: 'none',
    })
  } finally {
    headerSaving.value = false
  }
}

function resetItemForm() {
  itemForm.id = null
  itemForm.line_no = null
  itemForm.row_type = 'item'
  itemForm.seq_no = ''
  itemForm.stock_item = null
  itemForm.image_id = null
  itemForm.part_name = ''
  itemForm.description = ''
  itemForm.material_note = ''
  itemForm.ref_no = ''
  itemForm.quantity = '0'
  itemForm.unit_price = '0'
  itemForm.content_note = ''
  itemForm.vendor_name = ''
  itemForm.vendor_contact = ''
  itemForm.vendor_phone = ''
  itemForm.remark = ''
  itemPreviewUrl.value = ''
  itemHadNewUpload.value = false
}

function openItemSheet(index) {
  if (!canWrite.value) return
  itemEditIndex.value = index
  resetItemForm()
  if (index >= 0) {
    const source = items.value[index]
    if (!source || source.row_type === 'group') return
    // 浅拷贝全部可写字段，后续只覆盖用户改过的可见键
    itemForm.id = source.id ?? null
    itemForm.line_no = source.line_no ?? null
    itemForm.row_type = source.row_type || 'item'
    itemForm.seq_no = source.seq_no || ''
    itemForm.stock_item = source.stock_item ?? null
    itemForm.image_id = source.image_id ?? null
    itemForm.part_name = source.part_name || ''
    itemForm.description = source.description || ''
    itemForm.material_note = source.material_note || ''
    itemForm.ref_no = source.ref_no || ''
    itemForm.quantity = strOrEmpty(source.quantity) || '0'
    itemForm.unit_price = strOrEmpty(source.unit_price) || '0'
    itemForm.content_note = source.content_note || ''
    itemForm.vendor_name = source.vendor_name || ''
    itemForm.vendor_contact = source.vendor_contact || ''
    itemForm.vendor_phone = source.vendor_phone || ''
    itemForm.remark = source.remark || ''
    itemPreviewUrl.value = source.image_url || ''
  }
  itemOpen.value = true
}

function closeItemSheet() {
  if (itemHadNewUpload.value) {
    uni.showToast({ title: t('bom.imageNotKept'), icon: 'none' })
  }
  itemOpen.value = false
  itemHadNewUpload.value = false
}

function previewItemImage(url) {
  if (!url) return
  uni.previewImage({ urls: [url] })
}

function onClearImage() {
  itemForm.image_id = null
  itemPreviewUrl.value = ''
}

async function onPickImage() {
  if (imageUploading.value || !bomId.value) return
  try {
    const choose = await new Promise((resolve, reject) => {
      uni.chooseImage({
        count: 1,
        sizeType: ['compressed'],
        sourceType: ['album', 'camera'],
        success: resolve,
        fail: reject,
      })
    })
    const filePath = choose?.tempFilePaths?.[0]
    if (!filePath) return
    imageUploading.value = true
    uni.showLoading({ title: t('bom.uploadingImage'), mask: true })
    const res = await bomImageUploadApi(bomId.value, filePath)
    const data = res.data || {}
    itemForm.image_id = data.id ?? null
    itemPreviewUrl.value = data.url || filePath
    itemHadNewUpload.value = true
  } catch (err) {
    uni.showToast({
      title: err?.errMsg
        ? t('attachments.chooseImageFailed')
        : (err?.message || t('attachments.uploadFailed')),
      icon: 'none',
    })
  } finally {
    imageUploading.value = false
    uni.hideLoading()
  }
}

async function submitItem() {
  if (itemSaving.value) return
  const name = (itemForm.part_name || '').trim()
  if (!name) {
    uni.showToast({ title: t('bom.fillRequired'), icon: 'none' })
    return
  }
  itemSaving.value = true
  try {
    await assertNotStale()
    const nextItems = items.value.map((row) => buildItemPayload(row))
    const edited = buildItemPayload({
      ...itemForm,
      part_name: name,
    })
    if (itemEditIndex.value >= 0) {
      nextItems[itemEditIndex.value] = edited
    } else {
      nextItems.push(edited)
    }
    const res = await bomUpdateApi(bomId.value, { items: nextItems })
    bom.value = res.data
    itemHadNewUpload.value = false
    itemOpen.value = false
    uni.showToast({ title: t('bom.itemSaved'), icon: 'none' })
  } catch (err) {
    uni.showToast({
      title: err?.code === 'BOM_CONFLICT'
        ? t('bom.conflict')
        : (err?.code === 'AUTH_FORBIDDEN' || err?.code === 'PERMISSION_DENIED'
          ? t('common.noPermission')
          : (err?.message || t('common.requestFailed'))),
      icon: 'none',
    })
  } finally {
    itemSaving.value = false
  }
}

function onDeleteItem(index) {
  const target = items.value[index]
  if (!target || !canWrite.value) return
  uni.showModal({
    title: t('common.delete'),
    content: t('bom.deleteItemConfirm'),
    success: async (res) => {
      if (!res.confirm) return
      try {
        await assertNotStale()
        const nextItems = items.value
          .filter((_, i) => i !== index)
          .map((row) => buildItemPayload(row))
        const updated = await bomUpdateApi(bomId.value, { items: nextItems })
        bom.value = updated.data
        uni.showToast({ title: t('bom.itemSaved'), icon: 'none' })
      } catch (err) {
        uni.showToast({
          title: err?.code === 'BOM_CONFLICT'
            ? t('bom.conflict')
            : (err?.message || t('common.requestFailed')),
          icon: 'none',
        })
      }
    },
  })
}

function mapGenerateError(err) {
  if (err?.code === 'BOM_GENERATION_BUSY') return t('bom.generateBusy')
  if (err?.code === 'BOM_NO_ITEMS') return t('bom.generateNoItems')
  if (err?.code === 'AUTH_FORBIDDEN' || err?.code === 'PERMISSION_DENIED') return t('common.noPermission')
  return err?.message || t('common.requestFailed')
}

function startPoll() {
  clearPoll()
  pollTimer.value = setInterval(async () => {
    pollCount.value += 1
    try {
      await loadBom(true)
      const status = bom.value?.generation_status
      if (status === 'done') {
        clearPoll()
        generating.value = false
        uni.showToast({ title: t('bom.generateSuccess'), icon: 'none' })
        return
      }
      if (status === 'failed') {
        clearPoll()
        generating.value = false
        uni.showToast({
          title: bom.value?.generation_error || t('bom.generateFailed'),
          icon: 'none',
        })
        return
      }
    } catch (_) {
      /* ignore poll error */
    }
    if (pollCount.value >= 10) {
      clearPoll()
      generating.value = false
    }
  }, 3000)
}

async function onGenerate() {
  if (!canWrite.value || generating.value) return
  generating.value = true
  try {
    const res = await bomGenerateDocumentApi(bomId.value)
    if (res.data?.generation_status) {
      bom.value = {
        ...bom.value,
        generation_status: res.data.generation_status,
      }
    }
    if (res.data?.generation_status === 'done') {
      generating.value = false
      uni.showToast({ title: t('bom.generateSuccess'), icon: 'none' })
      await loadBom(true)
      return
    }
    startPoll()
  } catch (err) {
    generating.value = false
    uni.showToast({ title: mapGenerateError(err), icon: 'none' })
  }
}

onLoad(async (query) => {
  if (!isLoggedIn()) {
    uni.reLaunch({ url: '/pages/login/index' })
    return
  }
  if (isCustomer(getUser())) {
    uni.showToast({ title: t('common.noPermission'), icon: 'none' })
    setTimeout(() => uni.navigateBack(), 400)
    return
  }
  bomId.value = Number(query.id) || 0
  setNavTitle('nav.bomDetail')
  if (!bomId.value) {
    uni.showToast({ title: t('common.loadFailed'), icon: 'none' })
    return
  }
  await loadBom()
})

onBackPress(() => {
  if (headerOpen.value) {
    closeHeaderSheet()
    return true
  }
  if (itemOpen.value) {
    closeItemSheet()
    return true
  }
  return false
})

onShow(() => {
  if (!bomId.value || !bom.value) return
  if (isGenerating.value && !pollTimer.value) {
    generating.value = true
    startPoll()
  } else if (!isGenerating.value) {
    loadBom(true).catch(() => {})
  }
})

onUnload(() => {
  clearPoll()
})
</script>

<style scoped>
.page {
  min-height: 100vh;
  background: #f4f6f8;
  padding: 24rpx;
  padding-bottom: 48rpx;
  box-sizing: border-box;
}
.empty {
  text-align: center;
  color: #7a8a94;
  padding: 80rpx 24rpx;
  font-size: 28rpx;
}
.empty-inline {
  text-align: center;
  color: #7a8a94;
  padding: 24rpx 0;
  font-size: 26rpx;
}
.card {
  background: #fff;
  border-radius: 16rpx;
  padding: 28rpx;
  margin-bottom: 20rpx;
  box-shadow: 0 4rpx 16rpx rgba(26, 58, 74, 0.06);
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16rpx;
  margin-bottom: 16rpx;
}
.card-title {
  flex: 1;
  font-size: 32rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.section-title {
  font-size: 28rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.row {
  display: flex;
  justify-content: space-between;
  gap: 24rpx;
  padding: 10rpx 0;
  font-size: 26rpx;
}
.label {
  color: #7a8a94;
  flex-shrink: 0;
}
.value {
  color: #1a3a4a;
  text-align: right;
  word-break: break-all;
}
.danger-text {
  color: #c0392b;
}
.mini-btn {
  background: #eef2f5;
  color: #1a3a4a;
  border: none;
}
.item-row {
  display: flex;
  gap: 16rpx;
  padding: 20rpx 0;
  border-top: 1rpx solid #eef2f5;
}
.item-thumb {
  width: 96rpx;
  height: 96rpx;
  border-radius: 12rpx;
  background: #eef2f5;
  flex-shrink: 0;
}
.item-thumb.placeholder {
  background: #eef2f5;
}
.item-body {
  flex: 1;
  min-width: 0;
}
.item-top {
  display: flex;
  align-items: center;
  gap: 12rpx;
}
.item-name {
  font-size: 28rpx;
  color: #1a3a4a;
  font-weight: 500;
}
.group-tag {
  font-size: 20rpx;
  color: #5a6a74;
  background: #eef2f5;
  padding: 2rpx 10rpx;
  border-radius: 8rpx;
}
.item-meta {
  display: block;
  margin-top: 6rpx;
  font-size: 22rpx;
  color: #7a8a94;
}
.item-actions {
  display: flex;
  flex-direction: column;
  gap: 12rpx;
  align-items: flex-end;
}
.action {
  font-size: 24rpx;
  color: #1a3a4a;
}
.action.danger {
  color: #c0392b;
}
.gen-card .submit-btn {
  margin-top: 16rpx;
}
.submit-btn {
  background: #1a3a4a;
  color: #fff;
  border: none;
  border-radius: 12rpx;
  margin-top: 8rpx;
}
.mask {
  position: fixed;
  left: 0;
  right: 0;
  top: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.45);
  z-index: 100;
  display: flex;
  align-items: flex-end;
}
.sheet {
  width: 100%;
  max-height: 85vh;
  background: #fff;
  border-radius: 24rpx 24rpx 0 0;
  padding: 28rpx;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
}
.sheet-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16rpx;
}
.sheet-title {
  font-size: 30rpx;
  font-weight: 600;
  color: #1a3a4a;
}
.sheet-close {
  font-size: 26rpx;
  color: #7a8a94;
}
.sheet-body {
  max-height: 60vh;
  margin-bottom: 16rpx;
}
.field {
  margin-bottom: 20rpx;
}
.field-label {
  display: block;
  font-size: 24rpx;
  color: #7a8a94;
  margin-bottom: 8rpx;
}
.field-input {
  background: #f4f6f8;
  border-radius: 12rpx;
  padding: 18rpx 20rpx;
  font-size: 28rpx;
  color: #1a3a4a;
}
.field-input.picker {
  min-height: 40rpx;
}
.field-textarea {
  width: 100%;
  min-height: 140rpx;
  background: #f4f6f8;
  border-radius: 12rpx;
  padding: 18rpx 20rpx;
  font-size: 28rpx;
  box-sizing: border-box;
}
.type-row {
  display: flex;
  gap: 16rpx;
}
.type-btn {
  flex: 1;
  text-align: center;
  padding: 16rpx 0;
  border-radius: 12rpx;
  background: #f4f6f8;
  color: #5a6a74;
  font-size: 26rpx;
}
.type-btn.active {
  background: #1a3a4a;
  color: #fff;
}
.image-row {
  display: flex;
  align-items: center;
  gap: 16rpx;
  flex-wrap: wrap;
}
</style>
