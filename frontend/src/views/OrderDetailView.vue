<template>
  <div class="page">
    <OrderDetailPanel
      :order-id="orderId"
      :initial-stage="initialStage"
      :focus-stage="focusStage"
      :show-close="false"
    />
  </div>
</template>

<script setup>
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import OrderDetailPanel from '@/components/OrderDetailPanel.vue'

const route = useRoute()
const router = useRouter()
const orderId = computed(() => route.params.id)
const initialStage = computed(() => (typeof route.query.stage === 'string' ? route.query.stage : ''))
const focusStage = computed(() => route.query.focusStage === '1')

onMounted(() => {
  const id = route.params.id
  if (id) {
    const query = { order: String(id), stage: 'order' }
    if (route.query.focusStage === '1' && route.query.stage) {
      query.stage = String(route.query.stage)
      query.focusStage = '1'
    }
    router.replace({
      name: 'orders',
      query,
    })
  }
})
</script>
