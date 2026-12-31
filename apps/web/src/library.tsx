import { useQuery } from '@tanstack/react-query'
import { ArrowUpRight, Download } from 'lucide-react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Link, useSearchParams } from 'react-router'
import { Page, Result } from './components'

const docsFolder = 'docs/intent-exchange/'
const assets = `${import.meta.env.BASE_URL}library-files/`
const resources = [
  { id: 'setup', title: 'Setup guide', file: 'README.md', type: 'markdown' },
  { id: 'prototype', title: 'Interactive prototype', file: 'prototype/index.html', type: 'prototype' },
  { id: 'prd', title: 'Product requirements', file: `${docsFolder}prd.md`, type: 'markdown' },
  { id: 'business', title: 'Business evaluation', file: `${docsFolder}business-evaluation.md`, type: 'markdown' },
  { id: 'economics', title: 'Unit economics', file: `${docsFolder}unit-economics.csv`, type: 'csv' },
  { id: 'deck', title: 'Investor deck', file: `${docsFolder}deck/pitch.pdf`, type: 'pdf' },
] as const

function Document({ url }: { url: string }) {
  const query = useQuery({
    queryKey: ['project-document', url],
    queryFn: async ({ signal }) => {
      const response = await fetch(url, { signal })
      if (!response.ok || response.headers.get('content-type')?.includes('text/html')) {
        throw new Error('This document could not be loaded.')
      }
      return response.text()
    },
  })
  return <Result query={query}>{source => <article className="library-document panel">
    <Markdown remarkPlugins={[remarkGfm]} components={{
      a: ({ href, children }) => {
        const target = href && !href.startsWith('#')
          ? new URL(href, new URL(url, window.location.origin)).href
          : href
        return <a href={target}>{children}</a>
      },
    }}>{source}</Markdown>
  </article>}</Result>
}

function DownloadFile({ file, label }: { file: string; label: string }) {
  return <a className="button secondary" href={assets + file} download><Download size={16} />{label}</a>
}

export default function Library() {
  const [search] = useSearchParams()
  const active = resources.find(item => item.id === search.get('view')) ?? resources[0]
  const url = assets + active.file

  return <Page label="PROJECT" title="Project library" description="Setup instructions, a practice workspace, product documents, and downloadable investor materials.">
    <nav className="library-navigation" aria-label="Project resources">
      {resources.map(item => <Link
        key={item.id}
        to={`/library?view=${item.id}`}
        className={`button ${active.id === item.id ? 'primary' : 'secondary'}`}
        aria-current={active.id === item.id ? 'page' : undefined}
      >{item.title}</Link>)}
    </nav>

    {active.type === 'markdown' && <>
      <div className="library-actions"><DownloadFile file={active.file} label="Download Markdown" /></div>
      <Document url={url} />
    </>}
    {active.type === 'prototype' && <>
      <div className="library-actions">
        <a className="button secondary" href={url} target="_blank" rel="noreferrer">Open prototype in a new tab <ArrowUpRight size={16} /></a>
      </div>
      <iframe className="library-frame" src={url} title="Interactive Intent Exchange prototype" />
    </>}
    {active.type === 'csv' && <article className="panel library-document">
      <h2>Unit economics model</h2>
      <p>The editable spreadsheet covers downside, base, and upside scenarios. Change assumptions such as the join rate, order value, or reward split to recalculate contribution and break-even.</p>
      <div className="library-actions">
        <DownloadFile file={active.file} label="Download unit economics CSV" />
        <Link className="button secondary" to="/library?view=business">Read the business evaluation</Link>
      </div>
    </article>}
    {active.type === 'pdf' && <>
      <div className="library-actions">
        <DownloadFile file={active.file} label="Download PDF" />
        <DownloadFile file={`${docsFolder}deck/pitch.pptx`} label="Download PowerPoint" />
        <DownloadFile file={`${docsFolder}deck/pitch.md`} label="Download Marp source" />
      </div>
      <iframe className="library-frame" src={url} title="Intent Exchange investor deck PDF" />
    </>}
  </Page>
}
