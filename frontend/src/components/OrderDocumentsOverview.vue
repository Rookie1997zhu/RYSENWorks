<template>
  <section v-if="docs.rows.length || docs.loadError" class="docs-overview">
    <h2>{{ t('orderDocs.title') }}</h2>
    <p v-if="docs.loadError" class="docs-error">
      {{ t('orderDocs.loadFailed') }}
      <el-button link type="primary" @click="docs.refresh()">{{ t('orderDocs.retry') }}</el-button>
    </p>
    <div v-if="docs.rows.length" class="docs-grid">
      <article v-for="row in docs.rows" :key="row.kind" class="doc-card" :data-kind="row.kind">
        <header>
          <h3>{{ t(`orderDocs.kind.${row.kind}`) }}</h3>
          <el-tag :type="statusType(row)" size="small" effect="light">{{ statusText(row) }}</el-tag>
        </header>
        <el-select
          v-if="row.documents.length > 1"
          :model-value="row.current.id"
          size="small"
          :aria-label="t('orderDocs.switchDocument')"
          @change="(id) => docs.select(row.kind, id)"
        >
          <el-option
            v-for="doc in row.documents"
            :key="doc.id"
            :label="optionLabel(doc)"
            :value="doc.id"
          />
        </el-select>
        <strong class="doc-quantity" :class="{ empty: !row.current }">
          {{ row.current ? formatQuantity(row.current.quantity) : '—' }}
        </strong>
        <p>{{ summary(row) }}</p>
        <p class="doc-meta">{{ meta(row) }}</p>
        <footer>
          <el-button
            v-if="mainAction(row)"
            size="small"
            :type="row.current?.status === 'confirmed' ? 'default' : 'primary'"
            :disabled="!docs.ready"
            :loading="docs.busyKind === row.kind"
            @click="docs.open(row.kind)"
          >
            {{ mainAction(row) }}
          </el-button>
          <el-button
            v-if="docs.canImport(row.kind)"
            size="small"
            :disabled="!docs.ready || Boolean(docs.busyKind)"
            @click="docs.importFile(row.kind)"
          >
            {{ t('documentSmart.title') }}
          </el-button>
          <el-dropdown v-if="row.current" trigger="click" @command="(name) => run(name, row)">
            <el-button size="small" :disabled="!docs.ready">{{ t('common.more') }}</el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="preview">{{ t('orderDocs.preview') }}</el-dropdown-item>
                <el-dropdown-item command="exportFile" :disabled="Boolean(docs.exportingKind)">
                  {{ t('orderDocs.exportExcel') }}
                </el-dropdown-item>
                <el-dropdown-item v-if="row.kind === 'bom' && docs.canCreate('bom')" command="create" divided>
                  {{ t('orderDocs.createAnother') }}
                </el-dropdown-item>
                <el-dropdown-item v-if="docs.canDelete(row.kind)" command="remove" divided>
                  <span class="doc-delete">{{ t('orderDocs.remove', { name: t(`orderDocs.kind.${row.kind}`) }) }}</span>
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </footer>
      </article>
    </div>
    <DocumentCreateDialog :docs="docs" />
    <DocumentPreviewDialog :docs="docs" />
  </section>
</template>

<script setup>
import { useI18n } from 'vue-i18n'
import DocumentCreateDialog from '@/components/DocumentCreateDialog.vue'
import DocumentPreviewDialog from '@/components/DocumentPreviewDialog.vue'
import { formatDateTime } from '@/utils/formatDateTime'

const props = defineProps({
  docs: { type: Object, required: true },
})

const { t, locale } = useI18n()

function formatQuantity(value) {
  return Number(value || 0).toLocaleString('en-US', { maximumFractionDigits: 2 })
}

function statusText(row) {
  if (!row.current) return t('orderDocs.status.missing')
  return t(`orderDocs.status.${row.current.status || 'created'}`)
}

function statusType(row) {
  if (!row.current) return 'info'
  return row.current.status === 'draft' ? 'warning' : 'success'
}

function summary(row) {
  const latest = row.current
  if (!latest) {
    if (!props.docs.canCreate(row.kind)) return ''
    const source = row.sources[0]
    if (!source) return t('orderDocs.noSource')
    return t('orderDocs.canBring', {
      name: t(`orderDocs.kind.${source.kind}`),
      count: source.item_count,
    })
  }
  if (row.kind === 'bom') {
    return [
      t('orderDocs.products', { count: latest.item_count }),
      latest.material_count
        ? t('orderDocs.materials', { count: latest.material_count })
        : t('orderDocs.materialsMissing'),
    ].join(' · ')
  }
  const parts = [t('orderDocs.rows', { count: latest.item_count })]
  if (Number(latest.spare_quantity) > 0) {
    parts.push(t('orderDocs.spare', { count: formatQuantity(latest.spare_quantity) }))
  }
  if (row.kind === 'proforma') parts.push(t('orderDocs.includesSpare'))
  return parts.join(' · ')
}

function meta(row) {
  if (!row.current) return row.kind === 'shipment' ? t('orderDocs.oneShipment') : ''
  return t('orderDocs.updatedAt', { time: formatDateTime(row.current.updated_at, locale.value) })
}

function optionLabel(doc) {
  const id = `#${doc.id}`
  return [id, doc.number === id ? '' : doc.number, t(`orderDocs.status.${doc.status || 'created'}`)]
    .filter(Boolean)
    .join(' · ')
}

function mainAction(row) {
  const { docs } = props
  if (!row.current) {
    return docs.canCreate(row.kind) ? t(`orderDocs.createTitle.${row.kind}`) : ''
  }
  if (!docs.canOpen(row.kind)) return ''
  return row.current.status === 'draft' && docs.canEdit(row.kind)
    ? t('orderDocs.continue')
    : t('orderDocs.open')
}

function run(name, row) {
  const { docs } = props
  if (name === 'create') docs.requestCreate(row.kind)
  else docs[name](row.kind, row.current.id)
}
</script>

<style scoped>
.docs-overview h2 {
  margin: 0 0 10px;
  font-size: 16px;
}
.docs-error {
  margin: 0 0 10px;
  color: #a31515;
  font-size: 13px;
}
.docs-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.doc-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  padding: 14px 16px;
  border: 1px solid var(--erp-border);
  border-radius: 12px;
  background: var(--erp-panel);
}
.doc-card header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.doc-card h3 {
  margin: 0;
  font-size: 14px;
}
.doc-card p {
  margin: 0;
  color: var(--erp-ink);
  font-size: 13px;
  line-height: 1.5;
}
.doc-card .doc-meta {
  color: var(--erp-muted);
  font-size: 12px;
}
.doc-quantity {
  font-size: 22px;
  font-variant-numeric: tabular-nums;
  line-height: 1.3;
}
.doc-quantity.empty {
  color: var(--erp-muted);
}
.doc-card footer {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: auto;
  padding-top: 8px;
}
/* 间距由 gap 控制，去掉组件自带的相邻外边距 */
.doc-card footer .el-button {
  margin-left: 0;
}
.doc-delete {
  color: #c81e1e;
}
/* 容器是订单详情面板：列表旁边时两列，单独打开时四列 */
@container (min-width: 860px) {
  .docs-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}
@container (max-width: 420px) {
  .docs-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media print {
  .doc-card footer {
    display: none;
  }
}
</style>
