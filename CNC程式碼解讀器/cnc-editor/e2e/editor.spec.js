import { test, expect } from '@playwright/test'

const FILE_A = '%\nO1000\nN1(T1)\nT1M6\nG0X0Y0\nG1X50Y0F100\nM30\n%'
const FILE_B = '%\nO2000\nN2(T2)\nT2M6\nG0X0Y0\nG1X0Y50F100\nM30\n%'
const FILE_C = '%\nO3000\nN3(T3)\nT3M6\nG0X0Y0\nG1X50Y50F100\nM30\n%'
const FILE_BAD = 'N1(FM-125\nT1M6\nM30\n'

function fileData(files) {
  return files.map(f => ({ name: f.name, text: f.text ?? '' }))
}

async function dragOver(page, files) {
  await page.evaluate((files) => {
    const dt = new DataTransfer()
    for (const f of files) dt.items.add(new File([f.text], f.name, { type: 'text/plain' }))
    const target = document.querySelector('.app-layout')
    target.dispatchEvent(new DragEvent('dragenter', { bubbles: true, cancelable: true, dataTransfer: dt }))
    target.dispatchEvent(new DragEvent('dragover', { bubbles: true, cancelable: true, dataTransfer: dt }))
  }, fileData(files))
}

async function dropFiles(page, files) {
  await page.evaluate((files) => {
    const dt = new DataTransfer()
    for (const f of files) dt.items.add(new File([f.text], f.name, { type: 'text/plain' }))
    const target = document.querySelector('.app-layout')
    target.dispatchEvent(new DragEvent('dragenter', { bubbles: true, cancelable: true, dataTransfer: dt }))
    target.dispatchEvent(new DragEvent('dragover', { bubbles: true, cancelable: true, dataTransfer: dt }))
    target.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt }))
  }, fileData(files))
}

const threeFiles = [
  { name: 'A.NC', text: FILE_A },
  { name: 'B.NC', text: FILE_B },
  { name: 'C.NC', text: FILE_C }
]

test('拖入多檔時顯示提示，放開後一次開啟 3 個分頁', async ({ page }) => {
  await page.goto('/')
  await dragOver(page, threeFiles)
  await expect(page.locator('.drop-overlay')).toBeVisible()
  await expect(page.locator('.drop-box')).toContainText('可一次拖入多個檔案')

  await dropFiles(page, threeFiles)
  await expect(page.locator('.drop-overlay')).toHaveCount(0)
  await expect(page.locator('.tab')).toHaveCount(3)
  await expect(page.locator('.tab-name')).toHaveText(['A.NC', 'B.NC', 'C.NC'])
  await expect(page.locator('.tabs-count')).toContainText('共 3 檔')
  await expect(page.locator('.editor-panel .file-name').first()).toHaveText('C.NC')
})

test('分頁切換與關閉', async ({ page }) => {
  await page.goto('/')
  await dropFiles(page, threeFiles)
  await expect(page.locator('.cm-editor')).toHaveCount(1)

  await page.locator('.tab', { hasText: 'A.NC' }).click()
  await expect(page.locator('.editor-panel .file-name').first()).toHaveText('A.NC')

  await page.locator('.tab', { hasText: 'B.NC' }).locator('.tab-close').click()
  await expect(page.locator('.tab')).toHaveCount(2)
  await expect(page.locator('.tab-name')).toHaveText(['A.NC', 'C.NC'])

  await page.locator('.tab', { hasText: 'A.NC' }).locator('.tab-close').click()
  await page.locator('.tab', { hasText: 'C.NC' }).locator('.tab-close').click()
  await expect(page.locator('.tab')).toHaveCount(0)
  await expect(page.locator('.no-file')).toBeVisible()
})

test('並排 2 格、關閉一格、再按並排仍正確顯示', async ({ page }) => {
  await page.goto('/')
  await dropFiles(page, threeFiles)

  await page.locator('.split-menu-wrap > button').click()
  await page.locator('.split-menu-item', { hasText: '2 格' }).click()
  await expect(page.locator('.split-col')).toHaveCount(2)
  await expect(page.locator('.split-col .editor-panel')).toHaveCount(2)
  await expect(page.locator('.split-col .file-name')).toHaveText(['A.NC', 'B.NC'])

  await page.locator('.split-col').first().locator('.slot-btn[title="關閉此格"]').click()
  await expect(page.locator('.split-col').first().locator('.empty-slot')).toBeVisible()

  await page.locator('.split-menu-wrap > button').click()
  await page.locator('.split-menu-item', { hasText: '2 格' }).click()
  await expect(page.locator('.empty-slot')).toHaveCount(0)
  await expect(page.locator('.split-col .editor-panel')).toHaveCount(2)
  await expect(page.locator('.split-col .file-name')).toHaveText(['A.NC', 'B.NC'])
})

test('並排 3 格與關閉並排', async ({ page }) => {
  await page.goto('/')
  await dropFiles(page, threeFiles)

  await page.locator('.split-menu-wrap > button').click()
  await page.locator('.split-menu-item', { hasText: '3 格' }).click()
  await expect(page.locator('.split-col')).toHaveCount(3)
  await expect(page.locator('.split-col .file-name')).toHaveText(['A.NC', 'B.NC', 'C.NC'])
  await expect(page.locator('.split-col .cm-editor')).toHaveCount(3)

  await page.locator('.split-menu-wrap > button').click()
  await page.locator('.split-menu-item', { hasText: '關閉並排' }).click()
  await expect(page.locator('.split-col')).toHaveCount(0)
  await expect(page.locator('.tab')).toHaveCount(3)
  await expect(page.locator('.cm-editor')).toHaveCount(1)
})

test('並排時關閉一格可用選單換成其他程式', async ({ page }) => {
  await page.goto('/')
  await dropFiles(page, threeFiles)

  await page.locator('.split-menu-wrap > button').click()
  await page.locator('.split-menu-item', { hasText: '2 格' }).click()
  await page.locator('.split-col').first().locator('.slot-btn[title="替換程式"]').click()
  await expect(page.locator('.slot-dropdown')).toBeVisible()
  await page.locator('.slot-option', { hasText: 'C.NC' }).click()
  await expect(page.locator('.slot-dropdown')).toHaveCount(0)
  await expect(page.locator('.split-col .file-name')).toHaveText(['C.NC', 'B.NC'])
})

test('拖入錯誤程式時錯誤清單與錯誤數量出現', async ({ page }) => {
  await page.goto('/')
  await dropFiles(page, [{ name: 'BAD.NC', text: FILE_BAD }])
  await expect(page.locator('.nav-item', { hasText: '錯誤' })).not.toHaveText('錯誤 0')
  await page.locator('.nav-item', { hasText: '錯誤' }).click()
  await expect(page.locator('.error-item').first()).toBeVisible()
})

test('同一行重複 Z 座標顯示重複座標錯誤，不顯示缺數字', async ({ page }) => {
  await page.goto('/')
  const badZ = '%\nO1000\nN1(T1)\nT1M6\nG43Z50.H1S350M3\nG0Z10.Z20.\nM30\n%'
  await dropFiles(page, [{ name: 'DUPZ.NC', text: badZ }])
  await page.locator('.nav-item', { hasText: '錯誤' }).click()
  await expect(page.locator('.error-item', { hasText: '同一行重複座標 Z' })).toBeVisible()
  await expect(page.locator('.error-item', { hasText: '座標值' })).toHaveCount(0)
})
