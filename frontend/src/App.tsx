import { AuthGate } from './easyschool/account/AuthGate'
import EasySchoolApp from './easyschool/EasySchoolApp'

export default function App() {
  return <AuthGate>{(me, logout) => <EasySchoolApp me={me} onLogout={logout} />}</AuthGate>
}
