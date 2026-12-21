"use server";

import { redirect } from "next/navigation";
import { z } from "zod";
import { findPack } from "@/entities/currency-pack";
import { attributeReferral } from "@/entities/partner";
import { rememberCheckout } from "@/entities/payment";
import { getSession } from "@/entities/session";
import { createCheckoutUrl } from "@/shared/api/payments";
import { routes, siteConfig } from "@/shared/config";
import { paymentsConfig } from "@/shared/config/env";
import { siteUrl } from "@/shared/config/site-url";
import type { BuyState } from "../model/state";

const schema = z.object({ packId: z.string().min(1) });

export async function createPaymentAction(_previous: BuyState, formData: FormData): Promise<BuyState> {
  const session = await getSession();
  if (!session) {
    redirect(`${routes.login}?next=${encodeURIComponent(routes.shop)}`);
  }

  const parsed = schema.safeParse({ packId: formData.get("packId") });
  const pack = parsed.success ? findPack(parsed.data.packId) : undefined;
  if (!pack) {
    return { error: "Пакет не найден. Обновите страницу и попробуйте снова." };
  }

  await attributeReferral(session.uuid);

  const credentials = paymentsConfig();
  if (!credentials) {
    return { error: "Приём платежей ещё подключается. Попробуйте позже." };
  }

  let url: string;
  try {
    url = await createCheckoutUrl(credentials, {
      amountRub: pack.priceRub,
      productName: `${siteConfig.name}: игровая валюта, ${pack.amount} ед.`,
      playerName: session.name,
      packId: pack.id,
      playerUuid: session.uuid,
      returnUrl: `${siteUrl()}${routes.paymentResult}`,
    });
  } catch (error) {
    console.error("Failed to create a payment", error);
    return { error: "Не удалось создать платёж. Попробуйте ещё раз чуть позже." };
  }

  await rememberCheckout(session.uuid);
  redirect(url);
}
