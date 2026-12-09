// Retain an unvisited, previously qualified offer only for its ORIGINAL validity window.
// A partial scan is not proof of removal; explicit observation or source failure wins.
export function partialOfferKey(sourceKey,url){
 try{const u=new URL(url);return sourceKey+"|"+u.hostname.replace(/^www\./,"")+u.pathname.replace(/\/+$/,"");}catch{return null;}
}
export function retainUnvisitedOffer(deal,{scannedKeys,successfulPartialKeys,observedIds,observedPaths,failedPaths}){
 if(!scannedKeys.has(deal.sourceKey))return true;
 if(!successfulPartialKeys.has(deal.sourceKey)||observedIds.has(deal.id))return false;
 const path=partialOfferKey(deal.sourceKey,deal.productUrl);
 return !!path&&!observedPaths.has(path)&&!failedPaths.has(path);
}
