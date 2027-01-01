import { test, expect, type Page } from "@playwright/test";

/** Spec-980: «Ideas», de la ocurrencia a «Tu idea». */
test.describe.configure({ mode: "serial" });
test.skip(!!process.env.BASE_URL, "Crea y borra ideas: solo contra el arnés con DB descartable");

const nivel = (page: Page, id: string) => page.locator(`[data-nivel="${id}"]`);
const tarjeta = (page: Page, texto: string) => page.locator("[data-idea]", { hasText: texto });
const guardado = (page: Page) => expect(page.locator("[data-guardado]")).toHaveAttribute("data-pendiente", "");

async function anotar(page: Page, texto: string) {
  await page.locator("#idea-nueva").fill(texto);
  await page.getByRole("button", { name: "Guardar", exact: true }).click();
  await expect(tarjeta(page, texto)).toBeVisible();
}

test("se anota desde el menú y entra primera en «Está verde»", async ({ page }) => {
  await page.goto("/");
  await page.locator('aside a[href="/ideas"]').click();
  await page.waitForURL(/\/ideas$/);
  await anotar(page, "Un faro sin farero");
  await anotar(page, "Un ascensor que baja de más");
  await expect(nivel(page, "verde").locator("[data-idea]")).toHaveText([/ascensor/, /faro/]);
  await expect(page.locator("#idea-nueva")).toHaveValue("");
});

test("se arrastra a otra columna y queda ahí al recargar", async ({ page }) => {
  await page.goto("/ideas");
  await tarjeta(page, "faro").dragTo(nivel(page, "ya"));
  await expect(nivel(page, "ya").locator("[data-idea]")).toHaveText([/faro/]);
  await page.reload();
  await expect(nivel(page, "ya").locator("[data-idea]")).toHaveText([/faro/]);
});

test("en el celular se mueve con los controles y nada se sale de la pantalla", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await page.goto("/ideas");
  await tarjeta(page, "ascensor").locator("[data-mover-nivel]").selectOption("ya");
  await expect(nivel(page, "ya").locator("[data-idea]")).toHaveText([/ascensor/, /faro/]);
  await tarjeta(page, "ascensor").getByRole("button", { name: "Bajarla" }).click();
  await expect(nivel(page, "ya").locator("[data-idea]")).toHaveText([/faro/, /ascensor/]);
  const sobra = await page.evaluate(() => {
    const m = document.querySelector("main")!;
    return m.scrollWidth - m.clientWidth;
  });
  expect(sobra).toBeLessThanOrEqual(0);
  // El menú arranca plegado: a la tarjeta le queda casi todo el ancho.
  expect((await tarjeta(page, "faro").boundingBox())!.width).toBeGreaterThan(260);
  await tarjeta(page, "faro").locator("[data-abrir-idea]").click();
  const d = page.locator("[data-idea-dialogo]");
  expect(await d.evaluate((e) => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(0);
});

test("darle forma, copiar, pegar la sinopsis y empezar el relato", async ({ page }) => {
  await page.goto("/ideas");
  await tarjeta(page, "faro").locator("[data-abrir-idea]").click();
  await expect(page.getByRole("button", { name: "Empezar el relato" })).toBeDisabled();
  await page.getByLabel("¿A quién le pasa?").fill("A la hija del farero");
  // «Esc» enseguida: cerrar espera lo que falta guardar.
  await page.keyboard.press("Escape");
  await expect(page.locator("[data-idea-dialogo]")).toBeHidden();
  await expect(tarjeta(page, "faro")).toContainText("1 de 4");

  await tarjeta(page, "faro").locator("[data-abrir-idea]").click();
  await page.locator("[data-idea-copiar]").click();
  await expect(page.locator("[data-idea-copiar]")).toContainText("¡Copiada!");
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(
    "Un faro sin farero\n\n¿A quién le pasa?\nA la hija del farero",
  );
  await page.getByLabel("¿Cómo quedó la sinopsis?").fill("La hija del farero vuelve a la isla.");
  await page.getByRole("button", { name: "Empezar el relato" }).click();
  await page.waitForURL(/\/asistente\/[^/]+\/direccion$/);
  await expect(page.locator("textarea", { hasText: "" }).first()).toBeVisible();
  const campos = await page.locator("input, textarea").evaluateAll((els) => els.map((e) => (e as HTMLInputElement).value));
  expect(campos).toContain("Un faro sin farero");
  expect(campos).toContain("La hija del farero vuelve a la isla.");

  await page.goto("/ideas");
  await expect(tarjeta(page, "faro")).toHaveCount(0);
  await expect(page.locator("[data-ya-relatos]")).toContainText("Ya son relatos (1)");
});

test("un relato vuelve a la lista, y una idea se borra con confirmación", async ({ page }) => {
  await page.goto("/ideas");
  await page.locator("[data-ya-relatos] summary").click();
  await page.locator("[data-idea-relato] [data-abrir-idea]").click();
  await page.getByRole("button", { name: "Volver a la lista" }).click();
  await expect(tarjeta(page, "faro")).toBeVisible();
  await tarjeta(page, "faro").locator("[data-abrir-idea]").click();
  await page.getByRole("button", { name: "Borrar la idea" }).click();
  await page.locator("[data-confirm-aceptar]").click();
  await expect(tarjeta(page, "faro")).toHaveCount(0);
  await expect(page.locator("[data-idea-dialogo]")).toBeHidden();
});

test("la idea no puede quedar vacía: avisa y no se pierde", async ({ page }) => {
  await page.goto("/ideas");
  await tarjeta(page, "ascensor").locator("[data-abrir-idea]").click();
  await page.locator("#idea-texto").fill("");
  await expect(page.locator("[data-guardado]")).toContainText("La idea no puede quedar vacía.");
  await page.locator("#idea-texto").fill("Un ascensor que baja de menos");
  await guardado(page);
  await page.locator("[data-idea-cerrar]").click();
  await expect(tarjeta(page, "de menos")).toBeVisible();
});
