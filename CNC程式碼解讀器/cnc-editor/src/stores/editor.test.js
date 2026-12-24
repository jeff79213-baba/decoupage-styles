import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useEditorStore } from './editor'
import { parseNC } from '../parsers/ncParser'

function seed(store) {
  store.$patch({
    files: [
      { id: 1, fileName: 'A.NC', rawText: '%\nO1000\nN1(T1)\nT1M6\nM30\n%', parsed: parseNC('%\nO1000\nN1(T1)\nT1M6\nM30\n%'), currentLine: 2, bookmarks: [1] },
      { id: 2, fileName: 'B.NC', rawText: '%\nO2000\nN2(T2)\nT2M6\nM30\n%', parsed: parseNC('%\nO2000\nN2(T2)\nT2M6\nM30\n%'), currentLine: 1, bookmarks: [] }
    ],
    activeFileId: 1,
    nextFileId: 4
  })
}

describe('editor store 多檔狀態', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('activeFile getter 回傳作用中檔', () => {
    const store = useEditorStore()
    seed(store)
    expect(store.activeFile.id).toBe(1)
  })

  it('currentFileName 回傳 active 檔檔名', () => {
    const store = useEditorStore()
    seed(store)
    expect(store.currentFileName).toBe('A.NC')
  })

  it('currentLine 回傳 active 檔的 currentLine', () => {
    const store = useEditorStore()
    seed(store)
    expect(store.currentLine).toBe(2)
  })

  it('bookmarks 回傳 active 檔的 bookmarks', () => {
    const store = useEditorStore()
    seed(store)
    expect(store.bookmarks).toEqual([1])
  })

  it('切換 active 檔後 getter 跟著變', () => {
    const store = useEditorStore()
    seed(store)
    store.setActiveFile(2)
    expect(store.currentFileName).toBe('B.NC')
    expect(store.currentLine).toBe(1)
    expect(store.bookmarks).toEqual([])
  })

  it('搜尋狀態按檔案獨立（searchByFile）', () => {
    const store = useEditorStore()
    seed(store)
    store.search(1, 'M30')
    store.search(2, 'T2')
    expect(store.searchState(1).results.length).toBeGreaterThan(0)
    expect(store.searchState(1).keyword).toBe('M30')
    expect(store.searchState(2).keyword).toBe('T2')
    expect(store.searchState(2).results[0].line).toBe(2)
    expect(store.searchState(1).results.some(r => r.line === 4)).toBe(true)
  })

  it('removeFile 清除該檔搜尋狀態', () => {
    const store = useEditorStore()
    seed(store)
    store.search(2, 'T2')
    store.removeFile(2)
    expect(store.searchState(2).results).toEqual([])
  })

  it('addBookmarks 只影響指定檔', () => {
    const store = useEditorStore()
    seed(store)
    store.search(1, 'T1M6')
    store.addBookmarks(1)
    expect(store.files.find(f => f.id === 1).bookmarks).toContain(3)
    expect(store.files.find(f => f.id === 2).bookmarks).toEqual([])
  })

  it('removeFile 關閉 active 檔後 active 轉移鄰近檔', () => {
    const store = useEditorStore()
    seed(store)
    store.removeFile(1)
    expect(store.files.length).toBe(1)
    expect(store.activeFileId).toBe(2)
  })

  it('removeFile 關閉最後一檔後回到無檔案', () => {
    const store = useEditorStore()
    seed(store)
    store.removeFile(1)
    store.removeFile(2)
    expect(store.files.length).toBe(0)
    expect(store.activeFileId).toBe(null)
  })

  it('updateFileText 寫入指定檔 rawText', () => {
    const store = useEditorStore()
    seed(store)
    store.updateFileText(2, 'NEW TEXT')
    expect(store.files.find(f => f.id === 2).rawText).toBe('NEW TEXT')
  })

  it('setCurrentLine 寫入指定檔 currentLine', () => {
    const store = useEditorStore()
    seed(store)
    store.setCurrentLine(2, 5)
    expect(store.files.find(f => f.id === 2).currentLine).toBe(5)
  })

  it('nextSearch 在指定檔內循環', () => {
    const store = useEditorStore()
    seed(store)
    store.search(1, 'M30')
    store.nextSearch(1)
    expect(store.files.find(f => f.id === 1).currentLine).toBe(4)
  })

  it('clearBookmarks 清除指定檔', () => {
    const store = useEditorStore()
    seed(store)
    store.clearBookmarks(1)
    expect(store.files.find(f => f.id === 1).bookmarks).toEqual([])
    expect(store.files.find(f => f.id === 2).bookmarks).toEqual([])
  })

  it('tools/lines getter 由 activeParsed 供應', () => {
    const store = useEditorStore()
    seed(store)
    expect(store.tools.length).toBeGreaterThan(0)
    expect(store.lines.length).toBeGreaterThan(0)
  })
})

