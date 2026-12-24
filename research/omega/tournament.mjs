// Research-only. Input: {2024: [[date, bars]], 2025: ..., 2026: ...}; each bar uses m (NY minute), o,h,l,c,v,vw.
// Full regular sessions only. Results in basis points, 2 bps round-trip hypothetical cost. No orders or network.
export function tournament(days){
 const years=[2024,2025,2026], families=["orb","trap","vwap","pullback","momentum"], lens=[3,4,5,6,8], brackets=[[10,10],[20,10],[20,15],[30,15]], configs=[];
 for(const family of families) for(const n of lens) for(const [target,stop] of brackets){
  const stats={};
  for(const y of years){
   const trades=[];
   for(const [date,a] of (days[y]??[])){
    if(a.length!==78||!a.every((x,i)=>x.m===570+5*i)) continue;
    const hi=Math.max(...a.slice(0,n).map(x=>x.h)),lo=Math.min(...a.slice(0,n).map(x=>x.l)),vw=[];
    let vol=0,pv=0;
    for(let i=0;i<18;i++){vol+=a[i].v;pv+=a[i].v*(a[i].vw??(a[i].h+a[i].l+a[i].c)/3);vw.push(pv/vol)}
    let dir=0,entryIndex=-1;
    for(let i=n;i<=15;i++){
     const x=a[i],p=a[i-1];let d=0;
     if(family==="orb")d=x.c>hi?1:x.c<lo?-1:0;
     if(family==="trap")d=x.l<lo&&x.c>lo&&x.c<hi&&x.h<=hi?1:x.h>hi&&x.c<hi&&x.c>lo&&x.l>=lo?-1:0;
     if(family==="vwap")d=p.c<=vw[i-1]&&x.c>vw[i]&&x.c>a[0].o?1:p.c>=vw[i-1]&&x.c<vw[i]&&x.c<a[0].o?-1:0;
     if(family==="pullback")d=x.c>p.h&&p.c<a[i-2].c&&x.c>vw[i]&&x.c>a[i-n].c?1:x.c<p.l&&p.c>a[i-2].c&&x.c<vw[i]&&x.c<a[i-n].c?-1:0;
     if(family==="momentum")d=x.c>p.c&&p.c>a[i-2].c&&x.c>a[i-n].c?1:x.c<p.c&&p.c<a[i-2].c&&x.c<a[i-n].c?-1:0;
     if(d){dir=d;entryIndex=i+1;break}
    }
    if(!dir)continue;
    const entry=a[entryIndex].o;let ret=dir*(a[17].c/entry-1)*10000,hit="time";
    for(let i=entryIndex;i<=17;i++){
     const x=a[i],fav=dir*((dir===1?x.h:x.l)/entry-1)*10000,adv=-dir*((dir===1?x.l:x.h)/entry-1)*10000;
     if(adv>=stop){ret=Math.min(-stop,dir*(x.o/entry-1)*10000);hit="stop";break}
     if(fav>=target){ret=target;hit="target";break}
    }
    trades.push({ret:ret-2,hit});
   }
   const ntr=trades.length,mean=ntr?trades.reduce((t,x)=>t+x.ret,0)/ntr:0;let eq=0,peak=0,dd=0;
   for(const x of trades){eq+=x.ret;peak=Math.max(eq,peak);dd=Math.max(dd,peak-eq)}
   stats[y]={n:ntr,mean:+mean.toFixed(3),w:trades.filter(x=>x.ret>0).length,targets:trades.filter(x=>x.hit==="target").length,dd:+dd.toFixed(2)};
  }
  configs.push({family,n,target,stop,stats});
 }
 const train=configs.filter(x=>x.stats[2024].n>=20).sort((a,b)=>b.stats[2024].mean-a.stats[2024].mean);
 const shortlist=train.slice(0,20),validated=shortlist.filter(x=>x.stats[2025].n>=20&&x.stats[2025].mean>0).sort((a,b)=>b.stats[2025].mean-a.stats[2025].mean).slice(0,5);
 return {configs,shortlist,validated,allPositive:configs.filter(x=>years.every(y=>x.stats[y].mean>0&&x.stats[y].n>=20))};
}
