import "server-only";
import { z } from "zod";

const schema = z.object({
  SESSION_SECRET: z.string().min(32),
  DRASL_URL: z.string().url(),
  DRASL_ADMIN_TOKEN: z.string().min(1).optional(),
  ACCOUNT_REGISTER_POW_BITS: z.coerce.number().int().min(0).max(26).optional(),
  PAYMENT_API_KEY: z.string().min(1).optional(),
  PAYMENT_STORE_ID: z.string().min(1).optional(),
  PAYMENT_PRODUCT_IDS: z.string().min(1).optional(),
  PAYMENT_WEBHOOK_SECRET: z.string().min(1).optional(),
  GAME_API_URL: z.string().url().optional(),
  GAME_API_TOKEN: z.string().min(1).optional(),
  DATABASE_URL: z.string().min(1).optional(),
  PARTNER_ADMIN_TOKEN: z.string().min(16).optional(),
});

const productIdsSchema = z
  .record(z.string().min(1), z.string().uuid())
  .refine((ids) => Object.keys(ids).length > 0);

export type ServerEnv = z.infer<typeof schema>;

let cached: ServerEnv | undefined;

function definedEnv(): Record<string, string> {
  const entries = Object.entries(process.env).filter(
    (entry): entry is [string, string] => entry[1] !== undefined && entry[1] !== "",
  );
  return Object.fromEntries(entries);
}

export function serverEnv(): ServerEnv {
  if (cached) return cached;

  const parsed = schema.safeParse(definedEnv());
  if (!parsed.success) {
    const fields = parsed.error.issues.map((issue) => issue.path.join(".")).join(", ");
    throw new Error(`Invalid server environment: ${fields}`);
  }

  cached = parsed.data;
  return cached;
}

export type PaymentsConfig = {
  apiKey: string;
  storeId: string;
  productIds: Record<string, string>;
  webhookSecret: string;
};

function parseJson(raw: string): unknown {
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function parseProductIds(raw: string | undefined): Record<string, string> | null {
  if (!raw) return null;

  const parsed = productIdsSchema.safeParse(parseJson(raw));
  if (!parsed.success) {
    console.error("PAYMENT_PRODUCT_IDS must be a JSON object that maps pack ids to product uuids");
    return null;
  }
  return parsed.data;
}

export function paymentsConfig(): PaymentsConfig | null {
  const env = serverEnv();
  const productIds = parseProductIds(env.PAYMENT_PRODUCT_IDS);
  if (!env.PAYMENT_API_KEY || !env.PAYMENT_STORE_ID || !env.PAYMENT_WEBHOOK_SECRET || !productIds) return null;

  return {
    apiKey: env.PAYMENT_API_KEY,
    storeId: env.PAYMENT_STORE_ID,
    productIds,
    webhookSecret: env.PAYMENT_WEBHOOK_SECRET,
  };
}

export type GameServerConfig = { url: string; token: string };

export function gameServerConfig(): GameServerConfig {
  const env = serverEnv();
  if (!env.GAME_API_URL || !env.GAME_API_TOKEN) {
    throw new Error("Game server API is not configured");
  }
  return { url: env.GAME_API_URL.replace(/\/+$/, ""), token: env.GAME_API_TOKEN };
}
