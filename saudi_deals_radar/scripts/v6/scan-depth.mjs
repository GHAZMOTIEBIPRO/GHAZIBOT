// Expand only healthy, productive sources. Keep the same scoped client, host pacing,
// robots checks and hard deadlines. Never expand a fallback after an adapter miss.
export function productiveDepth(st, verification, scope, now, remainingMs, hostIntervalMs, probe, published) {
  // A registry probe may gain additional pages only after independent verification
  // and an actual qualifying publication. Never alter permission to scan or publish.
  if (probe && (!published || !(verification?.confidence >= 0.9) ||
      !["VERIFIED_LOCAL","VERIFIED_INTERNATIONAL"].includes(verification.status) ||
      !(Date.parse(verification.at) <= now && now-Date.parse(verification.at)<14*86400000))) return 0;
  const p = st?.productivity;
  if (st?.status !== "producing" || st.lastKind !== "ok" || st.consecutiveFailures ||
      st.cooldownUntil > now || !(st.dealsLast > 0 || st.offersLast >= 3) || st.lastProducingAt > now || !(now - st.lastProducingAt < 7 * 86400000) ||
      !/^VERIFIED_/.test(verification?.status || "") || scope.requests !== scope.ok ||
      !(p?.runs >= 2 && p.requests > 0 && p.okRequests / p.requests >= 0.8 &&
        p.failures / p.runs <= 0.15 && p.ms > 0)) return 0;
  const level = st.dealsLast >= 5 && p.okRequests / p.requests >= 0.95 ? 2 : 1;
  // Reserve the historical mean scan cost, pacing for additional requests, and 10s slack.
  const reserve = 10000 + p.ms / p.runs + level * 6 * Math.max(hostIntervalMs, p.ms / p.requests);
  return remainingMs > reserve ? level : 0;
}

