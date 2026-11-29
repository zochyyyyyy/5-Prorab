import { Icon, type IconName } from '../components/Icon'

export function Empty({
  icon = 'book',
  title,
  children,
}: {
  icon?: IconName
  title: string
  children?: React.ReactNode
}) {
  return (
    <div className="r-empty">
      <span className="r-empty-icon">
        <Icon name={icon} size={25} />
      </span>
      <h3>{title}</h3>
      {children && <p>{children}</p>}
    </div>
  )
}
export function PageTitle({
  eyebrow,
  title,
  children,
}: {
  eyebrow: string
  title: string
  children: React.ReactNode
}) {
  return (
    <div className="r-page-title">
      <div className="r-eyebrow">{eyebrow}</div>
      <h1>
        {title}
        <span>.</span>
      </h1>
      <p>{children}</p>
    </div>
  )
}
