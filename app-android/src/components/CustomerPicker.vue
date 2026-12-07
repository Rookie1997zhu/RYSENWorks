<template>
  <view v-if="visible" class="mask" @click="onClose">
    <view class="sheet" @click.stop>
      <view class="sheet-head">
        <text class="sheet-title">{{ t('customers.pickerTitle') }}</text>
        <text class="sheet-close" @click="onClose">{{ t('common.cancel') }}</text>
      </view>

      <view class="search-row">
        <input
          class="search-input"
          v-model="searchInput"
          :placeholder="t('customers.search')"
          confirm-type="search"
          @confirm="onSearchConfirm"
        />
      </view>

      <scroll-view scroll-y class="list" @scrolltolower="loadMore">
        <view v-if="loading && !items.length" class="empty">{{ t('common.loading') }}</view>
        <view v-else-if="!items.length" class="empty">
          {{ isAdminUser ? t('customers.empty') : t('customers.emptyNonAdmin') }}
        </view>
        <view
          v-for="item in items"
          :key="item.id"
          class="item"
          @click="onSelect(item)"
        >
          <text class="item-name">{{ item.name }}</text>
          <text class="item-meta">{{ item.contact || '-' }} · {{ item.phone || '-' }}</text>
        </view>
        <view v-if="loadingMore" class="empty">{{ t('common.loadingMore') }}</view>
      </scroll-view>

      <view v-if="isAdminUser" class="create-block">
        <AppButton
          v-if="!showCreateForm"
          variant="primary"
          block
          @click="showCreateForm = true"
        >
          {{ t('customers.create') }}
        </AppButton>
        <view v-else class="create-form">
          <Field :label="t('customers.name')">
            <input v-model="createForm.name" class="create-input" />
          </Field>
          <Field :label="t('customers.contact')">
            <input v-model="createForm.contact" class="create-input" />
          </Field>
          <Field :label="t('customers.phone')">
            <input v-model="createForm.phone" class="create-input" />
          </Field>
          <Field :label="t('customers.address')">
            <input v-model="createForm.address" class="create-input" />
          </Field>
          <Field :label="t('customers.postalCode')">
            <input v-model="createForm.postal_code" class="create-input" />
          </Field>
          <view class="create-actions">
            <AppButton variant="text" size="mini" @click="showCreateForm = false">
              {{ t('common.cancel') }}
            </AppButton>
            <AppButton variant="primary" size="mini" :loading="creating" @click="onCreate">
              {{ t('customers.create') }}
            </AppButton>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { customerCreateApi, customerListApi } from '../api/index.js'
import AppButton from './app/AppButton.vue'
import Field from './app/Field.vue'
import { getUser } from '../stores/auth.js'
import { isAdmin } from '../utils/permissions.js'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue', 'select'])

const { t } = useI18n()
const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const items = ref([])
const loading = ref(false)
const loadingMore = ref(false)
const page = ref(1)
const totalPages = ref(1)
const searchInput = ref('')
const searchQuery = ref('')
const showCreateForm = ref(false)
const creating = ref(false)
const createForm = reactive({
  name: '',
  contact: '',
  phone: '',
  address: '',
  postal_code: '',
})
let searchTimer = null

const isAdminUser = computed(() => isAdmin(getUser()))
const hasMore = computed(() => page.value < totalPages.value)

function onClose() {
  visible.value = false
}

function onSelect(item) {
  emit('select', item)
  visible.value = false
}

function onSearchConfirm() {
  searchQuery.value = searchInput.value.trim()
  reload(true)
}

watch(searchInput, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    const next = searchInput.value.trim()
    if (next === searchQuery.value) return
    searchQuery.value = next
    reload(true)
  }, 300)
})

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      showCreateForm.value = false
      searchInput.value = ''
      searchQuery.value = ''
      reload(true)
    }
  },
)

