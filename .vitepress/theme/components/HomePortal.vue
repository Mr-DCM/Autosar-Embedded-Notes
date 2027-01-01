<script setup lang="ts">
import { computed, ref } from 'vue'
import { useData, withBase } from 'vitepress'

const { isDark } = useData()

interface DomainCard {
  code: string
  layer: 'guide' | 'foundation' | 'automotive' | 'motor' | 'engineering' | 'growth'
  layerLabel: string
  title: string
  summary: string
  tags: string[]
  link: string
}

const layers = [
  { key: 'all', label: '全部 17 域' },
  { key: 'foundation', label: '底层基础' },
  { key: 'automotive', label: '车规核心' },
  { key: 'motor', label: '电机电驱' },
  { key: 'engineering', label: '工程实战' },
  { key: 'growth', label: '标准与面试' },
] as const

type LayerFilter = (typeof layers)[number]['key']
const activeLayer = ref<LayerFilter>('all')

const domains: DomainCard[] = [
  {
    code: '00',
    layer: 'guide',
    layerLabel: '导览层',
    title: '总览与学习路线',
    summary: '知识地图、L0～L3 能力爬坡框架、工程术语表、图表规范与质量审核报告。',
    tags: ['知识地图', '学习路线', '术语表'],
    link: '/00-总览/',
  },
  {
    code: '01',
    layer: 'foundation',
    layerLabel: '底层基础',
    title: '硬件基础',
    summary: '电路与上下拉、原理图与最小系统、MOS/DCDC 功率电源、模拟电路、ECU 硬件与 PCB。',
    tags: ['DCDC', '原理图', 'EMC/PCB'],
    link: '/01-硬件基础/',
  },
  {
    code: '02',
    layer: 'foundation',
    layerLabel: '底层基础',
    title: '芯片与体系结构',
    summary: '启动与 Cache/MPU、ARM Cortex-M、NXP S32K、TriCore 多核锁步与英飞凌 TC377 平台。',
    tags: ['TC377', 'S32K', 'Lockstep'],
    link: '/02-芯片与体系结构/',
  },
  {
    code: '03',
    layer: 'foundation',
    layerLabel: '底层基础',
    title: '编程语言',
    summary: 'C 位操作与指针内存、寄存器读写屏障、嵌入式数据结构、MISRA-C、C++ 与汇编启动代码。',
    tags: ['MISRA-C', '寄存器', '指针内存'],
    link: '/03-编程语言/',
  },
  {
    code: '04',
    layer: 'foundation',
    layerLabel: '底层基础',
    title: '操作系统',
    summary: '裸机状态机、RTOS 调度与中断、同步与内存机制、FreeRTOS、OSEK/AUTOSAR-OS 与 Linux。',
    tags: ['OSEK', 'FreeRTOS', '实时调度'],
    link: '/04-操作系统/',
  },
  {
    code: '05',
    layer: 'automotive',
    layerLabel: '车规核心',
    title: 'MCAL 与外设驱动',
    summary: 'MCAL 分层架构、九大外设双平台对照（Mcu/Port/Gpt/Pwm/Adc/Spi/Can/Fls/Wdg）、DMA 与 CDD。',
    tags: ['九大模块', '双平台对照', 'CDD'],
    link: '/05-MCAL与外设驱动/',
  },
  {
    code: '06',
    layer: 'automotive',
    layerLabel: '车规核心',
    title: '汽车网络通讯',
    summary: 'CAN/CAN-FD、LIN、DBC/ARXML 数据库、CanTp/LinTp 传输层、网络管理与车载以太网。',
    tags: ['CAN-FD', 'CanTp', 'NM 网络管理'],
    link: '/06-汽车网络通讯/',
  },
  {
    code: '07',
    layer: 'automotive',
    layerLabel: '车规核心',
    title: '诊断与标定',
    summary: 'UDS 全服务分档与 OBD、Dcm/Dem 配置、DID/RID/ODX、XCP 标定与双分区 Bootloader。',
    tags: ['UDS 14229', 'Dcm/Dem', 'Bootloader'],
    link: '/07-诊断与标定/',
  },
  {
    code: '08',
    layer: 'automotive',
    layerLabel: '车规核心',
    title: 'AUTOSAR 架构',
    summary: 'CP 分层架构与 ARXML、OS/SchM、BswM/EcuM/WdgM、通讯与内存栈、RTE 与多核加密栈。',
    tags: ['BSW 栈', 'RTE', 'ARXML'],
    link: '/08-AUTOSAR架构/',
  },
  {
    code: '09',
    layer: 'automotive',
    layerLabel: '车规核心',
    title: '功能安全与信息安全',
    summary: 'ISO 26262、FTA/FMEDA/FFI、TC377 SMU 闭环、E2E/WdgM，以及 ISO 21434、SecOC 与 HSM/SHE。',
    tags: ['ISO 26262', 'SMU/E2E', 'HSM'],
    link: '/09-功能安全与信息安全/',
  },
  {
    code: '10',
    layer: 'motor',
    layerLabel: '专业应用',
    title: '电机控制与电驱',
    summary: '车规无感 FOC、单电阻 SVPWM、自适应磁链观测器、弱磁保护，附纯 C11 闭环仿真库。',
    tags: ['无感 FOC', '单电阻 SVPWM', 'C11 仿真'],
    link: '/10-电机控制与电驱/',
  },
  {
    code: '20',
    layer: 'engineering',
    layerLabel: '工程实战',
    title: '工具链与工程化',
    summary: 'IDE 与 Git 工作流、编译器与链接脚本、AUTOSAR 配置工具、代码质量与 Python ARXML 脚本。',
    tags: ['链接脚本', 'DaVinci/EB', 'ARXML 脚本'],
    link: '/20-工具链与工程化/',
  },
  {
    code: '21',
    layer: 'engineering',
    layerLabel: '工程实战',
    title: '调试与测试',
    summary: 'Trace32/J-Link 调试器、CANoe/CAPL 总线仿真、单元测试自动化、排障方法论与踩坑案例库。',
    tags: ['CANoe/CAPL', 'Trace32', '踩坑案例库'],
    link: '/21-调试与测试/',
  },
  {
    code: '22',
    layer: 'engineering',
    layerLabel: '工程实战',
    title: '项目实战',
    summary: '练手项目、S32K/TC377 双平台工程模板、16 章 AUTOSAR-CP 项目手册（含 454 原图）与复盘。',
    tags: ['CP 项目手册', '双平台模板', '水泵 FOC'],
    link: '/22-项目实战/',
  },
  {
    code: '30',
    layer: 'growth',
    layerLabel: '参考成长',
    title: '标准与书籍笔记',
    summary: 'AUTOSAR SWS / ISO 规范精读、TC377 与 S32K 芯片手册阅读地图及原件台账索引。',
    tags: ['AUTOSAR SWS', '芯片手册', '标准笔记'],
    link: '/30-标准与书籍笔记/',
  },
  {
    code: '31',
    layer: 'growth',
    layerLabel: '参考成长',
    title: '面试与成长',
    summary: '高频嵌入式手写代码题、128 题汽车电子面试题库（全带知识库出处回链）与成长路线。',
    tags: ['128 题题库', '手写代码', '职业规划'],
    link: '/31-面试与成长/',
  },
  {
    code: '32',
    layer: 'growth',
    layerLabel: '参考成长',
    title: '资源收藏',
    summary: '英飞凌/NXP/AUTOSAR 官方文档门户、标准文献获取渠道、开源项目与精选学习课程。',
    tags: ['官方门户', '开源项目', '精选课程'],
    link: '/32-资源收藏/',
  },
]

