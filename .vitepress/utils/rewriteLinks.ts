import path from 'node:path'
import type MarkdownIt from 'markdown-it'
import { KB_ROOT } from './sidebar'

const REPO_ROOT = process.cwd()
const GITHUB_BLOB_BASE = 'https://github.com/Mr-DCM/Autosar-Embedded-Notes/blob/main'

const IMAGE_EXTS = new Set(['.svg', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.avif', '.ico'])

/**
 * 构建期链接重写插件（零侵入原 Markdown 文件，保证 check.ps1 100% PASS）：
 * 1. 指向源码文件（.c/.h/Makefile/.ps1/.py/.iuml）或越界指向 tools/ 目录的相对链接 -> GitHub 源码查看页（新窗口打开）
 * 2. 站内指向知识库根 README.md 的相对链接 -> /overview（避免与定制首页 / 冲突）
 * 3. 站内指向任意子目录 README.md 的相对链接 -> 对应目录 index 路由（/xxx/）
 */
export function rewriteRepoLinksPlugin(md: MarkdownIt): void {
  const defaultLinkOpen =
    md.renderer.rules.link_open ||
    ((tokens, idx, options, _env, self) => self.renderToken(tokens, idx, options))

  md.core.ruler.after('inline', 'rewrite-repo-source-links', (state) => {
    const rawFilePath: string | undefined = state.env?.realPath || state.env?.path
    if (!rawFilePath) return

    const filePath = path.isAbsolute(rawFilePath)
      ? rawFilePath
      : path.resolve(REPO_ROOT, rawFilePath)
    const currentDir = path.dirname(filePath)

    for (const blockToken of state.tokens) {
      if (blockToken.type !== 'inline' || !blockToken.children) continue
      for (const token of blockToken.children) {
        if (token.type !== 'link_open') continue
        const hrefIdx = token.attrIndex('href')
        if (hrefIdx < 0 || !token.attrs) continue

        const rawHref = token.attrs[hrefIdx][1]
        if (
          !rawHref ||
          rawHref.startsWith('#') ||
          rawHref.startsWith('/') ||
          /^(https?:|mailto:|tel:|ftp:|javascript:)/i.test(rawHref)
        ) {
          continue
        }

        const hashIdx = rawHref.indexOf('#')
        const cleanHref = hashIdx >= 0 ? rawHref.slice(0, hashIdx) : rawHref
        const hashPart = hashIdx >= 0 ? rawHref.slice(hashIdx) : ''
        if (!cleanHref) continue

        let decodedPath = cleanHref
        try {
          decodedPath = decodeURIComponent(cleanHref)
        } catch {
          // 保留原值
        }

        const absTarget = path.resolve(currentDir, decodedPath)
        const relFromRepo = path.relative(REPO_ROOT, absTarget).split(path.sep).join('/')
        const isInsideKb = absTarget.startsWith(KB_ROOT + path.sep) || absTarget === KB_ROOT
        const ext = path.extname(decodedPath).toLowerCase()

        // 情况 A：越界指向知识库之外（如 ../tools/...）或指向源码/脚本文件
        const shouldRewriteToGithub =
          !isInsideKb || (ext !== '.md' && !IMAGE_EXTS.has(ext) && !decodedPath.endsWith('/'))

        if (shouldRewriteToGithub && !relFromRepo.startsWith('..')) {
          const encodedRepoPath = relFromRepo
            .split('/')
            .map((seg) => encodeURIComponent(seg))
            .join('/')
          token.attrs[hrefIdx][1] = `${GITHUB_BLOB_BASE}/${encodedRepoPath}${hashPart}`
          token.attrSet('target', '_blank')
          token.attrSet('rel', 'noopener noreferrer')
          continue
        }

        // 情况 B：站内指向 README.md 的相对链接，映射到 rewrites 后的干净路径
        if (isInsideKb && path.basename(absTarget).toLowerCase() === 'readme.md') {
          const relFromKb = path.relative(KB_ROOT, absTarget).split(path.sep).join('/')
          if (relFromKb.toLowerCase() === 'readme.md') {
            token.attrs[hrefIdx][1] = `/overview${hashPart}`
          } else {
            const dirPart = path.posix.dirname(relFromKb)
            token.attrs[hrefIdx][1] = `/${dirPart}/${hashPart}`
          }
        }
      }
    }
  })

  md.renderer.rules.link_open = defaultLinkOpen
}
