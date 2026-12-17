import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { I18nProvider } from 'react-aria-components'
import '@fontsource-variable/inter'
import { App } from './App'
import './styles.css'
import './account.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <I18nProvider locale="ru-RU">
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </I18nProvider>
  </StrictMode>,
)
