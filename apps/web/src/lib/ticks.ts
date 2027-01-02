/** Round axis values that cover the data and always include zero. */
export function ticks(low: number, high: number, wanted = 4): number[] {
  const bottom = Math.min(0, low)
  const top = Math.max(0, high)
  if (top === bottom) return [0, 1]
  const rough = (top - bottom) / wanted
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = [1, 2, 2.5, 5, 10].map((unit) => unit * power).find((size) => size >= rough)!
  const values: number[] = []
  for (let index = Math.floor(bottom / step); index <= Math.ceil(top / step); index++) {
    values.push(Number((index * step).toPrecision(12)))
  }
  return values
}
