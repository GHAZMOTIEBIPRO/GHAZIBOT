import assert from "node:assert/strict";
import {PoliteClient} from "./v5/http.mjs";

let calls=0;

const client=new PoliteClient({
  minHostIntervalMs:0,
  fetchImpl:async()=>{
    calls++;

    return {
      status:200,
      headers:{get:()=>null},
      text:async()=>"x".repeat(2000)
    };
  }
});

const bad=await client.get(
  "https://user:pass@example.com"
);

assert.equal(bad.kind,"bad_url");
assert.equal(calls,0);

const large=await client.rawFetch(
  "https://example.com",
  {maxBytes:100}
);

assert.equal(large.truncated,true);
assert.equal(large.body,"");

console.log("OMEGA200 NETWORK TEST PASSED");
