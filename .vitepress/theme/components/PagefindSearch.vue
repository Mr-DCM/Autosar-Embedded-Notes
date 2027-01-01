<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter, withBase } from 'vitepress'

interface SearchItem {
  url: string
  title: string
  excerpt: string
  domain: string
}

const router = useRouter()
const open = ref(false)
const query = ref('')
const loading = ref(false)
const unavailable = ref(false)
const results = ref<SearchItem[]>([])
const totalCount = ref(0)
const selectedIdx = ref(0)
const inputEl = ref<HTMLInputElement | null>(null)

let pagefindApi: any = null
let debounceTimer: ReturnType<typeof setTimeout> | null = null

async function ensurePagefind() {
  if (pagefindApi) return pagefindApi
  try {
    const entryUrl = withBase('/pagefind/pagefind.js')
    const mod = await import(/* @vite-ignore */ entryUrl)
    if (typeof mod.options === 'function') {
      await mod.options({
        baseUrl: withBase('/'),
      })
    }
    if (typeof mod.init === 'function') {
      await mod.init()
    }
    pagefindApi = mod
    unavailable.value = false
    return pagefindApi
  } catch {
    unavailable.value = true
    return null
  }
}

function extractDomain(url: string): string {
  try {
    const decoded = decodeURIComponent(url)
    const parts = decoded.split('/').filter(Boolean)
    // 跳过仓库子路径前缀（如 Autosar-Embedded-Notes）
    const domainSeg = parts.find((p) => /^\d{2}-/.test(p))
    return domainSeg || (decoded.includes('overview') ? '知识库总览' : '站内文档')
  } catch {
    return '站内文档'
  }
}

async function runSearch(q: string) {
  const trimmed = q.trim()
  if (!trimmed) {
    results.value = []
    totalCount.value = 0
    selectedIdx.value = 0
    return
  }

  loading.value = true
  try {
    const api = await ensurePagefind()
    if (!api) {
      results.value = []
      totalCount.value = 0
      return
    }
    const res = await api.search(trimmed)
    totalCount.value = res.results.length
    const top = res.results.slice(0, 16)
    const loaded = await Promise.all(top.map((r: any) => r.data()))
    results.value = loaded.map((item: any) => ({
      url: item.url,
      title: item.meta?.title || item.url,
      excerpt: item.excerpt || '',
      domain: extractDomain(item.url),
    }))
    selectedIdx.value = 0
  } finally {
    loading.value = false
  }
}

function openModal() {
  open.value = true
  ensurePagefind()
  nextTick(() => {
    inputEl.value?.focus()
  })
}

function closeModal() {
  open.value = false
}

function navigateTo(url: string) {
  closeModal()
  router.go(url)
}

function handleGlobalKeydown(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    if (open.value) closeModal()
    else openModal()
  } else if (e.key === 'Escape' && open.value) {
    e.preventDefault()
    closeModal()
  }
}

function handleModalKeydown(e: KeyboardEvent) {
  if (!results.value.length) return
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    selectedIdx.value = (selectedIdx.value + 1) % results.value.length
  } else if (e.key === 'ArrowUp') {
    e.preventDefault()
    selectedIdx.value = (selectedIdx.value - 1 + results.value.length) % results.value.length
  } else if (e.key === 'Enter') {
    e.preventDefault()
    const target = results.value[selectedIdx.value]
    if (target) navigateTo(target.url)
  }
}

watch(query, (val) => {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    runSearch(val)
  }, 120)
})

onMounted(() => {
  window.addEventListener('keydown', handleGlobalKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleGlobalKeydown)
  if (debounceTimer) clearTimeout(debounceTimer)
})
</script>

