import { useQuery } from '@tanstack/react-query'
import { useState, type SubmitEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { CatalogueItemDetails } from '@/components/admin/CatalogueItemDetails'
import { catalogueSearchQuery, catalogueStatusQuery } from '@/lib/queries'

/** Which IKEA snapshot answers are checked against, plus a lookup for checking answers. */
export function CatalogueSection({ gameId, token }: { gameId: string; token: string }) {
  const status = useQuery(catalogueStatusQuery(gameId, token))
  const [text, setText] = useState('')
  const [q, setQ] = useState('')
  const results = useQuery({
    ...catalogueSearchQuery(gameId, token, q),
    enabled: q !== '' && status.data?.loaded === true,
  })

  const submit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    setQ(text.trim())
  }

  if (!status.data) return null
  const { loaded, snapshot_date, products, missing_items } = status.data

  return (
    <section className="space-y-3">
      <h2 className="text-xl">IKEA catalogue</h2>
      <Card>
        <CardContent className="space-y-1">
          {loaded ? (
            <p>
              Snapshot {snapshot_date}: {products.toLocaleString('en-GB')} products
            </p>
          ) : (
            <p>Not loaded. Answers that need it wait for you to decide.</p>
          )}
          {missing_items.length > 0 && (
            <p role="status" className="text-sm">
              Questions point at items the catalogue doesn&apos;t have:{' '}
              {missing_items.join(', ')}
            </p>
          )}
        </CardContent>
      </Card>
      {loaded && (
        <form onSubmit={submit} className="space-y-2">
          <label htmlFor="catalogue-q" className="block font-heading">
            Look up an item
          </label>
          <Input
            id="catalogue-q"
            value={text}
            maxLength={100}
            autoComplete="off"
            enterKeyHint="search"
            placeholder="002.638.50 or billy"
            onChange={(e) => setText(e.target.value)}
          />
          <Button
            type="submit"
            variant="neutral"
            className="w-full"
            disabled={text.trim() === ''}
          >
            Look up
          </Button>
        </form>
      )}
      {results.error && <p role="alert">{results.error.message}</p>}
      {results.data &&
        (results.data.length === 0 ? (
          <p>Nothing matches &ldquo;{q}&rdquo;.</p>
        ) : (
          <Card>
            <CardContent>
              <ul>
                {results.data.map((item) => (
                  <li
                    key={item.item_no}
                    className="border-t-2 border-border py-2 first:border-t-0"
                  >
                    <CatalogueItemDetails item={item} />
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        ))}
    </section>
  )
}
