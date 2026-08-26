<template>
  <div class="page">
    <OrderDetailPanel :order-id="orderId" :initial-stage="initialStage" :show-close="false" />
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

onMounted(() => {
  const id = route.params.id
  if (id) {
    router.replace({
      name: 'orders',
      query: {
        order: String(id),
        ...(route.query.stage ? { stage: String(route.query.stage) } : {}),
      },
    })
  }
})
</script>