const filteredDomains = computed(() => {
  if (activeLayer.value === 'all') return domains
  return domains.filter((d) => d.layer === activeLayer.value)
})

const showcaseLinks = [
  {
    label: 'TC377 多核锁步与 SMU',
    link: '/02-芯片与体系结构/04-TriCore与多核架构/10-多核-Lockstep',
  },
  {
    label: 'CAN 双绞线与终端拓扑',
    link: '/06-汽车网络通讯/01-CAN与CAN-FD/13-终端电阻与拓扑',
  },
  {
    label: 'OTA 双分区与原子回滚',
    link: '/07-诊断与标定/06-Bootloader/03-双分区与回滚',
  },
  {
    label: '同步 Buck DC-DC 功率级',
    link: '/01-硬件基础/03-功率器件与电源/06-DCDC原理',
  },
]

const learningTracks = [
  {
    badge: 'P0 补短板',
    title: '底层硬件与 MCAL 驱动通关',
    desc: '打通电路原理、寄存器位域、双平台外设配置与芯片架构，建立软硬协同排障直觉。',
    steps: [
      { label: '01 硬件基础', link: '/01-硬件基础/' },
      { label: '05 MCAL 驱动', link: '/05-MCAL与外设驱动/' },
      { label: '02 芯片体系结构', link: '/02-芯片与体系结构/' },
    ],
  },
  {
    badge: 'P1 深主业',
    title: '车规通讯、诊断与 AUTOSAR 主线',
    desc: '从 CAN/LIN 物理层与 UDS 协议出发，串起 BSW 通讯诊断栈与量产项目配置闭环。',
    steps: [
      { label: '06 汽车网络通讯', link: '/06-汽车网络通讯/' },
      { label: '07 诊断与标定', link: '/07-诊断与标定/' },
      { label: '08 AUTOSAR 架构', link: '/08-AUTOSAR架构/' },
      { label: 'CP 项目手册', link: '/22-项目实战/03-AUTOSAR-CP项目手册/' },
    ],
  },
  {
    badge: '高效速查',
    title: '面试冲刺与量产排障工具箱',
    desc: '按知识点双向回链的 128 题面试库、一坑一档实战排障记录与工程术语速查表。',
    steps: [
      { label: '128 题面试题库', link: '/31-面试与成长/02-汽车电子面试题库/' },
      { label: '踩坑案例库', link: '/21-调试与测试/05-踩坑案例库/' },
      { label: '工程术语表', link: '/00-总览/术语表' },
    ],
  },
]

