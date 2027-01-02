import { Link } from 'react-router'
import { canImport, companyPath } from '../app/company'
import type { Company, Schemas } from '../lib/api'

type Item = Schemas['AttentionItem']

/** Where to do something about it. Nothing for people who may not. */
export function attentionLink(item: Item, company: Company) {
  if (item.action === 'open_product') {
    const product = encodeURIComponent(item.product ?? '')
    return { to: companyPath(company, `/sales?product=${product}`), text: 'See its sales' }
  }
  if (item.action === 'open_data') {
    return { to: companyPath(company, '/data'), text: 'See your files' }
  }
  if (item.action === 'open_upload') {
    return { to: companyPath(company, `/data/uploads/${item.upload}`), text: 'Open the import' }
  }
  if (!canImport(company)) return null
  return { to: companyPath(company, '/data/new?dataset=products'), text: 'Add products' }
}

type Props = { item: Item; company: Company; onClick?: () => void }

export function AttentionLink({ item, company, onClick }: Props) {
  const link = attentionLink(item, company)
  return (
    link && (
      <Link to={link.to} onClick={onClick}>
        {link.text}
      </Link>
    )
  )
}