function seedSplit(store) {
  store.$patch({
    files: [
      { id: 1, fileName: 'A.NC', rawText: '%\nO1000\nN1(T1)\nT1M6\nM30\n%', parsed: parseNC('%\nO1000\nN1(T1)\nT1M6\nM30\n%'), currentLine: 2, bookmarks: [1] },
      { id: 2, fileName: 'B.NC', rawText: '%\nO2000\nN2(T2)\nT2M6\nM30\n%', parsed: parseNC('%\nO2000\nN2(T2)\nT2M6\nM30\n%'), currentLine: 1, bookmarks: [] },
      { id: 3, fileName: 'C.NC', rawText: '%\nO3000\nN3(T3)\nT3M6\nM30\n%', parsed: parseNC('%\nO3000\nN3(T3)\nT3M6\nM30\n%'), currentLine: 0, bookmarks: [] }
    ],
    activeFileId: 1,
    nextFileId: 4
  })
}

describe('editor store 並排格子', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('setSplit(2) 建立 2 格並以 files 前兩支填入', () => {
    const store = useEditorStore()
    seedSplit(store)
    store.setSplit(2)
    expect(store.splitCount).toBe(2)
    expect(store.splitSlotIds).toEqual([1, 2])
  })

  it('setSplit(3) 不足時以 null 補格', () => {
    const store = useEditorStore()
    seedSplit(store)
    store.setSplit(3)
    expect(store.splitSlotIds).toEqual([1, 2, 3])
  })

  it('setSplit(3) 只有 2 支時第 3 格為 null', () => {
    const store = useEditorStore()
    seed(store)
    store.setSplit(3)
    expect(store.splitSlotIds).toEqual([1, 2, null])
  })

  it('2→3 格保留前 2 格', () => {
    const store = useEditorStore()
    seed(store)
    store.setSplit(2)
    store.setSplit(3)
    expect(store.splitSlotIds.slice(0, 2)).toEqual([1, 2])
  })

  it('3→2 格截斷且不刪除 files', () => {
    const store = useEditorStore()
    seedSplit(store)
    store.setSplit(3)
    store.setSplit(2)
    expect(store.splitSlotIds).toEqual([1, 2])
    expect(store.files.length).toBe(3)
  })

  it('moveSlot 換位（含空格）', () => {
    const store = useEditorStore()
    seed(store)
    store.setSplit(3)
    store.moveSlot(0, 2)
    expect(store.splitSlotIds).toEqual([2, null, 1])
  })

  it('moveSlot 相同位置不動作', () => {
    const store = useEditorStore()
    seed(store)
    store.setSplit(2)
    store.moveSlot(1, 1)
    expect(store.splitSlotIds).toEqual([1, 2])
  })

  it('setSlot 替換指定格', () => {
    const store = useEditorStore()
    seedSplit(store)
    store.setSplit(2)
    store.setSlot(0, 3)
    expect(store.splitSlotIds).toEqual([3, 2])
  })

  it('setSlot 同檔已在別格時交換避免重複', () => {
    const store = useEditorStore()
    seedSplit(store)
    store.setSplit(2)
    store.setSlot(1, 1)
    expect(store.splitSlotIds).toEqual([2, 1])
  })

  it('closeSlot 變空格且檔案仍在', () => {
    const store = useEditorStore()
    seed(store)
    store.setSplit(2)
    store.closeSlot(0)
    expect(store.splitSlotIds).toEqual([null, 2])
    expect(store.files.length).toBe(2)
  })

  it('removeFile 時含該 id 的格子變空格', () => {
    const store = useEditorStore()
    seed(store)
    store.setSplit(2)
    store.removeFile(2)
    expect(store.splitSlotIds).toEqual([1, null])
  })

  it('exitSplit 回到單格模式', () => {
    const store = useEditorStore()
    seed(store)
    store.setSplit(3)
    store.exitSplit()
    expect(store.splitCount).toBe(0)
    expect(store.splitSlotIds).toEqual([])
  })

  it('splitSlots getter 回傳 {id, file}', () => {
    const store = useEditorStore()
    seed(store)
    store.setSplit(2)
    const slots = store.splitSlots
    expect(slots.length).toBe(2)
    expect(slots[0].id).toBe(1)
    expect(slots[0].file.fileName).toBe('A.NC')
    expect(slots[1].file.fileName).toBe('B.NC')
  })

  it('addFile 讀檔後填入第一個空格', async () => {
    const store = useEditorStore()
    seed(store)
    store.setSplit(3)
    expect(store.splitSlotIds[2]).toBe(null)
    global.FileReader = class {
      readAsText() { this.result = '%\nO4000\nM30\n%'; this.onload() }
    }
    store.addFile({ name: 'D.NC' })
    expect(store.splitSlotIds[2]).toBe(4)
  })

  it('closeSlot 後再按並排會補回空格', () => {
    const store = useEditorStore()
    seedSplit(store)
    store.setSplit(2)
    store.closeSlot(0)
    expect(store.splitSlotIds).toEqual([null, 2])
    store.setSplit(2)
    expect(store.splitSlotIds).toEqual([1, 2])
  })

  it('closeSlot 後按並排 3 格會用其他開啟檔補滿', () => {
    const store = useEditorStore()
    seedSplit(store)
    store.setSplit(2)
    store.closeSlot(0)
    store.setSplit(3)
    expect(store.splitSlotIds).toEqual([1, 2, 3])
  })

  it('setSplit 不保留已被關閉的檔案 id', () => {
    const store = useEditorStore()
    seedSplit(store)
    store.setSplit(2)
    store.removeFile(2)
    expect(store.splitSlotIds).toEqual([1, null])
    store.setSplit(2)
    expect(store.splitSlotIds).toEqual([1, 3])
  })

  it('addFiles 一次開啟多個檔案，順序與內容正確', () => {
    const store = useEditorStore()
    global.FileReader = class {
      readAsText(file) { this.result = file.text; this.onload() }
    }
    store.addFiles([
      { name: 'D.NC', text: '%\nO4000\nM30\n%' },
      { name: 'E.NC', text: '%\nO5000\nM30\n%' }
    ])
    expect(store.files.map(f => f.fileName)).toEqual(['D.NC', 'E.NC'])
    expect(store.files.map(f => f.id)).toEqual([1, 2])
    expect(store.files[1].rawText).toContain('O5000')
    expect(store.activeFileId).toBe(2)
  })

  it('removeFile 關閉最後一檔後結束並排', () => {
    const store = useEditorStore()
    seed(store)
    store.setSplit(2)
    store.removeFile(1)
    store.removeFile(2)
    expect(store.splitCount).toBe(0)
    expect(store.splitSlotIds).toEqual([])
  })
})