const heroSrc = computed(() =>
  withBase(isDark.value ? '/assets/hero-dark.png' : '/assets/hero-light.png'),
)

const showcaseSrc = computed(() =>
  withBase(isDark.value ? '/assets/showcase-dark.gif' : '/assets/showcase-light.gif'),
)
</script>

<template>
  <div class="kb-home">
    <!-- Hero 区块 -->
    <section class="kb-hero">
      <div class="kb-hero-inner">
        <div class="kb-hero-copy">
          <div class="kb-eyebrow">
            <span class="kb-dot" />
            <span>Infineon AURIX TC377 &amp; NXP S32K 双平台工程对照</span>
          </div>
          <h1 class="kb-hero-title">
            汽车嵌入式与 <span class="kb-hero-accent">AUTOSAR</span>
            <br />
            系统化工程知识库
          </h1>
          <p class="kb-hero-desc">
            面向汽车电子与底层软件工程师的实战技术手册。横跨硬件电路、芯片架构、MCAL、车载网络、UDS 诊断、AUTOSAR CP、功能安全与无感 FOC 电驱，全部配静态工程图解，开箱即读。
          </p>
          <div class="kb-hero-actions">
            <a class="kb-btn kb-btn-primary" :href="withBase('/overview')">
              进入知识库总览
            </a>
            <a class="kb-btn kb-btn-secondary" :href="withBase('/00-总览/学习路线图')">
              L0～L3 学习路线
            </a>
          </div>
          <div class="kb-hero-quick">
            <span class="kb-quick-label">热门直达：</span>
            <a
              class="kb-quick-link"
              :href="withBase('/31-面试与成长/02-汽车电子面试题库/')"
            >
              128 题面试题库
            </a>
            <span class="kb-quick-sep">·</span>
            <a
              class="kb-quick-link"
              :href="withBase('/22-项目实战/03-AUTOSAR-CP项目手册/')"
            >
              AUTOSAR-CP 16 章手册
            </a>
            <span class="kb-quick-sep">·</span>
            <a
              class="kb-quick-link"
              :href="withBase('/21-调试与测试/05-踩坑案例库/')"
            >
              踩坑案例库
            </a>
          </div>
        </div>

        <div class="kb-hero-visual">
          <div class="kb-media-frame">
            <img
              class="kb-hero-img no-zoom"
              :src="heroSrc"
              alt="Autosar-Embedded-Notes 知识库主视觉"
            />
          </div>
        </div>
      </div>

      <!-- 核心指标条 -->
      <div class="kb-stats">
        <div class="kb-stat-item">
          <div class="kb-stat-num">16</div>
          <div class="kb-stat-label">专业知识域 · 五段分层</div>
        </div>
        <div class="kb-stat-item">
          <div class="kb-stat-num">599</div>
          <div class="kb-stat-label">结构化笔记与专题导航</div>
        </div>
        <div class="kb-stat-item">
          <div class="kb-stat-num">995</div>
          <div class="kb-stat-label">静态 SVG 与 3D 工程图解</div>
        </div>
        <div class="kb-stat-item">
          <div class="kb-stat-num">128</div>
          <div class="kb-stat-label">汽车电子面试题 · 全带回链</div>
        </div>
      </div>
    </section>

    <!-- 知识域导航矩阵 -->
    <section class="kb-section">
      <div class="kb-section-head">
        <div>
          <h2 class="kb-section-title">知识体系导航</h2>
          <p class="kb-section-sub">
            严格三层目录封顶，按五段号段横向分层，点击卡片直达对应知识域与 L1～L3 难度爬坡表
          </p>
        </div>
        <div class="kb-filter-bar" role="tablist" aria-label="按知识分层筛选">
          <button
            v-for="tab in layers"
            :key="tab.key"
            type="button"
            class="kb-filter-btn"
            :class="{ active: activeLayer === tab.key }"
            @click="activeLayer = tab.key"
          >
            {{ tab.label }}
          </button>
        </div>
      </div>

      <div class="kb-domain-grid">
        <a
          v-for="item in filteredDomains"
          :key="item.code"
          class="kb-domain-card"
          :href="withBase(item.link)"
        >
          <div class="kb-domain-top">
            <span class="kb-domain-code">{{ item.code }}</span>
            <span class="kb-domain-layer">{{ item.layerLabel }}</span>
          </div>
          <h3 class="kb-domain-title">{{ item.title }}</h3>
          <p class="kb-domain-summary">{{ item.summary }}</p>
          <div class="kb-domain-tags">
            <span v-for="tag in item.tags" :key="tag" class="kb-tag">{{ tag }}</span>
          </div>
        </a>
      </div>
    </section>

    <!-- 3D 工程图解一览 -->
    <section class="kb-section">
      <div class="kb-section-head">
        <div>
          <h2 class="kb-section-title">零插件工程图解体系</h2>
          <p class="kb-section-sub">
            641 张矢量 SVG（暗黑模式自动护眼衬底）+ 354 张实战原图与 3D 剖面概念图，支持全站点击高清放大
          </p>
        </div>
        <a class="kb-text-link" :href="withBase('/00-总览/图表规范与模板')">
          查看四路线图表规范 →
        </a>
      </div>

      <div class="kb-showcase-card">
        <img
          class="kb-showcase-img no-zoom"
          :src="showcaseSrc"
          loading="lazy"
          decoding="async"
          alt="3D 工程图解预览：TC377 多核锁步、CAN 拓扑、OTA 双分区回滚、同步 Buck DCDC"
        />
        <div class="kb-showcase-footer">
          <span class="kb-showcase-caption">直达图解对应专题：</span>
          <div class="kb-pill-list">
            <a
              v-for="entry in showcaseLinks"
              :key="entry.link"
              class="kb-pill"
              :href="withBase(entry.link)"
            >
              {{ entry.label }}
            </a>
          </div>
        </div>
      </div>
    </section>

    <!-- 推荐阅读路径 -->
    <section class="kb-section">
      <div class="kb-section-head">
        <div>
          <h2 class="kb-section-title">按目标快速上手</h2>
          <p class="kb-section-sub">
            无论你是补齐底层硬基础、深挖量产 AUTOSAR 协议栈，还是备战汽车电子校招/社招，都可以直接沿主线推进
          </p>
        </div>
      </div>

      <div class="kb-track-grid">
        <div v-for="track in learningTracks" :key="track.title" class="kb-track-card">
          <div class="kb-track-badge">{{ track.badge }}</div>
          <h3 class="kb-track-title">{{ track.title }}</h3>
          <p class="kb-track-desc">{{ track.desc }}</p>
          <div class="kb-track-steps">
            <template v-for="(step, idx) in track.steps" :key="step.link">
              <a class="kb-step-link" :href="withBase(step.link)">{{ step.label }}</a>
              <span v-if="idx < track.steps.length - 1" class="kb-step-arrow">→</span>
            </template>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.kb-home {
  max-width: 1200px;
  margin: 0 auto;
  padding: 28px 24px 36px;
}

