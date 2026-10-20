<template>
  <section class="shipment-panel panel-inner">
    <div class="section-head">
      <h3>{{ t('shipment.title') }}</h3>
      <div class="head-actions">
        <el-button v-if="canCreate && !shipment" size="small" type="primary" :loading="saving" @click="createBlank">
          {{ t('shipment.create') }}
        </el-button>
        <el-select
          v-if="shipments.length > 1"
          v-model="activeId"
          size="small"
          style="width: 160px"
          @change="onSelectShipment"
        >
          <el-option
            v-for="s in shipments"
            :key="s.id"
            :label="`#${s.id} ${modeLabel(s.transport_mode)}`"
            :value="s.id"
          />
        </el-select>
      </div>
    </div>

    <div v-if="loading" class="muted">{{ t('common.loading') }}</div>
    <EmptyState v-else-if="!shipment" :text="t('shipment.empty')" />
    <template v-else>
      <div class="shipment-summary">
        <div class="summary-facts">
          <el-tag>{{ modeLabel(form.transport_mode) }}</el-tag>
          <span>{{ t('shipment.invoiceNo') }}: {{ form.invoice_no || '—' }}</span>
          <span>{{ t('shipment.invoiceDate') }}: {{ form.invoice_date || '—' }}</span>
          <span>{{ t('shipment.itemCount', { count: form.items.length }) }}</span>
          <span v-if="form.transport_mode === 'air'">{{ t('shipment.photoCount', { count: airPhotoCount }) }}</span>
        </div>
        <div v-if="shipment.generation_status && shipment.generation_status !== 'idle'" class="gen-status">
          <span>{{ t('shipment.generationStatus') }}: {{ t(`shipment.gen.${shipment.generation_status}`) }}</span>
          <span v-if="shipment.generation_error" class="err">{{ shipment.generation_error }}</span>
        </div>
        <div class="summary-actions">
          <el-button size="small" type="primary" @click="editorVisible = true">
            {{ canWrite ? t('shipment.editShipment') : t('shipment.viewShipment') }}
          </el-button>
          <el-button size="small" type="success" :loading="generating" @click="generateDocs">
            {{ t('shipment.generateDocuments') }}
          </el-button>
        </div>
      </div>

      <DocumentEditorShell
        v-model="editorVisible"
        :title="t('shipment.title')"
        :default-open="['basic']"
        @resized="repositionHandle"
      >
        <template #status>
          <el-tag>{{ modeLabel(form.transport_mode) }}</el-tag>
          <span v-if="shipment.generation_status && shipment.generation_status !== 'idle'" class="muted">
            {{ t('shipment.generationStatus') }}: {{ t(`shipment.gen.${shipment.generation_status}`) }}
          </span>
        </template>
        <template v-if="canWrite" #actions>
          <el-button type="primary" :loading="saving" @click="save">{{ t('common.save') }}</el-button>
          <el-button v-if="form.transport_mode === 'air'" :loading="calculating" @click="calculateFreight">
            {{ t('shipment.calculateFreight') }}
          </el-button>
          <el-button type="success" :loading="generating" @click="generateDocs">
            {{ t('shipment.generateDocuments') }}
          </el-button>
        </template>
        <template #info>
          <el-form label-position="top" class="shipment-form" @submit.prevent>
            <el-collapse-item name="basic">
              <template #title>
                {{ t('common.basicInfo') }}
                <span class="doc-editor-summary">{{ modeLabel(form.transport_mode) }} · {{ form.invoice_no || '—' }}</span>
              </template>
              <div class="form-row">
          <el-form-item :label="t('shipment.transportMode')">
            <el-radio-group v-model="form.transport_mode" :disabled="!canWrite" @change="onModeChange">
              <el-radio-button value="air">{{ t('shipment.air') }}</el-radio-button>
              <el-radio-button value="sea">{{ t('shipment.sea') }}</el-radio-button>
            </el-radio-group>
          </el-form-item>
          <el-form-item v-if="form.transport_mode === 'air'" :label="t('shipment.paymentType')">
            <el-radio-group v-model="form.payment_type" :disabled="!canWrite">
              <el-radio value="collect">{{ t('shipment.collect') }}</el-radio>
              <el-radio value="prepaid">{{ t('shipment.prepaid') }}</el-radio>
            </el-radio-group>
          </el-form-item>
        </div>

              <div class="doc-editor-fields">
          <el-form-item :label="t('shipment.invoiceNo')">
            <el-input
              v-model="form.invoice_no"
              :placeholder="t('shipment.emptyDefaultHint')"
              :disabled="!canWrite"
            />
          </el-form-item>
          <el-form-item :label="t('shipment.invoiceDate')">
            <el-date-picker
              v-model="form.invoice_date"
              type="date"
              value-format="YYYY-MM-DD"
              :disabled="!canWrite"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item :label="t('shipment.paymentTerms')">
            <el-input v-model="form.payment_terms" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('shipment.deliveryTerms')">
            <el-input v-model="form.delivery_terms" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('shipment.portOfLoading')">
            <el-input v-model="form.port_of_loading" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('shipment.finalDestination')">
            <el-input v-model="form.final_destination" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('shipment.carrier')">
            <el-input
              v-model="form.carrier"
              :placeholder="t('shipment.emptyDefaultHint')"
              :disabled="!canWrite"
            />
          </el-form-item>
          <el-form-item :label="t('shipment.vessel')">
            <el-input
              v-model="form.vessel"
              :placeholder="t('shipment.emptyDefaultHint')"
              :disabled="!canWrite"
            />
          </el-form-item>
          <el-form-item :label="t('shipment.onBoardDate')">
            <el-date-picker
              v-model="form.on_board_date"
              type="date"
              value-format="YYYY-MM-DD"
              :disabled="!canWrite"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item :label="t('shipment.blNo')">
            <el-input
              v-model="form.bl_no"
              :placeholder="t('shipment.emptyDefaultHint')"
              :disabled="!canWrite"
            />
          </el-form-item>
          <el-form-item :label="t('shipment.otherReferences')">
            <el-input v-model="form.other_references" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('shipment.remarks')">
            <el-input
              v-model="form.remarks"
              :placeholder="t('shipment.emptyDefaultHint')"
              :disabled="!canWrite"
            />
          </el-form-item>
        </div>
            </el-collapse-item>

            <el-collapse-item name="consignee" :title="t('shipment.consignee')">
        <div class="doc-editor-fields">
          <el-form-item :label="t('shipment.consigneeSourceType')">
            <el-radio-group
              v-model="consigneeSourceType"
              :disabled="!canWrite"
              @change="onConsigneeSourceTypeChange"
            >
              <el-radio-button value="customer">{{ t('shipment.consigneeFromCustomer') }}</el-radio-button>
              <el-radio-button value="end_customer">{{ t('shipment.consigneeFromEndCustomer') }}</el-radio-button>
            </el-radio-group>
          </el-form-item>
          <el-form-item :label="t('shipment.consigneeSourceSelect')">
            <el-select
              v-if="consigneeSourceType === 'customer'"
              v-model="selectedCustomerId"
              filterable
              remote
              clearable
              :remote-method="searchCustomers"
              :loading="customerSearchLoading"
              :disabled="!canWrite"
              :placeholder="t('shipment.consigneeCustomerPlaceholder')"
              style="width: 100%"
              @change="onPickCustomer"
            >
              <el-option
                v-for="c in customerOptions"
                :key="c.id"
                :label="customerOptionLabel(c)"
                :value="c.id"
              />
            </el-select>
            <el-select
              v-else
              v-model="selectedEndCustomerId"
              filterable
              clearable
              :disabled="!canWrite"
              :placeholder="t('shipment.consigneeEndCustomerPlaceholder')"
              style="width: 100%"
              @change="onPickEndCustomer"
            >
              <el-option
                v-for="ec in endCustomerOptions"
                :key="ec.id"
                :label="endCustomerOptionLabel(ec)"
                :value="ec.id"
              />
            </el-select>
          </el-form-item>
          <el-form-item :label="t('shipment.consigneeName')">
            <el-input v-model="form.consignee_name" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('shipment.consigneeContact')">
            <el-input v-model="form.consignee_contact" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('shipment.consigneePhone')">
            <el-input v-model="form.consignee_phone" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item :label="t('shipment.consigneeFax')">
            <el-input v-model="form.consignee_fax" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item class="span-2" :label="t('shipment.consigneeAddress')">
            <el-input v-model="form.consignee_address" :disabled="!canWrite" />
          </el-form-item>
          <el-form-item class="span-2" :label="t('shipment.consigneeAddressKo')">
            <el-input v-model="form.consignee_address_ko" :disabled="!canWrite" />
          </el-form-item>
        </div>
            </el-collapse-item>

            <el-collapse-item v-if="form.transport_mode === 'air'" name="photos" :title="t('shipment.packPhotos')">
          <div class="pack-photo-grid">
            <div v-for="slot in airPhotoSlots" :key="slot.key" class="pack-photo-slot">
              <span class="pack-photo-label">{{ t(slot.label) }}</span>
              <el-image
                v-if="form[slot.urlKey]"
                :src="form[slot.urlKey]"
                fit="cover"
                class="pack-photo-thumb"
                :preview-src-list="[form[slot.urlKey]]"
                preview-teleported
              />
              <div v-if="canWrite" class="pack-photo-actions">
                <el-upload
                  :show-file-list="false"
                  accept="image/*"
                  :http-request="(option) => uploadAirPhoto(slot, option.file)"
                >
                  <el-button size="small" link type="primary">{{ t('shipment.uploadPhoto') }}</el-button>
                </el-upload>
                <el-button
                  v-if="form[slot.key]"
                  size="small"
                  link
                  type="danger"
                  @click="clearAirPhoto(slot)"
                >
                  {{ t('common.delete') }}
                </el-button>
              </div>
              <span v-else-if="!form[slot.urlKey]" class="muted">—</span>
            </div>
          </div>
            </el-collapse-item>

            <el-collapse-item v-if="form.transport_mode === 'air'" name="freight" :title="t('shipment.freight')">
          <div v-if="freightResult" class="freight-grid">
            <div>{{ t('shipment.actualWeight') }}: {{ freightResult.selected?.actual_weight }}</div>
            <div>{{ t('shipment.volumeWeight') }}: {{ freightResult.selected?.volume_weight }}</div>
            <div>{{ t('shipment.chargeableWeight') }}: {{ freightResult.selected?.chargeable_weight }}</div>
            <div>{{ t('shipment.freightBasis') }}: {{ basisLabel(freightResult.selected?.freight_basis) }}</div>
            <div>{{ t('shipment.collectAmount') }}: {{ freightResult.collect?.freight_amount }} {{ freightResult.collect?.freight_currency }}</div>
            <div>{{ t('shipment.prepaidAmount') }}: {{ freightResult.prepaid?.freight_amount }} {{ freightResult.prepaid?.freight_currency }}</div>
          </div>
          <p v-else class="muted">{{ t('shipment.freightHint') }}</p>
            </el-collapse-item>
          </el-form>
        </template>
        <template #toolbar>
          <h4 class="sub-title">{{ t('shipment.items') }}</h4>
          <el-button v-if="canWrite" size="small" @click="addItem">{{ t('shipment.addItem') }}</el-button>
          <p v-if="canWrite" class="sheet-hint sheet-hint-full">{{ t('sheet.hint') }}</p>
        </template>
        <template #table="{ tableHeight }">
        <div ref="itemsTableRef" class="items-table-wrap">
          <el-table :data="form.items" border class="items-table" :height="tableHeight">
            <el-table-column
              v-for="col in sheetColumns"
              :key="col.key"
              :label="col.label"
              :width="col.width"
              :min-width="col.minWidth"
              :fixed="col.fixed ? 'left' : false"
            >
              <template #default="{ row, $index }">
                <SheetImageCell
                  v-if="col.type === 'image'"
                  :row="row"
                  :row-index="$index"
                  :column="col"
                  :locked="!canWrite"
                  :image-key="col.imageKey"
                  :upload-label="t('shipment.uploadPhoto')"
                  :remove-label="t('common.delete')"
                  :place="(files) => placeImages($index, files, col)"
                  :clear="() => clearImageTracked(row, col)"
                />
                <SheetTextCell
                  v-else
                  :row="row"
                  :row-index="$index"
                  :column="col"
                  :locked="!canWrite"
                  :editing="isCellEditing($index, col.key)"
                  @change="recalcRow(row)"
                />
              </template>
            </el-table-column>
            <el-table-column v-if="canWrite" width="60" fixed="right">
              <template #default="{ $index }">
                <el-button link type="danger" @click="removeItem($index)">{{ t('common.delete') }}</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
        </template>
      </DocumentEditorShell>
    </template>
    <SheetContextMenu
      :open="menu.open"
      :x="menu.x"
      :y="menu.y"
      @close="closeMenu"
      @insert-above="insertAbove"
      @insert-below="insertBelow"
      @delete-rows="deleteSelectedRows"
      @clear="clearSelectionContents"
    />
  </section>
