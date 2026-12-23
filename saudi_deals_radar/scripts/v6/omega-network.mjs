export function networkPolicy(status, attempt=0, retryAfter=0) {
  const code=Number(status);
  if(code>=200 && code<300)
    return {action:"success",retry:false,delay:0};
  if([401,403,451].includes(code))
    return {action:"restricted",retry:false,delay:86400000};
  if(code===429)
    return {action:"cooldown",retry:false,
      delay:Math.max(60000,Number(retryAfter)||0)};
  if([404,410].includes(code))
    return {action:"review_endpoint",retry:false,delay:86400000};
  if(code===0 || code===408 || code>=500)
    return {action:"temporary_failure",retry:attempt<2,
      delay:Math.min(30000,2000*2**attempt)};
  return {action:"review",retry:false,delay:3600000};
}

export function sourceHealth(stats={}) {
  const requests=Number(stats.requests)||0;
  const errors=Number(stats.errors)||0;
  const rate=requests?errors/requests:null;
  return {
    requests,errors,errorRate:rate,
    status:rate===null?"unknown":
      rate>0.30?"critical":
      rate>0.15?"degraded":"healthy"
  };
}
