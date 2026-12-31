import { useQuery } from '@tanstack/react-query'
import { createBrowserRouter, Link, Navigate } from 'react-router'
import { Empty, ErrorBox, Loading } from '../components/basics'
import { companyPath, meQuery } from './company'
import { Crashed, screen } from './screen'
import { RequireSession } from './session'
import { Shell } from './shell'

/** Straight to the company when there is only one to choose from. */
function Home() {
  const me = useQuery(meQuery)
  if (me.isPending) return <Loading label="Opening your company" />
  if (me.isError) {
    return (
      <main className="alone">
        <ErrorBox error={me.error} retry={() => void me.refetch()} />
      </main>
    )
  }
  const { companies, invitations } = me.data
  const only = companies.length === 1 && invitations.length === 0 ? companies[0] : undefined
  return <Navigate to={only ? companyPath(only) : '/companies'} replace />
}

function NotFound() {
  return (
    <main className="alone">
      <Empty title="There is no page here">
        <p>The address may have a mistake in it.</p>
        <Link className="button button-main" to="/">
          Go to the start
        </Link>
      </Empty>
    </main>
  )
}

const signIn = () => import('../features/sign-in/pages')

export const routes = [
  {
    errorElement: <Crashed />,
    hydrateFallbackElement: <Loading label="Opening the page" />,
    children: [
      { path: '/sign-in', lazy: screen(signIn, 'SignIn') },
      { path: '/sign-up', lazy: screen(signIn, 'SignUp') },
      { path: '/forgot-password', lazy: screen(signIn, 'ForgotPassword') },
      { path: '/new-password', lazy: screen(signIn, 'NewPassword') },
      { path: '/confirmed', lazy: screen(signIn, 'Confirmed') },
      {
        element: <RequireSession />,
        children: [
          { path: '/', element: <Home /> },
          {
            path: '/companies',
            lazy: screen(() => import('../features/companies/companies'), 'Companies'),
          },
          {
            path: '/c/:companyId',
            element: <Shell />,
            children: [
              {
                index: true,
                lazy: screen(() => import('../features/overview/overview'), 'Overview'),
              },
              { path: 'sales', lazy: screen(() => import('../features/sales/sales'), 'Sales') },
              {
                path: 'sales/order',
                lazy: screen(() => import('../features/sales/order'), 'OrderPage'),
              },
              {
                path: 'customers',
                lazy: screen(() => import('../features/customers/customers'), 'Customers'),
              },
              {
                path: 'customers/customer',
                lazy: screen(() => import('../features/customers/customer'), 'CustomerPage'),
              },
              {
                path: 'products',
                lazy: screen(() => import('../features/products/products'), 'Products'),
              },
              {
                path: 'forecast',
                lazy: screen(() => import('../features/forecast/forecast'), 'Forecast'),
              },
              {
                path: 'marketing',
                lazy: screen(() => import('../features/marketing/marketing'), 'Marketing'),
              },
              {
                path: 'actions',
                lazy: screen(() => import('../features/actions/actions'), 'Actions'),
              },
              {
                path: 'assistant',
                lazy: screen(() => import('../features/assistant/assistant'), 'Assistant'),
              },
              {
                path: 'reports',
                lazy: screen(() => import('../features/reports/reports'), 'Reports'),
              },
              { path: 'data', lazy: screen(() => import('../features/data/data'), 'Data') },
              {
                path: 'data/new',
                lazy: screen(() => import('../features/data/new-upload'), 'NewUpload'),
              },
              {
                path: 'data/uploads/:uploadId',
                lazy: screen(() => import('../features/data/upload'), 'UploadPage'),
              },
              {
                path: 'settings',
                lazy: screen(() => import('../features/settings/settings'), 'SettingsPage'),
              },
            ],
          },
        ],
      },
      { path: '*', element: <NotFound /> },
    ],
  },
]

export const router = createBrowserRouter(routes)
