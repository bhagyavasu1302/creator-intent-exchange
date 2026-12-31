const fs = require('node:fs')
const path = require('node:path')
const pptxgen = require('pptxgenjs')

const deck = new pptxgen()
deck.layout = 'LAYOUT_WIDE'
deck.title = 'Intent Exchange'
deck.subject = 'Investor briefing'
deck.author = 'bhagyavasu1302'
deck.lang = 'en-IN'

const source = fs.readFileSync(path.join(__dirname, 'pitch.md'), 'utf8')
  .replace(/^\uFEFF?---\r?\n[\s\S]*?\r?\n---\r?\n/, '')
const slides = source.trim().split(/\r?\n---\r?\n/)
const palettes = {
  paper: { background: 'F6F4EC', text: '172D25', accent: '275E49', rule: 'B6C6B5', header: 'E3EACB' },
  accent: { background: 'DBE9B6', text: '163528', accent: '275E49', rule: '9EB286', header: 'EDF2D3' },
  dark: { background: '122C23', text: 'F6F4EC', accent: 'D5E89B', rule: '426455', header: '244638' },
}

function richText(line, color) {
  return line.split(/(\*\*.+?\*\*)/).filter(Boolean).map(part =>
    part.startsWith('**')
      ? { text: part.slice(2, -2), options: { bold: true, color } }
      : { text: part },
  )
}

function writeBlock(slide, content, y, options) {
  const width = options.w ?? 10.8
  slide.addText(content, {
    x: 1.02,
    y,
    w: width,
    h: options.h,
    fontFace: 'Segoe UI',
    margin: 0,
    valign: 'mid',
    color: options.color,
    fontSize: options.fontSize,
    bold: options.bold,
    breakLine: false,
  })
}

function render(sourceSlide, index) {
  const design = sourceSlide.match(/<!-- _class: (.*?) -->/)?.[1] ?? ''
  const isCover = design.includes('cover')
  const palette = palettes[design.includes('dark') ? 'dark' : design.includes('accent') ? 'accent' : 'paper']
  const slide = deck.addSlide()
  slide.background = { color: palette.background }
  const body = sourceSlide.replace(/<!--[\s\S]*?-->/g, '').trim()
  let cursor = isCover ? 2.2 : 0.82

  for (const block of body.split(/\r?\n\s*\r?\n/)) {
    if (block.startsWith('|')) {
      const rows = block.split(/\r?\n/).filter(line => !/^\|[ :|\-]+\|$/.test(line))
      const cells = rows.map((row, rowIndex) => row.slice(1, -1).split('|').map((value, column) => ({
        text: value.trim().replaceAll('**', ''),
        options: {
          color: palette.text,
          bold: rowIndex === 0 || value.includes('**'),
          fill: { color: rowIndex === 0 ? palette.header : palette.background },
          align: column === 1 ? 'right' : 'left',
        },
      })))
      slide.addTable(cells, {
        x: 1.02, y: cursor, w: 10.8, colW: [7.3, 3.5], rowH: 0.43, fontFace: 'Segoe UI',
        fontSize: 17, margin: [4, 9, 4, 9], border: { type: 'solid', pt: 0.6, color: palette.rule },
        autoPage: false,
      })
      cursor += cells.length * 0.43 + 0.22
      continue
    }
    const heading = /^(#{1,3})\s+(.*)$/.exec(block)
    if (heading) {
      const size = [0, 55, 41, 29][heading[1].length]
      const height = heading[1].length === 3 ? 0.48 : 0.84
      writeBlock(slide, heading[2], cursor, { h: height, fontSize: size, color: palette.text, bold: true })
      cursor += height + 0.28
      continue
    }
    const prose = block.replace(/^> /, '').replace(/\r?\n/g, ' ')
    const footnote = /^(Illustrative (trip|Goa|model)|These assumptions)/.test(prose)
    const fontSize = footnote ? 15 : block.startsWith('>') ? 24 : 23
    const charsPerLine = footnote ? 120 : 84
    const height = Math.ceil(prose.replaceAll('**', '').length / charsPerLine) * (footnote ? 0.3 : 0.39) + 0.1
    writeBlock(slide, richText(prose, palette.accent), cursor, { h: height, fontSize, color: palette.text })
    cursor += height + 0.19
  }

  if (cursor > 7.05) throw new Error(`Slide ${index + 1} exceeds its layout height`)
  if (index > 0) {
    slide.addText(String(index + 1), {
      x: 12, y: 7.01, w: 0.65, h: 0.23, align: 'right', margin: 0,
      fontFace: 'Segoe UI', color: palette.accent, fontSize: 12,
    })
  }
  if ([3, 4, 7, 8].includes(index)) {
    slide.addNotes('Figures are illustrative. See docs/intent-exchange/business-evaluation.md and unit-economics.csv for assumptions.')
  }
}

slides.forEach(render)
deck.writeFile({ fileName: path.join(__dirname, 'pitch.pptx') }).catch(error => {
  console.error(error.message)
  process.exitCode = 1
})
