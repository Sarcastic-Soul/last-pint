/** Board API data builders, shaped like GET /api/needs/{id}. */

export type Invite = {
  name: string; wave: number; status: string; hero: boolean; simulated: boolean; channel: string;
  subject: string; message: string; recentlyAsked?: boolean; link?: string;
};

const now = Date.now();

export function need(over: Record<string, unknown> = {}) {
  return {
    id: "mock000001", kind: "blood", bloodType: "O-", component: "whole_blood", skills: [], count: 6, filled: 2,
    status: "OPEN", deadlineLocal: "2026-11-20T17:00", location: null, text: "short on O-negative, need 6 donors by Friday",
    waveNo: 1, model: "mistral.ministral-3-14b-instruct", aiCalls: 2, scale: 180, finishedAt: null,
    label: "6 O- donors", when: "Fri 20 Nov, 17:00", demoNow: "Sun 15 Nov, 14:00", hoursLeft: 123.4, maxWaves: 3,
    ...over,
  };
}

export function wave(over: Record<string, unknown> = {}) {
  return {
    wave: 1, source: "mistral.ministral-3-14b-instruct", notes: [], expectedYes: 6.6, waitSeconds: 20, slotsLeft: 6,
    startedAt: now / 1000, invited: 9,
    policy: { safety_factor: 1.3, priority: "fast_reply", allow_recently_asked: false, wait_minutes: 60,
              reasoning: "Plenty of time, so ask a small group of fast repliers first." },
    ...over,
  };
}

export function invite(over: Partial<Invite> = {}): Invite {
  return {
    name: "Dev P.", wave: 1, status: "SENT", hero: false, simulated: true, channel: "outbox",
    subject: "O- donors needed", message: "Hi Dev, ...", ...over,
  };
}

export function board(over: { need?: object; waves?: object[]; invites?: Invite[]; events?: object[] } = {}) {
  return {
    need: need(over.need as Record<string, unknown>),
    waves: over.waves ?? [wave()],
    invites: over.invites ?? [invite(), invite({ name: "Asha R.", hero: true, simulated: false, channel: "email", link: "/r/mock000001.abcdefghijklmnop" }), invite({ name: "Ken T.", status: "CONFIRMED" })],
    events: over.events ?? [
      { text: "Need created: 6 O- donors by Fri 20 Nov, 17:00.", kind: "info", at: now - 5000 },
      { text: "Wave 1: asked 9 people.", kind: "wave", at: now - 3000 },
      { text: "Ken T. said yes. 1 of 6 booked.", kind: "yes", at: now - 1000 },
    ],
    cost: { bedrock: 0.0002, stepFunctions: 0.0002, total: 0.0004, tokensIn: 900, tokensOut: 150 },
  };
}
