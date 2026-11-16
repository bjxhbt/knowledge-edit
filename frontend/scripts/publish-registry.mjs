#!/usr/bin/env node
// 组件包发布到内部 registry（Verdaccio，部署件见 docker/registry/）。
// token 经临时 .npmrc 注入，不落工程文件；发布完即删。
//
// 用法（frontend/ 下）：
//   ZHISHU_REGISTRY_TOKEN=<token> [ZHISHU_REGISTRY=http://<host>:4873] npm run publish:registry
// 流程：pack:components 出双包 → 逐个 npm publish → 打印消费方 .npmrc 配法
import { spawnSync } from 'node:child_process'
import { mkdtempSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const feRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const registry = process.env.ZHISHU_REGISTRY || 'http://127.0.0.1:4873'
const token = process.env.ZHISHU_REGISTRY_TOKEN

if (!token) {
  console.error(`缺 ZHISHU_REGISTRY_TOKEN：先 npm adduser --registry ${registry} 建号取 token（见 docker/registry/README.md）`)
  process.exit(1)
}

let host
try {
  host = new URL(registry).host
} catch {
  console.error(`ZHISHU_REGISTRY 不是合法地址：${registry}`)
  process.exit(1)
}

// 临时 .npmrc：registry 定向 + token（仅本进程可见，发布后删除）
const npmrcPath = path.join(mkdtempSync(path.join(tmpdir(), 'zhishu-pub-')), '.npmrc')
writeFileSync(npmrcPath, `always-auth=true\n//${host}/:_authToken=${token}\n@zhishu:registry=${registry}\n`)

// npm 入口：脚本经 npm run 启动，npm_execpath 指回当前 npm 的 cli 入口
// （Windows 下 spawnSync('npm') 有 .cmd 解析坑，能用 node 直启 js 入口就不碰 shell）
const npmExec = process.env.npm_execpath
const run = (args) => {
  const res = npmExec
    ? spawnSync(process.execPath, [npmExec, ...args], { cwd: feRoot, stdio: 'inherit' })
    : spawnSync('npm', args, { cwd: feRoot, stdio: 'inherit', shell: process.platform === 'win32' })
  if (res.error) {
    console.error(`启动失败：${res.error.message}`)
    process.exit(1)
  }
  if (res.status !== 0) {
    console.error(`步骤失败：npm ${args.join(' ')}`)
    process.exit(res.status ?? 1)
  }
}

try {
  run(['run', 'pack:components'])
  const pkgsDir = path.join(feRoot, 'dist', 'pkgs')
  const tgzs = readdirSync(pkgsDir).filter((f) => f.endsWith('.tgz'))
  if (!tgzs.length) {
    console.error('dist/pkgs 下无 tarball——pack:components 未产出，先排查')
    process.exit(1)
  }
  for (const tgz of tgzs) {
    console.log(`发布 ${tgz} -> ${registry}`)
    run(['publish', path.join('dist', 'pkgs', tgz), '--registry', registry, '--userconfig', npmrcPath])
  }
  console.log(`完成：${tgzs.length} 个包已发布到 ${registry}`)
  console.log(`消费方工程 .npmrc 加一行：@zhishu:registry=${registry}，随后 npm i @zhishu/editor @zhishu/sheet`)
} finally {
  rmSync(path.dirname(npmrcPath), { recursive: true, force: true })
}
