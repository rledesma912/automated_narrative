import { test, expect, Page } from "@playwright/test";
import { storyIdByTitle } from "./support/stories";

/**
 * Spec-610 T1.5: corregir el relato en la web, un acto a la vez, con el botón
 * «Guardar los cambios». Arnés con DB descartable (la semilla trae «El monte prohibido» con relato).
 */
let STORY_ID = "";
test.beforeAll(async ({ request }) => {
  STORY_ID = await storyIdByTitle(request, "El monte prohibido");
});

test.describe.configure({ mode: "serial" });
test.skip(!!process.env.BASE_URL, "Modifica relatos: solo contra el arnés con DB descartable");

async function abrirCorregir(page: Page): Promise<string> {
  await page.goto(`/historia/${STORY_ID}/relatos`);
  const link = page.locator("[data-acciones-version]:not(.hidden) [data-corregir-relato]");
  await link.click();
  await page.waitForURL(/\/corregir/);
  await page.locator("[data-corregir]").waitFor();
  return (await page.locator("[data-corregir]").getAttribute("data-narrative-id")) as string;
}

async function guardarCambios(page: Page) {
  await page.locator("[data-guardar]:visible").click();
  const aviso = page.locator("[data-guardado]");
  await expect(aviso).toHaveAttribute("data-estado", "ok", { timeout: 5_000 });
  await expect(aviso).not.toHaveAttribute("data-pendiente", "1");
}

test("se entra desde el panel del relato y se ve un acto a la vez", async ({ page }) => {
  await abrirCorregir(page);
  await expect(page.locator('[data-acto-panel="1"]')).toBeVisible();
  await expect(page.locator('[data-acto-panel="2"]')).toBeHidden();
  await expect(page.locator("[data-duracion-total]")).toHaveText(/^≈ \d/);

  await page.locator('nav [data-acto-tab="2"]').click();
  await expect(page.locator('[data-acto-panel="2"]')).toBeVisible();
  await expect(page.locator('[data-acto-panel="1"]')).toBeHidden();
  await expect(page.locator('[data-anterior="2"]')).toContainText("Así terminó el acto anterior");
  await expect(page).toHaveURL(/acto=2/);
});

test("lo corregido se guarda con el botón y sigue ahí al volver", async ({ page }) => {
  await abrirCorregir(page);
  await page.locator('nav [data-acto-tab="2"]').click();
  const cuadro = page.locator('[data-acto-texto="2"]');
  const resumen = page.locator('[data-acto-resumen="2"]');
  const antes = await resumen.innerText();

  await cuadro.click();
  await page.keyboard.press("Control+End");
  await page.keyboard.type("\n\nAgregué este párrafo para la prueba de corregir.");
  await expect(resumen).not.toHaveText(antes); // la cuenta se actualiza mientras se escribe
  await guardarCambios(page);

  await page.reload();
  await expect(page.locator('[data-acto-texto="2"]')).toHaveValue(/Agregué este párrafo para la prueba de corregir\.$/);
});

test("un acto vacío no se guarda", async ({ page }) => {
  await abrirCorregir(page);
  const cuadro = page.locator('[data-acto-texto="1"]');
  const original = await cuadro.inputValue();
  let puts = 0;
  page.on("request", (r) => r.method() === "PUT" && r.url().includes("/acts/") && puts++);

  // Como una persona: seleccionar todo y borrar (fill("") no dispara `input` en un textarea).
  await cuadro.click();
  await page.keyboard.press("Control+A");
  await page.keyboard.press("Backspace");
  await page.locator("[data-guardar]:visible").click();
  const aviso = page.locator("[data-guardado]");
  await expect(aviso).toHaveAttribute("data-estado", "error", { timeout: 5_000 });
  await expect(aviso).toContainText("vacío");
  expect(puts).toBe(0);

  await cuadro.fill(original); // como estaba: no queda nada para guardar
  await expect(page.locator("[data-guardar]:visible")).toBeDisabled();
});

test("regenerar un acto desde acá vuelve al mismo acto con el texto nuevo", async ({ page }) => {
  await abrirCorregir(page);
  await page.locator('nav [data-acto-tab="3"]').click();
  const antes = await page.locator('[data-acto-texto="3"]').inputValue();

  await page.locator('[data-regenerar="3"]').click();
  const dialogo = page.locator("#forge-confirm");
  await expect(dialogo).toContainText("¿Regenerar el acto 3?");
  await dialogo.getByRole("button", { name: "Regenerar el acto" }).click();

  await page.waitForURL(/acto=3/, { timeout: 15_000 });
  await expect(page.locator('[data-acto-panel="3"]')).toBeVisible({ timeout: 15_000 });
  await expect(page.locator('[data-acto-texto="3"]')).not.toHaveValue(antes, { timeout: 15_000 });
  // Lo corregido en el acto 2 (prueba anterior) no se perdió.
  await expect(page.locator('[data-acto-texto="2"]')).toHaveValue(/Agregué este párrafo para la prueba de corregir\./);
});

