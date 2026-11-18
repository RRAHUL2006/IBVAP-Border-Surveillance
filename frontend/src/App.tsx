import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom"
import AppShell from "./layouts/AppShell"
import Dashboard from "./pages/Dashboard"
import Processing from "./pages/Processing"
import EventLogs from "./pages/EventLogs"
import EventDetails from "./pages/EventDetails"
import Investigator from "./pages/Investigator"
import Settings from "./pages/Settings"

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<AppShell />}>
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route path="dashboard" element={<Dashboard />} />
          <Route path="processing" element={<Processing />} />
          <Route path="events" element={<EventLogs />} />
          <Route path="events/:eventId" element={<EventDetails />} />
          <Route path="investigation" element={<Investigator />} />
          <Route path="settings" element={<Settings />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}

export default App
