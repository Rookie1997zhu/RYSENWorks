<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'

const props = defineProps({
  boxes: { type: Array, required: true },
  config: { type: Object, required: true },
  selectedLevel: { type: Number, required: true },
})
const emit = defineEmits(['webgl-unavailable'])

const { t } = useI18n()
const holder = ref(null)
const selectedBox = ref(null)

let scene
let camera
let renderer
let controls
let observer
let frame = 0
const raycaster = new THREE.Raycaster()
const pointer = new THREE.Vector2()
const pickables = []

function disposeObject(object) {
  object.traverse((child) => {
    if (child instanceof THREE.Mesh || child instanceof THREE.LineSegments) {
      child.geometry?.dispose()
      const materials = Array.isArray(child.material) ? child.material : [child.material]
      materials.forEach((material) => material?.dispose())
    }
  })
}

function draw() {
  if (!scene) return
  while (scene.children.length) {
    const object = scene.children[0]
    scene.remove(object)
    disposeObject(object)
  }
  pickables.length = 0
  scene.background = new THREE.Color('#f3f7fd')
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8593aa, 2.4))
  const light = new THREE.DirectionalLight(0xffffff, 2.3)
  light.position.set(1800, 2500, 1600)
  scene.add(light)

  const { l, w, h } = props.config
  const board = new THREE.Mesh(
    new THREE.BoxGeometry(l, h, w),
    new THREE.MeshStandardMaterial({ color: '#c89c6a', roughness: 0.86 }),
  )
  board.position.set(l / 2, h / 2, w / 2)
  scene.add(board)
  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(board.geometry),
    new THREE.LineBasicMaterial({ color: '#936c41' }),
  )
  edges.position.copy(board.position)
  scene.add(edges)

  for (const box of props.boxes) {
    if (props.selectedLevel >= 0 && box.z > props.selectedLevel) continue
    const dimmed = props.selectedLevel >= 0 && box.z < props.selectedLevel
    const mesh = new THREE.Mesh(
      new THREE.BoxGeometry(box.l, box.h, box.w),
      new THREE.MeshStandardMaterial({
        color: box.color,
        roughness: 0.76,
        transparent: dimmed,
        opacity: dimmed ? 0.22 : 1,
      }),
    )
    mesh.position.set(box.x + box.l / 2, box.z + box.h / 2, box.y + box.w / 2)
    mesh.userData.box = box
    scene.add(mesh)
    pickables.push(mesh)
    const border = new THREE.LineSegments(
      new THREE.EdgesGeometry(mesh.geometry),
      new THREE.LineBasicMaterial({ color: '#ffffff', transparent: true, opacity: 0.55 }),
    )
    border.position.copy(mesh.position)
    scene.add(border)
  }

  const grid = new THREE.GridHelper(Math.max(l, w) * 1.7, 16, 0xc9d6e7, 0xdfe6f0)
  grid.position.set(l / 2, -5, w / 2)
  scene.add(grid)
}

function resize() {
  if (!holder.value || !renderer || !camera) return
  const width = holder.value.clientWidth
  const height = holder.value.clientHeight
  camera.aspect = width / Math.max(height, 1)
  camera.updateProjectionMatrix()
  renderer.setSize(width, height, false)
}

function resetCamera() {
  if (!camera || !controls) return
  const { l, w, maxHeight, h } = props.config
  const scale = Math.max(l, w, maxHeight)
  camera.position.set(l / 2 + scale * 1.15, scale * 1.05, w / 2 + scale * 1.25)
  controls.target.set(l / 2, Math.max(200, Math.min(maxHeight, h + 450)) / 2, w / 2)
  controls.update()
}

function onClick(event) {
  if (!holder.value || !camera) return
  const rect = holder.value.getBoundingClientRect()
  pointer.set(
    ((event.clientX - rect.left) / rect.width) * 2 - 1,
    -((event.clientY - rect.top) / rect.height) * 2 + 1,
  )
  raycaster.setFromCamera(pointer, camera)
  const hit = raycaster.intersectObjects(pickables)[0]
  selectedBox.value = hit ? hit.object.userData.box : null
}

function animate() {
  frame = requestAnimationFrame(animate)
  controls?.update()
  renderer?.render(scene, camera)
}

onMounted(() => {
  if (!holder.value) return
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false })
  } catch {
    emit('webgl-unavailable')
    return
  }
  scene = new THREE.Scene()
  camera = new THREE.PerspectiveCamera(40, 1, 1, 30000)
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  holder.value.appendChild(renderer.domElement)
  controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true
  controls.minDistance = 300
  controls.maxDistance = 14000
  resetCamera()
  draw()
  resize()
  observer = new ResizeObserver(resize)
  observer.observe(holder.value)
  holder.value.addEventListener('click', onClick)
  animate()
})

watch(() => [props.boxes, props.selectedLevel, props.config], () => {
  selectedBox.value = null
  draw()
}, { deep: true })

onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  observer?.disconnect()
  holder.value?.removeEventListener('click', onClick)
  controls?.dispose()
  if (scene) {
    while (scene.children.length) {
      const object = scene.children[0]
      scene.remove(object)
      disposeObject(object)
    }
  }
  renderer?.dispose()
  renderer?.domElement.remove()
})

defineExpose({ resetCamera })
</script>

<template>
  <div class="three-container">
    <div ref="holder" class="three-canvas" />
    <div class="three-hint">{{ t('pallet.orbitHint') }}</div>
    <div v-if="selectedBox" class="three-tooltip">
      <b>{{ selectedBox.name }}</b>
      <span>{{ t('pallet.boxSize', selectedBox) }}</span>
      <span>{{ t('pallet.boxMeta', selectedBox) }}</span>
      <el-button size="small" @click="selectedBox = null">{{ t('pallet.closeTip') }}</el-button>
    </div>
    <el-button class="camera-reset" size="small" @click="resetCamera">{{ t('pallet.resetCamera') }}</el-button>
  </div>
</template>

<style scoped>
.three-container {
  position: relative;
  min-height: 420px;
  background: #f3f7fd;
  border-radius: 10px;
  overflow: hidden;
}
.three-canvas {
  width: 100%;
  height: 420px;
}
.three-canvas :deep(canvas) {
  display: block;
  width: 100%;
  height: 100%;
}
.three-hint,
.camera-reset {
  position: absolute;
}
.three-hint {
  left: 12px;
  bottom: 10px;
  color: var(--erp-muted, #64748b);
  font-size: 12px;
}
.camera-reset {
  right: 12px;
  top: 12px;
}
.three-tooltip {
  position: absolute;
  left: 12px;
  top: 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 12px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.12);
  font-size: 13px;
}
</style>
