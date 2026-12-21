import "server-only";
import type { PaymentsConfig } from "@/shared/config/env";
import { requestPayment, verifyNotification } from "./contract";
import type { NotificationOutcome } from "./contract";
import { createOrderId, readOrderId } from "./order";

export type CheckoutInput = {
  amountRub: number;
  productName: string;
  playerName: string;
  packId: string;
  playerUuid: string;
  returnUrl: string;
};

export type PaymentNotification = {
  paymentId: string;
  outcome: NotificationOutcome;
  packId: string | null;
  playerUuid: string | null;
  amountKopecks: number;
};

export async function createCheckoutUrl(config: PaymentsConfig, input: CheckoutInput): Promise<string> {
  const productId = config.productIds[input.packId];
  if (!productId) {
    throw new Error(`No payment product is configured for ${input.packId}`);
  }

  return requestPayment(config, {
    orderId: createOrderId(input.packId, input.playerUuid),
    packId: input.packId,
    playerUuid: input.playerUuid,
    playerName: input.playerName,
    productId,
    productName: input.productName,
    amountRub: input.amountRub,
    returnUrl: input.returnUrl,
  });
}

export function parseNotification(
  config: PaymentsConfig,
  rawBody: string,
  headers: Headers,
): PaymentNotification | null {
  const verified = verifyNotification(config, rawBody, headers);
  if (!verified) return null;

  const order = readOrderId(verified.orderId);
  return {
    paymentId: verified.paymentId,
    outcome: verified.outcome,
    packId: order?.packId ?? null,
    playerUuid: order?.playerUuid ?? null,
    amountKopecks: verified.amountKopecks,
  };
}
