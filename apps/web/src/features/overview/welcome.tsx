import { useMutation, useQueryClient } from '@tanstack/react-query'
import { RefreshCw } from 'lucide-react'
import { Link } from 'react-router'
import { companyPath, useCompany } from '../../app/company'
import { Button } from '../../components/basics'
import type { Schemas } from '../../lib/api'
import { longDay, moment, plural } from '../../lib/format'

function greeting(now: Date) {
  const hour = now.getHours()
  return hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'
}

const today = (now: Date) =>
  now.toLocaleDateString('en-GB', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })

/** Which files the figures come from, until when, and when they were worked out. */
export function Welcome({ summary }: { summary: Schemas['Summary'] }) {
  const company = useCompany()
  const queries = useQueryClient()
  const refresh = useMutation({
    mutationFn: () =>
      Promise.all(
        ['metrics', 'uploads'].map((kind) =>
          queries.invalidateQueries({ queryKey: [kind, company.id] }),
        ),
      ),
  })
  const origin = summary.figures[0]?.provenance
  const files = origin?.uploads ?? []
  const now = new Date()
  return (
    <>
      <p>
        {greeting(now)}. {today(now)}.
      </p>
      {origin && summary.data && (
        <p className="welcome-from">
          <span>
            Figures from{' '}
            <Link to={companyPath(company, '/data')}>
              {files.length === 1 ? files[0]!.filename : plural(files.length, 'file', 'files')}
            </Link>{' '}
            up to {longDay(summary.data.end)}, worked out {moment(origin.calculated_at)}.
          </span>
          <Button look="quiet" busy={refresh.isPending} onClick={() => refresh.mutate()}>
            <RefreshCw size={15} aria-hidden="true" />
            Refresh
          </Button>
          <span role="status">{refresh.isSuccess && 'Up to date'}</span>
        </p>
      )}
    </>
  )
}
