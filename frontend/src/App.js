import React, {useEffect, useRef} from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, useLocation, useNavigationType } from 'react-router-dom';
import { ThemeProvider, createTheme } from '@mui/material/styles';
import { CssBaseline, Container, Box } from '@mui/material';
import Upload, {CabidasUnavailable} from './components/Upload';
import {cabidasEnabled} from './components/cabidasExperimental';
import Coordination from './components/Coordination';
import EditionComparison from './components/EditionComparison';
import CadRevision from './components/CadRevision';
import ScheduleRevision from './components/ScheduleRevision';
import ReissueReview from './components/ReissueReview';
import DrawingSet from './components/DrawingSet';
import PlanSource from './components/PlanSource';
import SharedOffice from './components/shared/SharedOffice';
import PermitFile from './components/PermitFile';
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
import ProjectWorkspace from './components/ProjectWorkspace';
import {ProjectReporting,PortfolioReporting} from './components/DossierReporting';
import WorkspaceNavigation from './components/WorkspaceNavigation';
import ReleaseCase from './components/ReleaseCase';
import {ReleaseSessionProvider,ReleaseSessionTool} from './components/ReleaseSession';
import StudioHome from './components/studio/StudioHome';
import PlusFeasibility from './components/PlusFeasibility';
import {plusEnabled} from './components/plusProjectDraft';
import './App.css';

// White paper, ink, one blue (the colour of installations on our sheets). Red is
// kept for errors and blockers. The font ships with the app; nothing is remote.
const INK='#1b1d1f',MUTED='#5f6568',LINE='#d9dcdd',CANVAS='#f3f5f5',BLUE='#1f3fbf',RED='#b3261e';
const theme = createTheme({
  palette:{
    primary:{main:INK,contrastText:'#ffffff'},
    secondary:{main:BLUE,contrastText:'#ffffff'},
    error:{main:RED,contrastText:'#ffffff'},
    warning:{main:'#8a5200',contrastText:'#ffffff'},
    info:{main:BLUE,contrastText:'#ffffff'},
    success:{main:'#23683c',contrastText:'#ffffff'},
    text:{primary:INK,secondary:MUTED},
    divider:LINE,background:{default:'#ffffff',paper:'#ffffff'},
  },
  shape:{borderRadius:3},
  typography:{
    fontFamily:'"Hanken Grotesk", "Helvetica Neue", Arial, sans-serif',
    fontSize:14,
    h1:{fontWeight:400,letterSpacing:'-.035em'},
    h4:{fontWeight:400,letterSpacing:'-.028em',lineHeight:1.06,fontSize:'clamp(2.1rem, 3.6vw, 3.1rem)',maxWidth:'22ch',textWrap:'balance'},
    h5:{fontWeight:500,letterSpacing:'-.018em'},
    h6:{fontWeight:500,letterSpacing:'-.012em',fontSize:'1.2rem',lineHeight:1.3},
    subtitle1:{fontWeight:500},subtitle2:{fontWeight:600},
    overline:{textTransform:'none',letterSpacing:0,lineHeight:1.5,fontSize:'.85rem'},
    caption:{fontSize:'.8rem',lineHeight:1.45},
    button:{textTransform:'none',fontWeight:500,letterSpacing:'0'},
  },
  components:{
    MuiButton:{defaultProps:{disableElevation:true},styleOverrides:{root:{borderRadius:3,minHeight:40,textTransform:'none',padding:'8px 16px',lineHeight:1.3},text:{textDecoration:'underline',textDecorationColor:'#b9bfc1',textDecorationThickness:'1px',textUnderlineOffset:'5px',paddingLeft:4,paddingRight:4,'&:hover':{backgroundColor:'transparent',textDecoration:'underline',textDecorationColor:'currentColor'},'&.Mui-disabled':{textDecoration:'none'}},textSizeSmall:{paddingLeft:4,paddingRight:4},outlined:{borderColor:'#aab0b2'},contained:{boxShadow:'none'},sizeSmall:{minHeight:36,padding:'6px 12px'},sizeLarge:{minHeight:48,padding:'11px 22px',fontSize:'1rem'}}},
    MuiPaper:{defaultProps:{elevation:0},styleOverrides:{root:{backgroundImage:'none',borderRadius:3},outlined:{borderColor:LINE}}},
    MuiCard:{defaultProps:{elevation:0},styleOverrides:{root:{border:'1px solid '+LINE,borderRadius:3}}},
    MuiChip:{styleOverrides:{root:{borderRadius:3,fontWeight:500,height:26},sizeSmall:{height:24,fontSize:'.8rem'},filledInfo:{backgroundColor:'#e9edfa',color:'#1a349c'},filledWarning:{backgroundColor:'#f7eedd',color:'#6e4200'},filledError:{backgroundColor:'#fbe9e7',color:'#8f1d16'},filledSuccess:{backgroundColor:'#e6f1e9',color:'#1c5330'},filledDefault:{backgroundColor:CANVAS,color:'#4b5154'}}},
    // Standing notes are quiet; only something that went wrong is tinted red.
    MuiAlert:{styleOverrides:{root:{borderRadius:3,boxShadow:'none',padding:'8px 14px',border:0,maxWidth:'100ch'},icon:{opacity:1,marginRight:10},standardInfo:{backgroundColor:CANVAS,color:INK,'& .MuiAlert-icon':{color:BLUE}},standardWarning:{backgroundColor:CANVAS,color:INK,'& .MuiAlert-icon':{color:'#8a5200'}},standardError:{backgroundColor:'#fbe9e7',color:'#7d1a14'},standardSuccess:{backgroundColor:'#e6f1e9',color:'#1c5330'}}},
    MuiLinearProgress:{styleOverrides:{root:{borderRadius:0,height:3,backgroundColor:'#e3e6e7'}}},
    MuiTableCell:{styleOverrides:{head:{fontSize:'.8rem',fontWeight:600,color:MUTED},root:{borderBottom:'1px solid '+LINE,fontVariantNumeric:'tabular-nums'}}},
    MuiAccordion:{styleOverrides:{root:{borderRadius:3,boxShadow:'none',backgroundImage:'none'}}},
    MuiOutlinedInput:{styleOverrides:{root:{borderRadius:3,backgroundColor:'#ffffff'},notchedOutline:{borderColor:'#aab0b2'}}},
    MuiFormControlLabel:{styleOverrides:{label:{lineHeight:1.4,fontSize:'.95rem'}}},
    MuiDialog:{styleOverrides:{paper:{borderRadius:4,backgroundImage:'none'}}},
    MuiTabs:{styleOverrides:{indicator:{height:2}}},
    MuiTab:{styleOverrides:{root:{textTransform:'none'}}},
  },
});

