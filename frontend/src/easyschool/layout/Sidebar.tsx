import { Icon } from '../components/Icon'
import type { Me } from '../api/account'
import { navigation, type View } from './navigation'

interface Props {
  menu: boolean
  view: View
  me: Me | null
  unseen: number
  navigate(view: View): void
  onClose(): void
}

export function Sidebar({ menu, view, me, unseen, navigate, onClose }: Props) {
  return (
    <aside
      className={'r-sidebar ' + (menu ? 'is-open' : '')}
      role={menu ? 'dialog' : undefined}
      aria-modal={menu || undefined}
      aria-label={menu ? 'Navigation' : undefined}
    >
      <button
        className="r-icon-button r-sidebar-close"
        aria-label="Close navigation menu"
        onClick={() => onClose()}
      >
        <Icon name="close" />
      </button>
      <a
        className="r-brand"
        href="#"
        onClick={(event) => {
          event.preventDefault()
          navigate('week')
        }}
        aria-label="EasySchool home"
      >
        <span className="r-brand-symbol">
          <Icon name="easyschool" size={27} />
        </span>
        <span>
          EasySchool<span className="r-brand-dot">.</span>
        </span>
      </a>
      <div className="r-workspace-label">
        <span className="r-avatar">{me ? me.email.slice(0, 2).toUpperCase() : 'JK'}</span>
        <div>
          <strong>{me ? me.email : 'Jana’s workspace'}</strong>
          <small>
            {me
              ? `FEI TUKE · ${me.is_admin ? 'admin' : 'student'}`
              : 'FEI TUKE · synthetic persona'}
          </small>
        </div>
        <Icon name="chevron" size={14} />
      </div>
      <nav aria-label="Main navigation">
        {navigation.map((item) => (
          <button
            className={'r-nav-item ' + (view === item.id ? 'is-active' : '')}
            key={item.id}
            onClick={() => navigate(item.id)}
            aria-current={view === item.id ? 'page' : undefined}
          >
            <Icon name={item.icon} size={19} />
            <span>{item.name}</span>
            {item.id === 'changes' && unseen > 0 && <b>{unseen}</b>}
            {view === item.id && item.id !== 'changes' && <span className="r-nav-current" />}
          </button>
        ))}
      </nav>
      <div className="r-sidebar-bottom">
        <div className="r-sidebar-art" aria-hidden="true">
          <span />
          <span />
          <span />
          <i />
        </div>
        <h3>
          Fewer tabs.
          <br />A little more headspace.
        </h3>
        <p>
          Your sources in one place.
          <br />
          The final say stays with you.
        </p>
        <div className="r-sidebar-foot">
          <span className="r-small-easyschool">
            <Icon name="easyschool" size={15} />
          </span>
          MADE FOR YOUR SCHOOL WEEK
        </div>
      </div>
    </aside>
  )
}
