import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import { DataProvider } from './contexts/DataContext';
import Landing from './pages/Landing';
import Timeline from './pages/Timeline';
import PersonalReport from './pages/PersonalReport';
import SocialGraph from './pages/SocialGraph';
import SpotlightSearch from './components/SpotlightSearch';

function App() {
  return (
    <DataProvider>
      <Router>
        <SpotlightSearch />
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/timeline" element={<Timeline />} />
          <Route path="/report" element={<PersonalReport />} />
          <Route path="/graph" element={<SocialGraph />} />
        </Routes>
      </Router>
    </DataProvider>
  );
}

export default App;
