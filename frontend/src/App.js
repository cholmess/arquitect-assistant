import React, {Component, Suspense, lazy, useEffect, useRef} from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate, useLocation, useNavigationType } from 'react-router-dom';
import { ThemeProvider, createTheme } from '@mui/material/styles';
import { Button, CssBaseline, Container, Box, LinearProgress } from '@mui/material';
import {cabidasEnabled} from './components/cabidasExperimental';
import WorkspaceNavigation from './components/WorkspaceNavigation';
import {ReleaseSessionProvider,ReleaseSessionTool} from './components/ReleaseSession';
import StudioHome from './components/studio/StudioHome';
import {plusEnabled} from './components/plusProjectDraft';
import './App.css';

// Each screen loads when it is opened, so the first one does not wait for the rest.
const Recorrido=lazy(()=>import('./components/story/Recorrido'));
const Coordination=lazy(()=>import('./components/Coordination'));
const EditionComparison=lazy(()=>import('./components/EditionComparison'));
const CadRevision=lazy(()=>import('./components/CadRevision'));
const ScheduleRevision=lazy(()=>import('./components/ScheduleRevision'));
const ReissueReview=lazy(()=>import('./components/ReissueReview'));
const DrawingSet=lazy(()=>import('./components/DrawingSet'));
const PlanSource=lazy(()=>import('./components/PlanSource'));
const SiteDesign=lazy(()=>import('./components/SiteDesign'));
const SharedOffice=lazy(()=>import('./components/shared/SharedOffice'));
const PermitFile=lazy(()=>import('./components/PermitFile'));
const PlanCompiler=lazy(()=>import('./components/PlanCompiler'));
const DraftContract=lazy(()=>import('./components/DraftContract'));
const AnchorDrafting=lazy(()=>import('./components/AnchorDrafting'));
const CadRoomDrafting=lazy(()=>import('./components/CadRoomDrafting'));
const AnchorRevision=lazy(()=>import('./components/AnchorRevision'));
const IssueAssembly=lazy(()=>import('./components/IssueAssembly'));
const ProjectReissue=lazy(()=>import('./components/ProjectReissue'));
const IssueGate=lazy(()=>import('./components/IssueGate'));
const OfficeNativeTitleblock=lazy(()=>import('./components/OfficeNativeTitleblock'));
const ReleaseClosure=lazy(()=>import('./components/ReleaseClosure'));
const ReleaseLedger=lazy(()=>import('./components/ReleaseLedger'));
const ProjectReview=lazy(()=>import('./components/ProjectReview'));
const CadNormalization=lazy(()=>import('./components/CadNormalization'));
const CadAnnotations=lazy(()=>import('./components/CadAnnotations'));
const IfcProductRegister=lazy(()=>import('./components/IfcProductRegister'));
const IfcProductDelta=lazy(()=>import('./components/IfcProductDelta'));
const IfcClosureVerification=lazy(()=>import('./components/IfcClosureVerification'));
const PdfChangeFieldProof=lazy(()=>import('./components/PdfChangeFieldProof'));
const ProjectWorkspace=lazy(()=>import('./components/ProjectWorkspace'));
const ReleaseCase=lazy(()=>import('./components/ReleaseCase'));
const PlusFeasibility=lazy(()=>import('./components/PlusFeasibility'));
const ToolsIndex=lazy(()=>import('./components/studio/ToolsIndex'));
const Upload=lazy(()=>import('./components/Upload'));
const named=(load,name)=>lazy(()=>load().then(m=>({default:m[name]})));
const CabidasUnavailable=named(()=>import('./components/Upload'),'CabidasUnavailable');
const ProjectReporting=named(()=>import('./components/DossierReporting'),'ProjectReporting');
const PortfolioReporting=named(()=>import('./components/DossierReporting'),'PortfolioReporting');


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

// A screen that did not arrive (lost connection, or a newer version was published).
class ScreenBoundary extends Component {
  state={failed:false};
  static getDerivedStateFromError(){return {failed:true};}
  componentDidUpdate(previous){if(this.state.failed&&previous.path!==this.props.path)this.setState({failed:false});}
  render(){
    return this.state.failed?<div role="alert"><p>No se pudo abrir esta pantalla.</p><Button variant="outlined" onClick={()=>window.location.reload()}>Volver a cargar</Button></div>:this.props.children;
  }
}
function Screens({children}) {
  const {pathname}=useLocation();
  // Keyed by screen: leaving one ends it at once, also while the next is still loading.
  return <ScreenBoundary path={pathname}><Suspense key={pathname.split('/')[1]} fallback={<LinearProgress className="screen-loading" aria-label="Abriendo la pantalla"/>}>{children}</Suspense></ScreenBoundary>;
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
            <Screens><Routes>
              <Route path="/" element={<StudioHome />} />
              <Route path="/recorrido" element={<Recorrido />} />
              <Route path="/herramientas" element={<ToolsIndex />} />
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
              <Route path="/desde-terreno" element={<SiteDesign />} />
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
            </Routes></Screens>
          </Container>
        </Box>
        </ReleaseSessionProvider>
      </Router>
    </ThemeProvider>
  );
}

export default App;
