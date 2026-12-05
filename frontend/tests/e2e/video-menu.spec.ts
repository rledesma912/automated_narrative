import { test, expect } from "@playwright/test";

/**
 * Spec-870 T4.1: «Para el video» desde el menú. Una tarjeta sin guion lo arma (mismo
 * job, misma confirmación, LLM mock) y termina en la página del video; una con guion
 * lleva a esa página. El menú queda marcado en las dos.
 */
test.describe.configure({ mode: "serial" });
test.skip(!!process.env.BASE_URL, "Arma guiones: solo contra el arnés con DB descartable");

const activo = (page: import("@playwright/test").Page) =>
  page.locator('aside a.nav-link-forge-active[href="/video"]');

test("desde el menú, una tarjeta sin guion lo arma y termina en «Para el video»", async ({ page }) => {
  await page.goto("/");
  await page.locator('aside a[href="/video"]').click();
  await page.waitForURL(/\/video$/);
  await expect(activo(page)).toBeVisible();

  const boton = page.locator("[data-video-historia] [data-armar-guion]:not([disabled])").first();
  await expect(boton).toBeVisible();
  const narrativeId = await boton.getAttribute("data-armar-guion");
  const tarjeta = page.locator(`[data-video-historia]:has([data-armar-guion="${narrativeId}"])`);
  await expect(tarjeta).toContainText("Sin guion");

  // Cancelar no lanza nada.
  let jobs = 0;
  page.on("request", (r) => r.method() === "POST" && r.url().includes("/jobs") && jobs++);
  await boton.click();
  const dialogo = page.locator("#forge-confirm");
  await expect(dialogo).toContainText("¿Armar el guion para el video?");
  await dialogo.getByRole("button", { name: "Cancelar" }).click();
  await page.waitForTimeout(300);
  expect(jobs).toBe(0);

  await boton.click();
  await dialogo.getByRole("button", { name: "Armar el guion" }).click();
  await page.waitForURL(new RegExp(`/relatos/${narrativeId}/video$`), { timeout: 20_000 });
  await expect(page.locator("[data-bloque]").first()).toBeVisible();
  await expect(activo(page)).toBeVisible();
  expect(jobs).toBe(1);
});

test("una tarjeta con guion lleva a la página del video", async ({ page }) => {
  await page.goto("/video");
  const tarjeta = page.locator("[data-video-historia]", { hasText: "Con guion" }).first();
  await expect(tarjeta).toBeVisible();
  await tarjeta.getByRole("link", { name: "Abrir «Para el video»" }).click();
  await page.waitForURL(/\/relatos\/[^/]+\/video$/);
  await expect(page.locator("[data-bloque]").first()).toBeVisible();
  await expect(activo(page)).toBeVisible();
});
