import { Link } from 'react-router'
import { isOwner, ROLES, useCompany } from '../../app/company'
import { useSession } from '../../app/session'
import { Panel } from '../../components/basics'
import { CURRENCIES, MONTHS } from '../companies/company-form'

export function Profile({ anchor, title }: Part) {
  const company = useCompany()
  const email = useSession()?.user.email
  const role = ROLES[company.role]
  return (
    <Panel
      title={title}
      anchor={anchor}
      aside={
        <Link className="button" to="/new-password">
          Change password
        </Link>
      }
    >
      <dl className="listing">
        <div>
          <dt>Email</dt>
          <dd>{email}</dd>
        </div>
        <div>
          <dt>Role</dt>
          <dd>
            {role.name}. {role.can}.{' '}
            {!isOwner(company) && 'An owner can change your role and the company details.'}
          </dd>
        </div>
      </dl>
    </Panel>
  )
}

/** For people who cannot change them. */
export function CompanyFacts({ anchor, title }: Part) {
  const { name, currency, timezone, financial_year_start_month } = useCompany()
  const money = CURRENCIES.find(({ code }) => code === currency)
  const facts = [
    { what: 'Name', is: name },
    { what: 'Currency', is: [currency, money?.name].filter(Boolean).join(', ') },
    { what: 'Financial year starts in', is: MONTHS[financial_year_start_month - 1] },
    { what: 'Time zone', is: timezone.replaceAll('_', ' ') },
  ]
  return (
    <Panel title={title} anchor={anchor}>
      <dl className="listing">
        {facts.map(({ what, is }) => (
          <div key={what}>
            <dt>{what}</dt>
            <dd>{is}</dd>
          </div>
        ))}
      </dl>
    </Panel>
  )
}

/** One part of the settings, and where the list beside them leads. */
export type Part = { anchor: string; title: string }
