import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Toaster } from 'sonner'
import App from './App'
import { TipProvider } from './components/ui'
import { AppProvider, useApp } from './context/AppContext'
import './index.css'

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, refetchOnWindowFocus: false, retry: 1 } },
})

function ThemedToaster() {
  const { theme } = useApp()
  return <Toaster theme={theme} position="bottom-left" richColors closeButton />
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <AppProvider>
        <TipProvider>
          <App />
          <ThemedToaster />
        </TipProvider>
      </AppProvider>
    </QueryClientProvider>
  </StrictMode>,
)