<template>
  <div class="pf-search-wrap">
    <button
      type="button"
      class="pf-trigger"
      aria-label="全文搜索知识库"
      @click="openModal"
    >
      <svg class="pf-icon" viewBox="0 0 20 20" fill="none" aria-hidden="true">
        <path
          d="M14.386 14.386l4.088 4.088M16.5 9.25a7.25 7.25 0 11-14.5 0 7.25 7.25 0 0114.5 0z"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
        />
      </svg>
      <span class="pf-placeholder">搜索笔记、寄存器、协议…</span>
      <kbd class="pf-kbd">Ctrl K</kbd>
    </button>

    <Teleport to="body">
      <div
        v-if="open"
        class="pf-backdrop"
        role="dialog"
        aria-modal="true"
        aria-label="知识库全文检索"
        @click.self="closeModal"
      >
        <div class="pf-modal" @keydown="handleModalKeydown">
          <div class="pf-header">
            <svg class="pf-icon pf-header-icon" viewBox="0 0 20 20" fill="none">
              <path
                d="M14.386 14.386l4.088 4.088M16.5 9.25a7.25 7.25 0 11-14.5 0 7.25 7.25 0 0114.5 0z"
                stroke="currentColor"
                stroke-width="1.7"
                stroke-linecap="round"
              />
            </svg>
            <input
              ref="inputEl"
              v-model="query"
              type="search"
              class="pf-input"
              placeholder="输入关键词，例如：锁步、CanTp、单电阻采样、0x27、TC377…"
              autocomplete="off"
              spellcheck="false"
            />
            <button v-if="query" type="button" class="pf-clear" @click="query = ''">
              清空
            </button>
            <button type="button" class="pf-close" @click="closeModal">ESC</button>
          </div>

          <div class="pf-body">
            <div v-if="unavailable" class="pf-state">
              当前处于开发预览模式，分片搜索索引在构建后生效（执行 <code>npm run docs:build &amp;&amp; npm run docs:preview</code> 即可本地测试）。
            </div>

            <div v-else-if="!query.trim()" class="pf-empty">
              <p class="pf-empty-title">快捷检索建议</p>
              <div class="pf-quick-tags">
                <button
                  v-for="kw in ['锁步', 'CanTp', '单电阻采样', 'UDS 0x27', 'Bootloader', 'MISRA-C']"
                  :key="kw"
                  type="button"
                  class="pf-quick-tag"
                  @click="query = kw"
                >
                  {{ kw }}
                </button>
              </div>
            </div>

            <div v-else-if="loading" class="pf-state">正在按需加载分片索引…</div>

            <div v-else-if="results.length === 0" class="pf-state">
              未找到与「<strong>{{ query }}</strong>」相关的笔记，换个关键词试试。
            </div>

            <ul v-else class="pf-list">
              <li v-for="(item, idx) in results" :key="item.url">
                <a
                  class="pf-item"
                  :class="{ active: idx === selectedIdx }"
                  :href="item.url"
                  @mouseenter="selectedIdx = idx"
                  @click.prevent="navigateTo(item.url)"
                >
                  <div class="pf-item-head">
                    <span class="pf-item-title">{{ item.title }}</span>
                    <span class="pf-item-domain">{{ item.domain }}</span>
                  </div>
                  <p class="pf-item-excerpt" v-html="item.excerpt" />
                </a>
              </li>
            </ul>
          </div>

          <div class="pf-footer">
            <span v-if="query.trim() && !loading && !unavailable">
              共命中 <strong>{{ totalCount }}</strong> 篇笔记（展示前 {{ results.length }} 篇）
            </span>
            <span v-else>Pagefind 静态分片检索引擎 · 按需加载无卡顿</span>
            <span class="pf-keys">↑↓ 切换 · Enter 打开 · Esc 关闭</span>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.pf-search-wrap {
  display: flex;
  align-items: center;
  margin-left: 20px;
  margin-right: 14px;
}

.pf-trigger {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 36px;
  padding: 0 12px;
  border-radius: 8px;
  border: 1px solid var(--vp-c-border);
  background: var(--vp-c-bg-soft);
  color: var(--vp-c-text-2);
  font-size: 0.84rem;
  cursor: pointer;
  transition: border-color 0.16s ease, color 0.16s ease, background-color 0.16s ease;
}

.pf-trigger:hover {
  border-color: var(--vp-c-brand-1);
  color: var(--vp-c-text-1);
}

.pf-icon {
  width: 15px;
  height: 15px;
  flex-shrink: 0;
}

.pf-placeholder {
  white-space: nowrap;
}

.pf-kbd {
  font-family: var(--vp-font-family-mono);
  font-size: 0.7rem;
  padding: 1px 6px;
  border-radius: 4px;
  border: 1px solid var(--vp-c-border);
  background: var(--vp-c-bg);
  color: var(--vp-c-text-3);
}

