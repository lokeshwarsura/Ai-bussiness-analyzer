import {
  ChartLine,
  ChartPie,
  Database,
  FileText,
  Gauge,
  LayoutDashboard,
  LifeBuoy,
  Lightbulb,
  ListChecks,
  Megaphone,
  MessageCircleQuestionMark,
  Package,
  PenLine,
  ReceiptText,
  Settings,
  Smile,
  UserMinus,
  Users,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

export type Screen = {
  path: string
  name: string
  icon: LucideIcon
  /** Whether the chosen dates go with somebody who opens it. */
  period: boolean
}

/** The menu, the search and the titles all take their names from here. */
export const GROUPS: { name: string; screens: Screen[] }[] = [
  {
    name: 'Workspace',
    screens: [
      { path: '', name: 'Overview', icon: LayoutDashboard, period: true },
      { path: '/sales', name: 'Sales', icon: ReceiptText, period: true },
      { path: '/customers', name: 'Customer Analytics', icon: Users, period: true },
      { path: '/products', name: 'Products', icon: Package, period: true },
      { path: '/marketing', name: 'Marketing', icon: Megaphone, period: true },
      { path: '/churn', name: 'Churn Prediction', icon: UserMinus, period: true },
      { path: '/forecast', name: 'Sales Forecasting', icon: ChartLine, period: true },
      { path: '/segments', name: 'Customer Segmentation', icon: ChartPie, period: true },
      { path: '/sentiment', name: 'Sentiment Analysis', icon: Smile, period: false },
    ],
  },
  {
    name: 'Intelligence',
    screens: [
      { path: '/insights', name: 'AI Insights', icon: Lightbulb, period: true },
      { path: '/actions', name: 'Business Recommendations', icon: ListChecks, period: true },
      { path: '/assistant', name: 'AI Assistant', icon: MessageCircleQuestionMark, period: false },
      { path: '/drafts', name: 'AI Drafts', icon: PenLine, period: true },
    ],
  },
  {
    name: 'Management',
    screens: [
      { path: '/data', name: 'Dataset Management', icon: Database, period: false },
      { path: '/reports', name: 'Reports', icon: FileText, period: true },
      { path: '/models', name: 'Model Performance', icon: Gauge, period: false },
    ],
  },
  {
    name: 'Preferences',
    screens: [
      { path: '/settings', name: 'Settings', icon: Settings, period: false },
      { path: '/help', name: 'Help & Support', icon: LifeBuoy, period: false },
    ],
  },
]

export const SCREENS = GROUPS.flatMap((group) => group.screens)

export const screenName = (path: string) =>
  SCREENS.find((screen) => screen.path === path)?.name ?? 'Overview'

/** Pages that belong to a screen without being in the menu. */
const BELOW: [string, string][] = [
  ['/sales/order', 'Order'],
  ['/customers/customer', 'Customer'],
  ['/data/new', 'Add a file'],
  ['/data/uploads/', 'Import'],
]

/** The screen at a part of a company's address, and the name of a page below it. */
export function whereIs(rest: string) {
  const path = rest.replace(/\/$/, '')
  const screen =
    SCREENS.find((item) => item.path && (path === item.path || path.startsWith(`${item.path}/`))) ??
    SCREENS[0]!
  return { screen, below: BELOW.find(([start]) => rest.startsWith(start))?.[1] }
}
