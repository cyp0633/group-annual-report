import { Suspense, lazy, useEffect, type ComponentType } from 'react';
import { MotionConfig } from 'framer-motion';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import { DataProvider } from './contexts/DataContext';
import { useLogin } from './hooks/useLogin';
import Entrance from './pages/Entrance';
import Landing from './pages/Landing';
import SpotlightSearch from './components/SpotlightSearch';

const load = {
  timeline: () => import('./pages/Timeline'),
  report: () => import('./pages/PersonalReport'),
  graph: () => import('./pages/SocialGraph'),
};

const RELOADED = 'reloaded-for-page';

/** Loaded when it is first opened. After an update of the site the old file is gone, and the address opened anew has the new one. */
const page = <P,>(get: () => Promise<{ default: ComponentType<P> }>) => lazy(() => get().then(
  found => {
    sessionStorage.removeItem(RELOADED);
    return found;
  },
  err => {
    if (sessionStorage.getItem(RELOADED)) throw err;
    sessionStorage.setItem(RELOADED, '1');
    window.location.reload();
    return new Promise<never>(() => {});
  },
));

const Timeline = page(load.timeline);
const PersonalReport = page(load.report);
const SocialGraph = page(load.graph);

function App() {
  const login = useLogin();
  const inside = !!login.report;

  // The other pages come while the reader looks at this one, so that opening them takes no wait
  useEffect(() => {
    if (!inside) return;
    const timer = setTimeout(() => Object.values(load).forEach(get => get().catch(() => {})), 3000);
    return () => clearTimeout(timer);
  }, [inside]);

  // The server refuses the data without a key as well; this only decides what to show.
  if (!login.report) return <Entrance login={login} />;

  const logout = () => {
    login.logout();
    window.scrollTo(0, 0);
  };
  return (
    <DataProvider>
      <MotionConfig reducedMotion="user">
        <Router>
          <SpotlightSearch />
          <Suspense fallback={<div className="min-h-screen bg-black" />}>
            <Routes>
              <Route path="/" element={<Landing />} />
              <Route path="/timeline" element={<Timeline />} />
              <Route path="/report" element={<PersonalReport own={login.report} onLogout={logout} />} />
              <Route path="/graph" element={<SocialGraph />} />
            </Routes>
          </Suspense>
        </Router>
      </MotionConfig>
    </DataProvider>
  );
}

export default App;
