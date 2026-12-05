import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Toaster } from 'sonner';
import { Layout } from './components/Layout';
import { Dashboard } from './pages/Dashboard';
import { Enquiries } from './pages/Enquiries';
import { Orders } from './pages/Orders';
import { Catalogue } from './pages/Catalogue';
import { Audit } from './pages/Audit';
import { Insights } from './pages/Insights';

const queryClient = new QueryClient();

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<Dashboard />} />
            <Route path="/enquiries" element={<Enquiries />} />
            <Route path="/orders" element={<Orders />} />
            <Route path="/catalogue" element={<Catalogue />} />
            <Route path="/audit" element={<Audit />} />
            <Route path="/insights" element={<Insights />} />
          </Route>
        </Routes>
      </BrowserRouter>
      <Toaster richColors theme="dark" position="bottom-right" />
    </QueryClientProvider>
  );
}