@media (max-width: 768px) {
  .pf-placeholder,
  .pf-kbd {
    display: none;
  }

  .pf-trigger {
    padding: 0 10px;
  }
}

.pf-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1000;
  background: rgba(15, 23, 42, 0.56);
  backdrop-filter: blur(4px);
  display: flex;
  justify-content: center;
  align-items: flex-start;
  padding: 9vh 16px 24px;
}

.pf-modal {
  width: 100%;
  max-width: 680px;
  max-height: 78vh;
  display: flex;
  flex-direction: column;
  border-radius: 14px;
  border: 1px solid var(--vp-c-border);
  background: var(--vp-c-bg);
  box-shadow: 0 24px 60px -12px rgba(0, 0, 0, 0.35);
  overflow: hidden;
}

.pf-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--vp-c-divider);
}

.pf-header-icon {
  width: 18px;
  height: 18px;
  color: var(--vp-c-brand-1);
}

.pf-input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  font-size: 0.98rem;
  color: var(--vp-c-text-1);
}

.pf-input::-webkit-search-cancel-button {
  display: none;
}

.pf-clear,
.pf-close {
  border: 1px solid var(--vp-c-border);
  background: var(--vp-c-bg-soft);
  color: var(--vp-c-text-2);
  font-size: 0.74rem;
  padding: 3px 8px;
  border-radius: 6px;
  cursor: pointer;
}

.pf-clear:hover,
.pf-close:hover {
  color: var(--vp-c-text-1);
  border-color: var(--vp-c-brand-1);
}

.pf-body {
  flex: 1;
  overflow-y: auto;
  padding: 12px 14px;
}

.pf-state {
  padding: 28px 16px;
  text-align: center;
  font-size: 0.9rem;
  color: var(--vp-c-text-2);
  line-height: 1.7;
}

.pf-empty {
  padding: 14px 8px;
}

.pf-empty-title {
  margin: 0 0 10px;
  font-size: 0.82rem;
  font-weight: 600;
  color: var(--vp-c-text-3);
}

.pf-quick-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.pf-quick-tag {
  padding: 5px 12px;
  border-radius: 999px;
  border: 1px solid var(--vp-c-border);
  background: var(--vp-c-bg-soft);
  color: var(--vp-c-text-1);
  font-size: 0.82rem;
  cursor: pointer;
  transition: all 0.15s ease;
}

.pf-quick-tag:hover {
  border-color: var(--vp-c-brand-1);
  color: var(--vp-c-brand-1);
}

.pf-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.pf-item {
  display: block;
  padding: 11px 14px;
  border-radius: 10px;
  border: 1px solid transparent;
  background: var(--vp-c-bg-soft);
  text-decoration: none;
  transition: all 0.14s ease;
}

.pf-item.active,
.pf-item:hover {
  border-color: var(--vp-c-brand-1);
  background: var(--vp-c-brand-soft);
}

.pf-item-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  margin-bottom: 4px;
}

.pf-item-title {
  font-size: 0.92rem;
  font-weight: 700;
  color: var(--vp-c-text-1);
}

.pf-item-domain {
  flex-shrink: 0;
  font-size: 0.72rem;
  padding: 2px 7px;
  border-radius: 5px;
  background: var(--vp-c-bg);
  border: 1px solid var(--vp-c-border);
  color: var(--vp-c-text-2);
}

.pf-item-excerpt {
  margin: 0;
  font-size: 0.82rem;
  line-height: 1.55;
  color: var(--vp-c-text-2);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.pf-item-excerpt :deep(mark) {
  background: rgba(37, 99, 235, 0.22);
  color: var(--vp-c-text-1);
  padding: 0 2px;
  border-radius: 3px;
  font-weight: 600;
}

.dark .pf-item-excerpt :deep(mark) {
  background: rgba(96, 165, 250, 0.28);
}

.pf-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 10px 16px;
  border-top: 1px solid var(--vp-c-divider);
  background: var(--vp-c-bg-soft);
  font-size: 0.75rem;
  color: var(--vp-c-text-3);
}

@media (max-width: 640px) {
  .pf-keys {
    display: none;
  }
}
</style>
