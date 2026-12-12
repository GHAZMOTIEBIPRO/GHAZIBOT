// Observability only: never grants permission to publish an offer.
export function candidateMarketEvidence(verdict, channel, evidence) {
  if (!Number.isFinite(verdict?.rawPercent) || verdict.rawPercent < 50) return null;
  return channel === "global" ? ["confirmed", "sa_storefront"].includes(evidence)
    : channel === "saudi" ? ["local_context", "sa_storefront", "confirmed"].includes(evidence) : false;
}
export function summarizeStoreChecks(sources) {
  const connected = sources.filter(s => s.connected);
  const assessed = connected.filter(s => Boolean(s.verification?.status));
  const verified = assessed.filter(s => ["VERIFIED_LOCAL", "VERIFIED_INTERNATIONAL"].includes(s.verification.status));
  return { connected: connected.length, assessed: assessed.length, verified: verified.length,
    unassessed: connected.length - assessed.length,
    rate: assessed.length ? Math.round(verified.length / assessed.length * 1000) / 10 : null };
}
export function percentage(n, d) { return d ? Math.round(n / d * 1000) / 10 : null; }
