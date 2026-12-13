import { useEffect, useState } from 'react'
import EventList from './pages/EventList'
import EventHome from './pages/EventHome'
import TaskTable from './pages/TaskTable'
import Gantt from './pages/Gantt'
import Lifecycle from './pages/Lifecycle'

type Route =
  | { name: 'list' }
  | { name: 'home'; id: string }
  | { name: 'tasks'; id: string }
  | { name: 'gantt'; id: string }
  | { name: 'lifecycle'; id: string }

function parseHash(): Route {
  const h = window.location.hash.replace(/^#/, '') || '/'
  const m = h.match(/^\/events\/([^/]+)(?:\/(tasks|gantt|lifecycle))?/)
  if (m) {
    const name = (m[2] ?? 'home') as Route['name']
    return { name, id: m[1] } as Route
  }
  return { name: 'list' }
}

export default function App() {
  const [route, setRoute] = useState<Route>(parseHash())

  useEffect(() => {
    const onHash = () => setRoute(parseHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const nav = (hash: string) => {
    window.location.hash = hash
  }

  return (
    <>
      <header className="topbar">
        <span className="brand">线下活动管理系统 · EVT-01 活动总览与推进</span>
        <nav>
          <a className={route.name === 'list' ? 'active' : ''} href="#/" data-testid="nav-list">
            活动总表
          </a>
          {route.name !== 'list' && route.id && (
            <>
              <a className={route.name === 'home' ? 'active' : ''} href={`#/events/${route.id}`}>
                单场首页
              </a>
              <a className={route.name === 'tasks' ? 'active' : ''} href={`#/events/${route.id}/tasks`}>
                任务表
              </a>
              <a className={route.name === 'gantt' ? 'active' : ''} href={`#/events/${route.id}/gantt`}>
                甘特图
              </a>
              <a className={route.name === 'lifecycle' ? 'active' : ''} href={`#/events/${route.id}/lifecycle`}>
                阶段与归档
              </a>
            </>
          )}
        </nav>
      </header>
      <main>
        {route.name === 'list' && <EventList nav={nav} />}
        {route.name === 'home' && <EventHome id={route.id} nav={nav} />}
        {route.name === 'tasks' && <TaskTable id={route.id} nav={nav} />}
        {route.name === 'gantt' && <Gantt id={route.id} nav={nav} />}
        {route.name === 'lifecycle' && <Lifecycle id={route.id} nav={nav} />}
      </main>
    </>
  )
}
