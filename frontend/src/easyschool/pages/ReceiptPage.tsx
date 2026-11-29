import { Empty, PageTitle } from '../components/common'
import type { Receipt } from '../api/types'

export function ReceiptView({ receipt, demo }: { receipt: Receipt; demo: boolean }) {
  return (
    <>
      <PageTitle eyebrow="THE HASSLE RECEIPT" title="Less admin. More actual life">
        A transparent look at the effort EasySchool can remove. Every number tells you how it was
        obtained.
      </PageTitle>
      <div className="r-receipt-hero">
        <div className="r-easyschool-art" aria-hidden="true">
          <i />
          <i />
          <i />
          <span />
        </div>
        <div>
          <span className="r-eyebrow">ONE PERSON · ONE SYNC · ONE CLEAR PLAN</span>
          <h2>
            Close the tabs.
            <br />
            Keep the overview.
          </h2>
          <p>
            {demo
              ? 'These numbers are a synthetic example, not a measured result. The team will replace them with timed demo evidence.'
              : 'Measured, estimated and simulated values are labelled separately. A sync does not replace your review of uncertain information.'}
          </p>
        </div>
      </div>
      <div className="r-receipt-grid">
        {receipt.items.map((item, index) => (
          <article className="r-receipt-item" key={item.label + index}>
            <span
              className={
                'r-badge ' +
                (item.kind === 'measured' ? 'r-green' : item.kind === 'estimated' ? 'r-amber' : '')
              }
            >
              {item.kind}
            </span>
            <strong>
              {item.value.toLocaleString('en-GB')}
              <span>{item.unit}</span>
            </strong>
            <p>{item.label}</p>
          </article>
        ))}
      </div>
      {!receipt.items.length && (
        <Empty icon="receipt" title="The receipt is not ready yet">
          Measured results will appear when the backend provides them.
        </Empty>
      )}
    </>
  )
}
