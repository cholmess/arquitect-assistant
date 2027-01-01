import {TURN,requestTurn} from './engineRequest';

test('a busy engine is asked again until it answers, and not forever',async()=>{
  const was={...TURN};TURN.every=1;
  const replies=[429,429,200];global.fetch=vi.fn(async()=>({status:replies.shift()}));
  expect((await requestTurn('/x')).status).toBe(200);expect(fetch).toHaveBeenCalledTimes(3);
  global.fetch=vi.fn(async()=>({status:429}));
  expect((await requestTurn('/x')).status).toBe(429);expect(fetch).toHaveBeenCalledTimes(TURN.tries+1);
  Object.assign(TURN,was);
});