/** Va a `href` como un link del sitio (hx-boost): sin recargar la página. */
async function irSinRecargar(page: Page, href: string) {
  await page.evaluate((h) => {
    const a = document.createElement("a");
    a.href = h;
    document.querySelector("main")!.prepend(a);
    (window as unknown as { htmx: { process(e: Element): void } }).htmx.process(document.body);
    a.click();
  }, href);
  await page.waitForURL(`**${href}`);
}

/** Dos relatos de historias distintas, con su link a «Corregir». */
async function dosRelatos(page: Page): Promise<string[]> {
  const resp = await (await page.request.get("/api/v1/stories?limit=100")).json();
  const historias = (Array.isArray(resp) ? resp : resp.items || resp.stories) as { id: string }[];
  const links: string[] = [];
  for (const h of historias) {
    await page.goto(`/historia/${h.id}/relatos`);
    const link = page.locator("[data-acciones-version]:not(.hidden) [data-corregir-relato]");
    if (await link.count()) links.push((await link.getAttribute("href")) as string);
    if (links.length === 2) return links;
  }
  throw new Error("La semilla no trae dos historias con relato");
}

const guardado = async (page: Page, link: string) =>
  (await (await page.request.get(`/api/v1/generated-narratives/${link.split("/")[4]}`)).json()).content as string;

test("lo que se corrige en un relato no toca el que se abrió antes (Spec-930)", async ({ page }) => {
  const [uno, dos] = await dosRelatos(page);
  const antes = await guardado(page, uno);
  await page.goto("/");
  await irSinRecargar(page, uno);
  await page.locator("[data-corregir]").waitFor();
  await irSinRecargar(page, dos);
  const pedidos: string[] = [];
  page.on("request", (r) => r.method() === "PUT" && pedidos.push(r.url()));

  await page.locator("textarea[data-acto-texto]:visible").click();
  await page.keyboard.press("Control+End");
  await page.keyboard.type(" Solo en el segundo.");
  await guardarCambios(page);

  expect(pedidos).toHaveLength(1);
  expect(pedidos[0]).toContain(dos.split("/")[4]);
  expect(await guardado(page, uno)).toBe(antes);
  expect(await guardado(page, dos)).toContain("Solo en el segundo.");
});

test("irse sin guardar pregunta, y «Atrás» trae lo último guardado (Spec-930)", async ({ page }) => {
  const [uno] = await dosRelatos(page);
  await page.goto(uno);
  const cuadro = page.locator("textarea[data-acto-texto]:visible");
  await expect(page.locator("[data-guardar]:visible")).toBeDisabled();
  await cuadro.click();
  await page.keyboard.press("Control+End");
  await page.keyboard.type(" Escrito y guardado.");
  await expect(page.locator("[data-sin-guardar]:visible")).toBeVisible();

  const volver = page.getByRole("link", { name: "Volver a los relatos" });
  const dialogo = page.locator("#forge-confirm");
  await volver.click();
  await expect(dialogo).toContainText("¿Salir sin guardar?");
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL(/\/corregir/);
  await guardarCambios(page);
  await expect(page.locator("[data-guardar]:visible")).toBeDisabled();
  await volver.click();
  await page.waitForURL(/\/relatos$/);

  await page.goBack();
  await expect(cuadro).toHaveValue(/Escrito y guardado\./);
  await cuadro.click();
  await page.keyboard.press("Control+End");
  await page.keyboard.type(" Esto no.");
  await volver.click();
  await dialogo.getByRole("button", { name: "Salir sin guardar" }).click();
  await page.waitForURL(/\/relatos$/);
  const final = await guardado(page, uno);
  expect(final).toContain("Escrito y guardado.");
  expect(final).not.toContain("Esto no.");
});

test("si el acto cambió en otra pestaña, avisa y no lo pisa (Spec-930)", async ({ page, context }) => {
  const [uno] = await dosRelatos(page);
  await page.goto(uno);
  const otra = await context.newPage();
  await otra.goto(uno);
  await otra.locator("textarea[data-acto-texto]:visible").click();
  await otra.keyboard.press("Control+End");
  await otra.keyboard.type(" Desde la otra.");
  await guardarCambios(otra);

  await page.locator("textarea[data-acto-texto]:visible").click();
  await page.keyboard.type("Pisada. ");
  await page.locator("[data-guardar]:visible").click();
  await expect(page.locator("[data-guardado]")).toContainText("este acto cambió", { timeout: 5_000 });
  const final = await guardado(page, uno);
  expect(final).toContain("Desde la otra.");
  expect(final).not.toContain("Pisada.");
  await expect(page.locator("textarea[data-acto-texto]:visible")).toHaveValue(/Pisada\./); // lo escrito sigue a la vista
});
