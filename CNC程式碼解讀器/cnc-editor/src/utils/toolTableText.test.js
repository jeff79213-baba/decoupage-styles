import { describe, it, expect } from 'vitest'
import { displayWidth, padDisplayEnd, buildToolTableText } from './toolTableText'

describe('toolTableText 刀號表文字對齊', () => {
  it('displayWidth 中文與全形算 2 格、英文數字算 1 格', () => {
    expect(displayWidth('刀號')).toBe(4)
    expect(displayWidth('T1')).toBe(2)
    expect(displayWidth('面銑')).toBe(4)
    expect(displayWidth('FM-125')).toBe(6)
    expect(displayWidth('')).toBe(0)
    expect(displayWidth(null)).toBe(0)
  })

  it('padDisplayEnd 依顯示寬度補空白', () => {
    expect(padDisplayEnd('刀號', 8)).toBe('刀號    ')
    expect(padDisplayEnd('T1', 4)).toBe('T1  ')
    expect(padDisplayEnd('已經是寬的', 4)).toBe('已經是寬的')
  })

  it('欄位起點對齊（中文與英文混排不忽左忽右）', () => {
    const tools = [
      { toolNo: 1, n: 'N1', toolName: 'FM-125M-435', holderName: 'FMA38.1-45', type: '面銑' },
      { toolNo: 7, n: 'N7', toolName: 'FOM-281', holderName: 'ASC25-105', type: '成型銑' },
      { toolNo: 14, n: 'N14', toolName: 'DR-5.1M', holderName: 'APU13-120', type: '鑽孔' }
    ]
    const text = buildToolTableText(tools, true)
    expect(text).not.toContain('\t')
    const lines = text.split('\r\n').filter(Boolean)
    expect(lines.length).toBe(5) // 表頭 + 分隔線 + 3 列

    const startAt = (line, token) => displayWidth(line.slice(0, line.indexOf(token)))
    const header = lines[0]
    for (const ln of lines.slice(2)) {
      // 每個欄位的起始顯示位置都與表頭相同
      expect(startAt(ln, ln.trim().split(/\s{2,}/)[1])).toBe(startAt(header, 'N號'))
      expect(startAt(ln, ln.trim().split(/\s{2,}/)[3])).toBe(startAt(header, '刀桿名稱'))
      expect(startAt(ln, ln.trim().split(/\s{2,}/)[4])).toBe(startAt(header, '加工類型'))
    }
    expect(/^-+$/.test(lines[1])).toBe(true)
  })

  it('不含加工類型欄位時只有 4 欄', () => {
    const tools = [{ toolNo: 1, n: 'N1', toolName: 'FM-125M-435', holderName: 'FMA38.1-45', type: '面銑' }]
    const text = buildToolTableText(tools, false)
    expect(text).not.toContain('加工類型')
    expect(text.split('\r\n')[0].trimEnd().endsWith('刀桿名稱')).toBe(true)
  })
})