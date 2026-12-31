import { useQuery } from '@tanstack/react-query'
import { createBrowserRouter, Link, Navigate, useRouteError } from 'react-router'
import { Empty, ErrorBox, Loading } from '../components/basics'
import { Actions } from '../features/actions/actions'
import { Assistant } from '../features/assistant/assistant'
import { Companies } from '../features/companies/companies'
import { CustomerPage } from '../features/customers/customer'
import { Customers } from '../features/customers/customers'
import { Data } from '../features/data/data'
import { NewUpload } from '../features/data/new-upload'
import { UploadPage } from '../features/data/upload'
import { Forecast } from '../features/forecast/forecast'
import { Marketing } from '../features/marketing/marketing'
import { Overview } from '../features/overview/overview'
import { Products } from '../features/products/products'
import { Reports } from '../features/reports/reports'
import { OrderPage } from '../features/sales/order'
import { Sales } from '../features/sales/sales'
import { SettingsPage } from '../features/settings/settings'
import { Confirmed, ForgotPassword, NewPassword, SignIn, SignUp } from '../features/sign-in/pages'
import { companyPath, meQuery } from './company'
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

function Crashed() {
  const error = useRouteError()
  console.error(error)
  return (
    <main className="alone">
      <Empty title="This screen stopped working">
        <p>Your data is safe. Reload the page to try again.</p>
        <a className="button button-main" href={window.location.href}>
          Reload
        </a>
      </Empty>
    </main>
  )
}

export const routes = [
  {
    errorElement: <Crashed />,
    children: [
      { path: '/sign-in', element: <SignIn /> },
      { path: '/sign-up', element: <SignUp /> },
      { path: '/forgot-password', element: <ForgotPassword /> },
      { path: '/new-password', element: <NewPassword /> },
      { path: '/confirmed', element: <Confirmed /> },
      {
        element: <RequireSession />,
        children: [
          { path: '/', element: <Home /> },
          { path: '/companies', element: <Companies /> },
          {
            path: '/c/:companyId',
            element: <Shell />,
            children: [
              { index: true, element: <Overview /> },
              { path: 'sales', element: <Sales /> },
              { path: 'sales/order', element: <OrderPage /> },
              { path: 'customers', element: <Customers /> },
              { path: 'customers/customer', element: <CustomerPage /> },
              { path: 'products', element: <Products /> },
              { path: 'forecast', element: <Forecast /> },
              { path: 'marketing', element: <Marketing /> },
              { path: 'actions', element: <Actions /> },
              { path: 'assistant', element: <Assistant /> },
              { path: 'reports', element: <Reports /> },
              { path: 'data', element: <Data /> },
              { path: 'data/new', element: <NewUpload /> },
              { path: 'data/uploads/:uploadId', element: <UploadPage /> },
              { path: 'settings', element: <SettingsPage /> },
            ],
          },
        ],
      },
      { path: '*', element: <NotFound /> },
    ],
  },
]

export const router = createBrowserRouter(routes)
