import { test, expect } from "@playwright/test";

/** Spec-940: para eliminar una historia hay que escribir su nombre. */
test.skip(!!process.env.BASE_URL, "Borra una historia: solo contra el arnés con DB descartable");

test("eliminar una historia pide escribir su nombre", async ({ page, request }) => {
  const title = 'Prueba «de borrar» el "río" & más';
  const created = await request.post("/api/v1/authoring/stories", {
    data: { title, premise: "Algo pasa en la casa.", protagonist_name: "Irene" },
  });
  expect(created.status()).toBe(201);
  const id = (await created.json()).story_id;
  const existe = async () => (await request.get(`/api/v1/stories/${id}`)).status() === 200;
  expect(await existe()).toBe(true);

  await page.goto("/galeria");
  const eliminar = page.locator(`[data-story-card="${id}"]`).getByRole("button", { name: "Eliminar" });
  const dialogo = page.locator("#forge-confirm");
  const aceptar = dialogo.getByRole("button", { name: "Eliminar la historia" });
  const campo = dialogo.getByRole("textbox");

  await eliminar.click();
  await expect(dialogo).toContainText(title);
  await expect(campo).toBeFocused();
  await expect(aceptar).toBeDisabled();
  await campo.fill("Prueba");
  await expect(aceptar).toBeDisabled();
  await page.keyboard.press("Enter");
  await expect(dialogo).toBeVisible();
  await campo.fill(title);
  await expect(aceptar).toBeEnabled();
  if (process.env.CAPTURA) await page.screenshot({ path: process.env.CAPTURA });
  await page.keyboard.press("Escape");
  await expect(dialogo).toBeHidden();
  expect(await existe()).toBe(true);

  // Al volver a abrirlo, empieza vacío y apagado.
  await eliminar.click();
  await expect(campo).toHaveValue("");
  await expect(aceptar).toBeDisabled();
  await campo.fill(title.toUpperCase().replace("Í", "I"));
  await aceptar.click();
  await expect(page.locator(`[data-story-card="${id}"]`)).toHaveCount(0);
  await expect.poll(existe).toBe(false);
});
