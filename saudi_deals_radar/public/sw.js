// Scope: deals page only. Never cache product prices or intercept third-party requests.
self.addEventListener("fetch",event=>{
 const url=new URL(event.request.url);
 if(event.request.mode!=="navigate"||url.origin!==self.location.origin||!url.pathname.startsWith("/deals/"))return;
 event.respondWith(fetch(event.request).catch(()=>new Response('<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>GHAZI RADAR</title><h1>GHAZI RADAR</h1><p>الاتصال غير متاح. افتح الموقع مجددًا عند عودة الإنترنت للتحقق من الأسعار الحالية.</p><a href="/deals/">إعادة المحاولة</a></html>',{status:503,headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store","Content-Security-Policy":"default-src 'none'; base-uri 'none'; form-action 'none'"}})));
});