describe('editor store 錯誤偵測整合', () => {
  it('scheduleCheck 後 errors getter 有內容', async () => {
    const store = useEditorStore()
    store.$patch({
      files: [{
        id: 1, fileName: 'BAD.NC',
        rawText: 'N1(FM-125\nT1M6\nM30\n',
        parsed: parseNC('N1(FM-125\nT1M6\nM30\n'),
        currentLine: -1, bookmarks: []
      }],
      activeFileId: 1
    })
    store.scheduleCheck(1)
    await new Promise(r => setTimeout(r, 400))
    expect(store.errors.length).toBeGreaterThan(0)
    expect(store.errors.some(p => p.code === 'E-FMT-001')).toBe(true)
  })

  it('errors getter 隨 activeFileId 切換', () => {
    const store = useEditorStore()
    store.$patch({
      files: [
        { id: 1, fileName: 'A.NC', rawText: 'N1(T1)\nT1M6\n', parsed: parseNC('N1(T1)\nT1M6\n'), currentLine: -1, bookmarks: [] },
        { id: 2, fileName: 'B.NC', rawText: 'END1\n', parsed: parseNC('END1\n'), currentLine: -1, bookmarks: [] }
      ],
      activeFileId: 1,
      nextFileId: 3
    })
    store.runCheck(1)
    store.runCheck(2)
    expect(store.errors.length).toBe(0)
    store.setActiveFile(2)
    expect(store.errors.some(p => p.code === 'E-STR-002')).toBe(true)
  })

  it('errorCount 只算 error+warning', () => {
    const store = useEditorStore()
    store.$patch({ files: [], activeFileId: null })
    store.errorsByFile[999] = [
      { line: 1, column: 1, type: 'error', code: 'X', message: 'a' },
      { line: 2, column: 1, type: 'warning', code: 'Y', message: 'b' },
      { line: 3, column: 1, type: 'info', code: 'Z', message: 'c' }
    ]
    store.activeFileId = 999
    expect(store.errorCount).toBe(2)
  })

  it('updateFileText 觸發 scheduleCheck', async () => {
    const store = useEditorStore()
    store.$patch({
      files: [{ id: 1, fileName: 'A.NC', rawText: 'M30\n', parsed: parseNC('M30\n'), currentLine: -1, bookmarks: [] }],
      activeFileId: 1,
      nextFileId: 2
    })
    store.updateFileText(1, 'END1\n')
    await new Promise(r => setTimeout(r, 400))
    expect(store.errors.some(p => p.code === 'E-STR-002')).toBe(true)
  })

  it('關閉一支程式再拉入新程式，其餘程式錯誤狀態不殘留', async () => {
    const store = useEditorStore()
    const goodText = '%\nO1000\nN1(T1)\nT1M6\nG28\n'
    store.$patch({
      files: [
        { id: 1, fileName: 'A.NC', rawText: goodText, parsed: parseNC(goodText), currentLine: -1, bookmarks: [] },
        { id: 2, fileName: 'B.NC', rawText: 'END1\n', parsed: parseNC('END1\n'), currentLine: -1, bookmarks: [] }
      ],
      activeFileId: 1,
      nextFileId: 3
    })
    store.runCheck(1)
    store.runCheck(2)
    expect(store.errorsByFile[1]).toEqual([])

    global.FileReader = class {
      readAsText() { this.result = goodText; this.onload() }
    }
    store.removeFile(1)
    store.addFile({ name: 'C.NC' })

    expect(store.errorsByFile[1]).toBeUndefined()
    expect(store.errorsByFile[2].some(p => p.code === 'E-STR-002')).toBe(true)
    expect(store.errorsByFile[3]).toEqual([])
  })
})

