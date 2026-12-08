#!/usr/bin/env node
// 把「视频转结构化笔记」需要的 Python 依赖装进本插件的 vnote-venv/（不污染全局环境）。
//
// 用法：node scripts/setup-vnote.mjs [--upgrade]
//
// 需要 Python 3.9+。模型（默认 small）在第一次运行时从 Hugging Face 下载，
// 可设置 HF_ENDPOINT 走镜像；运行时缓存落在插件的 .vnote-cache/。
import { execFile } from 'node:child_process'
import { existsSync } from 'node:fs'
import { readdir } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const PLUGIN_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const VENV_DIR = path.join(PLUGIN_DIR, 'vnote-venv')
const UPGRADE = process.argv.includes('--upgrade')
const isWindows = process.platform === 'win32'
const venvPython = path.join(VENV_DIR, isWindows ? 'Scripts' : 'bin', isWindows ? 'python.exe' : 'python')

function run(command, args, timeoutMs = 900000) {
  return new Promise((resolve) => {
    execFile(command, args, { cwd: PLUGIN_DIR, timeout: timeoutMs, windowsHide: true, maxBuffer: 16 * 1024 * 1024 },
      (error, stdout, stderr) => {
        const raw = error ? error.code : 0
        const code = typeof raw === 'number' ? raw : raw === 'ENOENT' ? 127 : 1
        resolve({ code, stdout: String(stdout ?? ''), stderr: String(stderr ?? '') })
      })
  })
}

async function findPython() {
  const candidates = []
  if (process.env.APPDATA) {
    try {
      const uvRoot = path.join(process.env.APPDATA, 'uv', 'python')
      const entries = await readdir(uvRoot, { withFileTypes: true })
      const exeName = process.platform === 'win32' ? 'python.exe' : 'python'
      const dirs = entries.filter(e => e.isDirectory()).map(e => e.name).sort().reverse()
      for (const d of dirs) candidates.push(path.join(uvRoot, d, exeName))
    } catch { /* 没装 uv python 就跳过 */ }
  }
  candidates.push('python', 'python3')
  for (const c of candidates) {
    const r = await run(c, ['-c', 'import sys; print(sys.version_info[0])'], 20000)
    if (r.code === 0 && r.stdout.trim().startsWith('3')) return c
  }
  return ''
}

async function main() {
  console.log('插件目录：' + PLUGIN_DIR)
  console.log('虚拟环境：' + VENV_DIR)
  const python = await findPython()
  if (python === '') {
    console.error('没找到 Python 3。请先安装 Python 3.9+：https://www.python.org/downloads/')
    return 1
  }
  if (!existsSync(venvPython)) {
    console.log('创建虚拟环境…')
    const r = await run(python, ['-m', 'venv', VENV_DIR])
    if (r.code !== 0) { console.error(r.stdout + '\n' + r.stderr); return 1 }
  }
  console.log('安装 faster-whisper / av / ctranslate2 …')
  const args = ['-m', 'pip', 'install']
  if (UPGRADE) args.push('--upgrade')
  args.push('faster-whisper', 'av', 'ctranslate2')
  const r = await run(venvPython, args)
  console.log(r.stdout.trim())
  if (r.code !== 0) { console.error(r.stderr); return 1 }
  const check = await run(venvPython, ['-c', 'import faster_whisper, av, ctranslate2; print(\"VNOTE_DEPS_OK\")'], 60000)
  if (check.code !== 0) { console.error(check.stderr); return 1 }
  console.log('\n完成：笔记依赖已装进 vnote-venv/；首次生成笔记时会下载语音模型。')
  return 0
}

process.exitCode = await main()
