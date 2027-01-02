import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import type { UseQueryResult } from '@tanstack/react-query'
import { Gauge, UserMinus, Users, Wallet } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { useCompany } from '../../app/company'
import { CompanyWorking } from '../../components/analysis'
import { Button } from '../../components/basics'
import { FigureView, withoutEarlier } from '../../components/working'
import { analyses } from '../../lib/analyses'
import type { Figure, Schemas } from '../../lib/api'
import { customers } from '../../lib/customers'
import { percent } from '../../lib/format'
import { keepPeriod, ordersIn } from '../../lib/scope'
import type { Scope } from '../../lib/scope'

type Props = { scope: Scope; summary: Schemas['Summary']; old: boolean }

/** Four figures about the company. Two of them follow the chosen sales, and the other
 * two say that they do not. */
export function KeyFigures({ scope, summary, old }: Props) {
  const company = useCompany()
  const people = useQuery(customers.summary(company.id, scope.period))
  const churn = useQuery(customers.churn(company.id))
  const revenue = summary.figures.find((figure) => figure.key === 'revenue')
  const customer = people.data?.figures.find((figure) => figure.key === 'customers')
  const left = churn.data?.figures.find((figure) => figure.key === 'churn')
  const some = Object.keys(scope.filters).length > 0
  const all = some && <p className="figure-note">For all sales</p>
  return (
    <section className="kpis" aria-label="Key figures">
      <Card look="blue" icon={Users} query={people}>
        {customer && (
          <CompanyWorking orders={(period) => ordersIn(period)}>
            <FigureView figure={customer} said={revenue && withoutEarlier(revenue)}>
              {all}
            </FigureView>
          </CompanyWorking>
        )}
      </Card>
      <Card look="cyan" icon={Wallet} old={old}>
        {revenue && (
          <CompanyWorking orders={() => `/sales${keepPeriod(scope.params, scope.filters)}#orders`}>
            <FigureView figure={revenue} />
          </CompanyWorking>
        )}
      </Card>
      <Card look="pink" icon={UserMinus} query={churn}>
        {left && (
          <CompanyWorking>
            <FigureView figure={left}>{left.value !== null && all}</FigureView>
          </CompanyWorking>
        )}
      </Card>
      <ModelCard />
    </section>
  )
}

type CardProps = {
  look: 'blue' | 'cyan' | 'pink' | 'purple'
  icon: LucideIcon
  query?: Pick<UseQueryResult, 'isPending' | 'isError' | 'isPlaceholderData' | 'refetch'>
  old?: boolean
  children: ReactNode
}

function Card({ look, icon: Icon, query, old, children }: CardProps) {
  return (
    <div className={`panel kpi kpi-${look}${old || query?.isPlaceholderData ? ' old' : ''}`}>
      <span className="kpi-icon" aria-hidden="true">
        <Icon size={18} />
      </span>
      {query?.isPending && (
        <div className="figure figure-loading" role="status">
          <span className="visually-hidden">Loading</span>
          <span className="loading-line" aria-hidden="true" />
          <span className="loading-line" aria-hidden="true" />
        </div>
      )}
      {query?.isError && (
        <div className="figure" role="alert">
          <p>This figure did not load.</p>
          <Button onClick={() => void query.refetch()}>Try again</Button>
        </div>
      )}
      {children}
    </div>
  )
}

type Shown = { value: string | null; means?: string; model?: string }

/** How well a model did in its test, which is a measure of its own for each. */
function ModelCard() {
  const company = useCompany()
  const forecast = useQuery(analyses.forecast(company.id))
  const noForecast = forecast.isSuccess && !forecast.data.test
  const risk = useQuery({
    ...analyses.churnRisk(company.id, { limit: 1, offset: 0 }),
    enabled: noForecast,
  })
  const noRisk = risk.isSuccess && !risk.data.test
  const reviews = useQuery({ ...analyses.reviews(company.id), enabled: noForecast && noRisk })
  const last = !noForecast ? forecast : !noRisk ? risk : reviews

  const share = (part: number, whole: number) => (part / whole).toFixed(6)
  let shown: Shown = { value: null }
  let origin = forecast.data
  if (forecast.data?.test) {
    const { error, simple_error, methods } = forecast.data.test
    const name = methods.find((method) => method.key === forecast.data.method)?.name
    shown = {
      value: error,
      means: 'Average error of the sales forecast',
      model: forecast.data.better
        ? `${name}. The best simple rule: ${percent(simple_error)}`
        : `${name}, a simple rule. No other method was clearly better`,
    }
  } else if (risk.data?.test) {
    const { picked, found, cancelled, subscribers } = risk.data.test
    origin = { ...forecast.data!, provenance: risk.data.provenance }
    shown = {
      value: share(found, picked),
      means: 'Of those it picked, the share that cancelled',
      model: `Cancellation risk. At random: ${percent(share(cancelled, subscribers))}`,
    }
  } else if (reviews.data && reviews.data.compared > 0) {
    origin = { ...forecast.data!, provenance: reviews.data.provenance }
    shown = {
      value: share(reviews.data.agreed, reviews.data.compared),
      means: 'Agreement with the stars people gave',
      model: 'Mood of reviews, read from their words',
    }
  }
  const figure: Figure | undefined = origin && {
    key: 'model',
    label: 'Model performance',
    unit: 'ratio',
    currency: null,
    value: shown.value,
    reason: shown.value === null ? origin.reason : null,
    needs_upload: null,
    coverage: null,
    coverage_of: 'revenue',
    provenance: origin.provenance,
    comparisons: [],
  }
  return (
    <Card look="purple" icon={Gauge} query={last}>
      {last.isSuccess && figure && (
        <CompanyWorking>
          <FigureView figure={figure}>
            {shown.means && <p className="figure-note">{shown.means}</p>}
            {shown.model && <p className="figure-note">{shown.model}</p>}
          </FigureView>
        </CompanyWorking>
      )}
    </Card>
  )
}
