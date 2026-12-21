import "server-only";
import { findPack } from "@/entities/currency-pack";
import { recordCommission } from "@/entities/partner";
import { claimPayment, markPaymentCredited, releasePayment } from "@/entities/payment";
import { creditCurrency } from "@/shared/api/game-server";
import { parseNotification } from "@/shared/api/payments";
import type { PaymentNotification } from "@/shared/api/payments";
import { paymentsConfig } from "@/shared/config/env";
import { BodyTooLargeError, readBodyText } from "@/shared/lib/read-body";

const MAX_BODY_BYTES = 16 * 1024;

function acknowledge(): Response {
  return new Response("OK", { status: 200, headers: { "Content-Type": "text/plain" } });
}

export async function handlePaymentNotification(request: Request): Promise<Response> {
  const credentials = paymentsConfig();
  if (!credentials) {
    return new Response(null, { status: 503 });
  }

  let body: string;
  try {
    body = await readBodyText(request, MAX_BODY_BYTES);
  } catch (error) {
    return new Response(null, { status: error instanceof BodyTooLargeError ? 413 : 400 });
  }

  const notification: PaymentNotification | null = parseNotification(credentials, body, request.headers);
  if (!notification) {
    return new Response(null, { status: 401 });
  }
  if (notification.outcome === "test") {
    console.info("Test payment was not credited", notification.paymentId);
    return acknowledge();
  }
  if (notification.outcome !== "paid") {
    return acknowledge();
  }

  try {
    const pack = findPack(notification.packId);
    const priceKopecks = pack ? pack.priceRub * 100 : 0;

    if (
      !pack ||
      !notification.paymentId ||
      !notification.playerUuid ||
      notification.amountKopecks !== priceKopecks
    ) {
      console.error("Payment with inconsistent data was skipped", notification.paymentId);
      return acknowledge();
    }

    const { paymentId, playerUuid } = notification;
    const record = { paymentId, playerUuid, paidKopecks: priceKopecks };
    const claim = await claimPayment(record);
    if (claim === "busy") {
      return new Response(null, { status: 503, headers: { "Retry-After": "30" } });
    }

    if (claim === "claimed") {
      try {
        await creditCurrency({ paymentId, playerUuid, amount: pack.amount });
      } catch (error) {
        await releasePayment(paymentId).catch((releaseError: unknown) => {
          console.error("Failed to release a payment claim", releaseError);
        });
        throw error;
      }
      await markPaymentCredited(paymentId);
    }

    await recordCommission(record);
    return acknowledge();
  } catch (error) {
    console.error("Failed to process a payment notification", error);
    return new Response(null, { status: 500 });
  }
}
