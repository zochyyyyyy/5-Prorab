import { AuthGate } from './easyschool/Auth'
import EasySchoolApp from './easyschool/EasySchoolApp'

export default function App() {
  return <AuthGate>{(me, logout) => <EasySchoolApp me={me} onLogout={logout} />}</AuthGate>
}