/* ---------- Hero ---------- */
.kb-hero {
  padding: 20px 0 36px;
}

.kb-hero-inner {
  display: grid;
  grid-template-columns: minmax(0, 1.08fr) minmax(0, 1fr);
  gap: 36px;
  align-items: center;
}

.kb-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 5px 12px;
  border-radius: 999px;
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--kb-accent-text);
  background: var(--kb-accent-bg);
  border: 1px solid var(--kb-border-hover);
  margin-bottom: 18px;
}

.kb-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--vp-c-brand-1);
}

.kb-hero-title {
  margin: 0 0 16px !important;
  font-size: clamp(1.9rem, 3.2vw, 2.65rem);
  line-height: 1.2;
  font-weight: 800;
  letter-spacing: -0.025em;
  color: var(--vp-c-text-1);
  border: none !important;
  padding: 0 !important;
}

.kb-hero-accent {
  color: var(--vp-c-brand-1);
}

.kb-hero-desc {
  margin: 0 0 24px;
  font-size: 0.98rem;
  line-height: 1.78;
  color: var(--vp-c-text-2);
}

.kb-hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.kb-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 40px;
  padding: 0 18px;
  border-radius: 9px;
  font-size: 0.9rem;
  font-weight: 600;
  text-decoration: none !important;
  transition: all 0.18s ease;
}