</template>

<script setup>
import { computed, inject, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import {
  customerListApi,
  orderDetailApi,
  shipmentCalculateFreightApi,
  shipmentCreateApi,
  shipmentGenerateDocumentsApi,
  shipmentListApi,
  shipmentPhotoUploadApi,
  shipmentUpdateApi,
} from '@/api'
import { useAuthStore } from '@/stores/auth'
import DocumentEditorShell from '@/components/DocumentEditorShell.vue'
import EmptyState from '@/components/EmptyState.vue'
import SheetContextMenu from '@/components/SheetContextMenu.vue'
import SheetImageCell from '@/components/SheetImageCell.vue'
import SheetTextCell from '@/components/SheetTextCell.vue'
import { useDocumentSheet } from '@/composables/useDocumentSheet'
import { registerPoll, unregisterPoll } from '@/utils/pollScheduler'

const props = defineProps({
  orderId: { type: [Number, String], required: true },
})

const emit = defineEmits(['changed'])

const { t } = useI18n()
const auth = useAuthStore()
const canCreate = computed(() => auth.can('shipment.create'))
const canEdit = computed(() => auth.can('shipment.edit'))
const canDelete = computed(() => auth.can('shipment.delete'))
const canWrite = computed(() => canEdit.value || canCreate.value)

const loading = ref(false)
const saving = ref(false)
const calculating = ref(false)
const generating = ref(false)
const shipments = ref([])
const activeId = ref(null)
const shipment = ref(null)
const editorVisible = ref(false)
const freightResult = ref(null)
const orderMeta = ref(null)
const consigneeSourceType = ref('end_customer')
const selectedCustomerId = ref(null)
const selectedEndCustomerId = ref(null)
const customerOptions = ref([])
const customerSearchLoading = ref(false)
const sharedOrderDetail = inject('orderDetail', null)

const form = reactive(blankForm())

const endCustomerOptions = computed(() => {
  const fromOrder = orderMeta.value?.customer_detail?.end_customers || []
  const fromSelected = customerOptions.value.find((c) => c.id === selectedCustomerId.value)?.end_customers
  const list = fromSelected?.length ? fromSelected : fromOrder
  return list || []
})

function blankForm() {
  return {
    transport_mode: 'air',
    payment_type: 'collect',
    invoice_no: '',
    invoice_date: '',
    payment_terms: 'T/T',
    delivery_terms: 'EX-Work',
    port_of_loading: 'SHEKOU,CHINA',
    final_destination: 'INCHEON KOREA',
    carrier: '',
    vessel: '',
    on_board_date: '',
    bl_no: '',
    lc_no: 'N/A',
    remarks: '',
    other_references: 'FTA CO',
    consignee_name: '',
    consignee_address: '',
    consignee_address_ko: '',
    consignee_contact: '',
    consignee_phone: '',
    consignee_fax: '',
    consignee_postal_code: '',
    customer: null,
    end_customer: null,
    pre_pack_photo: null,
    pre_pack_photo_url: '',
    small_pack_photo: null,
    small_pack_photo_url: '',
    large_pack_photo: null,
    large_pack_photo_url: '',
    items: [],
  }
}

const airPhotoSlots = [
  { key: 'pre_pack_photo', urlKey: 'pre_pack_photo_url', label: 'shipment.prePackPhoto' },
  { key: 'small_pack_photo', urlKey: 'small_pack_photo_url', label: 'shipment.smallPackPhoto' },
  { key: 'large_pack_photo', urlKey: 'large_pack_photo_url', label: 'shipment.largePackPhoto' },
]
const airPhotoCount = computed(() => airPhotoSlots.filter((slot) => form[slot.key]).length)

function formatBilingualLabel(nameEn, nameKo, fallback = '') {
  const en = (nameEn || '').trim()
  const ko = (nameKo || '').trim()
  if (en && ko) return `${en} (${ko})`
  return en || ko || (fallback || '').trim()
}

function customerOptionLabel(c) {
  if (!c) return ''
  return c.display_name || formatBilingualLabel(c.name_en, c.name_ko, c.name)
}

function endCustomerOptionLabel(ec) {
  if (!ec) return ''
  return ec.display_name || formatBilingualLabel(ec.name_en, ec.name_ko, ec.name)
}

function applyConsigneeFromSource(source, { customerId = null, endCustomerId = null } = {}) {
  if (!source) return
  form.consignee_name = formatBilingualLabel(source.name_en, source.name_ko, source.name)
  const addressEn = (source.address_en || '').trim()
  const addressKo = (source.address_ko || '').trim()
  const legacyAddress = (source.address || '').trim()
  form.consignee_address = addressEn || legacyAddress
  form.consignee_address_ko = addressKo
  form.consignee_contact = (source.contact || '').trim()
  form.consignee_phone = (source.phone || '').trim()
  form.consignee_postal_code = (source.postal_code || '').trim()
  if (customerId != null) form.customer = customerId
  if (endCustomerId !== undefined) form.end_customer = endCustomerId
}

function blankItem() {
  return {
    description: '',
    name_cn: '',
    material: '',
    brand: '',
    art_no: '',
    quantity: '',
    qty_per_carton: '',
    cartons: '',
    gross_per_carton: '',
    gross_weight: '',
    net_per_carton: '',
    net_weight: '',
    length_cm: '',
    width_cm: '',
    height_cm: '',
    cbm: '',
    hs_code: '',
    unit_price: '',
    amount: '',
    shipping_mark: '',
    pallet_no: '',
    product_use: '',
    product_photo_id: null,
    product_photo_url: '',
    inbox_photo_id: null,
    inbox_photo_url: '',
  }
}

function toNum(v) {
  if (v === '' || v === null || v === undefined) return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

function round2(v) {
  const n = toNum(v)
  if (n == null) return null
  return Math.round(n * 100) / 100
}

function displayNum(v) {
  if (v === '' || v === null || v === undefined) return ''
  return v
}

function recalcRow(row) {
  const qty = toNum(row.quantity)
  const per = toNum(row.qty_per_carton)
  if (qty != null && per && per > 0) {
    row.cartons = (qty / per).toFixed(2)
  }
  const cartons = toNum(row.cartons)
  const gpc = toNum(row.gross_per_carton)
  if (cartons != null && gpc != null) {
    row.gross_weight = (cartons * gpc).toFixed(3)
  }
  const npc = toNum(row.net_per_carton)
  if (cartons != null && npc != null) {
    row.net_weight = (cartons * npc).toFixed(3)
  }
  const L = toNum(row.length_cm)
  const W = toNum(row.width_cm)
  const H = toNum(row.height_cm)
  if (cartons != null && L != null && W != null && H != null) {
    const cbmPer = (L * W * H) / 1000000
    row.cbm = (cbmPer * cartons).toFixed(6)
  }
  const price = toNum(row.unit_price)
  if (qty != null && price != null) {
    row.amount = (qty * price).toFixed(2)
  }
}

function modeLabel(mode) {
  return mode === 'sea' ? t('shipment.sea') : t('shipment.air')
}

function basisLabel(basis) {
  if (basis === 'volume') return t('shipment.basisVolume')
  if (basis === 'actual') return t('shipment.basisActual')
  return basis || ''
}

/** 用出货单已落库的运费字段拼出展示结构（刷新/重载后仍可见） */
function freightDisplayFromShipment(s) {
  if (!s || s.transport_mode !== 'air') return null
  if (s.freight_amount == null || s.freight_amount === '') return null
  const selected = {
    actual_weight: s.actual_weight,
    volume_weight: s.volume_weight,
    chargeable_weight: s.chargeable_weight,
    freight_amount: s.freight_amount,
    freight_currency: s.freight_currency,
    freight_basis: s.freight_basis,
  }
  return {
    selected,
    collect: s.payment_type === 'collect' ? selected : null,
    prepaid: s.payment_type === 'prepaid' ? selected : null,
  }
}

function applyShipment(s) {
  shipment.value = s
  activeId.value = s?.id || null
  freightResult.value = freightDisplayFromShipment(s)
  const base = blankForm()
  if (!s) {
    Object.assign(form, base)
    selectedCustomerId.value = null
    selectedEndCustomerId.value = null
    consigneeSourceType.value = 'end_customer'
    clearHistory()
    return
  }
  Object.keys(base).forEach((key) => {
    if (key === 'items') return
    form[key] = s[key] ?? base[key]
  })
  form.items = (s.items || []).map((it) => ({
    ...blankItem(),
    ...it,
    product_photo_id: it.product_photo || null,
    inbox_photo_id: it.inbox_photo || null,
  }))
  clearHistory()
  selectedCustomerId.value = s.customer || null
  selectedEndCustomerId.value = s.end_customer || null
  consigneeSourceType.value = s.end_customer ? 'end_customer' : 'customer'
  if (s.customer && orderMeta.value?.customer_detail?.id === s.customer) {
    ensureCustomerOption(orderMeta.value.customer_detail)
  }
}

function ensureCustomerOption(customer) {
  if (!customer?.id) return
  if (!customerOptions.value.some((c) => c.id === customer.id)) {
    customerOptions.value = [customer, ...customerOptions.value]
  }
}

async function searchCustomers(query) {
  customerSearchLoading.value = true
  try {
    const res = await customerListApi({
      search: (query || '').trim() || undefined,
      page_size: 50,
    })
    customerOptions.value = res.data.items || res.data || []
  } catch (e) {
    ElMessage.error(e?.message || t('shipment.loadFailed'))
  } finally {
    customerSearchLoading.value = false
  }
}

function onConsigneeSourceTypeChange() {
  if (consigneeSourceType.value === 'customer') {
    selectedEndCustomerId.value = null
    form.end_customer = null
    if (selectedCustomerId.value) onPickCustomer(selectedCustomerId.value)
  } else if (selectedEndCustomerId.value) {
    onPickEndCustomer(selectedEndCustomerId.value)
  }
}

function onPickCustomer(id) {
  selectedCustomerId.value = id || null
  form.customer = id || null
  form.end_customer = null
  selectedEndCustomerId.value = null
  if (!id) return
  const source =
    customerOptions.value.find((c) => c.id === id)
    || (orderMeta.value?.customer_detail?.id === id ? orderMeta.value.customer_detail : null)
  if (source) applyConsigneeFromSource(source, { customerId: id, endCustomerId: null })
}

function onPickEndCustomer(id) {
  selectedEndCustomerId.value = id || null
  form.end_customer = id || null
  if (!id) return
  const source = endCustomerOptions.value.find((ec) => ec.id === id)
    || (orderMeta.value?.end_customer_detail?.id === id ? orderMeta.value.end_customer_detail : null)
  if (!source) return
  const customerId =
    orderMeta.value?.customer
    || form.customer
    || orderMeta.value?.customer_detail?.id
    || null
  form.customer = customerId
  selectedCustomerId.value = customerId
  applyConsigneeFromSource(source, { customerId, endCustomerId: id })
}

function applyDefaultConsigneeFromOrder() {
  const end = orderMeta.value?.end_customer_detail
  const cust = orderMeta.value?.customer_detail
  if (end) {
    consigneeSourceType.value = 'end_customer'
    selectedEndCustomerId.value = end.id
    selectedCustomerId.value = orderMeta.value?.customer || cust?.id || null
    if (cust) ensureCustomerOption(cust)
    applyConsigneeFromSource(end, {
      customerId: orderMeta.value?.customer || cust?.id || null,
      endCustomerId: end.id,
    })
    return
  }
  if (cust) {
    consigneeSourceType.value = 'customer'
    selectedCustomerId.value = cust.id
    selectedEndCustomerId.value = null
    ensureCustomerOption(cust)
    applyConsigneeFromSource(cust, { customerId: cust.id, endCustomerId: null })
  }
}

async function loadOrderMeta() {
  try {
    const shared = sharedOrderDetail?.value
    if (shared && shared.id === props.orderId) {
      orderMeta.value = shared
      return
    }
    const res = await orderDetailApi(props.orderId)
    orderMeta.value = res.data
  } catch {
    orderMeta.value = null
  }
}

async function loadList() {
  loading.value = true
  try {
    const res = await shipmentListApi(props.orderId)
    shipments.value = res.data || []
    if (shipments.value.length) {
      const current = shipments.value.find((s) => s.id === activeId.value) || shipments.value[0]
      applyShipment(current)
    } else {
      applyShipment(null)
    }
  } catch (e) {
    ElMessage.error(e?.message || t('shipment.loadFailed'))
  } finally {
    loading.value = false
  }
}

function onSelectShipment(id) {
  const s = shipments.value.find((x) => x.id === id)
  if (s) applyShipment(s)
}

function onModeChange() {
  if (form.transport_mode === 'sea') {
    freightResult.value = null
  }
}

function addItem() {
  pushHistory()
  form.items.push(blankItem())
}

function removeItem(index) {
  pushHistory()
  form.items.splice(index, 1)
}

const itemsTableRef = ref(null)
const sheetColumns = computed(() => {
  const cols = [
    { key: 'line_no', label: '', type: 'computed', width: 56, fixed: true, display: (_row, index) => index + 1 },
    { key: 'description', label: t('shipment.description'), type: 'text', width: 200, fixed: true },
  ]
  if (form.transport_mode === 'sea') {
    cols.push(
      { key: 'name_cn', label: t('shipment.nameCn'), type: 'text', minWidth: 120 },
      { key: 'art_no', label: t('shipment.artNo'), type: 'text', width: 120 },
      { key: 'product_use', label: t('shipment.productUse'), type: 'text', minWidth: 144 },
      { key: 'product_photo', label: t('shipment.productPhoto'), type: 'image', imageKey: 'product_photo', width: 120 },
      { key: 'inbox_photo', label: t('shipment.inboxPhoto'), type: 'image', imageKey: 'inbox_photo', width: 120 },
    )
  }
  cols.push(
    { key: 'quantity', label: t('shipment.quantity'), type: 'number', width: 108 },
    { key: 'qty_per_carton', label: t('shipment.qtyPerCarton'), type: 'number', width: 108 },
    { key: 'cartons', label: t('shipment.cartons'), type: 'computed', width: 96, display: (row) => displayNum(row.cartons) },
    { key: 'gross_per_carton', label: t('shipment.grossPerCarton'), type: 'number', width: 108 },
    { key: 'gross_weight', label: t('shipment.grossWeight'), type: 'computed', width: 108, display: (row) => displayNum(row.gross_weight) },
  )
  if (form.transport_mode === 'sea') {
    cols.push({ key: 'net_per_carton', label: t('shipment.netPerCarton'), type: 'number', width: 108 })
  }
  cols.push(
    { key: 'length_cm', label: t('shipment.L'), type: 'number', width: 84 },
    { key: 'width_cm', label: t('shipment.W'), type: 'number', width: 84 },
    { key: 'height_cm', label: t('shipment.H'), type: 'number', width: 84 },
    { key: 'cbm', label: t('shipment.cbm'), type: 'computed', width: 108, display: (row) => displayNum(row.cbm) },
    { key: 'unit_price', label: t('shipment.unitPrice'), type: 'number', width: 108 },
    { key: 'amount', label: t('shipment.amount'), type: 'computed', width: 108, display: (row) => displayNum(row.amount) },
    { key: 'hs_code', label: t('shipment.hsCode'), type: 'text', width: 132 },
  )
  return cols
})
const {
  isCellEditing,
  menu,
  closeMenu,
  insertAbove,
  insertBelow,
  deleteSelectedRows,
  clearSelectionContents,
  clearHistory,
  pushHistory,
  placeImages,
  clearImageTracked,
  repositionHandle,
} = useDocumentSheet({
  containerRef: itemsTableRef,
  canWrite,
  items: () => form.items,
  columns: sheetColumns,
  blankItem,
  recalcRow,
  uploadImage: uploadItemPhoto,
  clearImage: clearItemPhoto,
})

function buildPayload() {
  const items = form.items.map((it, idx) => {
    const payload = {
      id: it.id || undefined,
      line_no: idx + 1,
      shipping_mark: it.shipping_mark || '',
      pallet_no: it.pallet_no || '',
      description: it.description || '',
      name_cn: it.name_cn || '',
      material: it.material || '',
      brand: it.brand || '',
      art_no: it.art_no || '',
      quantity: toNum(it.quantity) ?? 0,
      qty_per_carton: toNum(it.qty_per_carton),
      cartons: toNum(it.cartons),
      gross_per_carton: toNum(it.gross_per_carton),
      gross_weight: toNum(it.gross_weight),
      net_per_carton: toNum(it.net_per_carton),
      net_weight: toNum(it.net_weight),
      length_cm: toNum(it.length_cm),
      width_cm: toNum(it.width_cm),
      height_cm: toNum(it.height_cm),
      cbm: toNum(it.cbm),
      hs_code: it.hs_code || '',
      product_use: it.product_use || '',
      product_photo: it.product_photo_id || null,
      inbox_photo: it.inbox_photo_id || null,
      unit_price: toNum(it.unit_price),
      amount: toNum(it.amount),
    }
    Object.keys(payload).forEach((k) => {
      if (payload[k] === undefined) delete payload[k]
    })
    return payload
  })
  return {
    transport_mode: form.transport_mode,
    payment_type: form.payment_type,
    invoice_no: form.invoice_no,
    invoice_date: form.invoice_date || null,
    payment_terms: form.payment_terms,
    delivery_terms: form.delivery_terms,
    port_of_loading: form.port_of_loading,
    final_destination: form.final_destination,
    carrier: form.carrier,
    vessel: form.vessel,
    on_board_date: form.on_board_date || null,
    bl_no: form.bl_no,
    lc_no: form.lc_no,
    remarks: form.remarks,
    other_references: form.other_references,
    consignee_name: form.consignee_name,
    consignee_address: form.consignee_address,
    consignee_address_ko: form.consignee_address_ko,
    consignee_contact: form.consignee_contact,
    consignee_phone: form.consignee_phone,
    consignee_fax: form.consignee_fax,
    consignee_postal_code: form.consignee_postal_code,
    customer: form.customer,
    end_customer: form.end_customer,
    pre_pack_photo: form.pre_pack_photo || null,
    small_pack_photo: form.small_pack_photo || null,
    large_pack_photo: form.large_pack_photo || null,
    items,
  }
}

async function ensureShipmentId() {
  if (shipment.value?.id) return shipment.value.id
  const kept = form.items.slice()
  await save()
  if (!shipment.value?.id) return null
  const savedIds = form.items.map((row) => row.id)
  form.items.splice(0, form.items.length, ...kept)
  kept.forEach((row, index) => {
    if (savedIds[index]) row.id = savedIds[index]
  })
  return shipment.value.id
}

async function uploadItemPhoto(row, file, column) {
  const id = await ensureShipmentId()
  if (!id) throw new Error(t('shipment.saveFailed'))
  const res = await shipmentPhotoUploadApi(id, file)
  const key = column?.imageKey || 'product_photo'
  row[`${key}_id`] = res.data.id
  row[`${key}_url`] = res.data.url
}

function clearItemPhoto(row, column) {
  const key = column?.imageKey || 'product_photo'
  row[`${key}_id`] = null
  row[`${key}_url`] = ''
}

async function uploadAirPhoto(slot, file) {
  if (!file) return
  if (file.size > 20 * 1024 * 1024) {
    ElMessage.error(t('sheet.imageTooLarge'))
    return
  }
  const id = await ensureShipmentId()
  if (!id) return
  try {
    const res = await shipmentPhotoUploadApi(id, file)
    form[slot.key] = res.data.id
    form[slot.urlKey] = res.data.url
  } catch (e) {
    ElMessage.error(e?.message || t('common.uploadFailed'))
  }
}

function clearAirPhoto(slot) {
  form[slot.key] = null
  form[slot.urlKey] = ''
}

async function createBlank() {
  await loadOrderMeta()
  if (orderMeta.value?.customer_detail) {
    ensureCustomerOption(orderMeta.value.customer_detail)
  } else {
    await searchCustomers('')
  }
  applyDefaultConsigneeFromOrder()
  const payload = buildPayload()
  if (!payload.items.length) {
    const row = {
      ...blankItem(),
      description: orderMeta.value?.name || '',
      quantity: orderMeta.value?.quantity || 0,
    }
    recalcRow(row)
    payload.items = [row]
  }
  saving.value = true
  try {
    const res = await shipmentCreateApi(props.orderId, payload)
    ElMessage.success(t('shipment.created'))
    applyShipment(res.data)
    await loadList()
    applyShipment(shipments.value.find((s) => s.id === res.data.id) || res.data)
    editorVisible.value = true
  } catch (e) {
    ElMessage.error(e?.message || t('shipment.saveFailed'))
  } finally {
    saving.value = false
  }
}

async function save() {
  if (!shipment.value?.id) {
    await createBlank()
    return
  }
  saving.value = true
  try {
    const res = await shipmentUpdateApi(shipment.value.id, buildPayload())
    ElMessage.success(t('shipment.saved'))
    applyShipment(res.data)
    await loadList()
  } catch (e) {
    ElMessage.error(e?.message || t('shipment.saveFailed'))
  } finally {
    saving.value = false
  }
}

async function calculateFreight() {
  if (!shipment.value?.id) {
    ElMessage.warning(t('shipment.saveFirst'))
    return
  }
  const first = form.items[0]
  if (!first) {
    ElMessage.warning(t('shipment.needItems'))
    return
  }
  const actual = form.items.reduce((sum, it) => sum + (toNum(it.gross_weight) || 0), 0)
  const cartons = form.items.reduce((sum, it) => sum + (toNum(it.cartons) || 0), 0)
  calculating.value = true
  try {
    // persist latest items first
    await shipmentUpdateApi(shipment.value.id, buildPayload())
    const res = await shipmentCalculateFreightApi(shipment.value.id, {
      actual_weight: round2(actual || toNum(first.gross_weight) || 0.01),
      length_cm: round2(first.length_cm),
      width_cm: round2(first.width_cm),
      height_cm: round2(first.height_cm),
      cartons: round2(cartons || toNum(first.cartons) || 1),
      payment_type: form.payment_type,
      persist: true,
    })
    // loadList → applyShipment 只会带出当前付款方式；接口里有到付+预付两套，算完后恢复完整结果
    const fullFreight = res.data
    ElMessage.success(t('shipment.freightDone'))
    await loadList()
    freightResult.value = fullFreight
  } catch (e) {
    ElMessage.error(e?.message || t('shipment.freightFailed'))
  } finally {
    calculating.value = false
  }
}

function shipGenPollKey() {
  return `ship-gen:${props.orderId}`
}

function stopPoll() {
  unregisterPoll(shipGenPollKey())
}

function startPoll() {
  stopPoll()
  let ticks = 0
  registerPoll(
    shipGenPollKey(),
    async () => {
      ticks += 1
      await loadList()
      const status = shipment.value?.generation_status
      if (status === 'done') {
        stopPoll()
        ElMessage.success(t('shipment.generateDone'))
        emit('changed')
      } else if (status === 'failed') {
        stopPoll()
        ElMessage.error(shipment.value?.generation_error || t('shipment.generateFailed'))
      } else if (ticks > 40) {
        stopPoll()
      }
    },
    { maxTicks: 40 },
  )
}

async function generateDocs() {
  if (!shipment.value?.id) {
    ElMessage.warning(t('shipment.saveFirst'))
    return
  }
  if (!form.items.length) {
    ElMessage.warning(t('shipment.needItems'))
    return
  }
  generating.value = true
  try {
    await shipmentUpdateApi(shipment.value.id, buildPayload())
    await shipmentGenerateDocumentsApi(shipment.value.id)
    ElMessage.success(t('shipment.generateQueued'))
    await loadList()
    startPoll()
    emit('changed')
  } catch (e) {
    ElMessage.error(e?.message || t('shipment.generateFailed'))
  } finally {
    generating.value = false
  }
}

watch(
  () => props.orderId,
  async () => {
    stopPoll()
    activeId.value = null
    await loadOrderMeta()
    await loadList()
  },
  { immediate: true },
)

onBeforeUnmount(stopPoll)
</script>

<style scoped>
.shipment-panel {
  margin-bottom: 16px;
}
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.section-head h3 {
  margin: 0;
  font-size: 16px;
}
.head-actions {
  display: flex;
  gap: 8px;
  align-items: center;
}
.sub-title {
  margin: 12px 0 8px;
  font-size: 14px;
}
.form-row {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 12px;
}
.form-grid .span-2 {
  grid-column: span 2;
}
.items-head {
  margin-top: 8px;
}
.items-table-wrap {
  height: 100%;
  overflow: hidden;
}
.shipment-summary {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.summary-facts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
  font-size: 13px;
}
.summary-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.sheet-hint-full {
  flex: 1 0 100%;
  margin: 0;
}
.freight-box,
.pack-photos {
  margin-top: 12px;
  padding: 12px;
  background: var(--el-fill-color-light);
  border-radius: 8px;
}
.pack-photo-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}
.pack-photo-slot {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}
.pack-photo-label {
  font-size: 13px;
}
.pack-photo-thumb {
  width: 100%;
  height: 120px;
  border-radius: 6px;
}
.pack-photo-actions {
  display: flex;
  gap: 8px;
  align-items: center;
}
.freight-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 16px;
  font-size: 13px;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 16px;
}
.gen-status {
  margin-top: 8px;
  font-size: 13px;
}
.gen-status .err {
  color: var(--el-color-danger);
  margin-left: 8px;
}
.muted {
  color: var(--el-text-color-secondary);
}
@media (max-width: 768px) {
  .form-grid,
  .freight-grid,
  .pack-photo-grid {
    grid-template-columns: 1fr;
  }
  .form-grid .span-2 {
    grid-column: span 1;
  }
}
</style>
