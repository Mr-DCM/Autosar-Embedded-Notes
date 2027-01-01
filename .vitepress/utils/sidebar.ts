import fs from 'node:fs'
import path from 'node:path'
import type { DefaultTheme } from 'vitepress'

export const KB_DIR_NAME = '嵌入式工程师知识库'
const REPO_ROOT = process.cwd()
export const KB_ROOT = path.resolve(REPO_ROOT, KB_DIR_NAME)

const IGNORED_DIRS = new Set(['_assets', 'assets', 'examples', 'node_modules'])

/** 按数字前缀自然排序（如 00-, 01-, 02-, 10-） */
function naturalSort(a: string, b: string): number {
  return a.localeCompare(b, 'zh-Hans-CN', { numeric: true, sensitivity: 'base' })
}

/** 从 Markdown 文件提取简洁可读的标题（优先取一级 # 标题） */
function extractTitle(filePath: string, fallbackName: string): string {
  try {
    const content = fs.readFileSync(filePath, 'utf-8')
    const lines = content.split(/\r?\n/)
    let inFence = false
    for (const line of lines.slice(0, 40)) {
      if (/^\s*`{3,}/.test(line)) {
        inFence = !inFence
        continue
      }
      if (inFence) continue
      const match = line.match(/^#\s+(.+?)\s*$/)
      if (match) {
        let title = match[1]
          .replace(/`([^`]+)`/g, '$1')
          .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
          .trim()
        // 若标题带有较长的 "XX-前缀：" 或冗余副标题，保持完整但适当精简极长标题
        if (title.length > 42) {
          title = title.slice(0, 40) + '…'
        }
        return title
      }
    }
  } catch {
    // 忽略读取异常，回退文件名
  }
  return cleanDisplayName(fallbackName)
}

/** 去掉 .md 后缀与两位数字前缀，获得更清爽的侧边栏名称 */
function cleanDisplayName(name: string): string {
  return name
    .replace(/\.md$/i, '')
    .replace(/^\d{2}-/, '')
}

/** 生成精确的 VitePress rewrites 映射表：零侵入原目录，并把各目录 README.md 映射为优雅的 index.md */
export function buildRewrites(): Record<string, string> {
  const rewrites: Record<string, string> = {
    'site/index.md': 'index.md',
    [`${KB_DIR_NAME}/README.md`]: 'overview.md',
  }

  function walk(absDir: string, relFromKb: string) {
    const entries = fs.readdirSync(absDir, { withFileTypes: true })
    for (const entry of entries) {
      if (entry.name.startsWith('.')) continue
      const fullPath = path.join(absDir, entry.name)
      const relPath = relFromKb ? `${relFromKb}/${entry.name}` : entry.name

      if (entry.isDirectory()) {
        if (entry.name === '_assets' || entry.name === 'assets') continue
        walk(fullPath, relPath)
      } else if (entry.isFile() && entry.name.endsWith('.md')) {
        const srcKey = `${KB_DIR_NAME}/${relPath}`
        if (relPath === 'README.md') continue
        if (entry.name === 'README.md') {
          const dirPart = relFromKb
          rewrites[srcKey] = `${dirPart}/index.md`
        } else {
          rewrites[srcKey] = relPath
        }
      }
    }
  }

  walk(KB_ROOT, '')
  return rewrites
}

/** 列出所有一级知识域目录 */
function getDomainDirs(): string[] {
  return fs
    .readdirSync(KB_ROOT, { withFileTypes: true })
    .filter((e) => e.isDirectory() && !e.name.startsWith('.') && !e.name.startsWith('_'))
    .map((e) => e.name)
    .sort(naturalSort)
}

/** 为单个知识域构建专属侧边栏（Multi-Sidebar，避免 599 篇全渲染导致卡顿） */
function buildDomainSidebar(domain: string): DefaultTheme.SidebarItem[] {
  const domainAbs = path.join(KB_ROOT, domain)
  const items: DefaultTheme.SidebarItem[] = []

  // 1. 域总览入口（README.md -> /<domain>/）
  const domainReadme = path.join(domainAbs, 'README.md')
  if (fs.existsSync(domainReadme)) {
    items.push({
      text: `${domain.replace(/^\d{2}-/, '')} · 域总览`,
      link: `/${domain}/`,
    })
  }

  const entries = fs.readdirSync(domainAbs, { withFileTypes: true })

  // 2. 域根目录下的直接 .md 文件（如 00-总览 下的 知识地图/学习路线图/术语表）
  const topMdFiles = entries
    .filter((e) => e.isFile() && e.name.endsWith('.md') && e.name !== 'README.md')
    .map((e) => e.name)
    .sort(naturalSort)

  if (topMdFiles.length > 0) {
    items.push({
      text: domain === '00-总览' ? '核心导览' : '域内文档',
      collapsed: false,
      items: topMdFiles.map((fn) => ({
        text: extractTitle(path.join(domainAbs, fn), fn),
        link: `/${domain}/${fn.replace(/\.md$/i, '')}`,
      })),
    })
  }

  // 3. 二级专题目录
  const subDirs = entries
    .filter((e) => e.isDirectory() && !e.name.startsWith('.') && !IGNORED_DIRS.has(e.name))
    .map((e) => e.name)
    .sort(naturalSort)

  for (const sub of subDirs) {
    const subAbs = path.join(domainAbs, sub)
    const subEntries = fs.readdirSync(subAbs, { withFileTypes: true })
    const subHasReadme = fs.existsSync(path.join(subAbs, 'README.md'))
    const subMdFiles = subEntries
      .filter((e) => e.isFile() && e.name.endsWith('.md') && e.name !== 'README.md')
      .map((e) => e.name)
      .sort(naturalSort)

    const children: DefaultTheme.SidebarItem[] = subMdFiles.map((fn) => ({
      text: extractTitle(path.join(subAbs, fn), fn),
      link: `/${domain}/${sub}/${fn.replace(/\.md$/i, '')}`,
    }))

    // 若专题仅有 README.md 无其他笔记，则作为直达条目；否则作为可折叠分组
    if (children.length === 0 && subHasReadme) {
      items.push({
        text: sub,
        link: `/${domain}/${sub}/`,
      })
    } else if (children.length > 0) {
      const group: DefaultTheme.SidebarItem = {
        text: sub,
        collapsed: sub !== '00-入门导读' && subDirs.length > 5,
        items: children,
      }
      if (subHasReadme) {
        group.link = `/${domain}/${sub}/`
      }
      items.push(group)
    }
  }

  // 4. 特殊收录：10-电机控制与电驱/examples/foc_ref_c11/README.md
  const focReadme = path.join(domainAbs, 'examples', 'foc_ref_c11', 'README.md')
  if (fs.existsSync(focReadme)) {
    items.push({
      text: '开源仿真代码',
      collapsed: false,
      items: [
        {
          text: 'foc_ref_c11（纯 C11 无感 FOC）',
          link: `/${domain}/examples/foc_ref_c11/`,
        },
      ],
    })
  }

  // 5. 若为 00-总览 或 知识库总导航页，追加全部 16 域快速跳转表
  if (domain === '00-总览') {
    const allDomains = getDomainDirs().filter((d) => d !== '00-总览' && d !== '99-归档')
    items.push({
      text: '全部知识域直达',
      collapsed: false,
      items: allDomains.map((d) => ({
        text: d,
        link: `/${d}/`,
      })),
    })
  }

  return items
}

/** 生成全站多路径侧边栏配置 */
export function buildSidebar(): DefaultTheme.Sidebar {
  const sidebar: DefaultTheme.SidebarMulti = {}
  const domains = getDomainDirs()

  for (const domain of domains) {
    sidebar[`/${domain}/`] = buildDomainSidebar(domain)
  }

  // 知识库总导航页（/overview）共享 00-总览 的全局侧边栏
  sidebar['/overview'] = [
    { text: '知识库总导航', link: '/overview' },
    ...buildDomainSidebar('00-总览'),
  ]

  return sidebar
}

/** 构建克制、分组清晰的顶部导航栏 */
export function buildNav(): DefaultTheme.NavItem[] {
  return [
    {
      text: '总览与路线',
      items: [
        { text: '知识库总导航', link: '/overview' },
        { text: '知识地图', link: '/00-总览/知识地图' },
        { text: 'L0～L3 学习路线图', link: '/00-总览/学习路线图' },
        { text: '工程术语表', link: '/00-总览/术语表' },
        { text: '图表规范与模板', link: '/00-总览/图表规范与模板' },
      ],
    },
    {
      text: '底层基础',
      items: [
        { text: '01 · 硬件基础', link: '/01-硬件基础/' },
        { text: '02 · 芯片与体系结构', link: '/02-芯片与体系结构/' },
        { text: '03 · 编程语言', link: '/03-编程语言/' },
        { text: '04 · 操作系统', link: '/04-操作系统/' },
      ],
    },
    {
      text: '车规核心',
      items: [
        { text: '05 · MCAL 与外设驱动', link: '/05-MCAL与外设驱动/' },
        { text: '06 · 汽车网络通讯', link: '/06-汽车网络通讯/' },
        { text: '07 · 诊断与标定', link: '/07-诊断与标定/' },
        { text: '08 · AUTOSAR 架构', link: '/08-AUTOSAR架构/' },
        { text: '09 · 功能安全与信息安全', link: '/09-功能安全与信息安全/' },
      ],
    },
    {
      text: '电机与实战',
      items: [
        { text: '10 · 电机控制与电驱', link: '/10-电机控制与电驱/' },
        { text: '20 · 工具链与工程化', link: '/20-工具链与工程化/' },
        { text: '21 · 调试与测试（含踩坑库）', link: '/21-调试与测试/' },
        { text: '22 · 项目实战（含 AUTOSAR-CP 手册）', link: '/22-项目实战/' },
      ],
    },
    {
      text: '标准与面试',
      items: [
        { text: '30 · 标准与书籍笔记', link: '/30-标准与书籍笔记/' },
        { text: '31 · 面试题库（128 题）与成长', link: '/31-面试与成长/' },
        { text: '32 · 资源收藏', link: '/32-资源收藏/' },
        { text: '99 · 归档区', link: '/99-归档/' },
      ],
    },
  ]
}
