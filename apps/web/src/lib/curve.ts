type Point = [x: number, y: number]

/** A smooth way from each point to the next, as parts of an SVG path. It never goes
 * above or below the two points it joins (Fritsch and Carlson, 1980), because that
 * would draw amounts that nobody sold. */
export function curve(points: Point[]): string[] {
  const steps = points.slice(1).map(([x, y], index) => {
    const [fromX, fromY] = points[index]!
    return { width: x - fromX, slope: (y - fromY) / (x - fromX) }
  })
  const slopes = points.map((_, index) => {
    const before = steps[index - 1]
    const after = steps[index]
    if (!before || !after) return (before ?? after)?.slope ?? 0
    // A top or a bottom is flat.
    if (before.slope * after.slope <= 0) return 0
    const mean = (before.slope + after.slope) / 2
    const most = 3 * Math.min(Math.abs(before.slope), Math.abs(after.slope))
    return Math.sign(mean) * Math.min(Math.abs(mean), most)
  })
  return steps.map(({ width }, index) => {
    const [x, y] = points[index]!
    const [toX, toY] = points[index + 1]!
    const third = width / 3
    const first = `${x + third},${y + slopes[index]! * third}`
    const second = `${toX - third},${toY - slopes[index + 1]! * third}`
    return `C${first} ${second} ${toX},${toY}`
  })
}
