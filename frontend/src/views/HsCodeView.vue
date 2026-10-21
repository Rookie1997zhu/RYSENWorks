<template>
  <div class="page">
    <h2 class="page-title">{{ t('hs.title') }}</h2>
    <p class="muted disclaimer">{{ t('hs.disclaimer') }}</p>
    <p class="muted meta">{{ t('hs.portalSource') }}</p>
    <p class="muted meta">{{ t('hs.portalUpdated') }}</p>
    <p class="muted meta">{{ metaText }}</p>
    <div class="search-row">
      <el-input v-model="query" :placeholder="t('hs.query')" clearable @keyup.enter="runSearch(1)" />
      <el-button type="primary" :loading="searching" @click="runSearch(1)">{{ t('common.search') }}</el-button>
    </div>
    <p class="muted hint">{{ t('hs.emptyHint') }}</p>

    <section class="panel">
      <el-tabs v-model="tab">
        <el-tab-pane :label="t('hs.searchTab')" name="search">
          <el-table :data="results" v-loading="searching" @row-click="openDetail">
            <el-table-column prop="hs_code" :label="t('hs.code')" width="140" />
            <el-table-column prop="name_ko_official" :label="t('hs.nameKo')" min-width="180" show-overflow-tooltip />
            <el-table-column prop="name_en_official" :label="t('hs.nameEn')" min-width="180" show-overflow-tooltip />
          </el-table>
          <el-empty v-if="searched && !searching && !results.length" :description="t('hs.empty')" />
          <div v-if="pagination.total_pages > 1" class="pager">
            <el-pagination
              layout="prev, pager, next"
              :current-page="pagination.page"
              :page-size="pagination.page_size"
              :total="pagination.count"
              @current-change="runSearch"
            />
          </div>
        </el-tab-pane>
        <el-tab-pane :label="t('hs.treeTab')" name="tree">
          <div class="crumbs">
            <el-button text @click="loadTree('')">{{ t('hs.treeTab') }}</el-button>
            <template v-for="crumb in crumbs" :key="crumb.code">
              <span>/</span>
              <el-button text @click="loadTree(crumb.code)">{{ crumb.code }}</el-button>
            </template>
          </div>
          <el-table :data="treeItems" v-loading="treeLoading" @row-click="openTree">
            <el-table-column prop="code" :label="t('hs.code')" width="140" />
            <el-table-column prop="name" :label="t('hs.nameKo')" min-width="220" show-overflow-tooltip />
            <el-table-column :label="t('hs.countLabel')" width="100">
              <template #default="{ row }">{{ t('hs.count', { count: row.count }) }}</template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </section>

    <el-drawer v-model="drawerOpen" :title="t('hs.detail')" size="520px">
      <div v-loading="detailLoading" v-if="detail">
        <h3 class="code">{{ detail.hs_code }}</h3>
        <p>{{ detail.name_ko_official || '—' }}</p>
        <p class="muted">{{ detail.name_en_official || '—' }}</p>
        <p>{{ t('hs.quantityUnit') }}：{{ detail.quantity_unit || '—' }}</p>
        <p>{{ t('hs.weightUnit') }}：{{ detail.weight_unit || '—' }}</p>
        <p>{{ t('hs.effective') }}：{{ detail.effective_from || '—' }} ~ {{ detail.effective_to || '—' }}</p>
        <p>{{ t('hs.source') }}：{{ detail.source_file || '—' }}</p>

        <h4>{{ t('hs.category') }}</h4>
        <template v-if="detail.category">
          <p>{{ t('hs.chapter') }}：{{ detail.category.chapter_2 || '—' }}</p>
          <p>{{ t('hs.heading') }}：{{ detail.category.heading_4 || '—' }}</p>
          <p>{{ t('hs.subheading') }}：{{ detail.category.subheading_6 || '—' }}</p>
          <p>{{ t('hs.item') }}：{{ detail.category.item_10 || '—' }}</p>
          <p>{{ t('hs.nature') }}：{{ natureText }}</p>
        </template>
        <p v-else class="muted">—</p>

        <h4>{{ t('hs.productNames') }}</h4>
        <p v-if="!detail.product_names.length" class="muted">{{ t('hs.noProductNames') }}</p>
        <ul v-else class="names">
          <li v-for="item in detail.product_names" :key="item.name_id">
            <strong>{{ item.name_ko_official }}</strong>
            <span v-if="item.name_en_official"> / {{ item.name_en_official }}</span>
            <div v-if="item.spec_ko || item.detail" class="muted">
              {{ t('hs.spec') }}：{{ item.spec_ko || item.spec_en || '—' }}
              <span v-if="item.detail"> · {{ item.detail }}</span>
            </div>
          </li>
        </ul>

        <h4>{{ t('hs.tariffs') }}</h4>
        <p class="muted">{{ t('hs.tariffHint') }}</p>
        <div class="tariff-tools">
          <el-date-picker v-model="tariffDate" type="date" value-format="YYYY-MM-DD" :disabled="showAll" />
          <el-checkbox v-model="showAll">{{ t('hs.showAll') }}</el-checkbox>
        </div>
        <p v-if="!tariffs.length" class="muted">{{ t('hs.noTariffs') }}</p>
        <el-table v-else :data="tariffs" size="small">
          <el-table-column prop="tariff_type" :label="t('hs.tariffType')" min-width="100" />
          <el-table-column prop="rate_raw" :label="t('hs.rate')" width="90" />
          <el-table-column prop="country_scope_code" :label="t('hs.countryScope')" width="120" />
          <el-table-column prop="purpose_rate_code" :label="t('hs.purposeRate')" width="90" />
          <el-table-column :label="t('hs.effective')" min-width="180">
            <template #default="{ row }">{{ row.effective_from || '—' }} ~ {{ row.effective_to || '—' }}</template>
          </el-table-column>
        </el-table>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { hsDetailApi, hsMetaApi, hsSearchApi, hsTariffApi, hsTreeApi } from '@/api'

