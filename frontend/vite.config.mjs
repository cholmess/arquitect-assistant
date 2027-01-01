import {defineConfig,loadEnv,transformWithOxc} from 'vite';
import react from '@vitejs/plugin-react';
import brand from './src/brand.json' with {type:'json'};

// Every build flag read by the application. Anything else stays out of the
// bundle: process.env does not exist in the browser.
const FLAGS=['REACT_APP_ENABLE_SERVER_WORKSPACE','REACT_APP_ENABLE_SERVER_WORKSPACE_V2',
 'REACT_APP_ENABLE_EDIVETRA_PLUS','REACT_APP_ENABLE_CABIDAS_EXPERIMENTAL'];

// Components are .js files that contain JSX.
const jsxInJs={name:'jsx-in-js',enforce:'pre',
 transform:{filter:{id:/\/src\/.*\.js$/},handler:(code,id)=>transformWithOxc(code,id,{lang:'jsx',jsx:{runtime:'automatic'}})}};

// The product name and its mark are written once, in src/brand.json.
const icon=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">${brand.mark.replaceAll('currentColor','#1b1d1f')}</svg>`;
const brandInHtml={name:'brand-in-html',transformIndexHtml:html=>html.replace('%BRAND_TITLE%',brand.title).replace('%BRAND_DESCRIPTION%',brand.description).replace('%BRAND_ICON%','data:image/svg+xml,'+encodeURIComponent(icon))};

export default defineConfig(({mode})=>{
 const env={...loadEnv(mode,process.cwd(),'REACT_APP_'),...process.env};
 return {
  plugins:[jsxInJs,brandInHtml,react()],
  // Tests read the live process.env instead, so they can switch a flag.
  define:mode==='test'?{}:Object.fromEntries(FLAGS.map(name=>['process.env.'+name,JSON.stringify(env[name]??'')])),
  optimizeDeps:{rolldownOptions:{moduleTypes:{'.js':'jsx'}}},
  server:{host:'localhost',port:3000,strictPort:true,proxy:{'/api':{target:'http://127.0.0.1:8000',changeOrigin:true}}},
  build:{
   outDir:process.env.BUILD_PATH||'build',emptyOutDir:true,
   sourcemap:process.env.GENERATE_SOURCEMAP!=='false',chunkSizeWarningLimit:2000,
   rolldownOptions:{output:{
    entryFileNames:'static/js/[name].[hash].js',chunkFileNames:'static/js/[name].[hash].js',
    assetFileNames:({names})=>names.some(n=>n.endsWith('.css'))?'static/css/[name].[hash][extname]':'static/media/[name].[hash][extname]'}}
  },
  test:{environment:'jsdom',globals:true,setupFiles:'./src/setupTests.js',mockReset:true,css:false,
   include:['src/**/*.test.js'],testTimeout:15000}
 };
});
