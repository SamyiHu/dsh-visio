/**
 * On-demand official portable Python installer for Windows beginners.
 *
 * Never runs automatically: only invoked when the user explicitly clicks
 * "Install portable Python" on the setup card (POST /dsh-visio/setup-python).
 * Downloads the official python.org Windows Embeddable Package (~11 MB) into
 * `~/.dsh/visio-python/` (overridable via DSH_VISIO_EMBED_DIR) so the npm
 * package stays tiny (~200 KB) while users without Python can get started in
 * one click without restarting DSH.
 */
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, renameSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

import { disposePools, embeddedPythonDir, embeddedPythonExe, resetPythonCache } from './bridge.js'

const PYTHON_VER = '3.12.8'
const DOWNLOAD_TIMEOUT_MS = 90000

let inflight = null

export function canAutoInstallPython() {
  return process.platform === 'win32'
}

export function portablePythonUrl() {
  const override = process.env.DSH_VISIO_PYTHON_ZIP_URL
  if (override && override.trim()) return override.trim()
  const arch = process.arch === 'arm64' ? 'arm64' : (process.arch === 'ia32' ? 'win32' : 'amd64')
  return `https://www.python.org/ftp/python/${PYTHON_VER}/python-${PYTHON_VER}-embed-${arch}.zip`
}

async function doInstall() {
  if (!canAutoInstallPython()) {
    const hint = process.platform === 'darwin'
      ? 'brew install python'
      : 'sudo apt install python3'
    throw new Error(`One-click portable Python is Windows-only. Install Python 3.9+ manually (${hint}).`)
  }

  const targetDir = embeddedPythonDir()
  const targetExe = embeddedPythonExe()
  if (existsSync(targetExe)) {
    const check = spawnSync(targetExe, ['-c', 'import sys; assert sys.version_info >= (3, 9)'], {
      encoding: 'utf8', timeout: 5000, windowsHide: true,
    })
    if (check.status === 0) {
      resetPythonCache()
      disposePools()
      return { ok: true, python: targetExe, dir: targetDir, reused: true }
    }
  }

  const url = portablePythonUrl()
  const parentDir = targetDir
  mkdirSync(parentDir, { recursive: true })
  const stamp = String(Date.now())
  const zipPath = join(parentDir, `_python-${stamp}.zip`)
  const stageDir = join(parentDir, `_stage-${stamp}`)

  try {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), DOWNLOAD_TIMEOUT_MS)
    let bytes
    try {
      const res = await fetch(url, {
        signal: controller.signal,
        headers: { 'user-agent': 'dsh-visio-setup' },
      })
      if (!res.ok) throw new Error(`Download failed (HTTP ${res.status}) from ${url}`)
      bytes = Buffer.from(await res.arrayBuffer())
    } finally {
      clearTimeout(timer)
    }
    if (!bytes || bytes.length < 1024) {
      throw new Error('Downloaded Python archive is empty or truncated.')
    }
    writeFileSync(zipPath, bytes)

    rmSync(stageDir, { recursive: true, force: true })
    mkdirSync(stageDir, { recursive: true })
    const unzip = spawnSync(
      'powershell.exe',
      [
        '-NoProfile', '-NonInteractive', '-Command',
        'Add-Type -AssemblyName System.IO.Compression.FileSystem; '
        + '[System.IO.Compression.ZipFile]::ExtractToDirectory($env:DSHV_ZIP, $env:DSHV_DST)',
      ],
      {
        encoding: 'utf8',
        timeout: 60000,
        windowsHide: true,
        env: { ...process.env, DSHV_ZIP: zipPath, DSHV_DST: stageDir },
      },
    )
    if (unzip.status !== 0) {
      throw new Error('Failed to extract portable Python archive: ' + (unzip.stderr || unzip.stdout || '').trim())
    }

    const stagedExe = join(stageDir, 'python.exe')
    if (!existsSync(stagedExe)) {
      throw new Error('Extracted archive does not contain python.exe.')
    }
    const verify = spawnSync(
      stagedExe,
      ['-c', 'import sys, zipfile, xml.etree.ElementTree; assert sys.version_info >= (3, 9); print(sys.version.split()[0])'],
      { encoding: 'utf8', timeout: 10000, windowsHide: true },
    )
    if (verify.status !== 0) {
      throw new Error('Portable Python self-check failed: ' + (verify.stderr || verify.stdout || '').trim())
    }

    // Move verified files from staging into targetDir (replacing any broken prior copy).
    const move = spawnSync(
      'powershell.exe',
      [
        '-NoProfile', '-NonInteractive', '-Command',
        'Get-ChildItem -Force -LiteralPath $env:DSHV_SRC | ForEach-Object { '
        + 'Copy-Item -Recurse -Force -LiteralPath $_.FullName -Destination $env:DSHV_DST }',
      ],
      {
        encoding: 'utf8',
        timeout: 30000,
        windowsHide: true,
        env: { ...process.env, DSHV_SRC: stageDir, DSHV_DST: targetDir },
      },
    )
    if (move.status !== 0 || !existsSync(targetExe)) {
      throw new Error('Failed to finalize portable Python directory: ' + (move.stderr || '').trim())
    }

    resetPythonCache()
    disposePools()
    return {
      ok: true,
      python: targetExe,
      version: (verify.stdout || '').trim(),
      dir: targetDir,
      reused: false,
    }
  } finally {
    rmSync(zipPath, { force: true })
    rmSync(stageDir, { recursive: true, force: true })
  }
}

export function installPortablePython() {
  if (!inflight) {
    inflight = doInstall().finally(() => { inflight = null })
  }
  return inflight
}
