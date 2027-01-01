import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

/**
 * Spec-990 §4.1: la copia desde el inicio. El test hace de PC: escribe `estado.json` en la carpeta
 * de datos del Core de prueba, como lo haría `scripts/respaldo/respaldo.py`.
 */
// La misma carpeta que arma `playwright.config.ts` (E2E_DIR).
const CARRIL = Number(process.env.E2E_CARRIL ?? 0);
const DATOS = path.join(CARRIL ? path.join(os.tmpdir(), `narrativeforge-e2e-${CARRIL}`) : os.tmpdir(), "respaldo");
const hace = (dias: number) => new Date(Date.now() - dias * 864e5).toISOString().replace("Z", "+00:00");

function estado(datos: Record<string, unknown>) {
  fs.mkdirSync(DATOS, { recursive: true });
  fs.writeFileSync(path.join(DATOS, "estado.json.tmp"), JSON.stringify({ atiende: hace(0), ...datos }));
  fs.renameSync(path.join(DATOS, "estado.json.tmp"), path.join(DATOS, "estado.json"));
}
const nota = (p: Page) => p.locator("[data-respaldo]");

test.skip(!!process.env.BASE_URL, "hace de PC: necesita los datos del Core de prueba");
test.afterEach(() => ["estado.json", "pedido.json"].forEach((f) => fs.rmSync(path.join(DATOS, f), { force: true })));

test("una la hace y a la otra persona se le avisa sola que ya está", async ({ page, browser }) => {
  estado({ ultima_buena: hace(8), intento: hace(8) });
  await page.goto("/");
  const otra = await (await browser.newContext()).newPage();
  await otra.goto("/");
  await expect(nota(otra)).toContainText("Pasaron 8 días");

  await nota(page).getByRole("button", { name: "Hacer la copia" }).click();
  await expect(nota(page).locator("[data-respaldo-gira]")).toBeVisible();
  await expect(nota(otra).locator("[data-respaldo-gira]")).toBeVisible();

  const pedido = JSON.parse(fs.readFileSync(path.join(DATOS, "pedido.json"), "utf8")) as { id: string };
  estado({ ultima_buena: hace(8), paso: "guardando", paso_desde: hace(0) });
  fs.rmSync(path.join(DATOS, "pedido.json"));
  await expect(nota(page)).toContainText("Guardando en el otro disco");

  estado({ ultima_buena: hace(0), intento: hace(0), resultado: "al_dia", por: "pedido", pedido: pedido.id, bytes: 36e6 });
  await expect(nota(page)).toContainText("Listo, copia guardada (34 MB)");
  await expect(nota(otra)).toContainText("La copia ya la hizo alguien, hoy a las");

  await otra.getByRole("button", { name: "Entendido" }).click();
  await otra.reload();
  await expect(otra.getByRole("heading", { name: "¿Qué vas a hacer hoy?" })).toBeVisible();
  await expect(nota(otra)).toBeHidden();
});

test("«Más tarde» la saca hasta mañana y el inicio sigue entrando sin scroll", async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  estado({ ultima_buena: hace(8), intento: hace(8) });
  await page.goto("/");
  await expect(nota(page)).toBeVisible();
  const { scroll, client } = await page.locator("main").evaluate((m) => ({ scroll: m.scrollHeight, client: m.clientHeight }));
  expect(scroll).toBeLessThanOrEqual(client);
  if (process.env.CAPTURA) await page.screenshot({ path: process.env.CAPTURA });
  await page.getByRole("button", { name: "Más tarde" }).click();
  await page.reload();
  await expect(page.getByRole("heading", { name: "¿Qué vas a hacer hoy?" })).toBeVisible();
  await expect(nota(page)).toBeHidden();
});
