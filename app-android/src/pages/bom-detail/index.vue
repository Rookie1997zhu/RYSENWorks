<template>
  <AppPage>
    <view v-if="loading && !bom" class="empty">{{ t('common.loading') }}</view>

    <template v-else-if="bom">
      <view class="card">
        <view class="card-head">
          <text class="card-title">{{ bom.title || t('bom.listTitle') }}</text>
          <AppButton
            v-if="canWrite"
            variant="secondary"
            size="mini"
            @click="openHeaderSheet"
          >
            {{ t('bom.editHeader') }}
          </AppButton>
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
          <AppButton
            v-if="canWrite"
            variant="secondary"
            size="mini"
            @click="openItemSheet(-1)"
          >
            {{ t('bom.addItem') }}
          </AppButton>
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
            <AppButton variant="text" size="mini" @click="openItemSheet(index)">{{ t('common.edit') }}</AppButton>
            <AppButton variant="danger" size="mini" @click="onDeleteItem(index)">{{ t('common.delete') }}</AppButton>
          </view>
        </view>
      </view>

      <view class="card gen-card">
        <view class="row">
          <text class="label">{{ genLabel(bom.generation_status) }}</text>
          <text v-if="bom.generation_error" class="value danger-text">{{ bom.generation_error }}</text>
        </view>
        <AppButton
          v-if="canWrite"
          variant="primary"
          block
          :loading="generating"
          :disabled="generating || isGenerating"
          @click="onGenerate"
        >
          {{ t('bom.generate') }}
        </AppButton>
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
          <Field :label="t('bom.title')">
            <input v-model="headerForm.title" class="field-input" />
          </Field>
          <Field :label="t('bom.version')">
            <input v-model="headerForm.version" class="field-input" />
          </Field>
          <Field :label="t('bom.docDate')">
            <picker mode="date" :value="headerForm.doc_date" @change="onDocDateChange">
              <view class="field-input picker">{{ headerForm.doc_date || '-' }}</view>
            </picker>
          </Field>
          <Field :label="t('bom.author')">
            <input v-model="headerForm.author" class="field-input" />
          </Field>
          <Field :label="t('bom.planQuantity')">
            <input v-model="headerForm.plan_quantity" class="field-input" type="number" />
          </Field>
          <Field :label="t('bom.salePrice')">
            <input v-model="headerForm.sale_price" class="field-input" />
          </Field>
          <Field :label="t('bom.exchangeRate')">
            <input v-model="headerForm.exchange_rate" class="field-input" />
          </Field>
          <view class="status-field">
            <text class="status-label">{{ t('bom.status') }}</text>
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
          <Field :label="t('bom.remark')">
            <textarea v-model="headerForm.remark" class="field-textarea" maxlength="500" />
          </Field>
        </scroll-view>
        <AppButton variant="primary" block :loading="headerSaving" @click="submitHeader">
          {{ t('common.confirm') }}
        </AppButton>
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
          <Field :label="t('bom.partName')">
            <input v-model="itemForm.part_name" class="field-input" />
          </Field>
          <Field :label="t('bom.description')">
            <input v-model="itemForm.description" class="field-input" />
          </Field>
          <Field :label="t('bom.materialNote')">
            <input v-model="itemForm.material_note" class="field-input" />
          </Field>
          <Field :label="t('bom.refNo')">
            <input v-model="itemForm.ref_no" class="field-input" />
          </Field>
          <Field :label="t('bom.quantity')">
            <input v-model="itemForm.quantity" class="field-input" />
          </Field>
          <Field :label="t('bom.unitPrice')">
            <input v-model="itemForm.unit_price" class="field-input" />
          </Field>
          <Field :label="t('bom.remark')">
            <textarea v-model="itemForm.remark" class="field-textarea" maxlength="500" />
          </Field>
          <Field :label="t('bom.image')">
            <view class="image-row">
              <image
                v-if="itemPreviewUrl"
                class="item-thumb"
                :src="itemPreviewUrl"
                mode="aspectFill"
                @click="previewItemImage(itemPreviewUrl)"
              />
              <AppButton variant="secondary" size="mini" :loading="imageUploading" @click="onPickImage">
                {{ t('bom.pickImage') }}
              </AppButton>
              <AppButton
                v-if="itemForm.image_id || itemPreviewUrl"
                variant="text"
                size="mini"
                @click="onClearImage"
              >
                {{ t('bom.clearImage') }}
              </AppButton>
            </view>
          </Field>
        </scroll-view>
        <AppButton variant="primary" block :loading="itemSaving" @click="submitItem">
          {{ t('common.confirm') }}
        </AppButton>
      </view>
    </view>
  </AppPage>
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
import AppButton from '../../components/app/AppButton.vue'
import AppPage from '../../components/app/AppPage.vue'
import Field from '../../components/app/Field.vue'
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

