import { defineStore } from 'pinia'
import { markRaw } from 'vue'
import { parseNC } from '../parsers/ncParser'
import { checkNC } from '../utils/codeChecker'
import { buildToolTableText, extractHeaderInfo } from '../utils/toolTableText'

const checkTimers = {}
let toastTimer = null

async function writeToHandle(handle, text) {
  const writable = await handle.createWritable()
  try {
    await writable.write(text)
  } finally {
    await writable.close()
  }
}

const NC_PICKER_TYPES = [{
  description: 'NC 程式檔',
  accept: { 'text/plain': ['.nc', '.txt'] }
}]

export const useEditorStore = defineStore('editor', {
  state: () => ({
    files: [],
    activeFileId: null,
    nextFileId: 1,
    splitCount: 0,
    splitSlotIds: [],
    selectedNav: 'tools',
    searchByFile: {},
    errorsByFile: {},
    showTypeColumn: true,
    monochrome: false,
    monoEnabled: {},
    toastMessage: null,
    syntaxColors: {
      G: '#89b4fa',
      M: '#f38ba8',
      N: '#cba6f7',
      variable: '#fab387',
      comment: '#6c7086',
      X: '#a6e3a1',
      Y: '#94e2d5',
      Z: '#f38ba8',
      S: '#f9e2af',
      F: '#fab387',
      T: '#cba6f7',
      H: '#89dceb',
      D: '#eba0ac'
    }
  }),

  getters: {
    activeFile: (state) => state.files.find(f => f.id === state.activeFileId) || null,
    fileById: (state) => (id) => state.files.find(f => f.id === id) || null,
    activeParsed() { return this.activeFile?.parsed || null },
    tools() { return this.activeParsed?.tools || [] },
    variables() { return this.activeParsed?.variables || [] },
    coordinates() { return this.activeParsed?.coordinates || [] },
    lines() { return this.activeParsed?.lines || [] },
    errors() { return this.errorsByFile[this.activeFileId] || [] },
    errorCount() { return this.errors.filter(p => p.type === 'error' || p.type === 'warning').length },
    blocks() { return this.activeParsed?.blocks || [] },
    lineCoords() { return this.activeParsed?.lineCoords || [] },
    currentFileName() { return this.activeFile?.fileName || '' },
    currentLine() { return this.activeFile?.currentLine ?? -1 },
    bookmarks() { return this.activeFile?.bookmarks || [] },
    isFileDirty: (state) => (id) => {
      const f = state.files.find(f => f.id === id)
      return !!f && f.savedText != null && f.rawText !== f.savedText
    },
    activeDirty() { return this.isFileDirty(this.activeFileId) },
    effectiveSyntaxColors() {
      if (!this.monochrome) return this.syntaxColors
      const gray = { G: '#6c7086', M: '#6c7086', N: '#6c7086', X: '#6c7086', Y: '#6c7086', Z: '#6c7086', S: '#6c7086', F: '#6c7086', T: '#6c7086', H: '#6c7086', D: '#6c7086', variable: '#6c7086', comment: '#6c7086' }
      const out = { ...gray }
      for (const key of Object.keys(this.monoEnabled)) {
        if (this.monoEnabled[key] && this.syntaxColors[key]) {
          out[key] = this.syntaxColors[key]
        }
      }
      return out
    },
    splitSlots() {
      const out = []
      for (let i = 0; i < this.splitCount; i++) {
        const id = this.splitSlotIds[i] ?? null
        out.push({ id, file: id != null ? this.fileById(id) : null })
      }
      return out
    }
  },

  actions: {
    addFile(file, handle = null) {
      if (!file) return
      const id = this.nextFileId++
      const rec = {
        id,
        fileName: file.name,
        rawText: '',
        parsed: null,
        currentLine: -1,
        bookmarks: [],
        savedText: null,
        fileHandle: handle ? markRaw(handle) : null
      }
      this.files.push(rec)
      this.setActiveFile(id)
      const reader = new FileReader()
      reader.onload = () => {
        const target = this.files.find(f => f.id === id)
        if (!target) return
        target.rawText = reader.result
        target.savedText = reader.result
        target.parsed = parseNC(reader.result)
        this.runCheck(id)
        const emptyIdx = this.splitSlotIds.indexOf(null)
        if (emptyIdx >= 0) {
          const arr = this.splitSlotIds.slice()
          arr[emptyIdx] = id
          this.splitSlotIds = arr
        }
      }
      reader.readAsText(file, 'utf-8')
    },

    addFiles(fileList) {
      const entries = Array.from(fileList || []).filter(Boolean)
      if (!entries.length) return
      for (const entry of entries) {
        if (entry && entry.file && typeof entry.file.name === 'string') {
          this.addFile(entry.file, entry.handle || null)
        } else {
          this.addFile(entry)
        }
      }
    },

    setSplit(count) {
      if (![2, 3].includes(count)) return
      const valid = (id) => id != null && this.files.some(f => f.id === id)
      const arr = this.splitSlotIds.slice(0, count).map(id => (valid(id) ? id : null))
      while (arr.length < count) arr.push(null)
      const used = new Set(arr.filter(id => id != null))
      for (let i = 0; i < count; i++) {
        if (arr[i] != null) continue
        const next = this.files.find(f => !used.has(f.id))
        if (!next) break
        arr[i] = next.id
        used.add(next.id)
      }
      this.splitSlotIds = arr
      this.splitCount = count
    },

    exitSplit() {
      this.splitCount = 0
      this.splitSlotIds = []
    },

    setSlot(index, fileId) {
      if (index < 0 || index >= this.splitSlotIds.length) return
      if (!this.files.some(f => f.id === fileId)) return
      const arr = this.splitSlotIds.slice()
      const dupIdx = arr.indexOf(fileId)
      if (dupIdx >= 0) arr[dupIdx] = arr[index]
      arr[index] = fileId
      this.splitSlotIds = arr
    },

    closeSlot(index) {
      if (index < 0 || index >= this.splitSlotIds.length) return
      const arr = this.splitSlotIds.slice()
      arr[index] = null
      this.splitSlotIds = arr
    },

    moveSlot(from, to) {
      if (from === to || from < 0 || to < 0) return
      const arr = this.splitSlotIds.slice()
      if (from >= arr.length || to >= arr.length) return
      const [item] = arr.splice(from, 1)
      arr.splice(to, 0, item)
      this.splitSlotIds = arr
    },

    setActiveFile(id) {
      if (!this.files.some(f => f.id === id)) return
      this.activeFileId = id
      this.runCheck(id)
    },

    removeFile(id) {
      const idx = this.files.findIndex(f => f.id === id)
      if (idx < 0) return
      this.files.splice(idx, 1)
      const eb = { ...this.errorsByFile }
      delete eb[id]
      this.errorsByFile = eb
      const sb = { ...this.searchByFile }
      delete sb[id]
      this.searchByFile = sb
      if (this.activeFileId === id) {
        if (this.files.length) {
          this.setActiveFile(this.files[Math.max(0, idx - 1)].id)
        } else {
          this.activeFileId = null
        }
      }
      const slotIdx = this.splitSlotIds.indexOf(id)
      if (slotIdx >= 0) {
        const arr = this.splitSlotIds.slice()
        arr[slotIdx] = null
        this.splitSlotIds = arr
      }
      if (!this.files.length) {
        this.splitCount = 0
        this.splitSlotIds = []
      }
    },

    updateFileText(fileId, text) {
      const f = this.files.find(f => f.id === fileId)
      if (!f) return
      f.rawText = text
      this.scheduleCheck(fileId)
    },

    setCurrentLine(fileId, line) {
      const f = this.files.find(f => f.id === fileId)
      if (f) f.currentLine = line
    },

    async openFile() {
      if (typeof window !== 'undefined' && typeof window.showOpenFilePicker === 'function') {
        try {
          const handles = await window.showOpenFilePicker({
            multiple: true,
            types: NC_PICKER_TYPES
          })
          const entries = []
          for (const h of handles) {
            try {
              const f = await h.getFile()
              entries.push({ file: f, handle: h })
            } catch {}
          }
          if (entries.length) this.addFiles(entries)
          return
        } catch (e) {
          if (e && e.name === 'AbortError') return
          // 不支援或權限錯誤 → 退回傳統檔案輸入
        }
      }
      return new Promise((resolve) => {
        const input = document.createElement('input')
        input.type = 'file'
        input.accept = '.nc,.txt'
        input.multiple = true
        input.onchange = (e) => {
          const files = Array.from(e.target.files || [])
          if (files.length) this.addFiles(files)
          resolve()
        }
        input.oncancel = () => resolve()
        input.click()
      })
    },

    notify(message, ms = 2500) {
      this.toastMessage = message
      if (toastTimer) clearTimeout(toastTimer)
      toastTimer = setTimeout(() => {
        this.toastMessage = null
        toastTimer = null
      }, ms)
    },

    triggerDownload(text, filename) {
      const blob = new Blob([text], { type: 'text/plain;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      a.click()
      URL.revokeObjectURL(url)
    },

    async saveFile() {
      const f = this.activeFile
      if (!f) return
      if (!this.isFileDirty(f.id)) {
        this.notify('內容沒有變更，不需儲存')
        return
      }
      const ok = window.confirm(`檔案「${f.fileName}」有未儲存的變更，\n要儲存並覆蓋原始檔案嗎？`)
      if (!ok) return
      const text = f.rawText

      // 1) 原本就是從檔案選擇器/拖曳取得 handle → 直接覆寫原檔
      if (f.fileHandle) {
        try {
          await writeToHandle(f.fileHandle, text)
          f.savedText = text
          if (f.fileHandle.name) f.fileName = f.fileHandle.name
          this.notify(`已儲存並覆蓋「${f.fileName}」`)
          return
        } catch (e) {
          // handle 失效或無寫入權限 → 往下用其他方法
        }
      }

      // 2) 用瀏覽器另存對話框（Chromium 會詢問是否覆蓋既有檔案）
      if (typeof window !== 'undefined' && typeof window.showSaveFilePicker === 'function') {
        try {
          const handle = await window.showSaveFilePicker({
            suggestedName: f.fileName || 'program.nc',
            types: NC_PICKER_TYPES
          })
          await writeToHandle(handle, text)
          f.fileHandle = markRaw(handle)
          f.savedText = text
          if (handle.name) f.fileName = handle.name
          this.notify(`已儲存並覆蓋「${f.fileName}」`)
          return
        } catch (e) {
          if (e && e.name === 'AbortError') return
        }
      }

      // 3) 舊瀏覽器 fallback：下載到預設下載資料夾
      this.triggerDownload(text, f.fileName || 'program.nc')
      f.savedText = text
      this.notify('已下載儲存（此瀏覽器不支援直接覆蓋原檔）')
    },

    async saveFileAs() {
      const f = this.activeFile
      if (!f) return
      const text = f.rawText ?? ''

      if (typeof window !== 'undefined' && typeof window.showSaveFilePicker === 'function') {
        try {
          const handle = await window.showSaveFilePicker({
            suggestedName: f.fileName || 'program.nc',
            types: NC_PICKER_TYPES
          })
          await writeToHandle(handle, text)
          f.fileHandle = markRaw(handle)
          if (handle.name) f.fileName = handle.name
          f.savedText = text
          this.notify(`已另存新檔「${f.fileName}」`)
          return
        } catch (e) {
          if (e && e.name === 'AbortError') return
        }
      }

      const inputName = window.prompt('另存新檔名：', f.fileName || 'program.nc')
      if (!inputName || !inputName.trim()) return
      const newName = inputName.trim()
      this.triggerDownload(text, newName)
      f.fileName = newName
      f.savedText = text
      this.notify(`已另存新檔「${newName}」`)
    },

    downloadToolTable() {
      const tools = this.tools
      if (!tools.length) return
      const { orderNo, drawingNo } = extractHeaderInfo(this.activeFile?.rawText || '')
      const head = []
      if (orderNo) head.push(`客戶單號：${orderNo}`)
      if (drawingNo) head.push(`圖號：${drawingNo}`)
      const table = buildToolTableText(tools, this.showTypeColumn)
      const text = '\uFEFF' + (head.length ? head.join('\r\n') + '\r\n\r\n' : '') + table
      const baseName = (this.currentFileName || 'program').replace(/\.nc$/i, '')
      this.triggerDownload(text, baseName + '_刀號表.txt')
    },

    search(fileId, keyword) {
      const st = this.searchByFile[fileId] || { keyword: '', results: [], index: -1 }
      st.keyword = keyword
      if (!keyword) {
        st.results = []
        st.index = -1
        this.searchByFile[fileId] = st
        return
      }
      const f = this.fileById(fileId)
      const lines = f?.parsed?.lines || []
      const results = []
      for (let i = 0; i < lines.length; i++) {
        if (lines[i].includes(keyword)) {
          results.push({ line: i, text: lines[i].trim() })
        }
      }
      st.results = results
      st.index = results.length > 0 ? 0 : -1
      this.searchByFile[fileId] = st
    },

    searchState(fileId) {
      return this.searchByFile[fileId] || { keyword: '', results: [], index: -1 }
    },

    nextSearch(fileId) {
      const st = this.searchState(fileId)
      if (st.results.length === 0) return
      st.index = (st.index + 1) % st.results.length
      const f = this.fileById(fileId)
      if (f) f.currentLine = st.results[st.index].line
      this.searchByFile[fileId] = st
    },

    prevSearch(fileId) {
      const st = this.searchState(fileId)
      if (st.results.length === 0) return
      st.index = st.index <= 0 ? st.results.length - 1 : st.index - 1
      const f = this.fileById(fileId)
      if (f) f.currentLine = st.results[st.index].line
      this.searchByFile[fileId] = st
    },

    goToLine(lineIndex) {
      const f = this.activeFile
      if (f) f.currentLine = lineIndex
      this.searchByFile[this.activeFileId] = { keyword: '', results: [{ line: lineIndex, text: this.lines[lineIndex] }], index: 0 }
    },

    addBookmarks(fileId) {
      const f = this.fileById(fileId)
      if (!f) return
      const st = this.searchState(fileId)
      if (!st.results.length) return
      for (const r of st.results) {
        if (!f.bookmarks.includes(r.line)) f.bookmarks.push(r.line)
      }
      f.bookmarks.sort((a, b) => a - b)
    },

    removeBookmark(line) {
      const f = this.activeFile
      if (!f) return
      f.bookmarks = f.bookmarks.filter(l => l !== line)
    },

    clearBookmarks(fileId) {
      const f = this.fileById(fileId)
      if (f) f.bookmarks = []
    },

    setNav(section) {
      this.selectedNav = section
    },

    updateSyntaxColor(category, color) {
      this.syntaxColors[category] = color
      localStorage.setItem('cnc-syntax-colors', JSON.stringify(this.syntaxColors))
    },

    setMonochrome(enabled) {
      this.monochrome = enabled
      localStorage.setItem('cnc-monochrome', JSON.stringify(enabled))
    },

    toggleMonoEnabled(category) {
      this.monoEnabled[category] = !this.monoEnabled[category]
      localStorage.setItem('cnc-mono-enabled', JSON.stringify(this.monoEnabled))
    },

    runCheck(fileId) {
      const f = this.files.find(f => f.id === fileId)
      if (!f || !f.rawText) {
        this.errorsByFile = { ...this.errorsByFile, [fileId]: [] }
        return
      }
      const parsed = parseNC(f.rawText)
      const problems = checkNC({
        text: f.rawText,
        blocks: parsed.blocks || [],
        tools: parsed.tools || [],
        variables: parsed.variables || [],
        lineCoords: parsed.lineCoords || []
      })
      this.errorsByFile = { ...this.errorsByFile, [fileId]: problems }
    },

    scheduleCheck(fileId) {
      if (checkTimers[fileId]) clearTimeout(checkTimers[fileId])
      checkTimers[fileId] = setTimeout(() => {
        delete checkTimers[fileId]
        this.runCheck(fileId)
      }, 300)
    },

    loadSyntaxColors() {
      try {
        const saved = localStorage.getItem('cnc-syntax-colors')
        if (saved) this.syntaxColors = { ...this.syntaxColors, ...JSON.parse(saved) }
        const mono = localStorage.getItem('cnc-monochrome')
        if (mono != null) this.monochrome = JSON.parse(mono)
        const monoEnabled = localStorage.getItem('cnc-mono-enabled')
        if (monoEnabled) this.monoEnabled = JSON.parse(monoEnabled)
      } catch {}
    }
  }
})
