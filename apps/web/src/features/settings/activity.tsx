import { useQuery } from '@tanstack/react-query'
import { ROLES, useCompany } from '../../app/company'
import { ErrorBox, Loading, Panel } from '../../components/basics'
import { api, call } from '../../lib/api'
import type { Role } from '../../lib/api'
import { moment } from '../../lib/format'
import type { Part } from './profile'

const ACTIONS: Record<string, string> = {
  company_created: 'Created the company',
  company_updated: 'Changed the company details',
  member_invited: 'Invited',
  member_joined: 'Joined as',
  invitation_withdrawn: 'Withdrew the invitation for',
  role_changed: 'Changed a role to',
  member_removed: 'Removed a person',
  file_added: 'Added the file',
  file_discarded: 'Discarded the file',
  import_committed: 'Imported',
  import_undone: 'Undid the import of',
  data_exported: 'Exported all data',
  report_made: 'Made a report',
  report_downloaded: 'Downloaded a report as',
  report_deleted: 'Deleted a report',
  assistant_on: 'Turned the assistant on',
  assistant_off: 'Turned the assistant off',
}

const FORMATS: Record<string, string> = { pdf: 'PDF', xlsx: 'Excel' }

function describe(action: string, detail: Record<string, unknown>) {
  const role = ROLES[detail.role as Role]?.name.toLowerCase()
  const about = detail.filename ?? detail.email ?? role ?? FORMATS[String(detail.format)] ?? ''
  return `${ACTIONS[action] ?? action.replaceAll('_', ' ')} ${String(about)}`.trim()
}

export function Activity({ anchor, title }: Part) {
  const company = useCompany()
  const activity = useQuery({
    queryKey: ['activity', company.id],
    queryFn: ({ signal }) =>
      call(
        api.GET('/api/v1/organisations/{organisation_id}/activity', {
          params: { path: { organisation_id: company.id } },
          signal,
        }),
      ),
    staleTime: 0,
  })
  return (
    <Panel title={title} anchor={anchor}>
      {activity.isPending && <Loading shape="rows" />}
      {activity.isError && (
        <ErrorBox error={activity.error} retry={() => void activity.refetch()} />
      )}
      {activity.data && (
        <div className="table-wrap table-tall">
          <table>
            <thead>
              <tr>
                <th scope="col">What happened</th>
                <th scope="col">Who</th>
                <th scope="col">When</th>
              </tr>
            </thead>
            <tbody>
              {activity.data.map((item) => (
                <tr key={item.id}>
                  <td>{describe(item.action, item.detail)}</td>
                  <td>{item.email ?? 'The system'}</td>
                  <td className="date">{moment(item.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}
