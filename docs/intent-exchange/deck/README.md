# Investor briefing

The Marp source is pitch.md. The PDF is the Marp rendering. The PowerPoint export uses native text and tables derived from the same Markdown, so the presentation remains editable. Its spacing and typography may vary slightly from the PDF.

From the repository root, regenerate the exports with Node.js and Chromium available.

```powershell
npx --yes @marp-team/marp-cli docs/intent-exchange/deck/pitch.md --pdf
npm install --no-save --no-package-lock pptxgenjs
node docs/intent-exchange/deck/export-editable.cjs
```

Goa figures and pilot assumptions are illustrative. The business evaluation and unit economics model provide the supporting inputs.
