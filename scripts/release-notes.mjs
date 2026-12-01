#!/usr/bin/env node
/**
 * Release notes for one version: the *only* the section of CHANGELOG.md that
 * belongs to it.
 *
 * The Release workflow used to pass the whole CHANGELOG as the release body, so
 * every new tag republished the entire history (a 900-line wall). The body now
 * carries this version's Fixed/Added/Changed and nothing else.
 *
 *   node scripts/release-notes.mjs <version> <out-file>
 */
import { readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = dirname(dirname(fileURLToPath(import.meta.url)))

const version = (process.argv[2] || JSON.parse(readFileSync(join(ROOT, 'package.json'), 'utf8')).version).trim()
const out = process.argv[3] || join(ROOT, 'release-notes.md')

const heading = /^##\s+(.+?)\s*$/
const lines = readFileSync(join(ROOT, 'CHANGELOG.md'), 'utf8').split(/\r?\n/)

const start = lines.findIndex((line) => {
  const match = heading.exec(line)
  return match !== null && match[1].split(/\s+/)[0] === version
})
if (start < 0) {
  console.error('CHANGELOG.md has no "## ' + version + '" section — write it before tagging.')
  process.exit(1)
}

let end = lines.length
for (let i = start + 1; i < lines.length; i++) {
  if (heading.test(lines[i])) { end = i; break }
}

const title = lines[start].replace(/^##\s+/, '')
const date = /—\s*(\d{4}-\d{2}-\d{2})/.exec(title)?.[1]
const body = lines.slice(start + 1, end).join('\n').trim()

const notes = (date ? '**Released ' + date + '**\n\n' : '') + body + '\n'
writeFileSync(out, notes, 'utf8')
console.log('release notes for ' + version + ' -> ' + out + ' (' + notes.split('\n').length + ' lines)')
