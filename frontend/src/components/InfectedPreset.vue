<script setup lang="ts">
import { computed, ref } from 'vue'
import { setCustomPreset, setPreset } from '../api/endpoints'
import type { CustomPreset } from '../api/types'
import { run } from '../composables/useToast'
import { PRESETS } from '../data/campaigns'
import { session } from '../stores/session'
import AppOverlay from './AppOverlay.vue'

const status = computed(() => session.status)
const current = computed(() => status.value?.preset_custom)
const limit = computed(() => status.value?.preset_limit)
const open = ref(false), busy = ref(false), error = ref('')
const draft = ref<CustomPreset>({ count: 8, spawn_min: 30, spawn_max: 50 })
const interval = computed(() => {
  const v = current.value
  return !v ? '' : v.spawn_min === v.spawn_max ? `每 ${v.spawn_min} 秒` : `每 ${v.spawn_min}–${v.spawn_max} 秒`
})
const validation = computed(() => {
  const { count, spawn_min, spawn_max } = draft.value
  if (!status.value?.online) return '游戏服离线，连接后再试。'
  if (limit.value == null) return '当前插件未报告自定义能力，请确认已安装 SI Preset 2.0 或更高版本。'
  if (!Number.isInteger(count) || count < 0 || count > limit.value) return `特感上限须为 0–${limit.value} 的整数。`
  if (![spawn_min, spawn_max].every(n => Number.isInteger(n) && n >= 1 && n <= 180)) return '刷新间隔须为 1–180 的整数秒。'
  if (spawn_min > spawn_max) return '最短间隔不能大于最长间隔。'
  return ''
})

function edit() {
  const name = status.value?.preset
  const count = name === 'te16' ? 16 : name === 'te12' ? 12 : 8
  const low = count === 16 ? 20 : count === 12 ? 25 : 30
  draft.value = current.value ? { ...current.value } : { count: Math.min(count, limit.value ?? 18), spawn_min: low, spawn_max: low + 20 }
  error.value = ''
  open.value = true
}

async function apply(name: string) {
  if (busy.value || (name === 'custom' && validation.value)) return
  busy.value = true
  error.value = ''
  try {
    if (name === 'custom') {
      await run(() => setCustomPreset(draft.value), '自定义特感预设已保存并应用')
      open.value = false
    } else {
      await run(() => setPreset(name), '特感预设已切换为 ' + name)
    }
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
    void session.refreshStatus()
  }
}
</script>

<template>
  <div class="setting-row">
    <div>
      <h3>特感强度</h3>
      <p v-if="current">上限 {{ current.count }} 只 · {{ interval }}刷新 · 换图和重启保持</p>
      <p v-else>auto 按存活人数缩放。自定义可设置固定上限和刷新间隔。</p>
    </div>
    <div class="row"><span class="seg preset-options" role="group" aria-label="特感强度">
      <button v-for="p in PRESETS" :key="p" :class="{ on: status?.preset === p }" :aria-pressed="status?.preset === p" :disabled="busy" @click="apply(p)">{{ p }}</button>
      <button :class="{ on: status?.preset === 'custom' }" :aria-pressed="status?.preset === 'custom'" :disabled="busy" aria-haspopup="dialog" @click="edit">自定义</button>
    </span></div>
    <AppOverlay :open="open" title="自定义特感" description="保存后应用于当前游戏，换图和重启保持。" :busy="busy" @close="open = false">
      <form id="custom-preset-form" class="form-stack" @input="error = ''" @submit.prevent="apply('custom')">
        <template v-if="limit != null && status?.online">
          <label>特感总上限（只）<input v-model.number="draft.count" type="number" inputmode="numeric" min="0" :max="limit" step="1" required :disabled="busy"></label>
          <p class="hint">当前可设 0–{{ limit }} 只。上限不随存活人数变化，调低后不会清除场上已有的特感。</p>
          <div class="form-fields">
            <label>最短间隔（秒）<input v-model.number="draft.spawn_min" type="number" inputmode="numeric" min="1" max="180" step="1" required :disabled="busy"></label>
            <label>最长间隔（秒）<input v-model.number="draft.spawn_max" type="number" inputmode="numeric" min="1" max="180" step="1" required :disabled="busy"></label>
          </div>
          <p class="hint">间隔范围为 1–180 秒。填相同的秒数可固定刷新间隔，填不同的秒数则在区间内随机。</p>
        </template>
        <p v-if="validation || error" class="form-error" role="alert">{{ validation || error }}</p>
      </form>
      <template #footer>
        <button class="g" :disabled="busy" @click="open = false">取消</button>
        <button type="submit" form="custom-preset-form" :disabled="busy || !!validation">{{ busy ? '保存中…' : '保存并应用' }}</button>
      </template>
    </AppOverlay>
  </div>
</template>

<style scoped>
@media (max-width: 720px) {
  .preset-options button { padding: 0 9px }
}
</style>
