import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { CreateListingPage } from './CreateListingPage';
import { HomePage } from './HomePage';
import { ProfileShell } from './MyListings';
import './App.css';

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/profile" element={<ProfileShell />} />
        <Route path="/listings/new" element={<CreateListingPage />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