const NC_BASE = '%\nO1000\nN1(T1)\nT1M6\nM30\n%'

function seedDirty(store, extra = {}) {
  store.$patch({
    files: [{
      id: 1,
      fileName: 'A.NC',
      rawText: NC_BASE + '\nM9\n',
      savedText: NC_BASE,
      parsed: parseNC(NC_BASE),
      currentLine: -1,
      bookmarks: [],
      fileHandle: null,
      ...extra
    }],
    activeFileId: 1,
    nextFileId: 2
  })
}

function makeHandle(name = 'A.NC') {
  const state = { content: null }
  const write = vi.fn(async (text) => { state.content = text })
  const close = vi.fn(async () => {})
  return {
    name,
    kind: 'file',
    createWritable: vi.fn(async () => ({ write, close })),
    _state: state,
    _write: write
  }
}

describe('editor store 儲存與另存新檔', () => {
  let origCreate, origRevoke, downloads

  beforeEach(() => {
    setActivePinia(createPinia())
    origCreate = URL.createObjectURL
    origRevoke = URL.revokeObjectURL
    URL.createObjectURL = vi.fn(() => 'blob:mock')
    URL.revokeObjectURL = vi.fn()
    downloads = []
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function () {
      downloads.push(this.download)
    })
  })

  afterEach(() => {
    URL.createObjectURL = origCreate
    URL.revokeObjectURL = origRevoke
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('addFile 載入後不是 dirty，編輯後才變 dirty', () => {
    const store = useEditorStore()
    global.FileReader = class {
      readAsText(file) { this.result = file.text; this.onload() }
    }
    store.addFile({ name: 'A.NC', text: NC_BASE })
    expect(store.isFileDirty(1)).toBe(false)
    store.updateFileText(1, NC_BASE + '\nM9\n')
    expect(store.isFileDirty(1)).toBe(true)
  })

  it('儲存檔案：沒有變更時不詢問也不寫入', async () => {
    const store = useEditorStore()
    seedDirty(store, { rawText: NC_BASE })
    const handle = makeHandle('A.NC')
    store.activeFile.fileHandle = handle
    const confirmFn = vi.fn(() => true)
    vi.stubGlobal('confirm', confirmFn)
    await store.saveFile()
    expect(confirmFn).not.toHaveBeenCalled()
    expect(handle.createWritable).not.toHaveBeenCalled()
    expect(store.toastMessage).toContain('沒有變更')
  })

  it('儲存檔案：有變更時詢問，按取消不覆蓋且維持 dirty', async () => {
    const store = useEditorStore()
    seedDirty(store)
    const handle = makeHandle('A.NC')
    store.activeFile.fileHandle = handle
    const confirmFn = vi.fn(() => false)
    vi.stubGlobal('confirm', confirmFn)
    await store.saveFile()
    expect(confirmFn).toHaveBeenCalledTimes(1)
    expect(confirmFn.mock.calls[0][0]).toContain('A.NC')
    expect(confirmFn.mock.calls[0][0]).toContain('覆蓋')
    expect(handle.createWritable).not.toHaveBeenCalled()
    expect(store.isFileDirty(1)).toBe(true)
  })

  it('儲存檔案：有變更按確認 → 覆寫原檔並清除 dirty', async () => {
    const store = useEditorStore()
    seedDirty(store)
    const handle = makeHandle('A.NC')
    store.activeFile.fileHandle = handle
    vi.stubGlobal('confirm', vi.fn(() => true))
    await store.saveFile()
    expect(handle.createWritable).toHaveBeenCalledTimes(1)
    expect(handle._state.content).toBe(NC_BASE + '\nM9\n')
    expect(store.isFileDirty(1)).toBe(false)
    expect(store.toastMessage).toContain('覆蓋')
  })

  it('儲存檔案：沒有 handle 時用 showSaveFilePicker，並記住 handle 供下次直接覆寫', async () => {
    const store = useEditorStore()
    seedDirty(store)
    const handle = makeHandle('A.NC')
    const picker = vi.fn(async () => handle)
    vi.stubGlobal('showSaveFilePicker', picker)
    vi.stubGlobal('confirm', vi.fn(() => true))
    await store.saveFile()
    expect(picker).toHaveBeenCalledTimes(1)
    expect(picker.mock.calls[0][0].suggestedName).toBe('A.NC')
    expect(handle._state.content).toBe(NC_BASE + '\nM9\n')
    expect(store.isFileDirty(1)).toBe(false)

    store.updateFileText(1, NC_BASE + '\nM9\nM5\n')
    await store.saveFile()
    expect(picker).toHaveBeenCalledTimes(1)
    expect(handle._state.content).toBe(NC_BASE + '\nM9\nM5\n')
  })

  it('儲存檔案：不支援 File System Access API 時退回下載', async () => {
    const store = useEditorStore()
    seedDirty(store)
    vi.stubGlobal('showSaveFilePicker', undefined)
    vi.stubGlobal('confirm', vi.fn(() => true))
    await store.saveFile()
    expect(downloads).toEqual(['A.NC'])
    expect(store.isFileDirty(1)).toBe(false)
  })

  it('另存新檔：選新檔名後原檔不變，檔名更新並記住新 handle', async () => {
    const store = useEditorStore()
    seedDirty(store)
    const origHandle = makeHandle('A.NC')
    store.activeFile.fileHandle = origHandle
    const newHandle = makeHandle('B.NC')
    const picker = vi.fn(async () => newHandle)
    vi.stubGlobal('showSaveFilePicker', picker)
    await store.saveFileAs()
    expect(picker.mock.calls[0][0].suggestedName).toBe('A.NC')
    expect(origHandle.createWritable).not.toHaveBeenCalled()
    expect(newHandle._state.content).toBe(NC_BASE + '\nM9\n')
    expect(store.activeFile.fileName).toBe('B.NC')
    expect(store.isFileDirty(1)).toBe(false)

    store.updateFileText(1, 'NEW')
    vi.stubGlobal('confirm', vi.fn(() => true))
    await store.saveFile()
    expect(newHandle._state.content).toBe('NEW')
    expect(origHandle._state.content).toBe(null)
    expect(picker).toHaveBeenCalledTimes(1)
  })

  it('另存新檔：不支援 File System Access API 時用 prompt 下載新檔', async () => {
    const store = useEditorStore()
    seedDirty(store)
    vi.stubGlobal('showSaveFilePicker', undefined)
    const promptFn = vi.fn(() => 'COPY.NC')
    vi.stubGlobal('prompt', promptFn)
    await store.saveFileAs()
    expect(promptFn).toHaveBeenCalledTimes(1)
    expect(downloads).toEqual(['COPY.NC'])
    expect(store.activeFile.fileName).toBe('COPY.NC')
    expect(store.isFileDirty(1)).toBe(false)
  })

  it('openFile 使用 showOpenFilePicker 開檔並保留 handle', async () => {
    const store = useEditorStore()
    global.FileReader = class {
      readAsText(file) { this.result = file.text; this.onload() }
    }
    const handle = {
      name: 'PICK.NC',
      kind: 'file',
      getFile: vi.fn(async () => ({ name: 'PICK.NC', text: NC_BASE }))
    }
    const openPicker = vi.fn(async () => [handle])
    vi.stubGlobal('showOpenFilePicker', openPicker)
    await store.openFile()
    expect(openPicker).toHaveBeenCalledTimes(1)
    expect(store.files.length).toBe(1)
    expect(store.files[0].fileName).toBe('PICK.NC')
    expect(store.files[0].rawText).toBe(NC_BASE)
    expect(store.files[0].fileHandle).toBeTruthy()
    expect(store.isFileDirty(1)).toBe(false)
  })

  it('downloadToolTable 最上方為客戶單號、第二排圖號、再來是對齊刀表（UTF-8 BOM、無 tab）', () => {
    const store = useEditorStore()
    const rawText = '%\nO0026(B3101=D+E)(CGJ1-005-V0)\n(2026.05.28)\nM30\n'
    store.$patch({
      files: [{
        id: 1,
        fileName: 'D.NC',
        rawText,
        parsed: {
          lines: ['M30'], blocks: [], variables: [], coordinates: [], lineCoords: [],
          tools: [{ toolNo: 1, n: 'N1', toolName: 'FM-125M-435', holderName: 'FMA38.1-45', type: '面銑' }]
        },
        currentLine: -1, bookmarks: []
      }],
      activeFileId: 1,
      nextFileId: 2
    })
    const spy = vi.spyOn(store, 'triggerDownload').mockImplementation(() => {})
    store.downloadToolTable()
    expect(spy).toHaveBeenCalledTimes(1)
    const [text, filename] = spy.mock.calls[0]
    expect(filename).toBe('D_刀號表.txt')
    expect(text.startsWith('\uFEFF')).toBe(true)
    const lines = text.slice(1).split('\r\n')
    expect(lines[0]).toBe('客戶單號：CGJ1-005-V0')
    expect(lines[1]).toBe('圖號：B3101=D+E')
    expect(lines[2]).toBe('')
    expect(lines[3]).toContain('刀號')
    expect(text).not.toContain('\t')
    expect(text).toContain('FM-125M-435')
    expect(text).toContain('面銑')
  })
})
