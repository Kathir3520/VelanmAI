import { Navigate, Route, Routes } from 'react-router-dom'
import { FarmHome } from './FarmHome'
import { AddCropFlow } from './AddCropFlow'
import { PlanScreen } from './PlanScreen'
import { CropDetail } from './CropDetail'
import { InvestigateScreen } from './InvestigateScreen'

export function MyFarmScreen() {
  return (
    <Routes>
      <Route index element={<FarmHome />} />
      <Route path="add" element={<AddCropFlow />} />
      <Route path="setup" element={<Navigate to="/farm/add" replace />} />
      <Route path="crop/:id" element={<CropDetail />} />
      <Route path="crop/:id/plan" element={<PlanScreen />} />
      <Route path="alert/:id" element={<InvestigateScreen />} />
    </Routes>
  )
}
