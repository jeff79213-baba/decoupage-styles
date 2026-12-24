// 產生對齊的刀號表純文字：以「顯示寬度」補空白（中文算 2 格，英文數字算 1 格）
function isWideChar(code) {
  return (
    (code >= 0x1100 && code <= 0x115f) ||
    (code >= 0x2e80 && code <= 0x303e) ||
    (code >= 0x3041 && code <= 0x33ff) ||
    (code >= 0x3400 && code <= 0x4dbf) ||
    (code >= 0x4e00 && code <= 0x9fff) ||
    (code >= 0xa000 && code <= 0xa4cf) ||
    (code >= 0xac00 && code <= 0xd7a3) ||
    (code >= 0xf900 && code <= 0xfaff) ||
    (code >= 0xfe30 && code <= 0xfe6f) ||
    (code >= 0xff00 && code <= 0xff60) ||
    (code >= 0xffe0 && code <= 0xffe6) ||
    (code >= 0x1f300 && code <= 0x1faff) ||
    (code >= 0x20000 && code <= 0x3fffd)
  )
}

export function displayWidth(str) {
  let w = 0
  for (const ch of String(str ?? '')) {
    w += isWideChar(ch.codePointAt(0)) ? 2 : 1
  }
  return w
}

export function padDisplayEnd(str, width) {
  const s = String(str ?? '')
  return s + ' '.repeat(Math.max(0, width - displayWidth(s)))
}

// 從程式開頭註解解析：
//   O0026(B3101=D+E)(CGJ1-005-V0)
//   (2026.05.28)
// 圖號 = B3101=D+E，客戶單號 = CGJ1-005-V0（[客戶名編碼]-[序號]-[版次]）
export function extractHeaderInfo(text) {
  const preview = String(text ?? '').split(/\r?\n/).slice(0, 15).join('\n')
  const comments = [...preview.matchAll(/\(([^)]*)\)/g)].map(m => m[1].trim()).filter(Boolean)

  const isOrderNo = (c) => /^[A-Za-z][A-Za-z0-9]*-\d+-[A-Za-z0-9]+$/.test(c)
  const isDrawingNo = (c) => /^[A-Za-z]{1,4}\d{2,}[=+]/.test(c)

  const orderNo = comments.find(isOrderNo) || ''
  const drawingNo =
    comments.find(c => isDrawingNo(c) && c !== orderNo) ||
    comments.find(c => /^[A-Za-z]\d{3,}$/.test(c) && c !== orderNo) ||
    ''

  return { orderNo, drawingNo }
}

export function buildToolTableText(tools, showTypeColumn = true) {
  const headers = ['刀號', 'N號', '刀具名稱', '刀桿名稱']
  if (showTypeColumn) headers.push('加工類型')

  const rows = (tools || []).map((t) => {
    const row = [`T${t.toolNo}`, `${t.n ?? ''}`, `${t.toolName ?? ''}`, `${t.holderName ?? ''}`]
    if (showTypeColumn) row.push(`${t.type ?? ''}`)
    return row
  })

  const widths = headers.map((h, i) => {
    let w = displayWidth(h)
    for (const r of rows) w = Math.max(w, displayWidth(r[i]))
    return w
  })

  const formatRow = (cells) =>
    cells
      .map((c, i) => (i === cells.length - 1 ? String(c) : padDisplayEnd(c, widths[i])))
      .join('  ')
      .trimEnd()

  const totalWidth = widths.reduce((a, b) => a + b, 0) + Math.max(0, widths.length - 1) * 2
  const separator = '-'.repeat(totalWidth)

  return [formatRow(headers), separator, ...rows.map(formatRow)].join('\r\n') + '\r\n'
}