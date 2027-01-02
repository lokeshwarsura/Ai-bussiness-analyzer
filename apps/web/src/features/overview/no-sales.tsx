import { TracedDrawing } from '../../components/brand'
import { NoData } from '../../components/no-data'

/** Shown by every screen about sales while a company has none to count. */
export function NoSales({ title }: { title: string }) {
  return (
    <NoData dataset="sales" name="sales" title={title}>
      <p>
        Export your sales from your shop, billing or accounting system as Excel or CSV, with one row
        for each line of an order. We check the file and show you what it contains before anything
        is imported.
      </p>
    </NoData>
  )
}

/** The same on the Overview, which is the first screen of a new company. */
export function FirstSales() {
  return (
    <NoData
      dataset="sales"
      name="sales"
      title="Add your sales to see your figures"
      beside={<TracedDrawing />}
    >
      <ol className="steps" aria-label="How it works">
        <li>
          <strong>Export your sales</strong> from your shop, billing or accounting system, as Excel
          or CSV, with one row for each line of an order.
        </li>
        <li>
          <strong>We show you what the file contains</strong> and what we took each column for.
          Nothing is imported yet.
        </li>
        <li>
          <strong>You confirm, and your figures appear here.</strong> Press any of them to see the
          rows of your file behind it.
        </li>
      </ol>
    </NoData>
  )
}