.kb-btn-primary {
  background: var(--vp-c-brand-1);
  color: #ffffff !important;
  border: 1px solid transparent;
  box-shadow: 0 4px 12px rgba(29, 78, 216, 0.22);
}

.kb-btn-primary:hover {
  background: var(--vp-c-brand-2);
  transform: translateY(-1px);
}

.dark .kb-btn-primary {
  color: #0b1120 !important;
}

.kb-btn-secondary {
  background: var(--kb-surface);
  color: var(--vp-c-text-1) !important;
  border: 1px solid var(--kb-border);
}

.kb-btn-secondary:hover {
  border-color: var(--kb-border-hover);
  color: var(--vp-c-brand-1) !important;
}

.kb-hero-quick {
  margin-top: 14px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: 0.84rem;
}

.kb-quick-label {
  color: var(--vp-c-text-3);
}

.kb-quick-link {
  color: var(--vp-c-text-2) !important;
  font-weight: 500;
  text-decoration: none !important;
  transition: color 0.16s ease;
}

.kb-quick-link:hover {
  color: var(--vp-c-brand-1) !important;
  text-decoration: underline !important;
}

.kb-quick-sep {
  color: var(--vp-c-text-3);
  opacity: 0.6;
}

.kb-media-frame {
  border-radius: 14px;
  overflow: hidden;
  border: 1px solid var(--kb-border);
  background: var(--kb-surface);
  box-shadow: var(--kb-shadow-md);
}

.kb-hero-img {
  display: block;
  width: 100%;
  height: auto;
  margin: 0 !important;
  border: none !important;
  border-radius: 0 !important;
  box-shadow: none !important;
  cursor: default !important;
}

/* ---------- Stats Strip ---------- */
.kb-stats {
  margin-top: 32px;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

.kb-stat-item {
  padding: 16px 20px;
  border-radius: 12px;
  border: 1px solid var(--kb-border);
  background: var(--kb-surface-subtle);
}

.kb-stat-num {
  font-size: 1.55rem;
  font-weight: 800;
  letter-spacing: -0.02em;
  color: var(--vp-c-text-1);
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}

.kb-stat-label {
  margin-top: 4px;
  font-size: 0.82rem;
  color: var(--vp-c-text-2);
}

/* ---------- Sections ---------- */
.kb-section {
  padding: 32px 0;
  border-top: 1px solid var(--vp-c-divider);
}

.kb-section-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-end;
  gap: 16px;
  margin-bottom: 22px;
}

.kb-section-title {
  margin: 0 0 6px !important;
  padding: 0 !important;
  border: none !important;
  font-size: 1.38rem;
  font-weight: 700;
  letter-spacing: -0.015em;
  color: var(--vp-c-text-1);
}

.kb-section-sub {
  margin: 0;
  font-size: 0.9rem;
  color: var(--vp-c-text-2);
}

.kb-text-link {
  font-size: 0.88rem;
  font-weight: 600;
  color: var(--vp-c-brand-1);
  text-decoration: none !important;
  white-space: nowrap;
}

.kb-text-link:hover {
  text-decoration: underline !important;
}

/* ---------- Filter Bar ---------- */
.kb-filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.kb-filter-btn {
  padding: 6px 12px;
  border-radius: 8px;
  font-size: 0.82rem;
  font-weight: 600;
  color: var(--vp-c-text-2);
  background: var(--kb-surface-subtle);
  border: 1px solid var(--kb-border);
  cursor: pointer;
  transition: all 0.16s ease;
}

.kb-filter-btn:hover {
  color: var(--vp-c-text-1);
  border-color: var(--kb-border-hover);
}

.kb-filter-btn.active {
  color: var(--kb-accent-text);
  background: var(--kb-accent-bg);
  border-color: var(--kb-border-hover);
}

