import React, { useState } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { ThemeProvider, createTheme } from '@mui/material/styles';
import { CssBaseline, Container, Box } from '@mui/material';
import Upload from './components/Upload';
import Coordination from './components/Coordination';
import EditionComparison from './components/EditionComparison';
import CadRevision from './components/CadRevision';
import ScheduleRevision from './components/ScheduleRevision';
import ReissueReview from './components/ReissueReview';
import PlanCompiler from './components/PlanCompiler';
import DraftContract from './components/DraftContract';
import AnchorDrafting from './components/AnchorDrafting';
import CadRoomDrafting from './components/CadRoomDrafting';
import AnchorRevision from './components/AnchorRevision';
import IssueAssembly from './components/IssueAssembly';
import ProjectReissue from './components/ProjectReissue';
import IssueGate from './components/IssueGate';
import OfficeNativeTitleblock from './components/OfficeNativeTitleblock';
import ReleaseClosure from './components/ReleaseClosure';
import ReleaseLedger from './components/ReleaseLedger';
import ProjectReview from './components/ProjectReview';
import CadNormalization from './components/CadNormalization';
import CadAnnotations from './components/CadAnnotations';
import IfcProductRegister from './components/IfcProductRegister';
import IfcProductDelta from './components/IfcProductDelta';
import IfcClosureVerification from './components/IfcClosureVerification';
import PdfChangeFieldProof from './components/PdfChangeFieldProof';
import Results from './components/Results';
import Parameters from './components/Parameters';
import ProjectWorkspace from './components/ProjectWorkspace';
import {ProjectReporting,PortfolioReporting} from './components/DossierReporting';
import WorkspaceNavigation from './components/WorkspaceNavigation';
import ReleaseCase from './components/ReleaseCase';
import {ReleaseSessionProvider,ReleaseSessionTool} from './components/ReleaseSession';
import PlusFeasibility from './components/PlusFeasibility';
import {plusEnabled} from './components/plusProjectDraft';
import './App.css';

const theme = createTheme({
  palette: {
    primary: {
      main: '#245d7a',
    },
    secondary: {
      main: '#287d68',
    },
    error: {
      main: '#d32f2f',
    },
    warning: {
      main: '#b46a09',
    },
    background: {default:'#f5f7fa',paper:'#ffffff'},
  },
  typography: {
    fontFamily: '"Roboto", "Helvetica", "Arial", sans-serif',
    h4: {
      fontWeight: 600,
    },
    h5: {
      fontWeight: 500,
    },
  },
});

function App() {
  const [certificateData, setCertificateData] = useState(null);
  const [calculationResult, setCalculationResult] = useState(null);
  const [parameters, setParameters] = useState({
    floors: 3,
    zone_type: 'residencial',
    min_dwelling_area: 40.0
  });

  const handleCertificateProcessed = (data) => {
    setCertificateData(data);
  };

  const handleCalculationComplete = (result) => {
    setCalculationResult(result);
  };

  const handleParametersChange = (newParams) => {
    setParameters(prev => ({ ...prev, ...newParams }));
  };

  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <Router>
        <ReleaseSessionProvider>
        <Box sx={{ flexGrow: 1 }}>
          <WorkspaceNavigation />
          
          <Container maxWidth="xl" component="main" sx={{ mt: {xs:2,md:4}, mb: 5 }}>
            <Routes>
              <Route path="/" element={<Navigate to="/proyectos" replace />} />
              <Route path="/proyectos" element={<ProjectWorkspace ProjectReporting={ProjectReporting} PortfolioReporting={PortfolioReporting} />} />
              {plusEnabled()&&<Route path="/plus" element={<PlusFeasibility/>}/>}
              <Route path="/caso-entrega" element={<ReleaseCase />} />
              <Route path="/flujo-entrega" element={<Navigate to="/caso-entrega" replace />} />
              <Route path="/proyecto" element={<ProjectReissue />} />
              <Route path="/revision-proyecto" element={<ProjectReview />} />
              <Route path="/coordinacion" element={<Coordination />} />
              <Route path="/emisiones" element={<EditionComparison />} />
              <Route path="/cad" element={<CadRevision />} />
              <Route path="/cuadros" element={<ScheduleRevision />} />
              <Route path="/reemision" element={<ReissueReview />} />
              <Route path="/produccion" element={<PlanCompiler />} />
              <Route path="/productos-ifc" element={<IfcProductRegister />} />
              <Route path="/productos-ifc-revision" element={<IfcProductDelta />} />
              <Route path="/verificar-cierre-ifc" element={<IfcClosureVerification />} />
              <Route path="/verificacion-campos-pdf" element={<PdfChangeFieldProof />} />
              <Route path="/contrato" element={<DraftContract />} />
              <Route path="/anclajes" element={<AnchorDrafting />} />
              <Route path="/cad-base" element={<CadRoomDrafting />} />
              <Route path="/cad-normalizar" element={<CadNormalization />} />
              <Route path="/vineta-cad" element={<OfficeNativeTitleblock />} />
              <Route path="/cad-anotaciones" element={<CadAnnotations />} />
              <Route path="/reemitir" element={<AnchorRevision />} />
              <Route path="/emision" element={<IssueAssembly />} />
              <Route path="/control-entrega" element={<ReleaseSessionTool Component={IssueGate} />} />
              <Route path="/cierre-cambios" element={<ReleaseSessionTool Component={ReleaseClosure} />} />
              <Route path="/expediente-cambio" element={<ReleaseSessionTool Component={ReleaseLedger} />} />
              <Route 
                path="/cabidas"
                element={
                  <Box>
                    <Upload 
                      onCertificateProcessed={handleCertificateProcessed}
                      onCalculationComplete={handleCalculationComplete}
                      parameters={parameters}
                      onParametersChange={handleParametersChange}
                    />
                    {certificateData && (
                      <Results 
                        certificateData={certificateData}
                        calculationResult={calculationResult}
                        parameters={parameters}
                        onCalculationComplete={handleCalculationComplete}
                      />
                    )}
                  </Box>
                } 
              />
              <Route 
                path="/parameters" 
                element={
                  <Parameters 
                    parameters={parameters}
                    onParametersChange={handleParametersChange}
                  />
                } 
              />
            </Routes>
          </Container>
        </Box>
        </ReleaseSessionProvider>
      </Router>
    </ThemeProvider>
  );
}

export default App;