<style lang="scss" scoped>
@import '../../styles/tokens.scss';

.empty {
  text-align: center;
  color: $rw-muted;
  padding: 80rpx $rw-space-lg;
  font-size: $rw-font-body;
}
.empty-inline {
  text-align: center;
  color: $rw-muted;
  padding: $rw-space-lg 0;
  font-size: $rw-font-aux;
}
.card {
  background: $rw-paper;
  border-radius: $rw-radius-card;
  padding: 28rpx;
  margin-bottom: $rw-space-md;
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: $rw-space-md;
  margin-bottom: $rw-space-md;
}
.card-title {
  flex: 1;
  font-size: $rw-font-section;
  font-weight: 600;
  color: $rw-brand;
}
.section-title {
  font-size: $rw-font-body;
  font-weight: 600;
  color: $rw-brand;
}
.row {
  display: flex;
  justify-content: space-between;
  gap: $rw-space-lg;
  padding: 10rpx 0;
  font-size: $rw-font-aux;
}
.label {
  color: $rw-muted;
  flex-shrink: 0;
}
.value {
  color: $rw-text;
  text-align: right;
  word-break: break-all;
}
.danger-text {
  color: $rw-danger;
}
.item-row {
  display: flex;
  gap: $rw-space-md;
  padding: $rw-space-md 0;
  border-top: 1rpx solid $rw-line;
}
.item-thumb {
  width: 96rpx;
  height: 96rpx;
  border-radius: $rw-radius-control;
  background: $rw-secondary-bg;
  flex-shrink: 0;
}
.item-thumb.placeholder {
  background: $rw-secondary-bg;
}
.item-body {
  flex: 1;
  min-width: 0;
}
.item-top {
  display: flex;
  align-items: center;
  gap: $rw-space-sm;
}
.item-name {
  font-size: $rw-font-body;
  color: $rw-text;
  font-weight: 500;
}
.group-tag {
  font-size: $rw-font-chip;
  color: $rw-muted;
  background: $rw-secondary-bg;
  padding: 2rpx 10rpx;
  border-radius: $rw-radius-chip;
}
.item-meta {
  display: block;
  margin-top: 6rpx;
  font-size: $rw-font-chip;
  color: $rw-muted;
}
.item-actions {
  display: flex;
  flex-direction: column;
  gap: $rw-space-sm;
  align-items: flex-end;
}
.gen-card {
  display: flex;
  flex-direction: column;
  gap: $rw-space-md;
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
  background: $rw-paper;
  border-radius: 24rpx 24rpx 0 0;
  padding: 28rpx;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  gap: $rw-space-md;
}
.sheet-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.sheet-title {
  font-size: $rw-font-body;
  font-weight: 600;
  color: $rw-brand;
}
.sheet-close {
  font-size: $rw-font-aux;
  color: $rw-muted;
}
.sheet-body {
  max-height: 60vh;
}
.field-input {
  flex: 1;
  min-height: 64rpx;
  font-size: $rw-font-body;
  color: $rw-text;
  background: transparent;
}
.field-input.picker {
  width: 100%;
  line-height: 64rpx;
}
.field-textarea {
  width: 100%;
  min-height: 140rpx;
  font-size: $rw-font-body;
  color: $rw-text;
  background: transparent;
  box-sizing: border-box;
}
.status-field {
  margin-bottom: $rw-space-lg;
}
.status-label {
  display: block;
  font-size: $rw-font-aux;
  font-weight: 600;
  color: $rw-muted;
  margin-bottom: 10rpx;
}
.type-row {
  display: flex;
  gap: $rw-space-md;
}
.type-btn {
  flex: 1;
  text-align: center;
  padding: $rw-space-md 0;
  border-radius: $rw-radius-control;
  background: $rw-bg;
  color: $rw-muted;
  font-size: $rw-font-aux;
}
.type-btn.active {
  background: $rw-brand;
  color: $rw-paper;
}
.image-row {
  display: flex;
  align-items: center;
  gap: $rw-space-md;
  flex-wrap: wrap;
  padding: $rw-space-sm 0;
}
</style>
