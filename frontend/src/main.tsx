import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.tsx';
import PixelMagnetCursor from './components/PixelMagnetCursor';
import './index.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
    <PixelMagnetCursor />
  </StrictMode>
);