const { t } = useI18n()
const tab = ref('search')
const query = ref('')
const searching = ref(false)
const searched = ref(false)
const results = ref([])
const pagination = ref({ count: 0, page: 1, page_size: 20, total_pages: 0 })
const meta = ref(null)
const treeItems = ref([])
const treeLoading = ref(false)
const prefix = ref('')
const drawerOpen = ref(false)
const detailLoading = ref(false)
const detail = ref(null)
const tariffs = ref([])
const tariffDate = ref(new Date().toISOString().slice(0, 10))
const showAll = ref(false)

const codesMeta = computed(() => (meta.value?.items || []).find((item) => item.dataset === 'codes'))
const metaText = computed(() => {
  if (!codesMeta.value) return t('hs.metaEmpty')
  return t('hs.metaLine', {
    imported: (meta.value.imported_at || '').replace('T', ' ').slice(0, 16) || '—',
  })
})
const natureText = computed(() => {
  const category = detail.value?.category
  if (!category) return '—'
  return [category.nature_major_name, category.nature_mid_name, category.nature_minor_name].filter(Boolean).join(' / ') || '—'
})
const crumbs = computed(() => {
  const steps = []
  if (prefix.value.length >= 2) steps.push({ code: prefix.value.slice(0, 2) })
  if (prefix.value.length >= 4) steps.push({ code: prefix.value.slice(0, 4) })
  if (prefix.value.length >= 6) steps.push({ code: prefix.value.slice(0, 6) })
  return steps
})

async function runSearch(page = 1) {
  const text = query.value.trim()
  if (!text) return
  tab.value = 'search'
  searching.value = true
  searched.value = true
  try {
    const res = await hsSearchApi({ q: text, page, page_size: 20 })
    results.value = res.data.items || []
    pagination.value = res.data.pagination || pagination.value
  } catch (error) {
    ElMessage.error(error?.message || t('common.error'))
  } finally {
    searching.value = false
  }
}

async function loadTree(nextPrefix) {
  treeLoading.value = true
  prefix.value = nextPrefix
  try {
    const res = await hsTreeApi(nextPrefix)
    treeItems.value = res.data.items || []
  } catch (error) {
    ElMessage.error(error?.message || t('common.error'))
  } finally {
    treeLoading.value = false
  }
}

function openTree(row) {
  if (row.has_children) {
    loadTree(row.code)
    return
  }
  openDetail(row)
}

async function openDetail(row) {
  drawerOpen.value = true
  detailLoading.value = true
  detail.value = null
  tariffs.value = []
  try {
    const res = await hsDetailApi(row.hs_code || row.code)
    detail.value = res.data
    await loadTariffs()
  } catch (error) {
    ElMessage.error(error?.message || t('common.error'))
  } finally {
    detailLoading.value = false
  }
}

async function loadTariffs() {
  if (!detail.value) return
  const params = showAll.value ? { all: '1' } : { date: tariffDate.value }
  const res = await hsTariffApi(detail.value.hs_code, params)
  tariffs.value = res.data.items || []
}

watch([tariffDate, showAll], () => {
  if (drawerOpen.value && detail.value) loadTariffs()
})

onMounted(async () => {
  try {
    const res = await hsMetaApi()
    meta.value = res.data
  } catch {
    meta.value = null
  }
  loadTree('')
})
</script>

<style scoped>
.disclaimer,
.meta,
.hint {
  margin: -8px 0 12px;
}
.meta,
.hint {
  margin-top: 0;
}
.panel {
  margin-bottom: 16px;
}
.search-row {
  display: flex;
  gap: 8px;
  max-width: 640px;
  margin-bottom: 8px;
}
.pager,
.tariff-tools,
.crumbs {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
}
.crumbs {
  margin-top: 0;
  margin-bottom: 8px;
}
.code {
  margin: 0 0 8px;
}
.names {
  padding-left: 18px;
}
h4 {
  margin: 16px 0 8px;
}
</style>
