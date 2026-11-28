import { Route, Routes } from 'react-router-dom'
import { GameLayout } from '@/components/GameLayout'
import { MotionRoot } from '@/components/motion/MotionRoot'
import { Toaster } from '@/components/ui/toast'
import { useLiveUpdates } from '@/lib/live'
import { Admin } from '@/routes/Admin'
import { Board } from '@/routes/Board'
import { Challenge } from '@/routes/Challenge'
import { Gallery } from '@/routes/Gallery'
import { Home } from '@/routes/Home'
import { Join } from '@/routes/Join'
import { JoinCode } from '@/routes/JoinCode'
import { NewGame } from '@/routes/NewGame'
import { Play } from '@/routes/Play'
import { Results } from '@/routes/Results'
import { Round } from '@/routes/Round'
import { Team } from '@/routes/Team'

export default function App() {
  useLiveUpdates()
  return (
    <MotionRoot>
      <Toaster>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/new" element={<NewGame />} />
          <Route path="/join" element={<JoinCode />} />
          <Route path="/join/:invite" element={<Join />} />
          <Route path="/g/:gameId" element={<GameLayout />}>
            <Route index element={<Play />} />
            <Route path="r/:roundId" element={<Round />} />
            <Route path="c/:challengeId" element={<Challenge />} />
            <Route path="team" element={<Team />} />
            <Route path="board" element={<Board />} />
            <Route path="results" element={<Results />} />
            <Route path="gallery" element={<Gallery />} />
            <Route path="admin" element={<Admin />} />
          </Route>
        </Routes>
      </Toaster>
    </MotionRoot>
  )
}