/* ---------- Domain Cards ---------- */
.kb-domain-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}

.kb-domain-card {
  display: flex;
  flex-direction: column;
  padding: 18px 20px;
  border-radius: 12px;
  border: 1px solid var(--kb-border);
  background: var(--kb-surface);
  text-decoration: none !important;
  transition: border-color 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
}

.kb-domain-card:hover {
  border-color: var(--kb-border-hover);
  transform: translateY(-2px);
  box-shadow: var(--kb-shadow-md);
}

.kb-domain-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.kb-domain-code {
  font-family: var(--vp-font-family-mono);
  font-size: 0.78rem;
  font-weight: 700;
  color: var(--kb-accent-text);
  background: var(--kb-accent-bg);
  padding: 2px 8px;
  border-radius: 6px;
}

.kb-domain-layer {
  font-size: 0.75rem;
  font-weight: 500;
  color: var(--vp-c-text-3);
}

.kb-domain-title {
  margin: 0 0 8px !important;
  font-size: 1.03rem;
  font-weight: 700;
  color: var(--vp-c-text-1);
}

.kb-domain-summary {
  margin: 0 0 14px;
  font-size: 0.84rem;
  line-height: 1.62;
  color: var(--vp-c-text-2);
  flex: 1;
}

.kb-domain-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.kb-tag {
  font-size: 0.74rem;
  padding: 2px 8px;
  border-radius: 5px;
  background: var(--vp-c-bg-soft);
  color: var(--vp-c-text-2);
}

/* ---------- Showcase ---------- */
.kb-showcase-card {
  border-radius: 14px;
  border: 1px solid var(--kb-border);
  background: var(--kb-surface);
  overflow: hidden;
  box-shadow: var(--kb-shadow-sm);
}

.kb-showcase-img {
  display: block;
  width: 100%;
  height: auto;
  margin: 0 !important;
  border: none !important;
  border-radius: 0 !important;
  box-shadow: none !important;
  cursor: default !important;
}

.kb-showcase-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 14px 18px;
  border-top: 1px solid var(--kb-border);
  background: var(--kb-surface-subtle);
}

.kb-showcase-caption {
  font-size: 0.84rem;
  font-weight: 600;
  color: var(--vp-c-text-2);
}

.kb-pill-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.kb-pill {
  padding: 4px 11px;
  border-radius: 999px;
  font-size: 0.8rem;
  font-weight: 500;
  color: var(--vp-c-text-1) !important;
  background: var(--kb-surface);
  border: 1px solid var(--kb-border);
  text-decoration: none !important;
  transition: all 0.16s ease;
}

.kb-pill:hover {
  border-color: var(--kb-border-hover);
  color: var(--vp-c-brand-1) !important;
}

/* ---------- Learning Tracks ---------- */
.kb-track-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}

.kb-track-card {
  display: flex;
  flex-direction: column;
  padding: 20px;
  border-radius: 12px;
  border: 1px solid var(--kb-border);
  background: var(--kb-surface);
}

.kb-track-badge {
  align-self: flex-start;
  font-size: 0.74rem;
  font-weight: 700;
  color: var(--kb-accent-text);
  background: var(--kb-accent-bg);
  padding: 3px 9px;
  border-radius: 6px;
  margin-bottom: 10px;
}

.kb-track-title {
  margin: 0 0 8px !important;
  font-size: 1.02rem;
  font-weight: 700;
  color: var(--vp-c-text-1);
}

.kb-track-desc {
  margin: 0 0 16px;
  font-size: 0.84rem;
  line-height: 1.65;
  color: var(--vp-c-text-2);
  flex: 1;
}

.kb-track-steps {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  padding-top: 12px;
  border-top: 1px dashed var(--vp-c-divider);
}

.kb-step-link {
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--vp-c-brand-1) !important;
  text-decoration: none !important;
}

.kb-step-link:hover {
  text-decoration: underline !important;
}

.kb-step-arrow {
  font-size: 0.78rem;
  color: var(--vp-c-text-3);
}

/* ---------- 响应式适配 ---------- */
@media (max-width: 960px) {
  .kb-hero-inner {
    grid-template-columns: 1fr;
    gap: 24px;
  }

  .kb-stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .kb-domain-grid,
  .kb-track-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .kb-home {
    padding: 16px 16px 28px;
  }

  .kb-domain-grid,
  .kb-track-grid {
    grid-template-columns: 1fr;
  }
}
</style>
