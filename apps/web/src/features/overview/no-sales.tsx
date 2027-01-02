import { NoData } from '../../components/no-data'

/** Shown by every screen about sales while a company has none to count. */
export function NoSales() {
  return (
    <NoData dataset="sales" name="sales" title="Add your sales to see your figures">
      Export your sales from your shop, billing or accounting system as Excel or CSV, with one row
      for each line of an order. We check the file and show you what it contains before anything is
      imported.
    </NoData>
  )
}
