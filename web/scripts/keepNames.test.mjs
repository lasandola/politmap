// Safari zeichnet klebende Elemente (position: sticky) und Teile darin nach einem Seitenwechsel nicht mehr,
// wenn sie einen view-transition-name trugen (22.12.2026): Kopf und Kapsel Datenstand bekommen nie einen.
// Aufruf: npm test.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { KEEP } from '../src/lib/route.ts'

test('Seitenwechsel: nur die Tab-Leiste trägt einen festen Namen', () => {
  assert.deepEqual(KEEP.map(([selector]) => selector), ['.tabbar'])
})

test('styles.css gibt Kopf und Kapsel keinen Namen', () => {
  const css = readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8')
  assert.doesNotMatch(css, /view-transition-name\s*:|::view-transition-\w+\((site-header|stand-cap)\)/)
})
