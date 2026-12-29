import React, { useState } from 'react';
import { BrowserRouter as Router, Routes, Route, Link } from 'react-router-dom';
import { ThemeProvider, createTheme } from '@mui/material/styles';
import { CssBaseline, Container, AppBar, Toolbar, Typography, Box, Button } from '@mui/material';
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
import ReleaseClosure from './components/ReleaseClosure';
import ReleaseLedger from './components/ReleaseLedger';
import CadNormalization from './components/CadNormalization';
import CadAnnotations from './components/CadAnnotations';
import IfcProductRegister from './components/IfcProductRegister';
import IfcProductDelta from './components/IfcProductDelta';
import Results from './components/Results';
import Parameters from './components/Parameters';
import './App.css';

const theme = createTheme({
  palette: {
    primary: {
      main: '#1976d2',
    },
    secondary: {
      main: '#388e3c',
    },
    error: {
      main: '#d32f2f',
    },
    warning: {
      main: '#f57c00',
    },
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
        <Box sx={{ flexGrow: 1 }}>
          <AppBar position="static">
            <Toolbar sx={{flexWrap:"wrap",py:1,gap:.5}}>
              <Typography variant="h6" component="div" sx={{ flexGrow: 1 }}>
                Arquitect Assistant
              </Typography>
              <Button component={Link} to="/proyecto" variant="contained" color="secondary">Proyecto</Button>
              <Button component={Link} to="/" color="inherit">Cabidas</Button>
              <Button component={Link} to="/coordinacion" color="inherit">Coordinación</Button>
              <Button component={Link} to="/emisiones" color="inherit">Emisiones</Button>
              <Button component={Link} to="/cad" color="inherit">CAD</Button>
              <Button component={Link} to="/cuadros" color="inherit">Cuadros</Button>
              <Button component={Link} to="/reemision" color="inherit">Reemisión</Button>
              <Button component={Link} to="/produccion" color="inherit">Producción IFC</Button>
              <Button component={Link} to="/productos-ifc" color="inherit">Inventario IFC</Button>
              <Button component={Link} to="/contrato" color="inherit">Producción por contrato</Button>
              <Button component={Link} to="/anclajes" color="inherit">Anclajes</Button>
              <Button component={Link} to="/cad-base" color="inherit">Producción CAD</Button>
              <Button component={Link} to="/reemitir" color="inherit">Reemisión anclada</Button>
              <Button component={Link} to="/emision" color="inherit">Emisión completa</Button>
              <Button component={Link} to="/control-entrega" color="inherit">Control de entrega</Button>
              <Button component={Link} to="/cierre-cambios" color="inherit">Cierre de cambios</Button>
              <Button component={Link} to="/expediente-cambio" color="inherit">Expediente</Button>
            </Toolbar>
          </AppBar>
          
          <Container maxWidth="lg" sx={{ mt: 4, mb: 4 }}>
            <Routes>
              <Route path="/proyecto" element={<ProjectReissue />} />
              <Route path="/coordinacion" element={<Coordination />} />
              <Route path="/emisiones" element={<EditionComparison />} />
              <Route path="/cad" element={<CadRevision />} />
              <Route path="/cuadros" element={<ScheduleRevision />} />
              <Route path="/reemision" element={<ReissueReview />} />
              <Route path="/produccion" element={<PlanCompiler />} />
              <Route path="/productos-ifc" element={<IfcProductRegister />} />
              <Route path="/productos-ifc-revision" element={<IfcProductDelta />} />
              <Route path="/contrato" element={<DraftContract />} />
              <Route path="/anclajes" element={<AnchorDrafting />} />
              <Route path="/cad-base" element={<CadRoomDrafting />} />
              <Route path="/cad-normalizar" element={<CadNormalization />} />
              <Route path="/cad-anotaciones" element={<CadAnnotations />} />
              <Route path="/reemitir" element={<AnchorRevision />} />
              <Route path="/emision" element={<IssueAssembly />} />
              <Route path="/control-entrega" element={<IssueGate />} />
              <Route path="/cierre-cambios" element={<ReleaseClosure />} />
              <Route path="/expediente-cambio" element={<ReleaseLedger />} />
              <Route 
                path="/" 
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
      </Router>
    </ThemeProvider>
  );
}

export default App;
