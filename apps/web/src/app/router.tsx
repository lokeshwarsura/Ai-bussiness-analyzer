import { useQuery } from '@tanstack/react-query'
import { createBrowserRouter, Link, Navigate } from 'react-router'
import { Empty, ErrorBox, Loading } from '../components/basics'
import { PRODUCT } from '../lib/product'
import { companyPath, meQuery } from './company'
import { Crashed, Pages, screen } from './screen'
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
  return (
    <>
      {/* Until the file of that screen is here. */}
      <Loading label="Opening your company" />
      <Navigate to={only ? companyPath(only) : '/companies'} replace />
    </>
  )
}

function NotFound() {
  return (
    <main className="alone">
      <title>{`There is no page here, ${PRODUCT}`}</title>
      <Empty whole title="There is no page here">
        <p>The address may have a mistake in it.</p>
        <Link className="button button-main" to="/">
          Go to the start
        </Link>
      </Empty>
    </main>
  )
}

const signIn = () => import('../features/sign-in/pages')

const inCompany = [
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
  { path: 'churn', lazy: screen(() => import('../features/churn/churn'), 'Churn') },
  {
    path: 'segments',
    lazy: screen(() => import('../features/segments/segments'), 'Segments'),
  },
  {
    path: 'sentiment',
    lazy: screen(() => import('../features/sentiment/sentiment'), 'Sentiment'),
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
    path: 'insights',
    lazy: screen(() => import('../features/insights/insights'), 'InsightsPage'),
  },
  {
    path: 'models',
    lazy: screen(() => import('../features/models/models'), 'Models'),
  },
  { path: 'help', lazy: screen(() => import('../features/help/help'), 'Help') },
  {
    path: 'actions',
    lazy: screen(() => import('../features/actions/actions'), 'Actions'),
  },
  {
    path: 'assistant',
    lazy: screen(() => import('../features/assistant/assistant'), 'Assistant'),
  },
  {
    path: 'drafts',
    lazy: screen(() => import('../features/assistant/drafts'), 'Drafts'),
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
]

export const routes = [
  {
    element: <Pages />,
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
            children: [{ errorElement: <Crashed inside />, children: inCompany }],
          },
        ],
      },
      { path: '*', element: <NotFound /> },
    ],
  },
]

export const router = createBrowserRouter(routes)
