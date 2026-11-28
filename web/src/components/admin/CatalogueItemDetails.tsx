import type { CatalogueItem, CatalogueLocation } from '@/lib/api'

const gbp = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP' })

/** "Aisle 07/00" for self-serve, otherwise just the area ("Markethall"). */
function where(loc: CatalogueLocation) {
  if (loc.aisle) return `Aisle ${loc.aisle}${loc.bin ? `/${loc.bin}` : ''}`
  return loc.area ?? '?'
}

function places(item: CatalogueItem) {
  const own = item.locations.map(where)
  const packages = item.packages.flatMap((p) => p.locations.map(where))
  return [...new Set([...own, ...packages])].join(', ') || 'No location'
}

function stock(item: CatalogueItem) {
  if (item.in_range === false) return 'Not sold here'
  if (item.quantity === null) return 'Stock unknown'
  return `${item.quantity} in stock`
}

/** One catalogue item: name, item number, price, stock and where it is in the store. */
export function CatalogueItemDetails({ item }: { item: CatalogueItem }) {
  return (
    <div>
      <p className="font-heading">
        {item.name} <span className="font-base">{item.type}</span>
      </p>
      {item.design && <p className="text-sm">{item.design}</p>}
      <p className="text-sm">
        {item.item_no.replace(/^(\d{3})(\d{3})(\d{2})$/, '$1.$2.$3')} ·{' '}
        {item.price_gbp === null ? 'No price' : gbp.format(item.price_gbp)} ·{' '}
        {stock(item)}
      </p>
      <p className="text-sm">{places(item)}</p>
    </div>
  )
}
