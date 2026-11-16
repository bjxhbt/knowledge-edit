#!/usr/bin/env node
// 薄壳构建器：跨平台把 VITE_APP=<name> 注入 vite build（npm script 在 Windows
// cmd 下无法带内联环境变量）。类型检查与产物语义同其余 build:* 脚本（vue-tsc -b 前置）。
//
// 用法（frontend/ 下）：npm run build:app -- <app名> [--mode <edition>]
//   缺省 --mode development；产物 <outDir>-app-<app名>/（outDir 取 editions 表）
import { spawnSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const feRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')

const args = process.argv.slice(2)
let mode = 'development'
const rest = []
for (let i = 0; i < args.length; i++) {
  if (args[i] === '--mode') {
    mode = args[i + 1] ?? ''
    i++
  } else {
    rest.push(args[i])
  }
}
const appName = rest[0]
if (!appName) {
  console.error('用法: npm run build:app -- <app名> [--mode <edition>]（apps/<app名>/ 须存在，见 apps/README.md）')
  process.exit(1)
}
if (!existsSync(path.join(feRoot, 'apps', appName, 'index.html'))) {
  console.error(`apps/${appName}/index.html 不存在——按 apps/README.md 建壳`)
  process.exit(1)
}

const run = (bin, binArgs) => {
  const res = spawnSync(process.execPath, [path.join(feRoot, 'node_modules', bin), ...binArgs], {
    cwd: feRoot,
    stdio: 'inherit',
    env: { ...process.env, VITE_APP: appName },
  })
  if (res.status !== 0) process.exit(res.status ?? 1)
}

run('vue-tsc/bin/vue-tsc.js', ['-b'])
run('vite/bin/vite.js', ['build', '--mode', mode])
console.log(`完成：apps/${appName}（mode=${mode}）产物目录为 editions 表 outDir 加 -app-${appName} 后缀`)
