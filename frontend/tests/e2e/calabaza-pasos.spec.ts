import { expect, test, type Page } from "@playwright/test";
import { storyIdByTitle } from "./support/stories";

/**
 * Spec-900 §3.4: el intro de la Calabaza como lo hace Lucas, de lo que dice al video para
 * DaVinci. Los jobs son los de verdad; la voz, las tomas y la biblioteca, de mentira.
 */
test.describe.configure({ mode: "serial" });
test.skip(!!process.env.BASE_URL, "Hace un intro: solo contra el arnés");
test.setTimeout(90_000);

let url = "";
const abierto = (page: Page, n: number) => expect(page.locator(`[data-cal-abierto="${n}"]`)).toBeVisible({ timeout: 60_000 });
const llenos = (page: Page) => page.locator("main .btn-forge-sm:visible");
const aceptar = (page: Page, nombre: string) => page.locator("#forge-confirm").getByRole("button", { name: nombre });

test.beforeAll(async ({ request }) => {
  const story = await storyIdByTitle(request, "La pena del colectivo").catch(async () => {
    const todas = (await (await request.get("/api/v1/stories")).json()) as Array<{ id: string; title: string }>;
    return todas.filter((s) => s.title !== "El monte prohibido").at(-1)!.id;
  });
  const [relato] = (await (await request.get(`/api/v1/story-templates/${story}/narratives`)).json()) as Array<{ id: string }>;
  url = `/historia/${story}/relatos/${relato.id}/video`;
  const job = await request.post(`/api/v1/stories/${story}/jobs`, { data: { kind: "video_script", narrative_id: relato.id } });
  const { job_id } = await job.json();
  await expect.poll(async () => (await (await request.get(`/api/v1/jobs/${job_id}`)).json()).status, { timeout: 30_000 }).toBe("done");
  const r = await request.put(`/api/v1/generated-narratives/${relato.id}/video-script/presenter`, {
    data: { intro: "Texto de antes. Con dos frases." },
  });
  expect(r.ok()).toBeTruthy();
});

test("1 → 2: la voz sale con lo que se acaba de escribir", async ({ page }) => {
  await page.goto(url);
  await expect(llenos(page)).toHaveText(["Hacer el intro"]);
  await page.getByRole("link", { name: "Hacer el intro" }).click();
  await abierto(page, 1);
  await expect(llenos(page)).toHaveText(["Está bien, hacer la voz"]);

  await page.locator('[data-calabaza="intro"]').fill("Bienvenidos a la cripta. Esta noche hay ruta y monte. Pasen y tomen asiento.");
  await page.locator("[data-cal-voz]").click(); // sin esperar el guardado automático
  await abierto(page, 2);
  await expect(page.locator("audio")).toBeVisible();
  const api = url.replace(/^.*relatos\/([^/]+)\/video$/, "/api/v1/generated-narratives/$1/calabaza");
  const { intro } = await (await page.request.get(api)).json();
  expect(intro.tramos.map((t: { texto: string }) => t.texto).join(" ")).toContain("ruta y monte");
});

test("2 → 3: las tomas, con el modal que deja salir sin cancelar", async ({ page }) => {
  await page.goto(`${url}/intro`);
  await abierto(page, 2);
  await expect(llenos(page)).toHaveText(["Me gusta, seguir"]);
  await page.getByRole("button", { name: "Me gusta, seguir" }).click();

  // Spec-910: cómo se mueve en cada frase, y se cambia antes de hacer las tomas.
  await abierto(page, 3);
  await expect(llenos(page)).toHaveText(["Hacer las tomas"]);
  await expect(page.locator("[data-cal-fila]")).toHaveCount(3);
  const segunda = page.locator('[data-cal-fila="1"]');
  const antes = await segunda.locator("[data-cal-nombre]").textContent();
  await segunda.getByRole("button", { name: "Cambiar" }).click();
  await segunda.locator(".opcion-forge").nth(1).click();
  await expect(page.locator("[data-cal-lista]")).toHaveCount(0);
  await expect(segunda.locator("[data-cal-nombre]")).not.toHaveText(antes!);
  const elegido = (await segunda.locator("[data-cal-nombre]").textContent())!;
  await page.reload();
  await page.getByRole("button", { name: "Me gusta, seguir" }).click();
  await expect(segunda.locator("[data-cal-nombre]")).toHaveText(elegido);

  await page.getByRole("button", { name: "Hacer las tomas" }).click();
  await aceptar(page, "Hacer las tomas").click();

  // «Cancelar» pregunta antes; si no, sigue. «Salir» no corta nada.
  const modal = page.locator("#ia-modal");
  await modal.getByRole("button", { name: "Cancelar" }).click();
  await expect(page.locator("#forge-confirm")).toContainText("¿Cancelar lo que se está haciendo?");
  await page.locator("#forge-confirm [data-confirm-cancelar]").click();
  await expect(modal).toBeVisible();
  await modal.getByRole("link", { name: "Salir y volver más tarde" }).click();
  await page.waitForURL(/\/video$/);
  const fila = page.locator(`[data-video-historia]:has(a[href="${url}"])`);
  await expect(fila).toContainText("Haciendo las tomas del intro");
  await expect(fila).toContainText("Falta elegir 3", { timeout: 60_000 }); // se actualiza sola

  await page.goto(`${url}/intro`);
  await abierto(page, 3);
  await expect(page.locator("[data-cal-tramo]")).toHaveText("Frase 1 de 3");
});