async function fetchPage(pageNum, append) {
  const params = {
    page: pageNum,
    page_size: 20,
  }
  const search = searchQuery.value.trim()
  if (search) params.search = search

  const res = await customerListApi(params)
  const data = res.data || {}
  const rows = data.items || []
  const pagination = data.pagination || {}
  totalPages.value = pagination.total_pages || 1
  page.value = pagination.page || pageNum
  items.value = append ? items.value.concat(rows) : rows
}

async function reload() {
  page.value = 1
  totalPages.value = 1
  loading.value = true
  try {
    await fetchPage(1, false)
  } catch (err) {
    uni.showToast({ title: err?.message || t('common.loadFailed'), icon: 'none' })
  } finally {
    loading.value = false
  }
}

async function loadMore() {
  if (loading.value || loadingMore.value || !hasMore.value) return
  loadingMore.value = true
  try {
    await fetchPage(page.value + 1, true)
  } catch (err) {
    uni.showToast({ title: err?.message || t('common.loadFailed'), icon: 'none' })
  } finally {
    loadingMore.value = false
  }
}

function mapCreateError(err) {
  const nameErr = err?.errors?.name
  if (Array.isArray(nameErr) && nameErr.length) {
    const msg = String(nameErr[0])
    if (msg.includes('已存在') || msg.includes('exist')) return t('customers.nameExists')
    return msg
  }
  if (err?.code === 'AUTH_FORBIDDEN') return t('common.noPermission')
  return err?.message || t('common.requestFailed')
}

async function onCreate() {
  const name = (createForm.name || '').trim()
  if (!name) {
    uni.showToast({ title: t('customers.nameRequired'), icon: 'none' })
    return
  }
  creating.value = true
  try {
    const res = await customerCreateApi({
      name,
      contact: (createForm.contact || '').trim(),
      phone: (createForm.phone || '').trim(),
      address: (createForm.address || '').trim(),
      postal_code: (createForm.postal_code || '').trim(),
    })
    const customer = res.data
    uni.showToast({ title: t('customers.createSuccess'), icon: 'none' })
    emit('select', customer)
    visible.value = false
  } catch (err) {
    uni.showToast({ title: mapCreateError(err), icon: 'none' })
  } finally {
    creating.value = false
  }
}
</script>

<style lang="scss" scoped>
@import '../styles/tokens.scss';

.mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.45);
  z-index: 1000;
  display: flex;
  align-items: flex-end;
}
.sheet {
  width: 100%;
  max-height: 80vh;
  background: $rw-paper;
  border-radius: 24rpx 24rpx 0 0;
  padding: $rw-space-lg 28rpx calc($rw-space-lg + env(safe-area-inset-bottom));
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
}
.sheet-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: $rw-space-md;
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
.search-row {
  margin-bottom: $rw-space-sm;
}
.search-input {
  height: 72rpx;
  padding: 0 20rpx;
  background: $rw-bg;
  border-radius: $rw-radius-control;
  font-size: $rw-font-aux;
  color: $rw-text;
}
.list {
  flex: 1;
  max-height: 46vh;
}
.item {
  padding: 22rpx 4rpx;
  border-bottom: 1px solid $rw-line;
}
.item-name {
  display: block;
  font-size: $rw-font-body;
  color: $rw-text;
  font-weight: 600;
}
.item-meta {
  display: block;
  margin-top: 6rpx;
  font-size: $rw-font-aux;
  color: $rw-muted;
}
.empty {
  text-align: center;
  padding: $rw-space-xl;
  color: $rw-muted;
  font-size: $rw-font-aux;
}
.create-block {
  margin-top: $rw-space-md;
  padding-top: $rw-space-sm;
  border-top: 1px solid $rw-line;
}
.create-input {
  flex: 1;
  min-height: 64rpx;
  font-size: $rw-font-body;
  color: $rw-text;
  background: transparent;
}
.create-actions {
  display: flex;
  justify-content: flex-end;
  gap: $rw-space-sm;
}
</style>
