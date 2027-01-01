import { defineConfig } from 'vitepress'
import markdownItCjkFriendly from 'markdown-it-cjk-friendly'
import { buildNav, buildRewrites, buildSidebar } from './utils/sidebar'
import { rewriteRepoLinksPlugin } from './utils/rewriteLinks'

const BASE_PATH = process.env.VITEPRESS_BASE || '/Autosar-Embedded-Notes/'

export default defineConfig({
  lang: 'zh-CN',
  title: '汽车嵌入式与 AUTOSAR 知识库',
  titleTemplate: ':title | 汽车嵌入式与 AUTOSAR 知识库',
  description:
    '面向汽车电子与嵌入式软件工程师的系统化工程知识库 · Infineon AURIX TC377 & NXP S32K 双平台对照 · 16 域 599 篇笔记与 995 张静态工程图解',

  base: BASE_PATH,
  srcDir: '.',
  srcExclude: [
    'README.md',
    'tools/**',
    'references/**',
    '.github/**',
    '.agents/**',
    'node_modules/**',
    'site/public/**',
  ],
  rewrites: buildRewrites(),
  cleanUrls: false,
  metaChunk: true,
  lastUpdated: true,
  ignoreDeadLinks: false,

  head: [
    ['link', { rel: 'icon', type: 'image/svg+xml', href: `${BASE_PATH}favicon.svg` }],
    ['meta', { name: 'theme-color', content: '#1d4ed8' }],
    ['meta', { name: 'keywords', content: 'AUTOSAR, TC377, S32K, MCAL, CAN-FD, UDS, Bootloader, ISO 26262, FOC, 汽车电子, 嵌入式知识库' }],
  ],

  markdown: {
    math: true,
    image: {
      lazyLoading: true,
    },
    lineNumbers: false,
    languageAlias: {
      ld: 'c',
      dts: 'c',
      gitignore: 'ini',
      gitattributes: 'ini',
    },
    config: (md) => {
      md.use(markdownItCjkFriendly)
      md.use(rewriteRepoLinksPlugin)
    },
  },

  vite: {
    publicDir: 'site/public',
    build: {
      chunkSizeWarningLimit: 2048,
    },
  },

  themeConfig: {
    logo: '/favicon.svg',
    siteTitle: 'AUTOSAR · 嵌入式知识库',
    nav: buildNav(),
    sidebar: buildSidebar(),

    outline: {
      level: [2, 3],
      label: '本页目录',
    },

    docFooter: {
      prev: '上一篇',
      next: '下一篇',
    },

    lastUpdated: {
      text: '最近更新',
      formatOptions: {
        dateStyle: 'medium',
      },
    },

    editLink: {
      pattern: 'https://github.com/Mr-DCM/Autosar-Embedded-Notes/edit/main/:path',
      text: '在 GitHub 上编辑此页',
    },

    darkModeSwitchLabel: '外观主题',
    lightModeSwitchTitle: '切换到浅色模式',
    darkModeSwitchTitle: '切换到深色模式',
    sidebarMenuLabel: '知识域目录',
    returnToTopLabel: '回到顶部',
    externalLinkIcon: true,

    socialLinks: [
      { icon: 'github', link: 'https://github.com/Mr-DCM/Autosar-Embedded-Notes' },
    ],

    footer: {
      message: '基于 MIT License 开源 · Infineon AURIX TC377 & NXP S32K 双平台工程对照',
      copyright: 'Copyright © Mr-DCM · Autosar-Embedded-Notes',
    },
  },
})
