import { test, expect } from "@playwright/test";

/**
 * Spec-900 (antes Spec-870): «Videos» desde el menú. Una historia nueva se empieza ahí mismo
 * (job `video_script`, con su confirmación, LLM mock) y abre la historia; una empezada, con
 * «Seguir». El menú queda marcado en las dos.
 */
test.describe.configure({ mode: "serial" });
test.skip(!!process.env.BASE_URL, "Arma guiones: solo contra el arnés con DB descartable");

const activo = (page: import("@playwright/test").Page) =>
  page.locator('aside a.nav-link-forge-active[href="/video"]');
let hecha = "";

test("desde el inicio: una historia nueva se empieza y abre lo que hay para hacer", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Ir a Videos" }).click();
  await page.waitForURL(/\/video$/);
  await expect(activo(page)).toBeVisible();

  const boton = page.locator('[data-grupo="nuevas"] [data-armar-guion]:not([disabled])').first();
  await expect(boton).toHaveText("Empezar");
  hecha = (await boton.getAttribute("data-armar-guion")) as string;

  // Cancelar no lanza nada.
  let jobs = 0;
  page.on("request", (r) => r.method() === "POST" && r.url().includes("/jobs") && jobs++);
  await boton.click();
  const dialogo = page.locator("#forge-confirm");
  await expect(dialogo).toContainText("¿Empezar el video?");
  await dialogo.getByRole("button", { name: "Cancelar" }).click();
  await page.waitForTimeout(300);
  expect(jobs).toBe(0);

  await boton.click();
  await dialogo.getByRole("button", { name: "Empezar" }).click();
  await page.waitForURL(new RegExp(`/relatos/${hecha}/video$`), { timeout: 20_000 });
  await expect(page.locator('[data-pieza="intro"]')).toContainText("Sin empezar");
  await expect(page.getByRole("link", { name: "Hacer el intro" })).toBeVisible();
  await expect(activo(page)).toBeVisible();
  expect(jobs).toBe(1);
});

test("una historia empezada está arriba y «Seguir» la abre", async ({ page }) => {
  await page.goto("/video");
  const fila = page.locator(`[data-grupo="empezadas"] [data-video-historia]:has(a[href*="${hecha}"])`);
  await fila.getByRole("link", { name: "Seguir" }).click();
  await page.waitForURL(new RegExp(`/relatos/${hecha}/video$`));
  await expect(page.locator('[data-pieza="outro"]')).toBeVisible();
  await page.getByRole("link", { name: "Videos" }).last().click();
  await page.waitForURL(/\/video$/);
});
