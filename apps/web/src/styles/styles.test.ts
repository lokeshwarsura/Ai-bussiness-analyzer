import { readdirSync, readFileSync } from 'node:fs'
import { expect, it } from 'vitest'

const files = readdirSync('src/styles').filter((name) => name.endsWith('.css'))

/** Two files that both described `.facts` once broke six screens. No other test sees styles. */
it('describes each class in one file only', () => {
  const home = new Map<string, string>()
  const twice: string[] = []
  for (const file of files) {
    const text = readFileSync(`src/styles/${file}`, 'utf-8')
    for (const [, name = ''] of text.matchAll(/^\.([\w-]+) \{/gm)) {
      const first = home.get(name) ?? file
      if (first !== file) twice.push(`.${name} in ${first} and ${file}`)
      home.set(name, first)
    }
  }
  expect(home.size).toBeGreaterThan(200)
  expect(twice).toEqual([])
})
