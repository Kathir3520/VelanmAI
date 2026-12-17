import { Route, Routes } from 'react-router-dom'
import { FarmHome } from './FarmHome'
import { SetupFlow } from './SetupFlow'
import { PlanScreen } from './PlanScreen'
import { CropStatus } from './CropStatus'
import { InvestigateScreen } from './InvestigateScreen'

export function MyFarmScreen() {
  return (
    <Routes>
      <Route index element={<FarmHome />} />
      <Route path="setup" element={<SetupFlow />} />
      <Route path="crop/:id" element={<CropStatus />} />
      <Route path="crop/:id/plan" element={<PlanScreen />} />
      <Route path="alert/:id" element={<InvestigateScreen />} />
    </Routes>
  )
}
