import "server-only";
import { createHmac, timingSafeEqual } from "node:crypto";
import type { PaymentsConfig } from "@/shared/config/env";

const PAYMENTS_URL = "https://godonate.ru/v1/public/payments";
const REQUEST_TIMEOUT_MS = 10000;
const ERROR_BODY_LIMIT = 300;
const CHECKOUT_URL_HOLDERS = ["data", "payment"];
const SIGNATURE_HEADER = "x-godonate-signature";
const SIGNATURE_PREFIX = "sha256=";
const SECRET_PREFIX = "whsec_";
const CAPTURED_EVENT = "payment.captured";
const PAID_STATUSES = new Set(["SUCCEEDED", "CAPTURED"]);
const CURRENCY = "RUB";

export class PaymentProviderError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "PaymentProviderError";
    this.status = status;
  }
}

export type PaymentRequest = {
  orderId: string;
  packId: string;
  playerUuid: string;
  playerName: string;
  productId: string;
  productName: string;
  amountRub: number;
  returnUrl: string;
};

export type NotificationOutcome = "paid" | "test" | "ignored";

export type VerifiedNotification = {
  orderId: string;
  paymentId: string;
  outcome: NotificationOutcome;
  amountKopecks: number;
};

function field(value: unknown, key: string): unknown {
  return typeof value === "object" && value !== null ? (value as Record<string, unknown>)[key] : undefined;
}

function text(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function parseJson(raw: string): unknown {
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function readCheckoutUrl(body: unknown): string | null {
  const candidates = [body, ...CHECKOUT_URL_HOLDERS.map((key) => field(body, key))];
  for (const candidate of candidates) {
    const url = field(candidate, "checkoutUrl");
    if (typeof url === "string" && url.startsWith("https://")) return url;
  }
  return null;
}

export async function requestPayment(config: PaymentsConfig, request: PaymentRequest): Promise<string> {
  const priceCents = Math.round(request.amountRub * 100);
  const response = await fetch(PAYMENTS_URL, {
    method: "POST",
    headers: { "X-API-Key": config.apiKey, "Content-Type": "application/json" },
    body: JSON.stringify({
      storeId: config.storeId,
      amountCents: priceCents,
      currency: CURRENCY,
      items: [{ productId: request.productId, name: request.productName, priceCents, quantity: 1 }],
      customer: { nickname: request.playerName },
      externalOrderId: request.orderId,
      metadata: { packId: request.packId, playerUuid: request.playerUuid },
      returnUrl: request.returnUrl,
      failureUrl: request.returnUrl,
    }),
    cache: "no-store",
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  });

  if (!response.ok) {
    const details = (await response.text().catch(() => "")).slice(0, ERROR_BODY_LIMIT);
    throw new PaymentProviderError(response.status, `GoDonate responded with ${response.status}: ${details}`);
  }

  const checkoutUrl = readCheckoutUrl(await response.json().catch(() => null));
  if (!checkoutUrl) {
    throw new PaymentProviderError(response.status, "GoDonate response has no checkout url");
  }
  return checkoutUrl;
}

function signingKeys(secret: string): Buffer[] {
  const bare = secret.startsWith(SECRET_PREFIX) ? secret.slice(SECRET_PREFIX.length) : secret;
  const keys = [Buffer.from(secret), Buffer.from(bare)];
  if (bare.length > 0 && bare.length % 2 === 0 && /^[0-9a-f]+$/i.test(bare)) {
    keys.push(Buffer.from(bare, "hex"));
  }
  return keys;
}

function safeEqual(left: string, right: string): boolean {
  const a = Buffer.from(left);
  const b = Buffer.from(right);
  return a.length === b.length && timingSafeEqual(a, b);
}

function matchesSignature(received: string, rawBody: string, secret: string): boolean {
  const value = received.startsWith(SIGNATURE_PREFIX) ? received.slice(SIGNATURE_PREFIX.length) : received;
  return signingKeys(secret).some((key) => {
    const digest = createHmac("sha256", key).update(rawBody).digest();
    return safeEqual(value.toLowerCase(), digest.toString("hex")) || safeEqual(value, digest.toString("base64"));
  });
}

function readOutcome(config: PaymentsConfig, event: unknown, data: unknown): NotificationOutcome {
  if (event !== CAPTURED_EVENT) return "ignored";
  if (text(field(data, "storeId")).toLowerCase() !== config.storeId.toLowerCase()) return "ignored";

  const isTest = field(data, "isTest");
  if (isTest === true) return "test";

  const status = text(field(data, "status"));
  const paid = isTest === false && PAID_STATUSES.has(status) && field(data, "currency") === CURRENCY;
  return paid ? "paid" : "ignored";
}

export function verifyNotification(
  config: PaymentsConfig,
  rawBody: string,
  headers: Headers,
): VerifiedNotification | null {
  const received = headers.get(SIGNATURE_HEADER)?.trim();
  if (!received || !matchesSignature(received, rawBody, config.webhookSecret)) return null;

  const body = parseJson(rawBody);
  const data = field(body, "data");
  const amountCents = field(data, "amountCents");

  return {
    orderId: text(field(data, "externalOrderId")),
    paymentId: text(field(data, "id")),
    outcome: readOutcome(config, field(body, "event"), data),
    amountKopecks: typeof amountCents === "number" && Number.isInteger(amountCents) ? amountCents : Number.NaN,
  };
}
