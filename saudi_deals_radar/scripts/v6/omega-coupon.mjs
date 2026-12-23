export function auditCoupons(rows=[],now=Date.now()) {
  const seen=new Set(),accepted=[],review=[],rejected=[];
  for(const row of rows){
    const code=String(row.code??row.couponCode??"").trim();
    const store=String(row.storeId??row.store??"").trim();
    if(!code || !store){
      review.push({row,reason:"missing_identity"});
      continue;
    }
    const rawExpiry=row.expiresAt??row.expiry??null;
    const expiry=rawExpiry?Date.parse(rawExpiry):null;
    if(Number.isFinite(expiry)&&expiry<=now){
      rejected.push({row,reason:"expired"});
      continue;
    }
    const key=JSON.stringify([store.toLowerCase(),code.toUpperCase()]);
    if(seen.has(key)){
      rejected.push({row,reason:"duplicate"});
      continue;
    }
    seen.add(key);
    const tested=Date.parse(row.testedAt??"");
    if(row.verified!==true || !Number.isFinite(tested) ||
       tested>now || now-tested>86400000 ||
       !Number.isFinite(expiry)){
      review.push({row,reason:"verification_required"});
      continue;
    }
    accepted.push(row);
  }
  return {accepted,review,rejected};
}
