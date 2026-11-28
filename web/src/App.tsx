import { Route, Routes } from 'react-router-dom'
import { TabBar } from '@/components/TabBar'
import { Toaster } from '@/components/ui/toast'
import { useLiveUpdates } from '@/lib/live'
import { Board } from '@/routes/Board'
import { Play } from '@/routes/Play'
import { Team } from '@/routes/Team'

export default function App() {
  useLiveUpdates()
  return (
    <Toaster>
      <Routes>
        <Route path="/" element={<Play />} />
        <Route path="/board" element={<Board />} />
        <Route path="/team" element={<Team />} />
      </Routes>
      <TabBar />
    </Toaster>
  )
}
