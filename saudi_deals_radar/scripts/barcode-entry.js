// Build from repo root with @zxing/library 0.21.3 and esbuild 0.25.12.
// esbuild saudi_deals_radar/scripts/barcode-entry.js --bundle --minify --format=iife --outfile=public/deals/vendor/zxing.min.js
import Reader from "@zxing/library/esm/core/oned/MultiFormatUPCEANReader";
import UPCE from "@zxing/library/esm/core/oned/UPCEReader";
import Format from "@zxing/library/esm/core/BarcodeFormat";
import Bitmap from "@zxing/library/esm/core/BinaryBitmap";
import Hybrid from "@zxing/library/esm/core/common/HybridBinarizer";
import Pixels from "@zxing/library/esm/core/RGBLuminanceSource";
window.readRetailCode = canvas => {
 const {width:w,height:h}=canvas;
 const rgba=canvas.getContext("2d").getImageData(0,0,w,h).data;
 const gray=new Uint8ClampedArray(w*h);
 for(let i=0;i<gray.length;i++)gray[i]=(rgba[4*i]+2*rgba[4*i+1]+rgba[4*i+2])>>2;
 const decode=(data,width,height)=>{
   const result=new Reader().decode(new Bitmap(new Hybrid(new Pixels(data,width,height))));
   return result.getBarcodeFormat()===Format.UPC_E?UPCE.convertUPCEtoUPCA(result.getText()):result.getText();
 };
 try{return decode(gray,w,h)}catch{
   const rotated=new Uint8ClampedArray(gray.length);
   for(let y=0;y<h;y++)for(let x=0;x<w;x++)rotated[x*h+h-1-y]=gray[y*w+x];
   return decode(rotated,h,w);
 }
};
