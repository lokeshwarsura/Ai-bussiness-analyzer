import { expect, it } from 'vitest'
import { curve } from './curve'

const numbers = (path: string) => path.match(/-?[\d.]+/g)!.map(Number)

it('goes through every point', () => {
  const points: [number, number][] = [[0, 10], [10, 30], [20, 5]]
  const parts = curve(points)
  expect(parts).toHaveLength(2)
  expect(numbers(parts[0]!).slice(-2)).toEqual([10, 30])
  expect(numbers(parts[1]!).slice(-2)).toEqual([20, 5])
})

it('never leaves the height between two points, so no value is drawn that was not there', () => {
  const heights = [5, 90, 92, 20, 20, 60, 0]
  const points = heights.map((height, index): [number, number] => [index * 10, height])
  curve(points).forEach((part, index) => {
    const [, first, , second] = numbers(part)
    const low = Math.min(heights[index]!, heights[index + 1]!) - 1e-9
    const high = Math.max(heights[index]!, heights[index + 1]!) + 1e-9
    for (const height of [first!, second!]) {
      expect(height).toBeGreaterThanOrEqual(low)
      expect(height).toBeLessThanOrEqual(high)
    }
  })
})

it('has nothing to draw between fewer than two points', () => {
  expect(curve([])).toEqual([])
  expect(curve([[1, 2]])).toEqual([])
})
