// A model chosen on one screen and opened on the next, in this tab only.
let waiting=null;
export const sendModel=file=>{waiting=file;};
export function takeModel(){const file=waiting;waiting=null;return file;}
