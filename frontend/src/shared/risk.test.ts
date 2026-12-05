import { describe, expect, it } from 'vitest'
import { riskLevelSchema } from '../api/schemas'
import { describeCauses, RISK_LEVELS, RISK_STYLES } from './risk'

function relativeLuminance(hex: string): number {
  const channels = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
  const [r, g, b] = channels.map((c) =>
    c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4,
  ) as [number, number, number]
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrastRatio(a: string, b: string): number {
  const [hi, lo] = [relativeLuminance(a), relativeLuminance(b)].sort((x, y) => y - x) as [
    number,
    number,
  ]
  return (hi + 0.05) / (lo + 0.05)
}

describe('RISK_STYLES', () => {
  it('lists every contract risk level exactly once', () => {
    expect([...RISK_LEVELS].sort()).toEqual([...riskLevelSchema.options].sort())
  })

  it('gives each level its own colour', () => {
    const colors = RISK_LEVELS.map((level) => RISK_STYLES[level].color.toLowerCase())
    expect(new Set(colors).size).toBe(colors.length)
  })

  it.each(RISK_LEVELS)('keeps the %s label readable on its colour (WCAG AA, 4.5:1)', (level) => {
    const { color, contrastText } = RISK_STYLES[level]
    expect(contrastRatio(color, contrastText)).toBeGreaterThanOrEqual(4.5)
  })

  it.each(RISK_LEVELS)('keeps %s text readable on a white card (WCAG AA, 4.5:1)', (level) => {
    expect(contrastRatio(RISK_STYLES[level].textOnWhite, '#FFFFFF')).toBeGreaterThanOrEqual(4.5)
  })

  it('needs the darker text variant for High: its fill colour fails as text on white', () => {
    expect(contrastRatio(RISK_STYLES.high.color, '#FFFFFF')).toBeLessThan(4.5)
    expect(RISK_STYLES.high.textOnWhite).not.toBe(RISK_STYLES.high.color)
  })
})

describe('describeCauses', () => {
  it('names every cause in order', () => {
    expect(describeCauses(['wind_load', 'rain'])).toBe('Wind, raised by load weight, Rain')
  })

  it('is empty when there are no causes', () => {
    expect(describeCauses([])).toBe('')
  })
})
