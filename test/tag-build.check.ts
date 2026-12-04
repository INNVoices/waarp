import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

// js-yaml is already part of the pinned electron-builder toolchain.
const { load } = require('js-yaml')
const workflow = load(readFileSync('.github/workflows/stable.yml', 'utf8'))
type Step = { uses?: string; run?: string; with?: Record<string, string> }
type Job = { permissions?: Record<string, string>; steps: Step[] }

assert.deepEqual(workflow.permissions, { contents: 'read' })
assert('create' in workflow.on)
const jobs = Object.values(workflow.jobs) as Job[]
for (const job of jobs) assert.deepEqual(job.permissions ?? workflow.permissions, { contents: 'read' })
const steps = jobs.flatMap(job => job.steps)
const commands = steps.map(step => step.run ?? '').join('\n')
assert(commands.includes('npm run package:verify') && commands.includes('build.bat apk'))
assert(commands.includes('Get-FileHash') && commands.includes('SHA256SUMS.txt'))
assert(!/\bgh\s+release\b|\bgit\s+push\b/i.test(commands), 'A tag build cannot publish a GitHub Release or move a tag')
assert(!steps.some(step => /action-gh-release|release-action/i.test(step.uses ?? '')))
assert(steps.some(step => step.uses?.startsWith('actions/upload-artifact@') &&
  step.with?.name === 'waarp-developer-build-${{ github.ref_name }}' && step.with?.['if-no-files-found'] === 'error'))
console.log('Tag build checks and retains developer binaries with read-only repository permissions')