test("3 → 4: elegir pasa sola a la próxima; recargar vuelve a donde estaba", async ({ page }) => {
  await page.goto(`${url}/intro`);
  await abierto(page, 3);
  await page.locator("[data-cal-elegir]").first().click();
  await expect(page.locator("[data-cal-tramo]")).toHaveText("Frase 2 de 3");

  await page.reload();
  await abierto(page, 3);
  await expect(page.locator("[data-cal-tramo]")).toHaveText("Frase 2 de 3");

  // «Hacer otra toma» suma y se queda en su frase.
  await page.locator("[data-cal-otra]").click();
  await aceptar(page, "Hacer otra").click();
  await expect(page.locator("main figure")).toHaveCount(2, { timeout: 60_000 });
  await expect(page.locator("[data-cal-tramo]")).toHaveText("Frase 2 de 3");

  await page.locator("[data-cal-elegir]").first().click();
  await expect(page.locator("[data-cal-tramo]")).toHaveText("Frase 3 de 3");
  await page.locator("[data-cal-elegir]").first().click();
  await abierto(page, 4);
  await expect(llenos(page)).toHaveText(["Armar el video"]);
});

test("4: armar, descargar para DaVinci y seguir con el outro", async ({ page }) => {
  await page.goto(`${url}/intro`);
  await page.getByRole("button", { name: "Armar el video" }).click();
  await expect(page.locator("[data-cal-zip]")).toBeVisible({ timeout: 60_000 });
  await expect(llenos(page)).toHaveText(["Descargar para DaVinci"]);
  const [zip] = await Promise.all([page.waitForEvent("download"), page.locator("[data-cal-zip]").click()]);
  expect(zip.suggestedFilename()).toMatch(/\.zip$/);

  await page.locator("[data-volver]").click();
  await expect(page.locator('[data-pieza="intro"]')).toContainText("Listo para descargar");
  await expect(llenos(page)).toHaveText(["Hacer el outro"]);
});

test("cambiar una elección avisa y ofrece armarlo de nuevo; el de antes se sigue bajando", async ({ page }) => {
  await page.goto(`${url}/intro`);
  await page.locator('[data-cal-ir="3"]').click();
  await page.locator('[data-cal-frase="1"]').first().click(); // la única con dos tomas
  await page.locator("[data-cal-elegir]").first().click();
  await expect(page.locator("[data-guardado]")).toHaveAttribute("data-estado", "ok");
  await page.getByRole("button", { name: "Seguir", exact: true }).click();
  await abierto(page, 4);
  await expect(page.locator("main")).toContainText("Cambiaste algo desde que lo armaste");
  await expect(llenos(page)).toHaveText(["Armarlo de nuevo"]);
  await expect(page.locator("[data-cal-zip]")).toBeVisible();
});

test("el outro viene en dos versiones: se elige una y se le puede cambiar lo que quiera (Spec-920)", async ({ page }) => {
  await page.goto(`${url}/outro`);
  await abierto(page, 1);
  const texto = page.locator('[data-calabaza="outro"]');
  const version = (nombre: string) => page.locator(".opcion-forge", { hasText: nombre });
  await expect(page.locator("[data-cal-version]")).toHaveCount(2);
  await expect(texto).toHaveValue(/Conozco a algunos/);
  await version("Da un consejo").click();
  await expect(texto).toHaveValue(/Un consejo/);
  await expect(page.locator("[data-cal-version][value=consejo]")).toBeChecked();
  await page.reload();
  await expect(texto).toHaveValue(/Un consejo/);

  // Cambiado a mano: ninguna queda marcada, y pasar a la otra pregunta antes.
  await texto.fill("Muy largo. ".repeat(50));
  await expect(page.locator("[data-cal-version]:checked")).toHaveCount(0);
  await expect(page.locator("[data-cal-largo]")).toContainText("Quedó largo");
  await version("Se ríe del público").click();
  await expect(page.locator("#forge-confirm")).toContainText("Se pierde lo que cambiaste");
  await aceptar(page, "Poner este").click();
  await expect(texto).toHaveValue(/Conozco a algunos/);
  await expect(page.locator("[data-cal-largo]")).toBeEmpty();
});