// Tools are long pages; following a link must start at the top of the next one.
function ScrollToTop() {
  const {pathname,hash}=useLocation(),kind=useNavigationType(),first=useRef(true);
  useEffect(()=>{
    if(first.current){first.current=false;return;}
    // Back and forward keep the position that the browser restores.
    if(!hash&&kind!=='POP')document.documentElement.scrollTop=0;
  },[pathname,hash,kind]);
  return null;
}

function App() {
  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <Router>
        <ReleaseSessionProvider>
        <ScrollToTop />
        <Box className="studio-shell">
          <WorkspaceNavigation />
          
          <Container maxWidth={false} disableGutters component="main" className="studio-main" id="studio-main">
            <Routes>
              <Route path="/" element={<StudioHome />} />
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
              <Route path="/juego" element={<DrawingSet />} />
              <Route path="/desde-plano" element={<PlanSource />} />
              <Route path="/oficina/*" element={<SharedOffice />} />
              <Route path="/expediente" element={<PermitFile />} />
              <Route path="/especialidades" element={<Navigate to="/juego" replace />} />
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
              <Route path="/cabidas" element={cabidasEnabled()?<Upload/>:<CabidasUnavailable/>}/>
              <Route path="/parameters" element={<Navigate to="/cabidas" replace/>}/>
            </Routes>
          </Container>
        </Box>
        </ReleaseSessionProvider>
      </Router>
    </ThemeProvider>
  );
}

export default App;
