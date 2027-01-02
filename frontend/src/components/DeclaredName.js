import React,{createContext,useContext} from 'react';
import {TextField,Typography} from '@mui/material';

// In a shared project the server already knows who is working: nobody types a name.
const Signed=createContext('');
export const SignedAs=Signed.Provider;
export const useSigned=()=>useContext(Signed);

export default function DeclaredName(props){
 const signed=useSigned();
 return signed?<Typography variant="body2" color="text.secondary">Queda a nombre de {signed}.</Typography>:<TextField {...props}/>;
}
