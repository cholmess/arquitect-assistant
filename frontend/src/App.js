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

// Studio palette: paper, graphite, one working accent, one warning accent.
// Theme is deliberately local and self-contained; no external fonts or assets.
const theme = createTheme({
  palette:{
    primary:{main:'#242924',contrastText:'#ffffff'},
    secondary:{main:'#52664c',contrastText:'#ffffff'},
    error:{main:'#a83e32',contrastText:'#ffffff'},
    warning:{main:'#8a5e2a',contrastText:'#ffffff'},
    info:{main:'#52664c',contrastText:'#ffffff'},
    success:{main:'#496147',contrastText:'#ffffff'},
    text:{primary:'#242924',secondary:'#62665e'},
    divider:'#d8d9d1',background:{default:'#f6f5f0',paper:'#fffefb'},
  },
  shape:{borderRadius:2},
  typography:{
    fontFamily:'"Space Grotesk", "Helvetica Neue", Arial, sans-serif',
    fontSize:14,
    h1:{fontWeight:500,letterSpacing:'-.035em'},
    h4:{fontWeight:600,letterSpacing:'-.035em',lineHeight:1.12},
    h5:{fontWeight:600,letterSpacing:'-.02em'},
    h6:{fontWeight:600,letterSpacing:'-.015em'},
    subtitle1:{fontWeight:600},subtitle2:{fontWeight:600},
    overline:{fontFamily:'"DM Mono", monospace',lineHeight:1.5,fontSize:'.69rem',letterSpacing:'.075em'},
    caption:{fontSize:'.75rem',lineHeight:1.45},
    button:{textTransform:'none',fontWeight:600,letterSpacing:'0'},
  },
  components:{
    MuiButton:{defaultProps:{disableElevation:true},styleOverrides:{root:{borderRadius:2,minHeight:36,textTransform:'none',padding:'7px 13px',lineHeight:1.3},outlined:{borderColor:'#b9bfb2'},contained:{boxShadow:'none'},sizeSmall:{minHeight:32,padding:'5px 9px'}}},
    MuiPaper:{defaultProps:{elevation:0},styleOverrides:{root:{backgroundImage:'none',borderRadius:2},outlined:{borderColor:'#d8d9d1'}}},
    MuiCard:{defaultProps:{elevation:0},styleOverrides:{root:{border:'1px solid #d8d9d1',borderRadius:2}}},
    MuiChip:{styleOverrides:{root:{borderRadius:2,fontWeight:500,height:26},sizeSmall:{height:23,fontSize:'.72rem'},filledInfo:{backgroundColor:'#e8ede3',color:'#39503b'},filledWarning:{backgroundColor:'#f3e9d9',color:'#6a461b'},filledError:{backgroundColor:'#f5e1db',color:'#853429'},filledSuccess:{backgroundColor:'#e5ebe0',color:'#3b5238'},filledDefault:{backgroundColor:'#eeeee7',color:'#50554e'}}},
    MuiAlert:{styleOverrides:{root:{borderRadius:2,boxShadow:'none',padding:'7px 12px',border:'1px solid currentColor',borderColor:'var(--studio-line)'},standardInfo:{backgroundColor:'#edf0e8',color:'#394c35'},standardWarning:{backgroundColor:'#f5eee3',color:'#705025'},standardError:{backgroundColor:'#f7e8e3',color:'#84352a'},standardSuccess:{backgroundColor:'#edf0e8',color:'#394c35'}}},
    MuiLinearProgress:{styleOverrides:{root:{borderRadius:0,height:3,backgroundColor:'#dfdfd5'}}},
    MuiTableCell:{styleOverrides:{head:{fontFamily:'"DM Mono", monospace',fontSize:'.7rem',fontWeight:500,color:'#62665e',letterSpacing:'.025em'},root:{borderBottom:'1px solid #e3e3da'}}},
    MuiAccordion:{styleOverrides:{root:{borderRadius:2,boxShadow:'none',backgroundImage:'none'}}},
    MuiOutlinedInput:{styleOverrides:{root:{borderRadius:2,backgroundColor:'#fffefb'}}},
    MuiDialog:{styleOverrides:{paper:{borderRadius:2,backgroundImage:'none'}}},
    MuiTabs:{styleOverrides:{indicator:{height:2}}},
    MuiTab:{styleOverrides:{root:{textTransform:'none'}}},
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
        <Box className="studio-shell">
          <WorkspaceNavigation />
          
          <Container maxWidth={false} disableGutters component="main" className="studio-main" id="studio-main">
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
